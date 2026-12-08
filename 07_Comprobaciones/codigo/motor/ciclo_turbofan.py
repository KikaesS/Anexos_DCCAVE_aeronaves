"""Ciclo de diseño del turbofán de flujos separados de ALAS v1.5.0 y su calibración.

Reproduce `alas-prop/src/cycle.rs` (código fuente de ALAS v1.4.0, en
`Herramientas_externas/ALAS/codigo_fuente_v1.4.0`): toma, fan en paralelo con el
núcleo, compresores de baja y alta, cámara, turbinas de alta y baja y toberas
convergentes con bloqueo. Los rendimientos y las propiedades del gas son los del
bloque `propulsion_cycle`.

La calibración ajusta la relación de compresión del fan (FPR) y la temperatura
de entrada a turbina (TIT) para que el ciclo reproduzca dos datos del motor:

- empuje específico estático en despegue, F_TO / gasto de aire (ficha de GE);
- consumo específico en crucero (memoria, cap. 8).

En ALAS v1.5.0 el bloque `propulsion_cycle` solo alimenta la vista previa y el
resumen del ciclo; FPR y TIT del bloque del motor sí entran en el motor de misión.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

G0 = 9.80665
R_AIRE = 287.05287
LBF_N = 4.4482216152605
LB_KG = 0.45359237


@dataclass(frozen=True)
class Gas:
    """Rendimientos, pérdidas y propiedades del bloque `propulsion_cycle`."""

    inlet_pressure_recovery: float = 0.98
    lpc_pressure_ratio_split: float = 1.2
    lpc_polytropic_efficiency: float = 0.91
    hpc_polytropic_efficiency: float = 0.93
    fan_polytropic_efficiency: float = 0.93
    combustor_pressure_ratio: float = 0.95
    combustor_efficiency: float = 0.99
    hpt_polytropic_efficiency: float = 0.95
    lpt_polytropic_efficiency: float = 0.95
    turbine_mechanical_efficiency: float = 0.99
    core_nozzle_pressure_ratio: float = 0.99
    fan_nozzle_pressure_ratio: float = 0.99
    core_nozzle_efficiency: float = 0.95
    fan_nozzle_efficiency: float = 0.95
    fuel_heating_value_kj_kg: float = 42800.0
    cp_cold_j_kgk: float = 1004.5
    gamma_cold: float = 1.4
    cp_hot_j_kgk: float = 1156.9
    gamma_hot: float = 1.33


@dataclass(frozen=True)
class Punto:
    """Condición de vuelo y parámetros de ciclo de una evaluación."""

    mach: float
    altitud_m: float
    bpr: float
    opr: float
    fpr: float
    tit_k: float


@dataclass(frozen=True)
class Resultado:
    """Salida del ciclo por unidad de gasto total."""

    empuje_especifico_m_s: float
    tsfc_mg_ns: float
    dosado: float
    tt3_k: float
    tt45_k: float
    tt5_k: float
    v9_m_s: float
    v19_m_s: float

    @property
    def tsfc_h(self) -> float:
        """Consumo específico en kg/(kgf·h), es decir, h⁻¹."""
        return self.tsfc_mg_ns * 1.0e-6 * G0 * 3600.0


def isa(altitud_m: float) -> tuple[float, float]:
    """Temperatura (K) y presión (Pa) ISA hasta 20 km (ICAO Doc 7488)."""
    if altitud_m <= 11000.0:
        t = 288.15 - 0.0065 * altitud_m
        return t, 101325.0 * (t / 288.15) ** (G0 / (R_AIRE * 0.0065))
    t11, p11 = isa(11000.0)
    return t11, p11 * math.exp(-G0 * (altitud_m - 11000.0) / (R_AIRE * t11))


def _tobera(tt: float, pt: float, p0: float, g: float, cp: float, eta: float):
    r = cp * (g - 1.0) / g
    p_crit = pt * (2.0 / (g + 1.0)) ** (g / (g - 1.0))
    bloqueada = p_crit >= p0
    p9 = p_crit if bloqueada else p0
    t9 = tt - eta * (tt - tt * (p9 / pt) ** ((g - 1.0) / g))
    v9 = math.sqrt(g * r * t9) if bloqueada else math.sqrt(max(2.0 * cp * (tt - t9), 0.0))
    # Mismas protecciones que ALAS frente a divisiones por cero.
    v9_eq = v9 + (p9 - p0) / max(p9 / max(r * t9, 1e-9) * v9, 1e-9)
    return v9, v9_eq


def ciclo(p: Punto, gas: Gas = Gas()) -> Resultado:
    """Evalúa el ciclo de ALAS en un punto; lanza ValueError si no tiene solución."""
    gc, cpc, gh, cph = gas.gamma_cold, gas.cp_cold_j_kgk, gas.gamma_hot, gas.cp_hot_j_kgk
    t0, p0 = isa(p.altitud_m)
    v0 = p.mach * math.sqrt(gc * R_AIRE * t0)
    tt2 = t0 * (1.0 + 0.5 * (gc - 1.0) * p.mach**2)
    pt2 = p0 * (tt2 / t0) ** (gc / (gc - 1.0)) * gas.inlet_pressure_recovery
    k = (gc - 1.0) / gc

    tt13 = tt2 * p.fpr ** (k / gas.fan_polytropic_efficiency)
    pt13 = pt2 * p.fpr * gas.fan_nozzle_pressure_ratio
    pi_lpc = gas.lpc_pressure_ratio_split
    pi_hpc = max(p.opr / pi_lpc, 1.0)
    tt25 = tt2 * pi_lpc ** (k / gas.lpc_polytropic_efficiency)
    tt3 = tt25 * pi_hpc ** (k / gas.hpc_polytropic_efficiency)
    pt3 = pt2 * pi_lpc * pi_hpc
    if p.tit_k <= tt3:
        raise ValueError("TIT por debajo de la temperatura de salida del compresor")

    pt4 = pt3 * gas.combustor_pressure_ratio
    f = (cph * p.tit_k - cpc * tt3) / (
        gas.combustor_efficiency * gas.fuel_heating_value_kj_kg * 1000.0 - cph * p.tit_k
    )
    eta_m = gas.turbine_mechanical_efficiency
    tt45 = p.tit_k - cpc * (tt3 - tt25) / ((1.0 + f) * cph * eta_m)
    pt45 = pt4 * (tt45 / p.tit_k) ** (gh / ((gh - 1.0) * gas.hpt_polytropic_efficiency))
    trabajo_lp = cpc * (tt25 - tt2) + p.bpr * cpc * (tt13 - tt2)
    tt5 = tt45 - trabajo_lp / ((1.0 + f) * cph * eta_m)
    if tt5 <= 0.0:
        raise ValueError("La turbina de baja no puede mover el fan")
    pt5 = pt45 * (tt5 / tt45) ** (gh / ((gh - 1.0) * gas.lpt_polytropic_efficiency))

    pt6 = pt5 * gas.core_nozzle_pressure_ratio
    if pt6 <= p0:
        # ALAS no lo detecta: da velocidad nula y suma un empuje de presión ficticio.
        raise ValueError("La tobera del núcleo no expande (presión total por debajo de la ambiente)")
    v9, v9_eq = _tobera(tt5, pt6, p0, gh, cph, gas.core_nozzle_efficiency)
    v19, v19_eq = _tobera(tt13, pt13, p0, gc, cpc, gas.fan_nozzle_efficiency)
    f_nucleo = (1.0 + f) * (v9_eq - v0) + p.bpr * (v19_eq - v0)
    if f_nucleo <= 0.0:
        raise ValueError("Empuje neto no positivo")
    return Resultado(
        empuje_especifico_m_s=f_nucleo / (1.0 + p.bpr),
        tsfc_mg_ns=f / f_nucleo * 1.0e6,
        dosado=f,
        tt3_k=tt3,
        tt45_k=tt45,
        tt5_k=tt5,
        v9_m_s=v9,
        v19_m_s=v19,
    )


@dataclass(frozen=True)
class DatosMotor:
    """Datos publicados del motor y condición de crucero de la calibración."""

    empuje_despegue_n: float
    gasto_despegue_kg_s: float
    bpr_despegue: float
    opr_despegue: float
    bpr_crucero: float
    opr_crucero: float
    tsfc_crucero_h: float
    mach_crucero: float
    altitud_crucero_m: float


# GEnx-2B67. Ficha de GE (GEnx Datasheet, 2022): 66 500 lbf, BPR 8.0/7.4, OPR
# 44.7/52.4 (despegue/fin de ascenso), 2297 lb/s. EASA TCDS IM.E.102, pág. 9:
# 299.8 kN. Memoria, cap. 8: consumo de crucero 0.5 h⁻¹ a M 0.85 y FL350.
GENX_2B67 = DatosMotor(
    empuje_despegue_n=299.8e3,
    gasto_despegue_kg_s=2297.0 * LB_KG,
    bpr_despegue=8.0,
    opr_despegue=44.7,
    bpr_crucero=7.4,
    opr_crucero=52.4,
    tsfc_crucero_h=0.5,
    mach_crucero=0.85,
    altitud_crucero_m=10668.0,
)


def puntos(d: DatosMotor, fpr: float, tit_k: float) -> tuple[Punto, Punto]:
    """Punto estático de despegue y punto de crucero con un mismo FPR y TIT."""
    despegue = Punto(0.0, 0.0, d.bpr_despegue, d.opr_despegue, fpr, tit_k)
    crucero = Punto(d.mach_crucero, d.altitud_crucero_m, d.bpr_crucero, d.opr_crucero, fpr, tit_k)
    return despegue, crucero


#: Paso en FPR de la derivada centrada; el Excel usa el mismo.
PASO_FPR = 1.0e-3


def residuos(d: DatosMotor, fpr: float, tit_k: float, gas: Gas = Gas()) -> tuple[float, float]:
    """Condiciones de la calibración en el punto estático de despegue.

    1. Empuje específico igual al de los datos: F_TO / gasto.
    2. FPR de empuje específico máximo (consumo mínimo) para esa TIT:
       derivada adimensional (FPR/Fs)·dFs/dFPR nula.
    """
    despegue, _ = puntos(d, fpr, tit_k)
    objetivo = d.empuje_despegue_n / d.gasto_despegue_kg_s
    fs = ciclo(despegue, gas).empuje_especifico_m_s
    mas = ciclo(replace(despegue, fpr=fpr + PASO_FPR), gas).empuje_especifico_m_s
    menos = ciclo(replace(despegue, fpr=fpr - PASO_FPR), gas).empuje_especifico_m_s
    return fs / objetivo - 1.0, (mas - menos) / (2.0 * PASO_FPR) * fpr / fs


def calibrar(
    d: DatosMotor,
    gas: Gas = Gas(),
    fpr: float = 1.6,
    tit_k: float = 1600.0,
    tolerancia: float = 1.0e-9,
    iteraciones: int = 60,
) -> tuple[float, float]:
    """Newton-Raphson amortiguado con jacobiano por diferencias finitas sobre (FPR, TIT)."""
    for _ in range(iteraciones):
        r = residuos(d, fpr, tit_k, gas)
        if max(abs(r[0]), abs(r[1])) < tolerancia:
            return fpr, tit_k
        h_f, h_t = 1.0e-5, 1.0e-2
        rf = residuos(d, fpr + h_f, tit_k, gas)
        rt = residuos(d, fpr, tit_k + h_t, gas)
        a, b = (rf[0] - r[0]) / h_f, (rt[0] - r[0]) / h_t
        c, e = (rf[1] - r[1]) / h_f, (rt[1] - r[1]) / h_t
        det = a * e - b * c
        d_fpr = -(e * r[0] - b * r[1]) / det
        d_tit = -(a * r[1] - c * r[0]) / det
        # Amortiguación: pasos acotados para no salir de la zona con solución.
        escala = min(1.0, 0.05 / max(abs(d_fpr), 1e-12), 50.0 / max(abs(d_tit), 1e-12))
        fpr += escala * d_fpr
        tit_k += escala * d_tit
    raise RuntimeError("La calibración no converge")


@dataclass(frozen=True)
class Calibracion:
    """Resultado de la calibración y comprobaciones."""

    fpr: float
    tit_k: float
    despegue: Resultado
    crucero: Resultado
    gasto_kg_s: float
    anclaje_alas_kg_s: float
    crucero_alas: Resultado


def calibracion_completa(d: DatosMotor, gas: Gas = Gas()) -> Calibracion:
    """Calibra y evalúa los puntos de control.

    `anclaje_alas_kg_s` es el gasto que ALAS deduce de su propio anclaje estático,
    que usa la derivación de ciclo (`bypass_ratio`) y la OPR de despegue, y
    `crucero_alas` el punto de diseño de su vista previa (M y altitud de crucero
    con esa misma derivación y OPR).
    """
    fpr, tit_k = calibrar(d, gas)
    despegue, crucero = puntos(d, fpr, tit_k)
    rd, rc = ciclo(despegue, gas), ciclo(crucero, gas)
    estatico_alas = Punto(0.0, 0.0, d.bpr_crucero, d.opr_despegue, fpr, tit_k)
    crucero_alas = Punto(d.mach_crucero, d.altitud_crucero_m, d.bpr_crucero, d.opr_despegue, fpr, tit_k)
    return Calibracion(
        fpr=fpr,
        tit_k=tit_k,
        despegue=rd,
        crucero=rc,
        gasto_kg_s=d.empuje_despegue_n / rd.empuje_especifico_m_s,
        anclaje_alas_kg_s=d.empuje_despegue_n / ciclo(estatico_alas, gas).empuje_especifico_m_s,
        crucero_alas=ciclo(crucero_alas, gas),
    )


def con_gas(gas: Gas, **cambios: float) -> Gas:
    """Copia de los rendimientos con algunos valores cambiados."""
    return replace(gas, **cambios)


if __name__ == "__main__":
    c = calibracion_completa(GENX_2B67)
    print(f"FPR = {c.fpr:.4f}  TIT = {c.tit_k:.1f} K")
    rd, rc = c.despegue, c.crucero
    print(f"Despegue: Fs = {rd.empuje_especifico_m_s:.2f} m/s, gasto = {c.gasto_kg_s:.1f} kg/s, "
          f"T3 = {rd.tt3_k:.1f} K, T45 = {rd.tt45_k:.1f} K, V19/V9 = {rd.v19_m_s / rd.v9_m_s:.3f}, "
          f"TSFC = {rd.tsfc_h:.4f} h-1")
    print(f"Crucero (BPR 7.4, OPR 52.4): TSFC = {rc.tsfc_h:.4f} h-1, T45 = {rc.tt45_k:.1f} K")
    print(f"ALAS: anclaje {c.anclaje_alas_kg_s:.1f} kg/s, TSFC de la vista previa "
          f"{c.crucero_alas.tsfc_h:.4f} h-1")
