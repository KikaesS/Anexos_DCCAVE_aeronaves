"""Sizing algebraico inicial Raymer; sin AAR, trayectoria, campo ni control.

No escribe archivos ni modifica cfg. El crucero 0.866*L/Dmax supone la
condición óptima del método inicial; no evalúa CL a una altitud/WS prescrita.
No sustituye el programa integrado ni declara factibilidad de la aeronave.
"""
from copy import deepcopy
import csv
import json
import math
from pathlib import Path
from .atmosfera import G,isa
from .convenciones_masas import aplicar_margen_oew
from .convenciones_mision import alcance_preliminar
from .propulsion import MapaMotor,empuje_referencia_n
from .raymer import (STATIC_PATHS,cargar_catalogo,contexto,estimar,expandir_estrategia,
                     preparar_configuracion,resolver_parametro,validar_opciones)


def _num(value,label,positive=False):
    try:value=float(value)
    except (TypeError,ValueError) as exc:raise ValueError(label+' debe ser numérico') from exc
    if not math.isfinite(value) or value<0 or positive and value==0:
        raise ValueError(label+' fuera de dominio positivo/finito')
    return value


def fracciones_breguet(alcance_m,velocidad_m_s,ld_crucero,tsfc_crucero_h_inv,
                       espera_s=0.,ld_espera=None,tsfc_espera_h_inv=None):
    """Unidades explícitas: R en m, V en m/s, cT en1/h, tiempo en s."""
    r=_num(alcance_m,'R');v=_num(velocidad_m_s,'V',True)
    ld=_num(ld_crucero,'LD crucero',True);c=_num(tsfc_crucero_h_inv,'TSFC crucero',True)
    t=_num(espera_s,'espera')
    lde=_num(ld if ld_espera is None else ld_espera,'LD espera',True)
    ce=_num(c if tsfc_espera_h_inv is None else tsfc_espera_h_inv,'TSFC espera',True)
    return {'crucero':math.exp(-r*c/(3600*v*ld)),
            'espera':math.exp(-t*ce/(3600*lde))}


