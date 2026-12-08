"""Figuras del capítulo 13 redibujadas a partir de los datos que exporta ALAS.

Lee plots/*.json (alas.plot-data/1) y design_database.json de una carpeta de caso y
genera SVG en el estilo de la memoria. Uso desde la raíz del proyecto:

    python 03_Simulaciones_ALAS/codigo/aerodinamica_13/figuras_alas.py [CASO] [--salida DIR] [--solo f1 f2]
                                                     [--png DIR] [--resultados RUTA]

CASO es la carpeta del caso (la que contiene plots/ y design_database.json); por
defecto, el caso Raymer MD-1 ajustado. Sin --salida, los SVG van a
01_Memoria/figuras/13_aerodinamica/. Cada función de figura devuelve las cifras que
se citarían en el texto; main() las reúne en resultados_alas.json.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import json
import math
import re
import sys
from html import unescape
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Polygon as Poligono  # noqa: E402
from matplotlib.ticker import FuncFormatter, ScalarFormatter  # noqa: E402

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo"))

from aerodinamica_13.lectura import (  # noqa: E402
    CASO_RAYMER, base_datos, buscar_clave, leer_grafico, serie, series_panel,
)
from figuras.estilo import (  # noqa: E402
    ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, GRIS_TEXTO, VERDE, VERDE_CLARO,
    VERDE_OSCURO, VERDE_TINTE, aplicar_estilo, ruta_salida,
)

CAPITULO = "13_aerodinamica"
RESULTADOS = RAIZ / "03_Resultados" / "aerodinamica_13"
AZUL = "#2f5d8a"
ROJO = "#a63d2f"
G = 9.80665
FT, KT, NMI = 0.3048, 0.514444, 1852.0

Cifras = dict[str, float]


# ---------------------------------------------------------------- utilidades

def _miles(v: float, _pos=None) -> str:
    """Formato de ejes: punto decimal y espacio de miles desde cinco cifras."""
    if abs(v) >= 1e4:
        s = f"{v:,.0f}".replace(",", " ")
    else:
        s = f"{v:.6g}"
    return s.replace("-", "−")


def _fig(alto: float, filas: int = 1, cols: int = 1, **kw):
    fig, ax = plt.subplots(filas, cols, figsize=(ANCHO_TEXTO_IN, alto),
                           layout="constrained", **kw)
    return fig, ax


def _rotulo(ax, letra: str, extra: str = "") -> None:
    ax.text(0.0, 1.03, f"({letra}){extra}", transform=ax.transAxes, ha="left", va="bottom",
            fontsize=9, color="black")


def _rejilla(ax) -> None:
    ax.grid(True, color=GRIS_CLARO, lw=0.5)
    ax.set_axisbelow(True)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)


def _guardar(fig, nombre: str, carpeta: Path | None, png: Path | None) -> Path:
    for ax in fig.axes:
        for eje, escala in ((ax.xaxis, ax.get_xscale()), (ax.yaxis, ax.get_yscale())):
            if escala == "linear" and isinstance(eje.get_major_formatter(), ScalarFormatter):
                eje.set_major_formatter(FuncFormatter(_miles))
    destino = (carpeta / f"{nombre}.svg") if carpeta else ruta_salida(CAPITULO, f"{nombre}.svg")
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino)
    if png:
        png.mkdir(parents=True, exist_ok=True)
        fig.savefig(png / f"{nombre}.png", dpi=110)
    plt.close(fig)
    return destino


def atmosfera(h: float) -> tuple[float, float, float]:
    """Atmósfera ISA hasta 20 km: (temperatura K, densidad kg/m3, velocidad del sonido m/s)."""
    r, g0 = 287.053, G
    if h <= 11000.0:
        t = 288.15 - 0.0065 * h
        p = 101325.0 * (t / 288.15) ** (g0 / (r * 0.0065))
    else:
        t = 216.65
        p = 22632.06 * math.exp(-g0 * (h - 11000.0) / (r * t))
    return t, p / (r * t), math.sqrt(1.4 * r * t)


def _texto_svg(caso: Path, nombre: str) -> list[str]:
    """Textos del SVG que ALAS escribe junto a los datos (anotaciones sin serie)."""
    s = (caso / "plots" / f"{nombre}.svg").read_text(encoding="utf-8")
    return [unescape(re.sub(r"<[^>]+>", "", t)).strip()
            for t in re.findall(r"<text[^>]*>(.*?)</text>", s, re.S)]


# ------------------------------------------------------------ 1. planta_reparto

def _cuerda(caso: Path, y: np.ndarray) -> np.ndarray:
    g = base_datos(caso)["geometry"]
    yq = [0.0, g["break_span_m"], g["span_m"] / 2]
    cq = [g["root_chord_m"], g["break_chord_m"], g["tip_chord_m"]]
    return np.interp(y, yq, cq)


def fig_planta_reparto(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "span_loading")
    calc, ideal = serie(g, 1, "Calculated lift"), serie(g, 1, "Ideal elliptical loading")
    db = base_datos(caso)
    h, mach = db["aerodynamics"]["cruise_altitude_m"], db["aerodynamics"]["cruise_mach"]
    _, rho, a = atmosfera(h)
    q = 0.5 * rho * (mach * a) ** 2
    s_ref = db["geometry"]["reference_area_m2"]
    y, lc, le = calc["x"], calc["y"], ideal["y"]
    c = _cuerda(caso, y)
    cl_l = lc / (q * c)
    cl_e = le / (q * c)
    sust = 2 * np.trapezoid(lc, y)

    fig, (a1, a2) = _fig(3.0, 1, 2)
    a1.plot(y, lc / 1e3, color=VERDE_OSCURO, lw=1.4, marker="o", ms=2.5, label="Calculado")
    a1.plot(y, le / 1e3, color=GRIS_OSCURO, lw=1.1, ls="--", label="Elíptico de igual sustentación")
    a1.set_xlabel("Posición en envergadura, y (m)")
    a1.set_ylabel("Sustentación por unidad de envergadura, L′ (kN/m)")
    a1.set_xlim(0, 32.5)
    a1.set_ylim(0, None)
    a1.legend(loc="lower left")
    a2.plot(y, cl_l, color=VERDE_OSCURO, lw=1.4, marker="o", ms=2.5, label="Calculado")
    a2.plot(y, cl_e, color=GRIS_OSCURO, lw=1.1, ls="--", label="Elíptico de igual sustentación")
    a2.set_xlabel("Posición en envergadura, y (m)")
    a2.set_ylabel("Coeficiente de sustentación local, $c_l$")
    a2.set_xlim(0, 32.5)
    a2.set_ylim(0, None)
    a2.legend(loc="lower left")
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    _guardar(fig, "planta_reparto", carpeta, png)
    i = int(np.argmax(cl_l))
    return {
        "sustentacion_alas_integrada_kN": sust / 1e3,
        "CL_ala_integrado": sust / (q * s_ref),
        "cl_local_max": float(cl_l[i]),
        "y_cl_local_max_m": float(y[i]),
    }


# -------------------------------------------------------------- 2. polar_avion

def fig_polar_avion(caso: Path, carpeta=None, png=None) -> Cifras:
    a = base_datos(caso)["aerodynamics"]
    p = np.array(a["cruise_polar"]["points"], dtype=float)  # CL, CD, L/D, CDw
    cl, cd, ld, cdw = p.T
    lo = a["clean_polar_low_speed"]
    cl_b = np.linspace(0.05, float(cl.max()) + 0.05, 60)
    cd_b = lo["cd0"] + lo["k_factor"] * cl_b**2
    ruta = a["route_cruise_point"]
    mx = a["cruise_polar"]["max_l_over_d"]

    fig, (a1, a2) = _fig(3.0, 1, 2)
    a1.plot(cd, cl, color=VERDE_OSCURO, lw=1.4, marker="o", ms=2.8,
            label=f"Trimado, $M$ = {a['cruise_polar']['mach']:.2f}")
    a1.plot(cd - cdw, cl, color=VERDE_OSCURO, lw=0.9, ls=":", label="Trimado sin onda")
    a1.plot(cd_b, cl_b, color=GRIS_OSCURO, lw=1.1, ls="--", label=f"Baja velocidad, $M$ = {lo['mach']:.1f}")
    a1.plot(ruta["cd"], ruta["cl"], "s", color=AZUL, ms=4.5, label="Crucero de la ruta")
    a1.set_xlabel("Coeficiente de resistencia, $C_D$")
    a1.set_ylabel("Coeficiente de sustentación, $C_L$")
    a1.legend(loc="lower right")

    a2.plot(cl, ld, color=VERDE_OSCURO, lw=1.4, marker="o", ms=2.8, label=f"Trimado, $M$ = {a['cruise_polar']['mach']:.2f}")
    a2.plot(cl_b, cl_b / cd_b, color=GRIS_OSCURO, lw=1.1, ls="--", label=f"Baja velocidad, $M$ = {lo['mach']:.1f}")
    a2.plot(mx["cl"], mx["l_over_d"], "o", mfc="white", mec=ROJO, ms=6, label="Máximo")
    a2.plot(ruta["cl"], ruta["l_over_d"], "s", color=AZUL, ms=4.5, label="Crucero de la ruta")
    a2.annotate(f"{mx['l_over_d']:.1f}", (mx["cl"], mx["l_over_d"]), xytext=(4, 5),
                textcoords="offset points", fontsize=8, color=GRIS_TEXTO)
    a2.annotate(f"{ruta['l_over_d']:.1f}", (ruta["cl"], ruta["l_over_d"]), xytext=(6, -11),
                textcoords="offset points", fontsize=8, color=GRIS_TEXTO, ha="left")
    a2.set_xlabel("Coeficiente de sustentación, $C_L$")
    a2.set_ylabel("Eficiencia aerodinámica, $L/D$")
    a2.legend(loc="lower right")
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    _guardar(fig, "polar_avion", carpeta, png)
    return {
        "LD_max_trimado_M085": mx["l_over_d"],
        "CL_LD_max": mx["cl"],
        "LD_crucero_ruta": ruta["l_over_d"],
        "CL_crucero_ruta": ruta["cl"],
        "CD0_baja_velocidad": lo["cd0"],
    }


# --------------------------------------------------------- 3. polar_ala_vspaero

def fig_polar_ala_vspaero(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "vspaero_polar")
    al, cl = serie(g, 1, 0)["x"], serie(g, 1, 0)["y"]
    cd_cl, cd = serie(g, 2, 0)["x"], serie(g, 2, 0)["y"]
    cdi, cdo = serie(g, 2, "Induced drag")["y"], serie(g, 2, "Non-induced CD")["y"]
    fig, (a1, a2) = _fig(2.9, 1, 2)
    a1.plot(al, cl, color=VERDE_OSCURO, lw=1.4, marker="o", ms=3)
    a1.set_xlabel("Ángulo de ataque, α (°)")
    a1.set_ylabel("$C_L$")
    a2.plot(cd_cl, cd, color=VERDE_OSCURO, lw=1.4, marker="o", ms=3, label="Total")
    a2.plot(cd_cl, cdi, color=GRIS_OSCURO, lw=1.1, ls="--", label="Inducida")
    a2.plot(cd_cl, cdo, color=AZUL, lw=1.1, ls=":", label="No inducida")
    a2.set_xlabel("$C_L$")
    a2.set_ylabel("$C_D$")
    a2.legend(loc="upper left")
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    _guardar(fig, "polar_ala_vspaero", carpeta, png)
    pend = float(np.polyfit(np.radians(al), cl, 1)[0])
    k = float(np.polyfit(cd_cl**2, cdi, 1)[0])
    return {
        "CL_alfa_VSPAERO_por_rad": pend,
    }


# ------------------------------------------------------ 4. desglose_resistencia

def fig_desglose_resistencia(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "drag_breakdown")
    barras = series_panel(g, 1)
    comp = [float(b["y2"][0] - b["y"][0]) for b in barras]
    nombres = ["Parásita, $C_{D0}$", "Inducida, $C_{Di}$", "Onda, $C_{Dw}$"]
    total = sum(comp)
    m = leer_grafico(caso, "mission_drag_components")
    t = serie(m, 1, 0)["x"] / 60.0
    comps = [("Parásita", 0, VERDE_OSCURO, "-"), ("Inducida", 1, GRIS_OSCURO, "--"),
             ("Compresibilidad", 2, AZUL, ":"), ("Varios (tren, flaps)", 3, GRIS, "-."),
             ("Total", 4, "black", "-")]

    fig, (a1, a2) = _fig(3.0, 1, 2, gridspec_kw={"width_ratios": [1, 1.5]})
    pos = np.arange(len(comp))[::-1]
    a1.barh(pos, comp, color=[VERDE_OSCURO, GRIS, VERDE_CLARO], edgecolor=GRIS_OSCURO, lw=0.5, height=0.6)
    for p_, v in zip(pos, comp):
        a1.text(v + 0.0004, p_, f"{v:.4f} ({100 * v / total:.1f} %)", va="center", fontsize=8)
    a1.set_yticks(pos, nombres)
    a1.set_xlabel("Coeficiente de resistencia, $C_D$")
    a1.set_xlim(0, max(comp) * 1.9)
    a1.set_ylim(-0.6, 2.6)
    a1.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.3f}"))
    for e, (n, i, c, ls) in enumerate(comps):
        y = serie(m, 1, i)["y"]
        a2.plot(t, y, color=c, ls=ls, lw=1.2 if n != "Total" else 1.4, label=n)
    a2.set_xlabel("Tiempo de misión, t (h)")
    a2.set_ylabel("Coeficiente de resistencia, $C_D$")
    a2.set_xlim(0, t.max())
    a2.set_ylim(0, 0.08)
    a2.text(0.5, 0.52, f"Escala truncada; máximo del total: {max(serie(m, 1, 4)['y']):.3f}",
            transform=a2.transAxes, ha="center", fontsize=7.5, color=GRIS_TEXTO)
    a2.legend(loc="upper center", ncol=3, fontsize=7.5, columnspacing=1.0)
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    a1.grid(axis="y", visible=False)
    _guardar(fig, "desglose_resistencia", carpeta, png)
    cd_t = serie(m, 1, 4)["y"]
    cd_p = serie(m, 1, 0)["y"]
    cd_i = serie(m, 1, 1)["y"]
    return {
        "CD0_diseno": comp[0],
        "CDi_diseno": comp[1],
        "CDw_diseno": comp[2],
        "CD_total_diseno": total,
        "fraccion_inducida_diseno_pct": 100 * comp[1] / total,
    }


# ------------------------------------------------------------- 5. mses_cp_alas

def fig_mses_cp_alas(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "mses_pressure")
    sup1, inf1 = serie(g, 1, "Upper surface"), serie(g, 1, "Lower surface")
    lin2 = [s for s in series_panel(g, 2) if s["tipo"] == "Line" and len(s["x"]) > 10]
    son = serie(g, 2, "M = 1 (sonic)")
    fig, (a1, a2) = _fig(3.1, 1, 2)
    a1.plot(sup1["x"], sup1["y"], color=VERDE_OSCURO, lw=1.3, label="Extradós")
    a1.plot(inf1["x"], inf1["y"], color=GRIS_OSCURO, lw=1.3, ls="--", label="Intradós")
    a1.invert_yaxis()
    a1.axhline(0, color=GRIS, lw=0.6)
    a1.set_xlabel("Posición adimensional, $x/c$")
    a1.set_ylabel("Coeficiente de presión, $C_p$")
    a1.legend(loc="lower right")
    a2.plot(lin2[0]["x"], lin2[0]["y"], color=VERDE_OSCURO, lw=1.3, label="Extradós")
    a2.plot(lin2[1]["x"], lin2[1]["y"], color=GRIS_OSCURO, lw=1.3, ls="--", label="Intradós")
    a2.plot(son["x"], son["y"], color=ROJO, lw=0.9, ls=":", label="$M = 1$")
    a2.set_xlim(0, 1)
    a1.set_xlim(0, 1)
    a2.set_xlabel("Posición adimensional, $x/c$")
    a2.set_ylabel("Número de Mach local, $M$")
    a2.legend(loc="upper right")
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    _guardar(fig, "mses_cp_alas", carpeta, png)
    i = int(np.argmax(lin2[0]["y"]))
    cp_min = float(sup1["y"].min())
    return {
        "Cp_min_extrados": cp_min,
        "Mach_local_max_extrados": float(lin2[0]["y"].max()),
    }


# ------------------------------------------------------------ 6. envolvente_cg

def _contorno(g: dict, prefijo: str) -> np.ndarray:
    f = serie(g, 1, f"{prefijo} forward")
    a = serie(g, 1, f"{prefijo} aft")
    return np.column_stack([np.r_[f["x"], a["x"][::-1]], np.r_[f["y"], a["y"][::-1]] / 1e3])


def fig_envolvente_cg(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "cg_envelope")
    db = base_datos(caso)
    estados = {e["state"]: e for e in buscar_clave(db, "states")}
    fig, ax = _fig(3.7)
    despegue = _contorno(g, "Takeoff envelope (to Max TOW)")
    aterriz = _contorno(g, "Landing envelope (to MLW)")
    cero = _contorno(g, "Zero-fuel envelope (to ZFW (analysed))")
    ax.add_patch(Poligono(despegue, closed=True, fc=VERDE_TINTE, ec=VERDE_OSCURO, lw=1.2, label="Despegue"))
    ax.add_patch(Poligono(aterriz, closed=True, fc="none", ec=GRIS_OSCURO, lw=1.1, ls="--", label="Aterrizaje"))
    ax.add_patch(Poligono(cero, closed=True, fc="none", ec=AZUL, lw=1.1, ls=":", label="Combustible cero"))
    fc = serie(g, 1, "fuel curve")
    ax.plot(fc["x"], fc["y"] / 1e3, color=GRIS, lw=1.0, label="Trayectoria de combustible")
    # Desplazamiento y alineación de cada rótulo para que no pise las líneas.
    puntos = [("operating empty", "OEW", (-6, 5), "right"), ("zero fuel", "ZFW", (-6, 6), "right"),
              ("flown takeoff", "TOW", (-6, -11), "right"), ("flown landing", "LW", (7, -4), "left")]
    for clave, et, desp, ha in puntos:
        e = estados[clave]
        ax.plot(e["cg_pct_mac"], e["mass_kg"] / 1e3, "o", color="black", ms=3.5, zorder=5)
        ax.annotate(f"{et} {e['mass_kg'] / 1e3:.1f} t", (e["cg_pct_mac"], e["mass_kg"] / 1e3),
                    xytext=desp, textcoords="offset points", ha=ha, fontsize=8, color=GRIS_OSCURO,
                    bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.9), zorder=6)
    ax.set_xlabel("Posición del centro de gravedad (% CMA)")
    ax.set_ylabel("Masa del avión (t)")
    ax.set_xlim(14, 38)
    ax.set_ylim(185, 330)
    ax.legend(loc="upper left")
    _rejilla(ax)
    _guardar(fig, "envolvente_cg", carpeta, png)
    aft = float(serie(g, 1, "takeoff CG limit aft")["x"].max())
    fwd = float(serie(g, 1, "takeoff CG limit forward")["x"].min())
    fwd_ldg = float(serie(g, 1, "landing CG limit forward")["x"].min())
    return {
        "limite_trasero_despegue_pct_CMA": aft,
        "limite_delantero_despegue_menor_pct_CMA": fwd,
        "CG_despegue_pct_CMA": estados["flown takeoff"]["cg_pct_mac"],
        "CG_aterrizaje_pct_CMA": estados["flown landing"]["cg_pct_mac"],
    }


# ---------------------------------------------------------- 7. modos_dinamicos

MODOS = {"Phugoid": "Fugoide", "Short period": "Corto período", "Roll subsidence": "Convergencia en balance",
         "Dutch roll": "Balanceo holandés", "Spiral": "Espiral"}


def tabla_modos(caso: Path) -> list[dict]:
    g = leer_grafico(caso, "dynamic_modes")
    filas = []
    for s in series_panel(g, 1):
        if s["nombre"] not in MODOS:
            continue
        re_, im = float(s["x"][0]), float(abs(s["y"]).max())
        fila = {"modo": MODOS[s["nombre"]], "polo_real_1_s": re_, "polo_imag_1_s": im}
        mod = math.hypot(re_, im)
        if im > 0:
            fila.update({"frecuencia_natural_rad_s": mod, "amortiguamiento": -re_ / mod,
                         "periodo_s": 2 * math.pi / im})
        else:
            fila.update({"amortiguamiento": None, "periodo_s": None,
                         "tiempo_a_la_mitad_s": math.log(2) / abs(re_) if re_ < 0 else None})
        if im > 0 and re_ < 0:
            fila["tiempo_a_la_mitad_s"] = math.log(2) / abs(re_)
        fila["estable"] = re_ < 0
        filas.append(fila)
    return filas


def fig_modos_dinamicos(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "dynamic_modes")
    lin = g["panels"][0]["x_scale"]["SymLog"]["linthresh"]
    filas = tabla_modos(caso)
    estilos = {"Fugoide": ("o", VERDE_OSCURO), "Corto período": ("s", GRIS_OSCURO),
               "Convergencia en balance": ("^", AZUL), "Balanceo holandés": ("D", ROJO),
               "Espiral": ("v", GRIS)}
    fig, ax = _fig(3.3)
    ax.set_xscale("symlog", linthresh=lin)
    ax.set_yscale("symlog", linthresh=lin)
    ax.axvline(0, color=GRIS, lw=0.8)
    ax.axhline(0, color=GRIS, lw=0.8)
    for f in filas:
        mk, col = estilos[f["modo"]]
        ims = [f["polo_imag_1_s"], -f["polo_imag_1_s"]] if f["polo_imag_1_s"] > 0 else [0.0]
        ax.plot([f["polo_real_1_s"]] * len(ims), ims, mk, color=col, ms=5.5,
                mfc=col if mk != "D" else "white", label=f["modo"], ls="none")
    ax.set_xlim(-3, 0.3)
    ax.set_ylim(-3, 3)
    ax.set_xlabel("Parte real, Re(s) (1/s)")
    ax.set_ylabel("Parte imaginaria, Im(s) (1/s)")
    ax.legend(loc="upper left", fontsize=8)
    ax.xaxis.set_major_formatter(FuncFormatter(_miles))
    ax.yaxis.set_major_formatter(FuncFormatter(_miles))
    ax.grid(True, color=GRIS_CLARO, lw=0.5)
    ax.text(0.97, 0.03, "Eje simétrico logarítmico, lineal dentro de ±%.3f 1/s" % lin,
            transform=ax.transAxes, ha="right", fontsize=7.5, color=GRIS_TEXTO)
    _guardar(fig, "modos_dinamicos", carpeta, png)
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    (RESULTADOS / "modos_dinamicos.json").write_text(
        json.dumps({"caso": caso.name, "modos": filas}, indent=2, ensure_ascii=False), encoding="utf-8")
    d = {f["modo"]: f for f in filas}
    return {
        "periodo_fugoide_s": d["Fugoide"]["periodo_s"],
        "amortiguamiento_fugoide": d["Fugoide"]["amortiguamiento"],
        "periodo_corto_periodo_s": d["Corto período"]["periodo_s"],
        "amortiguamiento_corto_periodo": d["Corto período"]["amortiguamiento"],
        "periodo_balanceo_holandes_s": d["Balanceo holandés"]["periodo_s"],
        "amortiguamiento_balanceo_holandes": d["Balanceo holandés"]["amortiguamiento"],
        "tiempo_mitad_espiral_s": d["Espiral"]["tiempo_a_la_mitad_s"],
    }


# --------------------------------------------------------------- 8. diagrama_vn

def _rama_negativa(serie: dict, k: float, vc: float, vd: float, factor: float) -> dict:
    """Densifica la serie y limita su parte negativa entre V_C y V_D a la recta de CS 25.333(b)."""
    x, y = np.asarray(serie["x"], float), np.asarray(serie["y"], float)
    xs, ys = [x[0]], [y[0]]
    for x0, y0, x1, y1 in zip(x[:-1], y[:-1], x[1:], y[1:]):
        t = np.linspace(0.0, 1.0, 60)[1:]
        xs.extend(x0 + (x1 - x0) * t)
        ys.extend(y0 + (y1 - y0) * t)
    xs, ys = np.array(xs), np.array(ys)
    v = xs * k
    tramo = (v > vc) & (ys < 0)
    ys[tramo] = np.maximum(ys[tramo], -factor * (vd - v[tramo]) / (vd - vc))
    return {**serie, "x": xs, "y": ys}


def fig_diagrama_vn(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "vn_diagram")
    s = {x["nombre"]: x for x in series_panel(g, 1)}
    k = KT
    fig, ax = _fig(3.5)
    seg = s["segments_11"]
    vc, vd = seg["x"].min() * k, seg["x"].max() * k
    # CS 25.333(b): el factor negativo pasa linealmente de -1 en V_C a 0 en V_D.
    # ALAS lo mantiene en -1 hasta V_D, por lo que se recorta la rama negativa.
    for nm, factor in (("Normal", 1.0), ("Caution", 1.0), ("line_9", 1.0), ("line_10", 1.0),
                       ("line_5", 1.5), ("line_6", 1.5)):
        s[nm] = _rama_negativa(s[nm], k, vc, vd, factor)
    normal, cautela = s["Normal"], s["Caution"]
    ax.add_patch(Poligono(np.column_stack([normal["x"] * k, normal["y"]]), fc=VERDE_TINTE, ec="none"))
    ax.add_patch(Poligono(np.column_stack([cautela["x"] * k, cautela["y"]]), fc=GRIS_CLARO, ec="none", alpha=0.6))
    for nm in ("line_9", "line_10"):
        ax.plot(s[nm]["x"] * k, s[nm]["y"], color=VERDE_OSCURO, lw=1.3)
    ax.plot(s["line_5"]["x"] * k, s["line_5"]["y"], color=GRIS_OSCURO, lw=1.0, ls="--")
    ax.plot(s["line_6"]["x"] * k, s["line_6"]["y"], color=GRIS_OSCURO, lw=1.0, ls="--")
    pts = s["points_12"]
    vs, va = np.sort(pts["x"]) * k
    ax.plot([vd, vd], [0.0, 3.75], color=GRIS_OSCURO, lw=1.0, ls="--")
    ax.plot(pts["x"] * k, pts["y"], "o", color=VERDE_OSCURO, ms=4, zorder=5)
    # velocidad de crucero equivalente
    db = base_datos(caso)
    h, m_ = db["aerodynamics"]["cruise_altitude_m"], db["aerodynamics"]["cruise_mach"]
    _, rho, a = atmosfera(h)
    veas = m_ * a * math.sqrt(rho / 1.225)
    ax.axvline(veas, color=AZUL, lw=0.9, ls=":")
    for xv, et, yv in ((vs, "$V_S$", -2.05), (va, "$V_A$", -2.05), (vc, "$V_C$", -2.05), (vd, "$V_D$", -2.05)):
        ax.text(xv, yv, et, ha="center", va="top", fontsize=8.5)
    ax.text(veas + 1.5, 4.45, "Crucero", color=AZUL, fontsize=8, va="top")
    ax.text((vc + vd) / 2, 1.25, "Precaución", ha="center", fontsize=7.5, color=GRIS_TEXTO)
    ax.set_xlabel("Velocidad equivalente, $V_{EAS}$ (m/s)")
    ax.set_ylabel("Factor de carga, n")
    ax.set_xlim(0, vd * 1.04)
    ax.set_ylim(-2.4, 4.6)
    ax.axhline(0, color=GRIS, lw=0.6)
    _rejilla(ax)
    ax.plot([], [], color=VERDE_OSCURO, lw=1.3, label="Envolvente normal")
    ax.plot([], [], color=GRIS_OSCURO, lw=1.0, ls="--", label="Límite último")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, 0.88))
    _guardar(fig, "diagrama_vn", carpeta, png)
    return {
    }


# ----------------------------------------------------------- 9. estructura_cargas

def fig_estructura_cargas(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "structures_loads")
    poli = serie(g, 1, "EI(y)")
    n = len(poli["x"]) // 2
    yei, ei = poli["x"][:n], poli["y"][:n]
    m = serie(g, 2, 0)
    defl = [serie(g, 3, i) for i in (1, 2, 3)]
    etq = ["Ascenso brusco", "Descenso brusco", "Vuelo nivelado"]
    est = [(VERDE_OSCURO, "-"), (GRIS_OSCURO, "--"), (AZUL, ":")]
    fig, axs = _fig(2.9, 1, 3)
    axs[0].plot(yei, ei, color=VERDE_OSCURO, lw=1.4)
    axs[0].set_ylabel("Rigidez a flexión, EI (GN·m²)")
    axs[1].plot(m["x"], m["y"], color=VERDE_OSCURO, lw=1.4)
    axs[1].set_ylabel("Momento flector, M (MN·m)")
    for d, e, (c, ls) in zip(defl, etq, est):
        axs[2].plot(d["x"], d["y"], color=c, ls=ls, lw=1.3, label=e)
    axs[2].axhline(0, color=GRIS, lw=0.6)
    axs[2].set_ylabel("Desplazamiento vertical, δ (m)")
    axs[2].legend(loc="upper left", fontsize=7.5)
    for ax, l in zip(axs, "abc"):
        ax.set_xlabel("Posición en envergadura, y (m)")
        ax.set_xlim(0, 32.5)
        _rejilla(ax)
        _rotulo(ax, l)
    axs[0].set_ylim(0, None)
    axs[1].set_ylim(0, None)
    _guardar(fig, "estructura_cargas", carpeta, png)
    return {
        "momento_raiz_ascenso_MN_m": float(m["y"][0]),
        "flecha_punta_ascenso_m": float(defl[0]["y"][-1]),
    }


# ---------------------------------------------------------- 10. estructura_tension

def fig_estructura_tension(caso: Path, carpeta=None, png=None) -> Cifras:
    gs = leer_grafico(caso, "structures_stress")
    gz = leer_grafico(caso, "structures_sizing")
    barras = series_panel(gz, 2)
    masas = [float(b["y2"][0]) / 1e3 for b in barras]
    etq = ["Cajón\n(FE)", "Ala completa\n(FLOPS)"]
    nombres = ["Ascenso brusco", "Descenso brusco", "Vuelo nivelado"]
    est = [(VERDE_OSCURO, "-"), (GRIS_OSCURO, "--"), (AZUL, ":")]
    fig, axs = _fig(2.9, 1, 3, gridspec_kw={"width_ratios": [1.2, 1.2, 0.9]})
    for ax, pn, tit in ((axs[0], 1, "0.25"), (axs[1], 2, "0.70")):
        for i, (n, (c, ls)) in enumerate(zip(nombres, est)):
            s = serie(gs, pn, i)
            ax.plot(s["x"], s["y"], color=c, ls=ls, lw=1.3, label=n)
        ax.axhline(0, color=ROJO, lw=0.8)
        ax.set_xlabel("Posición en envergadura, y (m)")
        ax.set_xlim(0, 32.5)
        ax.set_ylim(-0.2, 5.2)
    axs[0].set_ylabel("Margen de seguridad, MS")
    axs[0].legend(loc="upper left", fontsize=7.5)
    axs[2].bar([0, 1], masas, color=[VERDE_OSCURO, GRIS], width=0.6, edgecolor=GRIS_OSCURO, lw=0.5)
    for i, v in enumerate(masas):
        axs[2].text(i, v + 0.8, f"{v:.1f} t", ha="center", fontsize=8)
    axs[2].set_xticks([0, 1], etq, fontsize=7.5)
    axs[2].set_ylabel("Masa (t)")
    axs[2].set_ylim(0, max(masas) * 1.18)
    for ax, l, ex in zip(axs, "abc", (" Larguero $x/c = 0.25$", " Larguero $x/c = 0.70$", " Masa estructural del ala")):
        _rejilla(ax)
        _rotulo(ax, l, ex)
    axs[2].grid(axis="x", visible=False)
    _guardar(fig, "estructura_tension", carpeta, png)
    ms1 = serie(gs, 1, 0)
    ms2 = serie(gs, 2, 0)
    return {
        "MS_minimo_larguero_025_ascenso": float(ms1["y"].min()),
        "masa_cajon_FE_t": masas[0],
        "masa_ala_FLOPS_t": masas[1],
    }


# ------------------------------------------------------- 11. modos_ala / 12. vibración

def fig_modos_ala(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "structures_modes")
    ray, nas = {}, {}
    for b in series_panel(g, 1):
        if b["tipo"] != "Bars":
            continue
        for x, x2, y2 in zip(b["x"], b["x2"], b["y2"]):
            modo = int(round((x + x2) / 2))
            (ray if b["color"] == "#1f77b4" else nas)[modo] = (float(y2), (x + x2) / 2)
    # las barras de los modos 3 y 4 de Rayleigh llevan el color de la leyenda
    macs = [float(v) for v in re.findall(r"MAC (\d\.\d+)", " ".join(
        t for t in _texto_svg(caso, "structures_modes") if t.startswith("MAC ") and "NASTRAN" not in t))]
    fig, (a1, a2) = _fig(3.2, 1, 2, gridspec_kw={"width_ratios": [1, 1.25]})
    modos = sorted(ray)
    ancho = 0.36
    for m in modos:
        a1.bar(m - ancho / 2, ray[m][0], ancho, color=VERDE_OSCURO, edgecolor=GRIS_OSCURO, lw=0.5,
               label="Rayleigh (analítico)" if m == modos[0] else None)
        a1.text(m - ancho / 2, ray[m][0] + 0.4, f"{ray[m][0]:.2f}", ha="center", fontsize=7.5)
        if m in nas:
            a1.bar(m + ancho / 2, nas[m][0], ancho, color=GRIS, edgecolor=GRIS_OSCURO, lw=0.5,
                   label="MSC Nastran SOL 103" if m == min(nas) else None)
            a1.text(m + ancho / 2, nas[m][0] + 0.4, f"{nas[m][0]:.2f}", ha="center", fontsize=7.5)
    a1.set_xticks(modos, [f"{m}" + (f"\nMAC {macs[m - 1]:.2f}" if m in nas and len(macs) >= m else "")
                          for m in modos])
    a1.set_xlabel("Modo de flexión")
    a1.set_ylabel("Frecuencia, f (Hz)")
    a1.set_ylim(0, 22)
    a1.legend(loc="upper left")
    cols = [VERDE_OSCURO, GRIS_OSCURO, AZUL, ROJO]
    ls_r = ["-", "--", "-.", ":"]
    for i in range(4):
        s = serie(g, 2, i)
        sgn = 1.0 if s["y"][-1] >= 0 else -1.0
        s["y"] = sgn * s["y"]
        a2.plot(s["x"], s["y"], color=cols[i], ls=ls_r[i], lw=1.2, label=f"Rayleigh, modo {i + 1}")
    for i, idx in enumerate((0, 2)):
        s = serie(g, 3, idx)
        a2.plot(s["x"], s["y"], "o", color=cols[i], ms=2.6, mfc="white", mew=0.8,
                label=f"Nastran, modo {i + 1}")
    a2.axhline(0, color=GRIS, lw=0.6)
    a2.set_xlim(0, 32.5)
    a2.set_ylim(-1.15, 1.6)
    a2.set_xlabel("Posición en envergadura, y (m)")
    a2.set_ylabel("Desplazamiento normalizado, $w/w_{máx}$")
    a2.legend(loc="upper left", ncol=2, fontsize=7.5)
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    _guardar(fig, "modos_ala", carpeta, png)
    out = {f"f{m}_Rayleigh_Hz": ray[m][0] for m in modos if m <= 2}
    out.update({f"f{m}_Nastran_Hz": nas[m][0] for m in sorted(nas)})
    for m, v in enumerate(macs, 1):
        out[f"MAC_modo_{m}"] = v
    return out


def fig_respuesta_vibracion(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "structures_vibration")
    h = serie(g, 1, 0)
    pico = serie(g, 1, 1)
    rms = serie(g, 2, 0)
    vals = rms["y2"]
    etq = ["Kink", "Motor", "Punta"]
    fig, (a1, a2) = _fig(2.9, 1, 2, gridspec_kw={"width_ratios": [1.4, 1]})
    a1.semilogy(h["x"], h["y"], color=VERDE_OSCURO, lw=1.4)
    a1.axvline(pico["x"][0], color=ROJO, lw=0.8, ls=":")
    a1.annotate(f"Pico del barrido: {pico['x'][0]:.2f} Hz", (pico["x"][0], h["y"].max() * 0.5),
                xytext=(0.3, 0.86), textcoords="axes fraction", fontsize=8, color=ROJO,
                arrowprops={"arrowstyle": "-", "color": ROJO, "lw": 0.6})
    a1.set_xlabel("Frecuencia, f (Hz)")
    a1.set_ylabel("|H(f)| en la punta (m/N)")
    a1.set_xlim(h["x"].min(), h["x"].max())
    a2.bar(range(len(vals)), vals, color=[GRIS, GRIS, VERDE_OSCURO], width=0.55, edgecolor=GRIS_OSCURO, lw=0.5)
    a2.set_yscale("log")
    for i, v in enumerate(vals):
        a2.text(i, v * 1.15, f"{v / 1e-6:.2f} µm" if v >= 1e-6 else f"{v / 1e-6:.2f} µm", ha="center", fontsize=8)
    a2.set_xticks(range(len(vals)), etq)
    a2.set_ylabel("Desplazamiento eficaz (m)")
    a2.set_ylim(1e-7, 6e-6)
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    a2.grid(axis="x", visible=False)
    _guardar(fig, "respuesta_vibracion", carpeta, png)
    return {
        "frecuencia_pico_barrido_Hz": float(pico["x"][0]),
        "RMS_punta_SOL111_m": float(vals[-1]),
    }


# ------------------------------------------------- 13. combustible_ruta / 14. volumen

def fig_combustible_ruta(caso: Path, carpeta=None, png=None) -> Cifras:
    gp = leer_grafico(caso, "mission_profile")
    gf = leer_grafico(caso, "mission_flight_path")
    db = base_datos(caso)
    zfw = buscar_clave(db, "zero_fuel_mass_kg")
    t = serie(gp, 1, 0)["x"]
    alt = serie(gp, 1, 0)["y"] * FT / 1e3
    masa = serie(gp, 2, 0)["y"]
    dist = np.interp(t, serie(gf, 1, 0)["x"], serie(gf, 1, 0)["y"]) * NMI / 1e3
    comb = masa - zfw / 1e3
    fig, (a1, a2) = _fig(3.8, 2, 1, sharex=True)
    a1.plot(dist, alt, color=VERDE_OSCURO, lw=1.4)
    a1.set_ylabel("Altitud, h (km)")
    a1.set_ylim(0, None)
    a2.plot(dist, comb, color=GRIS_OSCURO, lw=1.4)
    a2.set_ylabel("Combustible a bordo (t)")
    a2.set_xlabel("Distancia recorrida (km)")
    a2.set_xlim(0, dist.max())
    a2.set_ylim(0, None)
    a2.text(0.02, 0.06, "Combustible = masa total − masa sin combustible (%.1f t)" % (zfw / 1e3),
            transform=a2.transAxes, fontsize=7.5, color=GRIS_TEXTO)
    for ax, l in ((a1, "a"), (a2, "b")):
        _rejilla(ax)
        _rotulo(ax, l)
    _guardar(fig, "combustible_ruta", carpeta, png)
    return {
        "distancia_ruta_km": float(dist[-1]),
        "tiempo_bloque_h": float(t[-1] / 60.0),
        "combustible_inicial_t": float(comb[0]),
        "combustible_quemado_t": float(comb[0] - comb[-1]),
    }


def fig_volumen_combustible(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "fuel_volume_check")
    barras = serie(g, 1, 0)
    cap, vol = float(barras["y2"][0]), float(barras["y2"][1])
    tanques = buscar_clave(base_datos(caso), "tanks")
    grupos: dict[str, float] = {}
    nombres = {"inner wing tank": "Ala interior", "outer wing tank": "Ala exterior",
               "center tank": "Central", "trim tank": "Compensación"}
    for t in tanques:
        grupos[nombres.get(t["kind"], t["kind"])] = grupos.get(nombres.get(t["kind"], t["kind"]), 0.0) \
            + t["usable_capacity_kg"] / 1e3
    fig, ax = _fig(2.8)
    izq = 0.0
    tonos = [VERDE_OSCURO, VERDE, VERDE_CLARO, GRIS_CLARO]
    for (n, v), c in zip(grupos.items(), tonos):
        ax.barh(1, v, left=izq, color=c, edgecolor=GRIS_OSCURO, lw=0.5, height=0.5, label=n)
        ax.text(izq + v / 2, 1, f"{v:.1f}", ha="center", va="center", fontsize=8,
                color="white" if c == VERDE_OSCURO else "black")
        izq += v
    ax.barh(0, vol, color=GRIS, edgecolor=GRIS_OSCURO, lw=0.5, height=0.5)
    ax.text(vol + 2, 0, f"{vol:.1f} t", va="center", fontsize=8)
    ax.text(izq + 2, 1, f"{izq:.1f} t", va="center", fontsize=8)
    ax.axvline(cap, color=ROJO, lw=0.8, ls=":")
    ax.set_yticks([0, 1], ["Combustible a bordo\n(misión de ruta)", "Capacidad útil\nestimada"])
    ax.set_xlabel("Masa de combustible (t)")
    ax.set_xlim(0, cap * 1.12)
    ax.set_ylim(-0.5, 1.9)
    ax.legend(loc="upper center", ncol=4, fontsize=7.5, bbox_to_anchor=(0.5, 1.02), columnspacing=1.0,
              handlelength=1.2)
    _rejilla(ax)
    ax.grid(axis="y", visible=False)
    _guardar(fig, "volumen_combustible", carpeta, png)
    return {
        "capacidad_util_combustible_t": cap,
        "ocupacion_deposito_pct": 100 * vol / cap,
    }


# ------------------------------------------------------------ 15. alcance_pago

def fig_alcance_pago(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "payload_range")
    lin = serie(g, 1, "line_panel1_2")
    pts = serie(g, 1, "points_panel1_3")
    ruta = base_datos(caso)["aerodynamics"]["route_cruise_point"]
    pago_ruta = base_datos(caso)["weights"]["component_masses_kg"]["Payload"] / 1e3
    x, y = lin["x"] * NMI / 1e3, lin["y"]
    xp, yp = pts["x"] * NMI / 1e3, pts["y"]
    fig, ax = _fig(3.0)
    pol = serie(g, 1, "polygon_panel1_1")
    ax.fill(pol["x"] * NMI / 1e3, pol["y"], color=VERDE_TINTE, ec="none")
    ax.plot(x, y, color=VERDE_OSCURO, lw=1.4)
    ax.plot(xp, yp, "o", color=VERDE_OSCURO, ms=4)
    for et, xx, yy, off in zip("ABC", xp, yp, ((4, 5), (-4, 5), (4, -12))):
        ax.annotate(et, (xx, yy), xytext=off, textcoords="offset points", fontsize=8.5)
    ax.plot(min(ruta["distance_m"] / 1e3, 1.6e3), pago_ruta, ">", color=AZUL, ms=5)
    ax.annotate(f"Misión de ruta: {ruta['distance_m'] / 1e3:,.0f} km, {pago_ruta:.1f} t\n(fuera del diagrama)".replace(",", " "),
                (min(ruta["distance_m"] / 1e3, 1.6e3), pago_ruta), xytext=(-8, 8),
                textcoords="offset points", ha="right", fontsize=8, color=AZUL)
    ax.set_xlabel("Alcance, R (km)")
    ax.set_ylabel("Carga de pago (t)")
    ax.set_xlim(0, 1700)
    ax.set_ylim(0, 90)
    _rejilla(ax)
    _guardar(fig, "alcance_pago", carpeta, png)
    return {
        "carga_pago_maxima_t": float(y.max()),
        "alcance_punto_B_km": float(xp[1]),
        "carga_pago_ruta_t": pago_ruta,
    }


# ------------------------------------------------------------- 16. coef_mision

def fig_coef_mision(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "mission_aero_coefficients")
    t = serie(g, 1, 0)["x"] / 60.0
    datos = [("Ángulo de ataque, α (°)", serie(g, 1, 0)["y"]), ("$C_L$", serie(g, 2, 0)["y"]),
             ("$C_D$", serie(g, 3, 0)["y"]), ("$L/D$", serie(g, 4, 0)["y"])]
    fig, axs = _fig(4.2, 2, 2, sharex=True)
    for ax, (et, y), l in zip(axs.ravel(), datos, "abcd"):
        ax.plot(t, y, color=VERDE_OSCURO, lw=1.2)
        ax.set_ylabel(et)
        ax.set_xlim(0, t.max())
        _rejilla(ax)
        _rotulo(ax, l)
    for ax in axs[1]:
        ax.set_xlabel("Tiempo de misión, t (h)")
    axs[1, 1].set_ylim(0, None)
    axs[0, 1].set_ylim(0, None)
    axs[1, 0].set_ylim(0, 0.07)
    axs[1, 0].text(0.5, 0.62, f"Escala truncada; máximo: {datos[2][1].max():.3f}", transform=axs[1, 0].transAxes,
                   ha="center", fontsize=7.5, color=GRIS_TEXTO)
    _guardar(fig, "coef_mision", carpeta, png)
    cl, cd, ld = datos[1][1], datos[2][1], datos[3][1]
    sel = t > 0.2 * t.max()
    sel &= t < 0.8 * t.max()
    return {
        "CL_mision_mediana_crucero": float(np.median(cl[sel])),
        "LD_mision_mediana_crucero": float(np.median(ld[sel])),
    }


# -------------------------------------------------------- 17. comparacion_modelos

def fig_comparacion_modelos(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "model_comparison")
    vlm1 = serie(g, 1, "ALAS VLM")
    pl1 = serie(g, 1, "Prandtl lifting-line")
    mis1 = serie(g, 1, "Mission operating conditions")
    vlm2, hel, fou = serie(g, 2, 0), serie(g, 2, "Helmbold lift slope"), serie(g, 2, "ALAS local Fourier lifting-line")
    vsp2, pl2 = serie(g, 2, "VSPAERO VLM"), serie(g, 2, 5)
    vlm3, vsp3 = serie(g, 3, 0), serie(g, 3, 1)
    vlm4, pl4 = serie(g, 4, 0), serie(g, 4, 1)
    fig, axs = _fig(5.2, 2, 2)
    c = {"vlm": (VERDE_OSCURO, "-"), "pl": (GRIS_OSCURO, "--"), "vsp": (AZUL, "-."), "hel": (GRIS, ":"),
         "fou": (ROJO, "--")}
    a = axs[0, 0]
    a.plot(vlm1["x"], vlm1["y"], color=c["vlm"][0], ls=c["vlm"][1], lw=1.3, label="VLM de ALAS")
    a.plot(pl1["x"], pl1["y"], color=c["pl"][0], ls=c["pl"][1], lw=1.2, label="Línea sustentadora de Prandtl")
    a.plot(mis1["x"], mis1["y"], "o", color="black", ms=2.5, label="Condiciones de misión")
    a.set_xlabel("$C_D$")
    a.set_ylabel("$C_L$")
    a.legend(loc="lower right", fontsize=7.5)
    a = axs[0, 1]
    a.plot(vlm2["x"], vlm2["y"], color=c["vlm"][0], ls=c["vlm"][1], lw=1.3, label="VLM de ALAS")
    a.plot(fou["x"], fou["y"], color=c["fou"][0], ls=c["fou"][1], lw=1.1, label="Línea sustentadora de Fourier")
    a.plot(pl2["x"], pl2["y"], color=c["pl"][0], ls=c["pl"][1], lw=1.2, label="Línea sustentadora de Prandtl")
    a.plot(hel["x"], hel["y"], color=c["hel"][0], ls=c["hel"][1], lw=1.2, label="Pendiente de Helmbold")
    a.plot(vsp2["x"], vsp2["y"], "s-", color=c["vsp"][0], ms=2.8, lw=1.1, label="VSPAERO")
    a.set_xlabel("Ángulo de ataque, α (°)")
    a.set_ylabel("$C_L$")
    a.legend(loc="upper left", fontsize=7)
    a = axs[1, 0]
    a.plot(vlm3["x"], vlm3["y"], color=c["vlm"][0], ls=c["vlm"][1], lw=1.3, label="VLM de ALAS")
    a.plot(vsp3["x"], vsp3["y"], "s-", color=c["vsp"][0], ms=2.8, lw=1.1, label="VSPAERO")
    a.set_xlabel("Ángulo de ataque, α (°)")
    a.set_ylabel("Coeficiente de momento de cabeceo, $C_m$")
    a.legend(loc="upper right", fontsize=7.5)
    a = axs[1, 1]
    a.plot(vlm4["x"], vlm4["y"], color=c["vlm"][0], ls=c["vlm"][1], lw=1.3, label="VLM de ALAS")
    a.plot(pl4["x"], pl4["y"], color=c["pl"][0], ls=c["pl"][1], lw=1.2, label="Línea sustentadora de Prandtl")
    a.set_xlabel("Ángulo de ataque, α (°)")
    a.set_ylabel("$L/D$")
    a.legend(loc="lower right", fontsize=7.5)
    for ax, l in zip(axs.ravel(), "abcd"):
        _rejilla(ax)
        _rotulo(ax, l)
    _guardar(fig, "comparacion_modelos", carpeta, png)
    pend = lambda s: float(np.polyfit(np.radians(s["x"][:6]), s["y"][:6], 1)[0])
    return {
        "CL_alfa_VLM_ALAS_por_rad": pend(vlm2),
        "CL_alfa_VSPAERO_por_rad": pend(vsp2),
        "LD_max_VLM_ALAS": float(vlm4["y"].max()),
    }


# --------------------------------------------------------- 18. superficies_control

def fig_superficies_control(caso: Path, carpeta=None, png=None) -> Cifras:
    g = leer_grafico(caso, "control_surfaces")
    s1 = {x["nombre"]: x for x in series_panel(g, 1)}
    s2 = {x["nombre"]: x for x in series_panel(g, 2)}
    estilos = {
        "Slat": ("Slat", VERDE_CLARO, None), "Flap": ("Flap", VERDE, None),
        "Aileron": ("Alerón", GRIS, None), "Spoiler": ("Spoiler", "none", "////"),
        "Elevator": ("Timón de profundidad", GRIS, None),
    }
    fig, (a1, a2) = _fig(4.0, 1, 2, gridspec_kw={"width_ratios": [1.5, 1]})
    for nom in ("Main Wing planform +Y", "Main Wing planform -Y", "Horizontal Stabilizer planform +Y",
                "Horizontal Stabilizer planform -Y", "Vertical Stabilizer planform", "Dorsal Fin (outside the lattice) planform"):
        s = s1[nom]
        a1.add_patch(Poligono(np.column_stack([s["x"], -s["y"]]), fc="white", ec=GRIS_OSCURO, lw=0.9))
    usado = set()
    for nom, s in s1.items():
        base = nom.rsplit(" ", 1)[0]
        if base in estilos:
            et, fc, h = estilos[base]
            a1.add_patch(Poligono(np.column_stack([s["x"], -s["y"]]), fc=fc, ec=GRIS_OSCURO, lw=0.6, hatch=h,
                                  label=et if base not in usado else None, alpha=0.9))
            usado.add(base)
    a1.set_xlim(-34, 34)
    a1.set_ylim(78, 20)
    a1.set_aspect("equal")
    a1.set_xlabel("Envergadura, y (m)")
    a1.set_ylabel("Coordenada longitudinal, x (m)")
    a1.legend(loc="lower left", fontsize=7.5)
    for nom, fc in (("Vertical Stabilizer planform", "white"), ("Rudder", GRIS)):
        s = s2[nom]
        a2.add_patch(Poligono(np.column_stack([s["x"], s["y"]]), fc=fc, ec=GRIS_OSCURO, lw=0.8,
                              label="Timón de dirección" if nom == "Rudder" else None))
    a2.set_xlim(58, 78)
    a2.set_ylim(2, 15)
    a2.set_aspect("equal")
    a2.set_xlabel("Coordenada longitudinal, x (m)")
    a2.set_ylabel("Altura, z (m)")
    a2.legend(loc="upper left", fontsize=7.5)
    for ax, l in ((a1, "a"), (a2, "b")):
        _rotulo(ax, l)
        ax.grid(True, color=GRIS_CLARO, lw=0.4)
    _guardar(fig, "superficies_control", carpeta, png)
    db = base_datos(caso)
    out: Cifras = {}
    vh = buscar_clave(db, "tail_volume_coefficients")
    if isinstance(vh, dict):
        out = {f"coef_volumen_cola_{k}": float(v) for k, v in vh.items() if isinstance(v, (int, float))}
    out["margen_estatico_pct_CMA"] = 100 * db["aerodynamics"]["static_margin"]
    return out


FIGURAS = {
    "planta_reparto": fig_planta_reparto,
    "polar_avion": fig_polar_avion,
    "polar_ala_vspaero": fig_polar_ala_vspaero,
    "desglose_resistencia": fig_desglose_resistencia,
    "mses_cp_alas": fig_mses_cp_alas,
    "envolvente_cg": fig_envolvente_cg,
    "modos_dinamicos": fig_modos_dinamicos,
    "diagrama_vn": fig_diagrama_vn,
    "estructura_cargas": fig_estructura_cargas,
    "estructura_tension": fig_estructura_tension,
    "modos_ala": fig_modos_ala,
    "respuesta_vibracion": fig_respuesta_vibracion,
    "combustible_ruta": fig_combustible_ruta,
    "volumen_combustible": fig_volumen_combustible,
    "alcance_pago": fig_alcance_pago,
    "coef_mision": fig_coef_mision,
    "comparacion_modelos": fig_comparacion_modelos,
    "superficies_control": fig_superficies_control,
}


def hallazgos_aeroelasticos(caso: Path) -> dict:
    """Busca divergencia, flameo e inversión de mando en la consola y la base de datos."""
    patron = re.compile(r"flutter|flameo|divergen|reversal|inversi[oó]n de mando|aeroelas", re.I)
    textos = {"consola.log": (caso / "consola.log").read_text(encoding="utf-8", errors="replace")
              if (caso / "consola.log").exists() else "",
              "design_database.json": (caso / "design_database.json").read_text(encoding="utf-8")}
    coincidencias = {k: sorted({m.group(0).lower() for m in patron.finditer(v)}) for k, v in textos.items()}
    sol = sorted(p.name for p in (caso / "structures").glob("sol*")) if (caso / "structures").exists() else []
    return {"coincidencias": coincidencias, "analisis_estructurales_disponibles": sol,
            "hay_datos_de_flameo_o_inversion": any(coincidencias.values())
            or any(n in sol for n in ("sol145", "sol144", "sol146"))}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("caso", nargs="?", type=Path, default=CASO_RAYMER, help="carpeta del caso de ALAS")
    ap.add_argument("--salida", type=Path, default=None, help="carpeta de los SVG")
    ap.add_argument("--solo", nargs="*", default=None, choices=list(FIGURAS), help="figuras a generar")
    ap.add_argument("--png", type=Path, default=None, help="carpeta de copias PNG para revisión")
    ap.add_argument("--resultados", type=Path, default=RESULTADOS / "resultados_alas.json")
    a = ap.parse_args(argv)
    aplicar_estilo()
    plt.rcParams["axes.axisbelow"] = True  # rejilla por debajo de barras y superficies
    caso = a.caso.resolve()
    cifras: Cifras = {}
    fallos = []
    for nombre in (a.solo or FIGURAS):
        try:
            for k, v in FIGURAS[nombre](caso, a.salida, a.png).items():
                cifras[f"{nombre}.{k}"] = None if (isinstance(v, float) and math.isnan(v)) else v
            print(f"ok   {nombre}")
        except Exception as e:  # noqa: BLE001
            fallos.append(nombre)
            print(f"FALLO {nombre}: {type(e).__name__}: {e}")
    cifras = {k: v for k, v in cifras.items() if v is not None}
    a.resultados.parent.mkdir(parents=True, exist_ok=True)
    a.resultados.write_text(json.dumps(
        {"caso": caso.name, "hallazgos_aeroelasticos": hallazgos_aeroelasticos(caso), "cifras": cifras},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(cifras)} cifras en {a.resultados}")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
