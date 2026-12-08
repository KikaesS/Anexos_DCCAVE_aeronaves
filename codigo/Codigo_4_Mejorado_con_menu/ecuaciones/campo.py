"""Campo seco conceptual: VEF, reacción OEI, V1 y ramas go/stop.

Se distinguen reacción y margen adicional de dos segundos de25.109. Se toma
el mayor stop AEO/OEI y 1.15*AEO (25.113). Sin VMCG/VMU/VR validados, frenos
energéticos, pista mojada ni transición curva: no es prestación certificada.
"""
import math
from .atmosfera import G,isa
from .propulsion import estado_motor,incremento_cd_oei,polar_fase


def limitar_cl_suelo(cl_solicitado,q_pa,ws_n_m2):
    """CL efectivo mientras se mantiene contacto: N/W=1-q*CL/(W/S)>=0.

    No se puede saturar sólo la reacción del suelo y seguir calculando
    arrastre inducido para una sustentación superior al peso. Una vez N=0,
    continuar en este modelo exige CL=W/(qS); no modela transición curva.
    """
    if not all(math.isfinite(v) for v in (cl_solicitado,q_pa,ws_n_m2)) or q_pa<0 or ws_n_m2<=0:
        raise ValueError('CL suelo requiere valores finitos, q no negativa y W/S positiva')
    return min(cl_solicitado,ws_n_m2/q_pa) if q_pa else cl_solicitado


