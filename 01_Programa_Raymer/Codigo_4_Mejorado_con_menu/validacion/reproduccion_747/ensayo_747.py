"""Ensayo reproducible del 747-8I usando el núcleo sin modificar de Codigo4.

Fija el avión conocido: no vuelve a dimensionarlo para hacer pasar la misión.
El peso vacío publicado se usa para aislar consumo. El ancla de componentes
se identifica separadamente. Las reglas de reserva son hipótesis del ensayo.
"""
from __future__ import annotations
import argparse
import csv
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import sys

LB_KG = 0.45359237
REF = dict(mtow_kg=447695.0, oew_kg=220128.0, mlw_kg=312071.0,
           mzfw_kg=295288.0, capacidad_combustible_kg=191603.0,
           volumen_combustible_m3=238.609,
           envergadura_m=68.4, longitud_m=76.25,
           superficie_alar_m2=554.0, empuje_motor_sin_instalar_n=299800.0)
POINTS = [(6500.0, 626000.0), (7000.0, 606000.0), (7500.0, 586000.0)]


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def build_case(code_root: Path):
    sys.path.insert(0, str(code_root))
    from ecuaciones.atmosfera import G
    from ecuaciones.geometria import dimensionar
    from ecuaciones.aerodinamica import parametros_estado
    cfg = json.loads((code_root / "datos/requisitos.json").read_text(encoding="utf-8-sig"))
    model = json.loads((code_root / "datos/modelo_componentes.json").read_text(encoding="utf-8-sig"))
    cfg["nombre"] = "Ensayo 747-8I de geometría y masas fijadas, sin VVIP ni AAR"
    cfg["nota"] = "Contraste parcial; mapa motor y geometría auxiliar no validados. No es redimensionamiento."
    cfg["uso_configuracion"] = "Sólo ensayo_747.py/ensayo_campo_747.py; no es un escenario para main.py"
    cfg["aeronave_conocida"] = dict(REF)
    cfg["_modelo_componentes"] = model
    cfg["masas"].update(payload_kg=50000., interior_vvip_adicional_kg=0.,
        sistemas_adicionales_kg=0., redundancia_adicional_kg=0.,
        tripulantes=12, masa_por_tripulante_kg=100., metodo_oew="componentes")
    for key in ["archivo_payload", "archivo_inventario_vvip"]:
        cfg["masas"].pop(key, None)
    cfg["mision"].pop("archivo_segmentos", None)
    cfg["reabastecimiento"].update(masa_sistema_kg=0., delta_cd0_receptor=0., cd0_contacto_adicional=0.)
    cfg["aerodinamica"].update(ar=REF["envergadura_m"]**2/REF["superficie_alar_m2"], metodo="buildup")
    cfg["geometria"].update(superficie_horizontal_m2=140., superficie_vertical_m2=80.,
        diametro_m=6.5, nariz_m=8., cono_cola_m=12., taper=.28,
        flecha_cuarto_cuerda_deg=37.5, espesor_relativo=.12)
    cfg["propulsion"].update(numero_motores=4, eta_instalacion_sl=.97, factor_tsfc=1.,
                             factor_max_continuo=260200./299800.)
    cfg["aeropuerto"].update(altitud_m=0., delta_isa_k=0.)
    cfg["mision"].update(mach_crucero=.85, paso_integracion_s=60.,
        alternativo_nmi=250., espera_min=30., contingencia_fraccion_trip=.03,
        reserva_final_kg=1000., taxi_previo_kg=1200., fraccion_empuje_idle=.04)
    cfg["control"]["redimensionar_colas"] = False
    cfg["maniobras"]["incluir_giro"] = False
    ws = REF["mtow_kg"]*G/REF["superficie_alar_m2"]
    tw = 4*REF["empuje_motor_sin_instalar_n"]*cfg["propulsion"]["eta_instalacion_sl"]/(REF["mtow_kg"]*G)
    class Length:
        def evaluar(self, _):
            return REF["longitud_m"]
    geo = dimensionar(REF["mtow_kg"], dict(ws_n_m2=ws, tw=tw), cfg,
                     [{"longitud_m": REF["longitud_m"]-20.}], Length())
    cfg["_geometria_actual"] = geo
    p = parametros_estado(cfg, 0., .25, geo)
    for key in ("cd0_to", "cd0_landing", "cd0_approach", "clmax_clean", "clmax_to", "clmax_landing", "clmax_approach"):
        cfg["aerodinamica"][key] = p[key]
    return cfg, geo, ws, tw


