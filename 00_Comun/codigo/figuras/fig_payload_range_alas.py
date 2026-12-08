"""Diagrama carga de pago-alcance del 747-8I: ALAS sin calibrar, ALAS calibrado y ACAP.

Lee los vértices de los diagramas SVG de ALAS y los compara con la lectura del
ACAP de Boeing (D6-58326-3 Rev E, figura 3.2.2). Uso:

    python fig_payload_range_alas.py
"""
from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import re
from pathlib import Path

import matplotlib.pyplot as plt

RAIZ = _RP("")
ALAS = RAIZ / "03_Resultados" / "ALAS_v1.3"
SALIDA = RAIZ / "01_Memoria" / "figuras" / "8_dimensionado_inicial"

# Lectura del ACAP 3-3 (±100 nmi): codo de MZFW y codo de capacidad de combustible.
# Carga de pago = ZFW - OEW con OEW = 220 128 kg (ACAP 2-3).
ACAP = [(0.0, 75.16), (5900.0, 75.16), (8000.0, 36.15)]

COLOR = {"calibrado": "#2a78d6", "sin_calibrar": "#eb6834", "acap": "#0b0b0b"}
TEXTO_2 = "#52514e"


def vertices(carpeta: str) -> list[tuple[float, float]]:
    svg = (ALAS / carpeta / "plots" / "payload_range.svg").read_text(encoding="utf-8")
    pares = re.findall(r"([0-9,]+) nm \| ([0-9.]+) t", svg)
    return [(float(r.replace(",", "")), float(p)) for r, p in pares]


def main() -> None:
    sin = vertices("b747_8i_sin_calibrar_20261017")
    cal = vertices("b747_8i_calibrado")

    plt.rcParams.update({"font.family": "serif", "font.size": 9})
    fig, ax = plt.subplots(figsize=(6.3, 3.6), layout="constrained")
    ax.plot(*zip(*sin), color=COLOR["sin_calibrar"], lw=2, ls="--",
            marker="s", ms=5, label="ALAS sin calibrar")
    ax.plot(*zip(*cal), color=COLOR["calibrado"], lw=2,
            marker="o", ms=5, label="ALAS calibrado (C1 y C2)")
    ax.errorbar([x for x, _ in ACAP[1:]], [y for _, y in ACAP[1:]], xerr=100,
                fmt="D", ms=6, color=COLOR["acap"], capsize=3, lw=1,
                label="ACAP 747-8 (lectura ±100 nmi)")

    for (x, y), desp, ha in ((sin[1], (6, 6), "left"), (cal[1], (-6, 6), "right")):
        ax.annotate(f"{x:,.0f} nmi".replace(",", " "), (x, y), xytext=desp,
                    textcoords="offset points", fontsize=8, color=TEXTO_2, ha=ha)

    ax.set_xlabel("Alcance, R (nmi)")
    ax.set_ylabel("Carga de pago (t)")
    ax.set_xlim(0, 12000)
    ax.set_ylim(0, 90)
    ax.grid(color="#e4e3df", lw=0.6)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    ax.legend(frameon=False, loc="lower left")

    SALIDA.mkdir(parents=True, exist_ok=True)
    for ext in ("svg", "pdf"):
        fig.savefig(SALIDA / f"payload_range_alas_747_8i.{ext}")
    print("sin calibrar:", sin)
    print("calibrado:", cal)


if __name__ == "__main__":
    main()
