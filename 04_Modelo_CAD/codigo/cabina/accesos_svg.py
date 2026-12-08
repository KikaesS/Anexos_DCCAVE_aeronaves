"""Añade los accesos de la cubierta principal a una versión editada a mano de las plantas.

Parte del SVG exportado por Affinity a partir de fig_1_plantas_realista y respeta su
leyenda (orden, tipografía, muestras y título en mayúsculas subrayado). Para dejar sitio:

- la leyenda se sube hasta debajo de la cubierta superior y su interlineado se reduce con
  un factor común, sin tocar tamaños ni textos;
- debajo se añaden, con el mismo formato, los bloques NIVELES DE ACCESO y ACCESOS.

Sobre la cubierta principal se dibujan los recorridos de embarque, los puntos de control,
los rótulos P1 a P5 y las cotas entre salidas, cada grupo en su capa.

La geometría se lee del propio SVG: centro y escala del render de la cubierta principal.

Uso:
    python 04_Modelo_CAD/codigo/cabina/accesos_svg.py [entrada.svg] [salida.svg]
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from lxml import etree

import lamina_propuesta as lp
import planos_realistas as pr

RAIZ = _RP("")
EDITABLES = RAIZ / "04_Editables" / "propuesta_cabina"
ENTRADA = EDITABLES / "fig_1_plantas_realista_v2.svg"
SALIDA = EDITABLES / "fig_1_plantas_realista_v3.svg"

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
NS = {"s": SVG, "x": XLINK}

TITULO_LEYENDA = "ETIQUETA DE CADA ZONA"
FUENTE = "'TimesNewRomanPSMT', 'Times New Roman', serif"
FUENTE_NEGRITA = "'TimesNewRomanPS-BoldMT', 'Times New Roman', serif"
MARGEN_INFERIOR = 40.0            # unidades del viewBox bajo la última línea
AIRE_TITULO = 95.0                # bajo el render de la cubierta superior hasta el título
AIRE_BLOQUE = 1.45                # renglones antes de cada cabecera nueva

NIVELES_TEXTO = ("Nivel 1 - presidencial", "Nivel 2 - mando y apoyo vital",
                 "Nivel 3 - control de seguridad", "Nivel 4 - general")
ACCESOS_TEXTO = ("Embarque presidencial (P1)", "Embarque del estado mayor (P3)",
                 "Embarque de la tripulación (P2)", "Embarque de la prensa (P5)")


# ---------------------------------------------------------------------------
# Geometría del SVG
# ---------------------------------------------------------------------------
def matriz(transform: str | None) -> np.ndarray:
    if not transform:
        return np.eye(3)
    m = re.fullmatch(r"\s*matrix\(([^)]*)\)\s*", transform)
    if not m:
        raise ValueError(f"transformación no soportada: {transform}")
    a, b, c, d, e, f = (float(v) for v in m.group(1).replace(" ", ",").split(",") if v)
    return np.array([[a, c, e], [b, d, f], [0.0, 0.0, 1.0]])


def matriz_global(el) -> np.ndarray:
    """Producto de las transformaciones desde la raíz hasta el elemento (incluido)."""
    cadena = [el] + list(el.iterancestors())
    m = np.eye(3)
    for e in reversed(cadena):
        m = m @ matriz(e.get("transform"))
    return m


def _num(v: str | None) -> float:
    return float(v.replace("px", "")) if v else 0.0


def puntos_locales(el) -> list[tuple[float, float]]:
    """Puntos representativos de un elemento hoja en sus coordenadas locales."""
    tag = etree.QName(el).localname
    if tag in ("rect", "use", "image"):
        x, y, w, h = (_num(el.get(k)) for k in ("x", "y", "width", "height"))
        return [(x, y), (x + w, y + h)]
    if tag == "text":
        return [(_num(el.get("x")), _num(el.get("y")))]
    if tag == "path":
        pares = re.findall(r"(-?\d*\.?\d+(?:e-?\d+)?),(-?\d*\.?\d+(?:e-?\d+)?)", el.get("d", ""))
        return [(float(a), float(b)) for a, b in pares]
    return []


def caja_global(el) -> tuple[float, float, float, float] | None:
    """Caja (x0, y0, x1, y1) en unidades del viewBox de todo lo que contiene el elemento."""
    xs, ys = [], []
    for hoja in el.iter():
        if not isinstance(hoja.tag, str) or etree.QName(hoja).localname == "clipPath":
            continue
        if any(etree.QName(a).localname == "clipPath" for a in hoja.iterancestors()):
            continue
        pts = puntos_locales(hoja)
        if not pts:
            continue
        m = matriz_global(hoja)
        for x, y in pts:
            gx, gy, _ = m @ (x, y, 1.0)
            xs.append(gx)
            ys.append(gy)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


@dataclass(frozen=True)
class Planta:
    """Paso de (u, s) del modelo a unidades del viewBox en la columna principal."""
    x0: float                     # u = 0
    y0: float                     # s = S_VISTA[0]
    px_m: float

    def x(self, u: float) -> float:
        return self.x0 + self.px_m * u

    def y(self, s: float) -> float:
        return self.y0 + self.px_m * (s - pr.S_VISTA[0])


def planta_principal(raiz) -> Planta:
    """Centro y escala del render de la cubierta principal (columna central)."""
    cajas = []
    for uso in raiz.iter(f"{{{SVG}}}use"):
        ref = uso.get(f"{{{XLINK}}}href", "")
        img = raiz.find(f".//s:image[@id='{ref[1:]}']", NS)
        if img is None or _num(img.get("height")) < 3000:
            continue
        cajas.append(caja_global(uso))
    if not cajas:
        raise ValueError("no se encuentran los renders de las cubiertas")
    cajas = sorted({tuple(round(v, 1) for v in c) for c in cajas}, key=lambda c: c[0])
    x0, y0, x1, y1 = cajas[0]                      # primera columna alta: la principal
    alto_m = pr.S_VISTA[1] - pr.S_VISTA[0]
    return Planta(0.5 * (x0 + x1), min(y0, y1), abs(y1 - y0) / alto_m)


def planta_superior(raiz, pl: Planta) -> Planta:
    """Centro de la columna de la cubierta superior, con la escala de la principal."""
    cajas = []
    for uso in raiz.iter(f"{{{SVG}}}use"):
        ref = uso.get(f"{{{XLINK}}}href", "")
        img = raiz.find(f".//s:image[@id='{ref[1:]}']", NS)
        if img is not None and 1000 < _num(img.get("height")) < 3000:
            cajas.append(caja_global(uso))
    x0, y0, x1, y1 = cajas[0]
    return Planta(0.5 * (x0 + x1), min(y0, y1), pl.px_m)


def por_encima_superior(raiz, pl: Planta, cuerpo: float, pt: float) -> None:
    """Radomo y demás exterior sobre la cubierta superior: contorno en discontinua."""
    huellas = pr.meta()["planta_superior"].get("por_encima", {})
    if not huellas:
        return
    capa = _sub(raiz, "g", id="Por_encima")
    for rotulo, pts in huellas.items():
        xy = [(pl.x(u), pl.y(s)) for u, s in pts]
        _sub(capa, "path", d="M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in xy) + "Z",
             style=f"fill:none;stroke:{lp.TINTA};stroke-width:{0.6 * pt:.2f}px;"
             f"stroke-dasharray:{3.0 * 0.6 * pt:.1f},{2.0 * 0.6 * pt:.1f};")
        if rotulo in pr.ROTULO_POR_ENCIMA:
            ut, st = pr.ROTULO_POR_ENCIMA[rotulo]
            u_c = max(u for u, _ in pts)
            s_c = min(max(st, min(s for _, s in pts)), max(s for _, s in pts))
            _sub(capa, "path", d=f"M{pl.x(u_c):.2f},{pl.y(s_c):.2f}L{pl.x(ut - 0.15):.2f},"
                 f"{pl.y(st):.2f}", style=f"fill:none;stroke:{lp.TINTA};"
                 f"stroke-width:{0.35 * pt:.2f}px;")
            for k, linea in enumerate(rotulo.split()):
                texto(capa, pl.x(ut), pl.y(st) + (k - 0.5) * cuerpo + 0.35 * cuerpo, linea,
                      cuerpo, color=lp.TINTA)


# ---------------------------------------------------------------------------
# Leyenda del usuario
# ---------------------------------------------------------------------------
@dataclass
class Leyenda:
    elementos: list                # elementos a desplazar (con su caja global)
    y_titulo: float                # línea base del título
    y_ultima: float                # línea base de la última entrada
    x_muestra: tuple[float, float]
    alto_muestra: float
    x_texto: float
    paso: float                    # renglón medio entre entradas de una línea
    base_sobre_centro: float       # línea base del texto respecto al centro de la muestra
    titulo: object


def leyenda_usuario(raiz) -> Leyenda:
    textos = [t for t in raiz.iter(f"{{{SVG}}}text")]
    titulo = next(t for t in textos if TITULO_LEYENDA in "".join(t.itertext()))
    g_titulo = titulo.getparent()
    etiquetas = raiz.find(".//s:g[@id='etiquetas']", NS)
    muestras = etiquetas.getnext()
    elementos = [g_titulo] + list(etiquetas) + list(muestras)
    y_titulo = (matriz_global(titulo) @ (0.0, 0.0, 1.0))[1]
    filas = sorted((matriz_global(t) @ (_num(t.get("x")), _num(t.get("y")), 1.0))[1]
                   for g in etiquetas for t in g.iter(f"{{{SVG}}}text"))
    x_texto = min((matriz_global(t) @ (0.0, 0.0, 1.0))[0] for t in etiquetas.iter(f"{{{SVG}}}text"))
    cajas_m = [caja_global(g) for g in muestras]
    cajas_m = [c for c in cajas_m if c]
    # Resto de piezas de la leyenda (símbolo de salida, motivos de las muestras colocados
    # aparte...): todo lo que cae entero en la franja de la leyenda, a la izquierda de los
    # renders y entre el título y la última entrada
    x_lim = x_texto + 180.0
    zona = (min(c[0] for c in cajas_m) - 60.0, y_titulo - 80.0, x_lim, filas[-1] + 120.0)
    figura = raiz.find(".//s:g[@id='figure_1']", NS)
    elementos += piezas_en_zona(raiz if figura is None else figura, zona, elementos)
    simples = sorted(c for c in cajas_m if (c[3] - c[1]) < 1.3 * np.median([k[3] - k[1] for k in cajas_m]))
    alto = float(np.median([c[3] - c[1] for c in simples]))
    x_m = (float(np.median([c[0] for c in cajas_m])), float(np.median([c[2] for c in cajas_m])))
    # Paso: diferencias entre líneas base de entradas de una sola línea consecutivas
    difs = np.diff(filas)
    paso = float(np.median(difs[difs > 1.5 * _alto_letra(raiz)]))
    # Línea base respecto al centro de la muestra (primera entrada)
    c0 = min(cajas_m, key=lambda c: c[1])
    base = filas[0] - 0.5 * (c0[1] + c0[3])
    return Leyenda(elementos, y_titulo, filas[-1], x_m, alto, x_texto, paso, base, titulo)


def piezas_en_zona(padre, zona, ya: list) -> list:
    """Elementos máximos cuyo contenido cae entero en la zona (x0, y0, x1, y1).

    Se recorre el árbol desde padre: un elemento que contiene algo ya elegido o que solo
    cae en parte en la zona se abre y se examinan sus hijos.
    """
    # Conjunto de los propios elementos: mantiene vivos los proxies de lxml, cuyo id()
    # no es estable entre accesos
    elegidos = {e for el in ya for e in el.iter()}
    x0, y0, x1, y1 = zona
    out = []
    for hijo in padre:
        if not isinstance(hijo.tag, str):
            continue
        nombre = etree.QName(hijo).localname
        if nombre in ("clipPath", "defs", "image") or hijo in elegidos:
            continue
        contiene = any(e in elegidos for e in hijo.iter())
        c = caja_global(hijo)
        if c is None:
            continue
        if not contiene and x0 <= c[0] and c[2] <= x1 and y0 <= c[1] and c[3] <= y1:
            out.append(hijo)
        elif c[0] < x1 and c[2] > x0 and c[1] < y1 and c[3] > y0 and len(hijo):
            out += piezas_en_zona(hijo, zona, ya)
    return out


def _alto_letra(raiz) -> float:
    """Cuerpo de la letra de la leyenda en unidades del viewBox."""
    etiquetas = raiz.find(".//s:g[@id='etiquetas']", NS)
    t = next(etiquetas.iter(f"{{{SVG}}}text"))
    m = re.search(r"font-size:([\d.]+)px", t.get("style", ""))
    return float(m.group(1)) * matriz_global(t)[1, 1]


def desplazar(el, dy_global: float) -> None:
    """Envuelve el elemento en un grupo trasladado dy_global unidades del viewBox."""
    padre = el.getparent()
    escala = matriz_global(padre)[1, 1]
    envoltura = etree.Element(f"{{{SVG}}}g", transform=f"matrix(1,0,0,1,0,{dy_global / escala:.4f})")
    padre.replace(el, envoltura)
    envoltura.append(el)


def borde_superior_planta(raiz) -> float:
    """Final (en y) del render de la cubierta superior, primera columna."""
    cajas = []
    for uso in raiz.iter(f"{{{SVG}}}use"):
        ref = uso.get(f"{{{XLINK}}}href", "")
        img = raiz.find(f".//s:image[@id='{ref[1:]}']", NS)
        if img is not None and 1000 < _num(img.get("height")) < 3000:
            cajas.append(caja_global(uso))
    return max(max(c[1], c[3]) for c in cajas)


# ---------------------------------------------------------------------------
# Elementos nuevos
# ---------------------------------------------------------------------------
def _sub(padre, tag: str, **attrs):
    return etree.SubElement(padre, f"{{{SVG}}}{tag}",
                            {k.replace("_", "-") if k not in ("class_",) else "class": str(v)
                             for k, v in attrs.items()})


def _color(c) -> str:
    if isinstance(c, str):
        return c
    r, g, b = (int(round(255 * v)) for v in c[:3])
    return f"rgb({r},{g},{b})"


def ancho_texto(texto: str, cuerpo: float, negrita: bool = False) -> float:
    """Ancho del texto en las mismas unidades que el cuerpo (Times New Roman)."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    fp = FontProperties(family="Times New Roman", weight="bold" if negrita else "normal")
    caja = TextPath((0, 0), texto, size=cuerpo, prop=fp).get_extents()
    return float(caja.x1)


