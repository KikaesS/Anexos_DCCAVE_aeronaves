"""Initial sizing: polar al CL real, fases separadas, motor fijo y matching.

Método de prelayout; no reemplaza la trayectoria integrada. La formulación
de matching Loftin/Scholz es la declarada en main_informe_zara, pp41–45.
"""
from copy import deepcopy
import math
from .atmosfera import G,isa
from .aerodinamica import parametros_estado
from .geometria import dimensionar
from .pesos import masas
from .propulsion import empuje_referencia_n,MapaMotor
from .raymer import contexto,resolver_parametro
from .convenciones_mision import alcance_preliminar
from .dimensionamiento_pdf import evaluar_diseno,clmax_para_matching
from .prelayout_pdf import resumir_geometria


def crucero_polar_analitico(beta_inicio,tiempo_s,ws,q,cd0,k,ct_h):
    """dm/dt=−cT·D/g; solución exacta para polar/altura/TAS constantes.

    beta=m/m0; S=m0*g/ws. a,b son independientes de m0. Si la tangente
    cruza cero la hipótesis agotó físicamente toda la masa y se rechaza.
    """
    if min(beta_inicio,ws,q,cd0,k,ct_h)<=0 or tiempo_s<0:raise ValueError('Dominio inválido de crucero analítico')
    a=ct_h/3600*q*cd0/ws;b=ct_h/3600*k*ws/q
    angle=math.atan(beta_inicio*math.sqrt(b/a))-math.sqrt(a*b)*tiempo_s
    if angle<=0:raise ValueError('Duración de crucero agota la masa en la polar analítica')
    return math.sqrt(a/b)*math.tan(angle)


def fraccion_crucero_media(beta_inicio,range_m,v,ws,q,cd0,k,ct_h):
    """Breguet con L/D a masa media aritmética; punto fijo interno trazado."""
    fraction=.7
    for i in range(250):
        beta=.5*beta_inicio*(1+fraction);cl=beta*ws/q
        ld=cl/(cd0+k*cl*cl)
        target=math.exp(-range_m/v/3600*ct_h/ld)
        if abs(target-fraction)<1e-12:return target,ld,cl,i+1
        fraction=.5*(fraction+target)
    raise RuntimeError('No converge la eficiencia a masa media de crucero')