def segment(name, kind, h0, h1, mach0, mach1, duration, group="mision"):
    return dict(nombre=name, tipo=kind, altitud_m=h0, altitud_fin_m=h1,
                mach=mach0, mach_fin=mach1, duracion_s=duration, grupo=group)


def make_profile(range_nmi, profile="nivel_11000", reserves="declaradas", mach=.85, climb_s=1500.):
    """La distancia objetivo incluye ascenso, descensos y step-climbs.

    Las reservas quedan fuera de la distancia de transporte. La corrección
    de distancia es cinemática; no ajusta polar, consumo ni empuje.
    """
    from ecuaciones.atmosfera import isa
    levels = [11000.] if profile == "nivel_11000" else [32000*.3048, 34000*.3048, 36000*.3048, 38000*.3048]
    climb = segment("Ascenso inicial", "ascenso", 0., levels[0], .35, mach, climb_s)
    descent = segment("Descenso destino", "descenso", levels[-1], 0., mach, .25, 2100.)
    steps = [segment(f"Ascenso escalonado {i+1}", "step_climb", x, y, mach, mach, 240.)
             for i, (x, y) in enumerate(zip(levels, levels[1:]))]
    def horizontal(s):
        # Simpson compuesto: V horizontal depende sólo de la trayectoria prescrita.
        n = 400
        dt = s["duracion_s"]/n
        vz = (s["altitud_fin_m"]-s["altitud_m"])/s["duracion_s"]
        total = 0.
        for i in range(n+1):
            f = i/n
            h = s["altitud_m"]+f*(s["altitud_fin_m"]-s["altitud_m"])
            m = s["mach"]+f*(s["mach_fin"]-s["mach"])
            vx = math.sqrt((m*isa(h)["a_m_s"])**2-vz*vz)
            total += vx*(1 if i in (0,n) else 4 if i % 2 else 2)
        return total*dt/3
    transitions = sum(horizontal(s) for s in [climb, *steps, descent])
    cruise = range_nmi*1852-transitions
    if cruise <= 0:
        raise ValueError("Alcance menor que las transiciones prescritas")
    out = [dict(nombre="Despegue fracción legado", tipo="fraccion", valor=.997, grupo="mision"), climb]
    for i, h in enumerate(levels):
        out.append(segment(f"Crucero {i+1}", "crucero", h, h, mach, mach, cruise/len(levels)/(mach*isa(h)["a_m_s"])))
        if i < len(steps):
            out.append(steps[i])
    out.append(descent)
    if reserves == "declaradas":
        h = 1500.
        out.extend([segment("Ascenso alternativo", "ascenso", 0., h, .25, .4, 600., "reserva"),
                    segment("Alternativo 250 nmi", "alternativo", h, h, .4, .4, 250*1852/(.4*isa(h)["a_m_s"]), "reserva"),
                    segment("Espera 30 minutos", "espera", h, h, .4, .4, 1800., "reserva"),
                    segment("Descenso alternativo", "descenso", h, 0., .4, .25, 600., "reserva")])
    return out


