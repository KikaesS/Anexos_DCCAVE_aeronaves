"""Figuras de la validación del modelo y de la elección de perfiles (capítulo 13)."""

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

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
sys.path.insert(0, str(_RP("02_Codigo")))

from estilo import (  # noqa: E402
    ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, VERDE_OSCURO, aplicar_estilo, ruta_salida,
)

from aerodinamica_13 import cribado_colas as C  # noqa: E402
from aerodinamica_13 import mses_directo as M  # noqa: E402
from aerodinamica_13 import validacion_747 as V  # noqa: E402
from aerodinamica_13.lectura import RAIZ  # noqa: E402
from aerodinamica_13.reclasificar_ala import clasificar  # noqa: E402

CAP = "13_aerodinamica"
AZUL, ROJO = "#2f5d8a", "#a83232"
ESTILOS = [(VERDE_OSCURO, "-"), (GRIS_OSCURO, "--"), (AZUL, "-."), (ROJO, ":")]
SECCIONES = {"root": "Raíz", "kink": "Quiebro", "tip": "Punta"}
OBJETIVO = {"root": 0.60, "kink": 0.79, "tip": 0.75}
RESULTADOS = RAIZ / "05_Complemento_perfiles/optimizacion_perfiles_mk2/resultados"
FIJOS = {
    "n0012": "NACA 0012", "n0009sm": "NACA 0009", "n64012": "NACA 64-012",
    "n63012a": "NACA 63-012A", "n64012a": "NACA 64-012A", "rae2822": "RAE 2822",
    "cast102": "CAST 10-2", "dfvlrr4": "DFVLR R-4", "lg10sc": "Lockheed-Georgia SC",
    "whitcomb": "Whitcomb integral", "rcsc2": "RC-SC2", "naca64a010": "NACA 64A010",
    "ls013": "LS(1)-0013", "n63015a": "NACA 63-015A", "n64015a": "NACA 64-015A",
    "n64015": "NACA 64-015", "naca0015": "NACA 0015",
}


def nombre(p: str) -> str:
    """Designación legible de un perfil del catálogo."""
    if p in FIJOS:
        return FIJOS[p]
    if p.startswith("sc2"):
        return f"SC(2)-{p[3:]}"
    if p.startswith("naca00"):
        return f"NACA {p[4:8]}" + (f"-{p[8:]}" if len(p) > 8 else "")
    return p.upper().replace("RAE", "RAE ")


def _guardar(fig: plt.Figure, n: str) -> None:
    for a in fig.axes:
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(ruta_salida(CAP, f"{n}.svg"))
    plt.close(fig)


def validacion_polar() -> None:
    cl, cd = V.polar_alas()
    fig, (a, b) = plt.subplots(1, 2, figsize=(ANCHO_TEXTO_IN, 2.7), layout="constrained")
    a.plot(cd, cl, color=VERDE_OSCURO, label="ALAS")
    for (cd0, k), et, st in ((V.OPENAP, "OpenAP", "--"), (V.SUN, "Sun et al.", "-.")):
        a.plot(V.Polar(cd0, k, V.S_PUB).cd(cl, V.S_ALAS), cl, st, color=GRIS_OSCURO, label=et)
    r = V.resumen()["cfd"]
    a.plot(r["cd"], r["cl"], "o", color=ROJO, label="OpenFOAM (2°)")
    a.set(xlabel="Coeficiente de resistencia, $C_D$", xlim=(0.01, 0.12),
          ylabel="Coeficiente de sustentación, $C_L$")
    a.legend(loc="lower right")
    a.grid(True)
    a.set_title("(a)", loc="left")
    orden = ["ala", "gondolas", "fuselaje", "cola", "pilones"]
    p = [r["componentes"][o][0] for o in orden]
    f = [r["componentes"][o][1] for o in orden]
    y = np.arange(len(orden))
    b.barh(y, p, color=VERDE_OSCURO, label="Presión")
    b.barh(y, f, left=p, color=GRIS, label="Fricción")
    for i, t in enumerate(np.add(p, f)):
        b.text(t + 0.001, i, f"{t:.4f}", va="center", fontsize=8)
    b.axvline(r["cd_alas"], color=ROJO, ls=":", lw=1)
    b.text(r["cd_alas"] + 0.0008, 3.5, f"ALAS, total: {r['cd_alas']:.4f}", color=ROJO,
           fontsize=7.5, va="center")
    b.set(yticks=y, yticklabels=["Ala", "Góndolas", "Fuselaje", "Colas", "Pilones"],
          xlabel="$C_D$ del componente (OpenFOAM)", xlim=(0, 0.066))
    b.invert_yaxis()
    b.legend(loc="center right")
    b.set_title("(b)", loc="left")
    _guardar(fig, "validacion_polar")


