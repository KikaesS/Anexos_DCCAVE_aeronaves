"""Datos de implantación del caso presidencial ALAS y estimación de rotación."""
from collections import Counter
from math import acos, cos, pi, radians, sin, sqrt
import json
from zipfile import ZipFile

from dimensionado import G

ROOT_ZIP = "Mandar_Creador_ALAS/"
MASS_PER_PAX = {
    "Suite presidencial": 105,
    "Despacho presidencial": 105,
    "Sala de conferencias": 105,
    "Suite médica": 105,
    "Seguridad": 105,
}


def cargar_caso(path):
    with ZipFile(path) as z:
        def leer(nombre):
            return json.loads(z.read(ROOT_ZIP + nombre))

        return {
            "config": leer("B-747-8i_sin_tren_ligero.json"),
            "cabina": leer("pasada_2026-11-11/payload_layout.json")["layout"],
            "andrew": next(t for t in leer("KADW.json")["airports"] if t["icao"] == "KADW"),
        }


def implantacion(caso):
    zonas = caso["config"]["cabin"]["payload_items"]
    items = caso["cabina"]["items"]
    posiciones = {}
    for item in items:
        if item["kind"] == "zone":
            g = item["geometry_m"]
            etiqueta = item["label"].removesuffix(" (occupants)")
            posiciones[etiqueta] = [g["center_" + eje] for eje in "xyz"]

    aportes = []
    conteo = Counter()
    for zona in zonas["zones"]:
        nombre = zona["name"]
        ocupantes = zona["occupants"]
        if not ocupantes:
            continue
        es_crew = nombre in {"Cabina de vuelo", "Descanso de relevo"} or nombre.startswith("Puerta ")
        grupo = "tripulación" if es_crew else "pasajeros"
        masa = ocupantes * (100 if es_crew else MASS_PER_PAX.get(nombre, 100))
        aportes.append((f"{nombre} ({grupo})", masa, posiciones[nombre],
                        "posición ZIP, ocupación y masa unitaria RF-01 a RF-06"))
        conteo[grupo] += ocupantes
        conteo[grupo + "_kg"] += masa
    if conteo != {"tripulación": 30, "pasajeros": 71, "tripulación_kg": 3000, "pasajeros_kg": 7255}:
        raise ValueError(f"El reparto de ocupación del ZIP no reproduce la memoria: {conteo}")

    carga = zonas["point_masses"]
    if sum(p["mass_kg"] for p in carga if p["id"].startswith("equipaje_")) != 3030:
        raise ValueError("El equipaje declarado debe sumar 3030 kg.")
    if sum(p["mass_kg"] for p in carga if p["id"].startswith("suministros_")) != 2500:
        raise ValueError("Los suministros declarados deben sumar 2500 kg.")
    aportes.extend((p["name"], p["mass_kg"], [p[eje + "_m"] for eje in "xyz"],
                    "masa y estación puntual de bodega del ZIP") for p in carga)

    bodega_z = next(p["z_m"] for p in carga)
    aportes.extend([
        ("Mando", 5000.0, [17.25, 0, bodega_z], "ZIP §1.12, cota Z de bodega"),
        ("Blindaje delantero", 3602.6, [17.25, 0, bodega_z], "ZIP §1.12, cota Z de bodega"),
        ("Blindaje comunicaciones", 2997.4, [15.8, 0, posiciones["Centro de comunicaciones"][2]],
         "ZIP §1.12, cota Z de comunicaciones"),
    ])
    areas = [(z["name"], (z["x_end_m"] - z["x_start_m"]) * z["width_m"]) for z in zonas["zones"]]
    area = sum(a for _, a in areas)
    centro = [sum(a * posiciones[n][i] for n, a in areas) / area for i in range(3)]
    aportes.append(("Configuración presidencial", 6400.0, centro,
                    "ZIP §1.12, ponderación por superficie de las zonas de cabina"))
    return aportes


def densidad_atmosferica(altitud, desviacion):
    """Presión ISA a la altitud de campo y temperatura de campo con desviación ISA."""
    temp_isa = 288.15 - 0.0065 * altitud
    presion = 101325 * (temp_isa / 288.15) ** (G / (287.05287 * 0.0065))
    return presion / (287.05287 * (temp_isa + desviacion))


