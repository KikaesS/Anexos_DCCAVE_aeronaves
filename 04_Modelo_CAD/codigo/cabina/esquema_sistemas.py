"""Esquema de los sistemas de misión del capítulo 11, en SVG editable con el estilo de la memoria.

(a) Situación en el avión: silueta lateral del CAD (render_silueta.py), cubiertas, puertas,
radomo dorsal con los dos terminales SATCOM, antenas de pala VHF/UHF, antena HF, receptáculo
de reabastecimiento y los dos volúmenes apantallados.
(b) Enlaces y redes: antenas, volúmenes apantallados, potencia y refrigeración y redes
segregadas.

El SVG se escribe a mano con la misma estructura que las figuras de Affinity de la memoria
(4_mision_conops/modos_operacion.svg): grupos con nombre, cajas como trazados redondeados,
flechas como línea más punta triangular y texto Times New Roman de 12 y 14 px. Sin SVG
anidados ni identificadores repetidos, para que Affinity lo abra sin problemas.

Salida: 01_Memoria/figuras/11_fuselaje/fig_5_sistemas.svg y copia en 04_Editables.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(_RP("02_Codigo") / "cad"))

import distribucion as d  # noqa: E402
import radomo_dorsal as rd  # noqa: E402

RAIZ = _RP("")
VISTAS = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "vistas"
INFORME_CAD = RAIZ / "07_CAD" / "interior" / "informe_montaje_af1.json"
DESTINO = RAIZ / "01_Memoria" / "figuras" / "11_fuselaje" / "fig_5_sistemas.svg"
EDITABLE = RAIZ / "04_Editables" / "propuesta_cabina" / "fig_5_sistemas.svg"

# Estilo de las figuras de la memoria
TINTA = "rgb(58,58,58)"
GRIS_TX = "rgb(85,85,85)"
GRIS_LN = "rgb(160,160,160)"
VERDE = "rgb(61,125,18)"
VERDE_CLARO = "rgb(238,247,230)"
GRIS_RADOMO = "rgb(217,217,217)"
FUENTE = "font-family:'TimesNewRomanPSMT', 'Times New Roman', serif"
ANCHO = 640.0

# Situación (estaciones del documento, m; z de mundo, m)
Z_SUELO = {"superior": 2.85, "principal": 0.275, "inferior": -1.80}
TECHO_SUPERIOR = 4.75
TECHO_BODEGA = -0.12
S_RECEPTACULO = 3.5                 # 07_Comprobaciones/codigo/verificacion_md2/md2_final.py


def _zona(nombre: str) -> tuple[float, float]:
    z = next(z for z in d.ZONAS if z.nombre == nombre)
    return z.x0, z.x1


COMUNICACIONES = _zona("Centro de comunicaciones")
BODEGA_C3 = _zona("Bodega delantera: equipos C3")
RADOMO = rd.S_DOC


@dataclass(frozen=True)
class Antena:
    nombre: str
    tipo: str              # "satcom_aehf", "satcom_banda_ancha", "vhf_uhf", "hf"
    s: tuple[float, float]
    z: tuple[float, float]


# Antenas previstas (encargo al CAD); si el informe del CAD trae la clave «antenas», mandan
# las cotas del CAD
ANTENAS_PREVISTAS = (
    Antena("SATCOM_AEHF", "satcom_aehf", (12.9, 14.1), (5.30, 5.62)),
    Antena("SATCOM_KuKa", "satcom_banda_ancha", (17.4, 18.6), (5.30, 5.55)),
    Antena("Antena_VHF_UHF_D1", "vhf_uhf", (44.8, 45.3), (4.12, 4.40)),
    Antena("Antena_VHF_UHF_D2", "vhf_uhf", (48.4, 48.9), (4.18, 4.54)),
    Antena("Antena_VHF_UHF_D3", "vhf_uhf", (57.4, 57.7), (4.18, 4.46)),
    Antena("Antena_VHF_UHF_V1", "vhf_uhf", (19.3, 19.8), (-2.87, -2.51)),
    Antena("Antena_VHF_UHF_V2", "vhf_uhf", (49.6, 50.1), (-2.78, -2.41)),
    Antena("Antena_HF", "hf", (69.2, 70.6), (13.03, 13.13)),
)


def _tipo(nombre: str, tipo: str) -> str:
    t = f"{nombre} {tipo}".lower()
    if "aehf" in t:
        return "satcom_aehf"
    if "satcom" in t or "kuka" in t or "ku/ka" in t:
        return "satcom_banda_ancha"
    if "hf" in t and "vhf" not in t and "uhf" not in t:
        return "hf"
    return "vhf_uhf"


def antenas() -> tuple[Antena, ...]:
    """Antenas del informe del CAD si ya están modeladas; si no, las previstas."""
    try:
        datos = json.loads(INFORME_CAD.read_text(encoding="utf-8")).get("antenas")
    except (OSError, ValueError):
        datos = None
    if not datos:
        return ANTENAS_PREVISTAS
    if isinstance(datos, dict):
        datos = datos.get("objetos", list(datos.values()))
    out = []
    for a in datos:
        caja = a.get("caja_mundo", {})
        z = (caja["min"][2], caja["max"][2]) if caja else tuple(a.get("z_m", a.get("z", (0.0, 0.0))))
        out.append(Antena(a["nombre"], _tipo(a["nombre"], a.get("tipo", "")),
                          tuple(a["s_documento_m"]), tuple(z)))
    return tuple(out)


# ---------------------------------------------------------------------------
# Primitivas SVG con la estructura de Affinity
# ---------------------------------------------------------------------------
class Lienzo:
    def __init__(self) -> None:
        self.partes: list[str] = []
        self._ids: set[str] = set()

    def id(self, base: str) -> str:
        i, n = base, 2
        while i in self._ids:
            i, n = f"{base}_{n}", n + 1
        self._ids.add(i)
        return i

    def abrir(self, base: str) -> None:
        self.partes.append(f'<g id="{self.id(base)}">')

    def cerrar(self) -> None:
        self.partes.append("</g>")

    def add(self, s: str) -> None:
        self.partes.append(s)

    def svg(self, alto: float) -> str:
        cab = (f'<svg width="100%" height="100%" viewBox="0 0 {ANCHO:g} {alto:.1f}" version="1.1" '
               'xmlns="http://www.w3.org/2000/svg" xml:space="preserve" '
               'style="fill-rule:evenodd;clip-rule:evenodd;stroke-linejoin:round;">')
        cuerpo = "\n".join(self.partes).replace('height="ALTO"', f'height="{alto:.1f}"')
        return '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n' + cab + "\n" + cuerpo + "\n</svg>\n"


def _f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def ruta(pts) -> str:
    return "M" + "L".join(f"{_f(x)},{_f(y)}" for x, y in pts)


def texto(L: Lienzo, x, y, lineas, tam=12, color=GRIS_TX, ancla="start", interlinea=None) -> None:
    lineas = [lineas] if isinstance(lineas, str) else list(lineas)
    dy = interlinea or tam * 1.08
    L.add("<g>")
    for k, t in enumerate(lineas):
        if t:
            L.add(f'<text x="{_f(x)}" y="{_f(y + k * dy)}" text-anchor="{ancla}" '
                  f'style="{FUENTE};font-size:{tam}px;fill:{color};">{escape(t)}</text>')
    L.add("</g>")


def caja_ruta(x, y, w, h, r=6.0) -> str:
    c = 0.5523 * r
    return (f"M{_f(x + r)},{_f(y)}L{_f(x + w - r)},{_f(y)}"
            f"C{_f(x + w - r + c)},{_f(y)} {_f(x + w)},{_f(y + r - c)} {_f(x + w)},{_f(y + r)}"
            f"L{_f(x + w)},{_f(y + h - r)}"
            f"C{_f(x + w)},{_f(y + h - r + c)} {_f(x + w - r + c)},{_f(y + h)} {_f(x + w - r)},{_f(y + h)}"
            f"L{_f(x + r)},{_f(y + h)}"
            f"C{_f(x + r - c)},{_f(y + h)} {_f(x)},{_f(y + h - r + c)} {_f(x)},{_f(y + h - r)}"
            f"L{_f(x)},{_f(y + r)}"
            f"C{_f(x)},{_f(y + r - c)} {_f(x + r - c)},{_f(y)} {_f(x + r)},{_f(y)}Z")


def caja(L: Lienzo, nombre, x, y, w, h, titulo, detalle=(), resalte=False, discontinua=False):
    L.abrir(nombre)
    fill, stroke = (VERDE_CLARO, VERDE) if resalte else ("white", TINTA)
    guion = ";stroke-dasharray:4,3" if discontinua else ""
    L.add(f'<path d="{caja_ruta(x, y, w, h)}" style="fill:{fill};stroke:{stroke};'
          f'stroke-width:1.2px{guion};"/>')
    titulo = [titulo] if isinstance(titulo, str) else list(titulo)
    detalle = [detalle] if isinstance(detalle, str) else list(detalle)
    alto_txt = 14.9 * len(titulo) + 13.2 * len(detalle)
    y0 = y + 0.5 * h - 0.5 * alto_txt + 10.5
    texto(L, x + w / 2, y0, titulo, 14, TINTA, "middle", interlinea=14.9)
    if detalle:
        texto(L, x + w / 2, y0 + 14.9 * len(titulo), detalle, 12, GRIS_TX, "middle",
              interlinea=13.2)
    L.cerrar()


def punta(L: Lienzo, a, b, color=TINTA, largo=8.0, media=3.5) -> None:
    """Punta triangular en b, orientada de a a b (como las flechas de Affinity)."""
    (ax, ay), (bx, by) = a, b
    ux, uy = bx - ax, by - ay
    n = float(np.hypot(ux, uy))
    ux, uy = ux / n, uy / n
    px, py = -uy, ux
    c = (bx - largo * ux, by - largo * uy)
    pts = [(bx, by), (c[0] + media * px, c[1] + media * py), (c[0] - media * px, c[1] - media * py)]
    L.add(f'<path d="{ruta(pts)}Z" style="fill:{color};fill-rule:nonzero;"/>')


def flecha(L: Lienzo, nombre, pts, doble=False, color=TINTA, ancho=1.0, largo=8.0,
           media=3.5) -> None:
    """Flecha recta u ortogonal: trazado de la línea y una o dos puntas."""
    L.abrir(nombre)
    L.add(f'<path d="{ruta(pts)}" style="fill:none;fill-rule:nonzero;stroke:{color};'
          f'stroke-width:{ancho}px;"/>')
    punta(L, pts[-2], pts[-1], color, largo, media)
    if doble:
        punta(L, pts[1], pts[0], color, largo, media)
    L.cerrar()


def marco(L: Lienzo, nombre, x, y, w, h, rotulo, x_rotulo=None) -> None:
    L.abrir(nombre)
    L.add(f'<path d="{caja_ruta(x, y, w, h, 8)}" style="fill:none;stroke:{GRIS_TX};'
          'stroke-width:0.8px;stroke-dasharray:4,3;"/>')
    texto(L, x_rotulo if x_rotulo is not None else x + 8, y + 14, rotulo, 12, GRIS_TX)
    L.cerrar()


# ---------------------------------------------------------------------------
# (a) Situación en el avión
# ---------------------------------------------------------------------------
@dataclass
class Escala:
    s0: float
    z1: float
    k: float
    x0: float
    y0: float

    def __call__(self, s, z):
        return (self.x0 + (s - self.s0) * self.k, self.y0 + (self.z1 - z) * self.k)


def silueta() -> tuple[list[np.ndarray], np.ndarray, list[float]]:
    """Contornos (s, z) de la silueta lateral del CAD, simplificados, y su máscara."""
    import matplotlib.pyplot as plt
    from contourpy import contour_generator
    from scipy import ndimage
    from shapely.geometry import Polygon

    meta = json.loads((VISTAS / "silueta_perfil.json").read_text(encoding="utf-8"))
    img = plt.imread(VISTAS / meta["archivo"])
    s0, s1, z0, z1 = meta["extent"]
    m = ndimage.binary_fill_holes(img[..., 3] > 0.5)
    suave = ndimage.gaussian_filter(m.astype(float), 1.2)
    filas, cols = m.shape
    out = []
    for c in contour_generator(z=np.pad(suave, 1)).lines(0.5):
        if len(c) < 50:
            continue
        s = s0 + (c[:, 0] - 0.5) / cols * (s1 - s0)
        z = z1 - (c[:, 1] - 0.5) / filas * (z1 - z0)
        p = Polygon(np.c_[s, z]).buffer(0).simplify(0.03)
        out += [np.asarray(g.exterior.coords) for g in getattr(p, "geoms", [p]) if g.area > 1.0]
    return out, m.astype(float), meta["extent"]


def z_dorso(m: np.ndarray, extent, s: float) -> float:
    s0, s1, z0, z1 = extent
    col = int(round((s - s0) / (s1 - s0) * m.shape[1]))
    filas = np.nonzero(m[:, col] > 0.5)[0]
    return z1 - filas.min() / m.shape[0] * (z1 - z0)


def z_vientre(m: np.ndarray, extent, s: float) -> float:
    s0, s1, z0, z1 = extent
    col = int(round((s - s0) / (s1 - s0) * m.shape[1]))
    filas = np.nonzero(m[:, col] > 0.5)[0]
    return z1 - (filas.max() + 1) / m.shape[0] * (z1 - z0)


def borde_ataque_deriva(m: np.ndarray, extent, z: float) -> float:
    s0, s1, z0, z1 = extent
    fila = int(round((z1 - z) / (z1 - z0) * m.shape[0]))
    cols = np.nonzero(m[fila] > 0.5)[0]
    return s0 + cols.min() / m.shape[1] * (s1 - s0)


def puertas() -> list[tuple[float, float, float, float]]:
    try:
        lib = json.loads(INFORME_CAD.read_text(encoding="utf-8"))["librea"]["puertas"]
    except (OSError, KeyError, ValueError):
        return []
    # Solo las puertas de pasaje de la cubierta principal
    return [(p["s_delantero"], p["s_trasero"], p["z_umbral"], p["z_dintel"]) for p in lib
            if abs(p["z_umbral"] - Z_SUELO["principal"]) < 0.1]


def rotulo(L: Lienzo, nombre, lineas, pos, destinos, ancla="start") -> None:
    """Rótulo con flechas rectas hasta los elementos (como en la figura de reabastecimiento)."""
    L.abrir(nombre)
    lineas = [lineas] if isinstance(lineas, str) else list(lineas)
    x, y = pos
    texto(L, x, y, lineas, 12, TINTA, ancla, interlinea=13)
    ancho_txt = 5.5 * max(len(t) for t in lineas)
    xi = {"start": x, "middle": x - ancho_txt / 2, "end": x - ancho_txt}[ancla]
    for dx, dy in destinos:
        xs = float(np.clip(dx, xi + 4, xi + ancho_txt - 4))
        ys = y + 4 + 13 * (len(lineas) - 1) if dy > y else y - 11
        L.add(f'<path d="{ruta([(xs, ys), (dx, dy)])}" style="fill:none;stroke:{TINTA};'
              'stroke-width:0.8px;"/>')
        punta(L, (xs, ys), (dx, dy), TINTA, 6.0, 2.6)
    L.cerrar()


def panel_situacion(L: Lienzo, y_ini: float) -> float:
    contornos, m, ext = silueta()
    E = Escala(s0=-1.0, z1=14.5, k=(ANCHO - 40) / 79.0, x0=20.0, y0=y_ini + 24)
    texto(L, 0, y_ini + 12, "(a)", 14, TINTA)

    L.abrir("Avion")
    for c in contornos:
        L.add(f'<path d="{ruta([E(s, z) for s, z in c])}Z" style="fill:white;stroke:{TINTA};'
              'stroke-width:1px;"/>')
    for cub, (a, b) in (("principal", (2.0, 63.9)), ("superior", (4.5, 22.6)),
                        ("inferior", (8.1, 54.2))):
        L.add(f'<path d="{ruta([E(a, Z_SUELO[cub]), E(b, Z_SUELO[cub])])}" '
              f'style="fill:none;stroke:{GRIS_LN};stroke-width:0.6px;stroke-dasharray:3,2;"/>')
    for a, b, za, zb in puertas():
        x0, y0 = E(a, zb)
        x1, y1 = E(b, za)
        L.add(f'<path d="{caja_ruta(x0, y0, x1 - x0, y1 - y0, 1.5)}" '
              f'style="fill:none;stroke:{GRIS_LN};stroke-width:0.6px;"/>')
    L.cerrar()

    L.abrir("Volumenes_apantallados")
    for nombre, (a, b), (za, zb) in (("Situacion_comunicaciones", COMUNICACIONES,
                                      (Z_SUELO["superior"], TECHO_SUPERIOR)),
                                     ("Situacion_bodega_C3", BODEGA_C3, (Z_SUELO["inferior"], TECHO_BODEGA))):
        x0, y0 = E(a, zb)
        x1, y1 = E(b, za)
        L.add(f'<rect id="{L.id(nombre)}" x="{_f(x0)}" y="{_f(y0)}" width="{_f(x1 - x0)}" '
              f'height="{_f(y1 - y0)}" style="fill:{VERDE_CLARO};stroke:{VERDE};stroke-width:1px;"/>')
    L.cerrar()

    # Radomo con su perfil (radomo_dorsal.perfil) sobre la piel
    L.abrir("Radomo")
    u = np.linspace(0, 1, 60)
    s = RADOMO[0] + u * (RADOMO[1] - RADOMO[0])
    zp = np.array([z_dorso(m, ext, si) for si in s])
    zs = zp + rd.ALTO_M * rd.perfil(u)
    pts = [E(a, b) for a, b in zip(s, zs)] + [E(a, b) for a, b in zip(s[::-1], zp[::-1])]
    L.add(f'<path d="{ruta(pts)}Z" style="fill:{GRIS_RADOMO};stroke:{TINTA};stroke-width:0.8px;"/>')
    L.cerrar()

    ants = antenas()
    L.abrir("Antenas")
    for a in ants:
        sc = 0.5 * sum(a.s)
        if a.tipo.startswith("satcom"):
            zb = z_dorso(m, ext, sc)
            x0, y0 = E(a.s[0], zb + 0.32)
            x1, y1 = E(a.s[1], zb + 0.04)
            L.add(f'<rect id="{L.id(a.nombre)}" x="{_f(x0)}" y="{_f(y0)}" width="{_f(x1 - x0)}" '
                  f'height="{_f(y1 - y0)}" style="fill:{TINTA};"/>')
        elif a.tipo == "hf":
            # Sonda hacia proa en lo alto de la deriva
            zc = 0.5 * sum(a.z)
            L.add(f'<path id="{L.id(a.nombre)}" d="{ruta([E(a.s[0], zc), E(a.s[1], zc)])}" '
                  f'style="fill:none;stroke:{TINTA};stroke-width:2.2px;stroke-linecap:round;"/>')
        else:
            dorso = a.z[0] > 0
            h = 2.2 * (a.z[1] - a.z[0])
            if dorso:
                zb = z_dorso(m, ext, sc)
                pts = [E(a.s[0], zb), E(a.s[1] + 0.2, zb), E(a.s[1] + 0.2, zb + h)]
            else:
                zb = z_vientre(m, ext, sc)
                pts = [E(a.s[0], zb), E(a.s[1] + 0.2, zb), E(a.s[1] + 0.2, zb - h)]
            L.add(f'<path id="{L.id(a.nombre)}" d="{ruta(pts)}Z" style="fill:{TINTA};"/>')
    L.cerrar()

    zu = z_dorso(m, ext, S_RECEPTACULO)
    xr, yr = E(S_RECEPTACULO, zu)
    L.add(f'<circle id="{L.id("Receptaculo")}" cx="{_f(xr)}" cy="{_f(yr)}" r="2.6" '
          f'style="fill:white;stroke:{TINTA};stroke-width:1px;"/>')

    # Cableado de radiofrecuencia: radomo, centro de comunicaciones y bodega C3
    sx = 16.0
    L.abrir("Cableado_RF")
    L.add(f'<path d="{ruta([E(sx, z_dorso(m, ext, sx)), E(sx, TECHO_SUPERIOR)])}" '
          f'style="fill:none;stroke:{VERDE};stroke-width:1.4px;"/>')
    L.add(f'<path d="{ruta([E(sx, Z_SUELO["superior"]), E(sx, TECHO_BODEGA)])}" '
          f'style="fill:none;stroke:{VERDE};stroke-width:1.4px;"/>')
    L.cerrar()

    aehf = next(a for a in ants if a.tipo == "satcom_aehf")
    kuka = next(a for a in ants if a.tipo == "satcom_banda_ancha")
    dorso = [a for a in ants if a.tipo == "vhf_uhf" and a.z[0] > 0]
    vientre = [a for a in ants if a.tipo == "vhf_uhf" and a.z[0] < 0]
    hf = next((a for a in ants if a.tipo == "hf"), None)

    def sobre(a, dz=0.6):
        sc = 0.5 * sum(a.s)
        return E(sc, z_dorso(m, ext, sc) + dz)

    L.abrir("Rotulos")
    fila = (13.6, 11.6, 9.6, 7.6)      # z de las filas de rótulos sobre el avión
    rotulo(L, "R_receptaculo", ["Receptáculo de", "reabastecimiento"], E(-0.8, fila[0]),
           [(xr, yr - 4)])
    rotulo(L, "R_aehf", "Terminal SATCOM AEHF", E(0.5, fila[2] - 0.6), [sobre(aehf, 0.5)])
    rotulo(L, "R_kuka", "Terminal SATCOM de banda ancha", E(14.0, fila[0]), [sobre(kuka, 0.5)])
    rotulo(L, "R_radomo", "Radomo dorsal", E(22.5, fila[1]),
           [E(RADOMO[1] - 1.2, z_dorso(m, ext, RADOMO[1] - 1.2) + 0.25)])
    rotulo(L, "R_comunicaciones", "Centro de comunicaciones", E(26.0, fila[3]),
           [E(COMUNICACIONES[1], 0.5 * (Z_SUELO["superior"] + TECHO_SUPERIOR))])
    rotulo(L, "R_vhf_dorso", "Antenas VHF/UHF", E(43.0, fila[2]), [sobre(a, 0.9) for a in dorso])
    if hf is not None:
        rotulo(L, "R_hf", "Antena HF", E(58.0, fila[0]), [E(hf.s[0] - 0.3, 0.5 * sum(hf.z))])
    rotulo(L, "R_bodega", "Bodega de equipos C3", E(-0.5, -4.0),
           [E(BODEGA_C3[0] + 1.5, Z_SUELO["inferior"] + 0.2)])
    if vientre:
        rotulo(L, "R_vhf_vientre", "Antenas VHF/UHF", E(30.0, -4.0),
               [E(0.5 * sum(a.s) + 0.2, z_vientre(m, ext, 0.5 * sum(a.s)) - 2.2 * (a.z[1] - a.z[0]) - 0.15)
                for a in vientre])
    L.cerrar()

    L.abrir("Leyenda_a")
    xl, yl = E(55.0, -3.0)
    L.add(f'<rect x="{_f(xl)}" y="{_f(yl - 9)}" width="14" height="10" '
          f'style="fill:{VERDE_CLARO};stroke:{VERDE};stroke-width:1px;"/>')
    texto(L, xl + 20, yl, "Volumen apantallado (HEMP)", 12, GRIS_TX)
    L.add(f'<path d="{ruta([(xl, yl + 10), (xl + 14, yl + 10)])}" style="fill:none;'
          f'stroke:{VERDE};stroke-width:1.4px;"/>')
    texto(L, xl + 20, yl + 14, "Cableado de radiofrecuencia", 12, GRIS_TX)
    L.cerrar()
    return E(0, -4.5)[1] + 22


# ---------------------------------------------------------------------------
# (b) Enlaces y redes
# ---------------------------------------------------------------------------
def panel_enlaces(L: Lienzo, y: float) -> float:
    texto(L, 0, y + 12, "(b)", 14, TINTA)
    xs = (30.0, 180.0, 330.0)          # columnas de antenas y redes
    w = 140.0
    x_marco, w_marco = 18.0, 464.0
    xd, wd = 498.0, 138.0              # columna derecha: potencia, refrigeración, vuelo
    x_rot = xs[0] + w / 2 + 10         # rótulos de marco entre las flechas
    y_ant = y + 22
    marco(L, "Marco_antenas", x_marco, y_ant, w_marco, 74, "Antenas", x_rot)
    caja(L, "Antena_AEHF", xs[0], y_ant + 22, w, 42, "SATCOM AEHF", "protegido, en el radomo")
    caja(L, "Antena_banda_ancha", xs[1], y_ant + 22, w, 42, "SATCOM Ku/Ka",
         "banda ancha, en el radomo")
    caja(L, "Antena_radio", xs[2], y_ant + 22, w, 42, "Radio", "HF, VHF y UHF")

    y_ap = y_ant + 92
    marco(L, "Marco_HEMP", x_marco, y_ap, w_marco, 132, "Protección HEMP", x_rot)
    x_vol, w_vol = xs[0], xs[2] + w - xs[0]
    caja(L, "Centro_comunicaciones", x_vol, y_ap + 22, w_vol, 42, "Centro de comunicaciones",
         "cubierta superior: radio, cifrado y conmutación", resalte=True)
    caja(L, "Bodega_C3", x_vol, y_ap + 80, w_vol, 42, "Bodega de equipos C3",
         "cubierta inferior: bastidores y servidores", resalte=True)

    L.abrir("Enlaces")
    for k, x in enumerate(xs):
        xc = x + w / 2
        flecha(L, f"Enlace_antena_{k + 1}", [(xc, y_ant + 64), (xc, y_ap + 22)], doble=True)
    xc = xs[1] + w / 2
    flecha(L, "Enlace_centro_bodega", [(xc, y_ap + 64), (xc, y_ap + 80)], doble=True,
           largo=6, media=3)
    L.cerrar()

    caja(L, "Potencia", xd, y_ap + 22, wd, 42, "Generadores de misión", "potencia eléctrica")
    caja(L, "Refrigeracion", xd, y_ap + 80, wd, 42, "Ciclo de vapor", "refrigeración")
    flecha(L, "Potencia_flecha", [(xd, y_ap + 43), (x_vol + w_vol, y_ap + 43)])
    flecha(L, "Refrigeracion_flecha", [(xd, y_ap + 101), (x_vol + w_vol, y_ap + 101)])

    y_red = y_ap + 150
    marco(L, "Marco_redes", x_marco, y_red, w_marco, 100, "Redes segregadas", x_rot)
    redes = (("Red_mando", "Red de mando", ["Estado mayor, centro", "de comunicaciones y", "salas presidenciales"]),
             ("Red_Casa_Blanca", "Red de la Casa Blanca", ["Despacho, sala de", "conferencias y suite"]),
             ("Red_prensa", "Red de prensa", ["Prensa, sin acceso", "a los enlaces de mando"]))
    L.abrir("Redes")
    for x, (nombre, titulo, det) in zip(xs, redes):
        caja(L, nombre, x, y_red + 22, w, 70, titulo, det)
    for k, x in enumerate(xs):
        xc = x + w / 2
        flecha(L, f"Red_flecha_{k + 1}", [(xc, y_ap + 122), (xc, y_red + 22)])
    L.cerrar()
    caja(L, "Control_vuelo", xd, y_red + 22, wd, 70, ["Control de vuelo", "y aviónica"],
         "dominio separado", discontinua=True)
    return y_red + 104


def figura(destino: Path | None = None, editable: Path | None = None) -> Path:
    destino = destino or DESTINO
    editable = editable or EDITABLE
    L = Lienzo()
    L.add(f'<rect id="Fondo" x="0" y="0" width="{ANCHO:g}" height="ALTO" style="fill:white;"/>')
    y = panel_situacion(L, 0.0)
    alto = panel_enlaces(L, y)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(L.svg(alto), encoding="utf-8")
    editable.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(destino, editable)
    return destino


if __name__ == "__main__":
    print(figura())
