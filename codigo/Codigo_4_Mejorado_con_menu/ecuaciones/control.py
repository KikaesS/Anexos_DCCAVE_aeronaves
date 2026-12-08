"""CG por componentes/tanques y trimado lineal ala-cola en SI.

Equilibrio Lw+Lh=W y suma de momentos=0. Derivadas y límites son entradas
conceptuales, no datos CFD ni una demostración de control Part 25.
"""
import math
from .atmosfera import G,isa


def trimar(cl_total,x_cg_mac,sh_s,brazo_mac,params,cm0=0.):
    if min(sh_s,brazo_mac,params['eta_h'],params['a_h_por_rad'],params['a_wf_por_rad'])<=0:
        raise ValueError('Geometría o derivadas inválidas para trim')
    eta=params['eta_h'];ah=params['a_h_por_rad'];aw=params['a_wf_por_rad']
    a=params.get('xac_wf_mac',.25)
    clh=(cm0+(x_cg_mac-a)*cl_total)/(eta*sh_s*brazo_mac)
    clw=cl_total-eta*sh_s*clh
    alpha=(clw-params.get('cl0_ala',.2))/aw
    wash=params['downwash_derivada']
    eps0=math.radians(params.get('downwash_cero_deg',0.))
    required=clh/ah-(1-wash)*alpha+eps0
    imin,imax=[math.radians(params[k]) for k in ('incidencia_h_min_deg','incidencia_h_max_deg')]
    incidence=min(imax,max(imin,required))
    tau=params['eficacia_elevador']
    if not 0<tau<=1: raise ValueError('Eficacia elevador fuera (0,1]')
    elevator=(clh/ah-(1-wash)*alpha-incidence+eps0)/tau
    lift_res=clw+eta*sh_s*clh-cl_total
    moment_res=cm0+(x_cg_mac-a)*clw-eta*sh_s*(a+brazo_mac-x_cg_mac)*clh
    ok=params['cl_h_min']<=clh<=params['cl_h_max'] and abs(math.degrees(elevator))<=params['elevador_max_deg']
    return {'cl_ala':clw,'cl_cola':clh,'alpha_deg':math.degrees(alpha),
            'incidencia_h_deg':math.degrees(incidence),'elevador_deg':math.degrees(elevator),
            'residuo_sustentacion':lift_res,'residuo_momento':moment_res,'cumple':ok}


def combustible_por_tanques(fuel,geometry,cfg):
    """Consumo central primero o proporcional; todas posiciones editables.

    Los tanques de ala se agrupan longitudinalmente; no modela balance lateral.
    Se permite evaluar una carga imposible para reportarla, sin ocultarla.
    """
    control=cfg['control'];mac=geometry['ala']['mac_m']
    le=geometry['ala'].get('x_lemac_m',cfg['estabilidad']['x_lemac_fraccion_lf']*geometry['fuselaje']['longitud_m'])
    f=geometry['combustible'];rho=cfg['combustible']['densidad_kg_m3']
    wing=f['alas_util_m3']*rho;central=f['central_util_m3']*rho
    if fuel<-.001: raise ValueError('Combustible negativo al calcular CG')
    fuel=max(0.,fuel)
    if control.get('consumo_tanques','central_primero')=='central_primero':
        fw=min(fuel,wing);fc=fuel-fw
    else:
        fw=fuel*wing/(wing+central);fc=fuel-fw
    return [{'grupo':'fuel_ala','masa_kg':fw,'x_m':le+control['x_tanque_ala_mac']*mac},
            {'grupo':'fuel_central','masa_kg':fc,'x_m':le+control['x_tanque_central_mac']*mac}]