def simulate(cfg, geo, mapa, payload_kg, range_nmi, profile="nivel_11000", reserves="declaradas", dt=60., climb_s=1500.):
    """Conserva el MTOW conocido incluso si faltase fuel al final.

    Integra el mismo núcleo de energía/RK4. Registra un déficit respecto a
    OEW+payload, sin fingir que la misión deficitaria podría seguir volando.
    No aplica el solver de diseño ni crece el motor para hacerla cumplir.
    """
    from ecuaciones.trayectoria import integrar_trayectoria
    from ecuaciones.atmosfera import G
    c = deepcopy(cfg)
    c["mision"]["paso_integracion_s"] = dt
    segs = make_profile(range_nmi, profile, reserves, c["mision"]["mach_crucero"], climb_s)
    m = REF["mtow_kg"]
    dry = REF["oew_kg"]+payload_kg
    fuel0 = m-dry
    logs, states = [], []
    cache = {}
    destination = None
    trip_distance = 0.
    for s in segs:
        before = m
        if s["tipo"] == "fraccion":
            m *= s["valor"]
            distance = 0.
        else:
            m, detail = integrar_trayectoria(m, geo["ala"]["superficie_m2"],
                s["altitud_m"], s["altitud_fin_m"], s["mach"], s["mach_fin"],
                s["duracion_s"], c, mapa, guardar=True, masa_referencia_kg=REF["mtow_kg"],
                cache_aerodinamica=cache, tipo_segmento=s["tipo"])
            distance = detail["alcance_horizontal_m"]
            for st in detail["estados"]:
                st.update(segmento=s["nombre"], grupo=s["grupo"])
                states.append(st)
        if s["grupo"] == "mision":
            destination = m
            trip_distance += distance
        logs.append(dict(segmento=s["nombre"], tipo=s["tipo"], grupo=s["grupo"],
                         masa_inicio_kg=before, masa_fin_kg=m, consumo_kg=before-m, distancia_m=distance))
    assert destination is not None
    trip = REF["mtow_kg"]-destination
    required = c["mision"]["reserva_final_kg"]+c["mision"]["contingencia_fraccion_trip"]*trip if reserves == "declaradas" else 0.
    available_thrust = 4*REF["empuje_motor_sin_instalar_n"]*c["propulsion"]["eta_instalacion_sl"]
    governing = max(states, key=lambda x: x["empuje_requerido_n"]/(available_thrust*x["alpha"]))
    max_ratio = governing["empuje_requerido_n"]/(available_thrust*governing["alpha"])
    # Sólo diagnóstico: misma forma de lapse para TO y MCT, no deck publicado.
    mct_factor = c["propulsion"]["factor_max_continuo"]
    cruise_states = [s for s in states if s["segmento"].startswith("Crucero")]
    max_cruise_ratio = max(s["empuje_requerido_n"]/(available_thrust*s["alpha"]) for s in cruise_states)
    min_stall = min(s["clmax"]-s["cl"] for s in states)
    extra = max(states, key=lambda s: s["drag_adicional_descenso_n"])
    fuel_final = m-dry
    first_fuel_deficit = next((s for s in states if s["masa_kg"] < dry), None)
    result = dict(alcance_objetivo_nmi=range_nmi, alcance_trip_integrado_nmi=trip_distance/1852,
        payload_kg=payload_kg, masa_seca_publicada_mas_payload_kg=dry,
        mtow_fijado_kg=REF["mtow_kg"], combustible_inicial_kg=fuel0,
        combustible_rampa_kg=fuel0+c["mision"]["taxi_previo_kg"],
        consumo_trip_kg=trip, consumo_reservas_kg=destination-m,
        consumo_total_kg=REF["mtow_kg"]-m, combustible_destino_kg=destination-dry,
        combustible_final_diagnostico_kg=fuel_final, reserva_final_contingencia_kg=required,
        margen_reserva_kg=fuel_final-required,
        balance_residuo_kg=fuel0-(REF["mtow_kg"]-m)-fuel_final,
        capacidad_cumple=fuel0+c["mision"]["taxi_previo_kg"]<=REF["capacidad_combustible_kg"],
        mzfw_cumple=dry<=REF["mzfw_kg"], mlw_destino_cumple=destination<=REF["mlw_kg"],
        fuel_reservas_cumple=fuel_final>=required,
        max_ratio_empuje_requerido_disponible=max_ratio,
        max_ratio_empuje_con_proxy_continuo=max_ratio/mct_factor,
        max_ratio_empuje_crucero=max_cruise_ratio,
        segmento_empuje_gobernante=governing["segmento"],
        altura_empuje_gobernante_m=governing["h"],
        empuje_cumple=max_ratio<=1., perdida_cumple=min_stall>=0.,
        margen_cl_min=min_stall, drag_adicional_max_n=extra["drag_adicional_descenso_n"],
        segmento_drag_adicional=extra["segmento"], perfil=profile,
        reservas=reserves, paso_s=dt, ascenso_s=climb_s,
        fraccion_idle_peso_referencia=c["mision"]["fraccion_empuje_idle"],
        empuje_idle_n=c["mision"]["fraccion_empuje_idle"]*REF["mtow_kg"]*G,
        primer_segmento_deficit_fuel=(first_fuel_deficit["segmento"] if first_fuel_deficit else None),
        segmentos=logs)
    result["factible_bajo_hipotesis"] = all(result[k] for k in ["capacidad_cumple", "mzfw_cumple", "mlw_destino_cumple", "fuel_reservas_cumple", "empuje_cumple", "perdida_cumple"]) and result["drag_adicional_max_n"]<=1.
    return result


