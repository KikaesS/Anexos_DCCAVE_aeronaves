"""Versión simplificada del interior: cada mueble se sustituye por cajas, independiente de Blender.

Por defecto, la caja es un prisma vertical cuya planta es el rectángulo de área mínima que contiene
la proyección del mueble (calibres rotatorios sobre la envolvente convexa), de modo que las piezas
giradas conservan su orientación y su huella. Las piezas de forma irregular se descomponen en
varias cajas por tramos de altura (descomponer_en_cajas).
"""

from __future__ import annotations

import numpy as np

# Caras del prisma: vértices 0-3 abajo y 4-7 arriba, en sentido antihorario visto desde +z
CARAS_CAJA = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def envolvente_convexa(Q: np.ndarray) -> np.ndarray:
    """Envolvente convexa en planta (cadena monótona), en sentido antihorario."""
    pts = np.unique(np.round(Q, 9), axis=0)
    if len(pts) < 3:
        return pts

    def cadena(seq):
        h: list = []
        for p in seq:
            while len(h) >= 2 and np.cross(h[-1] - h[-2], p - h[-2]) <= 0:
                h.pop()
            h.append(p)
        return h

    inf, sup = cadena(pts), cadena(pts[::-1])
    return np.array(inf[:-1] + sup[:-1])


def rectangulo_minimo(Q: np.ndarray) -> np.ndarray:
    """Esquinas (4, 2) del rectángulo de área mínima que contiene los puntos Q (n, 2), en sentido antihorario."""
    h = envolvente_convexa(Q)
    if len(h) < 3:
        lo, hi = Q.min(0), Q.max(0)
        return np.array([lo, (hi[0], lo[1]), hi, (lo[0], hi[1])], float)
    mejor = None
    for a, b in zip(h, np.roll(h, -1, axis=0)):
        u = b - a
        n_ = np.linalg.norm(u)
        if n_ < 1e-12:
            continue
        u = u / n_
        v = np.array((-u[1], u[0]))
        pu, pv = h @ u, h @ v
        area = np.ptp(pu) * np.ptp(pv)
        if mejor is None or area < mejor[0] - 1e-12:
            mejor = (area, u, v, pu.min(), pu.max(), pv.min(), pv.max())
    _, u, v, u0, u1, v0, v1 = mejor
    return np.array([u0 * u + v0 * v, u1 * u + v0 * v, u1 * u + v1 * v, u0 * u + v1 * v])


def caja_orientada(P: np.ndarray):
    """Prisma vertical mínimo (vértices (8, 3), caras) que contiene los puntos P (n, 3)."""
    esq = rectangulo_minimo(P[:, :2])
    z0, z1 = P[:, 2].min(), P[:, 2].max()
    verts = np.vstack([np.column_stack([esq, np.full(4, z0)]), np.column_stack([esq, np.full(4, z1)])])
    return verts, list(CARAS_CAJA)


def categoria(nombre: str) -> str:
    """Tono de la versión simplificada según el tipo de pieza."""
    n = nombre.lower()
    if any(k in n for k in ("galley", "lavatory", "storage", "wardrobe", "container", "loader", "cabinet", "rack")):
        return "monumento"
    if any(k in n for k in ("seat", "chair", "sofa", "armchair", "ottoman", "bed", "bunk", "mattress", "stretcher")):
        return "asiento"
    return "mueble"


def muestras_superficie(V: np.ndarray, T: np.ndarray, paso: float) -> np.ndarray:
    """Puntos de la superficie de los triángulos T (m, 3) con separación no mayor que paso."""
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    lado = np.maximum.reduce([np.linalg.norm(B - A, axis=1), np.linalg.norm(C - B, axis=1),
                              np.linalg.norm(A - C, axis=1)])
    n_div = np.clip(np.ceil(lado / paso), 1, 60).astype(int)
    out = [V]
    for n in np.unique(n_div[n_div > 1]):
        sel = n_div == n
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        ok = i + j <= n
        a, b = i[ok] / n, j[ok] / n
        out.append((A[sel, None] * (1 - a - b)[None, :, None] + B[sel, None] * a[None, :, None]
                    + C[sel, None] * b[None, :, None]).reshape(-1, 3))
    return np.vstack(out)