def rotacion(cfg, modelo, caso, cad, estados, resultado):
    """Equilibrio de momentos en V_R sobre el tren principal, nariz arriba positivo."""
    ajuste = caso["config"]
    controles = ajuste["control_surfaces"]
    lg = ajuste["landing_gear"]
    a = cfg["aerodinamica"]
    s = a["superficie_m2"]
    b = cfg["geometria"]["envergadura_m"]
    masa = cfg["masas_kg"]["despegue"]
    peso = masa * G
    takeoff = next(p for p in modelo["states"] if p["state"] == "maximum fuel takeoff")
    radio2 = takeoff["inertia_cg_kg_m2"]["iyy"] / takeoff["mass_kg"]
    vr = sqrt(2 * peso / (a["densidad_despegue_kg_m3"] * s * a["clmax_to"]))
    vr *= ajuste["performance"]["vr_vstall_factor"]
    q = 0.5 * a["densidad_despegue_kg_m3"] * vr**2
    cl_ground = lg["cl_ground_attitude_frac_of_cl_max_to"] * a["clmax_to"]
    sustentacion = q * s * cl_ground
    brazos = resultado["unidades"]
    pivotes = (min(u["x_m"] for u in brazos if u["clase"] == "principal"),
               max(x for u in brazos if u["clase"] == "principal" for x, _ in u["ruedas"]))
    # Capítulo 9 de la memoria. El centro aerodinámico ala-fuselaje
    # se sitúa a 0,12 CMA y el brazo de cola se mide desde el cuarto de cuerda.
    cma, x_le, x_qc, brazo_cola = 8.51, 33.34, 35.46, 32.99
    x_ac = x_le + 0.12 * cma
    x_ht = x_qc + brazo_cola
    subida = cfg.get("fuente_zip", {}).get("elevacion_m", 0)
    altura_ala = cad["ala"]["secciones"][3]["z_ba"] + subida
    h_empuje = sum(g["eje_z"] for g in cad["gondolas"].values()) / len(cad["gondolas"]) + subida
    phi = (16 * altura_ala / b) ** 2
    epsilon = phi / (1 + phi) * 2 * cl_ground / (pi * (b * b / s))
    fraccion_cuerda = controles["elevator_chord_fraction"]
    theta = acos(2 * fraccion_cuerda - 1)
    tau = (1 - (theta - sin(theta)) / pi) * (
        controles["elevator_span_end_frac"] - controles["elevator_span_start_frac"])
    filas = []
    for c in [p for p in estados if p["fase"] == "despegue"]:
        xcg, hcg = c["x_cg_m"], c["z_cg_suelo_m"]
        for x_p in pivotes:
            brazo = x_p - xcg
            inercia = masa * (radio2 + brazo**2 + hcg**2)
            for cm, (elevador, correccion), empuje in (
                (cm, maniobra, t) for cm in (-0.10, -0.25, -0.40)
                for maniobra in ((15, 0.95), (20, 0.795), (25, 0.70))
                for t in (0.0, 4 * 299800 * 0.8)
            ):
                incid = radians(lg["takeoff_stabilizer_nose_up_deg"])
                cl_h = -min(1.1, 3.29 * (incid + epsilon + tau * correccion * radians(elevador)))
                fh = q * 0.9 * 129 * cl_h
                friccion = lg["rotation_rolling_friction_coefficient"] * max(0, peso-sustentacion-fh)
                # Empuje y rodadura incluyen el efecto de la aceleración longitudinal
                # en el balance sobre el contacto. Se omite la resistencia aerodinámica.
                m_sin_cola = (sustentacion * (x_p-x_ac) + q*s*cma*cm - peso*brazo
                              + empuje * (hcg-h_empuje) - friccion*hcg)
                m_cola = fh * (x_p-x_ht)
                m_acel = inercia * radians(5)
                req = (m_acel-m_sin_cola) / (q * 0.9 * 129 * (x_ht-x_p))
                filas.append(dict(caso=c["caso"], pivote_m=x_p, vr_m_s=vr,
                                  cm_ala_fuselaje=cm, elevador_arriba_deg=elevador,
                                  estabilizador_nose_up_deg=lg["takeoff_stabilizer_nose_up_deg"],
                                  empuje_n=empuje, cl_cola=cl_h, descarga_cl_cola_requerida=req,
                                  momento_cola_nm=m_cola, margen_inicio_nm=m_sin_cola+m_cola,
                                  margen_5_deg_s2_nm=m_sin_cola+m_cola-m_acel,
                                  autoridad="estimación condicionada"))
    return filas

