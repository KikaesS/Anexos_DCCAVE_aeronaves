"""Dimensionado de pesos de primer orden y refinado según Raymer (6.ª ed.).

Referencias:
    Raymer, D. P., Aircraft Design: A Conceptual Approach, 6.ª ed., AIAA, 2018.
    Ec. (3.4) y tabla 3.1: fracción de peso en vacío estadística.
    Ec. (3.6), (3.8) y (3.13): Breguet, autonomía y fracción de combustible.
    Ec. (6.4), tabla 6.1 y apartado 6.3.6: dimensionado refinado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from scipy.optimize import brentq

from atmosfera import FT, LB

KGM2_A_LBFT2 = FT**2 / LB  # 1 kg/m² en lb/ft² (0.2048)


# Fracción de peso en vacío ---------------------------------------------------

def we_w0_estadistica(w0_kg: float, a: float = 0.97, c: float = -0.06, kvs: float = 1.0) -> float:
    """Fracción We/W0 = A W0^C Kvs con W0 en kg (Raymer, tabla 3.1, jet transport)."""
    return a * w0_kg**c * kvs


@dataclass(frozen=True)
class CoefRefinados:
    """Coeficientes de la tabla 6.1 de Raymer (unidades fps)."""

    a: float = 0.32
    b: float = 0.66
    c1: float = -0.13
    c2: float = 0.30
    c3: float = 0.06
    c4: float = -0.05
    c5: float = 0.05


JET_TRANSPORT = CoefRefinados()


def we_w0_refinada(w0_kg: float, alargamiento: float, t_w: float, w_s_kgm2: float,
                   mach_max: float, coef: CoefRefinados = JET_TRANSPORT,
                   kvs: float = 1.0) -> float:
    """Fracción We/W0 de la tabla 6.1 de Raymer.

    We/W0 = [a + b W0^C1 A^C2 (T/W)^C3 (W/S)^C4 Mmax^C5] Kvs, con W0 en lb y
    W/S en lb/ft².
    """
    w0_lb = w0_kg / LB
    w_s_lbft2 = w_s_kgm2 * KGM2_A_LBFT2
    return (coef.a + coef.b * w0_lb**coef.c1 * alargamiento**coef.c2 * t_w**coef.c3
            * w_s_lbft2**coef.c4 * mach_max**coef.c5) * kvs


# Fracciones de los segmentos -------------------------------------------------

def fraccion_crucero(alcance_m: float, sfc_1_h: float, velocidad: float, l_d: float) -> float:
    """Fracción de Breguet W_i/W_i-1 = exp(-R c / (V L/D)), ec. (3.6).

    sfc_1_h es el consumo específico en forma de peso (1/h).
    """
    return math.exp(-alcance_m * (sfc_1_h / 3600.0) / (velocidad * l_d))


def fraccion_espera(tiempo_s: float, sfc_1_h: float, l_d: float) -> float:
    """Fracción de autonomía W_i/W_i-1 = exp(-E c / (L/D)), ec. (3.8)."""
    return math.exp(-tiempo_s * (sfc_1_h / 3600.0) / l_d)


def fraccion_aceleracion_ascenso(mach: float) -> float:
    """Ascenso y aceleración desde M = 0.1 hasta mach, subsónico (Raymer, ec. 6.9)."""
    return 1.0065 - 0.0325 * mach


def fraccion_tiempo_empuje(sfc_1_h: float, t_w: float, tiempo_s: float) -> float:
    """Segmento definido por un tiempo a un empuje dado: 1 - c (T/W) d (Raymer, ec. 6.16)."""
    return 1.0 - (sfc_1_h / 3600.0) * t_w * tiempo_s


@dataclass
class Segmento:
    """Segmento de misión con su fracción de peso."""

    nombre: str
    fraccion: float
    nota: str = ""


@dataclass
class Mision:
    """Misión descompuesta en segmentos (Raymer, apartado 3.4)."""

    segmentos: list[Segmento] = field(default_factory=list)
    # 5 % por consumo superior al nominal y 1 % no utilizable, ec. (3.13) y (6.7)
    factor_reserva: float = 1.06

    @property
    def fraccion_final(self) -> float:
        """Producto de las fracciones de peso, W_x/W0."""
        return math.prod(s.fraccion for s in self.segmentos)

    @property
    def wf_w0(self) -> float:
        """Fracción de combustible Wf/W0 = k (1 - W_x/W0), ec. (3.13)."""
        return self.factor_reserva * (1.0 - self.fraccion_final)

    def masas_acumuladas(self) -> list[float]:
        """Fracción W_i/W0 al final de cada segmento."""
        acum, salida = 1.0, []
        for s in self.segmentos:
            acum *= s.fraccion
            salida.append(acum)
        return salida


# Cierre de la ecuación de pesos ----------------------------------------------

@dataclass(frozen=True)
class ResultadoW0:
    """Solución de la ecuación de pesos."""

    w0: float
    we_w0: float
    wf_w0: float
    masa_fija: float
    incremento_we: float

    @property
    def we(self) -> float:
        """Peso en vacío, incluido el incremento de misión (kg)."""
        return self.we_w0 * self.w0 + self.incremento_we

    @property
    def wf(self) -> float:
        """Combustible total (kg)."""
        return self.wf_w0 * self.w0


def resolver_w0(masa_fija: float, wf_w0: float | Callable[[float], float],
                we_w0: Callable[[float], float], incremento_we: float = 0.0,
                intervalo: tuple[float, float] = (1.0e4, 2.0e6)) -> ResultadoW0:
    """Resuelve W0 = (Wcrew + Wpayload + ΔWe) / (1 - Wf/W0 - We/W0), ec. (3.4).

    incremento_we es la masa de equipos de misión que se suma al peso en vacío
    estadístico. wf_w0 puede depender de W0 (dimensionado refinado).
    """
    frac_f = wf_w0 if callable(wf_w0) else (lambda _w, v=wf_w0: v)

    def residuo(w0: float) -> float:
        return w0 * (1.0 - frac_f(w0) - we_w0(w0)) - masa_fija - incremento_we

    w0 = brentq(residuo, *intervalo, xtol=1e-3)
    return ResultadoW0(w0=w0, we_w0=we_w0(w0), wf_w0=frac_f(w0),
                       masa_fija=masa_fija, incremento_we=incremento_we)


def iteraciones_punto_fijo(masa_fija: float, wf_w0: float, we_w0: Callable[[float], float],
                           incremento_we: float, w0_inicial: float, n: int = 12) -> list[tuple[float, float]]:
    """Historia de la iteración directa (W0 supuesto, W0 calculado) del Tema 1."""
    historia, w0 = [], w0_inicial
    for _ in range(n):
        w0_calc = (masa_fija + incremento_we) / (1.0 - wf_w0 - we_w0(w0))
        historia.append((w0, w0_calc))
        w0 = w0_calc
    return historia