def validacion_reparto() -> None:
    fig, a = plt.subplots(figsize=(0.65 * ANCHO_TEXTO_IN, 2.4), layout="constrained")
    a.plot(*V.reparto("alas"), color=VERDE_OSCURO, label="ALAS (VLM)")
    a.plot(*V.reparto("cfd"), "o--", ms=3, color=ROJO, label="OpenFOAM")
    a.set(xlabel="Posición en la semienvergadura, $2y/b$", xlim=(0.1, 1), ylim=(0, None),
          ylabel="Carga normalizada con su media")
    for y in (11.93, 21.18):
        a.axvline(y / 34.2, color=GRIS_CLARO, lw=4, zorder=0)
    a.legend()
    a.grid(True)
    _guardar(fig, "validacion_reparto")


def filas_ala(caso: Path) -> list[dict]:
    return json.loads((caso / "ranking.json").read_text(encoding="utf-8"))["results"]


def mejores(filas: list[dict], seccion: str, n: int = 4) -> list[dict]:
    por_perfil = {f["profile"]: f for f in filas if f["section"] == seccion}
    return [por_perfil[d["perfil"]] for d in clasificar(filas, seccion)[:n]]


def _pol(f: dict) -> tuple[np.ndarray, np.ndarray]:
    p = sorted((q for q in f["polar"]["points"] if q.get("converged")), key=lambda q: q["alpha_deg"])
    return np.array([q["cl"] for q in p]), np.array([q["cd"] for q in p])


def polares_ala(caso: Path) -> None:
    filas = filas_ala(caso)
    fig, ejes = plt.subplots(1, 3, figsize=(ANCHO_TEXTO_IN, 2.9), layout="constrained", sharey=True)
    for a, s, letra in zip(ejes, SECCIONES, "abc"):
        for f, (c, st) in zip(mejores(filas, s), ESTILOS):
            cl, cd = _pol(f)
            a.plot(cd * 1e4, cl, st, color=c, marker="o", ms=2, label=nombre(f["profile"]))
        a.axhline(OBJETIVO[s], color=GRIS_CLARO, lw=1.2, zorder=0)
        a.set(xlim=(30, 250), xlabel=r"$C_d \cdot 10^4$")
        a.grid(True)
        a.set_title(f"({letra}) {SECCIONES[s]}", loc="left")
        a.legend(fontsize=6.5, loc="lower right")
    ejes[0].set_ylabel("Coeficiente de sustentación, $C_l$")
    _guardar(fig, "polares_perfiles_ala")


