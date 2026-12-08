"""Restricciones W0/S–T_SL/W0 y pistas por integración de fuerzas.

Métodos conceptuales; despegue AEO y campo compensado aproximados.
Los gradientes OEI se parametrizan por número de motores en tablas.json.
"""
import math
from .atmosfera import isa, G
from .aerodinamica import carga_empuje, factor_inducido, limite_perdida
from .propulsion import estado_motor,incremento_cd_oei,polar_fase,tw_disponible
from .campo import tw_campo


def carga_empuje_ascenso_energia(ws,q,cd0,k,beta,alpha,fraccion_empuje,*,
        velocidad_m_s,factor_energia=1.,roc_min_m_s=0.):
    """T/W TO mínimo para potencia de ascenso, independiente del T actual.

    NASA-TM-89659: (T-D)V/W = hdot*(1+V/g*dVdh). La fracción
    explícita de empuje multiplica alpha; hdot observado no se reutiliza.
    ROC=0 define la frontera T=D, que necesita margen para ascender.
    https://ntrs.nasa.gov/citations/19880002303
    """
    values=(ws,q,cd0,k,beta,alpha,fraccion_empuje,velocidad_m_s,factor_energia,roc_min_m_s)
    if any(not math.isfinite(v) for v in values):
        raise ValueError('Entradas finitas requeridas para potencia mínima de ascenso')
    if (min(ws,q,beta,alpha,velocidad_m_s,factor_energia)<=0
            or min(cd0,k,roc_min_m_s)<0 or not 0<fraccion_empuje<=1):
        raise ValueError('Dominio inválido para potencia mínima de ascenso')
    return carga_empuje(ws,q,cd0,k,beta,alpha*fraccion_empuje,
        roc_min_m_s*factor_energia/velocidad_m_s)


def despegue(ws, tw, cfg, mapa, pasos=160,*,_cache=None):
    """Integral ds/dV=V/[g*(T/W-D/W-mu*(1-L/W))].

    Masa al soltar frenos constante. CL aumenta durante rotación. Se suma
    recorrido de rotación y h_pantalla/G_AEO; esta fase aérea no modela
    la transición curva ni la aceleración. No es accelerate-stop ni BFL.
    """
    from .campo import limitar_cl_suelo
    ap = cfg["aeropuerto"]
    cache={} if _cache is None else _cache
    def local_polar(mach):
        key=('polar',ap['altitud_m'],mach)
        if key not in cache:cache[key]=polar_fase(cfg,ap['altitud_m'],mach)
        return cache[key]
    def local_engine(mach):
        key=('motor',ap['altitud_m'],mach)
        if key not in cache:cache[key]=estado_motor(cfg,mapa,ap['altitud_m'],mach,delta_isa_k=ap['delta_isa_k'])
        return cache[key]
    a = local_polar(.25)
    delta_gear=cfg['aerodinamica'].get('delta_cd_tren_to',0.)
    if not math.isfinite(delta_gear) or delta_gear<0:raise ValueError('delta_cd_tren_to no válido')
    atm = isa(ap["altitud_m"], ap["delta_isa_k"])
    rho, sound = atm["rho_kg_m3"], atm["a_m_s"]
    vlof = ap["factor_vlof_vs"]*math.sqrt(2*ws/(rho*a["clmax_to"]))
    dv = vlof/pasos
    s = time_ground = 0.0
    max_lift_requested=max_lift=0.;min_normal=1.;cl_limited=0
    k = a["k"]
    for i in range(pasos):
        v = (i+0.5)*dv
        ratio = v/vlof
        requested = ap["cl_rodaje"] + max(0, (ratio-0.8)/0.2)*(0.9*a["clmax_to"]-ap["cl_rodaje"])
        q = 0.5*rho*v*v
        local=local_polar(v/sound)
        engine=local_engine(v/sound)
        alpha=engine['alpha']
        cl=limitar_cl_suelo(requested,q,ws)
        lift_w=min(q*cl/ws,1.);normal_w=1-lift_w
        max_lift_requested=max(max_lift_requested,q*requested/ws);max_lift=max(max_lift,lift_w)
        min_normal=min(min_normal,max(0.,1-lift_w));cl_limited+=cl<requested
        drag_w = q*(local["cd0_to"]+delta_gear+local.get('k_to',local['k'])*cl*cl)/ws
        acc = G*(tw*alpha-drag_w-ap["mu_rodaje"]*normal_w)
        if acc <= 0:
            return {"suelo_m": math.inf, "total_m": math.inf, "vlof_m_s": vlof}
        s += v*dv/acc
        time_ground += dv/acc
    v2 = ap["factor_v2_vs"]*math.sqrt(2*ws/(rho*a["clmax_to"]))
    q = 0.5*rho*v2*v2
    local=local_polar(v2/sound)
    alpha=local_engine(v2/sound)['alpha']
    drag_w = q*local["cd0_to"]/ws+local.get('k_to',local['k'])*ws/q
    gradient = tw*alpha-drag_w
    if gradient <= 0:
        total = math.inf
    else:
        total = s+ap["tiempo_rotacion_s"]*vlof+ap["altura_pantalla_m"]/gradient
    elapsed=time_ground+ap['tiempo_rotacion_s']+(ap['altura_pantalla_m']/(v2*gradient) if gradient>0 else 0.)
    engine=estado_motor(cfg,mapa,ap['altitud_m'],v2/sound,tiempo_s=elapsed,delta_isa_k=ap['delta_isa_k'])
    if engine['rating_temporal_cumple'] is False:total=math.inf
    return {"suelo_m": s, "total_m": total, "vlof_m_s": vlof, "v2_m_s": v2,
            'tiempo_takeoff_s':elapsed,'rating_temporal_cumple':engine['rating_temporal_cumple'],
            'advertencias':engine['advertencias']+a.get('advertencias',[]),
            'max_sustentacion_solicitada_sobre_peso_suelo':max_lift_requested,
            'max_sustentacion_sobre_peso_suelo':max_lift,'min_normal_sobre_peso_suelo':min_normal,
            'subpasos_cl_suelo_limitado':cl_limited,
            "gradiente_aeo_aproximado": gradient}