def matching_academico(cfg,cd0,k,*,ws_values=None):
    """T/W instalado total: la pérdida de un motor aparece UNA vez."""
    opt=cfg.get('initial_sizing',{});a,clmax_sources=clmax_para_matching(cfg);ap=cfg['aeropuerto']
    n=cfg['propulsion']['numero_motores'];ar=a['ar'];h=opt.get('altitud_crucero_m',10668.)
    atm=isa(h);v=cfg['mision']['mach_crucero']*atm['a_m_s'];q=.5*atm['rho_kg_m3']*v*v
    sigma=isa(ap['altitud_m'],ap['delta_isa_k'])['rho_kg_m3']/isa(0)['rho_kg_m3']
    alpha=opt.get('alpha_crucero_sobre_empuje_to',.20)
    if not 0<alpha<=1:raise ValueError('Matching requiere alpha crucero en(0,1]')
    beta=opt.get('beta_inicio_crucero_matching',.97*.985);bl=ap['beta_landing_diseno']
    clto=a['clmax_to']/1.2**2;cll=a['clmax_landing']/1.3**2
    def efficiency(cl,gear=0.):
        parasite=opt.get('cd0_baja_velocidad',a['cd0'])+max(0.,.05*cl-.055)+gear
        return cl/(parasite+cl*cl/(math.pi*ar*opt.get('e_flaps',.7)))
    eto=efficiency(clto);el=efficiency(cll);elg=efficiency(cll,.015)
    gradients={2:(.024,.021),3:(.027,.024),4:(.030,.027)}
    gto,gapp=gradients[n]
    wsmax=.107*sigma*a['clmax_landing']*ap['pista_landing_m']/bl
    rows=[]
    for ws_kg in (ws_values or [float(x) for x in range(300,1001)]):
        ws=ws_kg*G
        drag=q*cd0/(beta*ws)+beta*ws*k/q
        curves={'despegue':2.34*ws_kg/(ap['pista_to_m']*sigma*a['clmax_to']),
                'segundo_segmento_oei':n/(n-1)*(1/eto+gto),
                'aproximacion_oei':bl*n/(n-1)*(1/el+gapp),
                'aterrizaje_aeo':bl*(1/elg+.032),
                'crucero':beta/alpha*drag,
                'techo_inicial':beta/alpha*(drag+opt.get('roc_inicio_crucero_m_s',1.524)/v)}
        governing=max(curves,key=curves.get)
        rows.append({'ws_kg_m2':ws_kg,'ws_n_m2':ws,**curves,'tw_requerido':curves[governing],
                     'restriccion_activa':governing,'aterrizaje_admisible':ws_kg<=wsmax})
    feasible=[r for r in rows if r['aterrizaje_admisible']]
    chosen=min(feasible,key=lambda r:(r['tw_requerido'],-r['ws_kg_m2'])) if feasible else None
    return {'curvas':rows,'punto_minimo_tw':chosen,'limite_ws_aterrizaje_kg_m2':wsmax,
            'alpha_crucero':alpha,'beta_crucero':beta,'beta_segundo_segmento':1.,
            'fuentes_clmax':clmax_sources,
            'nota':'Método académico Loftin/Scholz; alpha es una entrada aproximada, no un deck de GEnx. Segundo segmento referido a MTOW, no MLW.',
            'fuente':'main_informe_zara-1.pdf pp41–43; CS25.121 gradientes de referencia, sin demostración de certificación'}


