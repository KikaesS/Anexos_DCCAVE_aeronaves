"""Patrones de suelo y pared (y fondos de póster) dibujados por procedimiento, independientes de Blender.

Los suelos por zonas usan motivos tono sobre tono (motivo_* y tono_sobre_tono, al final del módulo).

Diseño propio inspirado en las dos referencias de color de 04_Modelo_CAD/modelos/interior/referencias_texturas
(rombos magenta con filete dorado sobre berenjena; emblemas rojos con contorno negro sobre azul).
No se copia ningún píxel ni motivo de ellas: los emblemas llevan un engranaje con reloj, alusivo a
«Made in Heaven». Todas las funciones devuelven imágenes RGB en [0, 1] (espacio sRGB), con la fila 0
abajo como en Blender, y las teselas se repiten sin costura.
"""

from __future__ import annotations

import numpy as np

BERENJENA = np.array((0.20, 0.12, 0.19))
MAGENTA = np.array((0.60, 0.14, 0.54))
MAGENTA_OSCURO = np.array((0.30, 0.07, 0.26))
ORO = np.array((0.82, 0.63, 0.22))
AZUL = np.array((0.15, 0.21, 0.50))
ROJO = np.array((0.88, 0.15, 0.35))
NEGRO = np.array((0.05, 0.05, 0.07))
CREMA = np.array((0.95, 0.91, 0.80))
# Variantes sobrias (suelo y pared): mismos motivos, contraste bajo
SOBRIO_SUELO = {"fondo": np.array((0.22, 0.18, 0.21)), "rombo": np.array((0.29, 0.21, 0.27)),
                "orla": np.array((0.25, 0.19, 0.23)), "filete": np.array((0.47, 0.40, 0.29))}
SOBRIO_PARED = {"fondo": np.array((0.74, 0.72, 0.68)), "ovalo": np.array((0.68, 0.64, 0.62)),
                "contorno": np.array((0.64, 0.60, 0.58)), "motivo": np.array((0.62, 0.58, 0.56))}


def _coords(n: int, m: int | None = None, sobre: int = 2):
    """Coordenadas (u, v) en [0, 1) del centro de cada submuestra (sobremuestreo `sobre` × `sobre`)."""
    m = n if m is None else m
    u = (np.arange(n * sobre) + 0.5) / (n * sobre)
    v = (np.arange(m * sobre) + 0.5) / (m * sobre)
    return np.meshgrid(u, v, indexing="xy")


def _reducir(img: np.ndarray, sobre: int) -> np.ndarray:
    """Media por bloques de sobre × sobre (antialias)."""
    h, w = img.shape[0] // sobre, img.shape[1] // sobre
    return img.reshape(h, sobre, w, sobre, -1).mean((1, 3))


def _mezclar(img, mascara, color):
    img[mascara] = color


def rombos(n: int = 1024, celdas: int = 4, sobre: int = 2, sobrio: bool = False) -> np.ndarray:
    """Arlequinado: rombos magenta con rayado fino y orla oscura dentada, alternos con rombos lisos
    berenjena, separados por un filete dorado. sobrio: tonos apagados, sin rayado y filete fino."""
    U, V = _coords(n, sobre=sobre)
    a, b = celdas * (U + V), celdas * (U - V)
    fa, fb = a - np.floor(a), b - np.floor(b)
    par = (np.floor(a) + np.floor(b)) % 2 == 0
    d = np.maximum(np.abs(fa - 0.5), np.abs(fb - 0.5))             # 0 en el centro, 0.5 en el borde
    t = np.arctan2(fb - 0.5, fa - 0.5)
    img = np.empty(U.shape + (3,))
    if sobrio:
        c = SOBRIO_SUELO
        img[:] = c["fondo"]
        img[par & (d < 0.40)] = c["rombo"]
        _mezclar(img, par & (d >= 0.40) & (d < 0.43), c["orla"])
        _mezclar(img, d > 0.485, c["filete"])
        return _reducir(img, sobre)
    img[:] = BERENJENA
    raya = 0.88 + 0.12 * np.sin(2 * np.pi * 14 * (fa - fb))
    interior = par & (d < 0.36 + 0.012 * np.sign(np.sin(24 * t)))
    img[interior] = MAGENTA * raya[interior, None]
    _mezclar(img, par & (d >= 0.36 + 0.012 * np.sign(np.sin(24 * t))) & (d < 0.41), MAGENTA_OSCURO)
    _mezclar(img, d > 0.465, ORO)
    return _reducir(img, sobre)