def tw_despegue(ws, cfg, mapa):
    lo, hi = 0.01, cfg["seleccion"]["tw_max"]
    target = cfg["aeropuerto"]["pista_to_m"]
    cache={}
    if despegue(ws, hi, cfg, mapa,_cache=cache)["total_m"] > target:
        return math.inf
    for _ in range(28):
        mid = (lo+hi)/2
        if despegue(ws, mid, cfg, mapa,_cache=cache)["total_m"] > target:
            lo = mid
        else:
            hi = mid
    return hi


def aterrizaje(ws, beta, cfg, pasos=200):
    """Vtd=K*Vs; integral V/|dV/dt| con freno, drag y sustentación.

    Sin reversa. Usa CL constante tras tocar pista y distancia aérea fija.
    factor_pista es una hipótesis de planificación modificable, no una
    demostración de requisitos de despacho o certificación.
    """
    ap = cfg["aeropuerto"]
    a=polar_fase(cfg,ap['altitud_m'],.25)
    atm=isa(ap["altitud_m"], ap["delta_isa_k"])
    rho = atm["rho_kg_m3"]
    x = beta*ws
    vs = math.sqrt(2*x/(rho*a["clmax_landing"]))
    vtd = ap["factor_vtd_vs"]*vs
    dv, s = vtd/pasos, 0.0
    k = a["k"]
    for i in range(pasos):
        v = (i+0.5)*dv
        q = 0.5*rho*v*v
        lw = min(1.0, q*ap["cl_frenada"]/x)
        local=polar_fase(cfg,ap['altitud_m'],v/atm['a_m_s'])
        dw = q*(local["cd0_landing"]+local.get('k_landing',local['k'])*ap["cl_frenada"]**2)/x
        dec = G*(dw+ap["mu_frenada"]*(1-lw))
        if dec <= 0:
            return {"total_m": math.inf, "suelo_m": math.inf, "vs_m_s": vs}
        s += v*dv/dec
    return {"total_m": ap["factor_pista_landing"]*(s+ap["distancia_aerea_landing_m"]),
            "suelo_m": s, "vs_m_s": vs, "vtd_m_s": vtd}


