"""Figuras del capítulo 8 a partir de resultados_capitulo8.json.

Ejecución desde la raíz del proyecto, después de calcular_capitulo8.py:
    python 01_Programa_Raymer/codigo/dimensionado_inicial/figuras_capitulo8.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))

from estilo import (ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, VERDE,  # noqa: E402
                    VERDE_CLARO, VERDE_OSCURO, aplicar_estilo, ruta_salida)

CAPITULO = "8_dimensionado_inicial"


def cargar() -> dict:
    return json.loads((AQUI / "resultados_capitulo8.json").read_text(encoding="utf-8"))


def fig_metodo_grafico(r: dict) -> Path:
    """Método gráfico del Tema 1 e historia de la iteración directa."""
    po = r["primer_orden"]
    mg = po["metodo_grafico"]
    w_sup = np.array(mg["w0_supuesto"]) / 1e3
    w_calc = np.array(mg["w0_calculado"]) / 1e3
    hist = np.array(po["historia_iteracion"]) / 1e3

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(ANCHO_TEXTO_IN, 2.6))
    ax1.plot(w_sup, w_calc, color=VERDE_OSCURO, lw=1.2, label="$W_0$ calculado")
    ax1.plot(w_sup, w_sup, color=GRIS, lw=0.8, ls="--", label="$W_0$ calculado $=$ supuesto")
    ax1.plot(po["w0"] / 1e3, po["w0"] / 1e3, "o", color=VERDE, ms=5, zorder=3)
    ax1.annotate(f"{po['w0'] / 1e3:.1f} t", (po["w0"] / 1e3, po["w0"] / 1e3),
                 xytext=(10, -14), textcoords="offset points", fontsize=8)
    ax1.set_xlabel("$W_0$ supuesto (t)")
    ax1.set_ylabel("$W_0$ calculado (t)")
    ax1.set_xlim(w_sup.min(), w_sup.max())
    ax1.set_ylim(w_sup.min(), w_sup.max())
    ax1.grid(True)
    ax1.legend(loc="upper left")
    ax1.text(0.02, 0.02, "(a)", transform=ax1.transAxes)

    it = np.arange(1, len(hist) + 1)
    ax2.plot(it, hist[:, 1], "o-", color=VERDE_OSCURO, ms=3, lw=1.0)
    ax2.axhline(po["w0"] / 1e3, color=GRIS, lw=0.8, ls="--")
    ax2.set_xlabel("Iteración")
    ax2.set_ylabel("$W_0$ (t)")
    ax2.set_xlim(0.5, 12.5)
    ax2.grid(True)
    ax2.text(0.02, 0.02, "(b)", transform=ax2.transAxes)
    fig.tight_layout()
    ruta = ruta_salida(CAPITULO, "w0_primer_orden.svg")
    fig.savefig(ruta)
    plt.close(fig)
    return ruta


def fig_sensibilidad(r: dict) -> Path:
    """W0 frente al alcance para varias cargas de pago (Tema 1, p. 46-47)."""
    s = r["primer_orden"]["sensibilidad"]
    alc = np.array(s["alcance_nm"])
    fig, ax = plt.subplots(figsize=(ANCHO_TEXTO_IN * 0.62, 2.7))
    tonos = [VERDE_CLARO, VERDE, VERDE_OSCURO, GRIS_OSCURO]
    for c, w, col in zip(s["cargas_extra_kg"], s["w0_alcance_carga"], tonos):
        etiqueta = "nominal" if c == 0 else f"{c / 1e3:+.0f} t"
        ax.plot(alc, np.array(w) / 1e3, color=col, lw=1.4 if c == 0 else 1.0, label=etiqueta)
    ax.axvline(r["primer_orden"]["sensibilidad"].get("alcance_md1_nm", 5980.0), color=GRIS, lw=0.7, ls=":")
    ax.set_xlabel("Distancia de la misión, R (nmi)")
    ax.set_ylabel("$W_0$ (t)")
    ax.grid(True)
    ax.legend(title="Carga de pago", loc="upper left")
    fig.tight_layout()
    ruta = ruta_salida(CAPITULO, "sensibilidad_w0.svg")
    fig.savefig(ruta)
    plt.close(fig)
    return ruta


def fig_matching(r: dict) -> Path:
    """Diagrama de diseño con las restricciones de la @tab:restricciones."""
    mc = r["matching"]
    ws = np.array(mc["malla_ws"])
    c = {k: np.array(v) for k, v in mc["curvas"].items()}
    fig, ax = plt.subplots(figsize=(ANCHO_TEXTO_IN, 3.6))
    estilos = {
        "despegue": ("Despegue (2900 m, ISA + 15 °C)", VERDE_OSCURO, "-"),
        "crucero": ("Crucero nivelado (FL350, M 0.85)", GRIS_OSCURO, "--"),
        "techo": ("Techo inicial (300 ft/min)", GRIS_OSCURO, "-"),
        "segundo_segmento": ("Segundo segmento OEI (3.0 %)", VERDE, "-."),
        "aproximacion_frustrada": ("Aproximación frustrada OEI (2.7 %)", VERDE, ":"),
        "aterrizaje_frustrado": ("Aterrizaje frustrado AEO (3.2 %)", GRIS, ":"),
    }
    for k, (lab, col, ls) in estilos.items():
        ax.plot(ws, c[k], color=col, ls=ls, lw=1.1, label=lab)
    ax.axvline(mc["ws_max_aterrizaje"], color=VERDE_OSCURO, lw=1.4)
    ax.text(mc["ws_max_aterrizaje"] + 4, 0.36, "Aterrizaje\n(2200 m)", fontsize=7, color=VERDE_OSCURO)

    env = np.max(np.vstack(list(c.values())), axis=0)
    ax.fill_between(ws, env, 0.45, where=ws <= mc["ws_max_aterrizaje"], color=VERDE_CLARO, alpha=0.35, lw=0)
    p = mc["punto"]
    ax.plot(p["ws"], p["tw"], "o", color=VERDE_OSCURO, ms=6, zorder=4)
    ax.annotate("Punto de diseño", (p["ws"], p["tw"]), xytext=(-70, 18), textcoords="offset points",
                fontsize=8, arrowprops=dict(arrowstyle="-", color=GRIS_OSCURO, lw=0.6))
    ax.plot(mc["ws_747"], mc["tw_747"], "s", color=GRIS_OSCURO, ms=5, zorder=4)
    ax.annotate("747-8I", (mc["ws_747"], mc["tw_747"]), xytext=(6, -12), textcoords="offset points", fontsize=8)
    ax.set_xlim(ws.min(), ws.max())
    ax.set_ylim(0.10, 0.45)
    ax.set_xlabel("Carga alar al despegue, $m_\\mathrm{MTO}/S$ (kg/m²)")
    ax.set_ylabel("Relación empuje-peso, $T_\\mathrm{TO}/(m_\\mathrm{MTO}\\,g)$")
    ax.grid(True)
    ax.legend(loc="upper left", ncol=2, fontsize=7)
    fig.tight_layout()
    ruta = ruta_salida(CAPITULO, "matching_chart.svg")
    fig.savefig(ruta)
    plt.close(fig)
    return ruta


def main() -> list[Path]:
    aplicar_estilo()
    r = cargar()
    return [fig_metodo_grafico(r), fig_sensibilidad(r), fig_matching(r)]


if __name__ == "__main__":
    for p in main():
        print(p)
