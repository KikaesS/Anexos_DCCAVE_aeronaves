"""Cálculo de las polares del 747-8I y volcado de resultados.

Ejecución desde 02_Codigo/:
    python -m aerodinamica_747.ejecutar_747

Salidas:
    aerodinamica_747/resultados_747_8i.json
    01_Memoria/figuras/8_dimensionado_inicial/polares_crucero_747_8i.svg
    01_Memoria/figuras/8_dimensionado_inicial/geometria_aerosandbox_747_8i.svg
"""

from __future__ import annotations

import dataclasses as dc
import json
from pathlib import Path
from typing import Any

import aerosandbox as asb
import numpy as onp

from . import figuras_747 as fig
from . import geometria_747 as geo
from . import polares_747 as pl

RUTA_JSON = Path(__file__).resolve().parent / "resultados_747_8i.json"

FL350 = 10668.0
RANGO_AJUSTE = (0.1, 0.6)

CASOS: dict[str, dict[str, Any]] = {
    "crucero_M0855_FL350": dict(mach=0.855, altitud=FL350, alphas=onp.arange(-4.5, 7.51, 0.5)),
    "crucero_M080_FL350": dict(mach=0.80, altitud=FL350, alphas=onp.arange(-4.5, 7.51, 0.5)),
    "baja_velocidad_M025_SL": dict(mach=0.25, altitud=0.0, alphas=onp.arange(-5.0, 8.01, 0.5)),
}

# Valores de contraste (no se calculan aquí).
CONTRASTE = {
    "ALAS_747_8I_calibrado": {"L_D_crucero": 18.25, "CD0_limpio": 0.0210, "e": 0.655,
                              "S_ref_m2": 602.83,
                              "fuente": "outputs/b747_8i_calibrado/design_database.json (ALAS 1.3.1)"},
    "747_100_CR2144_FC9": {"mach": 0.80, "altitud_ft": 40000, "CL": 0.654, "CD_lectura": 0.042,
                           "L_D": 15.6, "S_ref_m2": 511.0,
                           "fuente": "Heffley y Jewell, NASA CR-2144, tabla IX-3 (p. 229) y fig. IX-3 "
                                     "(p. 219); CD leído en escala logarítmica, ±5 %"},
    "747_crucero_Filippone": {"L_D": 17.7, "fuente": "Filippone, Advanced Topics in Aerodynamics "
                              "(aerodyn.org, citado en Wikipedia; original no verificado)"},
    "747_400_Martinez_Val": {"L_D_crucero": 15.5,
                             "fuente": "Martínez-Val et al., AIAA 2005-121, doi 10.2514/6.2005-121 "
                                       "(valor tomado de la tabla de Wikipedia; original no verificado)"},
}

LIMITACIONES = [
    "Sustentación por franjas con factor 3D global: no se calcula la distribución de carga en "
    "envergadura; la torsión solo redistribuye el Cl local.",
    "Resistencia inducida con envergadura efectiva y factor de Oswald de Nita y Scholz (sin "
    "corrección de fuselaje en AeroBuildup); la resistencia de perfil dependiente de CL procede de "
    "NeuralFoil y de la onda de Korn y Lock.",
    "Resistencia de onda empírica: Korn y Lock en el ala (κ_A = 0.95) y Sears-Haack escalado con "
    "Mach crítico de Raymer en el fuselaje. No hay cálculo de choques ni de bolsas supersónicas.",
    "Sin resistencia de interferencia (ala-fuselaje, góndola-pilón-ala), de excrecencias, de "
    "fugas ni de rugosidad; sin pilones ni carenado ala-fuselaje.",
    "Sin deflexión de la estela del ala en la cola: la polar se da con carga nula en el "
    "estabilizador y sin resistencia de compensación.",
    "Avión rígido; sin efectos aeroelásticos sobre la torsión.",
    "Perfiles sustitutos NASA SC(2); los BAC 463-474 del 747 no son públicos.",
]


def _lista(x: onp.ndarray) -> list[float]:
    return [float(v) for v in onp.asarray(x)]


