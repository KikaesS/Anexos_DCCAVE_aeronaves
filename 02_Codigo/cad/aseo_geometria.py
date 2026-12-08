"""Geometría paramétrica del aseo del avión presidencial, independiente de Blender.

Sistema local del módulo: x desde la cara del mamparo trasero hacia la puerta, y lateral
(negativo hacia el revestimiento del fuselaje), z desde el suelo. Unidades en metros.

Las mallas se devuelven como (vértices (n, 3), caras) con orientación coherente y normales
hacia fuera, de modo que se pueden comprobar y construir sin bpy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

Malla = tuple[np.ndarray, list[tuple[int, ...]]]


@dataclass(frozen=True)
class Cotas:
    """Cotas del módulo, estimadas a partir de la vista de referencia y de un aseo de pasillo típico."""

    largo: float = 1.15          # x: del mamparo trasero al frente de la puerta
    y_int: float = 0.50          # cara del tabique interior
    alto: float = 2.05
    espesor: float = 0.025
    curva: bool = True           # panel exterior curvo (módulo aislado) o plano (en el ensamblado)
    espesor_suelo: float = 0.02
    radio_fus: float = 3.05      # radio de la cara interior del revestimiento lateral
    y_pared: float = -0.50       # posición del revestimiento a la altura z_ecuador
    z_ecuador: float = 0.60
    # Inodoro suspendido. Sus cotas se dan en un sistema propio (x desde la pared que lo
    # sostiene hacia fuera, y lateral) que colocar_inodoro lleva al panel lateral curvo.
    x_inodoro: float = 0.75      # posición x del eje de la taza en el módulo
    y_apoyo: float = -0.465      # posición y de la cara x = 0 del sistema del inodoro
    x_carenado: float = 0.18     # cara delantera del carenado de la cisterna
    z_carenado: float = 0.80
    y_carenado: tuple[float, float] = (-0.42, 0.02)
    y_taza: float = -0.20
    x_taza: float = 0.41         # centro del contorno de la taza
    a_taza: float = 0.25
    b_taza: float = 0.175
    z_borde: float = 0.40
    z_fondo: float = 0.20
    ancho_borde: float = 0.055
    # Asiento y tapa
    x_asiento: float = 0.445
    a_asiento: float = 0.205
    b_asiento: float = 0.145
    ancho_asiento: float = 0.07
    alto_asiento: float = 0.022
    a_tapa: float = 0.235
    b_tapa: float = 0.185
    espesor_tapa: float = 0.020
    x_bisagra: float = 0.215
    # Mueble del lavabo contra el mamparo trasero, de lado a lado
    x_mueble: float = 0.45       # cara delantera del mueble
    y_mueble: float = -0.44      # extremo exterior del mueble (el panel curvo está en y_pared(0))
    z_encimera: float = 0.88
    espesor_encimera: float = 0.03
    x_lavabo: float = 0.22
    y_lavabo: float = 0.22
    a_lavabo: float = 0.12       # semieje en x
    b_lavabo: float = 0.17       # semieje en y
    fondo_lavabo: float = 0.13
    huecos_y: tuple[float, float] = (-0.13, -0.01)
    # Espejo en el mamparo trasero
    espejo_y: tuple[float, float] = (-0.12, 0.44)
    espejo_z: tuple[float, float] = (1.00, 1.70)
    ancho_puerta: float = 0.56
    alto_puerta: float = 1.88

    @property
    def puerta_y(self) -> tuple[float, float]:
        """Hueco de la puerta en el frente, hacia el tabique interior."""
        return self.y_int - 0.04 - self.ancho_puerta, self.y_int - 0.04

    @property
    def fondo_total(self) -> float:
        """Fondo exterior del módulo: paredes, puerta y tirador incluidos."""
        return self.largo + 2 * self.espesor + 0.012

    @staticmethod
    def para_caja(fondo: float, ancho: float, alto: float, espesor_suelo: float = 0.004) -> "Cotas":
        """Cotas de un módulo de paredes planas que ocupa una caja fondo x ancho x alto (alto sobre el suelo propio).

        El fondo se mide del exterior del mamparo trasero al tirador de la puerta; el ancho,
        entre las caras exteriores de las paredes laterales.
        """
        c = Cotas()
        e = c.espesor
        yi = ancho / 2 - e
        yp = -yi
        largo = fondo - 2 * e - 0.012
        if largo < c.x_inodoro + 0.33 or yi - yp < 0.90:
            raise ValueError(f"caja de aseo demasiado pequeña: {fondo:.2f} x {ancho:.2f} m")
        y_lav = yi - 0.28
        return replace(c, largo=largo, y_int=yi, alto=alto, curva=False, espesor_suelo=espesor_suelo,
                       y_pared=yp, y_apoyo=yp + 0.03, y_mueble=yp, y_lavabo=y_lav,
                       huecos_y=(yp + 0.31, yp + 0.43), espejo_y=(y_lav - 0.34, yi - 0.06))


def y_pared(z, c: Cotas = Cotas()):
    """Coordenada y de la cara interior del panel exterior (curvo o plano) a la altura z."""
    if not c.curva:
        return np.full(np.shape(z), c.y_pared, float) if np.ndim(z) else c.y_pared
    yc = c.y_pared + c.radio_fus
    return yc - np.sqrt(c.radio_fus ** 2 - (np.asarray(z, float) - c.z_ecuador) ** 2)


def contorno_taza(a: float, b: float, n: int = 64, p_tras: float = 0.7, estrechamiento: float = 0.10) -> np.ndarray:
    """Contorno en planta (n, 2) en sentido antihorario, centrado en el origen y con la trasera en x = -a.

    La mitad delantera es una elipse que se estrecha hacia la punta; la trasera, una
    superelipse de exponente p_tras, más plana para apoyarse en el carenado.
    """
    t = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    tras = c < 0.0
    p = np.where(tras, p_tras, 1.0)
    x = a * np.sign(c) * np.abs(c) ** p
    y = b * np.sign(s) * np.abs(s) ** p * (1.0 - estrechamiento * np.maximum(c, 0.0))
    return np.column_stack((x, y))


def elipse(a: float, b: float, n: int = 64) -> np.ndarray:
    t = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    return np.column_stack((a * np.cos(t), b * np.sin(t)))


def escalar(contorno: np.ndarray, k: float, ancla=(0.0, 0.0)) -> np.ndarray:
    ancla = np.asarray(ancla, float)
    return ancla + k * (contorno - ancla)


def anillo(contorno: np.ndarray, z: float, origen=(0.0, 0.0)) -> np.ndarray:
    xy = contorno + np.asarray(origen, float)
    return np.column_stack((xy, np.full(len(xy), z)))


# Topología y comprobaciones

def volumen(v: np.ndarray, caras) -> float:
    """Volumen con signo de una malla cerrada (teorema de la divergencia, triangulación en abanico)."""
    vol = 0.0
    for f in caras:
        p0 = v[f[0]]
        for i in range(1, len(f) - 1):
            vol += float(np.dot(p0, np.cross(v[f[i]], v[f[i + 1]])))
    return vol / 6.0


def orientar(v: np.ndarray, caras) -> Malla:
    """Invierte todas las caras si el volumen con signo es negativo (normales hacia dentro)."""
    caras = [tuple(int(i) for i in f) for f in caras]
    if volumen(v, caras) < 0.0:
        caras = [f[::-1] for f in caras]
    return v, caras


def aristas_dirigidas(caras) -> list[tuple[int, int]]:
    return [(f[i], f[(i + 1) % len(f)]) for f in caras for i in range(len(f))]


def es_cerrada_y_coherente(caras) -> bool:
    """Cada arista dirigida aparece una vez y su inversa también una vez (variedad cerrada orientada)."""
    d = aristas_dirigidas(caras)
    s = set(d)
    return len(s) == len(d) and all((b, a) in s for a, b in d)


def euler(v: np.ndarray, caras) -> int:
    e = {tuple(sorted(a)) for a in aristas_dirigidas(caras)}
    return len(v) - len(e) + len(caras)


def malla_anillos(anillos, tapa_ini: bool = True, tapa_fin: bool = True, ciclico: bool = False) -> Malla:
    """Une anillos consecutivos del mismo número de puntos con cuadriláteros.

    Con ciclico el último anillo se une al primero (topología de toro); si no, los extremos
    se cierran con caras n-gonales.
    """
    a = [np.asarray(r, float) for r in anillos]
    n = len(a[0])
    assert all(len(r) == n for r in a)
    m = len(a)
    v = np.vstack(a)
    caras: list[tuple[int, ...]] = []
    for r in range(m if ciclico else m - 1):
        r1 = (r + 1) % m
        for j in range(n):
            j1 = (j + 1) % n
            caras.append((r * n + j, r * n + j1, r1 * n + j1, r1 * n + j))
    if not ciclico:
        if tapa_ini:
            caras.append(tuple(range(n - 1, -1, -1)))
        if tapa_fin:
            caras.append(tuple((m - 1) * n + j for j in range(n)))
    return orientar(v, caras)


def unir(*mallas: Malla) -> Malla:
    vs, cs, base = [], [], 0
    for v, c in mallas:
        vs.append(v)
        cs.extend(tuple(i + base for i in f) for f in c)
        base += len(v)
    return np.vstack(vs), cs


def perfil_redondeado(w: float, h: float, r: float, n_esq: int = 4) -> np.ndarray:
    """Rectángulo w x h centrado con esquinas de radio r, en sentido antihorario (d, z)."""
    r = min(r, w / 2, h / 2)
    pts = []
    for cx, cy, t0 in ((w / 2 - r, -h / 2 + r, -np.pi / 2), (w / 2 - r, h / 2 - r, 0.0),
                       (-w / 2 + r, h / 2 - r, np.pi / 2), (-w / 2 + r, -h / 2 + r, np.pi)):
        for t in np.linspace(t0, t0 + np.pi / 2, n_esq + 1):
            pts.append((cx + r * np.cos(t), cy + r * np.sin(t)))
    p = np.array(pts)
    keep = np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-9]
    return p[keep]


def prisma(poligono: np.ndarray, s0: float, s1: float, eje: str) -> Malla:
    """Extrusión de un polígono plano (u, v) entre s0 y s1 a lo largo del eje x, y o z."""
    p = np.asarray(poligono, float)

    def colocar(s):
        if eje == "x":
            return np.column_stack((np.full(len(p), s), p[:, 0], p[:, 1]))
        if eje == "y":
            return np.column_stack((p[:, 0], np.full(len(p), s), p[:, 1]))
        return np.column_stack((p[:, 0], p[:, 1], np.full(len(p), s)))

    return malla_anillos([colocar(s0), colocar(s1)])


def cilindro(p0, p1, r: float, n: int = 24) -> Malla:
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = (p1 - p0) / np.linalg.norm(p1 - p0)
    ref = np.array((0.0, 0.0, 1.0)) if abs(d[2]) < 0.9 else np.array((1.0, 0.0, 0.0))
    e1 = np.cross(d, ref)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(d, e1)
    t = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    circ = np.outer(np.cos(t), e1) + np.outer(np.sin(t), e2)
    return malla_anillos([p0 + r * circ, p1 + r * circ])


def colocar_inodoro(v, c: Cotas = Cotas()) -> np.ndarray:
    """Lleva puntos del sistema del inodoro al del módulo: giro de 90° en z, con el eje de la taza en x_inodoro."""
    v = np.asarray(v, float)
    return np.column_stack((c.x_inodoro - (v[:, 1] - c.y_taza), c.y_apoyo + v[:, 0], v[:, 2]))


def rotar_y(v: np.ndarray, angulo: float, centro) -> np.ndarray:
    """Giro de ángulo (rad) alrededor de un eje paralelo a y que pasa por centro."""
    c, s = math.cos(angulo), math.sin(angulo)
    R = np.array(((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)))
    centro = np.asarray(centro, float)
    return (v - centro) @ R.T + centro


# Piezas

def taza(c: Cotas = Cotas(), n: int = 72) -> Malla:
    """Taza suspendida: exterior desde el fondo hasta el borde, corona y cuenco interior."""
    cont = contorno_taza(c.a_taza, c.b_taza, n)
    o = (c.x_taza, c.y_taza)
    ancla = (-c.a_taza, 0.0)                         # trasera: el fondo se recoge hacia el carenado
    anillos = []
    for u in np.linspace(0.0, 1.0, 12):
        k = 0.45 + 0.55 * math.sin(math.pi * u / 2) ** 0.8
        anillos.append(anillo(escalar(cont, k, ancla), c.z_fondo + (c.z_borde - c.z_fondo) * u, o))
    interior = contorno_taza(c.a_taza - c.ancho_borde, c.b_taza - c.ancho_borde, n)
    anillos.append(anillo(interior, c.z_borde, o))
    prof = 0.15
    for v_ in np.linspace(0.0, 1.0, 10):
        k = 0.15 + 0.85 * math.sqrt(max(0.0, 1.0 - v_ ** 2))
        anillos.append(anillo(escalar(interior, k, (-0.02, 0.0)), c.z_borde - 0.004 - prof * v_, o))
    return malla_anillos(anillos)


def asiento(c: Cotas = Cotas(), n: int = 72) -> Malla:
    """Aro del asiento: barrido de un perfil redondeado a lo largo de contornos concéntricos."""
    z0 = c.z_borde + 0.002 + c.alto_asiento / 2
    perfil = perfil_redondeado(c.ancho_asiento, c.alto_asiento, 0.009)
    anillos = [anillo(contorno_taza(c.a_asiento + d, c.b_asiento + d, n), z0 + dz, (c.x_asiento, c.y_taza))
               for d, dz in perfil]
    return malla_anillos(anillos, ciclico=True)


def angulo_tapa(c: Cotas = Cotas(), holgura: float = 0.002) -> float:
    """Ángulo de giro (rad, > pi/2) con el que la tapa levantada apoya en la arista superior del carenado."""
    z_h = c.z_borde + 0.002 + c.alto_asiento
    ex, ez = c.x_carenado - c.x_bisagra, c.z_carenado - z_h
    t = c.espesor_tapa + holgura
    f = lambda psi: -ex * math.sin(psi) + ez * math.cos(psi) - t  # noqa: E731

    lo, hi = math.pi / 2, math.pi * 0.75
    if f(lo) <= 0.0:                                 # ya apoyaría en vertical
        return lo
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) > 0.0 else (lo, mid)
    return 0.5 * (lo + hi)


def tapa(c: Cotas = Cotas(), n: int = 72) -> Malla:
    """Tapa levantada, girada sobre el eje de las bisagras hasta apoyar en el carenado."""
    z_h = c.z_borde + 0.002 + c.alto_asiento
    o = (c.x_bisagra - 0.01 + c.a_tapa, c.y_taza)
    e = c.espesor_tapa
    perfil = ((-0.008, 0.0), (0.0, 0.006), (0.0, e - 0.006), (-0.008, e))
    anillos = [anillo(contorno_taza(c.a_tapa + d, c.b_tapa + d, n, p_tras=0.8), z_h + dz, o) for d, dz in perfil]
    v, f = malla_anillos(anillos)
    return rotar_y(v, -angulo_tapa(c), (c.x_bisagra, 0.0, z_h)), f


def lavabo(c: Cotas = Cotas(), n: int = 64) -> Malla:
    """Seno del lavabo con reborde, de chapa de 4 mm, apoyado sobre la encimera."""
    zt, a, b, h, t = c.z_encimera, c.a_lavabo, c.b_lavabo, c.fondo_lavabo, 0.004
    o = (c.x_lavabo, c.y_lavabo)
    ks = (0.25, 0.45, 0.60, 0.72, 0.82, 0.90, 0.95, 0.98, 1.0)
    an = [anillo(elipse(a * k, b * k, n), zt - h * math.sqrt(1.0 - k ** 2), o) for k in ks]
    an += [anillo(elipse(a, b, n), zt + t, o),
           anillo(elipse(a + 0.025, b + 0.025, n), zt + t, o),
           anillo(elipse(a + 0.025, b + 0.025, n), zt, o)]
    an += [anillo(elipse((a + t) * k, (b + t) * k, n), zt - t - h * math.sqrt(1.0 - k ** 2), o) for k in ks[::-1]]
    return malla_anillos(an)


def cortador_lavabo(c: Cotas = Cotas(), n: int = 64) -> Malla:
    """Cilindro elíptico que abre el hueco del seno en la encimera y en el mueble."""
    p = elipse(c.a_lavabo + 0.004, c.b_lavabo + 0.004, n) + (c.x_lavabo, c.y_lavabo)
    return prisma(p, c.z_encimera - c.fondo_lavabo - 0.05, c.z_encimera + 0.05, "z")


def seccion_revestimiento(c: Cotas = Cotas(), n: int = 40) -> np.ndarray:
    """Sección (y, z) del panel lateral curvo, de espesor c.espesor hacia fuera."""
    z = np.linspace(0.0, c.alto, n)
    yi = y_pared(z, c)
    yc, zc = c.y_pared + c.radio_fus, c.z_ecuador
    ny = yi - yc
    nz = z - zc
    nn = np.hypot(ny, nz)
    ye, ze = yi + c.espesor * ny / nn, z + c.espesor * nz / nn
    ze = np.clip(ze, 0.0, c.alto)
    return np.vstack((np.column_stack((ye, ze)), np.column_stack((yi, z))[::-1]))


def seccion_mamparo(c: Cotas = Cotas(), n: int = 40, hueco=None) -> np.ndarray:
    """Contorno (y, z) de un mamparo transversal ceñido al revestimiento; hueco = (y0, y1, z1) de puerta."""
    z = np.linspace(0.0, c.alto, n)
    izq = np.column_stack((y_pared(z, c) - c.espesor, z))[::-1]     # de arriba abajo
    yd = c.y_int + c.espesor
    if hueco is None:
        return np.vstack(([[yd, 0.0], [yd, c.alto]], izq))
    y0, y1, z1 = hueco
    return np.vstack(([[y0, 0.0], [y0, z1], [y1, z1], [y1, 0.0], [yd, 0.0], [yd, c.alto]], izq))
