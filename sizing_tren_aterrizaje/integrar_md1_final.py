"""Predimensionamiento reproducible de la configuración final de la MD-1."""
import argparse
from copy import deepcopy
import json
from math import cos, radians, sin, sqrt, tan
from pathlib import Path

from datos_mandar_alas import densidad_atmosferica
from dimensionado import G
from geometria import reacciones
from informes import exportar, guardar_csv, guardar_texto
from integrar_alas import momento_curva, momento_extremo, velocidades_alas
from sizing import ROOT, evaluar, leer_json, resolver_local, validar


def interpolar(puntos, x):
    for (a, v), (b, w) in zip(puntos, puntos[1:]):
        if a <= x <= b:
            return v + (w - v) * (x - a) / (b - a)
    raise ValueError(f"La estación {x} queda fuera del contorno.")


def geometria_final(entrada, cfg, espesor):
    """Reconstruye el contorno de holguras en metros sobre el suelo estático."""
    geo = entrada["geometry"]
    ala, fuse, motores = (geo[k] for k in ("wing", "fuselage", "engine"))
    vector = entrada["alas_workspace"]["design_vector"]
    lg = entrada["landing_gear"]
    g = cfg["geometria"]
    longitud, semiala = vector["fuselage_length_m"], vector["span_m"] / 2
    secciones = fuse["custom_sections"]
    if fuse.get("generated_sections"):
        secciones = sorted(secciones + fuse["generated_sections"], key=lambda s: s["x_fraction"])
    suelo = min(s["z_m"] - s["height_m"]/2 for s in secciones) - lg["fuselage_ground_clearance_m"]
    g.update(longitud_fuselaje_m=longitud, envergadura_m=2*semiala)
    escala = lg["reference_station_fuselage_length_m"]
    if lg["reference_station_frame"] != "nose_tip_drawing_reference" or abs(escala-longitud) > 0.01:
        raise ValueError("Las estaciones del tren requieren el datum longitudinal de la configuración final.")
    x_morro = lg["reference_nlg_x_fraction"] * escala
    x_principales = sorted(set(lg["reference_mlg_x_fractions"]))
    if (lg["n_nlg_wheels"], lg["n_mlg_struts"], lg["mlg_strut_bogie_wheels"]) != (2, 4, [4]*4) or len(x_principales) != 2:
        raise ValueError("La configuración final requiere dos ruedas de morro y dos parejas de bogies de cuatro ruedas.")
    posiciones = (x_morro, *(x*escala for x in x_principales))
    for pata, x in zip(g["grupos"], posiciones):
        pata["x_m"] = x
        # ALAS emplea la distancia vertical vientre-suelo como longitud efectiva.
        pata["longitud_pata_m"] = lg["fuselage_ground_clearance_m"] / cos(radians(g["inclinacion_pata_deg"]))
        if pata["id"] == "Ala":
            pata["y_m"] = lg["reference_track_m"] / 2

    quiebre = ala["break_span_fraction"]
    pendiente_in = tan(radians(ala["inboard_le_sweep_deg"]))
    pendiente_out = tan(radians(ala["outboard_le_sweep_deg"]))
    def borde_ataque(f):
        return (ala["root_datum_x_m"] + vector["wing_x_shift_m"]
                + semiala * (min(f, quiebre)*pendiente_in + max(f-quiebre, 0)*pendiente_out))

    alturas = sorted([(0, ala["root_z_m"]), (quiebre, ala["break_z_m"]), (1, ala["tip_z_m"])]
                     + [(s["span_fraction"], s["z_m"]) for s in ala["dihedral_stations"]])
    cuerdas_base = [(0, vector["root_chord_m"]), (quiebre, vector["break_chord_m"]),
                    (1, vector["tip_chord_m"])]
    cuerdas = cuerdas_base[:-1]
    inflexion = ala.get("te_break_span_fraction")
    if inflexion is not None:
        cuerdas.append((inflexion, interpolar(cuerdas_base, inflexion) + ala["te_break_chord_offset_m"]))
    rastrillo = ala["tip_rake_start_span_fraction"]
    cuerdas.extend([(rastrillo, interpolar(cuerdas_base, rastrillo)), (1, ala["tip_rake_tip_chord_m"])])
    torsion = [(0, ala["root_twist_deg"]), (quiebre, ala["break_twist_deg"]), (1, vector["tip_twist_deg"])]
    puntos = []
    def punto(nombre, clase, x, y, z):
        puntos.append(dict(id=nombre, tipo=clase, xyz_m=[x, y, z-suelo]))

    for s in secciones:
        x = s["x_fraction"] * longitud
        if x < 50:
            continue
        for a in (-10, -5, 0, 5, 10):
            t, n = radians(a), 2/s["shape"]
            y = s["width_m"]/2 * abs(sin(t))**n * (-1 if a < 0 else 1)
            z = s["z_m"] - s["height_m"]/2 * cos(t)**n
            punto(f"Cola x={x:.2f} m, sección {a:+}°", "cola", x, y, z)
    for f in sorted({p[0] for p in alturas + cuerdas} | {i/50 for i in range(51)}):
        x, z = borde_ataque(f), interpolar(alturas, f)
        c, ang = interpolar(cuerdas, f), radians(interpolar(torsion, f))
        for lado in (-1, 1):
            y = lado*f*semiala
            for frac, margen in ((0, 0), (0.35, espesor/2), (1, 0)):
                punto(f"Ala y={y:+.2f} m, x/c={frac:.2f}", "ala",
                      x+frac*c*cos(ang), y, z-frac*c*sin(ang)-c*margen)
    for i, (y, z_rel) in enumerate(zip(motores["spanwise_positions_m"], motores["z_per_engine_m"], strict=True), 1):
        f = abs(y)/semiala
        x = borde_ataque(f)-motores["inlet_x_offset_m"]
        z = interpolar(alturas, f)+z_rel
        for j, (dx, r_rel) in enumerate(motores["nacelle_profile"], 1):
            r = motores["radius_scale_m"]*r_rel
            for a in (-5, 0, 5):
                punto(f"Góndola {i}, sección {j}, sector {a:+}°", "motor", x+dx,
                      y+r*sin(radians(a)), z-r*cos(radians(a)))
    g["puntos"] = puntos
    return suelo


