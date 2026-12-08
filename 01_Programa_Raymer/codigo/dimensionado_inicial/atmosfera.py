"""Atmósfera estándar internacional (ISA) hasta 20 km.

Troposfera con gradiente de -6.5 K/km hasta 11 km y estratosfera isoterma
entre 11 y 20 km (ISO 2533:1975).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

G0 = 9.80665          # aceleración de la gravedad estándar (m/s²)
R_AIRE = 287.05287    # constante del aire seco (J/(kg·K))
GAMMA = 1.4           # cociente de calores específicos del aire
T0 = 288.15           # temperatura a nivel del mar (K)
P0 = 101_325.0        # presión a nivel del mar (Pa)
RHO0 = 1.225          # densidad a nivel del mar (kg/m³)
GRADIENTE = -0.0065   # gradiente térmico de la troposfera (K/m)
H_TROPOPAUSA = 11_000.0
T_TROPOPAUSA = T0 + GRADIENTE * H_TROPOPAUSA
P_TROPOPAUSA = P0 * (T_TROPOPAUSA / T0) ** (-G0 / (GRADIENTE * R_AIRE))

FT = 0.3048           # pie (m)
NM = 1852.0           # milla náutica (m)
KT = NM / 3600.0      # nudo (m/s)
LB = 0.45359237       # libra masa (kg)


@dataclass(frozen=True)
class Estado:
    """Propiedades del aire a una altitud geopotencial."""

    h: float      # altitud (m)
    T: float      # temperatura (K)
    p: float      # presión (Pa)
    rho: float    # densidad (kg/m³)
    a: float      # velocidad del sonido (m/s)

    @property
    def sigma(self) -> float:
        """Densidad relativa respecto al nivel del mar."""
        return self.rho / RHO0


def isa(h: float, delta_t: float = 0.0) -> Estado:
    """Devuelve el estado ISA a la altitud h (m) con un incremento de temperatura delta_t (K).

    El incremento de temperatura no altera la presión, que sigue la ley ISA,
    y reduce la densidad.
    """
    if not 0.0 <= h <= 20_000.0:
        raise ValueError("La altitud debe estar entre 0 y 20 000 m.")
    if h <= H_TROPOPAUSA:
        t_isa = T0 + GRADIENTE * h
        p = P0 * (t_isa / T0) ** (-G0 / (GRADIENTE * R_AIRE))
    else:
        t_isa = T_TROPOPAUSA
        p = P_TROPOPAUSA * math.exp(-G0 * (h - H_TROPOPAUSA) / (R_AIRE * t_isa))
    t = t_isa + delta_t
    rho = p / (R_AIRE * t)
    return Estado(h=h, T=t, p=p, rho=rho, a=math.sqrt(GAMMA * R_AIRE * t))


def presion_dinamica(h: float, mach: float) -> float:
    """Presión dinámica q = (γ/2) p M² (Pa)."""
    return 0.5 * GAMMA * isa(h).p * mach**2
