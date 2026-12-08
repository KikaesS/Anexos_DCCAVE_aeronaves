"""Breguet y misión con crucero/espera integrados por RK4.

El MTOW se define al soltar frenos. Taxi previo se contabiliza aparte en rampa.
Las fracciones de despegue/ascenso/descenso proceden del CSV de hipótesis.
"""
import math
from copy import deepcopy
from .atmosfera import isa, G
from .aerodinamica import factor_inducido, polar
from .propulsion import gasto_combustible_kg_s


class DisparoInviable(ValueError):
    """El disparo no encontró reservas dentro de su dominio físico local.

    No implica inexistencia de un diseño con otra geometría de referencia.
    Conserva la excepción física, estado, bracket y ensayos sin parsear texto.
    """
    def __init__(self,mensaje,*,causa,intervalo_combustible_kg=None,
                 residuo_combustible_kg=None,ensayos=None):
        super().__init__(mensaje)
        self.codigo='limite_fisico_ascenso'
        self.causa_codigo=causa.codigo
        self.estado=deepcopy(causa.estado)
        self.intervalo_combustible_kg=intervalo_combustible_kg
        self.residuo_combustible_kg=residuo_combustible_kg
        self.ensayos=deepcopy(ensayos or [])


def breguet_crucero(r_m, v_m_s, ld, tsfc_h):
    if r_m < 0 or min(v_m_s, ld, tsfc_h) <= 0:
        raise ValueError("Breguet: alcance no negativo y V, L/D, cT positivos")
    return math.exp(-r_m * tsfc_h / (3600*v_m_s*ld))


def breguet_espera(t_s, ld, tsfc_h):
    if t_s < 0 or min(ld, tsfc_h) <= 0:
        raise ValueError("Breguet: tiempo no negativo y L/D, cT positivos")
    return math.exp(-t_s*tsfc_h/(3600*ld))


def integrar_nivelado(m_in, area, h, mach, t_s, cd0, k, mapa, dt_max=60):
    """dm/dt=-cT*D/g; D=q*S*(CD0+k*(m*g/qS)²), RK4.

    Altitud, Mach y polar constantes en cada tramo; masa y L/D variables.
    No incluye aceleración ni ascenso. El empuje requerido se guarda para
    contrastarlo después con el dimensionamiento de motores.
    """
    atm = isa(h)
    v = mach*atm["a_m_s"]
    if min(m_in, area, v, dt_max) <= 0 or t_s < 0:
        raise ValueError("Entrada inválida para integración de misión")
    q = 0.5*atm["rho_kg_m3"]*v*v
    alpha, tsfc = mapa.evaluar(h, mach)
    def deriv(m):
        cd, _ = polar(m*G/(q*area), cd0, k)
        return -gasto_combustible_kg_s(tsfc, q*area*cd)
    n = max(1, math.ceil(t_s/dt_max))
    dt = t_s/n
    m = m_in
    for _ in range(n):
        a = deriv(m)
        b = deriv(m+dt*a/2)
        c = deriv(m+dt*b/2)
        d = deriv(m+dt*c)
        m += dt*(a+2*b+2*c+d)/6
        if m <= 0:
            raise ValueError("La misión agotó la masa de la aeronave")
    cl = ((m_in+m)/2)*G/(q*area)
    _, ld = polar(cl, cd0, k)
    drag_max = max(q*area*polar(mi*G/(q*area), cd0, k)[0] for mi in (m_in, m))
    return m, {"velocidad_m_s": v, "ld_medio_representativo": ld, "alpha": alpha,
               "tsfc_h_inv": tsfc, "empuje_max_requerido_n": drag_max}


