"""Trayectoria puntual prescrita y balance de energía; sin optimizador de vuelo.

T_req = D + m*g*dh/dt/V + m*dV/dt. Se integra masa por RK4,
incluida la transferencia de combustible. Las condiciones de contacto y la
polar son hipótesis del receptor; no se simula el cisterna ni formación.
"""
import math
from .atmosfera import isa, G
from .aerodinamica import factor_inducido, polar
from . import aerodinamica
from .propulsion import gasto_combustible_kg_s


def integrar_trayectoria(masa_inicial, area, h0, h1, mach0, mach1,
                         duracion_s, cfg, mapa, *, tasa_neta_kg_s=0.0,
                         duracion_transferencia_s=0.0, guardar=True, masa_referencia_kg=None,
                         cache_aerodinamica=None, en_contacto=False, tipo_segmento=None,
                         motores_operativos=None,rating_motor=None,
                         rating_anterior=None,tiempo_rating_inicial_s=0.0):
    """Devuelve masa, consumo y estados en subpasos y etapas RK4.

    El término de aceleración usa la derivada de V=M*a(h), incluyendo
    el cambio de velocidad del sonido. En descenso el empuje no puede ser
    negativo: se aplica el idle supuesto y se cuantifica el drag adicional
    necesario para mantener la trayectoria, sin ocultarlo como vuelo validado.
    """
    vals = (masa_inicial, area, mach0, mach1, duracion_s)
    if any(not math.isfinite(x) for x in vals) or min(vals[:4]) <= 0 or duracion_s < 0:
        raise ValueError("Trayectoria: masa, área y Mach positivos, duración no negativa")
    if min(h0, h1, tasa_neta_kg_s, duracion_transferencia_s) < 0:
        raise ValueError("Trayectoria: altitudes/tasa/duración de transferencia no negativas")
    if duracion_transferencia_s > duracion_s + 1e-9:
        raise ValueError("Transferencia más larga que el contacto")
    if not math.isfinite(tiempo_rating_inicial_s) or tiempo_rating_inicial_s < 0:
        raise ValueError('Tiempo acumulado inicial de rating inválido')
    aero = cfg["aerodinamica"]
    k = factor_inducido(aero["ar"], aero["e"])
    extra_cd = cfg.get("reabastecimiento", {}).get("cd0_contacto_adicional", 0.0) if en_contacto else 0.0
    cd0 = aero["cd0"] + extra_cd
    idle = cfg["mision"].get("fraccion_empuje_idle", 0.04)
    reference_mass = masa_referencia_kg or masa_inicial
    if not 0 <= idle <= 0.2 or extra_cd < 0:
        raise ValueError("Idle/drag de contacto inválido")
    dt_max = cfg["mision"]["paso_integracion_s"]
    if dt_max <= 0:
        raise ValueError("Paso de trayectoria debe ser positivo")
    dhdt = (h1-h0)/duracion_s if duracion_s else 0.0
    dmdt = (mach1-mach0)/duracion_s if duracion_s else 0.0
    states = []
    extremes = [masa_inicial, masa_inicial]
    aero_cache = cache_aerodinamica if cache_aerodinamica is not None else {}
    modern=str(cfg.get('version_modelo','')).startswith('5')
    if modern:
        from .propulsion import estado_motor,empuje_referencia_n,incremento_cd_oei
        n=cfg['propulsion']['numero_motores']
        operativos=n if motores_operativos is None else int(motores_operativos)
        if not 1<=operativos<=n:raise ValueError('Número de motores operativos fuera de [1,N]')
        reference_thrust=empuje_referencia_n(cfg,reference_mass,
            cfg.get('_tw_actual',cfg['seleccion']['tw_min']))
        idle_mode=cfg['mision'].get('modelo_idle','fraccion_empuje_disponible')
        if idle_mode not in ('fraccion_empuje_disponible','fuerza_por_motor','legado_fraccion_peso'):
            raise ValueError('Modelo de empuje idle desconocido')
        airport_height=cfg.get('aeropuerto',{}).get('altitud_m',0.)
        policy=cfg['propulsion'].get('rating_ascenso','max_continuo')
        to_limit=cfg['propulsion'].get('limite_tiempo_takeoff_s',300.)
        if to_limit is None:to_limit=300.  # Política de transición; no límite documentado.
        to_offset=tiempo_rating_inicial_s if rating_anterior=='takeoff' else 0.
        def rating_prescrito(t):
            if rating_motor is not None:return rating_motor
            h=h0+dhdt*t
            if tipo_segmento=='ascenso' and h-airport_height<=1500 and t+to_offset<=to_limit:
                return 'takeoff'
            if tipo_segmento in ('ascenso','step_climb') and h-airport_height>1500:return policy
            return 'max_continuo'
        # Intervalos deterministas: RK4 consulta repetidamente el mismo tiempo.
        # El reloj se conserva entre tramos contiguos y se reinicia sólo al
        # cambiar de rating, no al iniciar una nueva fila del perfil.
        boundaries={0.,float(duracion_s)}
        if rating_motor is None and duracion_s:
            if dhdt:
                crossing=(airport_height+1500-h0)/dhdt
                if 0<crossing<duracion_s:boundaries.add(crossing)
            remaining=to_limit-to_offset
            if 0<remaining<duracion_s:boundaries.add(remaining)
        cuts=sorted(boundaries)
        intervals=[]
        for start,end in zip(cuts,cuts[1:]):
            rating=rating_prescrito((start+end)/2)
            if intervals and intervals[-1][2]==rating:
                intervals[-1]=(intervals[-1][0],end,rating)
            else:intervals.append((start,end,rating))
        if not intervals:intervals=[(0.,float(duracion_s),rating_prescrito(0.))]
        def rating_y_tiempo(t):
            start,end,rating=next((row for row in intervals if t<row[1]-1e-9),intervals[-1])
            previous=tiempo_rating_inicial_s if start==0 and rating==rating_anterior else 0.
            return rating,previous+t-start

    def estado(t, mass, transfer):
        if mass <= 0 or not math.isfinite(mass):
            raise ValueError("Trayectoria agotó masa total")
        extremes[0] = min(extremes[0], mass)
        extremes[1] = max(extremes[1], mass)
        f = t/duracion_s if duracion_s else 0.0
        h = h0+(h1-h0)*f
        mach = mach0+(mach1-mach0)*f
        atmosphere_key=('atmosfera',h)
        if atmosphere_key not in aero_cache:aero_cache[atmosphere_key]=isa(h)
        at = aero_cache[atmosphere_key]
        v = mach*at["a_m_s"]
        if abs(dhdt) >= v:
            raise ValueError("Trayectoria imposible: velocidad vertical alcanza o excede velocidad verdadera")
        # ISA: a=sqrt(gamma*R*T), dT/dh=-0.0065 bajo 11 km.
        dadh = -0.0065*at["a_m_s"]/(2*at["T_k"]) if h < 11000 else 0.0
        dvdt = dmdt*at["a_m_s"]+mach*dadh*dhdt
        q = 0.5*at["rho_kg_m3"]*v*v
        cl = mass*G/(q*area)
        if hasattr(aerodinamica, "parametros_estado"):
            key = (h, mach)
            if key not in aero_cache:
                aero_cache[key] = aerodinamica.parametros_estado(cfg, h, mach)
            params = aero_cache[key]
            config='clean'
            height_agl=h-cfg.get('aeropuerto',{}).get('altitud_m',0.)
            if height_agl<=1500 and tipo_segmento=='ascenso': config='to'
            if height_agl<=1500 and tipo_segmento=='descenso': config='landing'
            cdkey='cd0' if config=='clean' else 'cd0_'+config
            cd0_state, k_state = params[cdkey]+extra_cd, params.get('k_'+config,params["k"])
            clmax=params['clmax_'+config]
        else:
            cd0_state, k_state = cd0, k
            config='clean';clmax=aero['clmax_clean']
        cd, ld = polar(cl, cd0_state, k_state)
        if modern and operativos<n:
            # Guardar el CD0 efectivo para que matching recomponga la misma
            # polar OEI, sin perder windmill/trim ni añadirlos dos veces.
            cd_oei=incremento_cd_oei(cfg)*(n-operativos)
            cd+=cd_oei;cd0_state+=cd_oei
            ld=cl/cd
        drag = q*area*cd
        energy_thrust = drag+mass*G*dhdt/v+mass*dvdt
        motor_state=None
        idle_thrust=idle*reference_mass*G
        if modern:
            rating,rating_elapsed=rating_y_tiempo(t)
            motor_key=('motor5',h,mach,rating,operativos)
            if motor_key not in aero_cache:
                aero_cache[motor_key]=estado_motor(cfg,mapa,h,mach,rating=rating,motores_operativos=operativos)
            motor_state=dict(aero_cache[motor_key])
            limit=motor_state.get('limite_tiempo_s')
            motor_state['rating_temporal_cumple']=(True if rating=='max_continuo' else
                rating_elapsed<=limit+1e-9 if limit is not None else None)
            alpha,tsfc=motor_state['alpha'],motor_state['tsfc_h_inv']
            if idle_mode=='fraccion_empuje_disponible':idle_thrust=idle*reference_thrust*alpha
            elif idle_mode=='fuerza_por_motor':idle_thrust=cfg['propulsion']['empuje_idle_por_motor_n']*operativos
        else:
            motor_key=('motor',h,mach)
            if motor_key not in aero_cache:aero_cache[motor_key]=mapa.evaluar(h,mach)
            alpha, tsfc = aero_cache[motor_key]
        thrust = max(idle_thrust, energy_thrust)
        burn = gasto_combustible_kg_s(tsfc, thrust)
        if modern and thrust<=idle_thrust*(1+1e-10) and cfg['propulsion'].get('consumo_idle_kg_s_por_motor') is not None:
            burn=float(cfg['propulsion']['consumo_idle_kg_s_por_motor'])*operativos
            if not math.isfinite(burn) or burn<0:raise ValueError('Consumo idle explícito inválido')
        st = {"tiempo_local_s": t, "h": h, "mach": mach, "masa_kg": mass,
              "velocidad_m_s": v, "q_pa": q, "cl": cl, "cd": cd, "ld": ld,
              "dhdt_m_s": dhdt, "dvdt_m_s2": dvdt,
              "dh_dt_m_s": dhdt, "dv_dt_m_s2": dvdt,
              "cd0": cd0_state, "k": k_state,"clmax":clmax,"configuracion":config,
              "empuje_idle_n": idle_thrust, "empuje_requerido_n": thrust,
              "empuje_energia_n": energy_thrust, "alpha": alpha, "tsfc_h_inv": tsfc,
              "gasto_combustible_kg_s": burn, "transferencia_neta_kg_s": transfer,
              "drag_adicional_descenso_n": max(0.0, thrust-energy_thrust)}
        if modern:
            available=reference_thrust*alpha
            extra_limit=q*area*cfg.get('control_descenso',{}).get('cd_aerofreno_max',0.)
            st.update(rating=motor_state['rating'],motores_operativos=operativos,
                empuje_disponible_n=available,ratio_empuje=thrust/available,
                throttle_requerido=thrust/available,margen_empuje_n=available-thrust,
                rating_temporal_cumple=motor_state['rating_temporal_cumple'],
                tiempo_rating_s=rating_elapsed,limite_tiempo_rating_s=motor_state.get('limite_tiempo_s'),
                origen_rating=motor_state['origen_rating'],modelo_idle=idle_mode,
                capacidad_drag_adicional_n=extra_limit,
                drag_adicional_cumple=st['drag_adicional_descenso_n']<=extra_limit+1.,
                consumo_fuera_capacidad=thrust>available*(1+1e-8),
                nota_motor='Se integra la trayectoria prescrita con demanda requerida; si excede capacidad no representa vuelo realizable.')
        if guardar:
            states.append(st)
        return transfer-burn, st

    mass = masa_inicial
    t = 0.0
    distance = 0.0
    _, first = estado(0.0, mass, tasa_neta_kg_s if duracion_transferencia_s else 0.0)
    while t < duracion_s-1e-9:
        dt = min(dt_max, duracion_s-t)
        if t < duracion_transferencia_s < t+dt:
            dt = duracion_transferencia_s-t
        if modern:
            for start,end,rating in intervals:
                if t+1e-9<end<t+dt-1e-9:dt=end-t
        rate = tasa_neta_kg_s if t < duracion_transferencia_s-1e-9 else 0.0
        a, sa = estado(t, mass, rate)
        b, sb = estado(t+dt/2, mass+dt*a/2, rate)
        c, sc = estado(t+dt/2, mass+dt*b/2, rate)
        d, sd = estado(t+dt, mass+dt*c, rate)
        mass += dt*(a+2*b+2*c+d)/6
        # Se integra longitud horizontal; no se suma como alcance de crucero prescrito.
        distance += dt*sum(w*math.sqrt(max(0.0, st["velocidad_m_s"]**2-dhdt**2))
                           for w, st in ((1/6, sa), (1/3, sb), (1/3, sc), (1/6, sd)))
        t += dt
        estado(t, mass, rate if t < duracion_transferencia_s else 0.0)
    received = tasa_neta_kg_s*duracion_transferencia_s
    rating_detail={}
    if modern:
        final_rating,final_elapsed=rating_y_tiempo(duracion_s)
        rating_detail={'rating_final':final_rating,'tiempo_rating_final_s':final_elapsed}
    return mass, {"combustible_consumido_kg": masa_inicial+received-mass,
                  "combustible_recibido_kg": received, "alcance_horizontal_m": distance,
                  "masa_min_subpasos_kg": extremes[0], "masa_max_subpasos_kg": extremes[1],
                  "estados": states, "velocidad_m_s": first["velocidad_m_s"],
                  "alpha": first["alpha"], "tsfc_h_inv": first["tsfc_h_inv"],**rating_detail}