def estados_finales(cfg, referencia, suelo):
    """Conserva los estados de ALAS y calcula las cotas de llenado por separado."""
    balance = referencia["mass_balance"]
    nativos = {s["state"]: s for s in balance["states"]}
    zfw = nativos["zero fuel"]["mass_kg"]
    cg_zfw = nativos["zero fuel"]["cg_m"]
    curva, tanques = balance["fuel_cg_curve"], balance["tanks"]
    sin_trim = [t for t in tanques if t["id"] != "trim"]
    taxi_ruta = referencia["fuel_loading"]["dispatch"]["plan"]["taxi"]["kg"]
    tow_ruta = nativos["flown takeoff"]["mass_kg"]
    lw_ruta = nativos["flown landing"]["mass_kg"]
    fases = (
        ("rampa", "Diseño", cfg["masas_kg"]["rampa"], None),
        ("despegue", "Diseño", cfg["masas_kg"]["despegue"], "maximum fuel takeoff"),
        ("aterrizaje", "Diseño", cfg["masas_kg"]["aterrizaje"], None),
        ("rampa", "Rampa ruta KADW-RJTT", tow_ruta+taxi_ruta, None),
        ("despegue", "Ruta KADW-RJTT", tow_ruta, "flown takeoff"),
        ("aterrizaje", "Llegada Haneda", lw_ruta, "flown landing"),
    )
    estados = []
    for fase, grupo, masa, nativo in fases:
        fuel = masa-zfw
        if fuel < 0:
            raise ValueError(f"La masa de {grupo} está por debajo de la ZFW.")
        sim = [
            ("Límite geométrico delantero", momento_extremo(tanques, fuel, False)),
            ("Límite geométrico trasero", momento_extremo(tanques, fuel, True)),
        ]
        if nativo:
            x, y, z = nativos[nativo]["cg_m"]
            estados.append(dict(fase=fase, grupo=grupo, origen="Estado directo de ALAS",
                                masa_kg=masa, combustible_kg=fuel, x_cg_m=x, y_cg_m=y,
                                z_cg_suelo_m=z-suelo))
        else:
            sim.insert(0, ("Interpolación de la curva de tanques ALAS", momento_curva(curva, fuel)))
        if fase == "aterrizaje" and len(sin_trim) < len(tanques):
            sim.append(("Sensibilidad trasera con depósito de cola vacío",
                        momento_extremo(sin_trim, fuel, True)))
        for origen, momento in sim:
            x, y, z = [(zfw*a+b)/masa for a, b in zip(cg_zfw, momento)]
            estados.append(dict(fase=fase, grupo=grupo, origen=origen, masa_kg=masa,
                                combustible_kg=fuel, x_cg_m=x, y_cg_m=y, z_cg_suelo_m=z-suelo))
    return estados