def texto(padre, x: float, y: float, cadena: str, cuerpo: float, negrita: bool = False,
          ancla: str = "start", color: str = "black") -> None:
    estilo = (f"font-family:{FUENTE_NEGRITA if negrita else FUENTE};font-size:{cuerpo:.3f}px;"
              f"fill:{color};" + ("font-weight:700;" if negrita else ""))
    t = _sub(padre, "text", x=f"{x:.2f}", y=f"{y:.2f}", style=estilo)
    if ancla != "start":
        t.set("text-anchor", ancla)
    t.text = cadena


def flecha(padre, p0, p1, color: str, largo: float, semiancho: float) -> None:
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = (p1 - p0) / np.linalg.norm(p1 - p0)
    n = np.array([-d[1], d[0]])
    base = p1 - largo * d
    pts = [p1, base + semiancho * n, base - semiancho * n]
    _sub(padre, "path", d="M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + "Z",
         style=f"fill:{color};stroke:none;")


def recorridos(capa, pl: Planta, pt: float) -> None:
    ancho = pr.LINEA_RUTA * pt
    for color, pts in lp.recorridos_tipo():
        xy = [(pl.x(y), pl.y(s)) for s, y in pts]
        d = "M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in xy)
        g = _sub(capa, "g")
        _sub(g, "path", d=d, style=f"fill:none;stroke:white;stroke-width:{ancho + 1.4 * pt:.2f}px;"
             "stroke-linecap:round;stroke-linejoin:round;")
        _sub(g, "path", d=d, style=f"fill:none;stroke:{color};stroke-width:{ancho:.2f}px;"
             "stroke-linecap:round;stroke-linejoin:round;")
        flecha(g, xy[-2], xy[-1], color, 0.30 * pl.px_m, 0.16 * pl.px_m)


