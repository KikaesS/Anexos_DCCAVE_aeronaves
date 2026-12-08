"""Figura de masa y centrado del tren de la MD-1 final (capítulo 13 de la memoria).

Combina los límites de ALAS del caso MD1_ih30_m053 con los estados y los extremos
de llenado del predimensionamiento del tren (tabla tab:centrado-tren-md1). Uso:

    python -m tren.figura_masa_cg            (desde 02_Codigo)
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo"))

from aerodinamica_13.lectura import leer_grafico, serie  # noqa: E402
from figuras.estilo import (  # noqa: E402
    ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, VERDE_OSCURO, aplicar_estilo, ruta_salida,
)

CASO = RAIZ / "03_Resultados" / "aerodinamica_13" / "casos" / "MD1_ih30_m053"
AZUL = "#2f5d8a"

# Cuerda media aerodinámica deducida de los estados de ALAS (35.959 m = 29.93 %).
X_BA_CMA_M = 33.026
CMA_M = 9.802

# Estados del tren: nombre, masa (t), CG (m), extremos de llenado (m), directo de ALAS.
ESTADOS = [
    ("Despegue a MTOW", 337.300, 35.672, (34.572, 36.691), True),
    ("Despegue de Andrews", 322.012, 35.959, (34.371, 37.027), True),
    ("Toma a MLW", 236.110, 36.198, (34.272, 37.268), False),
    ("Llegada a Haneda", 218.499, 35.573, (34.648, 36.598), True),
]
# Límite delantero de rotación a la MTOW (% CMA) y CG nominal.
ROTACION_CM_CTE = (23.52, 24.30)
ROTACION_TODO = (20.93, 26.91)
CG_NOMINAL_MTOW = 27.00


def pct_cma(x_m: float) -> float:
    """Posición desde el morro (m) expresada en % de la CMA."""
    return 100.0 * (x_m - X_BA_CMA_M) / CMA_M


def figura(destino: Path | None = None) -> Path:
    aplicar_estilo()
    g = leer_grafico(CASO, "cg_envelope")
    fig, (a, b) = plt.subplots(1, 2, figsize=(ANCHO_TEXTO_IN, 3.5), layout="constrained",
                               gridspec_kw={"width_ratios": (2.6, 1)}, sharey=False)

    rot = serie(g, 1, "rotation CG limit")
    a.plot(rot["x"], rot["y"] / 1e3, color=AZUL, ls="--", lw=1.1, label="Límite de rotación (ALAS)")
    morro = float(serie(g, 1, "min nose load CG limit")["x"][0])
    a.axvline(morro, color=GRIS_OSCURO, ls=":", lw=1.1, label="Límite por carga en morro (ALAS)")
    fc = serie(g, 1, "fuel curve")
    a.plot(fc["x"], fc["y"] / 1e3, color=GRIS, lw=1.0, label="Curva de llenado (ALAS)")

    for i, (nombre, m, x, (xd, xt), directo) in enumerate(ESTADOS):
        if nombre in ("Despegue a MTOW", "Toma a MLW"):
            a.plot([pct_cma(xd), pct_cma(xt)], [m, m], color=VERDE_OSCURO, lw=1.0,
                   marker="|", ms=7, label="Extremos de llenado" if i == 0 else None)
        a.plot(pct_cma(x), m, "o", ms=4.5, color=VERDE_OSCURO,
               mfc=VERDE_OSCURO if directo else "white", zorder=5)
        a.annotate(nombre, (pct_cma(x), m), xytext=(5, 4), textcoords="offset points",
                   fontsize=8, color=GRIS_OSCURO,
                   bbox=dict(fc="white", ec="none", pad=0.5, alpha=0.85), zorder=6)
    a.set_xlim(10, 45)
    a.set_ylim(200, 350)
    a.set_xlabel("Centro de gravedad (% CMA)")
    a.set_ylabel("Masa (t)")
    fig.legend(loc="outside lower center", ncol=4, fontsize=7.5, handlelength=1.8)
    a.text(0.0, 1.03, "(a)", transform=a.transAxes, fontsize=9)

    for y, (lo, hi), et in ((1, ROTACION_TODO, "Empuje y $C_m$\nvariables"),
                            (0, ROTACION_CM_CTE, "$C_m$ constante")):
        b.plot([lo, hi], [y, y], color=AZUL, lw=2.2, solid_capstyle="butt")
        b.text((lo + hi) / 2, y + 0.18, et, ha="center", va="bottom", fontsize=8, color=GRIS_OSCURO)
    b.axvline(CG_NOMINAL_MTOW, color=VERDE_OSCURO, ls="--", lw=1.1)
    b.text(CG_NOMINAL_MTOW + 0.2, -0.55, "CG nominal", fontsize=8, color=VERDE_OSCURO)
    b.set_xlim(20, 30)
    b.set_ylim(-0.7, 1.9)
    b.set_yticks([])
    b.set_xlabel("Límite delantero (% CMA)")
    b.text(0.0, 1.03, "(b)", transform=b.transAxes, fontsize=9)

    for ax in (a, b):
        ax.grid(True, color=GRIS_CLARO, lw=0.5)
        ax.set_axisbelow(True)
        for lado in ("top", "right"):
            ax.spines[lado].set_visible(False)
    b.spines["left"].set_visible(False)

    destino = destino or ruta_salida("12_tren", "masa_cg_md1_final.svg")
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino)
    plt.close(fig)
    return destino


if __name__ == "__main__":
    print(figura())
