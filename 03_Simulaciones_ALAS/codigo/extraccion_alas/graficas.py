"""Lectura de las gráficas SVG de ALAS: anotaciones y curvas digitalizadas.

ALAS dibuja cada panel como un rectángulo sin relleno con marcas numéricas en
los bordes inferior e izquierdo, y cada serie como una ``polyline`` en píxeles.
Las marcas permiten ajustar la relación píxel-valor de cada eje (lineal o
logarítmica) y devolver las curvas en las unidades de la gráfica. La precisión
es la del dibujo: unas décimas de píxel, del orden del 0.1 % del rango del eje.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from lectores import NUMERO, Escalar, numero

_NUM_PURO = re.compile(rf"^\s*{NUMERO}\s*$")


def _es_marca(texto: str) -> bool:
    """Número de eje; admite espacio de millar («200 000»)."""
    return bool(_NUM_PURO.match(texto.replace(" ", "").replace(" ", "").replace(" ", "")))


def _valor_marca(texto: str) -> float:
    return numero(texto.replace(" ", "").replace(" ", "").replace(" ", ""))


@dataclass
class Serie:
    nombre: str
    puntos: list[tuple[float, float]]


@dataclass
class Panel:
    titulo: str
    eje_x: str
    eje_y: str
    escala_x: str
    escala_y: str
    series: list[Serie] = field(default_factory=list)


@dataclass
class _Texto:
    x: float
    y: float
    ancla: str
    base: str
    rotado: bool
    contenido: str


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _f(el: ET.Element, nombre: str, defecto: float = 0.0) -> float:
    try:
        return float(el.get(nombre, defecto))
    except ValueError:
        return defecto


def _textos(raiz: ET.Element) -> list[_Texto]:
    salida = []
    for el in raiz.iter():
        if _local(el.tag) != "text":
            continue
        contenido = "".join(el.itertext()).strip()
        if contenido:
            salida.append(_Texto(_f(el, "x"), _f(el, "y"), el.get("text-anchor", "start"),
                                 el.get("dominant-baseline", ""), "rotate" in el.get("transform", ""),
                                 contenido))
    return salida


def anotaciones(svg: str) -> list[str]:
    """Textos con cifras que no son marcas de eje ni etiquetas de asiento."""
    raiz = ET.fromstring(svg)
    salida = []
    for t in _textos(raiz):
        c = " ".join(t.contenido.split())
        if _es_marca(c) or re.fullmatch(r"\d+[A-K]", c):
            continue
        if re.search(r"\d", c) and re.search(r"[A-Za-z]", c):
            salida.append(c)
    return salida


def _ajustar(marcas: list[tuple[float, float]]) -> tuple[str, float, float] | None:
    """Ajusta valor = a + b·píxel (o log10). Devuelve (escala, a, b)."""
    marcas = sorted(set(marcas))
    if len(marcas) < 2 or len({p for p, _ in marcas}) < 2:
        return None

    def recta(pares: list[tuple[float, float]]) -> tuple[float, float, float]:
        n = len(pares)
        mp = sum(p for p, _ in pares) / n
        mv = sum(v for _, v in pares) / n
        sxx = sum((p - mp) ** 2 for p, _ in pares)
        b = sum((p - mp) * (v - mv) for p, v in pares) / sxx
        a = mv - b * mp
        rango = max(v for _, v in pares) - min(v for _, v in pares) or 1.0
        res = max(abs(a + b * p - v) for p, v in pares) / rango
        return a, b, res

    a, b, res = recta(marcas)
    if res < 0.01:
        return "lineal", a, b
    if all(v > 0 for _, v in marcas):
        la, lb, lres = recta([(p, math.log10(v)) for p, v in marcas])
        if lres < 0.01:
            return "log", la, lb
    return None


def _convertir(escala: tuple[str, float, float], pixel: float) -> float:
    tipo, a, b = escala
    v = a + b * pixel
    return 10 ** v if tipo == "log" else v


def digitalizar(svg: str) -> list[Panel]:
    raiz = ET.fromstring(svg)
    textos = _textos(raiz)
    marcos, rellenos, polilineas, circulos, leyenda = [], [], [], [], []
    for el in raiz.iter():
        tag = _local(el.tag)
        if tag == "rect":
            w, h = _f(el, "width"), _f(el, "height")
            caja = (_f(el, "x"), _f(el, "y"), _f(el, "x") + w, _f(el, "y") + h)
            if el.get("fill") == "none" and w > 80 and h > 50:
                marcos.append(caja)
            elif w > 300 and h > 200 and caja[0] > 0:
                rellenos.append(caja)  # área de dibujo rellena (hoja de carga y centrado)
        elif tag == "polyline":
            pts = [tuple(map(float, p.split(","))) for p in el.get("points", "").split() if "," in p]
            polilineas.append((pts, el.get("stroke", ""), el.get("stroke-dasharray", "")))
        elif tag == "circle":
            circulos.append((_f(el, "cx"), _f(el, "cy"), _f(el, "r"), el.get("fill", "")))
        elif tag == "line":
            x1, y1, x2, y2 = (_f(el, k) for k in ("x1", "y1", "x2", "y2"))
            if abs(y1 - y2) < 0.01 and 8 <= abs(x2 - x1) <= 30:
                leyenda.append((max(x1, x2), y1, el.get("stroke", ""), el.get("stroke-dasharray", "")))

    def etiqueta_leyenda(color: str, raya: str, marco: tuple) -> str | None:
        izq, sup, der, inf = marco
        for x, y, c, r in leyenda:
            if c == color and r == raya and izq - 5 <= x <= der + 200 and sup - 40 <= y <= inf + 40:
                cand = [t for t in textos if abs(t.y - y) < 2.5 and 0 < t.x - x < 15]
                if cand:
                    return cand[0].contenido
        return None

    marcos += [r for r in rellenos if not any(
        m[0] <= r[0] and m[1] <= r[1] and r[2] <= m[2] and r[3] <= m[3] for m in marcos)]
    paneles = []
    for marco in marcos:
        izq, sup, der, inf = marco
        mx = [(t.x, _valor_marca(t.contenido)) for t in textos
              if _es_marca(t.contenido) and t.ancla == "middle" and t.base in ("hanging", "central")
              and izq - 3 <= t.x <= der + 3 and inf < t.y <= inf + 20]
        my = [(t.y, _valor_marca(t.contenido)) for t in textos
              if _es_marca(t.contenido) and t.ancla == "end"
              and sup - 3 <= t.y <= inf + 3 and izq - 30 <= t.x <= izq]
        ex, ey = _ajustar(mx), _ajustar(my)
        if not ex or not ey:
            continue
        no_num = [t for t in textos if not _es_marca(t.contenido)]
        eje_x = next((t.contenido for t in no_num if t.ancla == "middle" and not t.rotado
                      and izq <= t.x <= der and inf + 10 < t.y <= inf + 45), "")
        eje_y = next((t.contenido for t in no_num if t.rotado and izq - 70 <= t.x < izq
                      and sup <= t.y <= inf), "")
        titulo = min((t for t in no_num if izq <= t.x <= der and sup - 35 <= t.y < sup),
                     key=lambda t: sup - t.y, default=None)
        panel = Panel(titulo.contenido if titulo else "", eje_x, eje_y, ex[0], ey[0])
        dentro = lambda x, y: izq - 2 <= x <= der + 2 and sup - 2 <= y <= inf + 2  # noqa: E731
        for k, (pts, color, raya) in enumerate(polilineas, start=1):
            if len(pts) < 2 or sum(dentro(x, y) for x, y in pts) < 0.8 * len(pts):
                continue
            nombre = etiqueta_leyenda(color, raya, marco) or f"serie {k} ({color})"
            panel.series.append(Serie(nombre, [(_convertir(ex, x), _convertir(ey, y)) for x, y in pts]))
        grupos: dict[str, list[tuple[float, float]]] = {}
        for cx, cy, _r, color in circulos:
            if dentro(cx, cy):
                grupos.setdefault(color, []).append((_convertir(ex, cx), _convertir(ey, cy)))
        for color, pts in grupos.items():
            panel.series.append(Serie(f"puntos ({color})", pts))
        if panel.series:
            paneles.append(panel)
    return paneles


# ── Anotaciones con estructura conocida → escalares ─────────────────────────
def _clave(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", texto.lower()).strip("_")


def escalares_de_anotaciones(grafica: str, textos: list[str]) -> list[Escalar]:
    """Convierte en magnitudes las anotaciones con formato fijo de cada gráfica."""
    fuente = f"plots/{grafica}.svg"
    out: list[Escalar] = []

    def add(nombre: str, valor: float, unidad: str) -> None:
        out.append(Escalar(f"svg.{grafica}.{nombre}", valor, unidad, fuente))

    for t in textos:
        m = re.fullmatch(rf"(.+?) \| ({NUMERO})s \| ({NUMERO}) \| (\w+)", t)
        if grafica == "dynamic_modes" and m:
            add(f"{_clave(m.group(1))}.periodo_o_constante", numero(m.group(2)), "s")
            add(f"{_clave(m.group(1))}.amortiguamiento", numero(m.group(3)), "")
            continue
        for nombre, valor, unidad in re.findall(
                rf"([A-Za-z][A-Za-z0-9 ]*?)\s*=\s*({NUMERO})\s*(kt|m|K|kg|h|s|%|m/s)?(?![\w.])", t):
            add(_clave(nombre), numero(valor), unidad or "")
        for nombre, valor, unidad in re.findall(rf"^(TODR|BFL proxy|ASD proxy|LFL)\s+({NUMERO}) (m)$", t):
            add(_clave(nombre), numero(valor), unidad)
        for nombre, valor in re.findall(rf"(Fuel burned|Block time): ({NUMERO})", t):
            add(_clave(nombre), numero(valor), "kg" if nombre == "Fuel burned" else "h")
        for valor in re.findall(rf"\| ({NUMERO}) km \|", t):
            add("distancia_ruta", numero(valor), "km")
        m = re.fullmatch(rf"Mode (\d): ({NUMERO}) Hz", t)
        if m:
            add(f"modo_{m.group(1)}_frecuencia", numero(m.group(2)), "Hz")
        m = re.fullmatch(rf"(.+?)\s+({NUMERO})\s*t\s*\(({NUMERO})%\)", t)
        if m:
            add(f"{_clave(m.group(1))}.masa", numero(m.group(2)), "t")
            add(f"{_clave(m.group(1))}.fraccion", numero(m.group(3)) / 100, "")
        m = re.fullmatch(rf"(.+?)\s+({NUMERO}) m \(({NUMERO})% MAC\)", t)
        if m:
            add(f"{_clave(m.group(1))}.x", numero(m.group(2)), "m")
            add(f"{_clave(m.group(1))}.pct_mac", numero(m.group(3)), "% MAC")
        m = re.fullmatch(rf"Track: ({NUMERO}) m\s*\|\s*Wheelbase: ({NUMERO}) m\s*\|\s*Turnover: ({NUMERO}) deg.*", t)
        if m:
            add("via", numero(m.group(1)), "m")
            add("batalla", numero(m.group(2)), "m")
            add("angulo_vuelco", numero(m.group(3)), "°")
    if grafica == "payload_range":
        pares = re.findall(rf"({NUMERO}) nm \| ({NUMERO}) t", " ".join(textos))
        for letra, (r, p) in zip("ABCD", pares):
            add(f"{letra}.alcance", numero(r), "nmi")
            add(f"{letra}.carga_de_pago", numero(p), "t")
    unicos: dict[str, Escalar] = {}
    for e in out:
        unicos.setdefault(e.clave, e)
    return list(unicos.values())


def tablas_carga_y_centrado(svg: str) -> list[tuple[list[str], list[list[str]]]]:
    """Tablas de puntos de carga y de márgenes de la hoja de carga y centrado."""
    nombres, filas = _tabla_lateral(svg)
    tablas: list[tuple[list[str], list[list[str]]]] = []
    actual: tuple[list[str], list[list[str]]] = (nombres, [])
    for f in filas:
        if f[0] == "#":
            tablas.append(actual)
            actual = ([c for c in f], [])
        else:
            actual[1].append(f)
    tablas.append(actual)
    return [([c for c in cab if c], [[v for v, c in zip(fila, cab) if c] for fila in fs])
            for cab, fs in tablas if cab]


def _tabla_lateral(svg: str) -> tuple[list[str], list[list[str]]]:
    """Filas de texto alineadas con la cabecera «#» de la columna lateral."""
    textos = _textos(ET.fromstring(svg))
    cabecera = next((t for t in textos if t.contenido == "#"), None)
    if cabecera is None:
        return [], []
    cols = sorted((t for t in textos if abs(t.y - cabecera.y) < 1 and t.x >= cabecera.x - 1),
                  key=lambda t: t.x)
    nombres = [c.contenido for c in cols]
    filas: dict[float, dict[int, str]] = {}
    for t in textos:
        if t.y > cabecera.y + 5 and t.x >= cabecera.x - 1:
            j = min(range(len(cols)), key=lambda k: abs(cols[k].x - t.x))
            if abs(cols[j].x - t.x) < 3:
                filas.setdefault(round(t.y, 1), {})[j] = t.contenido
    salida = [[f.get(j, "") for j in range(len(cols))] for _, f in sorted(filas.items())]
    return nombres, [f for f in salida if f[0]]