def limite_trim_aterrizaje(cfg, balance, unidades):
    """Máxima carga útil de cola al 5 % sobre el morro, para el llenado restante más atrasado."""
    masa = cfg["masas_kg"]["aterrizaje"]
    seco = next(s for s in balance["states"] if s["state"] == "zero fuel")
    fuel = masa - seco["mass_kg"]
    tanques = balance["tanks"]
    trim = next(t for t in tanques if t["id"] == "trim")
    resto = [t for t in tanques if t is not trim]
    trim_min = max(0.0, fuel - sum(t["usable_capacity_kg"] for t in resto))
    trim_max = min(fuel, trim["usable_capacity_kg"])
    fraccion_min = cfg["geometria"]["fraccion_morro_min"]
    y_casos = {0.0, *cfg["centrado"]["y_extremos_m"]}
    morro = next(u["nombre"] for u in unidades if u["clase"] == "morro")
    peso = masa * G

    def caso(carga):
        mx = momento_extremo(resto, fuel-carga, True)[0] + carga * trim["centroid_m"][0]
        xcg = (seco["mass_kg"] * seco["cg_m"][0] + mx) / masa
        fracciones = []
        for y in y_casos:
            reacc = reacciones(unidades, peso, xcg, y)
            fracciones.append(reacc[morro]/peso if reacc else 0.0)
        return dict(combustible_cola_kg=carga, x_cg_m=xcg, carga_morro_min_pct=100*min(fracciones))

    vacio, lleno = caso(trim_min), caso(trim_max)
    limite = None
    if vacio["carga_morro_min_pct"] >= 100*fraccion_min:
        inferior, superior = trim_min, trim_max
        if lleno["carga_morro_min_pct"] >= 100*fraccion_min:
            inferior = trim_max
        else:
            for _ in range(40):
                medio = (inferior+superior)/2
                if caso(medio)["carga_morro_min_pct"] >= 100*fraccion_min:
                    inferior = medio
                else:
                    superior = medio
        limite = caso(inferior)
    return dict(masa_aterrizaje_kg=masa, combustible_total_kg=fuel,
                criterio_morro_pct=100*fraccion_min, hipotesis="resto de combustible lo más atrasado posible",
                minimo_factible=vacio, maximo_factible=lleno, limite_calculado=limite)


def sensibilidad_rotacion(entrada, salida, envolvente, suelo, resultado):
    """Traslada el balance por peso desde el límite nativo de ruta hasta MTOW."""
    estados = {s["state"]: s for s in salida["feasibility"]["mass_balance"]["states"]}
    ruta, mtow = estados["flown takeoff"], estados["maximum fuel takeoff"]
    mac = salida["geometry"]["mean_aerodynamic_chord_m"]
    le_mac = ruta["cg_m"][0] - ruta["cg_pct_mac"] * mac / 100
    serie = next(s for p in envolvente["panels"] for s in p["series"] if s["name"] == "rotation CG limit")
    limite_ruta = next(x for m, x in zip(serie["y"], serie["x"]) if abs(m-ruta["mass_kg"]) < 0.1)
    # Se usa el pivote efectivo de los bogies de igual número de ruedas.
    principales = [u for u in resultado["unidades"] if u["clase"] == "principal"]
    pivote = sum(u["x_m"] for u in principales)/len(principales)
    h_ruta, h_mtow = (s["cg_m"][2]-suelo for s in (ruta, mtow))
    a_ruta, a_mtow = (s["inertia_cg_kg_m2"]["iyy"]/s["mass_kg"] for s in (ruta, mtow))
    lg = entrada["landing_gear"]
    aceleracion = lg["rotation_pitch_acceleration_deg_s2"] or 5.0
    k = radians(aceleracion)/G
    d_ruta = pivote - (le_mac+mac*limite_ruta/100)
    disponible_ruta = d_ruta + k*(a_ruta+h_ruta**2+d_ruta**2)
    motor = entrada["geometry"]["engine"]
    perfil = motor["nacelle_profile"][0][1] * motor["radius_scale_m"]
    ejes = [p["xyz_m"][2]+perfil for p in resultado["entradas"]["geometria"]["puntos"]
            if p["tipo"] == "motor" and p["id"].endswith("sección 1, sector +0°")]
    h_empuje = sum(ejes)/len(ejes)
    empuje = len(ejes)*motor["turbofan"]["rated_thrust_kn"]*1000
    p = entrada["performance"]
    cl_r = p["cl_max_to"]/p["vr_vstall_factor"]**2
    filas = []
    # Los términos de sustentación, momento y rodadura por unidad de peso se
    # mantienen. Se varían el efecto del empuje y el momento de cabeceo.
    for fraccion in (0.0, 0.8, 1.0):
        for relacion_empuje in (0.95, 1.0):
            delta_empuje = fraccion*empuje/G * (
                relacion_empuje*(h_mtow-h_empuje)/mtow["mass_kg"]
                - (h_ruta-h_empuje)/ruta["mass_kg"])
            for delta_cm in (-0.05, 0.0, 0.05):
                disponible = disponible_ruta + delta_empuje + delta_cm*mac/cl_r
                b = disponible - k*(a_mtow+h_mtow**2)
                d = 2*b/(1+sqrt(1+4*k*b))
                x_limite = pivote-d
                limite_pct = 100*(x_limite-le_mac)/mac
                filas.append(dict(
                    masa_kg=mtow["mass_kg"], aceleracion_cabeceo_deg_s2=aceleracion,
                    limite_adelantado_ruta_pct_cma=limite_ruta, delta_cm=delta_cm,
                    fraccion_empuje_estatico_en_ruta=fraccion,
                    relacion_empuje_mtow_a_ruta=relacion_empuje,
                    x_limite_mtow_m=x_limite, limite_mtow_pct_cma=limite_pct,
                    cg_nativo_mtow_pct_cma=mtow["cg_pct_mac"],
                    margen_cg_nativo_mtow_puntos_cma=mtow["cg_pct_mac"]-limite_pct))
    return filas


