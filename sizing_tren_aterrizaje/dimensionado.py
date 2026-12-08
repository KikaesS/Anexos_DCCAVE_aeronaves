"""Cálculos de carga, ruedas, frenos, absorción y resistencia preliminar."""
from math import cos, pi, radians, sin, sqrt

from geometria import reacciones

G = 9.80665
LBF = 4.4482216152605
PSI = 6894.757293168
IN = 0.0254
KNOT = 1852 / 3600
MPH = 0.44704
KG_PER_LB = 0.45359237


def casos_carga(cfg, unidades, casos):
    h = cfg["geometria"]["altura_cg_m"]
    giro = cfg["geometria"]["aceleracion_giro_g"]
    principal = [u["nombre"] for u in unidades if u["clase"] == "principal"]
    resultados = []

    def fila(c, nombre, nx, ny, nz, modo, verticales=None):
        peso = c["masa_kg"] * G
        verticales = verticales if verticales is not None else reacciones(
            unidades, peso, c["x_cg_m"], c["y_cg_m"], h,
            0 if modo == "coeficiente" else nx, ny, nz)
        if verticales is None:
            resultados.append(dict(caso=c["id"], tipo=nombre, masa_kg=c["masa_kg"], nx_g=nx,
                                   ny_g=ny, nz_g=nz, equilibrio=False, cargas={}))
            return
        vm = sum(verticales[n] for n in principal)
        vt = sum(verticales.values())
        cargas = {}
        for u in unidades:
            n = u["nombre"]
            z = verticales[n]
            fx = 0
            if modo == "concentrado" and n in principal:
                fx = nx * peso * z / vm if vm else 0
            elif modo == "coeficiente" and n in principal:
                fx = nx * z
            fy = ny * peso * z / vt
            cargas[n] = dict(vertical_n=z, longitudinal_n=fx, lateral_n=fy,
                             por_rueda_vertical_n=z / len(u["ruedas"]))
        resultados.append(dict(caso=c["id"], tipo=nombre, masa_kg=c["masa_kg"], nx_g=nx, ny_g=ny,
                               nz_g=nz, x_cg_m=c["x_cg_m"], y_cg_m=c["y_cg_m"],
                               equilibrio=True, cargas=cargas))

    def rodadura_frenada(c, nz):
        # El arrastre depende de la reacción vertical, que a su vez cambia
        # por la transferencia. Se resuelve el equilibrio por bisección.
        peso = G * c["masa_kg"]
        inferior, superior = 0, 0.8 * nz
        for _ in range(32):
            nx = (inferior + superior) / 2
            reacc = reacciones(unidades, peso, c["x_cg_m"], c["y_cg_m"], h, nx, 0, nz)
            if reacc is None or nx * peso > 0.8 * sum(reacc[n] for n in principal):
                superior = nx
            else:
                inferior = nx
        fila(c, "Rodadura frenada §25.493(b)(1)", inferior, 0, nz, "concentrado")
        reacc = reacciones(unidades, peso, c["x_cg_m"], c["y_cg_m"], h, 0, 0, nz)
        if reacc is not None:
            vm = sum(reacc[n] for n in principal)
            reacc_main = {n: reacc[n] * nz * peso / vm if n in principal else 0 for n in reacc}
            fila(c, "Rodadura frenada, solo principales §25.493(b)(2)", 0.8, 0, nz,
                 "coeficiente", reacc_main)

    for c in casos:
        fila(c, "Estática", 0, 0, 1, "")
        if c["fase"] == "rampa":
            fila(c, "Frenado sostenido 10 ft/s² (ACAP)", 10 * 0.3048 / G, 0, 1, "concentrado")
            fila(c, "Morro §25.733 rampa", 0.20, 0, 1, "concentrado")
            fila(c, "Frenado instantáneo (vertical estática)", 0.8, 0, 1, "coeficiente")
            fila(c, "Giro a derechas", 0, giro, 1, "")
            fila(c, "Giro a izquierdas", 0, -giro, 1, "")
            rodadura_frenada(c, 1)
        if c["fase"] == "aterrizaje":
            fila(c, "Morro §25.733 aterrizaje", 0.31, 0, 1, "concentrado")
            rodadura_frenada(c, 1.2)
    return resultados