def calcular_mision(m0, ws, cfg, segmentos, mapa):
    aero, req = cfg["aerodinamica"], cfg["mision"]
    area = m0*G/ws
    k = factor_inducido(aero["ar"], aero["e"])
    m, trip_end = m0, None
    logs = []
    cruise_states = []
    total_range = 0.0
    for seg in segmentos:
        before = m
        detail = {}
        r_m, t_s = 0.0, 0.0
        if seg["tipo"] == "fraccion":
            f = float(seg["valor"])
            if not 0 < f <= 1:
                raise ValueError(f"Fracción inválida en {seg['nombre']}")
            m *= f
        elif seg["tipo"] in {"crucero", "alternativo", "espera"}:
            h = float(seg["altitud_m"])
            mach = float(seg["mach"]) if seg["mach"] else req["mach_crucero"]
            v = mach*isa(h)["a_m_s"]
            if seg["tipo"] == "crucero":
                r_m = req["alcance_nmi"]*1852*float(seg["valor"])
                total_range += r_m
                t_s = r_m/v
            elif seg["tipo"] == "alternativo":
                r_m = req["alternativo_nmi"]*1852
                t_s = r_m/v
            else:
                t_s = req["espera_min"]*60
            m, detail = integrar_nivelado(m, area, h, mach, t_s, aero["cd0"], k, mapa, req["paso_integracion_s"])
            cruise_states.extend([{"h": h, "mach": mach, "beta": mi/m0, "segmento": seg["nombre"]} for mi in (before, m)])
        else:
            raise ValueError(f"Tipo de segmento desconocido: {seg['tipo']}")
        if seg["grupo"] == "mision":
            trip_end = m
        logs.append({"segmento": seg["nombre"], "grupo": seg["grupo"], "tipo": seg["tipo"],
                     "masa_inicio_kg": before, "masa_fin_kg": m, "combustible_kg": before-m,
                     "fraccion": m/before, "beta_fin": m/m0, "alcance_m": r_m,
                     "duracion_s": t_s, **detail})
    if trip_end is None or abs(total_range-req["alcance_nmi"]*1852) > 1e-5:
        raise ValueError("La suma de fracciones de alcance de crucero debe ser 1")
    trip_fuel = m0-trip_end
    reserve = trip_end-m
    contingency = req["contingencia_fraccion_trip"]*trip_fuel
    if not 0 <= req["contingencia_fraccion_trip"] <= 0.3:
        raise ValueError("Contingencia fuera de [0,0.3]")
    fuel = trip_fuel+reserve+contingency
    if fuel >= m0:
        raise ValueError("Combustible requerido >= MTOW")
    return {"combustible_vuelo_kg": fuel, "trip_kg": trip_fuel, "reserva_segmentos_kg": reserve,
            "contingencia_kg": contingency, "masa_destino_kg": trip_end,
            "masa_final_reservas_kg": m, "fraccion_combustible": fuel/m0,
            "combustible_rampa_kg": fuel+req["taxi_previo_kg"],
            "masa_rampa_kg": m0+req["taxi_previo_kg"], "segmentos": logs,
            "estados_nivelados": cruise_states}


