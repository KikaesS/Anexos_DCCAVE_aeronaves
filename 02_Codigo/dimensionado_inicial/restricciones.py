"""Restricciones de actuaciones del diagrama de diseño (matching chart).

Las cargas alares se expresan como m/S en kg/m² referidas a la MTOW, y las
relaciones empuje-peso como T_TO/(m_MTO g), con el empuje de despegue de todos
los motores, igual que en Scholz.

Referencias:
    Scholz, D., Aircraft Design, HAW Hamburg, cap. 5 (método de Loftin, 1980):
    ec. (5.5)-(5.6) aterrizaje, (5.10) despegue, (5.14) segundo segmento,
    (5.21b) resistencia de los flaps, (5.24) aproximación frustrada,
    (5.29) empuje relativo en crucero.
    Raymer, 6.ª ed.: ec. (5.3) ascenso, (5.4) corrección a despegue y
    (6.13) eficiencia en vuelo nivelado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from atmosfera import FT, G0, isa, presion_dinamica

K_L = 0.107   # coeficiente de aterrizaje de Loftin (kg/m³)
K_TO = 2.34   # coeficiente de despegue de Loftin (m³/kg)


# Aterrizaje y despegue --------------------------------------------------------

def carga_alar_aterrizaje(cl_max_l: float, s_lfl: float, sigma: float = 1.0) -> float:
    """m_ML/S máxima, ec. (5.5): m_ML/S = k_L σ CLmax,L s_LFL (kg/m²)."""
    return K_L * sigma * cl_max_l * s_lfl


def carga_alar_aterrizaje_mtow(cl_max_l: float, s_lfl: float, mml_mmto: float,
                               sigma: float = 1.0) -> float:
    """m_MTO/S máxima por aterrizaje, ec. (5.6)."""
    return carga_alar_aterrizaje(cl_max_l, s_lfl, sigma) / mml_mmto


def cl_max_desde_aterrizaje(m_s_ml: float, s_lfl: float, sigma: float = 1.0) -> float:
    """CLmax,L que reproduce una longitud de aterrizaje conocida (inversa de 5.5)."""
    return m_s_ml / (K_L * sigma * s_lfl)


def tw_despegue(m_s: float, s_tofl: float, cl_max_to: float, sigma: float = 1.0) -> float:
    """T/W mínima por despegue, ec. (5.10): T/W = k_TO (m/S) / (s_TOFL σ CLmax,TO)."""
    return K_TO * m_s / (s_tofl * sigma * cl_max_to)


def cl_max_desde_despegue(m_s: float, t_w: float, s_tofl: float, sigma: float = 1.0) -> float:
    """CLmax,TO que reproduce una longitud de despegue conocida (inversa de 5.10)."""
    return K_TO * m_s / (s_tofl * sigma * t_w)


# Ascenso con un motor inoperativo -------------------------------------------

@dataclass(frozen=True)
class Configuracion:
    """Polar de baja velocidad con flaps, según Loftin (Scholz, apartado 5.4)."""

    cl: float
    cd0: float
    alargamiento: float
    e: float = 0.7
    tren_fuera: bool = False
    cd_tren: float = 0.015

    @property
    def cd_flap(self) -> float:
        """Incremento de resistencia de los flaps, ec. (5.21b), válida con CL >= 1.1."""
        return max(0.05 * self.cl - 0.055, 0.0)

    @property
    def cd(self) -> float:
        """CD = CD0 + ΔCD,flap + ΔCD,tren + CL²/(π A e), ec. (5.19)-(5.21)."""
        return (self.cd0 + self.cd_flap + (self.cd_tren if self.tren_fuera else 0.0)
                + self.cl**2 / (math.pi * self.alargamiento * self.e))

    @property
    def eficiencia(self) -> float:
        """E = CL / CD, ec. (5.18)."""
        return self.cl / self.cd


def tw_ascenso(n_motores: int, gradiente: float, eficiencia: float,
               masa_relativa: float = 1.0, motor_inoperativo: bool = True) -> float:
    """T/W mínima por gradiente de ascenso, ec. (5.14) y (5.24).

    gradiente en tanto por uno; masa_relativa = m/m_MTO en el segmento.
    """
    factor = n_motores / (n_motores - 1) if motor_inoperativo else 1.0
    return factor * (1.0 / eficiencia + math.sin(math.atan(gradiente))) * masa_relativa


# Crucero y techo -------------------------------------------------------------

def empuje_relativo_crucero(bpr: float, h_m: float) -> float:
    """T_CR/T_TO para M ≈ 0.8 en función de la derivación y la altitud, ec. (5.29)."""
    h_ft = h_m / FT
    return (3.962e-7 * bpr - 1.210e-5) * h_ft - 0.0248 * bpr + 0.7125


def tw_crucero(m_s: float, h_m: float, mach: float, cd0: float, alargamiento: float,
               e: float, beta: float, alfa: float, velocidad_vertical: float = 0.0) -> float:
    """T_TO/W_TO para volar nivelado o con una velocidad vertical dada en crucero.

    T/W en la condición = 1/(L/D) + Vv/V, ec. (5.3) de Raymer, con L/D de la
    ec. (6.13) a la carga alar real β m/S. La conversión a despegue divide por
    el empuje relativo α y multiplica por β, ec. (5.4).
    """
    q = presion_dinamica(h_m, mach)
    w_s_pa = beta * m_s * G0
    l_d = 1.0 / (q * cd0 / w_s_pa + w_s_pa / (q * math.pi * alargamiento * e))
    v = mach * isa(h_m).a
    return beta / alfa * (1.0 / l_d + velocidad_vertical / v)
