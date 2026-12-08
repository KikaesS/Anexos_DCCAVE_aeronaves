"""Diagrama de estados de los modos de operación, en SVG editable.

Se escribe el SVG directamente, sin matplotlib, para que cada modo y cada transición sea
un grupo con nombre propio (id) y el texto quede como texto. Así el archivo se abre en
Affinity, Inkscape o Illustrator con las capas ordenadas y listo para retocar.

Uso:
    python 00_Comun/codigo/figuras/fig_modos_operacion.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from estilo import GRIS_OSCURO, GRIS_TEXTO, VERDE_OSCURO, VERDE_TINTE, ruta_salida

FUENTE = "Times New Roman"
ANCHO, ALTO = 640, 350
W_CAJA, H_CAJA = 150, 50


@dataclass(frozen=True)
class Modo:
    clave: str
    texto: tuple[str, ...]
    x: float
    y: float
    en_vuelo: bool

    @property
    def centro(self) -> tuple[float, float]:
        return self.x + W_CAJA / 2, self.y + H_CAJA / 2


@dataclass(frozen=True)
class Transicion:
    clave: str
    puntos: tuple[tuple[float, float], ...]   # polilínea; el último punto lleva la flecha
    texto: tuple[str, ...]
    pos_texto: tuple[float, float]
    anclaje: str = "middle"


MODOS: dict[str, Modo] = {m.clave: m for m in (
    Modo("preparacion", ("Preparación", "para la salida"), 30, 40, False),
    Modo("transporte", ("Transporte", "presidencial"), 245, 40, True),
    Modo("escala", ("Escala", "autónoma"), 460, 40, False),
    Modo("contingencia", ("Contingencia", "(repostaje o base segura)"), 130, 225, False),
    Modo("mando", ("Mando",), 360, 225, True),
)}

TRANSICIONES: tuple[Transicion, ...] = (
    Transicion("despegue", ((180, 56), (245, 56)), ("Despegue",), (212, 49)),
    Transicion("vuelta_base", ((245, 76), (180, 76)), ("Llegada a la base",), (212, 101)),
    Transicion("llegada", ((395, 58), (460, 58)), ("Aterrizaje",), (427, 51)),
    Transicion("regreso", ((460, 74), (395, 74)), ("Regreso",), (427, 88)),
    Transicion("rama_a", ((345, 90), (420, 225)),
               ("Crisis en vuelo, combustible", "suficiente (rama A)"), (388, 140), "start"),
    Transicion("rama_b", ((295, 90), (220, 225)),
               ("Crisis en vuelo, poco", "combustible (rama B)"), (252, 140), "end"),
    Transicion("repostaje", ((280, 242), (360, 242)), ("Repostaje", "y despegue"), (320, 222)),
    Transicion("fin_crisis", ((360, 262), (280, 262)), ("Fin de la crisis", "o 72 h"), (320, 285)),
    Transicion("crisis_tierra_base", ((80, 90), (80, 320), (435, 320), (435, 275)),
               ("Crisis en tierra: embarque y salida",), (257, 336)),
    Transicion("crisis_tierra_destino", ((560, 90), (560, 250), (510, 250)),
               ("Crisis en", "tierra"), (566, 175), "start"),
    Transicion("reabastecimiento", ((372, 225), (372, 205), (396, 205), (396, 225)),
               ("Reabastecimiento", "en vuelo cada 12 h"), (366, 184), "end"),
)


def _texto(lineas: tuple[str, ...], x: float, y: float, tam: float, color: str,
           anclaje: str = "middle") -> str:
    tspans = "".join(
        f'<tspan x="{x:.1f}" dy="{0 if i == 0 else tam * 1.15:.1f}">{escape(l)}</tspan>'
        for i, l in enumerate(lineas))
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FUENTE}" font-size="{tam}" '
            f'fill="{color}" text-anchor="{anclaje}">{tspans}</text>')


def _modo(m: Modo) -> str:
    relleno = VERDE_TINTE if m.en_vuelo else "#ffffff"
    borde = VERDE_OSCURO if m.en_vuelo else GRIS_OSCURO
    cx, cy = m.centro
    y0 = cy - (len(m.texto) - 1) * 13 * 1.15 / 2 + 4.5
    return (f'<g id="modo_{m.clave}">'
            f'<rect x="{m.x}" y="{m.y}" width="{W_CAJA}" height="{H_CAJA}" rx="6" '
            f'fill="{relleno}" stroke="{borde}" stroke-width="1.2"/>'
            f'{_texto(m.texto, cx, y0, 13, "#000000")}</g>')


def _flecha(p0: tuple[float, float], p1: tuple[float, float]) -> str:
    """Punta de flecha como triángulo relleno (sin marcadores, para editarla fácilmente)."""
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    largo, ancho = 8.0, 3.5
    bx, by = p1[0] - largo * math.cos(ang), p1[1] - largo * math.sin(ang)
    nx, ny = -math.sin(ang) * ancho, math.cos(ang) * ancho
    pts = f"{p1[0]:.1f},{p1[1]:.1f} {bx + nx:.1f},{by + ny:.1f} {bx - nx:.1f},{by - ny:.1f}"
    return f'<polygon points="{pts}" fill="{GRIS_OSCURO}"/>'


def _transicion(t: Transicion) -> str:
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in t.puntos)
    return (f'<g id="transicion_{t.clave}">'
            f'<polyline points="{pts}" fill="none" stroke="{GRIS_OSCURO}" stroke-width="1"/>'
            f'{_flecha(t.puntos[-2], t.puntos[-1])}'
            f'{_texto(t.texto, *t.pos_texto, 9.5, GRIS_TEXTO, t.anclaje)}</g>')


def _inicio() -> str:
    """Estado inicial: círculo relleno con flecha hacia la preparación para la salida."""
    m = MODOS["preparacion"]
    y = m.y + H_CAJA / 2
    return (f'<g id="estado_inicial"><circle cx="12" cy="{y}" r="5" fill="{GRIS_OSCURO}"/>'
            f'<line x1="17" y1="{y}" x2="{m.x}" y2="{y}" stroke="{GRIS_OSCURO}" stroke-width="1"/>'
            f'{_flecha((17, y), (m.x, y))}</g>')


def _leyenda() -> str:
    return (f'<g id="leyenda">'
            f'<rect x="540" y="306" width="14" height="10" fill="{VERDE_TINTE}" '
            f'stroke="{VERDE_OSCURO}"/>'
            f'{_texto(("Modo en vuelo",), 560, 315, 9.5, GRIS_TEXTO, "start")}'
            f'<rect x="540" y="324" width="14" height="10" fill="#ffffff" stroke="{GRIS_OSCURO}"/>'
            f'{_texto(("Modo en tierra",), 560, 333, 9.5, GRIS_TEXTO, "start")}</g>')


# Agrupación de los modos por misión: (clave, texto, x, y, ancho, alto)
MISIONES = (
    ("md1", "MD-1: transporte presidencial", 22, 16, 596, 94),
    ("md2", "MD-2: mando", 122, 199, 396, 107),
)


def _misiones() -> str:
    partes = []
    for clave, rotulo, x, y, w, h in MISIONES:
        partes.append(f'<g id="mision_{clave}"><rect x="{x}" y="{y}" width="{w}" height="{h}" '
                      f'rx="8" fill="none" stroke="{GRIS_TEXTO}" stroke-width="0.8" '
                      f'stroke-dasharray="4 3"/>'
                      f'{_texto((rotulo,), x + 6, y + 11, 9, GRIS_TEXTO, "start")}</g>')
    return f'<g id="misiones">{"".join(partes)}</g>'


def construir_svg() -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ANCHO}" height="{ALTO}" '
            f'viewBox="0 0 {ANCHO} {ALTO}">'
            f'<rect id="fondo" width="{ANCHO}" height="{ALTO}" fill="#ffffff"/>'
            f'{_misiones()}'
            f'<g id="transiciones">{"".join(_transicion(t) for t in TRANSICIONES)}</g>'
            f'<g id="modos">{"".join(_modo(m) for m in MODOS.values())}</g>'
            f'{_inicio()}{_leyenda()}</svg>')


def generar(salida: Path | None = None) -> Path:
    salida = salida or ruta_salida("4_mision_conops", "modos_operacion.svg")
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(construir_svg(), encoding="utf-8")
    return salida


if __name__ == "__main__":
    print(f"Figura generada: {generar()}")