def calcular_mision_4(m0, ws, cfg, segmentos, mapa, *, masa_seca_kg=None,
                     capacidad_combustible_kg=None, masa_max_vuelo_kg=None,
                     combustible_inicial_kg=None, comprobar_limites=True,
                     permitir_deficit_diagnostico=False):
    """Misión multitramos y disparo de combustible inicial, con transferencia.

    m0 define la referencia geométrica S=m0*g/(W0/S). La masa de despegue
    física es masa_seca+fuel_initial y se devuelve para cerrar el solver.
    El disparo impone reserva final absoluta + contingencia del consumo trip,
    además de combustible no negativo y reserva antes de cada contacto.
    Alternativo/espera, cuando existen, se vuelan explícitamente después del
    destino; no se añaden otra vez como reserva final. Un combustible inicial
    fijo permite auditar fallo de contacto sin cambiar la carga nominal.
    comprobar_limites=False es EXCLUSIVAMENTE una evaluación interna del
    cierre: difiere volumen/masa máxima y no declara factibilidad global.
    perfil_ascenso=energia_disponible calcula duración de ascenso/step con
    empuje disponible; prescrito conserva las duraciones del CSV. Cuando se
    indica alcance total al destino, el modo energía recierra el crucero en
    cada ensayo de combustible e informa el residual de distancia.
    """
    from .trayectoria import integrar_trayectoria
    from .ascenso_energia import integrar_ascenso_energia,AscensoInviable
    from .reabastecimiento import numero, plan_contacto
    if masa_seca_kg is None or masa_seca_kg <= 0:
        raise ValueError("Misión 4 requiere masa_seca_kg=OEW+payload positiva")
    if min(m0, ws) <= 0:
        raise ValueError("MTOW y W/S deben ser positivos")
    has_contacts = any(s["tipo"] == "reabastecimiento" for s in segmentos)
    if comprobar_limites and has_contacts and (capacidad_combustible_kg is None or masa_max_vuelo_kg is None):
        raise ValueError("Reabastecimiento requiere capacidad y masa máxima en vuelo explícitas")
    if capacidad_combustible_kg is not None and capacidad_combustible_kg <= 0:
        raise ValueError("Capacidad de combustible debe ser positiva")
    if comprobar_limites and masa_max_vuelo_kg is not None and masa_max_vuelo_kg <= masa_seca_kg:
        raise ValueError("Masa máxima en vuelo no admite combustible")
    req = cfg["mision"]
    climb_profile=req.get('perfil_ascenso','prescrito')
    if climb_profile not in ('prescrito','energia_disponible'):
        raise ValueError('perfil_ascenso debe ser prescrito o energia_disponible')
    target_range=req.get('alcance_total_destino_nmi',req.get('alcance_transporte_objetivo_nmi'))
    dynamic_range=target_range is not None and (climb_profile=='energia_disponible' or 'alcance_total_destino_nmi' in req)
    if target_range is not None and (not math.isfinite(float(target_range)) or float(target_range)<=0):
        raise ValueError('Alcance total al destino debe ser positivo y finito')
    target_distance=float(target_range)*1852 if dynamic_range else None
    range_tolerance=req.get('tolerancia_alcance_m',.5)
    if dynamic_range and (not math.isfinite(range_tolerance) or range_tolerance<=0):
        raise ValueError('Tolerancia de alcance debe ser positiva y finita')
    contingency_fraction = req.get("contingencia_fraccion_trip", 0.0)
    reserve_final = req.get("reserva_final_kg", req.get("reserva_final_min_kg", 0.0))
    if not 0 <= contingency_fraction <= 0.3 or reserve_final < 0:
        raise ValueError("Reserva final/contingencia inválida")
    area = m0*G/ws
    aero_cache = {}  # Geometría fija dentro del disparo; invalida en cada llamada.
    ascent_cache = {}  # Sólo resultados sin estados y con entradas idénticas.
    taxi = req.get("taxi_previo_kg", 0.0)
    tolerance = max(0.01, req.get("tolerancia_combustible_kg", 0.05))
    seen_reserve = False
    range_fraction = 0.0
    for seg in segmentos:
        if seg["grupo"] not in {"mision", "reserva"}:
            raise ValueError("Grupo debe ser mision o reserva")
        if seg["grupo"] == "reserva":
            seen_reserve = True
        elif seen_reserve:
            raise ValueError("Reservas deben ir después del destino")
        if seg["tipo"] == "crucero":
            range_fraction += numero(seg, "valor")
    if abs(range_fraction-1.0) > 1e-8:
        raise ValueError("Fracciones del alcance de crucero deben sumar 1")
    if dynamic_range and abs(sum(numero(s,'valor') for s in segmentos if s['grupo']=='mision' and s['tipo']=='crucero')-1)>1e-8:
        raise ValueError('El cierre de alcance al destino requiere fracciones de crucero de misión que sumen1; reservas separadas')

    def simular_perfil(fuel0, guardar=False,cruise_distance=None):
        mass = masa_seca_kg+fuel0
        initial_mass = mass
        logs, events, states, level_states = [], [], [], []
        consumed = received = gross_received = trip_consumed = 0.0
        destination_mass = destination_fuel = None
        destination_time = None
        destination_distance=0.
        time = distance = 0.0
        min_margin = fuel0
        max_fuel = fuel0+taxi  # Capacidad al cargar combustible de rampa.
        max_mass = mass
        h_previous = cfg.get("aeropuerto", {}).get("altitud_m", 0.0)
        previous_path_end = None
        previous_rating,elapsed_rating=None,0.
        for seg in segmentos:
            name, kind = seg["nombre"], seg["tipo"]
            before = mass
            fuel_before = before-masa_seca_kg
            duration = segment_range = net = gross = 0.0
            detail = {}
            if kind == "fraccion":
                fraction = numero(seg, "valor", 1.0)
                if not 0 < fraction <= 1:
                    raise ValueError("Fracción de masa debe estar en (0,1]")
                mass *= fraction
                detail["metodo"] = "fracción legado, sin trayectoria"
                previous_path_end = None
            else:
                h0 = numero(seg, "altitud_m", h_previous)
                h1 = numero(seg, "altitud_fin_m", h0)
                mach0 = numero(seg, "mach", req["mach_crucero"])
                mach1 = numero(seg, "mach_fin", mach0)
                if kind in {'crucero','alternativo','espera','reserva_tiempo'} and (h1!=h0 or mach1!=mach0):
                    raise ValueError(f'{name}: tramo nivelado exige altitud y Mach constantes; usar trayectoria para la transición')
                if previous_path_end is not None:
                    if abs(h0-previous_path_end[0]) > 1e-5 or abs(mach0-previous_path_end[1]) > 1e-7:
                        raise ValueError(f"{name}: discontinuidad de altitud/Mach; añadir trayectoria de transición")
                v = mach0*isa(h0)["a_m_s"]
                contact = None
                energy_climb=climb_profile=='energia_disponible' and kind in ('ascenso','step_climb')
                if kind == "crucero":
                    segment_range = (req["alcance_nmi"]*1852 if cruise_distance is None else cruise_distance)*numero(seg, "valor")
                    duration = segment_range/v
                elif kind == "alternativo":
                    segment_range = req["alternativo_nmi"]*1852
                    duration = segment_range/v
                elif kind == "espera":
                    duration = numero(seg, "duracion_s", req.get("espera_min", 0)*60)
                elif kind == 'reserva_tiempo':
                    if seg['grupo']!='reserva' or destination_time is None:
                        raise ValueError('Reserva por tiempo requiere un destino del grupo mision previo')
                    fraction=numero(seg,'valor',req.get('reserva_tiempo_fraccion',0.))
                    if not 0<=fraction<=.3:raise ValueError('Fracción temporal fuera de[0,.3]')
                    duration=fraction*destination_time
                elif kind in {"ascenso", "descenso", "step_climb", "trayectoria"}:
                    duration = numero(seg, "duracion_s",0.)
                    if duration <= 0 and not energy_climb:
                        raise ValueError(f"{name}: duración de trayectoria debe ser positiva")
                    if kind in {"ascenso", "step_climb"} and h1 <= h0:
                        raise ValueError(f"{name}: ascenso requiere altitud final mayor")
                    if kind == "descenso" and h1 >= h0:
                        raise ValueError(f"{name}: descenso requiere altitud final menor")
                elif kind == "reabastecimiento":
                    if h1 != h0 or mach1 != mach0:
                        raise ValueError("Contacto se prescribe nivelado a Mach constante")
                    contact = plan_contacto(seg, cfg)
                    duration = contact["duracion_s"]
                    min_margin = min(min_margin, fuel_before-contact["reserva_min_precontacto_kg"])
                    net, gross = contact["neto_kg"], contact["bruto_kg"]
                else:
                    raise ValueError(f"Tipo de segmento desconocido: {kind}")
                operating=int(seg['motores_operativos']) if seg.get('motores_operativos') not in (None,'') else None
                if energy_climb:
                    fraction=numero(seg,'fraccion_empuje',req.get('fraccion_empuje_ascenso',.94))
                    rating=seg.get('rating_motor') or cfg['propulsion'].get('rating_ascenso','max_continuo')
                    configuration=seg.get('configuracion') or 'clean'
                    key=(before,h0,h1,mach0,mach1,fraction,rating,configuration,kind,operating,previous_rating,elapsed_rating)
                    if not guardar and key in ascent_cache:
                        mass,detail=deepcopy(ascent_cache[key])
                    else:
                        mass,detail=integrar_ascenso_energia(before,area,h0,h1,mach0,mach1,cfg,mapa,
                            fraccion_empuje=fraction,rating_motor=rating,configuracion=configuration,
                            guardar=guardar,masa_referencia_kg=m0,cache_aerodinamica=aero_cache,
                            tipo_segmento=kind,motores_operativos=operating,
                            rating_anterior=previous_rating,tiempo_rating_inicial_s=elapsed_rating)
                        if not guardar:ascent_cache[key]=(mass,deepcopy(detail))
                    duration=detail['duracion_s']
                else:
                    mass, detail = integrar_trayectoria(before, area, h0, h1, mach0, mach1,
                        duration, cfg, mapa, tasa_neta_kg_s=contact["tasa_neta_kg_s"] if contact else 0.0,
                        duracion_transferencia_s=contact["duracion_transferencia_s"] if contact else 0.0,
                        guardar=guardar, masa_referencia_kg=m0, cache_aerodinamica=aero_cache,
                        en_contacto=contact is not None,tipo_segmento=kind,motores_operativos=operating,
                        rating_motor=seg.get('rating_motor') or None,
                        rating_anterior=previous_rating,tiempo_rating_inicial_s=elapsed_rating)
                previous_rating=detail.get('rating_final')
                if kind=='reserva_tiempo':detail['base_tiempo_hasta_destino_s']=destination_time
                elapsed_rating=detail.get('tiempo_rating_final_s',0.)
                min_margin = min(min_margin, detail.pop("masa_min_subpasos_kg")-masa_seca_kg)
                max_mass = max(max_mass, detail.pop("masa_max_subpasos_kg"))
                max_fuel = max(max_fuel, max_mass-masa_seca_kg)
                for st in detail.pop("estados"):
                    fuel = st["masa_kg"]-masa_seca_kg
                    min_margin = min(min_margin, fuel)
                    max_fuel = max(max_fuel, fuel)
                    max_mass = max(max_mass, st["masa_kg"])
                    if guardar:
                        st.update(beta=st["masa_kg"]/m0, segmento=name, tipo=kind,
                                  grupo=seg["grupo"], combustible_kg=fuel,
                                  tiempo_s=time+st["tiempo_local_s"])
                        states.append(st)
                        if h0 == h1 and mach0 == mach1:
                            level_states.append(st)
                detail["ld_medio_representativo"] = (states[-1]["ld"] if guardar and states else None)
                if contact:
                    events.append({"segmento": name, "tiempo_inicio_s": time, **contact,
                                   "combustible_antes_kg": fuel_before,
                                   "combustible_despues_kg": mass-masa_seca_kg,
                                   "consumido_contacto_kg": before+net-mass})
                h_previous = h1
                previous_path_end = (h1, mach1)
            burn = before+net-mass
            consumed += burn
            received += net
            gross_received += gross
            fuel_after = mass-masa_seca_kg
            min_margin = min(min_margin, fuel_after)
            max_fuel = max(max_fuel, fuel_after)
            max_mass = max(max_mass, mass)
            if seg["grupo"] == "mision":
                trip_consumed += burn
                destination_mass, destination_fuel = mass, fuel_after
                destination_distance=distance+detail.get('alcance_horizontal_m',segment_range)
                destination_time=time+duration
            logs.append({"segmento": name, "grupo": seg["grupo"], "tipo": kind,
                "masa_inicio_kg": before, "masa_fin_kg": mass,
                "combustible_kg": burn, "combustible_recibido_kg": net,
                "combustible_recibido_bruto_kg": gross,
                "combustible_inicio_kg": fuel_before, "combustible_fin_kg": fuel_after,
                "fraccion": mass/before, "beta_fin": mass/m0, "alcance_m": segment_range,
                "duracion_s": duration, **detail})
            time += duration
            distance += detail.get("alcance_horizontal_m", segment_range)
        if destination_mass is None:
            raise ValueError("Misión necesita segmentos del grupo mision")
        final_fuel = mass-masa_seca_kg
        contingency = contingency_fraction*trip_consumed
        residual = min(min_margin, final_fuel-reserve_final-contingency)
        return {"residual": residual, "fuel_final": final_fuel, "consumed": consumed,
                "received": received, "gross_received": gross_received, "contingency": contingency,
                "trip_consumed": trip_consumed, "destination_mass": destination_mass,
                "destination_fuel": destination_fuel, "max_fuel": max_fuel,
                "max_mass": max_mass, "mass_final": mass, "initial_mass": initial_mass,
                "logs": logs, "events": events, "states": states, "levels": level_states,
                "time": time, "distance": distance, "min_margin": min_margin,
                "destination_distance":destination_distance}

    cruise_seed=min(target_distance,max(0.,req['alcance_nmi']*1852)) if dynamic_range else None
    def simular(fuel0,guardar=False):
        nonlocal cruise_seed
        if not dynamic_range:return simular_perfil(fuel0,guardar)
        cruise=cruise_seed
        previous=None;low_range=0.;high_range=target_distance
        for range_iteration in range(1,31):
            trial=simular_perfil(fuel0,False,cruise)
            destination=trial['destination_distance']
            error=target_distance-destination
            if abs(error)<=range_tolerance:
                final=simular_perfil(fuel0,guardar,cruise) if guardar else trial
                final['cruise_distance']=cruise
                final['range_iterations']=range_iteration
                cruise_seed=cruise
                return final
            if error>0:low_range=max(low_range,cruise)
            else:high_range=min(high_range,cruise)
            # Secante desde la segunda evaluación; si sale del bracket,
            # usar la corrección de distancia o bisección. La tolerancia de
            # cierre no cambia y el warm start nunca se publica sin verificar.
            candidate=cruise+error
            if previous is not None and abs(error-previous[1])>1e-9:
                candidate=cruise-error*(cruise-previous[0])/(error-previous[1])
            if candidate<=0 and low_range==0:
                raise AscensoInviable('alcance_destino','Las transiciones dinámicas superan el alcance total al destino',{'combustible_inicial_kg':fuel0})
            if not low_range<candidate<high_range:candidate=(low_range+high_range)/2
            previous=(cruise,error);cruise=candidate
        raise ValueError('Cierre de alcance dinámico no converge; revisar perfil y alcance al destino')

    upper = capacidad_combustible_kg-taxi+tolerance if comprobar_limites and capacidad_combustible_kg is not None else max(m0, 2*masa_seca_kg)
    if comprobar_limites and masa_max_vuelo_kg is not None:
        upper = min(upper, masa_max_vuelo_kg-masa_seca_kg+tolerance)
    if upper <= 0:
        raise ValueError("No hay capacidad para combustible inicial y taxi")
    iterations = 0
    rejected_trials=[]
    last_ascent_error=None
    if combustible_inicial_kg is not None:
        fuel0 = float(combustible_inicial_kg)
        if fuel0 < 0 or not math.isfinite(fuel0):
            raise ValueError("Combustible inicial fijo inválido")
    else:
        low, high = 0.0, upper
        residual_low = simular(low)["residual"]
        if climb_profile=='energia_disponible':
            # Un upper con masa muy grande puede no subir aunque una raíz
            # de combustible menor sea realizable. Buscar hacia el dominio
            # físico, sin aumentar empuje ni interpretar ese trial como raíz.
            trial=min(upper,max(1.,reserve_final*2,m0-masa_seca_kg,upper*.05))
            invalid_high=None
            for bracket_iteration in range(61):
                try:
                    result_trial=simular(trial)
                except AscensoInviable as exc:
                    last_ascent_error=exc
                    rejected_trials.append({'combustible_inicial_kg':trial,'causa':exc.codigo,'mensaje':str(exc),'estado':deepcopy(exc.estado)})
                    invalid_high=trial
                else:
                    if result_trial['residual']>=-tolerance:
                        high=trial;r_high=result_trial
                        break
                    low=trial;residual_low=result_trial['residual']
                    if trial>=upper-tolerance:
                        raise ValueError('Disparo inviable: combustible máximo admisible no permite reservas')
                if invalid_high is not None:
                    if invalid_high-low<=tolerance:
                        raise DisparoInviable('Disparo inviable: no se encontró combustible con reservas antes del límite físico de ascenso; '+rejected_trials[-1]['mensaje'],
                            causa=last_ascent_error,intervalo_combustible_kg=(low,invalid_high),
                            residuo_combustible_kg=residual_low,ensayos=rejected_trials) from last_ascent_error
                    trial=(low+invalid_high)/2
                else:
                    trial=min(upper,max(trial*1.7,trial+max(1000.,upper*.05)))
            else:raise ValueError('Disparo inviable: búsqueda de bracket físico sin convergencia')
        else:
            r_high = simular(high)
        if r_high["residual"] < -tolerance:
            raise ValueError("Disparo inviable: capacidad/masa máxima no permiten reserva final o precontacto")
        residual_high = r_high["residual"]
        for iterations in range(1, 61):
            # Secante acotada: la masa inicial real modifica el consumo. El
            # bracket conserva la solución ante cambios de mínimo gobernante.
            denominator = residual_high-residual_low
            mid = (low-residual_low*(high-low)/denominator) if denominator > 1e-12 else (low+high)/2
            if mid <= low+1e-8 or mid >= high-1e-8:
                mid = (low+high)/2
            r_mid = simular(mid)
            if r_mid["residual"] < 0:
                low = mid
                residual_low = r_mid["residual"]
            else:
                high = mid
                residual_high = r_mid["residual"]
            if abs(r_mid["residual"]) <= tolerance/2:
                high = min(high, mid+tolerance/2)
                break
            if high-low <= tolerance:
                break
        fuel0 = high
    r = simular(fuel0, guardar=True)
    violations = []
    if r["min_margin"] < -tolerance:
        violations.append("combustible agotado o reserva mínima precontacto incumplida")
    if r["fuel_final"]+tolerance < reserve_final+r["contingency"]:
        violations.append("reserva final y contingencia insuficientes")
    if comprobar_limites and capacidad_combustible_kg is not None and r["max_fuel"] > capacidad_combustible_kg+tolerance:
        violations.append("capacidad de combustible excedida (incluye carga en rampa y contactos)")
    if comprobar_limites and masa_max_vuelo_kg is not None and r["max_mass"] > masa_max_vuelo_kg+tolerance:
        violations.append("masa máxima en vuelo excedida durante misión/contacto")
    if violations and not permitir_deficit_diagnostico:
        raise ValueError("Misión inviable: "+"; ".join(violations))
    final = r["fuel_final"]
    reserve_burn = r["consumed"]-r["trip_consumed"]
    warnings = ["Trayectoria puntual prescrita; polar, mapa motor e idle requieren datos independientes."]
    if climb_profile=='energia_disponible':
        warnings[0]='Ascensos por energía disponible; tiempos calculados. Polar y mapa motor requieren datos independientes.'
        warnings.extend(w for seg in r['logs'] for w in seg.get('advertencias_ascenso',[]))
    if has_contacts:warnings.extend(["Receptor únicamente, sin disponibilidad/capacidad del cisterna.","Tasa, eficiencia y contacto son hipótesis editables; no certificación AAR."])
    if violations:warnings.append('Continuación matemática diagnóstica: hay déficit; los estados posteriores no representan vuelo realizable.')
    if not comprobar_limites:
        warnings.append("Límites diferidos al solver: evaluación interna, no declara factibilidad global.")
    if any(not e["contacto_exitoso"] for e in r["events"]):
        warnings.append("Hay contactos fallidos explícitos; revisar rama operacional con carga inicial nominal fija.")
    if any(st["drag_adicional_descenso_n"] > 1 for st in r["states"]):
        warnings.append("Descenso prescrito requiere drag adicional/airbrakes no dimensionados.")
    return {"combustible_vuelo_kg": fuel0, "combustible_inicial_kg": fuel0,
            "combustible_consumido_kg": r["consumed"], "combustible_recibido_kg": r["received"],
            "combustible_recibido_bruto_kg": r["gross_received"], "combustible_final_kg": final,
            "balance_combustible_residuo_kg": fuel0+r["received"]-r["consumed"]-final,
            "trip_kg": r["trip_consumed"], "reserva_segmentos_kg": reserve_burn,
            "contingencia_kg": r["contingency"], "reserva_final_exigida_kg": reserve_final+r["contingency"],
            "combustible_destino_kg": r["destination_fuel"], "masa_destino_kg": r["destination_mass"],
            "masa_final_reservas_kg": r["mass_final"], "fraccion_combustible": fuel0/m0,
            "combustible_rampa_kg": fuel0+taxi, "masa_rampa_kg": r["initial_mass"]+taxi,
            "masa_despegue_requerida_kg": r["initial_mass"], "masa_seca_kg": masa_seca_kg,
            "max_combustible_mision_kg": r["max_fuel"], "max_masa_vuelo_kg": r["max_mass"],
            "segmentos": r["logs"], "eventos_reabastecimiento": r["events"],
            "estados_trayectoria": r["states"], "estados_nivelados": r["levels"],
            "duracion_total_s": r["time"], "alcance_horizontal_total_m": r["distance"],
            "alcance_destino_nmi":sum(s.get('alcance_horizontal_m',s['alcance_m']) for s in r['logs'] if s['grupo']=='mision')/1852,
            "alcance_crucero_calculado_nmi":sum(s.get('alcance_horizontal_m',s['alcance_m']) for s in r['logs'] if s['grupo']=='mision' and s['tipo']=='crucero')/1852,
            "residuo_alcance_destino_m":r.get('destination_distance',target_distance)-target_distance if dynamic_range else None,
            "cierre_alcance_iteraciones":r.get('range_iterations',0),
            "perfil_ascenso":climb_profile,"ensayos_disparo_inviables":rejected_trials,
            "fraccion_max_sin_realimentar_matching":None,
            "ascenso_libre_dimensiona_motor":False if climb_profile=='energia_disponible' else None,
            "desglose_alcance":({'objetivo_destino_nmi':float(target_range),
                'crucero_nmi':r['cruise_distance']/1852,
                'transiciones_nmi':(r['destination_distance']-r['cruise_distance'])/1852,
                'residuo_m':r['destination_distance']-target_distance,'reservas_excluidas':True,
                'pendiente_cierre_dinamico':False,'metodo':'Cierre dinámico con masa y empuje del receptor'} if dynamic_range else None),
            "disparo_iteraciones": iterations, "combustible_inicial_fijado": combustible_inicial_kg is not None,
            "advertencias_mision": warnings, "factible_balance_mision": not violations,
            "violaciones_mision":violations,"continuacion_diagnostica":bool(violations),
            "limites_mision_verificados": bool(comprobar_limites and capacidad_combustible_kg is not None and masa_max_vuelo_kg is not None),
            "factible_comprobaciones_mision": (not violations) if comprobar_limites and capacidad_combustible_kg is not None and masa_max_vuelo_kg is not None else None,
            "modelo_mision": "trayectoria puntual con transferencia y disparo de combustible inicial"}
