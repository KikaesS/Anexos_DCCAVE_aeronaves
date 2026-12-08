"""Contraste de la polar de ALAS del 747-8I con OpenFOAM y polares publicadas.

Polares publicadas: Sun et al. (2020), tabla 4, y OpenAP (b748.yml), con S = 554 m².
CFD: caso mi_crucero_800 (fuerzas) y crucero_media_a2 (reparto por componentes,
misma malla, 300 iteraciones).
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from .lectura import CASO_747, CFD, RAIZ, base_datos, leer_csv, leer_series

S_ALAS = 575.5
S_PUB = 554.0
S_CFD = 573.2
P_FL350 = 23842.0
MACH = 0.85
SUN = (0.027, 0.049)
OPENAP = (0.021, 0.047)


@dataclass(frozen=True)
class Polar:
    """Polar parabólica referida a una superficie propia."""

    cd0: float
    k: float
    s: float

    def cd(self, cl: np.ndarray | float, s_ref: float) -> np.ndarray | float:
        """CD con la superficie s_ref para un CL también referido a s_ref."""
        r = s_ref / self.s
        return (self.cd0 + self.k * (np.asarray(cl) * r) ** 2) / r


def presion_dinamica() -> float:
    return 0.7 * P_FL350 * MACH**2


def polar_alas() -> tuple[np.ndarray, np.ndarray]:
    """CL y CD de la polar trimada a M 0.85 con resistencia de onda."""
    p = np.array(base_datos(CASO_747)["aerodynamics"]["cruise_polar"]["points"])
    return p[:, 0], p[:, 1]


def componentes_cfd() -> dict[str, tuple[float, float]]:
    """CD de presión y viscoso por componente (avión completo)."""
    qs = presion_dinamica() * S_CFD
    filas = leer_csv(CFD / "results/crucero_media_a2/regions/wall_loads.csv")
    return {
        f["component"]: (
            float(f["pressure_drag_full_N"]) / qs,
            float(f["viscous_drag_full_N"]) / qs,
        )
        for f in filas
    }


def cl_alas_vspaero(alfa: float) -> float:
    """CL de VSPAERO (ALAS) extrapolado linealmente a la incidencia pedida."""
    s = leer_series(CASO_747 / "plots/vspaero_polar.csv")[(1, "VSPAERO native")]
    a, b = np.polyfit(s["x"], s["y"], 1)
    return float(a * alfa + b)


def reparto(origen: str) -> tuple[np.ndarray, np.ndarray]:
    """Semienvergadura adimensional y carga normalizada con su media."""
    if origen == "cfd":
        filas = leer_csv(CFD / "results/crucero_media_a2/regions/wing_span_pressure_load.csv")
        y1 = np.array([float(f["y_min_m"]) for f in filas])
        y2 = np.array([float(f["y_max_m"]) for f in filas])
        q = np.array([float(f["pressure_lift_half_N"]) for f in filas]) / (y2 - y1)
        y, b2 = (y1 + y2) / 2, y2[-1]
    else:
        s = leer_series(CASO_747 / "plots/span_loading.csv")[(1, "Calculated lift")]
        y, q = np.array(s["x"]), np.array(s["y"])
        b2 = 34.2
    m = y / b2 >= 0.15
    y, q = y[m] / b2, q[m]
    return y, q / (np.trapezoid(q, y) / (y[-1] - y[0]))


def resumen() -> dict:
    cl, cd = polar_alas()
    sun, oap = Polar(*SUN, S_PUB), Polar(*OPENAP, S_PUB)
    comp = componentes_cfd()
    cfd = json.loads((CFD / "results/mi_crucero_800/summary.json").read_text())["last"]
    filas = []
    for c in (0.3, 0.4, 0.45, 0.5, 0.55, 0.6):
        d = float(np.interp(c, cl, cd))
        filas.append(
            dict(
                cl=c, alas=d,
                sun=float(sun.cd(c, S_ALAS)), openap=float(oap.cd(c, S_ALAS)),
                err_sun=100 * (d / float(sun.cd(c, S_ALAS)) - 1),
                err_openap=100 * (d / float(oap.cd(c, S_ALAS)) - 1),
            )
        )
    cl_cfd = cfd["Cl"] * S_CFD / S_ALAS
    cd_cfd = cfd["Cd"] * S_CFD / S_ALAS
    d = float(np.interp(cl_cfd, cl, cd))
    y_c, q_c = reparto("cfd")
    y_a, q_a = reparto("alas")
    q_ai = np.interp(y_c, y_a, q_a)
    return dict(
        polar=filas,
        media_abs_sun=float(np.mean([abs(f["err_sun"]) for f in filas])),
        media_abs_openap=float(np.mean([abs(f["err_openap"]) for f in filas])),
        cfd=dict(
            cl=cl_cfd, cd=cd_cfd, cd_alas=d, err_cd_cfd_frente_alas=100 * (cd_cfd / d - 1),
            cl_vspaero_2deg=cl_alas_vspaero(2.0),
            err_cl_alas=100 * (cl_alas_vspaero(2.0) / cl_cfd - 1),
            componentes={k: (v[0], v[1]) for k, v in comp.items()},
            cd_total_componentes=sum(sum(v) for v in comp.values()),
            cd_viscoso=sum(v[1] for v in comp.values()),
        ),
        reparto_rms=100 * float(np.sqrt(np.mean((q_ai - q_c) ** 2))),
    )


if __name__ == "__main__":
    r = resumen()
    (RAIZ / "03_Simulaciones_ALAS/resultados/aerodinamica_13").mkdir(parents=True, exist_ok=True)
    (RAIZ / "03_Simulaciones_ALAS/resultados/aerodinamica_13/validacion_747.json").write_text(
        json.dumps(r, indent=1), encoding="utf-8"
    )
    print(json.dumps(r, indent=1))