def control(capa, x: float, y: float, lado: float, pt: float) -> None:
    h = 0.5 * lado
    g = _sub(capa, "g")
    _sub(g, "rect", x=f"{x - h:.2f}", y=f"{y - h:.2f}", width=f"{lado:.2f}", height=f"{lado:.2f}",
         style=f"fill:white;stroke:{lp.TINTA};stroke-width:{0.5 * pt:.2f}px;")
    _sub(g, "path", d=f"M{x - 0.5 * h:.2f},{y:.2f}L{x + 0.5 * h:.2f},{y:.2f}",
         style=f"fill:none;stroke:{lp.TINTA};stroke-width:{0.5 * pt:.2f}px;")


def accesos_planta(raiz, pl: Planta, cuerpo: float, pt: float) -> None:
    raiz_g = _sub(raiz, "g", id="Accesos_cubierta_principal")
    recorridos(_sub(raiz_g, "g", id="Recorridos"), pl, pt)
    capa = _sub(raiz_g, "g", id="Controles")
    for s_doc, _ in lp.PUNTOS_CONTROL:
        control(capa, pl.x(0.0), pl.y(float(lp.sb(s_doc))), pr.LADO_CONTROL * pl.px_m, pt)
    puertas = pr.salidas("principal")
    capa = _sub(raiz_g, "g", id="Puertas")
    x_rot = pl.x(pr.U_ROTULO_PUERTA)
    for i, s in enumerate(puertas):
        texto(capa, x_rot, pl.y(s) + 0.35 * cuerpo, f"P{i + 1}", cuerpo, color=lp.TINTA)
    capa = _sub(raiz_g, "g", id="Cotas")
    x_cota = x_rot + ancho_texto("P5", cuerpo) + 0.95 * pl.px_m
    for s in puertas:
        _sub(capa, "path", d=f"M{x_rot + ancho_texto('P5', cuerpo) + 0.15 * pl.px_m:.2f},{pl.y(s):.2f}"
             f"L{x_cota + 0.3 * pl.px_m:.2f},{pl.y(s):.2f}",
             style=f"fill:none;stroke:{lp.GRIS_LN};stroke-width:{0.3 * pt:.2f}px;")
    for i in range(len(puertas) - 1):
        y0, y1 = pl.y(puertas[i]), pl.y(puertas[i + 1])
        _sub(capa, "path", d=f"M{x_cota:.2f},{y0:.2f}L{x_cota:.2f},{y1:.2f}",
             style=f"fill:none;stroke:{lp.TINTA};stroke-width:{0.35 * pt:.2f}px;")
        for a, b in ((y0 + 1, y0), (y1 - 1, y1)):
            flecha(capa, (x_cota, a), (x_cota, b), lp.TINTA, 0.22 * pl.px_m, 0.08 * pl.px_m)
        dist = pr.d.PUERTAS_PRINCIPAL_M[i + 1] - pr.d.PUERTAS_PRINCIPAL_M[i]
        cad = f"{dist:.1f} m"
        w = ancho_texto(cad, cuerpo)
        ym = 0.5 * (y0 + y1)
        _sub(capa, "rect", x=f"{x_cota - 0.5 * w - 6:.2f}", y=f"{ym - 0.6 * cuerpo:.2f}",
             width=f"{w + 12:.2f}", height=f"{1.1 * cuerpo:.2f}", style="fill:white;stroke:none;")
        texto(capa, x_cota, ym + 0.33 * cuerpo, cad, cuerpo, ancla="middle", color=lp.TINTA)


