"""Esquema de los perfiles de las misiones de diseño (sin escala).

Panel (a): misión de diseño de transporte presidencial (MD-1), Joint Base Andrews -
Tokio, con espera de reserva.
Panel (b): misión de mando (MD-2). Parte de un punto P del crucero de la MD-1 en el que
estalla la crisis. Si queda combustible, la aeronave pasa directamente a la órbita (rama
A, que no se calcula); si no, aterriza, reposta y vuelve a despegar (rama B). Después
orbita sobre la base segura y se reabastece en vuelo cada 12 h hasta completar 72 h desde
el despegue. Los segmentos numerados son los de la rama B, que parte
de un estado conocido (depósitos llenos) y es el caso que se comprueba.

Las abscisas no están a escala; las altitudes son orientativas. Las estaciones se
numeran como en las tablas de segmentos del capítulo de definición de la misión.

Uso:
    python 00_Comun/codigo/figuras/fig_perfiles_mision.py
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from estilo import (ANCHO_TEXTO_IN, GRIS_OSCURO, GRIS_TEXTO, VERDE, VERDE_CLARO,
                    VERDE_OSCURO, aplicar_estilo, ruta_salida)

FT_A_KM = 0.3048e-3
ALT_MANPADS_FT = 20_000.0


@dataclass(frozen=True)
class Perfil:
    """Perfil esquemático: abscisa adimensional, altitud en ft y etiquetas de segmento."""

    x: tuple[float, ...]
    h_ft: tuple[float, ...]
    estaciones: tuple[int, ...]       # índice del punto asociado a cada estación
    segmentos: tuple[str, ...]        # etiqueta del tramo entre estaciones consecutivas
    # desplazamiento (dx, dz en km) de cada etiqueta respecto a su posición por defecto
    desplazamientos: tuple[tuple[float, float], ...] | None = None


# MD-1: 0 arranque, 1 fin despegue, 2 inicio crucero, 3 fin crucero, 4 fin descenso,
# 5 fin espera, 6 parada. El desvío al alternativo y el 10 % de reserva se suman a la
# distancia de crucero y no se dibujan como segmentos.
MD1 = Perfil(
    x=(0.0, 0.6, 1.6, 2.4, 6.4, 7.0, 7.9, 9.0, 9.7),
    h_ft=(0, 0, 20_000, 37_000, 41_000, 41_000, 1_500, 1_500, 0),
    estaciones=(0, 1, 3, 5, 6, 7, 8),
    segmentos=("Calentamiento\ny despegue", "Ascenso y\naceleración",
               "Crucero escalonado\nKADW–RJTT + reservas", "Descenso",
               "Espera\n30 min", "Aterrizaje"),
    desplazamientos=((-0.15, 0), (0, 0), (0, 0), (0, 0), (0, 0), (0, 0)),
)

# MD-2 (rama B): 0 inicio del despegue tras repostar, 1 fin despegue, 2 inicio de la
# órbita, 3 primer reabastecimiento, 4 fin de la última órbita, 5 fin descenso,
# 6 fin espera, 7 parada.
ALT_ORBITA_FT = 33_000
MD2 = Perfil(
    x=(1.2, 1.8, 2.7, 3.5, 6.6, 9.6, 10.3, 11.3, 12.1),
    h_ft=(0, 0, 20_000, ALT_ORBITA_FT, ALT_ORBITA_FT, ALT_ORBITA_FT, 1_500, 1_500, 0),
    estaciones=(0, 1, 3, 4, 5, 6, 7, 8),
    segmentos=("Despegue\ntras repostar", "Ascenso\nmáximo", "Órbita 12 h",
               "Órbitas y reabastecimientos\ncada 12 h hasta 72 h", "Descenso\na la base",
               "Espera\n30 min", "Aterrizaje"),
    desplazamientos=((-0.2, 0), (1.15, -3.8), (0, 0), (0, 0), (0.65, -2.5),
                     (-0.1, 0), (0.25, 0)),
)

# Punto P de la MD-1 en el que estalla la crisis (abscisa en el panel a) y ramas de
# entrada a la MD-2 (panel b), que parten de P a la altitud de crucero.
X_P_MD1 = 4.4
X_P_MD2 = 0.0
RAMA_A_X = (X_P_MD2, 3.5)
RAMA_B_X = (X_P_MD2, 0.6, 0.95, 1.2)
RAMA_B_H_FT = (None, 1_500, 0, 0)   # el primer valor se toma de la altitud en P


def _estilo_ejes(ax: plt.Axes, titulo: str) -> None:
    ax.axhspan(0, ALT_MANPADS_FT * FT_A_KM, color=VERDE_CLARO, alpha=0.35, lw=0)
    ax.axhline(ALT_MANPADS_FT * FT_A_KM, color=VERDE, lw=0.6, ls=(0, (4, 2)))
    ax.set_ylim(0, 15.5)
    ax.set_yticks([0, 5, 10, 15])
    ax.set_ylabel("Altitud (km)")
    ax.set_xticks([])
    ax.set_title(titulo, loc="left", fontsize=9)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)


def _dibujar(ax: plt.Axes, p: Perfil) -> None:
    x = np.asarray(p.x)
    z = np.asarray(p.h_ft) * FT_A_KM
    ax.plot(x, z, color=GRIS_OSCURO, lw=1.5, zorder=3)
    for n, i in enumerate(p.estaciones):
        ax.plot(x[i], z[i], "o", ms=9, mfc="white", mec=GRIS_OSCURO, mew=0.8, zorder=4)
        ax.text(x[i], z[i], str(n), ha="center", va="center", fontsize=6.5, zorder=5)
    for k, etiqueta in enumerate(p.segmentos):
        i0, i1 = p.estaciones[k], p.estaciones[k + 1]
        dx, dz = p.desplazamientos[k] if p.desplazamientos else (0.0, 0.0)
        xm = 0.5 * (x[i0] + x[i1]) + dx
        zm = max(z[i0:i1 + 1]) + 0.9 + dz
        ax.text(xm, zm, etiqueta, ha="center", va="bottom", fontsize=6.5, color=GRIS_TEXTO)


def altitud_p_ft() -> float:
    """Altitud de la MD-1 en el punto P."""
    return float(np.interp(X_P_MD1, MD1.x, MD1.h_ft))


def _panel_md1(ax1: plt.Axes, titulo: str) -> None:
    h_p = altitud_p_ft() * FT_A_KM
    _estilo_ejes(ax1, titulo)
    _dibujar(ax1, MD1)
    ax1.text(8.1, ALT_MANPADS_FT * FT_A_KM - 0.4, "≈ 20 000 ft (MANPADS)",
             fontsize=6.5, color=VERDE_OSCURO, va="top")
    ax1.plot(X_P_MD1, h_p, "D", ms=6, color=VERDE_OSCURO, zorder=6)
    ax1.annotate("P: estalla la crisis\n(punto cualquiera del crucero)", xy=(X_P_MD1, h_p),
                 xytext=(X_P_MD1, 7.2), ha="center", fontsize=6.5, color=VERDE_OSCURO,
                 arrowprops={"arrowstyle": "-", "color": VERDE_OSCURO, "lw": 0.6})


def _panel_md2(ax2: plt.Axes, titulo: str) -> None:
    h_p = altitud_p_ft() * FT_A_KM
    _estilo_ejes(ax2, titulo)
    _dibujar(ax2, MD2)
    h_orb = ALT_ORBITA_FT * FT_A_KM
    ax2.plot(RAMA_A_X, (h_p, h_orb), color=VERDE_OSCURO, lw=1.3, ls=(0, (5, 2)), zorder=3)
    ax2.text(1.75, 12.9, "Rama A: pasa directamente\na la órbita (no se calcula)",
             ha="center", va="bottom", fontsize=6.3, color=VERDE_OSCURO)
    h_b = [h_p] + [h * FT_A_KM for h in RAMA_B_H_FT[1:]]
    ax2.plot(RAMA_B_X, h_b, color=GRIS_OSCURO, lw=1.2, ls=(0, (1.5, 1.5)), zorder=3)
    ax2.text(0.45, 7.0, "Rama B: aterriza\ny reposta",
             ha="left", va="bottom", fontsize=6.3, color=GRIS_TEXTO)
    ax2.plot(X_P_MD2, h_p, "D", ms=6, color=VERDE_OSCURO, zorder=6)
    ax2.text(12.4, ALT_MANPADS_FT * FT_A_KM - 0.4, "≈ 20 000 ft (MANPADS)", ha="right",
             fontsize=6.5, color=VERDE_OSCURO, va="top")
    ax2.text(X_P_MD2 - 0.3, h_p, "P", ha="right", va="center", fontsize=7, color=VERDE_OSCURO)
    th = np.linspace(0, 2 * np.pi, 80)
    for xc in (4.3, 5.6, 7.4, 8.7):
        ax2.plot(xc + 0.22 * np.cos(th), h_orb + 0.45 * np.sin(th), color=VERDE_OSCURO, lw=0.7)
    x_aar = MD2.x[4]
    ax2.annotate("", xy=(x_aar, h_orb - 0.6), xytext=(x_aar, h_orb - 2.8),
                 arrowprops={"arrowstyle": "->", "color": VERDE_OSCURO, "lw": 0.9})
    ax2.text(x_aar, h_orb - 3.0, "Reabastecimiento en vuelo", ha="center", va="top",
             fontsize=6.3, color=VERDE_OSCURO)
    ax2.set_xlim(-0.6, 12.5)


def generar(salida: Path | None = None) -> Path:
    """Figura con los dos perfiles en paneles (a) y (b)."""
    aplicar_estilo()
    salida = salida or ruta_salida("4_mision_conops", "perfiles_mision.svg")
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(ANCHO_TEXTO_IN, 5.8),
                                   gridspec_kw={"hspace": 0.38})
    _panel_md1(ax1, "(a) MD-1: transporte presidencial Andrews–Tokio (misión de dimensionado)")
    _panel_md2(ax2, "(b) MD-2: crisis con el presidente a bordo (misión de comprobación)")
    fig.savefig(salida)
    fig.savefig(salida.with_suffix(".png"), dpi=300)
    plt.close(fig)
    return salida


PANELES = {"MD-1": _panel_md1, "MD-2": _panel_md2}


def generar_panel(mision: str, salida: Path) -> Path:
    """Figura de un solo perfil (MD-1 o MD-2), sin título, en SVG y PNG."""
    aplicar_estilo()
    fig, ax = plt.subplots(figsize=(ANCHO_TEXTO_IN, 2.9))
    PANELES[mision](ax, "")
    fig.savefig(salida)
    fig.savefig(salida.with_suffix(".png"), dpi=300)
    plt.close(fig)
    return salida


if __name__ == "__main__":
    print(f"Figura generada: {generar()}")