def emblemas(n: int = 1024, columnas: int = 4, filas: int = 4, sobre: int = 2, sobrio: bool = False) -> np.ndarray:
    """Óvalos rojos con contorno negro, al tresbolillo, sobre azul; dentro, un engranaje y un reloj.
    sobrio: el mismo dibujo en tonos piedra de contraste bajo (tono sobre tono)."""
    U, V = _coords(n, sobre=sobre)
    img = np.empty(U.shape + (3,))
    fondo_, negro_, rojo_ = AZUL, NEGRO, ROJO
    if sobrio:
        fondo_, negro_, rojo_ = SOBRIO_PARED["fondo"], SOBRIO_PARED["contorno"], SOBRIO_PARED["ovalo"]
    img[:] = fondo_
    x, y = U * columnas, V * filas
    j = np.floor(y)
    x = x - 0.5 * (j % 2)                                          # filas alternas desplazadas media celda
    cx, cy = x - np.floor(x) - 0.5, y - j - 0.5
    rx, ry = 0.30, 0.38
    q = np.hypot(cx / rx, cy / ry)
    _mezclar(img, q < 1.0, negro_)
    _mezclar(img, q < 0.86, rojo_)
    r, t = np.hypot(cx, cy), np.arctan2(cy, cx)
    dientes = 0.165 + 0.035 * (np.cos(8 * t) > 0.2)
    _mezclar(img, (r < dientes) & (r > 0.105), negro_ if not sobrio else SOBRIO_PARED["motivo"])             # engranaje
    # Esfera del reloj: agujas a las 10:10 y eje central
    for ang, largo in ((np.pi / 2 + np.pi / 3, 0.075), (np.pi / 2 - np.pi / 3 * 1.0 + 0.0, 0.095)):
        ux, uy = np.cos(ang), np.sin(ang)
        s = cx * ux + cy * uy
        dist = np.abs(-cx * uy + cy * ux)
        _mezclar(img, (s > 0) & (s < largo) & (dist < 0.012), negro_ if not sobrio else SOBRIO_PARED["motivo"])
    _mezclar(img, r < 0.02, negro_ if not sobrio else SOBRIO_PARED["motivo"])
    return _reducir(img, sobre)


def fondo_reloj(ancho: int, alto: int, sobre: int = 2) -> np.ndarray:
    """Fondo de póster: rayos de velocidad violetas alrededor de una esfera de reloj con marcas
    horarias y agujas adelantadas."""
    U, V = _coords(ancho, alto, sobre)
    asp = alto / ancho
    cx, cy = U - 0.5, (V - 0.58) * asp
    r, t = np.hypot(cx, cy), np.arctan2(cy, cx)
    img = np.empty(U.shape + (3,))
    claro = (np.sin(36 * t) > 0)
    img[:] = np.where(claro[..., None], MAGENTA_OSCURO, BERENJENA)
    R = 0.36
    _mezclar(img, r < R + 0.025, ORO)
    _mezclar(img, r < R, CREMA)
    marca = (np.abs(((t + np.pi) / (2 * np.pi) * 12 + 0.5) % 1 - 0.5) < 0.06) & (r > R * 0.80) & (r < R * 0.95)
    _mezclar(img, marca, NEGRO)
    for ang, largo, grueso in ((np.radians(60), 0.20, 0.012), (np.radians(-20), 0.30, 0.008)):
        ux, uy = np.cos(ang), np.sin(ang)
        s = cx * ux + cy * uy
        _mezclar(img, (s > -0.03) & (s < largo) & (np.abs(-cx * uy + cy * ux) < grueso), NEGRO)
    _mezclar(img, r < 0.018, ORO)
    return _reducir(img, sobre)


# --- Suelos por zonas: motivos tono sobre tono ------------------------------------
# Cada motivo es una máscara en [-1, 1] (0 = fondo, −1 = trazo oscuro, +1 = trazo claro) que
# tono_sobre_tono() convierte en una imagen alrededor del color base de la zona. Diseño propio,
# inspirado en las referencias jojo_gotas_negro_blanco, jojo_circulos_cruces_lila y
# jojo_cuadrados_naranja de 04_Modelo_CAD/modelos/interior/referencias_texturas; no se copia ningún píxel.

def _celda(U, V, n: int, tresbolillo: bool = False):
    """Coordenadas locales (cx, cy) en [−0.5, 0.5) e índices (i, j) de una rejilla de n × n celdas."""
    x, y = U * n, V * n
    j = np.floor(y)
    if tresbolillo:
        x = x - 0.5 * (j % 2)
    i = np.floor(x)
    return x - i - 0.5, y - j - 0.5, i, j


def motivo_gotas(n: int = 1024, celdas: int = 8, sobre: int = 2) -> np.ndarray:
    """Gotas al tresbolillo: cabeza redonda arriba y cola afilada hacia abajo (trazo oscuro)."""
    U, V = _coords(n, sobre=sobre)
    cx, cy, _, _ = _celda(U, V, celdas, tresbolillo=True)
    r_cab = 0.13
    cabeza = np.hypot(cx, cy - 0.12) < r_cab
    t = (0.12 - cy) / 0.42                                          # 0 en la cabeza, 1 en la punta
    cola = (t > 0) & (t < 1) & (np.abs(cx) < r_cab * np.clip(1 - t, 0, 1) ** 1.6)
    m = np.zeros(U.shape)
    m[cabeza | cola] = -1.0
    return _reducir(m[..., None], sobre)[..., 0]


