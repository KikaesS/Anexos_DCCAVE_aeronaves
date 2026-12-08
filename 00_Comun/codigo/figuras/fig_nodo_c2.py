"""Esquema de la aeronave como nodo de mando y control (C2) entre dominios, en SVG editable.

La aeronave ocupa el centro y se enlaza con los dominios espacial, terrestre y aéreo. Los
submarinos (dominio marítimo) no reciben las órdenes directamente: las retransmite el
E-6B en muy baja y baja frecuencia (VLF/LF).

Uso:
    python 00_Comun/codigo/figuras/fig_nodo_c2.py
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import svg_util as su
from estilo import GRIS_OSCURO, GRIS_TEXTO, VERDE_OSCURO, VERDE_TINTE, ruta_salida

ANCHO, ALTO = 760, 360


@dataclass(frozen=True)
class Nodo:
    clave: str
    dominio: str | None
    texto: tuple[str, ...]
    x: float
    y: float
    w: float = 170
    h: float = 58
    central: bool = False

    def borde(self, lado: str) -> tuple[float, float]:
        """Punto medio del lado indicado: 'arriba', 'abajo', 'izq' o 'der'."""
        cx, cy = self.x + self.w / 2, self.y + self.h / 2
        return {"arriba": (cx, self.y), "abajo": (cx, self.y + self.h),
                "izq": (self.x, cy), "der": (self.x + self.w, cy)}[lado]


NODOS: dict[str, Nodo] = {n.clave: n for n in (
    Nodo("aeronave", None, ("Aeronave presidencial", "(presidente a bordo)"), 295, 150, central=True),
    Nodo("espacial", "Espacial", ("Satélites militares", "de comunicaciones protegidas"), 295, 22),
    Nodo("terrestre", "Terrestre", ("Centros de mando fijos", "y fuerzas de misiles en silos"), 572, 150),
    Nodo("aereo", "Aéreo", ("E-4C (estado mayor),", "aviones cisterna y escolta"), 18, 150),
    Nodo("e6b", "Aéreo", ("E-6B",), 295, 278, w=170, h=46),
    Nodo("submarinos", "Marítimo", ("Submarinos con misiles", "balísticos en inmersión"), 572, 272),
)}

# (origen, lado, destino, lado, texto, posición del texto, anclaje, bidireccional)
ENLACES = (
    ("aeronave", "arriba", "espacial", "abajo", ("SATCOM protegido",), (388, 129), "start", True),
    ("aeronave", "der", "terrestre", "izq", ("Radio y satélite",), (518, 173), "middle", True),
    ("aeronave", "izq", "aereo", "der", ("Radio y enlace", "de datos"), (241, 160), "middle", True),
    ("aeronave", "abajo", "e6b", "arriba", ("Órdenes por radio", "y enlace de datos"), (388, 245), "start", False),
    ("e6b", "der", "submarinos", "izq", ("VLF/LF",), (518, 293), "middle", False),
)


def _nodo(n: Nodo) -> str:
    relleno = VERDE_TINTE if n.central else "#ffffff"
    borde = VERDE_OSCURO if n.central else GRIS_OSCURO
    grosor = 1.6 if n.central else 1.0
    partes = [f'<rect x="{n.x}" y="{n.y}" width="{n.w}" height="{n.h}" rx="6" fill="{relleno}" '
              f'stroke="{borde}" stroke-width="{grosor}"/>',
              su.texto_centrado(n.texto, n.x + n.w / 2, n.y + n.h / 2, 12, "#000000",
                                negrita=n.central)]
    if n.dominio:
        partes.append(su.texto(n.dominio.upper(), n.x + 4, n.y - 4, 8.5, GRIS_TEXTO, "start"))
    return f'<g id="nodo_{n.clave}">{"".join(partes)}</g>'


def _enlace(origen: str, lado_o: str, destino: str, lado_d: str, etiqueta: tuple[str, ...],
            pos: tuple[float, float], anclaje: str, doble: bool) -> str:
    p0 = NODOS[origen].borde(lado_o)
    p1 = NODOS[destino].borde(lado_d)
    partes = [su.polilinea((p0, p1), GRIS_OSCURO, 1.0), su.punta_flecha(p0, p1, GRIS_OSCURO)]
    if doble:
        partes.append(su.punta_flecha(p1, p0, GRIS_OSCURO))
    partes.append(su.texto(etiqueta, *pos, 9.5, GRIS_TEXTO, anclaje))
    return f'<g id="enlace_{origen}_{destino}">{"".join(partes)}</g>'


def construir_svg() -> str:
    enlaces = "".join(_enlace(*e) for e in ENLACES)
    nodos = "".join(_nodo(n) for n in NODOS.values())
    return su.documento(ANCHO, ALTO, f'<g id="enlaces">{enlaces}</g><g id="nodos">{nodos}</g>')


def generar(salida: Path | None = None) -> Path:
    salida = salida or ruta_salida("4_mision_conops", "nodo_c2.svg")
    salida.write_text(construir_svg(), encoding="utf-8")
    return salida


if __name__ == "__main__":
    print(f"Figura generada: {generar()}")