def write_csv(path, rows):
    keys = sorted(set().union(*(r.keys() for r in rows))-{ "segmentos" })
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, keys, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codigo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--salida", type=Path, default=Path(__file__).resolve().parent/"resultados")
    args = parser.parse_args()
    root, out = args.codigo.resolve(), args.salida.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cfg, geo, ws, tw = build_case(root)
    from ecuaciones.propulsion import MapaMotor
    from ecuaciones.pesos import masas
    from ecuaciones.aerodinamica import parametros_estado
    mapa = MapaMotor(root/"datos/mapa_motor.csv")
    clean_cfg = {k:v for k,v in cfg.items() if not k.startswith("_")}
    save(out.parent/"config_747.json", clean_cfg)
    save(out.parent/"geometria_747.json", geo)
    weight = masas(REF["mtow_kg"], cfg, None, geo)
    anchor_geo = deepcopy(geo)
    anchor_geo["propulsion"]["empuje_motor_neto_n"] = cfg["_modelo_componentes"]["referencia"]["empuje_motor_neto_n"]
    anchor = masas(REF["mtow_kg"], cfg, None, anchor_geo)
    polar = parametros_estado(cfg, 11000., .85, geo)
    rows = []
    for range_nmi, zfw_lb in POINTS:
        payload = zfw_lb*LB_KG-REF["oew_kg"]
        for profile in ["nivel_11000", "escalonado_320_380"]:
            for reserves in ["sin_reservas_diagnostico", "declaradas"]:
                r = simulate(cfg, geo, mapa, payload, range_nmi, profile, reserves)
                r.update(zfw_lectura_boeing_lb=zfw_lb, incertidumbre_lectura_zfw_lb=2000.,
                    incertidumbre_lectura_alcance_nmi=75., comparacion="aproximada; no mismas reglas de misión/ Mach")
                rows.append(r)
    middle_payload = POINTS[1][1]*LB_KG-REF["oew_kg"]
    convergence = [simulate(cfg,geo,mapa,middle_payload,7000.,"escalonado_320_380","declaradas",dt)
                   for dt in [120.,60.,30.]]
    sensitivities = []
    for factor in [.9,1.,1.1]:
        r = simulate(cfg,geo,MapaMotor(root/"datos/mapa_motor.csv",factor), middle_payload,7000.,"escalonado_320_380")
        r["factor_tsfc"] = factor
        sensitivities.append(r)
    climb_sensitivity = [simulate(cfg,geo,mapa,middle_payload,7000.,"escalonado_320_380",climb_s=t)
                         for t in [1500.,2100.,2700.,3600.]]
    reserve_sensitivity = []
    for fraction in [0., .03, .05]:
        c = deepcopy(cfg)
        c["mision"]["contingencia_fraccion_trip"] = fraction
        r = simulate(c,geo,mapa,middle_payload,7000.,"escalonado_320_380")
        r["contingencia_fraccion_trip"] = fraction
        reserve_sensitivity.append(r)
    idle_sensitivity = []
    for fraction in [0., .005, .01, .02, .04]:
        c = deepcopy(cfg)
        c["mision"]["fraccion_empuje_idle"] = fraction
        idle_sensitivity.append(simulate(c,geo,mapa,middle_payload,7000.,"escalonado_320_380"))
    source_manifest = {}
    for p in sorted((root/"ecuaciones").glob("*.py")):
        source_manifest[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    for p in [root/"datos/mapa_motor.csv",root/"datos/modelo_componentes.json",root/"datos/requisitos.json",
              root/"fuentes_pdf/Boeing_747_8_ACAP_Rev_E_2026.pdf"]:
        source_manifest[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    result = dict(aeronave="Boeing 747-8 Intercontinental", referencia=REF,
        entradas_fijadas=["MTOW", "OEW para aislar misión", "longitud", "envergadura", "límites de masas y fuel", "rating motor EASA"],
        entradas_auxiliares_sin_validacion=["S=554m² heredada del modelo", "SH=140m²", "SV=80m²", "t/c=.12", "taper=.28", "flecha=37.5deg", "eta_instalación=.97", "mapa alpha/TSFC sintético", "fracciones y tiempos de misión", "CLmax y coeficientes de pista", "volumen de tanques"],
        condiciones_boeing=dict(mach=.855, atmosfera="ISA", viento=0., step_climb_ft=2000., reservas="typical mission rules; detalle no publicado"),
        condiciones_ensayo=dict(mach=.85, reservas="250nmi alternativo+30min espera+3%trip+1000kg; hipótesis", sin_reservas="Sólo diagnóstico de consumo, no operación válida"),
        ws_n_m2=ws, tw_real_fijado=tw,
        componentes_ancla_oew_kg=anchor["oew_convencional_kg"],
        componentes_con_rating_easa_eta_supuesta_oew_kg=weight["oew_convencional_kg"],
        nota_oew="Reproducción del ancla, no validación independiente. Misión usa OEW publicado.",
        capacidad_geometrica_predicha_kg=geo["combustible"]["capacidad_kg"],
        volumen_geometrico_predicho_m3=geo["combustible"]["total_util_m3"],
        capacidad_publicada_kg=REF["capacidad_combustible_kg"],
        polar_crucero={k:v for k,v in polar.items() if k != "desglose_resistencia"},
        casos=rows, convergencia=convergence, sensibilidad_tsfc=sensitivities,
        sensibilidad_ascenso=climb_sensitivity, sensibilidad_reservas=reserve_sensitivity,
        sensibilidad_idle=idle_sensitivity,
        hash_ecuaciones_fuente=source_manifest,
        limites=["No se han ajustado coeficientes para hacer pasar el 747.",
                 "La curva Boeing es orientativa de planificación; no AFM ni despacho.",
                 "La diferencia no se puede atribuir exclusivamente a aero o a motor.",
                 "El rating TO EASA tiene límite de tiempo. La comparación principal usa su envelope sintética optimista; MCT usa sólo un factor SL como diagnóstico, no deck validado.",
                 "Idle=fracción del peso de referencia, no fracción del empuje motor: hipótesis importante heredada del modelo.",
                 "Un déficit de fuel se registra como diagnóstico: no representa vuelo físicamente posible.",
                 "Factibilidad exige además no necesitar aerofrenos sin dimensionar."])
    save(out/"reproduccion_747.json", result)
    write_csv(out/"comparacion_mision.csv", rows)
    write_csv(out/"convergencia.csv", convergence)
    write_csv(out/"sensibilidad_tsfc.csv", sensitivities)
    write_csv(out/"sensibilidad_ascenso.csv", climb_sensitivity)
    write_csv(out/"sensibilidad_reservas.csv", reserve_sensitivity)
    write_csv(out/"sensibilidad_idle.csv", idle_sensitivity)
    print(json.dumps(dict(ancla_oew_kg=anchor["oew_convencional_kg"],
        componentes_rating_oew_kg=weight["oew_convencional_kg"],
        tanque_modelo_kg=geo["combustible"]["capacidad_kg"],
        casos=[{k:r[k] for k in ["alcance_objetivo_nmi","perfil","reservas","margen_reserva_kg","max_ratio_empuje_requerido_disponible","max_ratio_empuje_crucero","drag_adicional_max_n","fuel_reservas_cumple"]} for r in rows]),ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
