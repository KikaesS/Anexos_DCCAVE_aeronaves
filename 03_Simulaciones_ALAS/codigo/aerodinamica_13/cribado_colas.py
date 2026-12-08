"""Cribado con MSES de perfiles simétricos para los estabilizadores del avión de Raymer.

Criterios y porcentajes: Cd al Cl de compensado 40, resistencia de onda a MMO 20 y Cl
máximo convergido en la aproximación 40 (reúne los de |Cm| y de margen del ala, pues Cm = 0).

Condiciones tomadas del caso final de ALAS (03_Simulaciones_ALAS/resultados/aerodinamica_13/casos/MD1_ih30):
- Cl del horizontal: CL de la superficie en el crucero compensado, -0.225 sobre su área
  (modelo AVL de crucero de ALAS, M 0.85, alfa 2.53°, reglaje -3.0°), pasado al plano normal
  a la flecha con cos²Λ. El perfil es simétrico, por lo que se usa el valor absoluto.
- Cl máximo: a V_REF = 75.04 m/s (1.23 V_SR, CS 25.125) a nivel del mar, M 0.22.
- Espesor: candidatos simétricos del 8 al 15 %.
"""

from __future__ import annotations

import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from . import mses_directo as M
from .lectura import RAIZ

SALIDA = RAIZ / "03_Simulaciones_ALAS/resultados/aerodinamica_13/colas"
NU_FL350, A_FL350 = 1.4323e-5 / 0.3796, 296.54
PESOS = {"cd_objetivo": 40.0, "onda_mmo": 20.0, "cl_max": 40.0}
MMO = 0.90
CANDIDATOS = (
    "naca0008 n0009sm naca0010 n0012 naca001034 naca001035 naca001064 naca001065 "
    "naca001234 naca001264 n63010a n63012a n64008a naca64a010 n64012 n64012a naca16009 "
    "naca16012 rae100 rae101 rae102 rae103 rae104 sc20010 sc20012 n0011sc "
    "ls013 naca0015 n63015a n64015 n64015a naca16015"
).split()
CL_HTP_AVL = 0.225
V_REF, A0, NU0 = 75.04, 340.3, 1.461e-5
M_BAJA = round(V_REF / A0, 2)


@dataclass(frozen=True)
class Superficie:
    """Datos de la @tab:colas; Cl normal a la flecha."""

    nombre: str
    cma: float
    flecha25: float
    cl_objetivo: float

    def mach_normal(self, mach: float) -> float:
        return round(mach * math.cos(math.radians(self.flecha25)), 4)

    def reynolds(self, mach: float) -> float:
        return round(mach * A_FL350 * self.cma / NU_FL350, -4)


def flecha_c4(le: float, ar_panel: float, lam: float) -> float:
    """Flecha en c/4; ar_panel = 2 (semienvergadura)/(cuerda media)."""
    return math.degrees(
        math.atan(math.tan(math.radians(le)) - (1 - lam) / (ar_panel * (1 + lam)))
    )


def cl_normal(cl: float, flecha25: float) -> float:
    """Cl en el plano normal a la flecha (teoría de flecha simple)."""
    return round(cl / math.cos(math.radians(flecha25)) ** 2, 2)


_FLECHA_HTP = flecha_c4(43.0, 3.45, 0.26)
HTP = Superficie("htp", 6.81, _FLECHA_HTP, cl_normal(CL_HTP_AVL, _FLECHA_HTP))
VTP = Superficie("vtp", 8.99, flecha_c4(50.0, 2 * 1.18, 0.36), 0.0)
SUPERFICIES = {s.nombre: s for s in (HTP, VTP)}


def evaluar(tarea: tuple[str, str]) -> dict:
    """Polares de crucero, MMO y baja velocidad de un perfil."""
    sup, perfil = SUPERFICIES[tarea[0]], tarea[1]
    xy = M.leer_catalogo()[perfil][1]
    re_c = sup.reynolds(0.85)
    re_b = round(M_BAJA * A0 * sup.cma / NU0, -4)
    casos = {
        "crucero": (sup.mach_normal(0.85), re_c, [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5]),
        "mmo": (sup.mach_normal(MMO), re_c, [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4]),
        "baja": (M_BAJA, re_b, [0, 4, 8, *range(10, 23)]),
    }
    r: dict = {"perfil": perfil, "superficie": sup.nombre, "tc": M.espesor(xy)}
    for nombre, (m, re_, alfas) in casos.items():
        p = M.polar(perfil, xy, m, re_, [float(a) for a in alfas])
        r[nombre] = {
            "mach": m, "reynolds": re_,
            **{c: p.columna(c).tolist() for c in ("alfa", "cl", "cd", "cm", "cdw")},
        }
    return r


def metricas(r: dict, cl_obj: float) -> dict[str, float] | None:
    """Métricas interpoladas; None si el objetivo no queda cubierto."""
    c, m, b = r["crucero"], r["mmo"], r["baja"]
    for p in (c, m):
        if len(p["cl"]) < 2 or max(p["cl"]) < cl_obj or min(p["cl"]) > cl_obj + 5e-3:
            return None
    if len(b["cl"]) < 4:
        return None
    return {
        "cd_objetivo": float(np.interp(cl_obj, c["cl"], c["cd"])),
        "onda_mmo": float(np.interp(cl_obj, m["cl"], m["cdw"])),
        "cl_max": float(max(b["cl"])),
    }


def clasificar(filas: list[dict], cl_obj: float, pesos: dict[str, float] = PESOS) -> list[dict]:
    """Nota de 0 a 100 con normalización mínimo-máximo sobre los válidos."""
    v = [(f, m) for f in filas if (m := metricas(f, cl_obj)) is not None]
    if not v:
        return []
    out = []
    for f, m in v:
        nota = 0.0
        for k, w in pesos.items():
            col = [x[1][k] for x in v]
            a, b = min(col), max(col)
            u = 1.0 if b - a < 1e-9 else (m[k] - a) / (b - a)
            if k != "cl_max":
                u = 1.0 if b - a < 1e-9 else 1 - u
            nota += w * u
        out.append({"perfil": f["perfil"], "tc": f["tc"], **m, "nota": nota})
    return sorted(out, key=lambda d: -d["nota"])


def main(trabajadores: int = 5) -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    tareas = [(s, p) for s in SUPERFICIES for p in CANDIDATOS]
    with ProcessPoolExecutor(trabajadores) as ex:
        filas = list(ex.map(evaluar, tareas))
    (SALIDA / "polares.json").write_text(json.dumps(filas), encoding="utf-8")
    for s in SUPERFICIES.values():
        rank = clasificar([f for f in filas if f["superficie"] == s.nombre], s.cl_objetivo)
        (SALIDA / f"clasificacion_{s.nombre}.json").write_text(
            json.dumps(rank, indent=1), encoding="utf-8"
        )


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5)
