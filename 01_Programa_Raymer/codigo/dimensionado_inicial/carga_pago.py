"""Diagramas carga de pago-alcance y carga de pago-autonomía de la aeronave del capítulo 8.

Emplea el modelo del Initial Sizing Method (fracciones de la tab:fracciones-ref, polar
de Raymer y Breguet) y los datos de resultados/capitulo8_md1. Incluye la sensibilidad a la
resistencia del combustible de la ruta de ALAS (capítulo 13) y las distancias de campo de Loftin.

Uso, desde la raíz del proyecto: python 01_Programa_Raymer/codigo/dimensionado_inicial/carga_pago.py
Escribe 01_Memoria/figuras/8_dimensionado_inicial/carga_pago.svg y muestra las cifras.
"""
from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

RAIZ = _RP("")
RESULTADOS = RAIZ / "01_Programa_Raymer/Codigo_4_Mejorado_con_menu/resultados/capitulo8_md1/resultados.json"
RESULTADOS_MD2 = RAIZ / "01_Programa_Raymer/Codigo_4_Mejorado_con_menu/resultados/capitulo9/resultados.json"

G = 9.80665
NMI_M = 1852.0
MZFW_REL_747 = 295_288.0 / 447_695.0     # ACAP del 747-8I, sección 2.1
F_DESPEGUE, F_ASCENSO, F_DESCENSO, F_ATERRIZAJE = 0.970, 0.9789, 0.990, 0.995
F_ASCENSO_MD2 = 0.985                    # tab:segmentos-md2
TOLERANCIA = 1.06                        # reservas y combustible atrapado (eq:wf-po)
C_CRUCERO, C_ESPERA = 0.5 / 3600, 0.4 / 3600   # 1/s
Q_CRUCERO = 0.7 * 23_842 * 0.85**2       # Pa, FL350
ALTERNATIVO_NMI = 33.0


@dataclass(frozen=True)
class Avion:
    mtow: float
    oew: float           # con equipos de misión y tripulación
    pago_md1: float      # sin la tripulación
    superficie: float
    cd0: float
    k: float
    ld_max: float
    velocidad: float
    capacidad: float     # kg

    @property
    def mzfw(self) -> float:
        """Hipótesis: la relación MZFW/MTOW del 747-8I."""
        return MZFW_REL_747 * self.mtow

    @property
    def pago_max(self) -> float:
        return self.mzfw - self.oew


def leer(ruta: Path = RESULTADOS) -> Avion:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    r = datos["initial_calibrado"]
    return Avion(r["m0_kg"], r["OEW_kg"], r["payload_kg"], r["S_m2"], r["cd0"], r["k"],
                 r["ld_max"], r["velocidad_crucero_m_s"], r["capacidad_combustible_kg"])


def combustible(a: Avion, pago: float) -> float:
    """Combustible al despegue con la MTOW, limitado por la capacidad (kg)."""
    return min(a.mtow - a.oew - pago, a.capacidad)


def alcance_nmi(a: Avion, pago: float) -> float:
    """Distancia de ruta con las reservas de RP-06 (nmi)."""
    wf = combustible(a, pago)
    w0 = a.oew + pago + wf
    espera = math.exp(-1800 * C_ESPERA / a.ld_max)
    crucero = (1 - wf / w0 / TOLERANCIA) / (
        F_DESPEGUE * F_ASCENSO * F_DESCENSO * F_ATERRIZAJE * espera)
    media = w0 * F_DESPEGUE * F_ASCENSO * (1 + crucero) / 2
    cl = media * G / a.superficie / Q_CRUCERO
    ld = cl / (a.cd0 + a.k * cl**2)
    total = a.velocidad * ld / C_CRUCERO * math.log(1 / crucero) / NMI_M
    return (total - ALTERNATIVO_NMI) / 1.1


