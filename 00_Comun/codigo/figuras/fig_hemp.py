"""Figura de las componentes del pulso electromagnético de gran altitud (HEMP).

La componente E1 se representa con la forma de onda normalizada de la IEC 61000-2-9
(doble exponencial): E(t) = E0 k (exp(-a t) - exp(-b t)), con E0 = 50 kV/m,
a = 4e7 1/s, b = 6e8 1/s y k = 1.3. Las componentes E2 y E3 se representan de forma
orientativa, solo para situar su escala temporal y su orden de magnitud.

Uso:
    python 00_Comun/codigo/figuras/fig_hemp.py
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import NDArray

from estilo import (ANCHO_TEXTO_IN, GRIS, GRIS_OSCURO, GRIS_TEXTO, VERDE, VERDE_CLARO,
                    VERDE_OSCURO, aplicar_estilo, ruta_salida)

# Parámetros de la forma de onda E1 (IEC 61000-2-9)
E0_E1 = 50e3      # V/m
A_E1 = 4.0e7      # 1/s
B_E1 = 6.0e8      # 1/s
K_E1 = 1.3

# Aproximación orientativa de la componente E2 (doble exponencial)
E0_E2 = 100.0     # V/m
A_E2 = 1.0e3      # 1/s
B_E2 = 6.0e8      # 1/s


@dataclass(frozen=True)
class ParametrosPulso:
    pico: float           # V/m
    instante_pico: float  # s
    subida_10_90: float   # s
    fwhm: float           # s


def campo_e1(t: NDArray[np.float64]) -> NDArray[np.float64]:
    """Campo eléctrico E1 normalizado por la IEC 61000-2-9, en V/m."""
    return E0_E1 * K_E1 * (np.exp(-A_E1 * t) - np.exp(-B_E1 * t))


def campo_e2(t: NDArray[np.float64]) -> NDArray[np.float64]:
    """Aproximación orientativa de la componente E2, en V/m."""
    return E0_E2 * (np.exp(-A_E2 * t) - np.exp(-B_E2 * t))


def parametros_e1(n: int = 2_000_001, t_max: float = 300e-9) -> ParametrosPulso:
    """Calcula pico, tiempo de subida (10-90 %) y anchura a media altura de E1."""
    t = np.linspace(0.0, t_max, n)
    e = campo_e1(t)
    i_pico = int(np.argmax(e))
    pico = float(e[i_pico])
    t10 = t[np.argmax(e >= 0.1 * pico)]
    t90 = t[np.argmax(e >= 0.9 * pico)]
    sobre_mitad = t[e >= 0.5 * pico]
    return ParametrosPulso(pico=pico, instante_pico=float(t[i_pico]),
                           subida_10_90=float(t90 - t10),
                           fwhm=float(sobre_mitad[-1] - sobre_mitad[0]))


def generar(salida: Path | None = None) -> Path:
    aplicar_estilo()
    salida = salida or ruta_salida("3_contexto_geopolitico", "hemp_componentes.svg")
    par = parametros_e1()

    fig, (ax, ins) = plt.subplots(1, 2, figsize=(ANCHO_TEXTO_IN, 3.0),
                                  gridspec_kw={"width_ratios": [1.9, 1.0], "wspace": 0.28})

    # E1
    t1 = np.logspace(-10.5, -5.5, 600)
    ax.loglog(t1, campo_e1(t1), color=VERDE_OSCURO, lw=1.6, zorder=3)
    # E2 (orientativa)
    t2 = np.logspace(-8, 0.3, 600)
    ax.loglog(t2, campo_e2(t2), color=VERDE, lw=1.4, ls=(0, (5, 2)), zorder=3)
    # E3 (orientativa): banda de orden de magnitud
    ax.fill_between([1.0, 300.0], 1e-3, 1e-1, color=VERDE_CLARO, alpha=0.9, lw=0, zorder=2)
    ax.plot([1.0, 300.0, 300.0, 1.0, 1.0], [1e-3, 1e-3, 1e-1, 1e-1, 1e-3],
            color=VERDE, lw=0.8, ls=(0, (3, 2)), zorder=2)

    ax.set_xlim(1e-10, 1e3)
    ax.set_ylim(1e-6, 2e5)
    ax.set_xlabel("Tiempo desde la detonación, $t$ (s)")
    ax.set_ylabel("Campo eléctrico, $E$ (V/m)")
    ax.grid(True, which="major")

    # Rótulos de las componentes
    ax.annotate("E1", xy=(5e-9, 4.2e4), xytext=(1.6e-10, 3e3),
                fontsize=10, fontweight="bold", color=VERDE_OSCURO,
                arrowprops=dict(arrowstyle="-", color=GRIS, lw=0.6))
    ax.text(1.6e-10, 9e2, "50 kV/m · ns\nElectrónica de\nestado sólido",
            fontsize=7.5, color=GRIS_TEXTO, va="top")
    ax.text(4e-6, 2.2e2, "E2", fontsize=10, fontweight="bold", color=VERDE)
    ax.text(4e-6, 3.5e1, "≈ 100 V/m · µs–s\nSimilar al rayo",
            fontsize=7.5, color=GRIS_TEXTO, va="top")
    ax.text(1.4, 1.6e-2, "E3", fontsize=10, fontweight="bold", color=VERDE_OSCURO)
    ax.text(0.5, 6e-4, "s–min\nLíneas de gran\nlongitud (red\neléctrica)",
            fontsize=7.5, color=GRIS_TEXTO, va="top")
    ax.set_title("(a) Componentes del pulso", fontsize=9, loc="left")

    # Detalle lineal de E1
    tl = np.linspace(0.0, 100e-9, 2000)
    ins.plot(tl * 1e9, campo_e1(tl) / 1e3, color=VERDE_OSCURO, lw=1.5)
    ins.axhline(par.pico / 2e3, color=GRIS, lw=0.6, ls=":")
    ins.set_xlim(0, 100)
    ins.set_ylim(0, 55)
    ins.set_xlabel("$t$ (ns)")
    ins.set_ylabel("$E$ (kV/m)")
    ins.grid(True)
    ins.set_title("(b) Detalle de E1 (IEC 61000-2-9)", fontsize=9, loc="left")
    ins.text(97, 52, f"Pico: {par.pico / 1e3:.0f} kV/m\n"
                     f"Subida 10–90 %: {par.subida_10_90 * 1e9:.1f} ns\n"
                     f"Anchura a media altura: {par.fwhm * 1e9:.0f} ns",
             fontsize=7.5, color=GRIS_OSCURO, va="top", ha="right")

    fig.savefig(salida)
    fig.savefig(salida.with_suffix(".png"), dpi=300)
    plt.close(fig)
    return salida


if __name__ == "__main__":
    print(f"Figura generada: {generar()}")