def leyenda_accesos(raiz, ley: Leyenda, y_inicio: float, paso: float, cuerpo: float,
                    pt: float) -> float:
    """Bloques NIVELES DE ACCESO y ACCESOS con el formato de la leyenda del usuario."""
    capa = _sub(raiz, "g", id="Leyenda_accesos")
    x0, x1 = ley.x_muestra
    alto = ley.alto_muestra
    xt = ley.x_texto
    grosor = 0.762 * pt                          # subrayado del título del usuario
    bajada = 0.871 * pt

    def cabecera(y: float, cadena: str) -> None:
        texto(capa, x0 - 3.0, y, cadena, cuerpo, negrita=True)
        _sub(capa, "rect", x=f"{x0 - 3.0:.2f}", y=f"{y + bajada:.2f}",
             width=f"{ancho_texto(cadena, cuerpo, True):.2f}", height=f"{grosor:.2f}")

    def caja(y: float) -> tuple[float, float]:
        yc = y - ley.base_sobre_centro
        return yc - 0.5 * alto, yc

    y = y_inicio
    cabecera(y, "NIVELES DE ACCESO:")
    for (titulo, entradas), cadena in zip(pr.grupos_leyenda()[:4], NIVELES_TEXTO):
        y += paso
        ys, _ = caja(y)
        colores = [pr.color_suelo(a) for a, _ in entradas]
        ancho = (x1 - x0) / len(colores)
        for k, c in enumerate(colores):
            _sub(capa, "rect", x=f"{x0 + k * ancho:.2f}", y=f"{ys:.2f}", width=f"{ancho:.2f}",
                 height=f"{alto:.2f}", style=f"fill:{_color(c)};stroke:none;")
        _sub(capa, "rect", x=f"{x0:.2f}", y=f"{ys:.2f}", width=f"{x1 - x0:.2f}",
             height=f"{alto:.2f}", style=f"fill:none;stroke:black;stroke-width:{0.5 * pt:.2f}px;")
        texto(capa, xt, y, cadena, cuerpo)
    y += AIRE_BLOQUE * paso
    cabecera(y, "ACCESOS:")
    for (color, _), cadena in zip(lp.RUTAS, ACCESOS_TEXTO):
        y += paso
        _, yc = caja(y)
        _sub(capa, "path", d=f"M{x0:.2f},{yc:.2f}L{x1:.2f},{yc:.2f}",
             style=f"fill:none;stroke:{color};stroke-width:{pr.LINEA_RUTA * pt:.2f}px;"
             "stroke-linecap:round;")
        texto(capa, xt, y, cadena, cuerpo)
    y += paso
    _, yc = caja(y)
    control(capa, 0.5 * (x0 + x1), yc, 0.8 * alto, pt)
    texto(capa, xt, y, "Punto de control", cuerpo)
    y += paso
    _, yc = caja(y)
    _sub(capa, "path", d=f"M{x0 + 8:.2f},{yc:.2f}L{x1 - 8:.2f},{yc:.2f}",
         style=f"fill:none;stroke:{lp.TINTA};stroke-width:{0.35 * pt:.2f}px;")
    flecha(capa, (x0 + 30, yc), (x0 + 4, yc), lp.TINTA, 16.0, 6.0)
    flecha(capa, (x1 - 30, yc), (x1 - 4, yc), lp.TINTA, 16.0, 6.0)
    texto(capa, xt, y, "Separación entre salidas (≤ 18.3 m)", cuerpo)
    return y


