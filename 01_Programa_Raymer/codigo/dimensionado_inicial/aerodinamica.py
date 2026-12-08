"""Estimaciones aerodinámicas del dimensionado inicial.

Referencias:
    Raymer, 6.ª ed.: ec. (3.12), eficiencia máxima por alargamiento mojado;
    ec. (6.13), eficiencia con polar parabólica.
    Scholz, Aircraft Design, cap. 5: ec. (5.39) a (5.41), sustentación de diseño
    y eficiencia fuera del punto de mínima resistencia.
"""

from __future__ import annotations

import math


def ld_max_alargamiento_mojado(alargamiento: float, swet_sref: float, k_ld: float = 15.5) -> float:
    """(L/D)max = K_LD sqrt(A / (Swet/Sref)), ec. (3.12); K_LD = 15.5 en reactores civiles."""
    return k_ld * math.sqrt(alargamiento / swet_sref)


def factor_inducida(alargamiento: float, e: float) -> float:
    """K = 1 / (π A e)."""
    return 1.0 / (math.pi * alargamiento * e)


def ld_max_polar(cd0: float, alargamiento: float, e: float) -> float:
    """(L/D)max = 1 / (2 sqrt(CD0 K)) de la polar parabólica."""
    return 0.5 / math.sqrt(cd0 * factor_inducida(alargamiento, e))


def cl_ld_max(cd0: float, alargamiento: float, e: float) -> float:
    """Coeficiente de sustentación de máxima eficiencia, CL = sqrt(CD0 / K)."""
    return math.sqrt(cd0 / factor_inducida(alargamiento, e))


def cl_alcance_maximo(cd0: float, alargamiento: float, e: float) -> float:
    """CL de máximo alcance de un reactor, CL = sqrt(CD0 / (3 K)); L/D = 0.866 (L/D)max."""
    return math.sqrt(cd0 / (3.0 * factor_inducida(alargamiento, e)))


def ld_polar(cl: float, cd0: float, alargamiento: float, e: float) -> float:
    """L/D = CL / (CD0 + K CL²)."""
    return cl / (cd0 + factor_inducida(alargamiento, e) * cl**2)


def ld_carga_alar(q: float, cd0: float, w_s_pa: float, alargamiento: float, e: float) -> float:
    """L/D en vuelo nivelado a la carga alar actual, ec. (6.13) de Raymer.

    L/D = 1 / [q CD0 / (W/S) + (W/S) / (q π A e)], con W/S en Pa.
    """
    return 1.0 / (q * cd0 / w_s_pa + w_s_pa / (q * math.pi * alargamiento * e))