def envolvente_por_pata(unidades, filas):
    envolventes = {}
    for u in unidades:
        valores = [(fila, fila["cargas"][u["nombre"]]) for fila in filas if fila["equilibrio"]]
        estaticas = [v for v in valores if v[0]["tipo"] == "Estática"]
        max_est = max(estaticas, key=lambda item: item[1]["vertical_n"])
        min_est = min(estaticas, key=lambda item: item[1]["vertical_n"])
        carga_max = max(valores, key=lambda item: item[1]["vertical_n"])
        envolventes[u["nombre"]] = dict(max_estatico_n=max_est[1]["vertical_n"],
                                         caso_max_estatico=max_est[0]["caso"],
                                         min_estatico_n=min_est[1]["vertical_n"],
                                         caso_min_estatico=min_est[0]["caso"],
                                         max_tierra_n=carga_max[1]["vertical_n"],
                                         caso_max_tierra=carga_max[0]["tipo"])
    return envolventes


def velocidades(cfg, masas):
    a = cfg["aerodinamica"]
    rho, s = a["densidad_kg_m3"], a["superficie_m2"]
    vsl = sqrt(2 * masas["aterrizaje"] * G / (rho * s * a["clmax_landing"]))
    rho_to = a.get("densidad_despegue_kg_m3", rho)
    vst = sqrt(2 * masas["despegue"] * G / (rho_to * s * a["clmax_to"]))
    td = a["v_toma_tas_m_s"] or vsl * a["factor_v_toma"]
    rto = a["v_rto_tas_m_s"] or vst * a["factor_v_rto"]
    vt = a["v_despegue_tas_m_s"] or vst * a["factor_v_despegue"]
    viento = a["viento_cola_m_s"]
    pesada = cfg["frenos"]["toma_pesada_m_s"]
    if min(td, rto, vt, pesada) + viento <= 0:
        raise ValueError("La velocidad inicial sobre pista debe ser positiva en cada escenario.")
    return dict(vs_l_m_s=vsl, vs_to_m_s=vst, v_toma_suelo_m_s=td + viento,
                v_rto_suelo_m_s=rto + viento, v_despegue_suelo_m_s=vt + viento,
                v_toma_pesada_suelo_m_s=pesada + viento,
                v_critica_neumatico_m_s=max(td, rto, vt, pesada) + viento)


def frenos(cfg, unidades, masas, v):
    b = cfg["frenos"]
    n = sum(len(u["ruedas"]) for u in unidades if u["frenada"])
    if n < 1 or n <= b["frenos_inoperativos"]:
        raise ValueError("Número insuficiente de ruedas frenadas para el escenario configurado.")
    casos = [
        ("Aterrizaje de diseño", masas["aterrizaje"], v["v_toma_suelo_m_s"],
         b["credito_aterrizaje"], n),
        ("Aterrizaje pesado", max(masas["aterrizaje"], b["fraccion_aterrizaje_pesado"] *
                                  masas["despegue"]), v["v_toma_pesada_suelo_m_s"],
         b["credito_aterrizaje_pesado"], n),
        ("RTO máximo preliminar", masas["despegue"], v["v_rto_suelo_m_s"],
         b["credito_rto"], n - b["frenos_inoperativos"]),
    ]
    filas = []
    for nombre, masa, velocidad, credito, activos in casos:
        energia = masa * velocidad**2 / 2
        ruedas = b["factor_rotacion_ruedas"] * energia
        frenado = energia * (1 - credito) + ruedas
        pico = frenado * b["factor_desigualdad"] / activos
        filas.append(dict(caso=nombre, masa_kg=masa, v_suelo_m_s=velocidad, energia_avion_j=energia,
                          energia_frenos_j=frenado, frenos_activos=activos, pico_por_freno_j=pico))
    gobernante = max(filas, key=lambda c: c["pico_por_freno_j"])
    calor_util = b["cp_j_kg_k"] * b["delta_t_k"] * b["utilizacion_termica"]
    masa_stack = gobernante["pico_por_freno_j"] / calor_util
    return dict(casos=filas, gobernante=gobernante["caso"], masa_termica_min_kg=masa_stack,
                volumen_termico_min_m3=masa_stack / b["densidad_material_kg_m3"],
                energia_requerida_por_freno_j=gobernante["pico_por_freno_j"],
                energia_freno_catalogo_j=b["energia_freno_catalogo_mj"] * 1e6
                if b["energia_freno_catalogo_mj"] is not None else None)