def campo_compensado(ws,tw,cfg,mapa,pasos=100,*,_cache=None):
    if min(ws,tw)<=0 or not isinstance(pasos,int) or pasos<8:
        raise ValueError('Campo: W/S y T/W positivos y al menos8 pasos')
    ap=cfg['aeropuerto'];h=ap['altitud_m'];n=cfg['propulsion']['numero_motores']
    atm=isa(h,ap['delta_isa_k']);rho,sound=atm['rho_kg_m3'],atm['a_m_s']
    cache={} if _cache is None else _cache
    def polar_at(mach):
        key=('polar',h,mach)
        if key not in cache:cache[key]=polar_fase(cfg,h,mach)
        return cache[key]
    def engine_at(mach,op=n):
        key=('motor',h,mach,op)
        if key not in cache:cache[key]=estado_motor(cfg,mapa,h,mach,motores_operativos=op,delta_isa_k=ap['delta_isa_k'])
        return cache[key]
    ref=polar_at(.25);vs=math.sqrt(2*ws/(rho*ref['clmax_to']))
    vlof=ap['factor_vlof_vs']*vs;v2=ap['factor_v2_vs']*vs;dv=vlof/pasos
    delay=ap.get('reaccion_fallo_s',2.);margin=ap.get('margen_adicional_stop_s',2.)
    if min(delay,margin)<0:raise ValueError('Tiempos de reacción/margen negativos')
    warnings=list(ref.get('advertencias',[]));cd_oei=incremento_cd_oei(cfg)
    delta_gear=cfg['aerodinamica'].get('delta_cd_tren_to',0.)
    if not math.isfinite(delta_gear) or delta_gear<0:raise ValueError('delta_cd_tren_to no válido')
    if 'delta_cd_tren_to' not in cfg['aerodinamica']:warnings.append('Drag de tren no separado; se conserva CD0 TO y delta_cd_tren_to=0')
    cd_dead=cfg['propulsion'].get('cd0_motor_parado',ap.get('cd0_motor_parado',.003))
    distances=[[],[],[],[]];times=[[],[]];acc_oei=[]
    max_lift_requested=max_lift=0.;min_normal=1.;cl_limited=0
    for i in range(pasos):
        v=(i+.5)*dv;q=.5*rho*v*v;mach=v/sound;p=polar_at(mach)
        requested=ap['cl_rodaje']+max(0.,(v/vlof-.8)/.2)*(.9*p['clmax_to']-ap['cl_rodaje'])
        cl=limitar_cl_suelo(requested,q,ws)
        lift=min(q*cl/ws,1.);normal_ground=1-lift
        max_lift_requested=max(max_lift_requested,q*requested/ws);max_lift=max(max_lift,lift)
        min_normal=min(min_normal,normal_ground);cl_limited+=cl<requested
        drag=q*(p['cd0_to']+delta_gear+p.get('k_to',p['k'])*cl*cl)/ws
        ae=engine_at(mach)
        oe=engine_at(mach,n-1)
        accelerations=[G*(tw*ae['alpha']-drag-ap['mu_rodaje']*normal_ground),
            G*(tw*oe['alpha']-drag-q*cd_oei/ws-ap['mu_rodaje']*normal_ground)]
        acc_oei.append(accelerations[1])
        clb=limitar_cl_suelo(ap['cl_frenada'],q,ws);normal=max(0.,1-q*clb/ws)
        brakes=[G*(q*(p['cd0_to']+delta_gear+extra+p.get('k_to',p['k'])*clb*clb)/ws+ap['mu_frenada']*normal) for extra in (0.,cd_dead)]
        for vals,acc in zip(distances,accelerations+brakes):vals.append(v*dv/acc if acc>0 else math.inf)
        for vals,acc in zip(times,accelerations):vals.append(dv/acc if acc>0 else math.inf)
    def integral(values,lower,upper):
        if upper<=lower:return 0.
        total=0.
        for i in range(max(0,int(lower/dv)),min(pasos,math.ceil(upper/dv))):
            fraction=max(0.,min(upper,(i+1)*dv)-max(lower,i*dv))/dv
            if fraction:total+=fraction*values[i]
        return total
    def reaction(vef):
        if delay==0:return vef,0.
        v=vef;s=0.;dt=delay/max(1,math.ceil(delay/.1))
        for _ in range(max(1,math.ceil(delay/.1))):
            a=acc_oei[min(pasos-1,max(0,int(v/dv)))]
            if not math.isfinite(a) or a<=0:return math.inf,math.inf
            s+=v*dt+.5*a*dt*dt;v+=a*dt
        return v,s
    p2=polar_at(v2/sound);q2=.5*rho*v2*v2
    e2=engine_at(v2/sound,n-1)
    gradient=tw*e2['alpha']-q2*(p2['cd0_to']+cd_oei)/ws-p2.get('k_to',p2['k'])*ws/q2
    ea=engine_at(v2/sound)
    ga=tw*ea['alpha']-q2*p2['cd0_to']/ws-p2.get('k_to',p2['k'])*ws/q2
    aerial=ap['tiempo_rotacion_s']*vlof+ap['altura_pantalla_m']/gradient if gradient>0 else math.inf
    aeo=integral(distances[0],0,vlof)+ap['tiempo_rotacion_s']*vlof+(ap['altura_pantalla_m']/ga if ga>0 else math.inf)
    time_aeo=integral(times[0],0,vlof)+ap['tiempo_rotacion_s']+(ap['altura_pantalla_m']/(v2*ga) if ga>0 else 0.)
    status_aeo=estado_motor(cfg,mapa,h,v2/sound,tiempo_s=time_aeo,delta_isa_k=ap['delta_isa_k']) if math.isfinite(time_aeo) else {'rating_temporal_cumple':False}
    if status_aeo['rating_temporal_cumple'] is False:aeo=math.inf
    def branches(vef):
        v1,s_reaction=reaction(vef)
        if not math.isfinite(v1) or v1>=vlof:return math.inf,math.inf,dict(v1_m_s=None)
        start=integral(distances[0],0,vef)
        go=start+s_reaction+integral(distances[1],v1,vlof)+aerial
        stop_oei=start+s_reaction+integral(distances[3],0,v1)+margin*v1
        stop_aeo=integral(distances[0],0,v1)+integral(distances[2],0,v1)+margin*v1
        elapsed=integral(times[0],0,vef)+delay+integral(times[1],v1,vlof)+ap['tiempo_rotacion_s']+(ap['altura_pantalla_m']/(v2*gradient) if gradient>0 else math.inf)
        temporal=estado_motor(cfg,mapa,h,v2/sound,motores_operativos=n-1,tiempo_s=elapsed,delta_isa_k=ap['delta_isa_k']) if math.isfinite(elapsed) else {'rating_temporal_cumple':False}
        if temporal['rating_temporal_cumple'] is False:go=math.inf
        return go,max(stop_oei,stop_aeo),dict(v1_m_s=v1,vef_m_s=vef,accelerate_stop_oei_m=stop_oei,
            accelerate_stop_aeo_m=stop_aeo,distancia_reaccion_m=s_reaction,tiempo_takeoff_s=elapsed,
            rating_temporal_cumple=temporal['rating_temporal_cumple'])
    # Para alcanzar VLOF, V1 y su reacción deben quedar dentro del último
    # intervalo de aceleración OEI positiva. Buscar TODO ese intervalo,
    # incluso VEF>0.95VLOF; el recorte5–95% omitía soluciones tardías.
    bad=[i for i,a in enumerate(acc_oei) if not math.isfinite(a) or a<=0]
    lower=(bad[-1]+1)*dv if bad else 0.
    upper=vlof
    no_solution=None
    if lower>=vlof:
        no_solution='Aceleración OEI no positiva inmediatamente antes de VLOF bajo las fuerzas suministradas'
    else:
        lower=min(vlof,lower+dv*1e-8)
        v1_lower,_=reaction(lower)
        if not math.isfinite(v1_lower) or v1_lower>=vlof:
            no_solution='La reacción desde el intervalo OEI positivo alcanza VLOF antes de V1'
        else:
            lo,hi=lower,vlof
            for _ in range(45):
                mid=(lo+hi)/2;v1,_=reaction(mid)
                if math.isfinite(v1) and v1<vlof:lo=mid
                else:hi=mid
            upper=lo
    samples=[lower+(upper-lower)*i/40 for i in range(41)] if no_solution is None else [min(lower,vlof*(1-1e-9))]
    candidates=[(v,*branches(v)) for v in samples]
    finite=[row for row in candidates if math.isfinite(row[1]+row[2])]
    balanced=False
    for left,right in zip(finite,finite[1:]):
        if (left[1]-left[2])*(right[1]-right[2])<=0:
            lo,hi=left[0],right[0]
            for _ in range(28):
                mid=(lo+hi)/2;go,stop,_=branches(mid)
                if go>stop:lo=mid
                else:hi=mid
            chosen=(lo+hi)/2;balanced=True;break
    else:
        chosen=min(finite,key=lambda row:max(row[1],row[2]))[0] if finite else samples[0]
    go,stop,detail=branches(chosen)
    if not finite and no_solution is None:no_solution='No hay ramas go/stop finitas en el intervalo físico; revisar rating y aceleraciones'
    if detail.get('rating_temporal_cumple') is None:warnings.append('Duración rating TO no acreditada: aportar límite del motor')
    if margin<2:warnings.append('Margen accelerate-stop menor de2s; no representa25.109')
    warnings.append('VEF/V1 conceptuales; faltan VMCG, VR, VMU, energía de frenos y respuesta transitoria')
    return dict(total_m=max(go,stop,1.15*aeo),accelerate_go_m=go,accelerate_stop_m=stop,
        despegue_aeo_115_m=1.15*aeo,tiempo_takeoff_aeo_s=time_aeo,rating_temporal_aeo_cumple=status_aeo['rating_temporal_cumple'],v2_m_s=v2,vlof_m_s=vlof,equilibrado=balanced,
        residuo_equilibrio_m=go-stop if math.isfinite(go+stop) else None,gradiente_oei=gradient,
        incremento_cd_oei=cd_oei,advertencias=warnings,**detail,
        vef_min_admisible_m_s=lower,vef_max_admisible_m_s=upper,
        causa_no_solucion=no_solution,
        max_sustentacion_solicitada_sobre_peso_suelo=max_lift_requested,
        max_sustentacion_sobre_peso_suelo=max_lift,min_normal_sobre_peso_suelo=min_normal,
        subpasos_cl_suelo_limitado=cl_limited,
        nota='Campo seco conceptual; incluye mayor stop AEO/OEI y1.15AEO, sin certificación')


def tw_campo(ws,cfg,mapa):
    lo,hi=.02,cfg['seleccion']['tw_max'];target=cfg['aeropuerto']['pista_to_m']
    cache={}
    if campo_compensado(ws,hi,cfg,mapa,_cache=cache)['total_m']>target:return math.inf
    for _ in range(20):
        mid=(lo+hi)/2
        if campo_compensado(ws,mid,cfg,mapa,_cache=cache)['total_m']>target:lo=mid
        else:hi=mid
    return hi
