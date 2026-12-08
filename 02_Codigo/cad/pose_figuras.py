"""Poses de las figuras de decoración, independiente de Blender.

Las figuras llegan en pose en T o en A, con esqueleto o sin él. Sobre la malla en reposo (z vertical,
frente hacia −y, brazos según x) se estiman el hombro, el codo, el cuello y la cintura a partir de las
proporciones y se giran por segmentos, con transiciones suaves en las articulaciones, como un esqueleto
simplificado de cinemática directa: antebrazo, brazo, cabeza y tronco.
"""

from __future__ import annotations

import numpy as np


def rotacion_entre(a, b) -> np.ndarray:
    """Matriz de giro 3 × 3 mínima que lleva la dirección `a` a la dirección `b` (fórmula de Rodrigues)."""
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float) / np.linalg.norm(b)
    v, c = np.cross(a, b), float(np.dot(a, b))
    if c < -1.0 + 1e-9:                                   # sentidos opuestos: giro de 180° sobre un eje normal
        e = np.cross(a, (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0))
        e /= np.linalg.norm(e)
        return 2.0 * np.outer(e, e) - np.eye(3)
    K = np.array(((0.0, -v[2], v[1]), (v[2], 0.0, -v[0]), (-v[1], v[0], 0.0)))
    return np.eye(3) + K + K @ K / (1.0 + c)