def rueda_a_si(fila):
    datos = dict(fila)
    for nuevo, original, escala in (
        ("carga_nominal_n", "carga_lb", LBF), ("velocidad_m_s", "velocidad_mph", MPH),
        ("presion_nominal_pa", "presion_psi", PSI), ("dia_max_m", "diametro_max_in", IN),
        ("ancho_max_m", "ancho_max_in", IN), ("radio_cargado_m", "radio_cargado_in", IN),
        ("diametro_nominal_m", "diametro_nominal_in", IN), ("llanta_m", "llanta_in", IN),
    ):
        datos[nuevo] = fila[original] * escala
    return datos


def seleccionar_ruedas(cfg, unidades, filas, catalogo, v, freno):
    reg = cfg["ruedas"]
    tabla = [rueda_a_si(f) for f in catalogo]
    resultados = {}
    for clase in ("morro", "principal"):
        reglas = reg[clase]
        fuerzas = []
        for f in filas:
            if not f["equilibrio"]:
                continue
            for u in unidades:
                if u["clase"] != clase:
                    continue
                carga = f["cargas"][u["nombre"]]["por_rueda_vertical_n"]
                if f["tipo"] == "Estática":
                    factor = 1.07 if clase == "principal" and len(u["ruedas_y_m"]) > 1 else 1
                elif clase == "morro" and f["tipo"].startswith("Morro §"):
                    factor = 1 / 1.5
                else:
                    continue
                fuerzas.append((carga * factor, f["caso"], f["tipo"], u["nombre"]))
        base, caso, tipo, pata = max(fuerzas)
        objetivo = base * reg["factor_crecimiento"] * reg["factor_superficie"]
        candidatos = []
        for t in tabla:
            if t["id"] not in reglas["candidatos"]:
                continue
            p_uso = reglas["presion_operativa_psi"]
            p_uso = t["presion_nominal_pa"] if p_uso is None else p_uso * PSI
            # Sin curvas carga/presión, la capacidad tabulada queda asociada
            # a su presión nominal. La presión operativa se usa en la huella.
            radio_ext = (t["llanta_m"] / 2 - cfg["frenos"]["margen_radial_llanta_m"])
            radio_int = radio_ext * cfg["frenos"]["fraccion_radio_interior"]
            volumen = (pi * (radio_ext**2 - radio_int**2) * cfg["frenos"]["largo_stack_m"] *
                       cfg["frenos"]["fraccion_volumen_stack"]) if radio_ext > 0 else 0
            freno_cabe = clase != "principal" or volumen >= freno["volumen_termico_min_m3"]
            limites = dict(carga=t["carga_nominal_n"] >= objetivo,
                           velocidad=t["velocidad_m_s"] >= v["v_critica_neumatico_m_s"],
                           presion_max=p_uso <= t["presion_nominal_pa"] + 1e-8,
                           llanta=t["llanta_m"] >= reglas["llanta_min_in"] * IN - 1e-8,
                           volumen_freno=freno_cabe)
            candidatos.append(dict(t, criterios=limites, elegible=all(limites.values()),
                                   volumen_stack_m3=volumen,
                                   longitud_stack_min_m=(freno["volumen_termico_min_m3"] *
                                                         cfg["frenos"]["largo_stack_m"] / volumen)
                                   if volumen > 0 and clase == "principal" else None,
                                   presion_operativa_pa=p_uso,
                                   presion_inferior_nominal=p_uso < t["presion_nominal_pa"] - 1,
                                   margen_nominal_n=t["carga_nominal_n"] - objetivo))
        orden = sorted(candidatos, key=lambda t: (t["dia_max_m"], t["ancho_max_m"],
                                                 t["presion_nominal_pa"], t["id"]))
        elegido = next((t for t in orden if t["elegible"]), None)
        fisico = elegido
        if elegido is None and orden:
            fisico = max(orden, key=lambda t: (t["carga_nominal_n"], t["velocidad_m_s"]))
        estatico = max(f["cargas"][u["nombre"]]["por_rueda_vertical_n"]
                       for f in filas if f["tipo"] == "Estática" and f["equilibrio"]
                       for u in unidades if u["clase"] == clase)
        estimado_tema7 = None
        if clase == "principal":
            lb = estatico / LBF
            estimado_tema7 = dict(diametro_m=IN * 1.63 * lb**0.315, ancho_m=IN * 0.1043 * lb**0.480)
        huella = None
        if fisico:
            d, w = fisico["diametro_nominal_m"], fisico["ancho_max_m"]
            flecha = d / 2 - fisico["radio_cargado_m"]
            huella = dict(rueda_id=fisico["id"], carga_estatica_n=estatico,
                          aproximada_m2=estatico / fisico["presion_operativa_pa"],
                          geometrica_tema7_m2=2.3 * w * flecha, flecha_nominal_m=flecha)
        factor_maximo = (elegido["carga_nominal_n"] / (base * reg["factor_superficie"])
                         if elegido else None)
        resultados[clase] = dict(minimo_base_n=base, minimo_con_margenes_n=objetivo,
                                 factor_crecimiento_nominal_maximo=factor_maximo,
                                 estimado_tema7=estimado_tema7,
                                 caso=caso, tipo=tipo, pata=pata,
                                 candidato=elegido, modelo_geometrico=fisico, lista=orden, huella=huella)
    return resultados