def initial_sizing(root,cfg,models,zonas):
    c=deepcopy(cfg);opt=c.get('initial_sizing',{});p=c['masas'];req=c['mision']
    ws=c['seleccion']['ws_objetivo_n_m2'];ar=c['aerodinamica']['ar']
    m=opt.get('semilla_m0_kg',c['solver']['semilla_mtow_kg']);tol=opt.get('tolerancia_relativa',1e-9)
    if min(ws,ar,m,tol)<=0:raise ValueError('Initial sizing requiere WS, AR, semilla y tolerancia positivos')
    h=opt.get('altitud_crucero_m',10668.);atm=isa(h);v=req['mach_crucero']*atm['a_m_s']
    q=.5*atm['rho_kg_m3']*v*v
    start=opt.get('fraccion_start',.97);climb=opt.get('fraccion_ascenso',1.0065-.0325*req['mach_crucero'])
    descent=opt.get('fraccion_descenso',.99);landing=opt.get('fraccion_aterrizaje',.995)
    if any(not 0<f<=1 for f in (start,climb,descent,landing)):raise ValueError('Fracciones iniciales deben estar en (0,1]')
    multiplier=opt.get('multiplicador_combustible',1.)
    if not 1<=multiplier<=1.2:raise ValueError('Multiplicador de combustible fuera de [1,1.2]')
    distance_info=alcance_preliminar(req)
    distance=distance_info['principal_equivalente_nmi']+distance_info['alternativo_nmi']
    wait=req.get('espera_min',0.)*60
    ct_source=resolver_parametro(c,'propulsion.tsfc_crucero_h_inv',contexto(c))
    if c.get('_tsfc_catalogo') is not None:
        # El catálogo fue elegido explícitamente y sustituyó al selector al
        # cargar. Evaluar el mapa ya anclado al mismo h/M que el sizing,
        # como first_order y la misión integrada, sin restaurar el selector.
        model=MapaMotor(root/c['propulsion']['archivo_mapa_motor'],c['propulsion'].get('factor_tsfc',1.))
        rating=c['propulsion'].get('rating_referencia_tsfc','max_continuo') if model.tiene_ratings else 'takeoff'
        ct=model.evaluar(h,req['mach_crucero'],rating=rating)[1]
        ct_source={**c['_tsfc_catalogo'],'valor':ct,
            'nota_evaluacion':'TSFC en el h/M de initial sizing mediante el mapa anclado al catálogo; forma fuera del punto publicada sólo como hipótesis.',
            'altitud_evaluacion_m':h,'mach_evaluacion':req['mach_crucero'],'rating_evaluacion':rating}
    elif ct_source:ct=ct_source['valor']
    elif 'tsfc_crucero_h_inv' in opt:
        ct=opt['tsfc_crucero_h_inv'];ct_source={'valor':ct,'metodo':'entrada_initial_sizing','edicion':None}
    else:
        ct=MapaMotor(root/c['propulsion']['archivo_mapa_motor'],c['propulsion'].get('factor_tsfc',1.)).evaluar(h,req['mach_crucero'])[1]
        ct_source={'valor':ct,'metodo':'mapa_configurado','edicion':None,
            'archivo':c['propulsion']['archivo_mapa_motor'],'altitud_evaluacion_m':h,'mach_evaluacion':req['mach_crucero']}
    ce=opt.get('tsfc_espera_h_inv',.8*ct)
    if not all(math.isfinite(x) and x>0 for x in (ct,ce)):raise ValueError('Consumo específico debe ser positivo y finito')
    wait_source={'valor':ce,'metodo':'entrada_initial_sizing' if 'tsfc_espera_h_inv' in opt else 'hipotesis_0_8_TSFC_crucero','edicion':None}
    contingency=req.get('contingencia_fraccion_trip',0.)
    reserve=req.get('reserva_final_kg',req.get('reserva_final_min_kg',0.))
    if not isinstance(contingency,(int,float)) or isinstance(contingency,bool) or not math.isfinite(contingency) or not 0<=contingency<=1:
        raise ValueError('Contingencia de viaje debe ser una fracción finita entre 0 y 1')
    if not isinstance(reserve,(int,float)) or isinstance(reserve,bool) or not math.isfinite(reserve) or reserve<0:
        raise ValueError('Reserva final debe ser no negativa y finita')
    design_opt=opt.get('punto_diseno',{})
    design_method=design_opt.get('metodo','legacy')
    if design_method not in ('legacy','raymer_v4','loftin_pdf1'):raise ValueError('Método de punto de diseño desconocido')
    if 'aplicar' in design_opt and not isinstance(design_opt['aplicar'],bool):raise ValueError('punto_diseno.aplicar debe ser booleano')
    apply_design=design_method!='legacy' and design_opt.get('aplicar',False)
    if apply_design and design_opt.get('criterio')=='motor_fijo' and c['propulsion'].get('modo_empuje')!='fijo':
        raise ValueError('Criterio motor_fijo requiere propulsion.modo_empuje=fijo y empuje explícito')
    previous_polar=None;design=None
    history=[];relax=opt.get('relajacion',.6)
    if not 0<relax<=1:raise ValueError('Relajación debe estar en (0,1]')
    for it in range(1,int(opt.get('iteraciones_max',400))+1):
        tw=(empuje_referencia_n(c)/(m*G) if c['propulsion'].get('modo_empuje')=='fijo' else c['seleccion']['tw_min'])
        old_ws,old_tw=ws,history[-1]['tw'] if history else tw
        if design_method!='legacy':
            ref=previous_polar or {'cd0':c['aerodinamica']['cd0'],'k':1/(math.pi*ar*c['aerodinamica']['e'])}
            design=evaluar_diseno(c,ref['cd0'],ref['k'],m,tw_instalado=tw if c['propulsion'].get('modo_empuje')=='fijo' else None)
            point=design.get('punto_elegido')
            if apply_design and point is not None:
                ws=point['ws_n_m2'];tw=point['tw']
            # Una semilla puede carecer de región aun cuando la masa cerrada
            # sí la tenga. Mantener WS permite cerrar y devolver el diagnóstico.
            # La falta de candidato final se marca como comprobación fallida.
        c['_tw_actual']=tw
        geometry=dimensionar(m,{'ws_n_m2':ws,'tw':tw},c,zonas,models['longitud'])
        c['_geometria_actual']=geometry
        polar=parametros_estado(c,h,req['mach_crucero'],geometry)
        previous_polar=polar
        cd0=polar['cd0'];k=polar['k'];emax=1/(2*math.sqrt(cd0*k))
        method=opt.get('metodo_crucero','masa_media_breguet')
        if method=='masa_media_breguet':
            fc,ld,cl,inner=fraccion_crucero_media(start*climb,distance*1852,v,ws,q,cd0,k,ct)
        elif method=='polar_analitica':
            end=crucero_polar_analitico(start*climb,distance*1852/v,ws,q,cd0,k,ct)
            fc=end/(start*climb);cl=.5*(start*climb+end)*ws/q;ld=cl/(cd0+k*cl*cl);inner=1
        else:raise ValueError('Método de crucero initial no admitido')
        fw=math.exp(-wait*ce/(3600*emax))
        final=start*climb*fc*descent*fw*landing
        # La contingencia es combustible cargado sobre el viaje al destino;
        # no es una fase quemada ni un porcentaje del alternativo/espera.
        # El crucero legado conserva la distancia conjunta para no cambiar
        # sus hipótesis al incorporar una reserva antes ignorada.
        trip_cruise=fc
        if distance!=distance_info['nominal_nmi']:
            trip_distance=distance_info['nominal_nmi']*1852
            if method=='masa_media_breguet':
                trip_cruise=fraccion_crucero_media(start*climb,trip_distance,v,ws,q,cd0,k,ct)[0]
            else:
                trip_cruise=crucero_polar_analitico(start*climb,trip_distance/v,ws,q,cd0,k,ct)/(start*climb)
        trip_fraction=start*climb*trip_cruise*descent*landing
        contingency_fraction=contingency*(1-trip_fraction)
        fuel_fraction=multiplier*((1-final)+contingency_fraction)
        if fuel_fraction>=1:raise ValueError('Fracción de combustible >=1')
        weight=masas(m,c,models['oew'],geometry,c.get('_modelo_componentes'))
        target=(weight['oew_vvip_kg']+p['payload_kg']+reserve)/(1-fuel_fraction)
        error=(target-m)/m
        point_error=max(abs(ws/old_ws-1),abs(tw/old_tw-1)) if apply_design else 0.
        history.append({'iteracion':it,'m0_kg':m,'m0_balance_kg':target,'residuo_relativo':error,
            'fraccion_vacio':weight['oew_vvip_kg']/m,'fraccion_combustible_sin_reserva_absoluta':fuel_fraction,
            'fraccion_contingencia_sin_multiplicador':contingency_fraction,
            'ld_crucero':ld,'fraccion_crucero':fc,'tw':tw,'ws_n_m2':ws,'residuo_punto_diseno':point_error})
        if abs(error)<tol and point_error<max(tol,1e-10):break
        m+=relax*(target-m)
        if not math.isfinite(m) or m<=0:raise ValueError('Balance initial divergente')
    else:raise RuntimeError('Initial sizing no converge; revisar masa, polar y misión')
    fuel=m*fuel_fraction+reserve;s=m*G/ws;b=math.sqrt(ar*s)
    if design_method!='legacy':
        matching=evaluar_diseno(c,cd0,k,m,tw_instalado=tw if c['propulsion'].get('modo_empuje')=='fijo' else None)
        # El check se hace sobre el avión realmente cerrado incluso en modo
        # comparación (aplicar=false), no sobre el óptimo sugerido.
        check_cfg=deepcopy(c);check_cfg['seleccion'].update(ws_objetivo_n_m2=ws,tw_min=tw)
        check_cfg['initial_sizing']['punto_diseno']['criterio']='manual'
        actual=evaluar_diseno(check_cfg,cd0,k,m,tw_instalado=tw)
        actual_point=actual['punto_elegido']
        design_checks=actual['comprobaciones']
        if apply_design:
            design_checks.append({'nombre':'punto automático disponible para la masa cerrada','cumple':matching['punto_elegido'] is not None})
        matching['punto_calculado']=actual_point
        matching['aplicado_al_balance']=apply_design
        matching['evaluacion_propuesta']={key:deepcopy(matching[key]) for key in ('comprobaciones','factible','completo_matching','escenarios_operativos')}
        for key in ('comprobaciones','factible','completo_matching','escenarios_operativos'):
            matching[key]=deepcopy(actual[key])
    else:
        matching=matching_academico(c,cd0,k)
        actual_point=matching_academico(c,cd0,k,ws_values=[ws/G])['curvas'][0]
        design_checks=[{'nombre':'carga alar admisible por aterrizaje','cumple':actual_point['aterrizaje_admisible'],
            'valor_kg_m2':ws/G,'limite_kg_m2':matching['limite_ws_aterrizaje_kg_m2']},
            {'nombre':'empuje en matching académico','cumple':tw>=actual_point['tw_requerido']}]
    reference_volume=opt.get('volumen_combustible_referencia_m3')
    capacity=(reference_volume*(s/opt.get('superficie_referencia_tanque_m2',554.))**1.5*p.get('densidad_combustible_kg_m3',800.) if reference_volume else geometry['combustible']['total_util_m3']*c['combustible']['densidad_kg_m3'])
    checks=[{'nombre':'balance de masas','cumple':abs(weight['oew_vvip_kg']+p['payload_kg']+fuel-m)<max(.01,tol*m)},
        {'nombre':'capacidad de combustible conceptual','cumple':fuel<=capacity,'valor_kg':fuel,'limite_kg':capacity},
        *design_checks,
        {'nombre':'envergadura máxima','cumple':b<c['geometria']['envergadura_max_m']},
        {'nombre':'envergadura mínima de la configuración','cumple':b>=c['geometria'].get('envergadura_min_m',0.)}]
    total=tw*m*G
    prelayout=resumir_geometria(c,geometry,zonas)
    if 'cumple_ancho' in prelayout['cabina']:
        checks.extend([{'nombre':'ancho geométrico de cabina','cumple':prelayout['cabina']['cumple_ancho']},
            {'nombre':'longitud geométrica LOPA','cumple':prelayout['cabina']['cumple_longitud']}])
    first_order_result=None
    if opt.get('comparar_primer_orden',design_method!='legacy'):
        from .first_order import first_order
        try:
            # Nueva copia desde los requisitos de entrada: no hereda el CL,
            # punto ni geometría de la etapa refinada para fingir independencia.
            first_cfg=deepcopy(cfg)
            if opt.get('estimaciones_primer_orden'):
                first_cfg['_opciones_estimacion']=deepcopy(opt['estimaciones_primer_orden'])
                first_cfg.pop('_geometria_actual',None)
            first_order_result={'estado':'calculado','resultado':first_order(root,first_cfg,segmentos=[])}
        except (ValueError,RuntimeError) as exc:
            first_order_result={'estado':'pendiente_datos_compatibles','motivo':str(exc)}
    return {'version_modelo':'4_MENU_initial_1.2','etapa':'initial_sizing','valido_solo_primer_orden':False,
        'calculo_convergido':True,'m0_kg':m,'We_kg':weight['vacio_sin_crew_kg'],'crew_kg':weight['crew_real_kg'],
        'deltas_vacio_kg':sum(p.get(x,0.) for x in ('sistemas_adicionales_kg','interior_vvip_adicional_kg','redundancia_adicional_kg')),
        'OEW_modelo_kg':weight['oew_vvip_kg'],'desglose_masas':weight['desglose_masas'],
        'payload_kg':p['payload_kg'],'combustible_kg':fuel,'combustible_quemado_kg':m*(1-final),
        'reserva_final_kg':reserve,'combustible_contingencia_kg':m*multiplier*contingency_fraction,
        'desglose_combustible':{'quemado_perfil_kg':m*(1-final),
            'contingencia_trip_sin_multiplicador_kg':m*contingency_fraction,
            'contingencia_trip_cargada_kg':m*multiplier*contingency_fraction,
            'incremento_multiplicador_sobre_quemado_kg':m*(multiplier-1)*(1-final),
            'reserva_final_kg':reserve,'total_cargado_kg':fuel,
            'fraccion_viaje_para_contingencia':trip_fraction,
            'alcance_nominal_para_contingencia_nmi':distance_info['nominal_nmi'],
            'nota':'Contingencia sobre consumo del viaje nominal al destino, excluidos reserva por tiempo, alternativo y espera; el multiplicador explícito se aplica al quemado y la contingencia, igual que first_order.'},
        'S_m2':s,'b_m':b,'ar':ar,'ws_n_m2':ws,'tw':tw,'empuje_total_neto_n':total,
        'empuje_motor_sin_instalar_n':total/c['propulsion']['numero_motores']/c['propulsion']['eta_instalacion_sl'],
        'cd0_base_limpia':cd0,'k':k,'e_inferida':1/(math.pi*ar*k),'ld_max':emax,'ld_crucero':ld,
        'tsfc_crucero_h_inv':ct,'tsfc_espera_h_inv':ce,'velocidad_crucero_m_s':v,
        'fuentes_tsfc':{'crucero':ct_source,'espera':wait_source},
        'fracciones_mision':{'start':start,'ascenso':climb,'crucero':fc,'descenso':descent,'espera':fw,'aterrizaje':landing,'final_total':final},
        'politica_reservas':'distancias/espera explícitas; contingencia de viaje='+str(contingency)+'; multiplicador='+str(multiplier),
        'alcance_transporte_nmi':distance,'convencion_alcance':distance_info,'capacidad_combustible_kg':capacity,'matching':matching,
        'punto_diseno_aplicado':{'metodo':design_method,'criterio':design_opt.get('criterio','manual'),'solicitado_aplicar':apply_design,
            'aplicado':apply_design and matching.get('punto_elegido') is not None,'ws_n_m2':ws,'tw':tw},
        'prelayout_pdf':prelayout,'primer_orden_asociado':first_order_result,
        'comprobaciones_preliminares':checks,'factible_comprobaciones_implementadas':all(x['cumple'] for x in checks),
        'comprobaciones_del_balance':{'residuo_kg':weight['oew_vvip_kg']+p['payload_kg']+fuel-m,
            'tolerancia_kg':tol*m,'balance_cumple':checks[0]['cumple'],'fracciones_admisibles':True},
        'historial_balance':history,'estimaciones_aplicadas':{**c.get('estimaciones_resueltas',{}),
            'masas.fraccion_vacio':weight.get('estimacion_vacio',{}),'polar':polar},
        'opciones_estimacion_aplicadas':c.get('_opciones_estimacion',{}),'geometria':geometry,'pesos':weight,
        'hipotesis':{'metodo_crucero':method,'altitud_m':h,'cl_crucero_medio':cl,'iteraciones_ld':inner,
            'contingencia_fraccion_trip':contingency,
            'campo_reserva_final':'reserva_final_kg' if 'reserva_final_kg' in req else 'reserva_final_min_kg',
            'calibracion_vacio':p.get('factor_tecnologia_oew',1.),'alpha_matching_es_dato_no_deck':True},
        'advertencias':matching.get('advertencias',[])+prelayout['limites']+ct_source.get('advertencias',[])+['Initial sizing de prelayout: matching empírico y polar prescrita/estimada; no certifica la aeronave.',
            'Los consumos calibrados de Zara sólo son válidos junto a su polar; no son mediciones de un GEnx.',
            'La capacidad escalada S^(3/2) es una comprobación volumétrica conceptual, no un plano de depósitos.',
            'Las reservas por distancia son equivalentes simplificados; la etapa integrada resuelve perfiles reales.']}