def rellenar(occ: np.ndarray) -> np.ndarray:
    """Celdas ocupadas más las encerradas por ellas (inundación del vacío desde el borde)."""
    fuera = np.zeros_like(occ)
    fuera[0, :], fuera[-1, :], fuera[:, 0], fuera[:, -1] = ~occ[0, :], ~occ[-1, :], ~occ[:, 0], ~occ[:, -1]
    while True:
        nuevo = fuera.copy()
        nuevo[1:] |= fuera[:-1]
        nuevo[:-1] |= fuera[1:]
        nuevo[:, 1:] |= fuera[:, :-1]
        nuevo[:, :-1] |= fuera[:, 1:]
        nuevo &= ~occ
        if (nuevo == fuera).all():
            return ~fuera
        fuera = nuevo


def rectangulos(occ: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Partición voraz de las celdas ocupadas en rectángulos (i0, i1, j0, j1), extremos superiores excluidos."""
    libre = occ.copy()
    out = []
    for i0, j0 in zip(*np.nonzero(occ)):
        if not libre[i0, j0]:
            continue
        j1 = j0
        while j1 < occ.shape[1] and libre[i0, j1]:
            j1 += 1
        i1 = i0 + 1
        while i1 < occ.shape[0] and libre[i1, j0:j1].all():
            i1 += 1
        libre[i0:i1, j0:j1] = False
        out.append((int(i0), int(i1), int(j0), int(j1)))
    return out


def descomponer_en_cajas(V: np.ndarray, T: np.ndarray, celda: float = 0.03, tramo: float = 0.10):
    """Cajas que siguen la forma de la pieza: tramos de altura, sección rellena en una rejilla orientada
    con el rectángulo mínimo, rectángulos iguales fusionados entre tramos y cada caja ceñida a los
    puntos de superficie que contiene. Devuelve (vértices, caras)."""
    esq = rectangulo_minimo(V[:, :2])
    u = (esq[1] - esq[0]) / np.linalg.norm(esq[1] - esq[0])
    R = np.array([u, (-u[1], u[0])])                       # filas: ejes de la planta
    S = muestras_superficie(V, T, min(celda, tramo) / 2)
    Q = np.column_stack([S[:, :2] @ R.T, S[:, 2]])
    lo = Q.min(0)
    ni, nj = (np.floor((Q[:, :2].max(0) - lo[:2]) / celda).astype(int) + 1)
    nk = int(np.floor((Q[:, 2].max() - lo[2]) / tramo)) + 1
    ci = np.minimum(((Q[:, 0] - lo[0]) / celda).astype(int), ni - 1)
    cj = np.minimum(((Q[:, 1] - lo[1]) / celda).astype(int), nj - 1)
    ck = np.minimum(((Q[:, 2] - lo[2]) / tramo).astype(int), nk - 1)
    abiertas: dict = {}                                    # rectángulo -> tramo inicial
    cajas = []
    for k in range(nk + 1):
        actuales = set()
        if k < nk:
            occ = np.zeros((ni + 2, nj + 2), bool)
            s = ck == k
            occ[ci[s] + 1, cj[s] + 1] = True
            actuales = {(i0 - 1, i1 - 1, j0 - 1, j1 - 1) for i0, i1, j0, j1 in rectangulos(rellenar(occ))}
        for r in list(abiertas):
            if r not in actuales:
                cajas.append((r, abiertas.pop(r), k))
        for r in actuales:
            abiertas.setdefault(r, k)
    verts, caras = [], []
    for (i0, i1, j0, j1), k0, k1 in cajas:
        dentro = (ci >= i0) & (ci < i1) & (cj >= j0) & (cj < j1) & (ck >= k0) & (ck < k1)
        if dentro.any():                                   # caja ceñida a la superficie que contiene
            q0, q1 = Q[dentro].min(0), Q[dentro].max(0)
        else:                                              # interior macizo sin superficie: la celda
            q0 = lo + np.array((i0 * celda, j0 * celda, k0 * tramo))
            q1 = np.minimum(lo + np.array((i1 * celda, j1 * celda, k1 * tramo)), Q.max(0))
        q0, q1 = np.minimum(q0, q1 - 1e-3), np.maximum(q1, q0 + 1e-3)
        planta = np.array([(q0[0], q0[1]), (q1[0], q0[1]), (q1[0], q1[1]), (q0[0], q1[1])]) @ R
        base = len(verts)
        verts += [(*p, q0[2]) for p in planta] + [(*p, q1[2]) for p in planta]
        caras += [tuple(base + i for i in f) for f in CARAS_CAJA]
    return np.array(verts), caras
