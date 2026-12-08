"""Trazabilidad de condiciones, restricciones y validez contextual."""
import math
from ecuaciones.oei_ruta import analizar_oei


def _origen_comparacion(key,result,cfg):
    """Una cifra introducida/calibrada no se convierte en validación externa."""
    fixed=cfg.get('analisis',{}).get('modo')=='verificar_aeronave'
    if key in ('mtow_kg','superficie_alar_m2','envergadura_m','longitud_m') and fixed:
        return 'entrada fija de la aeronave','Coincidencia impuesta: no valida esta magnitud.'
    if key=='empuje_motor_sin_instalar_n' and cfg['propulsion'].get('modo_empuje')=='fijo':
        return 'rating de motor fijado','Dato de entrada; la misión contrasta la capacidad, no predice el rating.'
    if key=='oew_kg':
        method=result['pesos'].get('metodo_oew',cfg['masas'].get('metodo_oew'))
        if method in ('vacio_manual','fraccion_vacio_manual'):
            return 'vacío impuesto más crew y deltas declarados','No valida pesos; armonizar We/OEW y tripulación antes de comparar.'
        if method=='componentes':
            return 'predicción por componentes dependiente de un ancla','Reproducir el ancla es calibración; las partidas históricas opcionales no independizan las restantes.'
        if method=='raymer_historico':
            return 'predicción histórica condicionada','Contraste de una correlación publicada; independencia del747 respecto de la muestra de ajuste no demostrada.'
        return 'predicción estadística condicionada','Comprobar muestra de ajuste y convenciones; no demuestra validación independiente.'
    if key=='longitud_m':
        source=result['geometria']['fuselaje'].get('estimacion_longitud',{})
        if source.get('metodo')=='manual':
            return 'longitud manual condicionada por cabina','Coincidencia con una entrada no valida la correlación de longitud.'
    if key=='capacidad_combustible_kg':
        return 'predicción geométrica de capacidad','Contraste de volumen equivalente; verificar tanques y combustible utilizable reales.'
    return 'predicción/contraste condicionado','Comparación parcial bajo hipótesis; no validación de aeronave completa.'


