"""Figuras del modelo aerodinámico del 747-8I con el estilo de la memoria."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import aerosandbox as asb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as onp  # noqa: E402

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
from estilo import (ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, VERDE,  # noqa: E402
                    VERDE_OSCURO, aplicar_estilo, ruta_salida)

from .polares_747 import AjusteParabolico, Metricas, Polar  # noqa: E402

CAPITULO = "8_dimensionado_inicial"


def _formato_decimal(ax: plt.Axes) -> None:
    ax.grid(True)


def figura_polares(
    polares: list[tuple[Polar, AjusteParabolico, Metricas, str]],
    nombre: str = "polares_crucero_747_8i.svg",
    carpeta: Path | None = None,
) -> Path:
    """Dos paneles: (a) CL frente a CD con el ajuste parabólico y (b) L/D frente a CL."""
    aplicar_estilo()
    colores = [VERDE, GRIS_OSCURO, GRIS]
    estilos = ["-", "-", "-"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(ANCHO_TEXTO_IN, 0.42 * ANCHO_TEXTO_IN))
    for (pol, aj, met, etiqueta), col, ls in zip(polares, colores, estilos):
        m = pol.CL >= -0.02
        ax1.plot(pol.CD[m], pol.CL[m], ls, color=col, lw=1.2, label=etiqueta)
        cl_fit = onp.linspace(aj.rango_CL[0], aj.rango_CL[1], 50)
        ax1.plot(aj.evaluar(cl_fit), cl_fit, "--", color=col, lw=0.8)
        ax2.plot(pol.CL[m], pol.L_D[m], ls, color=col, lw=1.2, label=etiqueta)
        ax2.plot([met.CL_LD_max], [met.LD_max], "o", ms=3.5, color=col)
        ax2.plot([met.CL_alcance], [met.LD_alcance], "s", ms=3.5, mfc="white", mec=col)
        ax1.plot([met.CL_LD_max / met.LD_max], [met.CL_LD_max], "o", ms=3.5, color=col)
    ax1.set_xlabel(r"Coeficiente de resistencia, $C_D$")
    ax1.set_ylabel(r"Coeficiente de sustentación, $C_L$")
    ax2.set_xlabel(r"Coeficiente de sustentación, $C_L$")
    ax2.set_ylabel(r"Eficiencia aerodinámica, $L/D$")
    ax1.set_xlim(left=0)
    ax2.set_ylim(bottom=0)
    for ax, letra in ((ax1, "(a)"), (ax2, "(b)")):
        _formato_decimal(ax)
        ax.text(0.02, 0.97, letra, transform=ax.transAxes, va="top", ha="left")
    ax1.plot([], [], "--", color=GRIS, lw=0.8, label="Ajuste parabólico")
    ax2.plot([], [], "o", ms=3.5, color=GRIS, label=r"$(L/D)_\mathrm{máx}$")
    ax2.plot([], [], "s", ms=3.5, mfc="white", mec=GRIS, label=r"$0.866\,(L/D)_\mathrm{máx}$")
    ax1.legend(loc="lower right")
    ax2.legend(loc="lower center")
    fig.tight_layout()
    ruta = (carpeta / nombre) if carpeta else ruta_salida(CAPITULO, nombre)
    fig.savefig(ruta)
    plt.close(fig)
    return ruta


def _contorno_ala(ala: asb.Wing, vista: str) -> list[onp.ndarray]:
    """Polígonos de un ala en planta ('xy'), perfil ('xz') o frente ('yz')."""
    ba = onp.array([xs.xyz_le for xs in ala.xsecs])
    bs = onp.array([onp.asarray(xs.xyz_le) + onp.array([xs.chord, 0, 0]) for xs in ala.xsecs])
    i, j = {"xy": (0, 1), "xz": (0, 2), "yz": (1, 2)}[vista]
    poli = onp.vstack([ba, bs[::-1]])[:, [i, j]]
    polis = [poli]
    if ala.symmetric:
        espejo = poli.copy()
        if vista in ("xy", "yz"):
            espejo[:, 0 if vista == "yz" else 1] *= -1
        polis.append(espejo)
    return polis


def _contorno_cuerpo(fus: asb.Fuselage, vista: str) -> list[onp.ndarray]:
    x = onp.array([xs.xyz_c[0] for xs in fus.xsecs])
    y = onp.array([xs.xyz_c[1] for xs in fus.xsecs])
    z = onp.array([xs.xyz_c[2] for xs in fus.xsecs])
    w = onp.array([xs.width for xs in fus.xsecs])
    h = onp.array([xs.height for xs in fus.xsecs])
    if vista == "xy":
        return [onp.column_stack([onp.r_[x, x[::-1]], onp.r_[y + w / 2, (y - w / 2)[::-1]]])]
    if vista == "xz":
        return [onp.column_stack([onp.r_[x, x[::-1]], onp.r_[z + h / 2, (z - h / 2)[::-1]]])]
    k = int(onp.argmax(w * h))
    t = onp.linspace(0, 2 * onp.pi, 80)
    return [onp.column_stack([y[k] + w[k] / 2 * onp.cos(t), z[k] + h[k] / 2 * onp.sin(t)])]


def figura_geometria(avion: asb.Airplane, nombre: str = "geometria_aerosandbox_747_8i.svg",
                     carpeta: Path | None = None) -> Path:
    """Vistas en planta, lateral y frontal del modelo de AeroSandbox."""
    aplicar_estilo()
    fig = plt.figure(figsize=(ANCHO_TEXTO_IN, 0.80 * ANCHO_TEXTO_IN))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.15, 1.0], height_ratios=[1.0, 0.42],
                          wspace=0.15, hspace=0.32)
    ax_p = fig.add_subplot(gs[0, 0])
    ax_f = fig.add_subplot(gs[0, 1])
    ax_l = fig.add_subplot(gs[1, :])

    def dibujar(ax: plt.Axes, vista: str) -> None:
        for fus in avion.fuselages:
            relleno = GRIS_CLARO if fus.name == "Fuselaje" else "white"
            for p in _contorno_cuerpo(fus, vista):
                a, b = (p[:, 0], p[:, 1])
                if vista == "xy":
                    a, b = p[:, 1], -p[:, 0]
                ax.fill(a, b, color=relleno, ec=GRIS_OSCURO, lw=0.5, zorder=2 if fus.name == "Fuselaje" else 3)
        for ala in avion.wings:
            color = VERDE if ala.name == "Ala" else VERDE_OSCURO
            for p in _contorno_ala(ala, vista):
                a, b = (p[:, 0], p[:, 1])
                if vista == "xy":
                    a, b = p[:, 1], -p[:, 0]
                ax.fill(a, b, color=color, alpha=0.35, ec=color, lw=0.6, zorder=1)
        ax.set_aspect("equal")
        ax.grid(False)

    dibujar(ax_p, "xy")
    ax_p.set_xlabel("y (m)")
    ax_p.set_ylabel("x (m)")
    ax_p.set_yticks([0, -20, -40, -60])
    ax_p.set_yticklabels(["0", "20", "40", "60"])
    dibujar(ax_f, "yz")
    ax_f.set_xlabel("y (m)")
    ax_f.set_ylabel("z (m)")
    dibujar(ax_l, "xz")
    ax_l.set_xlabel("x (m)")
    ax_l.set_ylabel("z (m)")
    ruta = (carpeta / nombre) if carpeta else ruta_salida(CAPITULO, nombre)
    fig.savefig(ruta)
    plt.close(fig)
    return ruta