def filas_nuevas() -> float:
    """Renglones que ocupan los bloques nuevos tras la última entrada del usuario."""
    return 2 * AIRE_BLOQUE + len(NIVELES_TEXTO) + len(ACCESOS_TEXTO) + 2


# ---------------------------------------------------------------------------
def anadir_accesos(entrada: Path = ENTRADA, salida: Path = SALIDA) -> dict:
    arbol = etree.parse(str(entrada), etree.XMLParser(huge_tree=True, remove_blank_text=False))
    raiz = arbol.getroot()
    alto_total = float(raiz.get("viewBox").split()[3])
    pl = planta_principal(raiz)
    ley = leyenda_usuario(raiz)
    cuerpo = _alto_letra(raiz)
    pt = cuerpo / 8.0                          # unidades del viewBox por punto

    # Nueva posición del título y factor de interlineado común
    y_titulo = borde_superior_planta(raiz) + AIRE_TITULO
    alto_usuario = ley.y_ultima - ley.y_titulo
    disponible = alto_total - MARGEN_INFERIOR - y_titulo
    k = min(1.0, disponible / (alto_usuario + filas_nuevas() * ley.paso))

    for el in ley.elementos:
        c = caja_global(el)
        yc = 0.5 * (c[1] + c[3])
        destino = y_titulo + (yc - ley.y_titulo) * k
        desplazar(el, destino - yc)

    y_ultima = y_titulo + alto_usuario * k
    paso = ley.paso * k
    accesos_planta(raiz, pl, cuerpo, pt)
    por_encima_superior(raiz, planta_superior(raiz, pl), cuerpo, pt)
    y_fin = leyenda_accesos(raiz, ley, y_ultima + AIRE_BLOQUE * paso, paso, cuerpo, pt)
    arbol.write(str(salida), xml_declaration=True, encoding="UTF-8", standalone=False)
    return {"k": k, "y_titulo": y_titulo, "y_fin": y_fin, "alto": alto_total,
            "px_m": pl.px_m, "x_eje": pl.x0}


def main() -> None:
    args = [Path(a) for a in sys.argv[1:]]
    info = anadir_accesos(*args) if args else anadir_accesos()
    print("Accesos añadidos:", {k: round(v, 3) for k, v in info.items()})


if __name__ == "__main__":
    main()
