"""Utilidades para escribir figuras SVG editables a mano (sin matplotlib).

Cada figura se compone de grupos con id propio y texto como texto, de modo que se abre en
Affinity, Inkscape o Illustrator con las capas ordenadas.
"""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

FUENTE = "Times New Roman"


def texto(lineas: tuple[str, ...] | str, x: float, y: float, tam: float, color: str,
          anclaje: str = "middle", negrita: bool = False, rotacion: float = 0.0) -> str:
    """Texto de una o varias líneas; y es la línea base de la primera."""
    if isinstance(lineas, str):
        lineas = (lineas,)
    peso = ' font-weight="bold"' if negrita else ""
    giro = f' transform="rotate({rotacion:.1f} {x:.1f} {y:.1f})"' if rotacion else ""
    tspans = "".join(
        f'<tspan x="{x:.1f}" dy="{0 if i == 0 else tam * 1.15:.1f}">{escape(l)}</tspan>'
        for i, l in enumerate(lineas))
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FUENTE}" font-size="{tam}"{peso} '
            f'fill="{color}" text-anchor="{anclaje}"{giro}>{tspans}</text>')


def texto_centrado(lineas: tuple[str, ...] | str, cx: float, cy: float, tam: float,
                   color: str, **kw) -> str:
    """Texto centrado vertical y horizontalmente en (cx, cy)."""
    n = 1 if isinstance(lineas, str) else len(lineas)
    y0 = cy - (n - 1) * tam * 1.15 / 2 + tam * 0.35
    return texto(lineas, cx, y0, tam, color, **kw)


def punta_flecha(p0: tuple[float, float], p1: tuple[float, float], color: str,
                 largo: float = 8.0, ancho: float = 3.5) -> str:
    """Punta de flecha como triángulo relleno en p1, orientada de p0 a p1."""
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    bx, by = p1[0] - largo * math.cos(ang), p1[1] - largo * math.sin(ang)
    nx, ny = -math.sin(ang) * ancho, math.cos(ang) * ancho
    pts = f"{p1[0]:.1f},{p1[1]:.1f} {bx + nx:.1f},{by + ny:.1f} {bx - nx:.1f},{by - ny:.1f}"
    return f'<polygon points="{pts}" fill="{color}"/>'


def polilinea(puntos: tuple[tuple[float, float], ...], color: str, grosor: float = 1.0,
              discontinua: str | None = None) -> str:
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in puntos)
    trazo = f' stroke-dasharray="{discontinua}"' if discontinua else ""
    return (f'<polyline points="{pts}" fill="none" stroke="{color}" '
            f'stroke-width="{grosor}"{trazo}/>')


def documento(ancho: float, alto: float, cuerpo: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" '
            f'viewBox="0 0 {ancho} {alto}">'
            f'<rect id="fondo" width="{ancho}" height="{alto}" fill="#ffffff"/>{cuerpo}</svg>')
