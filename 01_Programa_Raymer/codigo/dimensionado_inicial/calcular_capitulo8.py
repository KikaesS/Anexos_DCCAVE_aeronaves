"""Cálculo completo del capítulo 8 (dimensionamiento inicial).

Orden de cálculo, igual que el de la memoria:
    8.1 Primer orden estadístico (Raymer, cap. 3).
    8.2 Parámetros del avión base 747-8I (Aerosandbox, ALAS y ACAP).
    8.3 Restricciones de actuaciones (Scholz/Loftin y Raymer, cap. 5).
    8.4 Matching chart y punto de diseño.
    8.5 Empuje requerido y motor.
    8.6 Refinamiento de la MTOW (Raymer, cap. 6).

Ejecución desde la raíz del proyecto:
    python 01_Programa_Raymer/codigo/dimensionado_inicial/calcular_capitulo8.py
Escribe resultados_capitulo8.json junto a este archivo.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import csv
import json
import math
from dataclasses import asdict
from pathlib import Path

import numpy as np

import aerodinamica as aero
import pesos
import restricciones as rest
from atmosfera import FT, G0, NM, isa, presion_dinamica

AQUI = Path(__file__).resolve().parent
RAIZ = _RP("")
ENTRADAS = json.loads((AQUI / "entradas.json").read_text(encoding="utf-8"))
AERO_747 = RAIZ / "Code" / "aerodinamica_747" / "resultados_747_8i.json"
MOTORES = RAIZ / "Code" / "motores" / "motores_candidatos.csv"

CFE_TRANSPORTE = 0.0026  # Raymer, tabla 12.3: coeficiente de fricción equivalente, transporte civil
MASA_RELATIVA_ATERRIZAJE = 0.70  # m_ML/m_MTO del 747-8I (312.1/447.7)


# Utilidades ------------------------------------------------------------------

def leer_aero_747() -> dict:
    """Polares del 747-8I calculadas con Aerosandbox (03_Simulaciones_ALAS/codigo/aerodinamica_747)."""
    return ENTRADAS["aerosandbox_747"]


def masa_fija(m: dict) -> float:
    """Tripulación más carga de pago (kg)."""
    return m["tripulacion_kg"] + m["pasajeros_kg"] + m["equipaje_kg"] + m["material_kg"]


def alcance_equivalente_nm(md: dict) -> float:
    """Distancia de crucero con el 10 % del tiempo y el alternativo, como en el capítulo 4."""
    return md["distancia_nm"] * (1.0 + md["reserva_tiempo"]) + md["distancia_alternativo_nm"]


def mision_primer_orden(md: dict, l_d_cr: float, l_d_esp: float, sfc_cr: float,
                        sfc_esp: float) -> pesos.Mision:
    """Segmentos de la MD-1 con fracciones históricas y de Breguet (tab:segmentos-md1)."""
    h = md["altitud_crucero_ft"] * FT
    v = md["mach_crucero"] * isa(h).a
    r = alcance_equivalente_nm(md) * NM
    return pesos.Mision([
        pesos.Segmento("Calentamiento, rodaje y despegue", md["fraccion_despegue"], "Raymer, tabla 3.2"),
        pesos.Segmento("Ascenso y aceleración", md["fraccion_ascenso"], "Raymer, tabla 3.2"),
        pesos.Segmento("Crucero", pesos.fraccion_crucero(r, sfc_cr, v, l_d_cr), "Breguet, ec. (3.6)"),
        pesos.Segmento("Espera", pesos.fraccion_espera(md["espera_min"] * 60.0, sfc_esp, l_d_esp),
                       "Autonomía, ec. (3.8)"),
        pesos.Segmento("Descenso y aterrizaje", md["fraccion_aterrizaje"], "Raymer, tabla 3.2"),
    ], factor_reserva=md["factor_combustible"])


def resolver(m: dict, wf_w0, we_w0, incremento: float | None = None) -> pesos.ResultadoW0:
    return pesos.resolver_w0(masa_fija(m), wf_w0, we_w0,
                             m["equipos_mision_kg"] if incremento is None else incremento)


def dict_mision(mision: pesos.Mision) -> dict:
    return {"segmentos": [asdict(s) for s in mision.segmentos],
            "masas_acumuladas": mision.masas_acumuladas(),
            "fraccion_final": mision.fraccion_final, "wf_w0": mision.wf_w0}


# 8.1 Primer orden ------------------------------------------------------------

def primer_orden(aero747: dict) -> dict:
    m, md, ry = ENTRADAS["masas"], ENTRADAS["mision_md1"], ENTRADAS["raymer_estadistico"]
    base = ENTRADAS["avion_base_747_8i"]
    a_ref = base["envergadura_m"] ** 2 / base["superficie_referencia_m2"]
    swet_sref = ry["swet_sref_747_fig36"]

    ld_max = aero.ld_max_alargamiento_mojado(a_ref, swet_sref, ry["k_ld"])
    ld_cr = 0.866 * ld_max
    # Polar estadística coherente con (L/D)max: CD0 = Cfe Swet/Sref (Raymer, ec. 12.23)
    cd0 = CFE_TRANSPORTE * swet_sref
    k = 1.0 / (4.0 * cd0 * ld_max**2)
    e = 1.0 / (math.pi * a_ref * k)
    cl_md = math.sqrt(cd0 / k)
    cl_cr = cl_md / math.sqrt(3.0)

    mision = mision_primer_orden(md, ld_cr, ld_max, ry["sfc_crucero_1_h"], ry["sfc_espera_1_h"])
    we = lambda w: pesos.we_w0_estadistica(w, ry["a_we_metrico"], ry["c_we"])  # noqa: E731
    res = resolver(m, mision.wf_w0, we)
    historia = pesos.iteraciones_punto_fijo(masa_fija(m), mision.wf_w0, we,
                                            m["equipos_mision_kg"], 300_000.0, n=25)

    # Método gráfico (Tema 1, p. 45): W0 calculado frente a W0 supuesto
    w_sup = np.linspace(150_000.0, 450_000.0, 61)
    w_calc = (masa_fija(m) + m["equipos_mision_kg"]) / (1.0 - mision.wf_w0 - we(w_sup))

    return {
        "alargamiento": a_ref, "swet_sref": swet_sref, "ld_max": ld_max, "ld_crucero": ld_cr,
        "cd0": cd0, "k": k, "e": e, "cl_ld_max": cl_md, "cl_crucero": cl_cr,
        "alcance_equivalente_nm": alcance_equivalente_nm(md),
        "velocidad_crucero_m_s": md["mach_crucero"] * isa(md["altitud_crucero_ft"] * FT).a,
        "mision": dict_mision(mision), "w0": res.w0, "we_w0": res.we_w0, "we": res.we,
        "wf": res.wf, "wf_w0": res.wf_w0, "masa_fija": masa_fija(m),
        "oew_w0": res.we / res.w0,
        "historia_iteracion": historia,
        "metodo_grafico": {"w0_supuesto": w_sup.tolist(), "w0_calculado": w_calc.tolist()},
    }


def sensibilidad(po: dict) -> dict:
    """Variación de W0 con alcance, carga de pago, equipos de misión, L/D y SFC (Tema 1, p. 46-47)."""
    m, md, ry = ENTRADAS["masas"], ENTRADAS["mision_md1"], ENTRADAS["raymer_estadistico"]
    we = lambda w: pesos.we_w0_estadistica(w, ry["a_we_metrico"], ry["c_we"])  # noqa: E731

    def w0_con(dist_nm=md["distancia_nm"], carga=0.0, equipos=m["equipos_mision_kg"],
               f_ld=1.0, f_sfc=1.0) -> float:
        md2 = dict(md, distancia_nm=dist_nm)
        mis = mision_primer_orden(md2, po["ld_crucero"] * f_ld, po["ld_max"] * f_ld,
                                  ry["sfc_crucero_1_h"] * f_sfc, ry["sfc_espera_1_h"] * f_sfc)
        try:
            return pesos.resolver_w0(masa_fija(m) + carga, mis.wf_w0, we, equipos).w0
        except ValueError:
            return float("nan")

    alcances = np.arange(4000.0, 7001.0, 250.0)
    cargas = np.array([-5000.0, 0.0, 5000.0, 10_000.0])
    return {
        "alcance_nm": alcances.tolist(),
        "cargas_extra_kg": cargas.tolist(),
        "w0_alcance_carga": [[w0_con(dist_nm=r, carga=c) for r in alcances] for c in cargas],
        "equipos_kg": m["equipos_mision_intervalo_kg"],
        "w0_equipos": [w0_con(equipos=x) for x in m["equipos_mision_intervalo_kg"]],
        "w0_ld_mas_menos_5": [w0_con(f_ld=1.05), w0_con(f_ld=0.95)],
        "w0_sfc_mas_menos_5": [w0_con(f_sfc=1.05), w0_con(f_sfc=0.95)],
        "dw0_dR_kg_nm": (w0_con(dist_nm=md["distancia_nm"] + 100.0)
                         - w0_con(dist_nm=md["distancia_nm"] - 100.0)) / 200.0,
        "dw0_dWp": (w0_con(carga=1000.0) - w0_con(carga=-1000.0)) / 2000.0,
    }


# 8.2 Avión base --------------------------------------------------------------

def avion_base(aero747: dict, po: dict) -> dict:
    m, md, ry = ENTRADAS["masas"], ENTRADAS["mision_md1"], ENTRADAS["raymer_estadistico"]
    base, alas = ENTRADAS["avion_base_747_8i"], ENTRADAS["alas_calibrado"]
    cr = aero747["crucero"]

    # Calibración de la fracción de vacío con el 747-8I (Raymer, apartado 3.3)
    we_w0_747 = base["oew_kg"] / base["mtow_kg"]
    a_cal = we_w0_747 / base["mtow_kg"] ** ry["c_we"]
    we_raymer_747 = pesos.we_w0_estadistica(base["mtow_kg"], ry["a_we_metrico"], ry["c_we"])

    # Pareja (L/D, SFC) calibrada con ALAS frente al ACAP
    factor_breguet = alas["ld_crucero"] / alas["sfc_crucero_kg_kgfh"]
    mision = mision_primer_orden(md, alas["ld_crucero"], alas["ld_crucero"] / 0.866,
                                 alas["sfc_crucero_kg_kgfh"],
                                 alas["sfc_crucero_kg_kgfh"] * ry["sfc_espera_1_h"] / ry["sfc_crucero_1_h"])
    we_cal = lambda w: pesos.we_w0_estadistica(w, a_cal, ry["c_we"])  # noqa: E731
    res = resolver(m, mision.wf_w0, we_cal)

    # Estimación de Raymer con el área mojada del modelo Aerosandbox
    ld_raymer_asb = aero.ld_max_alargamiento_mojado(cr["alargamiento"], cr["swet_sref"], ry["k_ld"])
    return {
        "we_w0_747": we_w0_747, "we_w0_raymer_747": we_raymer_747,
        "error_raymer_747": we_raymer_747 / we_w0_747 - 1.0, "a_calibrado": a_cal,
        "factor_breguet_h": factor_breguet,
        "ld_raymer_con_swet_asb": ld_raymer_asb,
        "mision": dict_mision(mision), "w0": res.w0, "we_w0": res.we_w0, "we": res.we,
        "wf": res.wf, "wf_w0": res.wf_w0,
    }


# 8.3 y 8.4 Restricciones y matching chart -----------------------------------

def restricciones_y_punto(aero747: dict, w0_ref: float) -> dict:
    base, req, md = ENTRADAS["avion_base_747_8i"], ENTRADAS["requisitos_pista"], ENTRADAS["mision_md1"]
    cr = aero747["crucero"]
    a, cd0, e = cr["alargamiento"], cr["cd0"], cr["e"]
    cd0_bv = aero747["baja_velocidad"]["cd0"]

    # C_L,max del 747-8I con las longitudes de campo del ACAP (inversas de 5.5 y 5.10)
    ws_747 = base["mtow_kg"] / base["superficie_referencia_m2"]
    tw_747 = base["n_motores"] * base["empuje_motor_kN"] * 1e3 / (base["mtow_kg"] * G0)
    clmax_l = rest.cl_max_desde_aterrizaje(base["mlw_kg"] / base["superficie_referencia_m2"],
                                           base["longitud_aterrizaje_m"])
    clmax_to = rest.cl_max_desde_despegue(ws_747, tw_747, base["longitud_despegue_m"])
    banda_l = [rest.cl_max_desde_aterrizaje(base["mlw_kg"] / base["superficie_referencia_m2"], s)
               for s in base["longitud_aterrizaje_intervalo_m"]]
    banda_to = [rest.cl_max_desde_despegue(ws_747, tw_747, s) for s in base["longitud_despegue_intervalo_m"]]

    sigma_to = isa(0.0, req["delta_isa_despegue_K"]).sigma
    ws_max = rest.carga_alar_aterrizaje_mtow(clmax_l, req["longitud_aterrizaje_m"], MASA_RELATIVA_ATERRIZAJE)

    n = base["n_motores"]
    seg2 = rest.Configuracion(cl=clmax_to / 1.2**2, cd0=cd0_bv, alargamiento=a)
    frust = rest.Configuracion(cl=clmax_l / 1.3**2, cd0=cd0_bv, alargamiento=a)
    aterr = rest.Configuracion(cl=clmax_l / 1.3**2, cd0=cd0_bv, alargamiento=a, tren_fuera=True)
    tw_seg2 = rest.tw_ascenso(n, req["gradiente_segundo_segmento"], seg2.eficiencia)
    tw_frust = rest.tw_ascenso(n, req["gradiente_aproximacion_frustrada"], frust.eficiencia,
                               MASA_RELATIVA_ATERRIZAJE)
    tw_aterr = rest.tw_ascenso(n, req["gradiente_aterrizaje_frustrado_aeo"], aterr.eficiencia,
                               MASA_RELATIVA_ATERRIZAJE, motor_inoperativo=False)

    h_cr = md["altitud_crucero_ft"] * FT
    alfa = rest.empuje_relativo_crucero(base["bpr"], h_cr)
    beta = md["fraccion_despegue"] * md["fraccion_ascenso"]
    vv = req["velocidad_vertical_techo_ft_min"] * FT / 60.0

    ws = np.linspace(450.0, 1000.0, 551)
    curvas = {
        "despegue": rest.tw_despegue(ws, req["longitud_despegue_m"], clmax_to, sigma_to),
        "crucero": np.array([rest.tw_crucero(x, h_cr, md["mach_crucero"], cd0, a, e, beta, alfa) for x in ws]),
        "techo": np.array([rest.tw_crucero(x, h_cr, md["mach_crucero"], cd0, a, e, beta, alfa, vv) for x in ws]),
        "segundo_segmento": np.full_like(ws, tw_seg2),
        "aproximacion_frustrada": np.full_like(ws, tw_frust),
        "aterrizaje_frustrado": np.full_like(ws, tw_aterr),
    }
    envolvente = np.max(np.vstack(list(curvas.values())), axis=0)
    factible = ws <= ws_max
    i = int(np.argmin(np.where(factible, envolvente, np.inf)))
    activa = max(curvas, key=lambda c: curvas[c][i])

    q_cr = presion_dinamica(h_cr, md["mach_crucero"])
    return {
        "clmax_l": clmax_l, "clmax_to": clmax_to, "banda_clmax_l": banda_l, "banda_clmax_to": banda_to,
        "sigma_despegue": sigma_to, "ws_747": ws_747, "tw_747": tw_747,
        "ws_747_bruta": base["mtow_kg"] / base["superficie_bruta_m2"],
        "masa_relativa_aterrizaje": MASA_RELATIVA_ATERRIZAJE,
        "ws_ml_max": rest.carga_alar_aterrizaje(clmax_l, req["longitud_aterrizaje_m"]),
        "ws_max_aterrizaje": ws_max,
        "segundo_segmento": {"cl": seg2.cl, "cd": seg2.cd, "cd_flap": seg2.cd_flap, "E": seg2.eficiencia, "tw": tw_seg2},
        "aproximacion_frustrada": {"cl": frust.cl, "cd": frust.cd, "cd_flap": frust.cd_flap, "E": frust.eficiencia, "tw": tw_frust},
        "aterrizaje_frustrado": {"cl": aterr.cl, "cd": aterr.cd, "cd_flap": aterr.cd_flap, "E": aterr.eficiencia, "tw": tw_aterr},
        "crucero": {"alfa": alfa, "beta": beta, "q": q_cr, "h_m": h_cr, "vv_m_s": vv,
                    "ws_optima_kg_m2": q_cr * aero.cl_ld_max(cd0, a, e) / (beta * G0)},
        "malla_ws": ws.tolist(), "curvas": {c: v.tolist() for c, v in curvas.items()},
        "punto": {"ws": float(ws[i]), "tw": float(envolvente[i]), "restriccion_activa": activa,
                  "s_ref_m2": w0_ref / ws[i], "empuje_total_kN": envolvente[i] * w0_ref * G0 / 1e3,
                  "empuje_motor_kN": envolvente[i] * w0_ref * G0 / 1e3 / n, "w0_referencia": w0_ref},
    }


# 8.5 Motor -------------------------------------------------------------------

MODELOS_CANDIDATOS = ("GEnx-2B67", "GEnx-1B64", "GEnx-1B70", "Trent 1000-A", "Trent 1000-C",
                      "Trent 7000-72", "CF6-80C2B5F", "RB.211-524H", "PW4062")
CAMPOS_MOTOR = ("modelo", "aplicacion", "empuje_despegue_kN", "BPR", "OPR", "peso_seco_kg",
                "longitud_m", "tcds_referencia")


def candidatos_motor(t_req_kN: float) -> list[dict]:
    """Motores de 747 y de la generación del GEnx en jet-engine.net, con su margen de empuje."""
    filas = []
    with MOTORES.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["modelo"] in MODELOS_CANDIDATOS:
                fila = {k: r[k] for k in CAMPOS_MOTOR}
                fila["margen_empuje"] = float(r["empuje_despegue_kN"]) / t_req_kN - 1.0
                filas.append(fila)
    return filas


# 8.6 Refinamiento ------------------------------------------------------------

def refinamiento(aero747: dict, punto: dict, ab: dict) -> dict:
    m, md, ry = ENTRADAS["masas"], ENTRADAS["mision_md1"], ENTRADAS["raymer_estadistico"]
    base = ENTRADAS["avion_base_747_8i"]
    cr = aero747["crucero"]
    a, cd0, e = cr["alargamiento"], cr["cd0"], cr["e"]
    ws = punto["ws"]
    t_motor = base["empuje_motor_kN"] * 1e3
    n = base["n_motores"]

    # Consumo equivalente: mismo cociente (L/D)/c que el 747-8I calibrado frente al ACAP
    # L/D del 747-8I a la masa media de un crucero desde MTOW hasta MZFW con reservas
    w_med_747 = 0.5 * (md["fraccion_despegue"] * md["fraccion_ascenso"] * base["mtow_kg"] + 1.07 * base["mzfw_kg"])
    ld_747 = aero.ld_carga_alar(presion_dinamica(md["altitud_crucero_ft"] * FT, cr["mach"]), cd0,
                                w_med_747 / base["superficie_referencia_m2"] * G0, a, e)
    sfc_cr = ld_747 / ab["factor_breguet_h"]
    sfc_esp = sfc_cr * ry["sfc_espera_1_h"] / ry["sfc_crucero_1_h"]

    h_cr = md["altitud_crucero_ft"] * FT
    q_cr = presion_dinamica(h_cr, md["mach_crucero"])
    v_cr = md["mach_crucero"] * isa(h_cr).a
    r = alcance_equivalente_nm(md) * NM
    f_asc = pesos.fraccion_aceleracion_ascenso(md["mach_crucero"])
    f_desc, f_aterr = 0.990, 0.995

    # Calibración de la tabla 6.1 con el 747-8I
    we_ref_747 = pesos.we_w0_refinada(base["mtow_kg"], a, ab_tw_747(), base["mtow_kg"] / base["superficie_referencia_m2"], base["mmo"])
    k_cal = ab["we_w0_747"] / we_ref_747

    def mision_refinada(w0: float) -> tuple[pesos.Mision, dict]:
        w1 = w0 * md["fraccion_despegue"] * f_asc
        # Breguet con L/D a la masa media del crucero; se itera la fracción
        f_cr = 0.65
        for _ in range(50):
            w_med = w1 * (1.0 + f_cr) / 2.0
            ld = aero.ld_carga_alar(q_cr, cd0, w_med / w0 * ws * G0, a, e)
            f_nuevo = pesos.fraccion_crucero(r, sfc_cr, v_cr, ld)
            if abs(f_nuevo - f_cr) < 1e-10:
                break
            f_cr = f_nuevo
        ld_esp = aero.ld_max_polar(cd0, a, e)
        f_esp = pesos.fraccion_espera(md["espera_min"] * 60.0, sfc_esp, ld_esp)
        mis = pesos.Mision([
            pesos.Segmento("Calentamiento, rodaje y despegue", md["fraccion_despegue"], "Raymer, ec. (6.8)"),
            pesos.Segmento("Ascenso y aceleración", f_asc, "Raymer, ec. (6.9)"),
            pesos.Segmento("Crucero", f_cr, "Raymer, ec. (6.11) y (6.13)"),
            pesos.Segmento("Descenso", f_desc, "Raymer, ec. (6.22)"),
            pesos.Segmento("Espera", f_esp, "Raymer, ec. (6.14)"),
            pesos.Segmento("Aterrizaje y rodaje", f_aterr, "Raymer, ec. (6.23)"),
        ], factor_reserva=md["factor_combustible"])
        return mis, {"ld_crucero": ld, "ld_espera": ld_esp}

    def tw_motor_fijo(w0: float) -> float:
        return n * t_motor / (w0 * G0)

    def we_ref(w0: float, calibrada: bool) -> float:
        f = pesos.we_w0_refinada(w0, a, tw_motor_fijo(w0), ws, base["mmo"])
        return f * (k_cal if calibrada else 1.0)

    salida = {"sfc_crucero_equivalente": sfc_cr, "sfc_espera_equivalente": sfc_esp,
              "ld_747_crucero_asb": ld_747, "w_media_crucero_747": w_med_747, "fraccion_ascenso": f_asc,
              "we_w0_tabla61_747": we_ref_747, "k_calibracion_tabla61": k_cal}
    for etiqueta, calibrada in (("sin_calibrar", False), ("calibrada", True)):
        res = pesos.resolver_w0(masa_fija(m), lambda w: mision_refinada(w)[0].wf_w0,
                                lambda w, c=calibrada: we_ref(w, c), m["equipos_mision_kg"],
                                intervalo=(1.5e5, 1.5e6))
        mis, extra = mision_refinada(res.w0)
        w_final = res.w0 * mis.fraccion_final
        salida[etiqueta] = {
            "w0": res.w0, "we_w0": res.we_w0, "we": res.we, "wf": res.wf, "wf_w0": res.wf_w0,
            "mision": dict_mision(mis), **extra, "tw": tw_motor_fijo(res.w0),
            "s_ref_m2": res.w0 / ws, "envergadura_m": math.sqrt(a * res.w0 / ws),
            "masa_aterrizaje_md1": w_final, "mlw": MASA_RELATIVA_ATERRIZAJE * res.w0,
            "volumen_combustible_m3": res.wf / 800.0,
        }
    return salida


def ab_tw_747() -> float:
    base = ENTRADAS["avion_base_747_8i"]
    return base["n_motores"] * base["empuje_motor_kN"] * 1e3 / (base["mtow_kg"] * G0)


def main() -> dict:
    aero747 = leer_aero_747()
    po = primer_orden(aero747)
    po["sensibilidad"] = sensibilidad(po)
    ab = avion_base(aero747, po)
    mc = restricciones_y_punto(aero747, ab["w0"])
    ref = refinamiento(aero747, mc["punto"], ab)
    t_req = mc["punto"]["empuje_motor_kN"]
    resultados = {"primer_orden": po, "avion_base": ab, "matching": mc,
                  "motor": {"empuje_requerido_kN": t_req, "candidatos": candidatos_motor(t_req)},
                  "refinamiento": ref}
    (AQUI / "resultados_capitulo8.json").write_text(
        json.dumps(resultados, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return resultados


if __name__ == "__main__":
    main()