def amortiguadores(cfg, unidades, masas, env, ruedas):
    o = cfg["amortiguadores"]
    resultados = {}
    for clase in ("principal", "morro"):
        t = ruedas[clase]["huella"]
        deflexion = t["flecha_nominal_m"] if t else o["deflexion_respaldo_m"][clase]
        eta_o, eta_t = o["eficiencia_oleo"], o["eficiencia_rueda"]
        familia = [u for u in unidades if u["clase"] == clase]
        p_lim = o["presion_pico_psi"] * PSI
        ang = radians(cfg["geometria"]["inclinacion_pata_deg"])
        if clase == "principal":
            impactos = []
            for id_, masa, velocidad, n, lift in (
                ("Límite MLW 10 ft/s", masas["aterrizaje"], 3.048, o["factor_reaccion_limite"], o["lift_limite"]),
                ("Límite MTOW 6 ft/s", masas["despegue"], 1.8288, o["factor_reaccion_limite"], o["lift_limite"]),
                ("Reserva MLW 12 ft/s", masas["aterrizaje"], 3.6576, o["factor_reaccion_reserva"], o["lift_reserva"]),
            ):
                denominador = n * eta_o - (1 - lift)
                if denominador <= 0:
                    raise ValueError("El trabajo neto del amortiguador resulta no positivo.")
                neto_rueda = (n * eta_t - (1 - lift)) * deflexion
                vertical_min = max(0, (velocidad**2 / (2 * G) - neto_rueda) / denominador)
                impactos.append(dict(caso=id_, masa_kg=masa, v_vertical_m_s=velocidad,
                                     energia_vertical_j=masa * velocidad**2 / 2,
                                     lift_fraccion=lift, factor_reaccion=n,
                                     fuerza_total_pico_n=n * masa * G,
                                     carrera_teorica_m=vertical_min / cos(ang)))
            carrera = max(o["carrera_min_m"], max(r["carrera_teorica_m"] for r in impactos) +
                          o["margen_carrera_m"])
            for r in impactos:
                peso = r["masa_kg"] * G
                desc = carrera * cos(ang) + deflexion
                cap = r["fuerza_total_pico_n"] * (eta_o * carrera * cos(ang) + eta_t * deflexion)
                req = r["energia_vertical_j"] + peso * (1 - r["lift_fraccion"]) * desc
                r.update(capacidad_aproximada_j=cap, energia_total_j=req, margen_energia_j=cap - req)
        else:
            carrera = max(o["carrera_min_m"], o["relacion_carrera_morro"] *
                          resultados["principal"]["carrera_m"])
            impactos = []

        fuerza_est = max(env[u["nombre"]]["max_estatico_n"] for u in familia)
        if clase == "principal":
            # Reparto de un grupo principal en función de sus rigideces. El
            # factor asimétrico representa la fracción efectiva sobre un lado.
            total_k = sum(u["rigidez_rel"] for u in familia)
            max_k = max(u["rigidez_rel"] for u in familia)
            pico_lim = max(r["fuerza_total_pico_n"] for r in impactos[:2]) * max_k / total_k
            pico_res = impactos[-1]["fuerza_total_pico_n"] * max_k / total_k
            pico = max(pico_lim * o["factor_asimetria_local"], pico_res)
        else:
            pico_lim = max(env[u["nombre"]]["max_tierra_n"] for u in familia)
            pico_res = None
            pico = pico_lim
        d_tema = sqrt(4 * (fuerza_est if clase == "principal" else pico) /
                      (pi * o["presion_tema7_psi"] * PSI))
        d = max(d_tema, sqrt(4 * pico / (pi * p_lim * cos(ang))))
        area = pi * d**2 / 4
        f0 = fuerza_est / cos(ang)
        p_est = f0 / area
        pol = o["exponente_gas"]
        s_est = cfg["geometria"]["fraccion_compresion_estatica"] * carrera
        p_comp = f0 * o["relacion_gas_comp_est"] / area
        v_est = area * (carrera - s_est) / (1 - (p_est / p_comp)**(1 / pol))
        v_ext = v_est + area * s_est
        curva = []
        for i in range(21):
            stroke = i * carrera / 20
            presion = p_est * (v_est / (v_ext - area * stroke))**pol
            curva.append(dict(carrera_m=stroke, presion_pa=presion, fuerza_gas_n=presion * area))
        resultados[clase] = dict(carrera_m=carrera, flexion_neumatico_m=deflexion,
                                 longitud_oleo_m=2.5 * carrera, compresion_estatica_m=s_est,
                                 impacto=impactos, carga_estatica_max_n=fuerza_est,
                                 axial_pico_diseno_n=pico / cos(ang), pico_lim_simetrico_n=pico_lim,
                                 pico_res_simetrico_n=pico_res, diametro_tema7_m=d_tema,
                                 diametro_interior_m=d, diametro_exterior_base_m=1.3 * d,
                                 p_estatica_pa=p_est, p_gas_comprimido_pa=p_comp,
                                 p_limite_pa=p_lim, volumen_gas_ext_m3=v_ext, curva_gas=curva)
    return resultados