def ejecutar(args):
    entrada = leer_json(args.config)
    datos = leer_json(ROOT/"datos"/"md1_final_memoria.json")
    salida = leer_json(args.tanques)
    referencia = salida["feasibility"]
    modelo = referencia["mass_balance"]
    vector = entrada["alas_workspace"]["design_vector"]
    mtow = entrada["requirements"]["mtow_kg"]
    if datos["oew_alas_kg"] + datos["carga_con_tripulacion_kg"] != datos["zfw_kg"]:
        raise ValueError("Las masas de vacío operativo y carga no cierran la ZFW de la memoria.")
    if abs(salida["geometry"]["reference_span_m"] - vector["span_m"]) > 0.001:
        raise ValueError("La salida de tanques corresponde a una envergadura distinta de la configuración.")
    if abs(modelo["usable_capacity_kg"] - datos["capacidad_memoria_kg"]) > 150:
        raise ValueError("La capacidad útil de la base de tanques difiere de la memoria en más de 150 kg.")
    cfg = leer_json(ROOT/"datos"/"md1.json")
    cfg["masas_kg"] = dict(rampa=mtow+datos["taxi_hipotesis_kg"], despegue=mtow,
                          aterrizaje=round(mtow * entrada["mass_model"]["mlw_fraction_mtow"]))
    suelo = geometria_final(entrada, cfg, datos["espesor_relativo_ala"])
    estados = estados_finales(cfg, referencia, suelo)
    for fase, masa in cfg["masas_kg"].items():
        xs = [s["x_cg_m"] for s in estados if s["fase"] == fase and s["masa_kg"] == masa]
        cfg["centrado"][fase] = [min(xs), max(xs)]
    cfg["geometria"]["altura_cg_m"] = max(s["z_cg_suelo_m"] for s in estados)
    cfg["casos_adicionales"] = [
        dict(id=f'{s["grupo"]} / {s["origen"]}', fase=s["fase"],
             masa_kg=s["masa_kg"], x_cg_m=s["x_cg_m"], y_cg_m=s["y_cg_m"])
        for s in estados if s["grupo"] != "Diseño"
    ]
    a = cfg["aerodinamica"]
    rho = densidad_atmosferica(0, datos["desviacion_isa_diseno_c"])
    a.update(superficie_m2=salida["geometry"]["reference_area_m2"], densidad_kg_m3=rho,
             densidad_despegue_kg_m3=rho,
             cabeceo_rotacion_deg=entrada["landing_gear"]["required_rotation_angle_deg"])
    p = deepcopy(entrada["performance"])
    if args.clmax_aterrizaje is not None:
        p["cl_max_land"] = args.clmax_aterrizaje
    velocidades = velocidades_alas(cfg, p)
    a["cabeceo_toma_override_deg"] = datos["cabeceo_toma_hipotesis_deg"]
    a["momento_rotacion_disponible_nm"] = None
    cfg["retraccion"].update(grupos={}, obstaculos=[])
    cfg["geometria"]["overturn_max_deg"] = entrada["landing_gear"]["turnover_angle_limit_deg"]
    cfg["ruedas"]["factor_crecimiento"] = args.factor_crecimiento
    cfg["nombre"] = f"MD-1 final ALAS · C_Lmáx aterrizaje {p['cl_max_land']:.2f}"
    cfg["procedencia"] = (
        "Configuración final ALAS y memoria actualizada, capítulo 13 (excepto estabilidad). "
        "Balance, curva de combustible y tanques de la corrida original ALAS MD1_ih30. "
        "Los extremos de llenado son geométricos. Modelo de referencia a nivel del mar, ISA +15 °C. "
        "Longitudes efectivas de patas y detalle de huella provisionales."
    )
    catalogo = leer_json(ROOT/"datos"/"catalogo.json")
    validar(cfg, catalogo)
    resultado = evaluar(cfg, catalogo)
    ruta = resolver_local(args.salida)
    unidades = resultado["unidades"]
    nombre_morro = next(u["nombre"] for u in unidades if u["clase"] == "morro")
    minimo = cfg["geometria"]["fraccion_morro_min"] * 100
    for estado in estados:
        reacc = reacciones(unidades, estado["masa_kg"]*G, estado["x_cg_m"], estado["y_cg_m"])
        porcentaje = 100*reacc[nombre_morro]/(G*estado["masa_kg"]) if reacc else None
        estado.update(carga_morro_pct=porcentaje, minimo_morro_pct=minimo,
                      estado_morro=("sin equilibrio" if porcentaje is None else
                                    "cumple" if porcentaje >= minimo else "revisar"))
    trim = limite_trim_aterrizaje(cfg, modelo, unidades)
    resultado["limite_trim_aterrizaje"] = trim
    envolvente = args.tanques.with_name("cg_envelope.json")
    if envolvente.is_file():
        rotacion = sensibilidad_rotacion(entrada, salida, leer_json(envolvente), suelo, resultado)
        resultado["rotacion_mtow_estimada"] = rotacion
    exportar(resultado, ruta)
    if "rotacion_mtow_estimada" in resultado:
        guardar_csv(ruta/"rotacion_mtow_estimada.csv", resultado["rotacion_mtow_estimada"])
    guardar_csv(ruta/"estados_centrado.csv", estados)
    guardar_csv(ruta/"tanques_alas.csv", [
        dict(id=t["id"], capacidad_util_kg=t["usable_capacity_kg"], prioridad=t["burn_priority"],
             x_m=t["centroid_m"][0], y_m=t["centroid_m"][1], z_suelo_m=t["centroid_m"][2]-suelo)
        for t in modelo["tanks"]
    ])
    texto_cfg = json.dumps(cfg, ensure_ascii=False, indent=2)
    guardar_texto(ruta/"entrada_dimensionado.json", texto_cfg)
    if (args.clmax_aterrizaje is None and args.factor_crecimiento == 1.25
            and ruta == ROOT/"resultados"/"md1_final"):
        guardar_texto(ROOT/"datos"/"md1_final.json", texto_cfg)
    guardar_texto(ruta/"trazabilidad_alas.json", json.dumps(dict(
        configuracion=str(args.config.resolve()), modelo_tanques=str(args.tanques.resolve()),
        datos_memoria=datos, suelo_en_datum_alas_m=suelo,
        capacidad_util_modelo_kg=modelo["usable_capacity_kg"],
        velocidades_por_factores_alas=velocidades,
        masa_tren_alas_memoria_kg=datos["tren_alas_kg"],
        masa_tren_alas_nativa_kg=salida["weights"]["component_masses_kg"]["Gear"],
        masa_tren_raymer_longitud_efectiva_kg=resultado["masa_raymer"]["total_kg"],
    ), ensure_ascii=False, indent=2))
    print(ruta/"informe.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT/"datos"/"MD1_configuracion_final_ALAS.json")
    parser.add_argument("--tanques", type=Path, default=ROOT/"integracion_alas"/"md1_ih30"/"design_database.json")
    parser.add_argument("--clmax-aterrizaje", type=float)
    parser.add_argument("--factor-crecimiento", type=float, default=1.25)
    parser.add_argument("--salida", type=Path, default=Path("resultados/md1_final"))
    ejecutar(parser.parse_args())