def motivo_circulos_cruces(n: int = 1024, celdas: int = 8, sobre: int = 2) -> np.ndarray:
    """Damero de aros y cruces griegas (trazo oscuro)."""
    U, V = _coords(n, sobre=sobre)
    cx, cy, i, j = _celda(U, V, celdas)
    aro = (i + j) % 2 == 0
    r = np.hypot(cx, cy)
    g = 0.055
    m = np.zeros(U.shape)
    m[aro & (np.abs(r - 0.24) < g)] = -1.0
    cruz = ~aro & (((np.abs(cx) < g) & (np.abs(cy) < 0.30)) | ((np.abs(cy) < g) & (np.abs(cx) < 0.30)))
    m[cruz] = -1.0
    return _reducir(m[..., None], sobre)[..., 0]


def motivo_cuadrados(n: int = 1024, celdas: int = 4, sobre: int = 2) -> np.ndarray:
    """Damero de cuadrados claros con sombra oscura desplazada y filete interior, alternos con
    cuadrados oscuros pequeños."""
    U, V = _coords(n, sobre=sobre)
    cx, cy, i, j = _celda(U, V, celdas)
    grande = (i + j) % 2 == 0
    m = np.zeros(U.shape)
    sombra = grande & (np.abs(cx + 0.04) < 0.30) & (np.abs(cy + 0.04) < 0.30)
    m[sombra] = -1.0
    cuad = grande & (np.abs(cx) < 0.28) & (np.abs(cy) < 0.28)
    m[cuad] = 1.0
    filete = grande & (np.maximum(np.abs(cx), np.abs(cy)) > 0.15) & (np.maximum(np.abs(cx), np.abs(cy)) < 0.17)
    m[filete] = -0.6
    m[~grande & (np.abs(cx) < 0.14) & (np.abs(cy) < 0.14)] = -1.0
    return _reducir(m[..., None], sobre)[..., 0]


def motivo_rombos(n: int = 1024, celdas: int = 4, sobre: int = 2) -> np.ndarray:
    """Arlequinado: rombos alternos algo más oscuros y filete claro entre rombos."""
    U, V = _coords(n, sobre=sobre)
    a, b = celdas * (U + V), celdas * (U - V)
    fa, fb = a - np.floor(a), b - np.floor(b)
    par = (np.floor(a) + np.floor(b)) % 2 == 0
    d = np.maximum(np.abs(fa - 0.5), np.abs(fb - 0.5))
    m = np.zeros(U.shape)
    m[par & (d < 0.40)] = -0.7
    m[d > 0.48] = 1.0
    return _reducir(m[..., None], sobre)[..., 0]


def motivo_emblemas(n: int = 1024, columnas: int = 4, filas: int = 4, sobre: int = 2) -> np.ndarray:
    """Óvalos al tresbolillo con contorno oscuro y engranaje claro."""
    U, V = _coords(n, sobre=sobre)
    x, y = U * columnas, V * filas
    j = np.floor(y)
    x = x - 0.5 * (j % 2)
    cx, cy = x - np.floor(x) - 0.5, y - j - 0.5
    q = np.hypot(cx / 0.30, cy / 0.38)
    m = np.zeros(U.shape)
    m[q < 1.0] = -1.0
    m[q < 0.86] = -0.5
    r, t = np.hypot(cx, cy), np.arctan2(cy, cx)
    m[(r < 0.165 + 0.035 * (np.cos(8 * t) > 0.2)) & (r > 0.105)] = 0.6
    return _reducir(m[..., None], sobre)[..., 0]


MOTIVOS = {"gotas": motivo_gotas, "circulos_cruces": motivo_circulos_cruces,
           "cuadrados": motivo_cuadrados, "rombos": motivo_rombos, "emblemas": motivo_emblemas}


def hex_a_rgb(h: str) -> np.ndarray:
    """'#rrggbb' → RGB sRGB en [0, 1]."""
    h = h.lstrip("#")
    return np.array([int(h[k:k + 2], 16) for k in (0, 2, 4)]) / 255.0


def srgb_a_lineal(c: np.ndarray) -> np.ndarray:
    """Conversión sRGB → lineal (IEC 61966-2-1)."""
    c = np.asarray(c, dtype=float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def tono_sobre_tono(mascara: np.ndarray, base, contraste: float = 0.12, saturacion: float = 0.85) -> np.ndarray:
    """Imagen sRGB alrededor del color base: el fondo (máscara 0) conserva el tono de la clave, algo
    desaturado (saturacion < 1), y los trazos varían su brillo un ±contraste relativo."""
    base = hex_a_rgb(base) if isinstance(base, str) else np.asarray(base, dtype=float)
    gris = base.mean()
    fondo = gris + saturacion * (base - gris)
    img = fondo * (1.0 + contraste * mascara[..., None])
    return np.clip(img, 0.0, 1.0)


def mosaico(tesela: np.ndarray, nx: int, ny: int) -> np.ndarray:
    """Repite una tesela nx × ny veces."""
    return np.tile(tesela, (ny, nx, 1))


def oscurecer_hacia_abajo(img: np.ndarray, minimo: float = 0.35) -> np.ndarray:
    """Degradado vertical (más oscuro abajo) para dejar sitio al rótulo de un póster."""
    k = np.linspace(minimo, 1.0, img.shape[0])[:, None, None]
    return img * k