def estructura(cfg, unidades, filas, oleo):
    e = cfg["estructura"]
    n_ult = e["factor_ultimo"]
    resultados = {}
    for clase, mod in oleo.items():
        familia = [u for u in unidades if u["clase"] == clase]
        longitud = max(u["longitud_pata_m"] for u in familia)
        max_cargas = []
        for f in filas:
            if f["equilibrio"]:
                for u in familia:
                    c = f["cargas"][u["nombre"]]
                    horiz = sqrt(c["longitudinal_n"]**2 + c["lateral_n"]**2)
                    fz = c["vertical_n"]
                    max_cargas.append((f["tipo"], fz, horiz))
        carga_impacto = mod["pico_lim_simetrico_n"]
        if clase == "principal":
            max_cargas.extend([
                ("Toma con arrastre, hipótesis §25.479", carga_impacto,
                 e["fraccion_arrastre_toma"] * carga_impacto),
                ("Toma asimétrica simplificada", carga_impacto *
                 cfg["amortiguadores"]["factor_asimetria_local"], 0),
                ("Deriva §25.479(d), pantalla", 0.75 * carga_impacto,
                 0.75 * carga_impacto * sqrt(0.4**2 + 0.25**2)),
                ("Lateral §25.485, lado interior", 0.5 * carga_impacto,
                 0.5 * e["lateral_rel_principal"] * carga_impacto),
            ])
        else:
            max_cargas.append(("Dirección §25.499(a), pantalla", mod["carga_estatica_max_n"],
                               e["lateral_rel_morro"] * mod["carga_estatica_max_n"]))
        radio_i = mod["diametro_interior_m"] / 2
        radio_o = mod["diametro_exterior_base_m"] / 2
        ang = radians(cfg["geometria"]["inclinacion_pata_deg"])
        brazo = longitud * e["fraccion_brazo_libre"]
        verificacion = []
        # Mantener el diámetro hidráulico y aumentar el espesor hasta el tope.
        for i in range(e["incrementos_pared"] + 1):
            r = radio_o + i * e["paso_pared_m"]
            area = pi * (r*r - radio_i*radio_i)
            inercia = pi * (r**4 - radio_i**4) / 4
            pandeo = pi*pi * e["modulo_young_pa"] * inercia / (e["factor_longitud_pandeo"]*brazo)**2
            presion = max(mod["p_limite_pa"], mod["p_gas_comprimido_pa"])
            hoop = presion * (r*r + radio_i*radio_i) / (r*r - radio_i*radio_i)
            verificacion = []
            for nombre, fz, fxy in max_cargas:
                axial = n_ult * (fz * cos(ang) + fxy * sin(ang))
                transversal = n_ult * (fxy * cos(ang) + fz * sin(ang))
                momento = transversal * brazo + axial * e["excentricidad_m"]
                flexion = momento * r / inercia
                sigma = axial/area + flexion
                tau = 2 * transversal / area
                # Uso conservador de signos opuestos para axial y circunferencial.
                vm = sqrt(sigma*sigma + hoop*hoop + sigma*hoop + 3*tau*tau)
                utilizacion = max(vm / e["admisible_ultimo_pa"], axial / pandeo)
                verificacion.append(dict(caso=nombre, axial_ultimo_n=axial, momento_ultimo_nm=momento,
                                         vm_pa=vm, pandeo_euler_n=pandeo, utilizacion=utilizacion))
            peor = max(verificacion, key=lambda f: f["utilizacion"])
            if peor["utilizacion"] <= 1:
                break
        resultados[clase] = dict(diametro_exterior_m=2*r, espesor_m=r-radio_i,
                                 utilizacion_max=peor["utilizacion"], caso_gobernante=peor["caso"],
                                 casos=verificacion)
    return resultados


