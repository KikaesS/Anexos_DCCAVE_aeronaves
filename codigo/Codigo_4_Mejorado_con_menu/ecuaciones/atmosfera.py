"""Atmósfera ISA troposfera y estratosfera baja, 0 a 20 km."""
import math

G = 9.80665
R = 287.05287


def isa(h_m, delta_isa_k=0.0):
    """T=T0-L*h; p=p0*(T/T0)^(g/RL); rho=p/RT; a=sqrt(gamma*RT).

    delta_isa_k modifica temperatura y densidad a presión ISA constante.
    h es altitud geopotencial. No incluye humedad.
    """
    if not 0 <= h_m <= 20000:
        raise ValueError("ISA admite altitudes de 0 a 20000 m")
    t11 = 216.65
    p11 = 101325 * (t11 / 288.15) ** (G / (R * 0.0065))
    if h_m <= 11000:
        t = 288.15 - 0.0065 * h_m
        p = 101325 * (t / 288.15) ** (G / (R * 0.0065))
    else:
        t = t11
        p = p11 * math.exp(-G * (h_m - 11000) / (R * t11))
    t += delta_isa_k
    if t <= 0:
        raise ValueError("Temperatura absoluta no positiva")
    return {"T_k": t, "p_pa": p, "rho_kg_m3": p / (R * t), "a_m_s": math.sqrt(1.4 * R * t)}