def cp_ala(caso: Path) -> None:
    """Cp de los dos mejores perfiles de cada sección en su Cl objetivo."""
    filas, cat = filas_ala(caso), M.leer_catalogo()
    fig, ejes = plt.subplots(1, 3, figsize=(ANCHO_TEXTO_IN, 2.9), layout="constrained", sharey=True)
    for a, s, letra in zip(ejes, SECCIONES, "abc"):
        for f, (c, st) in zip(mejores(filas, s, 2), ESTILOS):
            co = f["condition"]
            alfa = round(f["metrics"]["alpha_at_target_deg"], 3)
            r = M.distribucion_cp(f["profile"], cat[f["profile"]][1], round(co["mach"], 5),
                                  round(co["reynolds"], -4), alfa)
            if r is None:
                print("sin Cp", s, f["profile"])
                continue
            for k, (x, cp) in enumerate(zip(*r)):
                a.plot(x, cp, st, color=c, lw=1.1, label=nombre(f["profile"]) if k == 0 else None)
        a.set(xlabel="Posición, $x/c$")
        a.grid(True)
        a.set_title(f"({letra}) {SECCIONES[s]}, $C_l$ = {OBJETIVO[s]:.2f}", loc="left", fontsize=8.5)
        a.legend(fontsize=6.5)
    ejes[0].invert_yaxis()
    ejes[0].set_ylabel("Coeficiente de presión, $C_p$")
    _guardar(fig, "cp_perfiles_ala")


def colas() -> None:
    P = json.loads((C.SALIDA / "polares.json").read_text())
    cat = M.leer_catalogo()
    fig, ejes = plt.subplots(2, 2, figsize=(ANCHO_TEXTO_IN, 4.9), layout="constrained")
    for j, (sup, t) in enumerate(((C.HTP, "Horizontal"), (C.VTP, "Vertical"))):
        f = [p for p in P if p["superficie"] == sup.nombre]
        rank = C.clasificar(f, sup.cl_objetivo)
        # Los tres mejores y el perfil adoptado (NACA 0012), que no es el primero.
        adoptado = next(d for d in rank if d["perfil"] == "n0012")
        lineas = [d for d in rank[:3] if d is not adoptado] + [adoptado]
        a, b = ejes[0, j], ejes[1, j]
        for d, (c, st) in zip(lineas, ESTILOS):
            q = next(p for p in f if p["perfil"] == d["perfil"])["crucero"]
            a.plot(np.array(q["cd"]) * 1e4, q["cl"], st, color=c, marker="o", ms=2,
                   label=nombre(d["perfil"]))
        a.axhline(sup.cl_objetivo, color=GRIS_CLARO, lw=1.2, zorder=0)
        a.set(xlabel=r"$C_d \cdot 10^4$", ylabel="$C_l$")
        a.grid(True)
        a.legend(fontsize=6.5, loc="lower right")
        a.set_title(f"({'ab'[j]}) {t}, $M_n$ = {sup.mach_normal(0.85):.2f}", loc="left")
        for d, (c, st) in zip((rank[0], adoptado), ESTILOS):
            q = next(p for p in f if p["perfil"] == d["perfil"])["crucero"]
            alfa = round(float(np.interp(sup.cl_objetivo, q["cl"], q["alfa"])), 3)
            r = M.distribucion_cp(d["perfil"], cat[d["perfil"]][1], sup.mach_normal(0.85),
                                  sup.reynolds(0.85), alfa)
            if r is None:
                print("sin Cp", sup.nombre, d["perfil"])
                continue
            for k, (x, cp) in enumerate(zip(*r)):
                b.plot(x, cp, st, color=c, lw=1.1, label=nombre(d["perfil"]) if k == 0 else None)
        b.invert_yaxis()
        b.grid(True)
        b.legend(fontsize=6.5)
        b.set(xlabel="Posición, $x/c$", ylabel="$C_p$")
        b.set_title(f"({'cd'[j]}) {t}, $C_l$ = {sup.cl_objetivo:.2f}", loc="left")
    _guardar(fig, "perfiles_colas")


if __name__ == "__main__":
    aplicar_estilo()
    plt.rcParams["axes.axisbelow"] = True  # rejilla por debajo de barras y superficies
    validacion_polar()
    validacion_reparto()
    colas()
    if len(sys.argv) > 1:
        polares_ala(RESULTADOS / sys.argv[1])
        cp_ala(RESULTADOS / sys.argv[1])
