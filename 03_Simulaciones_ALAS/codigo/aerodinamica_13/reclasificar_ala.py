"""Reclasificación de la campaña del ala con los pesos acordados.

Usa las polares de MK2. Frente a su clasificación, la resistencia de onda negativa por
redondeo se toma como cero y se admiten barridos con algún punto sin converger si el
Cl objetivo queda interpolado entre puntos convergidos.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import sys
from pathlib import Path

PESOS = {"cd_at_target": (40, -1), "cdw_at_target": (20, -1), "cm_abs_at_target": (20, -1),
         "cl_max_sampled": (20, 1)}
ESPESOR = {"root": (0.098, 0.142), "kink": (0.098, 0.142), "tip": (0.078, 0.123)}


def clasificar(filas: list[dict], seccion: str, pesos: dict = PESOS) -> list[dict]:
    """Normalización mínimo-máximo sobre los perfiles válidos de la sección."""
    v = []
    for f in filas:
        m = f["metrics"]
        if f["section"] != seccion or m.get("target_status") != "interpolated":
            continue
        tc = f["eligibility"]["evidence"]["thickness_ratio"]
        if not ESPESOR[seccion][0] <= tc <= ESPESOR[seccion][1]:
            continue
        x = {k: m[k] for k in pesos}
        x["cdw_at_target"] = max(0.0, x["cdw_at_target"])
        v.append((f["profile"], tc, x, m))
    out = []
    for p, tc, x, m in v:
        nota = 0.0
        for k, (w, s) in pesos.items():
            col = [q[2][k] for q in v]
            a, b = min(col), max(col)
            u = 1.0 if b == a else (x[k] - a if s > 0 else b - x[k]) / (b - a)
            nota += w * u
        out.append({"perfil": p, "tc": tc, **x, "puntos": m["valid_points"],
                    "alfa": m["alpha_at_target_deg"], "nota": nota})
    return sorted(out, key=lambda d: -d["nota"])


if __name__ == "__main__":
    caso = Path(sys.argv[1])
    filas = json.loads((caso / "ranking.json").read_text(encoding="utf-8"))["results"]
    r = {s: clasificar(filas, s) for s in ESPESOR}
    sal = _RP("") / "03_Simulaciones_ALAS/resultados/aerodinamica_13/clasificacion_ala.json"
    sal.write_text(json.dumps(r, indent=1), encoding="utf-8")
    for s, l in r.items():
        print(s)
        for d in l:
            print(f"  {d['perfil']:8s} {d['tc']:.3f} {d['cd_at_target']:.5f} {d['cdw_at_target']:.5f} "
                  f"{d['cm_abs_at_target']:.3f} {d['cl_max_sampled']:.3f} {d['puntos']:2d} {d['nota']:.1f}")
    for w in ((60, 20, 10, 10), (30, 25, 15, 30), (25, 25, 25, 25), (50, 30, 0, 20)):
        p = {k: (x, PESOS[k][1]) for k, x in zip(PESOS, w)}
        print(w, {s: [(d["perfil"], round(d["nota"])) for d in clasificar(filas, s, p)[:3]] for s in ESPESOR})