def adjuntar(result,cfg,tables,root,mapa):
    geo=result['geometria'];mission=result['mision'];m=result['mtow_kg']
    diagram=result['diagrama'];point=result['punto_diseno']
    ix=min(range(len(diagram['ws_n_m2'])),key=lambda i:abs(diagram['ws_n_m2'][i]-point['ws_n_m2']))
    reasons=[]
    for key,values in diagram['curvas_tw'].items():
        reasons.append({'restriccion':key,'tw_requerido':values[ix],
            'tw_con_margen':values[ix]*(1+cfg['seleccion']['margen_tw']),
            'tw_disponible':point['tw'],'gobernante':key==point.get('curva_actuacion_mas_exigente')})
    margins=[];seen=set()
    for state in mission.get('estados_trayectoria',[]):
        key=(state['segmento'],round(state.get('tiempo_s',0.),6),round(state['h'],5),state['mach'])
        if key in seen:continue
        seen.add(key)
        margins.append({'segmento':state['segmento'],'tiempo_s':state.get('tiempo_s',0.),'altitud_m':state['h'],
            'mach':state['mach'],'rating':state.get('rating','no identificado'),
            'motores_operativos':state.get('motores_operativos',cfg['propulsion']['numero_motores']),
            'empuje_requerido_n':state['empuje_requerido_n'],
            'empuje_disponible_n':state.get('empuje_disponible_n',geo['propulsion']['empuje_total_neto_n']*state['alpha']),
            'ratio':state.get('ratio_empuje',state['empuje_requerido_n']/(geo['propulsion']['empuje_total_neto_n']*state['alpha'])),
            'margen_n':state.get('margen_empuje_n'), 'throttle_requerido':state.get('throttle_requerido'),
            'tsfc_h_inv':state['tsfc_h_inv'],'rating_temporal_cumple':state.get('rating_temporal_cumple')})
    tolerance=max(.1,m*cfg.get('solver',{}).get('tolerancia_relativa',0.))
    capacity=[{'magnitud':'Combustible máximo/rampa','valor':mission['max_combustible_mision_kg'],
        'limite':geo['combustible']['capacidad_kg'],'unidad':'kg',
        'cumple':mission['max_combustible_mision_kg']<=geo['combustible']['capacidad_kg']+tolerance,
        'tolerancia_numerica_kg':tolerance,'origen':'tanques geométricos'}]
    published=cfg.get('limites_aeronave',{}).get('capacidad_combustible_kg')
    if published is not None:
        effective=min(published,geo['combustible']['capacidad_kg'])
        capacity.append({'magnitud':'Combustible máximo/rampa frente a capacidad efectiva',
            'valor':mission['max_combustible_mision_kg'],'limite':effective,'unidad':'kg',
            'capacidad_publicada_kg':published,'tolerancia_numerica_kg':tolerance,
            'cumple':mission['max_combustible_mision_kg']<=effective+tolerance,
            'origen':'mínimo de capacidad geométrica y límite publicado; mismo criterio del chequeo final'})
    comparison=[]
    refs=cfg.get('referencias_comparacion',{})
    values={'mtow_kg':m,'oew_kg':result['pesos']['oew_vvip_kg'],'superficie_alar_m2':geo['ala']['superficie_m2'],
        'envergadura_m':geo['ala']['envergadura_m'],'longitud_m':geo['fuselaje']['longitud_m'],
        'empuje_motor_sin_instalar_n':geo['propulsion']['empuje_motor_sin_instalar_n'],
        'capacidad_combustible_kg':geo['combustible']['capacidad_kg']}
    for key,reference in refs.items():
        if key in values and isinstance(reference,(int,float)) and reference>0:
            role,conclusion=_origen_comparacion(key,result,cfg)
            comparison.append({'magnitud':key,'modelo':values[key],'referencia':reference,
                'diferencia_pct':100*(values[key]/reference-1),
                'unidad':'m²' if key.endswith('m2') else 'kg' if key.endswith('kg') else 'N' if key.endswith('_n') else 'm',
                'rol':role,'conclusion_admisible':conclusion,'validacion_independiente':False})
    anchors=[]
    if result['pesos'].get('metodo_oew')=='componentes':
        reference=cfg.get('_modelo_componentes',{}).get('referencia',{})
        anchors.append({'subsistema':'peso vacío por componentes','nombre':reference.get('nombre','ancla no identificada en la configuración'),
            'mtow_kg':reference.get('mtow_kg'),'oew_kg':reference.get('oew_kg'),'crew_kg':reference.get('crew_kg'),
            'fuente':reference.get('fuente_publicada'),
            'campos_publicados_utilizados':reference.get('campos_publicados_utilizados',[]),
            'campos_supuestos':reference.get('campos_supuetos',reference.get('campos_supuestos')),
            'validacion_independiente':False,
            'nota':'Ancla de escala/calibración. No usar concordancia con esta misma aeronave como validación independiente.'})
    oeianalysis=analizar_oei(cfg,geo,mapa,m,mission) if cfg.get('oei_ruta',{}).get('activo',True) else None
    result['diagnostico5']={'matching':diagram,'razones_empuje':reasons,'margenes_motor':margins,
        'crucero_motor':[r for r in margins if 'crucero' in r['segmento'].lower()],
        'capacidad_tanques':capacity,'comparacion_747':comparison,'anclas_modelo':anchors,
        'oei_ruta':oeianalysis['envolvente'] if oeianalysis else [],
        'drift_down':oeianalysis['drift_down'] if oeianalysis else [],
        'oei_detalle':oeianalysis,'payload_range':[],'incertidumbre':[],
        'modo_analisis':cfg.get('analisis',{}).get('modo','dimensionar'),
        'alcance_transporte_nmi':sum(s.get('alcance_horizontal_m',s.get('alcance_m',0.)) for s in mission['segmentos'] if s['grupo']=='mision')/1852.}
    area=geo['ala']['superficie_m2']
    result['diagnostico5']['descenso']=[{'segmento':s['segmento'],'tiempo_s':s['tiempo_s'],
        'altitud_m':s['h'],'mach':s['mach'],'resistencia_adicional_n':s['drag_adicional_descenso_n'],
        'delta_cd_requerido':s['drag_adicional_descenso_n']/(s['q_pa']*area),
        'delta_cd_disponible':cfg.get('control_descenso',{}).get('cd_aerofreno_max',0.),
        'cumple':s.get('drag_adicional_cumple',s['drag_adicional_descenso_n']<=1.),
        'alcance':'Demanda de drag; no superficie ni estructura de aerofreno validada'}
        for s in mission.get('estados_trayectoria',[]) if s.get('tipo')=='descenso']
    quality=cfg.get('calidad_datos',{})
    missing=[]
    if cfg['propulsion'].get('modo_empuje','dimensionado')=='dimensionado':
        missing.append('Motor dimensionado: el rating requerido no identifica un motor disponible; seleccionar un motor real o imponer su rating máximo y verificar con mapa instalado.')
    for key,label in [('mapa_motor','deck instalado con ratings/throttle/TSFC'),('polar','polar contrastada por configuración'),
        ('geometria','geometría/CAD y tanques utilizables'),('control','derivadas y autoridad de control'),('pesos','pesos/cargas con validación independiente')]:
        if quality.get(key) not in ('validado','medido'):
            missing.append(label+'; estado declarado: '+str(quality.get(key,'sin evidencia')))
    if not cfg.get('aerodinamica',{}).get('e_configuracion'):missing.append('Oswald/arrastre inducido de flaps y tren sin dato independiente por fase')
    if not cfg.get('control',{}).get('activo',False):missing.append('Control/trim no evaluados porque están desactivados')
    checks=[{'id':r['comprobacion'],'estado':'satisfecha' if r['cumple'] else 'no_satisfecha',
        'evidencia':r['valor'],'limite':r['limite']} for r in result['comprobaciones']]
    result['validacion_contextual']={'estado':'conceptual_consistente_con_hipotesis' if result['factible_comprobaciones_implementadas'] else 'conceptual_con_incumplimientos',
        'alcance':'Dimensionamiento/diagnóstico conceptual; no certificación ni prestaciones de despacho.',
        'comprobaciones':checks,'datos_faltantes':missing,'anclas_modelo':anchors,
        'comparaciones_son_validacion_independiente':False,
        'advertencias':['Pasar comprobaciones o aproximarse al747 no sustituye evidencia física independiente.',
            'Capacidad OEI en ruta se informa; no se exige sostener crucero salvo requisito explícito.',
            'Si se excede empuje o falta combustible, la continuación del perfil es diagnóstica, no vuelo realizable.']}
    return result
