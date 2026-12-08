"""Análisis reproducibles del avión cerrado, sin redimensionar cada escenario.

Son perturbaciones deterministas y límites conceptuales de combustible.
Mantienen ala y motor: no confundir con sensibilidad al redimensionamiento.
"""
from copy import deepcopy
from ecuaciones.mision import calcular_mision_4
from ecuaciones.plan_mision import preparar_alcance
from .integrado5 import mapa_del_caso


def completar(result,cfg,tables,models,segments,zones,allocation,root,progress=None):
    c=deepcopy(cfg)
    c.update(deepcopy(result['configuracion_cerrada']))
    c['_geometria_actual']=deepcopy(result['geometria']);c['_tw_actual']=result['punto_diseno']['tw']
    m=result['mtow_kg'];ws=result['punto_diseno']['ws_n_m2'];dry=result['mision']['masa_seca_kg']
    payload=result['pesos']['payload_kg'];oew=result['pesos']['oew_vvip_kg']
    cap=min(result['geometria']['combustible']['capacidad_kg'],c.get('limites_aeronave',{}).get('capacidad_combustible_kg',float('inf')))
    opt=c.get('analisis_adicionales',{});d=result['diagnostico5']
    def log(message):
        if progress:progress(message)
    def evaluate(case,profile=segments,initial=None,dry_mass=dry):
        mission=calcular_mision_4(m,ws,case,profile,mapa_del_caso(root,case),masa_seca_kg=dry_mass,
            combustible_inicial_kg=initial,comprobar_limites=False,permitir_deficit_diagnostico=True)
        states=mission['estados_trayectoria']
        ratio=max((s.get('ratio_empuje',0.) for s in states),default=0.)
        stall=max((s['cl']/s['clmax'] for s in states),default=0.)
        tol=max(.1,m*case['solver']['tolerancia_relativa'])
        fuel_ok=mission['factible_balance_mision'] and mission['max_combustible_mision_kg']<=cap+tol and mission['max_masa_vuelo_kg']<=m+tol
        return mission,{'factible':bool(fuel_ok and ratio<=1.00001 and stall<=1.00001),
            'limites_combustible_masa_cumplen':fuel_ok,'ratio_empuje_max':ratio,'cl_clmax_max':stall,
            'nota_factibilidad':'Sólo combustible, masa, CL y empuje del escenario; otros incumplimientos del avión nominal permanecen.'}
    log('Análisis5: refinamiento temporal, con avión y combustible inicial fijos')
    d['convergencia_sensibilidad']=[]
    base_burn=result['mision']['combustible_consumido_kg']
    for dt in opt.get('pasos_integracion_s',[120.,60.,30.]):
        cc=deepcopy(c);cc['mision']['paso_integracion_s']=float(dt)
        preparar_alcance(cc,segments)
        mission,flags=evaluate(cc,initial=result['mision']['combustible_inicial_kg'])
        d['convergencia_sensibilidad'].append({'paso_s':dt,'consumo_kg':mission['combustible_consumido_kg'],
            'diferencia_consumo_pct':100*(mission['combustible_consumido_kg']/base_burn-1),
            'combustible_final_kg':mission['combustible_final_kg'],'balance_residuo_kg':mission['balance_combustible_residuo_kg'],**flags})
    log('Análisis5: efecto de la duración del ascenso sobre demanda de motor, con avión fijo')
    d['perfil_ascenso']=[]
    initial_climb=next((i for i,s in enumerate(segments) if s['tipo']=='ascenso' and s['grupo']=='mision'),None)
    if initial_climb is not None:
        original=float(segments[initial_climb]['duracion_s'])
        for factor in opt.get('factores_duracion_ascenso',[1.,1.5,2.,3.]):
            profile=deepcopy(segments);profile[initial_climb]['duracion_s']=original*factor
            cc=deepcopy(c);cc['mision']['alcance_transporte_objetivo_nmi']=d['alcance_transporte_nmi']
            try:
                preparar_alcance(cc,profile)
                mission,flags=evaluate(cc,profile,initial=result['mision']['combustible_inicial_kg'])
                climb=[s for s in mission['estados_trayectoria'] if s['segmento']==profile[initial_climb]['nombre']]
                d['perfil_ascenso'].append({'factor_duracion':factor,'duracion_ascenso_s':original*factor,
                    'ratio_empuje_ascenso_max':max((s.get('ratio_empuje',0.) for s in climb),default=0.),
                    'combustible_final_kg':mission['combustible_final_kg'],'alcance_destino_nmi':cc['mision']['alcance_transporte_objetivo_nmi'],
                    'politica':'avión y fuel inicial fijos; crucero ajustado para mismo alcance al destino',**flags})
            except (ValueError,RuntimeError) as exc:d['perfil_ascenso'].append({'factor_duracion':factor,'duracion_ascenso_s':original*factor,'factible':False,'error':str(exc)})
    log('Análisis5: TSFC y resistencia±10%; ala y rating fijos')
    d['incertidumbre']=[]
    for name,key,values in [('factor_tsfc','factor_tsfc',opt.get('factores_tsfc',[.9,1.,1.1])),
        ('factor_cd0','_factor_cd0_escenario',opt.get('factores_cd0',[.9,1.,1.1]))]:
        for value in values:
            cc=deepcopy(c)
            if name=='factor_tsfc':cc['propulsion'][key]=c['propulsion'].get(key,1.)*value
            else:cc[key]=value
            try:
                mission,flags=evaluate(cc)
                d['incertidumbre'].append({'parametro':name,'valor':value,'mtow_kg':m,
                    'masa_despegue_requerida_kg':mission['masa_despegue_requerida_kg'],
                    'combustible_kg':mission['combustible_inicial_kg'],'combustible_recibido_kg':mission['combustible_recibido_kg'],
                    'politica':'avión fijo; disparo de carga inicial para reserva','estado':'calculado',**flags})
            except (ValueError,RuntimeError) as exc:d['incertidumbre'].append({'parametro':name,'valor':value,'factible':False,'error':str(exc)})
    log('Análisis5: límite de alcance por combustible para tres cargas; avión fijo')
    d['payload_range']=[]
    range_min,range_max=opt.get('rango_payload_range_nmi',[100.,12000.])
    contacts=any(s['tipo']=='reabastecimiento' for s in segments)
    for frac in opt.get('fracciones_payload',[0.,.5,1.]):
        pay=frac*payload;newdry=oew+pay;fuel=min(cap-c['mision']['taxi_previo_kg'],m-newdry)
        low,high=range_min,range_max;best=None;upper_satisfied=False
        try:
            for iteration in range(opt.get('iteraciones_payload_range',14)+1):
                distance=high if iteration==0 else (low+high)/2
                cc=deepcopy(c);cc['mision']['alcance_transporte_objetivo_nmi']=distance
                try:
                    preparar_alcance(cc,segments);mission,flags=evaluate(cc,initial=fuel,dry_mass=newdry)
                    enough=mission['factible_balance_mision']
                except ValueError as exc:
                    # Un objetivo menor que las transiciones no es un vuelo de alcance0.
                    if 'transiciones superan' in str(exc):low=distance;continue
                    raise
                if enough:
                    low=distance;best=(distance,mission,flags)
                    if iteration==0:upper_satisfied=True;break
                else:high=distance
            if best:
                distance,mission,flags=best
                d['payload_range'].append({'payload_kg':pay,'alcance_nmi':distance,'combustible_inicial_kg':fuel,
                    'combustible_final_kg':mission['combustible_final_kg'],'limite_superior_no_alcanzado':upper_satisfied,
                    'tolerancia_busqueda_nmi':high-low,'criterio':'límite combustible/reservas; perfil y geometría fijos',
                    'contactos_prescritos':contacts,'otras_comprobaciones_nominales_cumplen':result['factible_comprobaciones_implementadas'],**flags})
            else:d['payload_range'].append({'payload_kg':pay,'factible':False,'error':'Sin rango factible de combustible dentro del intervalo estudiado.'})
        except (ValueError,RuntimeError) as exc:d['payload_range'].append({'payload_kg':pay,'factible':False,'error':str(exc)})
    d['fallo_contactos']=[]
    for index,segment in enumerate(segments):
        if segment['tipo']!='reabastecimiento':continue
        profile=deepcopy(segments);profile[index]['contacto_exitoso']='false'
        log('Análisis5: fallo de '+segment['nombre']+' con carga inicial nominal')
        try:
            mission,flags=evaluate(c,profile,initial=result['mision']['combustible_inicial_kg'])
            d['fallo_contactos'].append({'contacto_fallido':segment['nombre'],'combustible_inicial_fijado_kg':mission['combustible_inicial_kg'],
                'combustible_recibido_kg':mission['combustible_recibido_kg'],'combustible_final_kg':mission['combustible_final_kg'],
                'reserva_exigida_kg':mission['reserva_final_exigida_kg'],'violaciones':mission['violaciones_mision'],**flags})
        except (ValueError,RuntimeError) as exc:d['fallo_contactos'].append({'contacto_fallido':segment['nombre'],'factible':False,'error':str(exc)})
    d['analisis_adicionales_alcance']='Avión fijo, escenarios deterministas. Payload-range limitado por combustible; no AFM ni intervalo probabilístico. Fallos AAR continúan matemáticamente y no planifican alternativo.'
    return result