def _resumen_caso(polar: pl.Polar, A_bruto: float, s_bruta: float, s_boeing: float) -> dict[str, Any]:
    aj_s = pl.ajustar_parabola(polar.CL, polar.CD, RANGO_AJUSTE, "simetrica", A_bruto)
    aj_d = pl.ajustar_parabola(polar.CL, polar.CD, RANGO_AJUSTE, "desplazada", A_bruto)
    met = pl.metricas_polar(polar)
    par = pl.metricas_parabolicas(aj_s)
    f = s_bruta / s_boeing
    A_boeing = A_bruto * f
    return {
        "mach": polar.mach,
        "altitud_m": polar.altitud,
        "reynolds_MAC": polar.reynolds_mac,
        "modo_cola": polar.modo_cola,
        "alpha_deg": _lista(polar.alpha),
        "CL": _lista(polar.CL),
        "CD": _lista(polar.CD),
        "CDi": _lista(polar.CDi),
        "CDp_componentes": {k: _lista(v) for k, v in polar.CDp.items()},
        "incidencia_ht_deg": _lista(polar.incidencia_ht),
        "metricas_polar": dc.asdict(met),
        "metricas_parabola_simetrica": par,
        "ajuste_simetrico": {
            "S_bruta": dc.asdict(aj_s),
            "S_boeing": {
                "CD0": aj_s.CD0 * f, "K": aj_s.K / f, "A": A_boeing,
                "oswald": pl.oswald(aj_s.K / f, A_boeing),
                "CL_LD_max": met.CL_LD_max * f, "CL_alcance": met.CL_alcance * f,
            },
        },
        "ajuste_desplazado": {
            "S_bruta": dc.asdict(aj_d),
            "S_boeing": {"CD_min": aj_d.CD_min * f, "CD0": aj_d.CD0 * f, "K": aj_d.K / f,
                         "CL_min": aj_d.CL_min * f, "oswald": pl.oswald(aj_d.K / f, A_boeing)},
        },
    }