def first_order(root,cfg,segmentos=None,opciones=None,*,geometry=None):
    """Devuelve sizing, historial, fuentes e hipótesis; nunca factible global.

    opciones prevalece sobre cfg.primer_orden. Ver README para políticas de
    reservas y datos manuales requeridos al trabajar sólo con edición7.
    origen_swet_s=geometria_actual exige layout explícito o _geometria_actual;
    aquí se congela su razón mojada, sin generar un layout en cada iteración.
    """
    root=Path(root);c=deepcopy(cfg)
    opt={**c.get('primer_orden',{}),**(opciones or {})}
    if segmentos is None:
        filename=c.get('mision',{}).get('archivo_segmentos')
        if filename:
            with (root/filename).open(encoding='utf-8-sig',newline='') as stream:
                segmentos=list(csv.DictReader(stream,delimiter=';'))
        else:segmentos=[]
    if any(s.get('tipo')=='reabastecimiento' for s in segmentos):
        raise ValueError('First-order no admite AAR: seleccionar misión sin reabastecimiento')
    if '_opciones_estimacion' not in c and c.get('estimaciones',{}).get('archivo'):
        preparar_configuracion(c,root)
    choices=deepcopy(c.get('_opciones_estimacion',{}))
    if choices.get('activo') is False:
        raise ValueError('First-order requiere estimaciones activas; active Aplicar las selecciones de este proyecto o elija otra etapa')
    received_strategy=choices.get('estrategia_aerodinamica','por_parametro')
    choices.update(activo=True,estrategia_aerodinamica='raymer_first_order')
    choices.setdefault('edicion','edicion_6');choices.setdefault('clase','jet_transport')
    choices.setdefault('entradas',{})
    params=choices.setdefault('parametros',{})
    weight_policy=opt.get('metodo_vacio','selector')
    if weight_policy not in ('selector','basico','refinado'):raise ValueError('Método vacío debe ser selector, basico o refinado')
    manual_empty=(weight_policy=='selector' and params.get('masas.vacio_sin_crew_kg',{}).get('modo')=='manual')
    if weight_policy!='selector' or not manual_empty and params.get('masas.fraccion_vacio',{}).get('modo','modelo_actual')=='modelo_actual':
        method='fraccion_vacio_refinada' if weight_policy=='refinado' else 'fraccion_vacio_basica'
        params['masas.fraccion_vacio']={'modo':'historico','correlacion':method,'edicion':choices['edicion']}
        params['masas.vacio_sin_crew_kg']={'modo':'modelo_actual'}
    # First-order usa vacío GLOBAL. No presentar una mezcla parcial de
    # componentes como una evaluación de las tablas3.1/6.1.
    if any(s.get('modo','modelo_actual')!='modelo_actual' for s in choices.get('componentes',{}).values()):
        raise ValueError('First-order requiere vacío global; desactivar sustituciones por componentes')
    choices=expandir_estrategia(choices)
    cat=c.get('_raymer_catalogo') or cargar_catalogo(root)
    validar_opciones(choices,cat)
    c['_opciones_estimacion']=choices;c['_raymer_catalogo']=cat
    if geometry is not None:c['_geometria_actual']=deepcopy(geometry)
    wet_geometry=choices.get('origen_swet_s','seleccion')=='geometria_actual'
    if wet_geometry and c.get('_geometria_actual') is None:
        raise ValueError('First-order sin layout no puede usar origen_swet_s=geometria_actual: aportar geometry explícita o elegir origen_swet_s=seleccion')
    c.setdefault('_entradas_manuales',{})
    trace={}
    for path in STATIC_PATHS:
        answer=resolver_parametro(c,path)
        if answer is not None:
            group,key=path.split('.');c[group][key]=answer['valor'];trace[path]=answer
    edition=choices['edicion'];cls=choices['clase'];req=c['mision'];p=c['masas']
    data=contexto(c)
    inferred=resolver_parametro(c,'aerodinamica.e',data)
    ldmax=inferred['inferencia']['ld_max_objetivo'];cd0=inferred['inferencia']['cd0_base_limpia']
    trace['aerodinamica.e']=inferred
    h=_num(opt.get('altitud_crucero_m',11000.),'altitud crucero')
    mach=_num(req['mach_crucero'],'Mach crucero',True)
    if mach>=1:raise ValueError('First-order sólo contempla crucero subsónico')
    velocity=_num(opt.get('velocidad_crucero_m_s',mach*isa(h)['a_m_s']),'velocidad crucero',True)
    factor=_num(opt.get('factor_ld_crucero',.866),'factor LD crucero',True)
    if factor>1:raise ValueError('Factor LD crucero no puede exceder1')
    ldc=factor*ldmax
    cruise_source=resolver_parametro(c,'propulsion.tsfc_crucero_h_inv',data)
    if c.get('_tsfc_catalogo') is not None:
        mapa=MapaMotor(root/c['propulsion'].get('archivo_mapa_motor','datos/mapa_motor.csv'),c['propulsion']['factor_tsfc'])
        rating=c['propulsion'].get('rating_referencia_tsfc','max_continuo') if mapa.tiene_ratings else 'takeoff'
        cruise_source={**c['_tsfc_catalogo'],'valor':mapa.evaluar(h,mach,rating=rating)[1],
            'nota_evaluacion':'TSFC al h/M de sizing mediante forma del mapa, anclada al punto publicado; hipótesis fuera del punto.'}
    if cruise_source is None and 'tsfc_crucero_h_inv' in opt:
        cruise_source={'valor':_num(opt['tsfc_crucero_h_inv'],'TSFC crucero',True),'metodo':'manual','edicion':None}
    if cruise_source is None:
        mapa=MapaMotor(root/c['propulsion'].get('archivo_mapa_motor','datos/mapa_motor.csv'),c['propulsion'].get('factor_tsfc',1.))
        rating=opt.get('rating_referencia_tsfc','max_continuo' if mapa.tiene_ratings else 'takeoff')
        cruise_source={'valor':mapa.evaluar(h,mach,rating=rating)[1],'metodo':'mapa configurado; no tabla Raymer',
            'edicion':None,'rating':rating,'archivo':c['propulsion'].get('archivo_mapa_motor','datos/mapa_motor.csv')}
    ct=_num(cruise_source['valor'],'TSFC crucero',True);trace['tsfc_crucero']=cruise_source
    if 'tsfc_espera_h_inv' in opt:
        wait_source={'valor':_num(opt['tsfc_espera_h_inv'],'TSFC espera',True),'metodo':'manual','edicion':None}
    elif edition=='edicion_6':wait_source=estimar('tsfc_espera',data,edition,cls,cat)
    else:wait_source={'valor':ct,'metodo':'hipótesis explícita del método: igual a crucero; no tabla7','edicion':None}
    trace['tsfc_espera']=wait_source
    def fraction(key,correlation):
        if key in opt:
            value=_num(opt[key],key,True);answer={'valor':value,'metodo':'manual','edicion':None}
        else:
            if edition!='edicion_6':raise ValueError(key+' exige dato manual explícito: no se importa tabla3.2 de6 a7')
            answer=estimar(correlation,data,edition,cls,cat);value=answer['valor']
        if not 0<value<=1:raise ValueError(key+' requiere fracción en(0,1]')
        trace[key]=answer;return value
    start=fraction('fraccion_start','fraccion_despegue')
    climb_mode=opt.get('modelo_ascenso','historico')
    if climb_mode not in ('historico','jet_inicial'):raise ValueError('Modelo ascenso debe ser historico o jet_inicial')
    climb=fraction('fraccion_ascenso','fraccion_ascenso_refinada' if climb_mode=='jet_inicial' else 'fraccion_ascenso')
    landing=fraction('fraccion_aterrizaje','fraccion_aterrizaje')
    descent=_num(opt.get('fraccion_descenso',1.),'fracción descenso',True)
    if descent>1:raise ValueError('Fracción descenso no puede exceder uno')
    trace['fraccion_descenso']={'valor':descent,'metodo':'entrada explícita; 1 si incluida en aterrizaje','edicion':None}
    distance_key=next((key for key in ('alcance_total_destino_nmi','alcance_transporte_objetivo_nmi','alcance_nmi') if req.get(key) is not None),None)
    if distance_key is None:raise ValueError('First-order requiere alcance total al destino explícito')
    distance_info=alcance_preliminar(req)
    distance=distance_info['principal_equivalente_nmi']
    # Misma prioridad que mision.py: el nombre principal prevalece sobre
    # el alias, también cuando el valor principal explícito es cero.
    reserve_kg=_num(req.get('reserva_final_kg',req.get('reserva_final_min_kg',0.)),'reserva final')
    explicit=(reserve_kg>0 or any(req.get(k,0)>0 for k in ('alternativo_nmi','espera_min','contingencia_fraccion_trip')))
    reserve=opt.get('reservas','auto')
    if reserve=='auto':reserve='explicitas' if explicit else 'factor_1_06'
    if reserve not in ('explicitas','factor_1_06','sin_reservas'):raise ValueError('Política de reservas no admitida')
    main=fracciones_breguet(distance*1852,velocity,ldc,ct)['crucero']
    trip=start*climb*main*descent*landing
    alternate=_num(req.get('alternativo_nmi',0.),'alternativo') if reserve=='explicitas' else 0.
    wait=_num(req.get('espera_min',0.),'espera')*60 if reserve=='explicitas' else 0.
    aux=fracciones_breguet(alternate*1852,velocity,ldc,ct,wait,ldmax,wait_source['valor'])
    final_fraction=trip*aux['crucero']*aux['espera']
    burned_fraction=1-final_fraction
    nominal_trip=trip
    if distance_info['nominal_nmi']!=distance:
        # La reserva por tiempo se representa como distancia equivalente en
        # preliminar, pero no pertenece al viaje nominal gravado de nuevo
        # por la contingencia. Alternativo y espera tampoco se incluyen.
        nominal_cruise=fracciones_breguet(distance_info['nominal_nmi']*1852,velocity,ldc,ct)['crucero']
        nominal_trip=start*climb*nominal_cruise*descent*landing
    contingency=_num(req.get('contingencia_fraccion_trip',0.),'contingencia')*(1-nominal_trip) if reserve=='explicitas' else 0.
    final_reserve=reserve_kg if reserve=='explicitas' else 0.
    fuel_fraction=1.06*burned_fraction if reserve=='factor_1_06' else burned_fraction+contingency
    fuel_multiplier=_num(opt.get('multiplicador_combustible',1.),'multiplicador combustible',True)
    if fuel_multiplier<1 or fuel_multiplier>1.2:raise ValueError('Multiplicador de combustible debe estar entre 1 y 1.2')
    if reserve=='factor_1_06' and fuel_multiplier!=1:
        raise ValueError('1.06 ya activo: no se admite otro multiplicador sobre el combustible')
    fuel_fraction*=fuel_multiplier
    crew=_num(p['tripulantes'],'tripulantes')*_num(p['masa_por_tripulante_kg'],'masa tripulante')
    payload=_num(p['payload_kg'],'payload')
    extra=sum(_num(p.get(k,0.),k) for k in ('interior_vvip_adicional_kg','sistemas_adicionales_kg','redundancia_adicional_kg'))
    technology=_num(p.get('factor_tecnologia_oew',1.),'factor tecnología',True)
    margin=_num(p.get('margen_integracion_fraccion_oew_final',0.),'margen integración')
    if margin>=1:raise ValueError('Margen integración debe ser menor que uno')
    m=_num(opt.get('semilla_m0_kg',c['solver']['semilla_mtow_kg']),'semilla M0',True)
    tol=_num(opt.get('tolerancia_relativa',1e-8),'tolerancia',True)
    relaxation=_num(opt.get('relajacion',.6),'relajación',True)
    if relaxation>1:raise ValueError('Relajación debe estar en(0,1]')
    history=[]
    for iteration in range(1,int(opt.get('iteraciones_max',250))+1):
        point=contexto(c,m0=m)
        if c['propulsion'].get('modo_empuje')=='fijo':
            point['tw']=empuje_referencia_n(c)/(m*G)
        weight=resolver_parametro(c,'masas.vacio_sin_crew_kg' if manual_empty else 'masas.fraccion_vacio',point)
        if weight is None:raise ValueError('First-order necesita fracción vacía global explícita')
        fe=weight['valor']/m if manual_empty else weight['valor']*technology
        denominator=1-fe/(1-margin)-fuel_fraction
        if fuel_fraction>=1 or not manual_empty and denominator<=0:raise ValueError('Fracción vacía más combustible≥1: balance inicial no admisible bajo estas hipótesis')
        target=(((weight['valor']+crew+extra)/(1-margin)+payload+final_reserve)/(1-fuel_fraction) if manual_empty
                else (payload+(crew+extra)/(1-margin)+final_reserve)/denominator)
        residue=(target-m)/m
        history.append({'iteracion':iteration,'m0_kg':m,'m0_balance_kg':target,'residuo_relativo':residue,
            'fraccion_vacio':fe,'fraccion_combustible_sin_reserva_absoluta':fuel_fraction,'tw':point['tw']})
        if abs(residue)<=tol:break
        m+=relaxation*(target-m)
        if not math.isfinite(m) or m<=0:raise ValueError('Balance inicial divergente')
    else:raise RuntimeError('Sizing first-order sin convergencia; revisar fracciones/semilla')
    we=m*fe;fuel=m*fuel_fraction+final_reserve
    breakdown=aplicar_margen_oew(we,crew,extra,margin)
    ws=_num(c['seleccion']['ws_objetivo_n_m2'],'W/S',True);ar=c['aerodinamica']['ar']
    tw=point['tw'];thrust=tw*m*G;count=c['propulsion']['numero_motores']
    eta=_num(c['propulsion']['eta_instalacion_sl'],'eta instalación',True)
    if eta>1:raise ValueError('Eta instalación debe ser≤1')
    trace['masas.vacio_sin_crew_kg' if manual_empty else 'masas.fraccion_vacio']=weight
    warnings=['Sizing inicial algebraico; no se han evaluado estabilidad, control, campo, techo, empuje en trayectoria ni capacidad de tanques.',
        'El factor0.866 supone crucero de reactor cerca del óptimo inicial; no impone CL real a la altitud/W/S elegidos.',
        'El alcance del libro se aplica al crucero simplificado total; no se suma además distancia de ascenso/descenso prescrita.',
        'Start incluye arranque/taxi/despegue históricos. No se añade taxi_previo_kg del modelo integrado otra vez.',
        'T/W y W/S son elecciones o correlaciones de referencia; esta función no demuestra que el motor/ala cubran requisitos.',
        'We excluye crew. Comparar con OEW comercial exige armonizar tripulación y partidas operativas.']
    if reserve!='explicitas' and explicit:warnings.append('La política elegida ignora reservas explícitas del cfg; no se duplican con1.06.')
    if fuel_multiplier!=1:warnings.append('Multiplicador adicional de combustible explícito: '+str(fuel_multiplier)+'. No es una reserva creada automáticamente; comprobar su justificación en la fuente del caso.')
    if wet_geometry:warnings.append('First-order congela Swet/S del layout aportado; no redimensiona sus superficies en el balance. INITIAL integrado debe recalcularlas en cada geometría.')
    for answer in trace.values():warnings.extend(answer.get('advertencias',[]))
    return {'version_modelo':'5.1_first_order','etapa':'first_order','valido_solo_primer_orden':True,
        'calculo_convergido':True,'m0_kg':m,'We_kg':we,'crew_kg':crew,'deltas_vacio_kg':extra,
        'OEW_modelo_kg':breakdown['oew_kg'],'desglose_masas':breakdown,'payload_kg':payload,'combustible_kg':fuel,
        'combustible_quemado_kg':m*burned_fraction,'reserva_final_kg':final_reserve,
        'S_m2':m*G/ws,'b_m':math.sqrt(ar*m*G/ws),'ar':ar,'ws_n_m2':ws,'tw':tw,
        'empuje_total_neto_n':thrust,'empuje_motor_sin_instalar_n':thrust/count/eta,
        'cd0_base_limpia':cd0,'ld_max':ldmax,'ld_crucero':ldc,'k':inferred['inferencia']['k_inferido'],
        'e_inferida':inferred['valor'],'tsfc_crucero_h_inv':ct,'velocidad_crucero_m_s':velocity,
        'fracciones_mision':{'start':start,'ascenso':climb,'crucero':main,'descenso':descent,'aterrizaje':landing,
            'alternativo':aux['crucero'],'espera':aux['espera'],'final_total':final_fraction},
        'politica_reservas':reserve,'alcance_transporte_nmi':distance,
        'base_contingencia':{'alcance_nominal_nmi':distance_info['nominal_nmi'],
            'fraccion_final_viaje_nominal':nominal_trip,'fraccion_combustible_contingencia_sin_multiplicador':contingency,
            'nota':'Contingencia sólo sobre viaje nominal; no grava reserva por tiempo, alternativo ni espera.'},
        'convencion_alcance':distance_info,
        'estrategia_aerodinamica':'raymer_first_order',
        'estrategia_resuelta':deepcopy(choices.get('estrategia_resuelta',{})),
        'opciones_estimacion_aplicadas':deepcopy(choices),
        'comprobaciones_del_balance':{'residuo_kg':breakdown['oew_kg']+payload+fuel-m,
            'tolerancia_kg':tol*m,'fracciones_admisibles':True,
            'balance_cumple':abs(breakdown['oew_kg']+payload+fuel-m)<=tol*m},
        'historial_balance':history,'estimaciones_aplicadas':trace,
        'hipotesis':{'factor_ld_crucero':factor,'altitud_para_tas_m':h,'TAS_es_entrada_no_optimizacion_altitud':True,
            'W0_convencion':'Gross weight conceptual con fracción histórica de arranque/taxi/TO; sin masa al soltar frenos desglosada.',
            'edicion':edition,'opciones_primer_orden':opt,'perfil_detallado_no_simulado':True,
            'campo_alcance_utilizado':distance_key,'estrategia_aerodinamica_recibida':received_strategy,
            'origen_swet_s':choices.get('origen_swet_s','seleccion'),
            'razon_swet_layout_congelada':wet_geometry},
        'advertencias':list(dict.fromkeys(warnings))}