def _suave(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hombros(P: np.ndarray) -> tuple[float, float, float]:
    """Estimación del pivote de los hombros de una figura en pose en T o en A (z vertical, brazos a
    lo largo de x): (x_hombro, z_hombro, ángulo del brazo bajo la horizontal en rad)."""
    P = np.asarray(P, float)
    H = np.ptp(P[:, 2])
    ax = np.abs(P[:, 0] - np.median(P[:, 0]))
    span = ax.max()
    manos = P[ax > 0.85 * span]
    # Tronco: semianchura en la cintura (franja de 0.36 H a 0.44 H bajo la cabeza), donde en pose en T
    # o en A no hay brazo cerca del cuerpo
    z_top = P[:, 2].max()
    franja = (P[:, 2] < z_top - 0.36 * H) & (P[:, 2] > z_top - 0.44 * H)
    x_h = float(np.percentile(ax[franja & (ax < 0.6 * span)], 97))
    # Altura del hombro: brazo justo por fuera del tronco
    junto = (ax > x_h + 0.03 * H) & (ax < x_h + 0.08 * H) & (P[:, 2] > z_top - 0.35 * H)
    z_h = float(np.median(P[junto, 2])) if junto.any() else float(np.median(manos[:, 2]))
    phi = float(np.arctan2(z_h - np.median(manos[:, 2]), span - x_h))
    return x_h, z_h, phi


def bajar_brazos_malla(P: np.ndarray, objetivo: float = np.radians(70.0)) -> np.ndarray:
    """Baja los brazos de una malla en pose en T o en A sin esqueleto: los vértices por fuera del
    hombro giran alrededor del eje y del pivote de cada hombro hasta que el brazo queda `objetivo`
    bajo la horizontal, con transición suave en el hombro. Devuelve los vértices nuevos."""
    P = np.asarray(P, float)
    H = np.ptp(P[:, 2])
    x0 = float(np.median(P[:, 0]))
    x_h, z_h, phi = hombros(P)
    giro = objetivo - phi
    d = 0.03 * H
    out = P.copy()
    for lado in (1.0, -1.0):
        u = lado * (P[:, 0] - x0)                            # distancia hacia fuera desde el eje
        bajo_linea = z_h - (u - x_h) * np.tan(phi + np.radians(25.0)) - 0.06 * H
        w = _suave((u - (x_h - d)) / (2 * d)) * (P[:, 2] > bajo_linea) * (u > x_h - d)
        if not w.any():
            continue
        t = lado * giro * w
        dx, dz = P[:, 0] - (x0 + lado * x_h), P[:, 2] - z_h
        c, s = np.cos(t), np.sin(t)
        sel = w > 0
        out[sel, 0] = (x0 + lado * x_h) + dx[sel] * c[sel] + dz[sel] * s[sel]
        out[sel, 2] = z_h - dx[sel] * s[sel] + dz[sel] * c[sel]
    return out


def direccion_brazo(actual, apertura: float = 0.30) -> np.ndarray:
    """Dirección objetivo de un brazo: hacia abajo (−z) con una componente lateral `apertura` en el
    sentido horizontal hacia el que apunta el brazo en reposo."""
    h = np.asarray(actual, float).copy()
    h[2] = 0.0
    n = np.linalg.norm(h)
    lateral = h / n if n > 1e-9 else np.zeros(3)
    d = np.array((0.0, 0.0, -1.0)) + apertura * lateral
    return d / np.linalg.norm(d)


# --- Posado por segmentos ------------------------------------------------------
def _girar(P: np.ndarray, pivote, R: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Gira los puntos alrededor de `pivote` con el eje de R y un ángulo escalado por el peso w ∈ [0, 1]."""
    ang = float(np.arccos(np.clip((np.trace(R) - 1.0) / 2.0, -1.0, 1.0)))
    sel = w > 0
    if ang < 1e-9 or not sel.any():
        return P
    if ang > np.pi - 1e-6:                                  # 180°: eje a partir de R + I
        k = np.linalg.eigh(R + np.eye(3))[1][:, -1]
    else:
        k = np.array((R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1])) / (2.0 * np.sin(ang))
    out = P.copy()
    v = P[sel] - pivote
    a = (w[sel] * ang)[:, None]
    out[sel] = (pivote + v * np.cos(a) + np.cross(k, v) * np.sin(a)
                + k * (v @ k)[:, None] * (1.0 - np.cos(a)))
    return out


def _rot_ejes(yaw: float, cabeceo: float, alabeo: float) -> np.ndarray:
    """Giro en grados: guiñada sobre z (positivo, a la izquierda de la figura), cabeceo sobre x
    (positivo, hacia delante, −y) y alabeo sobre y (positivo, hacia la izquierda de la figura, +x)."""
    a, b, c = np.radians((yaw, cabeceo, alabeo))
    Rz = np.array(((np.cos(a), -np.sin(a), 0), (np.sin(a), np.cos(a), 0), (0, 0, 1)))
    Rx = np.array(((1, 0, 0), (0, np.cos(b), -np.sin(b)), (0, np.sin(b), np.cos(b))))
    Ry = np.array(((np.cos(c), 0, np.sin(c)), (0, 1, 0), (-np.sin(c), 0, np.cos(c))))
    return Rz @ Rx @ Ry


def _vector_cuerpo(v, lado: float) -> np.ndarray:
    """(hacia fuera, hacia delante, hacia arriba) del lado de la figura → (x, y, z) del modelo."""
    o, f, u = v
    d = np.array((lado * o, -f, u), float)
    return d / np.linalg.norm(d)


def articulaciones(P: np.ndarray) -> dict:
    """Pivotes estimados de la figura en reposo."""
    P = np.asarray(P, float)
    H = float(np.ptp(P[:, 2]))
    x0, y0 = float(np.median(P[:, 0])), float(np.median(P[:, 1]))
    x_h, z_h, phi = hombros(P)
    span = float(np.abs(P[:, 0] - x0).max())
    L = (span - x_h) / max(np.cos(phi), 0.3)
    return {"H": H, "x0": x0, "y0": y0, "x_h": x_h, "z_h": z_h, "phi": phi, "L": L,
            "t_codo": 0.45 * L, "z_cuello": z_h + 0.05 * H, "z_cintura": z_h - 0.28 * H}


def posar_malla(P: np.ndarray, pose: dict) -> np.ndarray:
    """Aplica una pose a una figura en reposo (pose en T o en A).

    pose: {"D" / "I": (dirección del brazo, dirección del antebrazo)} para los lados derecho (−x) e
    izquierdo (+x) de la figura, como vectores (hacia fuera, hacia delante, hacia arriba);
    "cabeza" y "tronco": (guiñada, cabeceo, alabeo) en grados."""
    P = np.asarray(P, float)
    j = articulaciones(P)
    H, x0, y0, x_h, z_h, phi, L = (j[k] for k in ("H", "x0", "y0", "x_h", "z_h", "phi", "L"))
    d = 0.03 * H
    out = P.copy()
    for clave, lado in (("D", -1.0), ("I", 1.0)):
        if clave not in pose:
            continue
        piv = np.array((x0 + lado * x_h, y0, z_h))
        dir0 = np.array((lado * np.cos(phi), 0.0, -np.sin(phi)))
        rel = P - piv
        t = rel @ dir0
        r = np.linalg.norm(rel - t[:, None] * dir0, axis=1)
        en_brazo = (lado * (P[:, 0] - x0) > x_h - d) & (r < 0.10 * H) & (t > -d)
        w_b = _suave((t + d) / (2 * d)) * en_brazo
        w_a = _suave((t - j["t_codo"] + d) / (2 * d)) * en_brazo
        d_b = _vector_cuerpo(pose[clave][0], lado)
        d_a = _vector_cuerpo(pose[clave][1], lado)
        R_b = rotacion_entre(dir0, d_b)
        R_a = rotacion_entre(dir0, R_b.T @ d_a)
        out = _girar(out, piv + j["t_codo"] * dir0, R_a, w_a)          # antebrazo en reposo
        out = _girar(out, piv, R_b, w_b)                                 # brazo entero
    if "cabeza" in pose:
        w_c = _suave((P[:, 2] - j["z_cuello"] + d) / (2 * d)) * (np.abs(P[:, 0] - x0) < x_h)
        out = _girar(out, np.array((x0, y0, j["z_cuello"])), _rot_ejes(*pose["cabeza"]), w_c)
    if "tronco" in pose:
        w_t = _suave((P[:, 2] - j["z_cintura"] + 2 * d) / (4 * d))
        out = _girar(out, np.array((x0, y0, j["z_cintura"])), _rot_ejes(*pose["tronco"]), w_t)
    return out


# Poses de la serie (vectores: hacia fuera, hacia delante, hacia arriba; ángulos en grados)
_MANO_CADERA = ((0.55, -0.25, -0.80), (-0.70, 0.45, -0.15))
POSES = {
    # Mano derecha ante la cara y la izquierda en la cadera, tronco echado atrás
    "mano_en_la_cara": {"D": ((0.25, 0.65, -0.15), (-0.45, 0.25, 0.85)), "I": _MANO_CADERA,
                        "cabeza": (15.0, -8.0, 0.0), "tronco": (-15.0, -8.0, 4.0)},
    # Brazo derecho señalando al frente y en alto, puño izquierdo flexionado
    "senala": {"D": ((0.15, 0.85, 0.45), (0.10, 0.85, 0.50)), "I": ((0.75, 0.05, -0.55), (0.10, 0.35, 0.93)),
               "cabeza": (-12.0, 0.0, 0.0), "tronco": (20.0, 0.0, -3.0)},
    # Brazos cruzados sobre el pecho, cabeza ladeada
    "brazos_cruzados": {"D": ((0.20, 0.45, -0.87), (-0.92, 0.35, 0.18)),
                        "I": ((0.20, 0.45, -0.87), (-0.92, 0.42, 0.10)),
                        "cabeza": (-8.0, -5.0, 9.0), "tronco": (0.0, 0.0, -4.0)},
    # Brazo izquierdo en alto con el antebrazo sobre la cabeza, mano derecha al pecho
    "brazo_en_alto": {"I": ((0.25, 0.10, 0.96), (-0.55, 0.15, 0.80)), "D": ((0.25, 0.50, -0.83), (-0.90, 0.40, 0.25)),
                      "cabeza": (10.0, -6.0, -6.0), "tronco": (-20.0, 0.0, 8.0)},
    # Mano derecha al ala del sombrero, izquierda en la cadera, cadera ladeada
    "sombrero": {"D": ((0.60, 0.45, 0.45), (-0.65, 0.25, 0.72)), "I": _MANO_CADERA,
                 "cabeza": (12.0, 5.0, -8.0), "tronco": (15.0, 0.0, -7.0)},
}


# --- Poses por esqueleto (nombres de hueso de Mixamo) -------------------------------
# Direcciones de cada hueso (hacia fuera, hacia delante, hacia arriba) en el marco del cuerpo, del padre
# al hijo. Sentado en un borde: muslos al frente, piernas colgando y manos sobre los muslos.
SENTADO_BORDE = (("UpLeg", (0.10, 1.00, -0.02)), ("Leg", (0.04, 0.12, -1.00)), ("Foot", (0.00, 1.00, -0.40)),
                 ("Arm", (0.18, 0.40, -1.00)), ("ForeArm", (0.02, 1.00, -0.30)), ("Hand", (0.00, 1.00, -0.25)))


def direccion_mundo(v, fuera, delante) -> np.ndarray:
    """(hacia fuera, hacia delante, hacia arriba) → vector del mundo, dados los ejes horizontales
    `fuera` (hacia el lado del hueso) y `delante` de la figura."""
    o, f, u = v
    d = o * np.asarray(fuera, float) + f * np.asarray(delante, float) + u * np.array((0.0, 0.0, 1.0))
    return d / np.linalg.norm(d)
