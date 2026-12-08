"""Figura de exposición a las amenazas a lo largo de las fases de la misión.

El panel superior muestra un perfil de misión esquemático (sin escala) con la banda de
alcance típico de los MANPADS; el inferior, una matriz cualitativa de exposición de la
aeronave a cada amenaza en cada fase. La valoración es de elaboración propia a partir
de las fuentes citadas en el capítulo de definición de la misión.

Uso:
    python 00_Comun/codigo/figuras/fig_amenazas_fases.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from estilo import (ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, GRIS_TEXTO, VERDE,
                    VERDE_CLARO, VERDE_OSCURO, aplicar_estilo, ruta_salida)

FASES: list[str] = [
    "Preparación\npara la salida", "Despegue", "Ascenso", "Crucero",
    "Espera /\nórbita", "Descenso", "Aproximación\ny aterrizaje", "En tierra\n(destino)",
]

# Altitud orientativa (km) en los extremos de cada fase, para el perfil esquemático
PERFIL_X = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 4.12, 5.0, 6.0, 7.0, 8.0])
PERFIL_Z = np.array([0.0, 0.0, 3.0, 11.5, 11.5, 10.0, 10.0, 4.0, 0.0, 0.0])
ALCANCE_MANPADS_KM = 6.1  # ~20 000 ft, Bolkcom y Elias (CRS RL31741)

AMENAZAS: list[str] = [
    "Ataque contra la base\n(balístico, crucero, hipersónico)",
    "MANPADS",
    "HEMP: componentes E1 y E2",
    "HEMP: E3 y pérdida de infraestructura",
    "Ciberataque y guerra electrónica",
    "Sabotaje y espionaje en tierra",
]

# Nivel de exposición: 0 nula, 1 baja, 2 media, 3 alta (valoración cualitativa)
EXPOSICION = np.array([
    [3, 2, 0, 0, 0, 0, 0, 1],
    [1, 3, 2, 0, 0, 1, 3, 2],
    [3, 3, 3, 3, 3, 3, 3, 3],
    [2, 0, 0, 0, 0, 0, 1, 3],
    [2, 2, 2, 2, 3, 2, 2, 2],
    [1, 0, 0, 0, 0, 0, 0, 3],
])

NIVELES = ["Nula", "Baja", "Media", "Alta"]
COLORES_NIVEL = ["#ffffff", VERDE_CLARO, VERDE, VERDE_OSCURO]


def generar(salida: Path | None = None) -> Path:
    aplicar_estilo()
    salida = salida or ruta_salida("3_contexto_geopolitico", "editables/amenazas_fases_matplotlib.svg")
    n_fases = len(FASES)

    fig, (ax_p, ax_m) = plt.subplots(
        2, 1, figsize=(ANCHO_TEXTO_IN, 5.4), sharex=True,
        gridspec_kw={"height_ratios": [1.0, 1.55], "hspace": 0.06})

    # Panel superior: perfil esquemático
    ax_p.axhspan(0, ALCANCE_MANPADS_KM, color=VERDE_CLARO, alpha=0.45, lw=0)
    ax_p.axhline(ALCANCE_MANPADS_KM, color=VERDE, lw=0.7, ls=(0, (4, 2)))
    ax_p.text(0.06, ALCANCE_MANPADS_KM - 0.5,
              "Alcance típico\nde los MANPADS\n(≈ 20 000 ft)",
              ha="left", va="top", fontsize=7.5, color=VERDE_OSCURO)
    ax_p.plot(PERFIL_X, PERFIL_Z, color=GRIS_OSCURO, lw=1.6, zorder=3)
    # Órbita de comunicaciones durante la espera
    th = np.linspace(0, 2 * np.pi, 100)
    ax_p.plot(4.56 + 0.26 * np.cos(th), 10.0 + 0.95 * np.sin(th), color=VERDE_OSCURO,
              lw=0.9, zorder=3)
    ax_p.text(4.56, 12.4, "Órbita de comunicaciones", ha="center", va="bottom",
              fontsize=7, color=GRIS_TEXTO)
    for x in range(1, n_fases):
        ax_p.axvline(x, color=GRIS_CLARO, lw=0.6, zorder=1)
    ax_p.set_ylim(0, 14.5)
    ax_p.set_yticks([0, 6, 12])
    ax_p.set_ylabel("Altitud (km)")
    ax_p.tick_params(axis="x", length=0)
    for lado in ("top", "right"):
        ax_p.spines[lado].set_visible(False)

    # Panel inferior: matriz de exposición
    cmap = ListedColormap(COLORES_NIVEL)
    ax_m.imshow(EXPOSICION, cmap=cmap, vmin=-0.5, vmax=3.5, aspect="auto",
                extent=(0, n_fases, len(AMENAZAS), 0))
    for x in range(n_fases + 1):
        ax_m.axvline(x, color=GRIS_CLARO, lw=0.6)
    for y in range(len(AMENAZAS) + 1):
        ax_m.axhline(y, color=GRIS_CLARO, lw=0.6)
    ax_m.set_yticks(np.arange(len(AMENAZAS)) + 0.5, AMENAZAS, fontsize=7.5)
    ax_m.set_xticks(np.arange(n_fases) + 0.5, FASES, fontsize=7.5)
    ax_m.tick_params(length=0)
    ax_m.set_xlim(0, n_fases)
    for spine in ax_m.spines.values():
        spine.set_visible(False)

    leyenda = [Patch(facecolor=c, edgecolor=GRIS, lw=0.5, label=n)
               for c, n in zip(COLORES_NIVEL[1:], NIVELES[1:])]
    ax_m.legend(handles=leyenda, title="Exposición", loc="upper center",
                bbox_to_anchor=(0.5, -0.17), ncol=3, title_fontsize=8,
                handlelength=1.4, columnspacing=1.6)

    fig.align_ylabels([ax_p, ax_m])
    fig.savefig(salida)
    fig.savefig(salida.with_suffix(".png"), dpi=300)
    plt.close(fig)
    return salida


if __name__ == "__main__":
    print(f"Figura generada: {generar()}")