def ejecutar(guardar_figuras: bool = True) -> dict[str, Any]:
    cfg = geo.Configuracion747()
    avion = geo.construir_avion(cfg)
    a = cfg.ala
    s_bruta = geo.superficie_bruta(a)
    s_boeing = cfg.s_ref_boeing
    A_bruto = a.envergadura**2 / s_bruta
    mac, y_mac, x_mac = geo.cuerda_media_aerodinamica(a)
    fl_in, fl_out = geo.flecha_cuarto_cuerda(a)
    sw = geo.superficies_mojadas(avion, cfg)

    resultados: dict[str, Any] = {
        "descripcion": "Polares del Boeing 747-8I con asb.AeroBuildup (AeroSandbox "
                       f"{asb.__version__}); coeficientes sobre S_bruta salvo indicación.",
        "geometria": {
            "envergadura_m": a.envergadura,
            "S_bruta_m2": s_bruta,
            "S_boeing_m2": s_boeing,
            "S_trapecio_basico_m2": geo.superficie_trapecio_boeing(a),
            "S_expuesta_m2": geo.superficie_expuesta(a),
            "A_bruto": A_bruto,
            "A_boeing": a.envergadura**2 / s_boeing,
            "MAC_m": mac, "y_MAC_m": y_mac, "x_BA_MAC_m": x_mac,
            "flecha_c4_interior_deg": fl_in, "flecha_c4_exterior_deg": fl_out,
            "S_ht_m2": float(avion.wings[1].area()),
            "S_vt_m2": float(avion.wings[2].area()),
            "xyz_cg_m": [float(v) for v in avion.xyz_ref],
            "espesor_perfiles": {x.airfoil.name: float(x.airfoil.max_thickness())
                                 for x in avion.wings[0].xsecs},
        },
        "superficie_mojada_m2": sw,
        "Swet_Sref": {"S_bruta": sw["Total"] / s_bruta, "S_boeing": sw["Total"] / s_boeing},
        "casos": {},
        "hipotesis": geo.HIPOTESIS,
        "limitaciones": LIMITACIONES,
        "contraste": CONTRASTE,
    }

    polares: dict[str, pl.Polar] = {}
    for nombre, c in CASOS.items():
        polar = pl.calcular_polar(c["mach"], c["altitud"], c["alphas"], cfg)
        polares[nombre] = polar
        resultados["casos"][nombre] = _resumen_caso(polar, A_bruto, s_bruta, s_boeing)

    crucero = polares["crucero_M0855_FL350"]
    met_cr = pl.metricas_polar(crucero)
    resultados["desglose_crucero"] = {
        "CL_alcance": pl.desglose_en_CL(crucero, met_cr.CL_alcance),
        "CL_LD_max": pl.desglose_en_CL(crucero, met_cr.CL_LD_max),
        "CL_0p5": pl.desglose_en_CL(crucero, 0.5),
    }
    baja = polares["baja_velocidad_M025_SL"]
    cla, a0 = pl.pendiente_sustentacion(baja)
    cla_cr, a0_cr = pl.pendiente_sustentacion(crucero, (-3.0, 3.0))
    resultados["sustentacion"] = {
        "CL_alpha_M025_rad": cla, "alpha_CL0_M025_deg": a0,
        "CL_alpha_M0855_rad": cla_cr, "alpha_CL0_M0855_deg": a0_cr,
    }
    resultados["vlm_M025"] = pl.contraste_vlm(cfg)

    # Estimación estadística de Raymer: A/(Swet/Sref) = b²/Swet no depende de Sref.
    resultados["raymer"] = {
        "K_LD": 15.5,
        "A_sobre_Swet_Sref": a.envergadura**2 / sw["Total"],
        "LD_max": pl.ld_max_raymer(A_bruto, sw["Total"] / s_bruta),
    }

    # Sensibilidades en crucero.
    sens: dict[str, Any] = {}
    cfg_nf = dc.replace(cfg, ala=dc.replace(a, modelo_onda="neuralfoil"))
    p_nf = pl.calcular_polar(0.855, FL350, CASOS["crucero_M0855_FL350"]["alphas"], cfg_nf)
    sens["onda_neuralfoil_nativa"] = _metricas_seguras(p_nf)
    cfg_nf0 = dc.replace(cfg, ala=dc.replace(a, modelo_onda="neuralfoil", calado_deg=0.0))
    p_nf0 = pl.calcular_polar(0.855, FL350, onp.arange(-10.0, 2.01, 0.5), cfg_nf0)
    sens["onda_neuralfoil_nativa_calado_0"] = _metricas_seguras(p_nf0)
    cfg_tw = dc.replace(cfg, ala=dc.replace(a, torsion_raiz_deg=0.0, torsion_quiebro_deg=0.0,
                                            torsion_punta_deg=0.0, calado_deg=a.calado_deg + 1.5))
    p_tw = pl.calcular_polar(0.855, FL350, CASOS["crucero_M0855_FL350"]["alphas"], cfg_tw)
    sens["sin_torsion"] = _metricas_seguras(p_tw)
    p_sc = pl.calcular_polar(0.855, FL350, CASOS["crucero_M0855_FL350"]["alphas"], cfg,
                             corregir_cubierta=False)
    sens["sin_descuento_ala_cubierta"] = _metricas_seguras(p_sc)
    resultados["sensibilidad_crucero"] = sens

    if guardar_figuras:
        entradas = []
        for nombre, etiqueta in (("crucero_M0855_FL350", "$M$ = 0.855"), ("crucero_M080_FL350", "$M$ = 0.80")):
            p = polares[nombre]
            entradas.append((p, pl.ajustar_parabola(p.CL, p.CD, RANGO_AJUSTE, "simetrica", A_bruto),
                             pl.metricas_polar(p), etiqueta))
        r1 = fig.figura_polares(entradas)
        r2 = fig.figura_geometria(avion)
        resultados["figuras"] = [str(r1), str(r2)]

    RUTA_JSON.write_text(json.dumps(resultados, indent=2, ensure_ascii=False, default=float),
                         encoding="utf-8")
    return resultados


def _metricas_seguras(polar: pl.Polar) -> dict[str, Any]:
    try:
        return dc.asdict(pl.metricas_polar(polar))
    except ValueError as exc:
        ld = polar.L_D
        i = int(onp.nanargmax(onp.where(polar.CL > 0.02, ld, -onp.inf)))
        return {"LD_max": float(ld[i]), "CL_LD_max": float(polar.CL[i]), "aviso": str(exc)}


if __name__ == "__main__":
    r = ejecutar()
    cr = r["casos"]["crucero_M0855_FL350"]
    print(json.dumps({"metricas": cr["metricas_polar"], "ajuste": cr["ajuste_simetrico"],
                      "Swet": r["superficie_mojada_m2"], "Swet_Sref": r["Swet_Sref"],
                      "raymer": r["raymer"], "sens": r["sensibilidad_crucero"]},
                     indent=1, ensure_ascii=False, default=float))
