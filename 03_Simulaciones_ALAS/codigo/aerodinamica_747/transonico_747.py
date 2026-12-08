"""Perfil supercrítico con resistencia de onda de Korn y Lock para AeroBuildup.

El modelo transónico que AeroSandbox añade a NeuralFoil fija el Mach crítico con
el Cp mínimo incompresible y la regla de Kármán-Tsien. Ese criterio corresponde a
la aparición de flujo sónico, no a la divergencia de resistencia de un perfil
supercrítico, que admite una bolsa supersónica sin onda de choque fuerte. Con él,
el SC(2)-0714 diverge a Mach normal 0.62 con Cl = 0.6, muy por debajo de su punto
de diseño, M = 0.74 con Cl = 0.7 (familia de Harris, NASA TP-2969). Por eso, en el ala, se sustituye por:

    M_DD = κ_A / cos Λ - (t/c) / cos² Λ - Cl / (10 cos³ Λ)       (Korn, con flecha)
    M_cr = M_DD - (0.1 / 80)^(1/3)
    ΔCD_onda = 20 (M - M_cr)^4,  M > M_cr                         (Lock)

con κ_A = 0.95 para perfiles supercríticos (Mason, Configuration Aerodynamics,
cap. 7; Malone y Mason, J. Aircraft 32(2), 1995).

La parte viscosa se toma de NeuralFoil en incompresible y la sustentación y el
momento se corrigen con Prandtl-Glauert en el Mach normal que entrega AeroBuildup.
"""

from __future__ import annotations

from typing import Any

import aerosandbox as asb
import aerosandbox.numpy as np

KAPPA_SUPERCRITICO: float = 0.95
DELTA_CRITICO: float = (0.1 / 80) ** (1 / 3)


def mach_divergencia_korn(cl: Any, espesor: float, flecha_deg: float,
                          kappa: float = KAPPA_SUPERCRITICO) -> Any:
    c = np.cosd(flecha_deg)
    return kappa / c - espesor / c**2 - cl / (10 * c**3)


def resistencia_onda_lock(mach: Any, mach_critico: Any) -> Any:
    exceso = np.softmax(mach - mach_critico, 0.0, softness=0.002)
    return 20 * exceso**4


class PerfilSupercritico(asb.Airfoil):
    """asb.Airfoil cuya resistencia de onda sigue el modelo de Korn y Lock.

    flecha_deg: flecha del 25 % de la cuerda del tramo al que pertenece la sección;
    sirve para recuperar el Mach de vuelo a partir del Mach normal.
    """

    def __init__(self, base: asb.Airfoil, flecha_deg: float,
                 kappa: float = KAPPA_SUPERCRITICO) -> None:
        super().__init__(name=base.name, coordinates=base.coordinates)
        self.flecha_deg = float(flecha_deg)
        self.kappa = float(kappa)
        self.espesor = float(base.max_thickness())

    def get_aero_from_neuralfoil(self, alpha: Any, Re: Any, mach: Any = 0.0,
                                 **kwargs: Any) -> dict[str, Any]:
        aero = super().get_aero_from_neuralfoil(alpha=alpha, Re=Re, mach=0.0, **kwargs)
        beta = np.sqrt(np.softmax(1 - mach**2, 0.05, softness=0.01))
        cl = aero["CL"] / beta
        cm = aero["CM"] / beta
        mach_vuelo = mach / np.cosd(self.flecha_deg)
        m_dd = mach_divergencia_korn(cl, self.espesor, self.flecha_deg, self.kappa)
        m_cr = m_dd - DELTA_CRITICO
        cd_onda = resistencia_onda_lock(mach_vuelo, m_cr)
        salida = dict(aero)
        salida.update({"CL": cl, "CM": cm, "CD": aero["CD"] + cd_onda,
                       "CD_onda": cd_onda, "mach_crit": m_cr, "mach_dd": m_dd})
        return salida