def gasto_mision_kg_h(ruta: Path = RESULTADOS_MD2) -> float:
    """Gasto añadido por la potencia y la refrigeración de misión (kg/h), del capítulo 8."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return datos["md2"]["extraccion_nominal"]["gasto_total_kg_h"]


def autonomia_h(a: Avion, pago: float, extraccion_kg_h: float = 0.0) -> float:
    """Órbita sin reabastecer, con Breguet y 30 min de reserva al final (h)."""
    seca = a.oew + pago
    w_ini = (seca + combustible(a, pago)) * F_DESPEGUE * F_ASCENSO_MD2
    k, m = C_ESPERA * 3600 / a.ld_max, extraccion_kg_h
    w_fin = (seca + m / k) * math.exp(0.5 * k) - m / k
    return math.log((k * w_ini + m) / (k * w_fin + m)) / k


def despegue_con_resistencia(f: float, zfw: float = 204_712.0, reservas: float = 13_787.0,
                             despegue: float = 322_012.0) -> float:
    """Masa de despegue de la ruta de ALAS con la resistencia multiplicada por f (kg).

    Breguet: el exponente del viaje y las reservas crecen en proporción a la resistencia.
    """
    return (zfw + reservas * f) * (despegue / (zfw + reservas)) ** f


def factor_admisible(mtow: float = 337_300.0) -> float:
    """Factor de resistencia con el que la ruta de ALAS agota la MTOW."""
    bajo, alto = 1.0, 2.0
    for _ in range(60):
        f = (bajo + alto) / 2
        bajo, alto = (f, alto) if despegue_con_resistencia(f) < mtow else (bajo, f)
    return bajo


def densidad_relativa(altitud_m: float, delta_t: float = 15.0) -> float:
    """Relación de densidad ISA + delta_t en la troposfera."""
    t_isa = 288.15 - 0.0065 * altitud_m
    return (t_isa / 288.15) ** 5.25588 * 288.15 / (t_isa + delta_t)


def campo_despegue(ws: float, tw: float, sigma: float, cl: float) -> float:
    return 2.34 * ws / (sigma * cl * tw)


def campo_aterrizaje(ws_ml: float, sigma: float, cl: float) -> float:
    return ws_ml / (0.107 * sigma * cl)


def figura(a: Avion, salida: Path) -> None:
    sys.path.insert(0, str(RAIZ / "00_Comun/codigo/figuras"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from estilo import ANCHO_TEXTO_IN, GRIS, VERDE, VERDE_OSCURO, VERDE_TINTE, aplicar_estilo

    aplicar_estilo()
    pagos = np.linspace(a.pago_max, 0.0, 80)
    fig, ejes = plt.subplots(1, 2, figsize=(ANCHO_TEXTO_IN, 2.9), layout="constrained")
    curvas = [([alcance_nmi(a, p) for p in pagos], "Alcance, $R$ (nmi)",
               alcance_nmi(a, a.pago_md1), "MD-1", 10_000),
              ([autonomia_h(a, p, gasto_mision_kg_h()) for p in pagos], "Autonomía en órbita, $E$ (h)",
               autonomia_h(a, a.pago_md1, gasto_mision_kg_h()), "MD-2", 28)]
    for ax, (x, rotulo, x_md, etiqueta, x_max), titulo in zip(ejes, curvas, "ab"):
        ax.fill([0, *x, 0], [a.pago_max / 1e3, *(pagos / 1e3), 0], color=VERDE_TINTE, lw=0)
        ax.plot([0, *x], [a.pago_max / 1e3, *(pagos / 1e3)], color=VERDE_OSCURO, lw=1.4,
                label="Con potencia de misión")
        ax.plot(x_md, a.pago_md1 / 1e3, "o", color=VERDE, mec=VERDE_OSCURO, ms=6, zorder=5)
        ax.annotate(etiqueta, (x_md, a.pago_md1 / 1e3), xytext=(-8, -4),
                    textcoords="offset points", ha="right", va="top")
        ax.set(xlabel=rotulo, ylabel="Carga de pago (t)", ylim=(0, 42), xlim=(0, x_max))
        ax.set_title(f"({titulo})")
        ax.grid(True)
        ax.set_axisbelow(True)
        for lado in ("top", "right"):
            ax.spines[lado].set_visible(False)
    ejes[1].plot([autonomia_h(a, p) for p in pagos], pagos / 1e3, "--", color=GRIS, lw=1.2,
                 label="Sin potencia de misión")
    ejes[1].axvline(12, color="black", lw=0.8, ls=":")
    ejes[1].annotate("RP-07", (12, 2), xytext=(-4, 0), textcoords="offset points", ha="right")
    ejes[1].legend(loc="upper right")
    fig.savefig(salida)
    plt.close(fig)


def main() -> None:
    a = leer()
    figura(a, RAIZ / "01_Memoria/figuras/8_dimensionado_inicial/carga_pago.svg")
    print(f"MZFW {a.mzfw:.0f} kg, carga máxima {a.pago_max:.0f} kg")
    for p in (a.pago_max, a.pago_md1, 0.0):
        print(f"pago {p:8.0f}  comb {combustible(a, p):8.0f}  R {alcance_nmi(a, p):7.0f} nmi  "
              f"E {autonomia_h(a, p):5.2f} / {autonomia_h(a, p, gasto_mision_kg_h()):5.2f} h")
    for f in (1.0, 1.05, 1.10, 1.28, 1.56):
        print(f"resistencia x{f}: despegue {despegue_con_resistencia(f):.0f} kg")
    print(f"factor admisible {factor_admisible():.3f}")
    ws, tw = 674.3, 0.362
    for h in (0.0, 2000.0):
        s = densidad_relativa(h)
        print(f"{h:.0f} m: sigma {s:.4f}  despegue {campo_despegue(ws, tw, s, 2.23):.0f} m  "
              f"aterrizaje {campo_aterrizaje(0.7 * ws, s, 2.66):.0f} / "
              f"{campo_aterrizaje(0.7 * ws, s, 2.13):.0f} m")
    s0 = densidad_relativa(0.0)
    print(f"CL mínimos: despegue {2.34 * ws / (s0 * 2900 * tw):.2f}, "
          f"aterrizaje {0.7 * ws / (0.107 * s0 * 2200):.2f}")


if __name__ == "__main__":
    main()
