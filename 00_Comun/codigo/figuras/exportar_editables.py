"""Exporta las figuras del capítulo de misión en SVG con texto editable.

Las figuras de la memoria convierten el texto en trazados (svg.fonttype = "path") para
que se vean igual en cualquier equipo. Para retocarlas en un editor vectorial (Affinity,
Inkscape, Illustrator) se generan aquí copias con el texto como texto, en la carpeta
04_Editables/ de la raíz del proyecto.

Uso:
    python 00_Comun/codigo/figuras/exportar_editables.py
"""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib as mpl

import estilo
import fig_hemp
import fig_perfiles_mision
import fig_ruta_md1

MODULOS = {
    "hemp_componentes.svg": fig_hemp,
    "perfiles_mision.svg": fig_perfiles_mision,
    "ruta_md1.svg": fig_ruta_md1,
}


FUENTE = "Times New Roman"
_ESTILO_TEXTO = re.compile(r'<text style="([^"]*)"')
_ROTACION_NULA = re.compile(r' transform="rotate\(-?0 [^)]*\)"')


def _estilo_editable() -> None:
    estilo.aplicar_estilo()
    mpl.rcParams["svg.fonttype"] = "none"


def _atributos(match: re.Match[str]) -> str:
    """Convierte el estilo CSS de un <text> en atributos SVG con una sola fuente."""
    propiedades = dict(
        (k.strip(), v.strip())
        for k, v in (p.split(":", 1) for p in match.group(1).split(";") if ":" in p)
    )
    propiedades["font-family"] = FUENTE
    return "<text " + " ".join(f'{k}="{v}"' for k, v in propiedades.items())


def limpiar_svg(ruta: Path) -> None:
    """Deja el texto en un formato que los editores vectoriales importan sin pérdidas.

    Matplotlib escribe el texto con una lista de fuentes alternativas dentro de un
    atributo style. Affinity no resuelve esa lista y deja la fuente vacía, así que se
    sustituye por atributos SVG con una única fuente y se eliminan las rotaciones nulas.
    """
    svg = ruta.read_text(encoding="utf-8")
    svg = _ESTILO_TEXTO.sub(_atributos, svg)
    svg = _ROTACION_NULA.sub("", svg)
    ruta.write_text(svg, encoding="utf-8")


def _generar_editable(modulo, funcion, *args) -> Path:
    original = modulo.aplicar_estilo
    modulo.aplicar_estilo = _estilo_editable
    try:
        salida = funcion(*args)
    finally:
        modulo.aplicar_estilo = original
    salida.with_suffix(".png").unlink(missing_ok=True)
    limpiar_svg(salida)
    return salida


def exportar(carpeta: Path | None = None) -> list[Path]:
    carpeta = carpeta or estilo.PROJECT_ROOT / "04_Editables"
    carpeta.mkdir(parents=True, exist_ok=True)
    salidas = [_generar_editable(m, m.generar, carpeta / n) for n, m in MODULOS.items()]
    for mision in fig_perfiles_mision.PANELES:
        salidas.append(_generar_editable(fig_perfiles_mision, fig_perfiles_mision.generar_panel,
                                         mision, carpeta / f"perfil_{mision}.svg"))
    return salidas


if __name__ == "__main__":
    for s in exportar():
        print(f"Figura editable: {s}")
