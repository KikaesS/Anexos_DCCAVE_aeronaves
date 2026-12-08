"""Estilo gráfico común de las figuras de la memoria.

Reproduce la identidad visual de template_informe.typ: tipografía Times New Roman,
verde de acento #5fbe1c y grises neutros para elementos secundarios.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

from pathlib import Path

import matplotlib as mpl

PROJECT_ROOT = _RP("")
FIG_ROOT = PROJECT_ROOT / "01_Memoria" / "figuras"

# Paleta de la memoria
VERDE = "#5fbe1c"
VERDE_OSCURO = "#3d7d12"
VERDE_CLARO = "#cde9b5"
VERDE_TINTE = "#eef7e6"
GRIS_OSCURO = "#3a3a3a"
GRIS = "#7f7f7f"
GRIS_CLARO = "#d9d9d9"
GRIS_TEXTO = "#555555"

# Ancho útil de texto de la plantilla (A4 con márgenes de 2.5 cm), en pulgadas
ANCHO_TEXTO_IN = 16.0 / 2.54


def aplicar_estilo() -> None:
    """Configura matplotlib con el estilo de la memoria."""
    mpl.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "axes.edgecolor": GRIS_OSCURO,
        "axes.linewidth": 0.6,
        "axes.labelcolor": "black",
        "xtick.color": GRIS_OSCURO,
        "ytick.color": GRIS_OSCURO,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "grid.color": GRIS_CLARO,
        "grid.linewidth": 0.5,
        "legend.frameon": False,
        "svg.fonttype": "path",
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.03,
    })


def ruta_salida(capitulo: str, nombre: str) -> Path:
    """Devuelve la ruta de una figura dentro de figuras/<capitulo>/ y crea la carpeta."""
    carpeta = FIG_ROOT / capitulo
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta / nombre