def masa_raymer(cfg, unidades, masas, v):
    w = masas["aterrizaje"] / KG_PER_LB
    nl = cfg["amortiguadores"]["factor_reaccion_limite"] * cfg["estructura"]["factor_ultimo"]
    principal = [u for u in unidades if u["clase"] == "principal"]
    morro = [u for u in unidades if u["clase"] == "morro"]
    lm = sum(u["longitud_pata_m"] for u in principal) / len(principal) / IN
    ln = max(u["longitud_pata_m"] for u in morro) / IN
    nmw = sum(len(u["ruedas"]) for u in principal)
    nnw = sum(len(u["ruedas"]) for u in morro)
    vm = v["vs_l_m_s"] / KNOT
    mm = 0.0106 * w**0.888 * nl**0.25 * lm**0.4 * nmw**0.321 * len(principal)**(-0.5) * vm**0.1
    mn = 0.032 * w**0.646 * nl**0.2 * ln**0.5 * nnw**0.45
    return dict(principal_kg=mm*KG_PER_LB, morro_kg=mn*KG_PER_LB, total_kg=(mm+mn)*KG_PER_LB,
                porcentaje_mtow=100 * (mm+mn)*KG_PER_LB/masas["despegue"],
                mlw_lb=w, longitud_principal_in=lm, longitud_morro_in=ln, nl_ultimo=nl, vs_l_kt=vm)


def pavimento(cfg, ruedas, masas):
    p = cfg["pavimento"]
    datos = {}
    for clase, r in ruedas.items():
        t = r["modelo_geometrico"]
        datos[clase] = dict(huella=r["huella"], presion_operativa_pa=t["presion_operativa_pa"] if t else None)
    acr = p.get("acr_aplicable")
    pcr = p.get("pcr")
    max_pres = p.get("presion_limite_mpa")
    return dict(**datos, acr=acr, pcr=pcr, descripcion=p["descripcion"],
                masa_contraste_kg=masas["rampa"], presion_limite_mpa=max_pres,
                margen_acr_pcr=pcr-acr if pcr is not None and acr is not None else None,
                margen_presion_mpa=min((max_pres - d["presion_operativa_pa"]/1e6 for d in datos.values()
                                        if d["presion_operativa_pa"] is not None), default=None)
                if max_pres is not None else None)
