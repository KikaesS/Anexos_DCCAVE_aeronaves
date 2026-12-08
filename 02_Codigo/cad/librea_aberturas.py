"""Ventanas y puertas pintadas en la librea, independiente de Blender.

Las aberturas se describen en coordenadas de la piel (x de mundo, z) y se muestrean en una rejilla
fina; el montaje proyecta cada muestra sobre la piel, lee su UV y la pinta en la textura con estampar().
"""

from __future__ import annotations

import numpy as np

# Ventana exterior: luz visible de 0.24 × 0.34 m con radio de 0.08 m y marco de 0.025 m (criterio de
# modelado, menor que el hueco de 0.30 × 0.42 m del revestimiento interior)
VENTANA_EXT = (0.24, 0.34, 0.08)
MARCO_VENTANA = 0.025
ANCHO_JUNTA = 0.025                       # trazo del contorno de puertas
COLOR_CRISTAL = (0.06, 0.08, 0.12, 1.0)
COLOR_MARCO = (0.78, 0.79, 0.80, 1.0)
COLOR_JUNTA = (0.18, 0.18, 0.20, 1.0)


def dentro_redondeado(P: np.ndarray, a: float, b: float, r: float) -> np.ndarray:
    """Puntos P (n, 2), relativos al centro, dentro del rectángulo de semilados a, b y radio de esquina r."""
    q = np.abs(P) - (np.array((a, b)) - r)
    return np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(q.max(1), 0.0) <= r + 1e-12


def rejilla(a: float, b: float, paso: float) -> np.ndarray:
    """Rejilla de puntos que cubre el rectángulo [-a, a] × [-b, b]."""
    u = np.arange(-a, a + paso / 2, paso)
    v = np.arange(-b, b + paso / 2, paso)
    U, V = np.meshgrid(u, v, indexing="ij")
    return np.column_stack([U.ravel(), V.ravel()])


def muestras_ventana(ancho: float, alto: float, r: float, marco: float, paso: float):
    """Muestras (n, 2) de una ventana centrada en el origen y máscara de las que caen en el marco."""
    a, b = ancho / 2 + marco, alto / 2 + marco
    P = rejilla(a, b, paso)
    P = P[dentro_redondeado(P, a, b, r + marco)]
    en_marco = ~dentro_redondeado(P, ancho / 2, alto / 2, r)
    return P, en_marco


def muestras_contorno(x0: float, x1: float, z0: float, z1: float, r: float, ancho: float, paso: float) -> np.ndarray:
    """Muestras (n, 2) del trazo de anchura `ancho` centrado en el contorno de un rectángulo redondeado."""
    c = np.array((0.5 * (x0 + x1), 0.5 * (z0 + z1)))
    a, b = 0.5 * (x1 - x0), 0.5 * (z1 - z0)
    h = ancho / 2
    P = rejilla(a + h, b + h, paso)
    fuera_int = ~dentro_redondeado(P, a - h, b - h, max(r - h, 0.0))
    dentro_ext = dentro_redondeado(P, a + h, b + h, r + h)
    return P[fuera_int & dentro_ext] + c


def estampar(img: np.ndarray, uv: np.ndarray, color, radio_px: int = 0) -> None:
    """Pinta en img (alto, ancho, 4), origen abajo como en Blender, los texeles de las UV dadas."""
    h, w = img.shape[:2]
    px = np.clip((np.mod(uv[:, 0], 1.0) * w).astype(int), 0, w - 1)
    py = np.clip((np.mod(uv[:, 1], 1.0) * h).astype(int), 0, h - 1)
    for dx in range(-radio_px, radio_px + 1):
        for dy in range(-radio_px, radio_px + 1):
            img[np.clip(py + dy, 0, h - 1), np.clip(px + dx, 0, w - 1)] = color


def completar_fila(xs, s_desde: float, s_fin: float, paso: float, x_proa: float) -> list[float]:
    """Completa una fila de ventanas (x de mundo, s = x_proa − x) entre las estaciones s_desde y s_fin:
    reparte con paso uniforme, no mayor que `paso`, los huecos mayores que 1.5 pasos y prolonga la
    fila hasta s_fin. Los huecos delante de s_desde (puertas, salidas) no se tocan."""
    s = sorted(x_proa - np.asarray(xs, float))
    out = list(s)
    for s0, s1 in zip(s[:-1], s[1:]):
        if s0 >= s_desde and s1 - s0 > 1.5 * paso:
            n = int(np.ceil((s1 - s0) / paso))
            out += list(np.linspace(s0, s1, n + 1)[1:-1])
    k = s[-1]
    while k + paso <= s_fin + 1e-9:
        k += paso
        out.append(k)
    return sorted(x_proa - np.array(out))


def clasificar_ventana(xw: float, x_puertas, semiancho_puerta: float, semiancho_ventana: float) -> str:
    """'puerta' si la ventana cae en la hoja de una puerta (ventanilla de la hoja), 'tapada' si la
    pisaría el contorno de la puerta y 'libre' en otro caso."""
    d = min((abs(xw - xd) for xd in x_puertas), default=np.inf)
    if d < semiancho_puerta:
        return "puerta"
    if d < semiancho_puerta + semiancho_ventana + 0.06:
        return "tapada"
    return "libre"
