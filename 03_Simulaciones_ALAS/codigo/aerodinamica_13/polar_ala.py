"""Polar del ala aislada: AVL (inducida) y franjas con las polares de MSES (perfil y onda).

La geometría es la superficie Main Wing del fichero de AVL que escribe ALAS. El Cl normal
de cada franja es cl / cos²Λ y la resistencia de onda 2D se proyecta con cos³Λ.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
sys.path.insert(0, str(_RP("02_Codigo")))

from estilo import (  # noqa: E402
    ANCHO_TEXTO_IN, GRIS, GRIS_OSCURO, VERDE_OSCURO, aplicar_estilo, ruta_salida,
)

from aerodinamica_13.lectura import RAIZ, base_datos, leer_series  # noqa: E402

AVL = RAIZ / "Herramientas_externas/ALAS/avl/avl352.exe"
CASO = RAIZ / "03_Simulaciones_ALAS/resultados/aerodinamica_13/casos/MD1_ih30"
CAMPANA = (
    RAIZ / "05_Complemento_perfiles/optimizacion_perfiles_mk2/resultados"
    / "Resultados_A320-200_M_0.850_1795441838471/ranking.json"
)
FLECHA = math.radians(39.1)
MACH = 0.85


def solo_ala(texto: str, mach: float = MACH) -> str:
    """Conserva la cabecera y la primera superficie e impone el Mach."""
    lineas = texto.splitlines()
    sup = [i for i, l in enumerate(lineas) if l.strip() == "SURFACE"]
    lineas = lineas[: sup[1]]
    lineas[1] = f"{mach}"
    return "\n".join(lineas) + "\n"


def leer_ft(texto: str) -> dict[str, float]:
    """CLtot, CDind y factor de eficiencia de una salida FT de AVL."""
    out = {}
    for clave in ("Alpha", "CLtot", "CDind", "CDff", "Cmtot", "e"):
        m = re.search(rf"(?<![A-Za-z]){clave}\s*=\s*([-+\d.Ee]+)", texto)
        if m:
            out[clave] = float(m.group(1))
    return out


def barrido_avl(alfas: list[float]) -> list[dict[str, float]]:
    texto = (CASO / "avl/optimized_aircraft.avl").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "ala.avl").write_text(solo_ala(texto))
        orden = "LOAD ala.avl\nOPER\n"
        for i, a in enumerate(alfas):
            orden += f"A A {a}\nX\nFT\n{i:03d}.ft\n"
        subprocess.run([str(AVL)], input=orden + "\n\nQUIT\n", text=True, cwd=d,
                       capture_output=True, timeout=600)
        return [leer_ft((d / f"{i:03d}.ft").read_text()) for i in range(len(alfas))]


def polares_mses(perfil: str = "rae2822") -> dict[str, dict[str, np.ndarray]]:
    """Cl, Cd total y Cd de onda por sección."""
    out = {}
    for f in json.loads(CAMPANA.read_text(encoding="utf-8"))["results"]:
        if f["profile"] == perfil:
            p = sorted((q for q in f["polar"]["points"] if q.get("converged")), key=lambda q: q["cl"])
            out[f["section"]] = {k: np.array([q[k] for q in p]) for k in ("cl", "cd", "cdw")}
    return out


def planta() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """y, cuerda y cl local con CL = 1 del reparto de ALAS."""
    g = base_datos(CASO)["geometry"]
    s = leer_series(CASO / "plots/span_loading.csv")[(1, "Calculated lift")]
    y, q = np.array(s["x"]), np.array(s["y"])
    yk, b2 = g["break_span_m"], g["span_m"] / 2
    c = np.interp(y, [0, yk, b2], [g["root_chord_m"], g["break_chord_m"], g["tip_chord_m"]])
    cl = q / c
    return y, c, cl * g["reference_area_m2"] / (2 * np.trapezoid(q, y))


def resistencia_perfil(CL: float) -> tuple[float, float]:
    """CD de perfil sin onda y CD de onda del ala a un CL."""
    y, c, cl1 = planta()
    P = polares_mses()
    g = base_datos(CASO)["geometry"]
    cln = CL * cl1 / math.cos(FLECHA) ** 2
    ys = [0.0, g["break_span_m"], g["span_m"] / 2]
    v, w = np.empty_like(y), np.empty_like(y)
    for i, (yi, cn) in enumerate(zip(y, cln)):
        vis = [np.interp(cn, P[s]["cl"], P[s]["cd"] - P[s]["cdw"]) for s in ("root", "kink", "tip")]
        ond = [max(0.0, np.interp(cn, P[s]["cl"], P[s]["cdw"])) for s in ("root", "kink", "tip")]
        v[i], w[i] = np.interp(yi, ys, vis), np.interp(yi, ys, ond)
    k = 2 / g["reference_area_m2"]
    return float(k * np.trapezoid(v * c, y)), float(k * np.trapezoid(w * c, y) * math.cos(FLECHA) ** 3)


def main() -> None:
    alfas = [float(a) for a in np.arange(-3, 5.01, 0.5)]
    av = barrido_avl(alfas)
    CL = np.array([p["CLtot"] for p in av])
    cdi = np.array([p["CDff"] for p in av])
    prf = np.array([resistencia_perfil(c) for c in CL])
    cd = cdi + prf.sum(axis=1)
    db = base_datos(CASO)["aerodynamics"]
    ac = np.array(db["cruise_polar"]["points"])
    m = (CL > 0.05) & (CL < 0.75)
    aplicar_estilo()
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(ANCHO_TEXTO_IN, 2.6), layout="constrained")
    a.plot(alfas, CL, color=VERDE_OSCURO, marker="o", ms=2)
    a.set(xlabel="Ángulo de ataque, $α$ (°)", ylabel="$C_L$ del ala")
    b.plot(cd[m], CL[m], color=VERDE_OSCURO, label="Total")
    b.plot(cdi[m], CL[m], "--", color=GRIS_OSCURO, label="Inducida")
    b.plot(prf[m].sum(axis=1), CL[m], ":", color=GRIS, label="Perfil y onda")
    b.set(xlabel="$C_D$ del ala", ylabel="$C_L$ del ala")
    b.legend(fontsize=6.5, loc="lower right")
    c.plot(CL[m], CL[m] / cd[m], color=VERDE_OSCURO, label="Ala")
    c.plot(ac[:, 0], ac[:, 2], "--", color=GRIS_OSCURO, label="Avión trimado")
    c.set(xlabel="$C_L$", ylabel="$L/D$", ylim=(0, None))
    c.legend(fontsize=6.5, loc="lower right")
    for e, letra in zip((a, b, c), "abc"):
        e.grid(True)
        e.set_title(f"({letra})", loc="left")
        e.spines[["top", "right"]].set_visible(False)
    fig.savefig(ruta_salida("13_aerodinamica", "polar_ala.svg"))
    i = np.argsort(CL)
    f = lambda v, x: float(np.interp(x, CL[i], np.asarray(v)[i]))  # noqa: E731
    r = {
        "CL_alfa_por_rad": float(np.polyfit(alfas, CL, 1)[0] * 180 / math.pi),
        "alfa_CL0_deg": float(-np.polyfit(alfas, CL, 1)[1] / np.polyfit(alfas, CL, 1)[0]),
        **{f"CL{x}": {"cdi": f(cdi, x), "perfil": f(prf[:, 0], x), "onda": f(prf[:, 1], x),
                      "cd": f(cd, x), "LD": x / f(cd, x)} for x in (0.42, 0.52)},
        "LD_max": float(np.max(CL[m] / cd[m])), "CL_LD_max": float(CL[m][np.argmax(CL[m] / cd[m])]),
        "e": f([p["e"] for p in av], 0.42),
    }
    (RAIZ / "03_Simulaciones_ALAS/resultados/aerodinamica_13/polar_ala.json").write_text(json.dumps(r, indent=1))
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