def evaluar(cfg,geometry,weight,mission,m0,point):
    p={**cfg['estabilidad'],**cfg['control']}
    s=geometry['ala']['superficie_m2'];mac=geometry['ala']['mac_m']
    lf=geometry['fuselaje']['longitud_m'];le=geometry['ala'].get('x_lemac_m',p['x_lemac_fraccion_lf']*lf)
    sh=geometry['empenajes']['horizontal_m2'];lh=geometry['empenajes'].get('brazo_horizontal_m',cfg['geometria']['brazo_horizontal_m'])
    actual_vh=sh*lh/(s*mac)
    np=p['xac_wf_mac']+p['eta_h']*p['a_h_por_rad']/p['a_wf_por_rad']*(1-p['downwash_derivada'])*actual_vh+p['correccion_fuselaje_mac']
    components=weight.get('componentes',[])
    if components and abs(sum(r['masa_kg'] for r in components)-weight['oew_vvip_kg'])<.01:
        parts=[(r['masa_kg'],r['x_m']) for r in components]
    else:
        parts=[(weight['vacio_sin_crew_kg'],p['x_vacio_fraccion_lf']*lf),
               (weight['crew_real_kg'],p['x_crew_fraccion_lf']*lf),
               (weight['interior_adicional_kg'],p['x_vvip_fraccion_lf']*lf),
               (weight['sistemas_adicionales_kg'],p['x_sistemas_fraccion_lf']*lf),
               (weight['redundancia_adicional_kg'],p['x_redundancia_fraccion_lf']*lf)]
        if weight.get('margen_integracion_kg',0.):
            parts.append((weight['margen_integracion_kg'],p['x_vacio_fraccion_lf']*lf))
    dry=weight['oew_vvip_kg']+weight['payload_kg']
    fuel0=mission.get('combustible_inicial_kg',mission['combustible_vuelo_kg'])
    states=[('despegue',fuel0),('destino',mission.get('combustible_destino_kg',max(0.,fuel0-mission['trip_kg']))),('sin fuel util',0.)]
    for seg in mission['segmentos']:
        for name,key in [('inicio','masa_inicio_kg'),('fin','masa_fin_kg')]:
            states.append((seg['segmento']+'/'+name,max(0.,seg[key]-dry)))
    # La transferencia puede terminar antes del contacto: el máximo interior
    # supera el fuel de ambos extremos. Recoger extremos de la trayectoria y
    # del integrador evita omitir ese caso sin duplicar cada subpaso en trim.
    trajectory=mission.get('estados_trayectoria',[])
    if trajectory:
        fuel_states=[max(0.,st['combustible_kg'] if 'combustible_kg' in st else st['masa_kg']-dry) for st in trajectory]
        states.extend([('mínimo fuel de trayectoria',min(fuel_states)),('máximo fuel de trayectoria',max(fuel_states))])
    if 'max_masa_vuelo_kg' in mission:
        states.append(('máximo fuel en vuelo',max(0.,mission['max_masa_vuelo_kg']-dry)))
    # CG(fuel) es una función racional monótona mientras no cambie el tanque
    # que se vacía. El límite del tanque central puede ser un extremo de CG.
    wing_capacity=geometry['combustible']['alas_util_m3']*cfg['combustible']['densidad_kg_m3']
    flight_fuels=[fuel for name,fuel in states if name!='sin fuel util']
    if (cfg['control'].get('consumo_tanques','central_primero')=='central_primero'
            and min(flight_fuels)<wing_capacity<max(flight_fuels)):
        states.append(('central recién vacío',wing_capacity))
    cases=[];trims=[]
    loads=[('nominal',1.,cfg['masas'].get('x_payload_nominal_fraccion_lf',p['x_payload_fraccion_lf'])),('delantero',1.,p['x_payload_delantero_fraccion_lf']),
           ('trasero',1.,p['x_payload_trasero_fraccion_lf']),('media carga',.5,p['x_payload_fraccion_lf']),('sin payload',0.,p['x_payload_fraccion_lf'])]
    for load,frac,px in loads:
        for state,fuel in states:
            tanks=combustible_por_tanques(fuel,geometry,cfg)
            entries=parts+[(weight['payload_kg']*frac,px*lf)]+[(r['masa_kg'],r['x_m']) for r in tanks]
            mass=sum(m for m,x in entries);cg=sum(m*x for m,x in entries)/mass;cgmac=(cg-le)/mac
            label=load+' / '+state
            cases.append({'caso':label,'masa_kg':mass,'fuel_kg':fuel,'x_cg_m':cg,'x_cg_mac':cgmac,'margen_estatico':np-cgmac})
            # Las condiciones extremas de carga se verifican en crucero y aproximación.
            for phase in ('crucero','aterrizaje','despegue'):
                if phase=='crucero':
                    atm=isa(cfg['control'].get('altitud_trim_crucero_m',11000));v=cfg['mision']['mach_crucero']*atm['a_m_s']
                    cm=p['cm0_limpio'];clmax=cfg['aerodinamica']['clmax_clean']
                else:
                    ap=cfg['aeropuerto'];atm=isa(ap['altitud_m'],ap['delta_isa_k'])
                    clmax=cfg['aerodinamica']['clmax_landing' if phase=='aterrizaje' else 'clmax_to']
                    # Velocidad basada en masa del caso: verifica control, no una pista nueva.
                    factor=ap['factor_vga_vs'] if phase=='aterrizaje' else ap['factor_v2_vs']
                    v=factor*math.sqrt(2*mass*G/(atm['rho_kg_m3']*s*clmax))
                    cm=p['cm0_landing' if phase=='aterrizaje' else 'cm0_to']
                q=.5*atm['rho_kg_m3']*v*v
                tr=trimar(mass*G/(q*s),cgmac,sh/s,lh/mac,p,cm)
                tr['cumple']=tr['cumple'] and 0<=tr['cl_ala']<=clmax
                trims.append({'caso':label,'fase':phase,**tr})
    return {'x_np_mac':np,'casos_cg':cases,'margen_estatico_min':min(r['margen_estatico'] for r in cases),
            'trim':trims,'trim_cumple':all(r['cumple'] for r in trims),
            'residuo_trim_max':max(max(abs(r['residuo_momento']),abs(r['residuo_sustentacion'])) for r in trims),
            'nota':'Componentes y tanques por estaciones configuradas; trim lineal; sin dinámica ni derivadas CFD.'}