class Restricciones:
    def __init__(self, cfg, mapa, tablas):
        self.cfg, self.mapa, self.tablas = cfg, mapa, tablas
        self.cache_to = {}

    def curvas(self, m0, mission, ws_values):
        c = self.cfg
        ap, aero = c["aeropuerto"], c["aerodinamica"]
        n = c["propulsion"]["numero_motores"]
        gradients = self.tablas["gradientes_oei"][str(n)]
        k = factor_inducido(aero["ar"], aero["e"])
        atm = isa(ap["altitud_m"], ap["delta_isa_k"])
        rho, sound = atm["rho_kg_m3"], atm["a_m_s"]
        derate = min(1.0, rho/isa(ap["altitud_m"])["rho_kg_m3"])
        beta_l = max(mission["masa_destino_kg"]/m0, ap["beta_landing_diseno"])
        # El primer CSV puede contener todo el ascenso. Su masa final no es
        # la masa con la que se comprueban VLOF/V2 y los segmentos iniciales.
        beta_to = (mission['masa_despegue_requerida_kg']/m0 if 'masa_despegue_requerida_kg' in mission
                   else mission["segmentos"][0]["beta_fin"])
        ws_limits = {
            "perdida_limpio": limite_perdida(rho, ap["vs_limpio_max_m_s"], aero["clmax_clean"], 1),
            "perdida_despegue": limite_perdida(rho, ap["vs_to_max_m_s"], aero["clmax_to"], 1),
            "perdida_aterrizaje": limite_perdida(rho, ap["vs_landing_max_m_s"], aero["clmax_landing"], beta_l),
        }
        # Límite de pista de aterrizaje obtenido por búsqueda sobre W0/S.
        low, high = 1.0, 30000.0
        for _ in range(35):
            mid = (low+high)/2
            if aterrizaje(mid, beta_l, c)["total_m"] <= ap["pista_landing_m"]:
                low = mid
            else:
                high = mid
        ws_limits["pista_aterrizaje"] = low
        gate_min = aero["ar"]*m0*G/c["geometria"]["envergadura_max_m"]**2
        curves = {key: [] for key in ["crucero_y_reservas", "ascenso_aeo", "ascenso_oei_1_segmento", "ascenso_oei_2_segmento", "oei_final_to", "techo_roc", "go_around_oei", "despegue_pista"]}
        if c["aeropuerto"].get("metodo_despegue")=="campo_compensado":
            curves["campo_compensado"] = []
        if mission.get("estados_trayectoria"):
            curves["trayectoria"] = []
        if c.get("maniobras",{}).get("incluir_giro",False):
            curves["giro_sostenido"] = []
        # Preparar coeficientes una vez; la malla no recalcula el buildup por
        # cada estado y cada W/S. Incluye energía y empuje idle del integrador.
        path_coefficients=[];energy_coefficients=[];energy_minimum=[]
        polar_cache={}
        def alpha_estado(st):
            if 'alpha' in st:return st['alpha']
            return estado_motor(c,self.mapa,st.get('h',st.get('altitud_m',0.)),st['mach'],rating=st.get('rating','max_continuo'),motores_operativos=st.get('motores_operativos',n))['alpha']
        if mission.get('estados_trayectoria'):
            from .aerodinamica import parametros_estado
            stall_limits=[]
            for st in mission['estados_trayectoria']:
                h=st.get('h',st.get('altitud_m',0.));mach=st['mach'];key=(h,mach)
                if key not in polar_cache:
                    at=isa(h,c.get('mision',{}).get('delta_isa_k',0.))
                    v=st.get('velocidad_m_s',mach*at['a_m_s'])
                    q=st.get('q_pa',.5*at['rho_kg_m3']*v*v)
                    alpha=alpha_estado(st)
                    ac=({'cd0':st['cd0'],'k':st['k'],'clmax_clean':st['clmax']}
                        if all(k in st for k in ('cd0','k','clmax')) else parametros_estado(c,h,mach))
                    polar_cache[key]=(v,q,alpha,ac)
                v,q,alpha,ac=polar_cache[key]
                v=st.get('velocidad_m_s',v);q=st.get('q_pa',q)
                alpha=alpha_estado(st);beta=st['beta']
                gamma=st.get('dh_dt_m_s',0.)/v+st.get('dv_dt_m_s2',0.)/G
                idle=st.get('empuje_idle_n',0.)/(m0*G)
                coefficients=(q*st.get('cd0',ac['cd0']) if st.get('rating_temporal_cumple') is not False else math.inf,st.get('k',ac['k'])*beta*beta/q,beta*gamma,alpha,idle)
                if st.get('metodo_trayectoria')=='energia_disponible':
                    energy_coefficients.append(coefficients)
                    fraction=st.get('throttle_requerido',st.get('ratio_empuje',c.get('mision',{}).get('fraccion_empuje_ascenso',.94)))
                    factor=st.get('factor_energia',1+v/G*st.get('dV_dh',0.))
                    roc_min=c['ascenso'].get('roc_min_ascenso_energia_m_s',0.)
                    # Validar también cuando todavía no se ha construido la malla.
                    carga_empuje_ascenso_energia(1.,q,st.get('cd0',ac['cd0']),st.get('k',ac['k']),beta,alpha,fraction,
                        velocidad_m_s=v,factor_energia=factor,roc_min_m_s=roc_min)
                    energy_minimum.append((coefficients[0],st.get('k',ac['k'])*beta*beta/q,
                        beta*roc_min*factor/v,alpha*fraction))
                else:path_coefficients.append(coefficients)
                clmax=st.get('clmax',ac['clmax_clean'])
                # El integrador ya conoce la configuración real de cada estado.
                # No sobrescribirla por una altura absoluta: un ascenso limpio
                # o un aeropuerto elevado no equivalen a flaps de despegue.
                stall_limits.append(q*clmax/beta)
            if stall_limits: ws_limits['perdida_trayectoria']=min(stall_limits)
        # El Treq observado=f*Tdisponible es sólo diagnóstico. La resistencia
        # con un ROC mínimo explícito sí define una condición independiente
        # de potencia para alcanzar esas alturas, sin imponer tiempo CSV.
        if not path_coefficients:curves.pop('trayectoria',None)
        if energy_minimum:curves['potencia_minima_ascenso_energia']=[]
        diagnostic_curves={'ascenso_energia_disponible':[]} if energy_coefficients else {}
        level_coefficients=[]
        for st in mission['estados_nivelados']:
            at=isa(st['h']);v=st['mach']*at['a_m_s'];q=.5*at['rho_kg_m3']*v*v
            alpha=alpha_estado(st)
            level_coefficients.append((q*st.get('cd0',aero['cd0']),st.get('k',k)*st['beta']**2/q,alpha))
        phase_records=[]
        cd_oei=incremento_cd_oei(c)
        delta_gear=aero.get('delta_cd_tren_to',0.)
        if not math.isfinite(delta_gear) or delta_gear<0:raise ValueError('delta_cd_tren_to debe ser no negativo')
        warnings=[]
        if energy_coefficients:
            warnings.append('Ascenso por energía: demanda observada sólo diagnóstica; dimensiona la potencia mínima D/(fracción·alpha) con ROC mínimo explícito, sin duración CSV. Empuje, CLmax y rating se comprueban en el vuelo integrado.')
            if c['ascenso'].get('roc_min_ascenso_energia_m_s',0.)==0 and c.get('seleccion',{}).get('margen_tw',0.)<=0:
                warnings.append('Potencia mínima de ascenso con ROC=0 y margen T/W=0 representa la frontera T=D; por sí sola no garantiza ascenso positivo. Otra restricción puede aportar margen; se verifica el vuelo integrado.')
        if 'delta_cd_tren_to' not in aero:
            warnings.append('Primer segmento: falta drag de tren explícito; delta_cd_tren_to=0 es hipótesis no validada')
        if 'cd0_trim_oei' not in c['propulsion'] and 'cd0_trim_oei' not in ap:
            warnings.append('Drag de trim/yaw OEI no definido: se usa cero; no acredita equilibrio lateral')
        def phase(x,beta,height,phase_name,speed_factor,rating,operating,gradient,label,gear=0.,duration=None):
            delta=c['ascenso'].get('delta_isa_k',ap['delta_isa_k'])
            at=isa(height,delta);rho_phase=at['rho_kg_m3']
            initial=polar_fase(c,height,.25)
            v=speed_factor*math.sqrt(2*beta*x/(rho_phase*initial['clmax_'+phase_name]))
            mach=v/at['a_m_s'];local=polar_fase(c,height,mach);q=.5*rho_phase*v*v
            engine=estado_motor(c,self.mapa,height,mach,rating=rating,motores_operativos=operating,
                tiempo_s=duration,delta_isa_k=delta)
            cd_key='cd0' if phase_name=='clean' else 'cd0_'+phase_name
            cd=local[cd_key]+gear+(cd_oei if operating<n else 0.)
            kphase=local.get('k_'+phase_name,local['k'])
            required=carga_empuje(x,q,cd,kphase,beta,engine['alpha'],gradient)
            if engine['rating_temporal_cumple'] is False:required=math.inf
            phase_records.append(dict(fase=label,ws_n_m2=x,beta=beta,h=height,mach=mach,q_pa=q,
                cd0=cd,k=kphase,rating=rating,alpha=engine['alpha'],motores_operativos=operating,
                gradiente_exigido=gradient,tw_requerido=required,
                rating_temporal_cumple=engine['rating_temporal_cumple'],advertencias=engine['advertencias']))
            return required
        for x in ws_values:
            levels = [(aa/x+bb*x)/alpha for aa,bb,alpha in level_coefficients]
            curves["crucero_y_reservas"].append(max(levels,default=0.))
            if "trayectoria" in curves:
                trajectory=[max(aa/x+bb*x+cc,idle)/alpha for aa,bb,cc,alpha,idle in path_coefficients]
                curves["trayectoria"].append(max(trajectory,default=0.))
            if energy_coefficients:
                values=[max(aa/x+bb*x+cc,idle)/alpha for aa,bb,cc,alpha,idle in energy_coefficients]
                diagnostic_curves['ascenso_energia_disponible'].append(max(values))
                minimum=[(aa/x+bb*x+cc)/alpha for aa,bb,cc,alpha in energy_minimum]
                curves['potencia_minima_ascenso_energia'].append(max(minimum))
            if "giro_sostenido" in curves:
                man=c["maniobras"];h=man["altitud_m"];mach=man["mach"]
                at=isa(h);v=mach*at["a_m_s"];q=.5*at["rho_kg_m3"]*v*v
                from .aerodinamica import parametros_estado
                ac=parametros_estado(c,h,mach);alpha=estado_motor(c,self.mapa,h,mach,rating='max_continuo')['alpha']
                beta=man.get("beta",1.);load=1/math.cos(math.radians(man["inclinacion_deg"]))
                req=(q*ac["cd0"]/x+ac["k"]*(load*beta)**2*x/q)/alpha
                if load*beta*x/q>ac["clmax_clean"]: req=math.inf
                curves["giro_sostenido"].append(req)
            h1=ap['altitud_m']+c['ascenso'].get('altura_primer_segmento_m',0.)
            h2=ap['altitud_m']+c['ascenso'].get('altura_segundo_segmento_m',ap['altura_pantalla_m'])
            hf=ap['altitud_m']+c['ascenso'].get('altura_final_to_m',457.2)
            hg=ap['altitud_m']+c['ascenso'].get('altura_go_around_m',0.)
            first=gradients.get('primero',{2:0.,3:.003,4:.005}[n])
            curves['ascenso_oei_1_segmento'].append(phase(x,beta_to,h1,'to',ap['factor_vlof_vs'],
                'takeoff',n-1,max(first,1e-9),'primer_segmento',gear=delta_gear,
                duration=c['ascenso'].get('tiempo_rating_primer_segmento_s')))
            curves['ascenso_oei_2_segmento'].append(phase(x,beta_to,h2,'to',ap['factor_v2_vs'],
                'takeoff',n-1,gradients['segundo'],'segundo_segmento',
                duration=c['ascenso'].get('tiempo_rating_segundo_segmento_s')))
            curves['oei_final_to'].append(phase(x,c['ascenso']['beta_final_to'],hf,'clean',
                c['ascenso']['factor_vfinal_vs_clean'],'max_continuo',n-1,gradients['final'],'final_to'))
            delta=c['ascenso'].get('delta_isa_k',ap['delta_isa_k'])
            at=isa(c['ascenso']['altitud_aeo_m'],delta);v=c['ascenso']['mach_aeo']*at['a_m_s'];q=.5*at['rho_kg_m3']*v*v
            ac=polar_fase(c,c['ascenso']['altitud_aeo_m'],c['ascenso']['mach_aeo'])
            en=estado_motor(c,self.mapa,c['ascenso']['altitud_aeo_m'],c['ascenso']['mach_aeo'],rating='max_continuo',delta_isa_k=delta)
            curves['ascenso_aeo'].append(carga_empuje(x,q,ac['cd0'],ac['k'],c['ascenso']['beta_aeo'],en['alpha'],c['ascenso']['gradiente_aeo']))
            phase_records.append(dict(fase='ascenso_aeo',ws_n_m2=x,h=c['ascenso']['altitud_aeo_m'],mach=c['ascenso']['mach_aeo'],
                beta=c['ascenso']['beta_aeo'],q_pa=q,cd0=ac['cd0'],k=ac['k'],rating='max_continuo',alpha=en['alpha'],
                motores_operativos=n,gradiente_exigido=c['ascenso']['gradiente_aeo'],tw_requerido=curves['ascenso_aeo'][-1],
                rating_temporal_cumple=en['rating_temporal_cumple'],advertencias=en['advertencias']))
            h=c['ascenso']['techo_m'];mach=c['mision']['mach_crucero'];at=isa(h,delta);v=mach*at['a_m_s'];q=.5*at['rho_kg_m3']*v*v
            ac=polar_fase(c,h,mach);en=estado_motor(c,self.mapa,h,mach,rating='max_continuo',delta_isa_k=delta)
            curves['techo_roc'].append(carga_empuje(x,q,ac['cd0'],ac['k'],c['ascenso']['beta_techo'],en['alpha'],c['ascenso']['roc_techo_m_s']/v))
            phase_records.append(dict(fase='techo_roc',ws_n_m2=x,h=h,mach=mach,beta=c['ascenso']['beta_techo'],q_pa=q,
                cd0=ac['cd0'],k=ac['k'],rating='max_continuo',alpha=en['alpha'],motores_operativos=n,
                gradiente_exigido=c['ascenso']['roc_techo_m_s']/v,tw_requerido=curves['techo_roc'][-1],
                rating_temporal_cumple=en['rating_temporal_cumple'],advertencias=en['advertencias']))
            if ap['factor_vga_vs']>1.4:raise ValueError('Go-around25.121(d) requiere velocidad no superior a1.4VSR')
            curves['go_around_oei'].append(phase(x,beta_l,hg,'approach',ap['factor_vga_vs'],
                'go_around',n-1,gradients['aproximacion'],'go_around',
                duration=c['ascenso'].get('tiempo_rating_go_around_s')))
            if x not in self.cache_to:
                self.cache_to[x] = tw_despegue(x,c,self.mapa)
            curves["despegue_pista"].append(self.cache_to[x])
            if "campo_compensado" in curves:
                key=("campo",x)
                if key not in self.cache_to: self.cache_to[key]=tw_campo(x,c,self.mapa)
                curves["campo_compensado"].append(self.cache_to[key])
        envelope = [max(values[i] for values in curves.values()) for i in range(len(ws_values))]
        return {"masa_referencia_kg":m0,"ws_n_m2": list(ws_values), "curvas_tw": curves,
                "curvas_diagnosticas":diagnostic_curves,"envolvente_tw": envelope,
                "limites_ws_max": ws_limits, "limite_ws_min_envergadura": gate_min,
                "beta_landing": beta_l, "gradientes_oei": gradients,
                "fases_actuacion":phase_records,"advertencias_actuaciones":list(dict.fromkeys(warnings+[w for row in phase_records for w in row['advertencias']])),
                "referencia_empuje":"T/W TO neto instalado SL total; Nop/N una vez"}

    def seleccionar(self, diagram):
        sel = self.cfg["seleccion"]
        xmax = min(v if k=='capacidad_combustible' else v/(1+sel['margen_ws']) for k,v in diagram['limites_ws_max'].items())
        diagram['limite_ws_max_con_margen']=xmax
        xmin = diagram["limite_ws_min_envergadura"]
        candidates = []
        for i, x in enumerate(diagram["ws_n_m2"]):
            required=max(sel["tw_min"],diagram["envolvente_tw"][i]*(1+sel["margen_tw"]))
            tw=tw_disponible(self.cfg,diagram['masa_referencia_kg'],required) if self.cfg['propulsion'].get('modo_empuje')=='fijo' else required
            if tw+1e-12<required:continue
            if xmin <= x <= xmax and tw <= sel["tw_max"]:
                candidates.append((abs(x-sel["ws_objetivo_n_m2"]), x, tw, i))
        if not candidates:
            raise ValueError(f"No hay punto factible en la malla W/S. Envergadura exige W/S >= {xmin:.0f}; "
                             f"pérdida/pista con margen exige <= {xmax:.0f}. Amplía la malla o revisa requisitos.")
        _, x, tw, i = min(candidates)
        governing = max(diagram["curvas_tw"],key=lambda key: diagram["curvas_tw"][key][i])
        curve_governing=governing
        if sel["tw_min"]>=diagram["envolvente_tw"][i]*(1+sel["margen_tw"]):
            governing="minimo_tw_prescrito"
        return {"ws_n_m2": x,"tw": tw,"restriccion_gobernante": governing,
                "curva_actuacion_mas_exigente":curve_governing,
                "criterio": "W/S factible más próximo al objetivo prescrito; no es optimización de MTOW"}
