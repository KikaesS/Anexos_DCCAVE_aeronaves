"""Cierre Codigo4: componentes, geometría, polar, misión, pista y control."""
from copy import deepcopy
from pathlib import Path
import math
from ecuaciones import pesos
from ecuaciones.geometria import dimensionar
from ecuaciones.aerodinamica import parametros_estado
from ecuaciones.propulsion import MapaMotor
from ecuaciones.mision import calcular_mision_4
from ecuaciones.actuaciones import Restricciones,despegue,aterrizaje
from ecuaciones.campo import campo_compensado
from ecuaciones.estabilidad import comprobar


def limitar_volumen(diagram,geometry,mission,ws,cfg):
    """Realimentar volumen al W/S. A AR y t/c fijos V_ala escala S**1.5.

    El consumo se recalcula al cambiar W/S en la siguiente iteración.
    El margen de combustible se prescribe aparte del margen de pérdida.
    """
    rho=cfg['combustible']['densidad_kg_m3'];f=geometry['combustible']
    needed=mission['max_combustible_mision_kg']*(1+cfg['combustible'].get('margen_capacidad',0.))-f['central_util_m3']*rho
    if needed>0:
        diagram['limites_ws_max']['capacidad_combustible']=ws*((f['alas_util_m3']*rho)/needed)**(2/3)


def buscar_punto(cfg,tables,models,segments,zones,allocation,root,progress=None):
    """Cerrar cada candidato antes de comprobarlo evita ciclos de malla.

    Ordena por proximidad al objetivo y devuelve el primer diseño cuyo cierre
    propio satisface todas las comprobaciones. No es optimización de MTOW.
    """
    from .solver import malla
    attempts=[];failed=None
    target=cfg['solver'].get('semilla_ws_n_m2',cfg['seleccion']['ws_objetivo_n_m2']) if cfg['solver'].get('preferir_ws_semilla',False) else cfg['seleccion']['ws_objetivo_n_m2']
    for x in sorted(malla(cfg),key=lambda v:(abs(v-target),v)):
        if progress: progress(f'Evaluando diseño cerrado a W/S={x:.0f} N/m²')
        c=deepcopy(cfg)
        c['solver']['max_iteraciones']=min(c['solver']['max_iteraciones'],c['solver'].get('max_iteraciones_por_candidato',80))
        try:
            r=resolver_integrado(c,tables,models,segments,zones,allocation,root,_ws_fijo=x)
            attempts.append({'ws_n_m2':x,'mtow_kg':r['mtow_kg'],'factible':r['factible_comprobaciones_implementadas'],
                             'estado':'convergido','incumplimientos':[z['comprobacion'] for z in r['comprobaciones'] if not z['cumple']]})
            r['punto_diseno']['criterio']='Primer diseño cerrado factible por proximidad al W/S '+('nominal de sensibilidad' if cfg['solver'].get('preferir_ws_semilla',False) else 'objetivo')+'; no optimización de MTOW'
            r['analisis_puntos_diseno']=attempts
            if r['factible_comprobaciones_implementadas']: return r
            failed=r
        except (ValueError,RuntimeError) as exc:
            attempts.append({'ws_n_m2':x,'estado':'inviable bajo hipótesis','factible':False,'error':str(exc)})
    if failed is not None:
        failed['analisis_puntos_diseno']=attempts
        failed['advertencias'].append('Ningún candidato satisface todas las comprobaciones; se conserva un caso cerrado no factible para diagnóstico.')
        return failed
    reasons='; '.join(f"W/S {r['ws_n_m2']:.0f}: {r.get('error','no cumple')}" for r in attempts[:4])
    raise ValueError('Ningún diseño cerrado factible en la malla. '+reasons)


def resolver_integrado(cfg,tables,models,segments,zones,allocation,root,progress=None,_ws_fijo=None):
    if _ws_fijo is None and cfg['solver'].get('estrategia')=='puntos_fijos':
        return buscar_punto(cfg,tables,models,segments,zones,allocation,root,progress)
    from .solver import malla
    c=deepcopy(cfg);basea=deepcopy(c['aerodinamica'])
    xs=malla(c);m=c['solver']['semilla_mtow_kg'];ws=c['solver'].get('semilla_ws_n_m2',c['seleccion']['ws_objetivo_n_m2']);tw=c['solver'].get('semilla_tw',c['seleccion']['tw_min'])
    if _ws_fijo is not None: xs=[_ws_fijo];ws=_ws_fijo
    mapa=MapaMotor(Path(root)/'datos/mapa_motor.csv',c['propulsion']['factor_tsfc'])
    hist=[];previous=None
    for it in range(1,c['solver']['max_iteraciones']+1):
        if _ws_fijo is None and it==60 and len({z['ws_n_m2'] for z in hist[-12:]})>1:
            if progress: progress('Selección oscilante: se cerrará cada candidato antes de elegir.')
            return buscar_punto(cfg,tables,models,segments,zones,allocation,root,progress)
        point={'ws_n_m2':ws,'tw':tw}
        geo=dimensionar(m,point,c,zones,models['longitud']);c['_geometria_actual']=geo
        polar=parametros_estado(c,11000,c['mision']['mach_crucero'],geo)
        c['aerodinamica']={**basea,**{k:polar[k] for k in ('cd0','clmax_clean','clmax_to','clmax_landing','clmax_approach')}}
        low=parametros_estado(c,c['aeropuerto']['altitud_m'],.25,geo)
        for name in ('cd0_to','cd0_landing','cd0_approach'): c['aerodinamica'][name]=low[name]
        weight=pesos.masas(m,c,models['oew'],geometry=geo,modelo_componentes=c.get('_modelo_componentes'))
        dry=weight['oew_vvip_kg']+weight['payload_kg']
        mission=calcular_mision_4(m,ws,c,segments,mapa,masa_seca_kg=dry,comprobar_limites=False)
        restr=Restricciones(c,mapa,tables);diagram=restr.curvas(m,mission,xs)
        limitar_volumen(diagram,geo,mission,ws,c)
        if _ws_fijo is None:
            selected=restr.seleccionar(diagram)
        else:
            demand=diagram['envolvente_tw'][0]*(1+c['seleccion']['margen_tw'])
            chosen=max(c['seleccion']['tw_min'],demand)
            if chosen>c['seleccion']['tw_max']: raise ValueError('Empuje requerido excede T/W máximo en candidato')
            governing=max(diagram['curvas_tw'],key=lambda k:diagram['curvas_tw'][k][0])
            selected={'ws_n_m2':ws,'tw':chosen,'restriccion_gobernante':governing if demand>c['seleccion']['tw_min'] else 'minimo_tw_prescrito',
                      'curva_actuacion_mas_exigente':governing,'criterio':'Cierre a W/S fijo; comprobación final de restricciones'}
        stability=comprobar(c,geo,weight,mission,m,point,mapa)
        tail_change=False
        if c.get('control',{}).get('redimensionar_colas',False):
            ctrl=c['control'];g=c['geometria'];fac=ctrl.get('factor_aumento_cola',1.04)
            if (stability['margen_estatico_min']<c['estabilidad']['margen_estatico_min'] or not stability.get('trim_cumple',True)) and g['vh']<ctrl['vh_max']-1e-9:
                g['vh']=min(ctrl['vh_max'],g['vh']*fac);tail_change=True
            if stability['sv_instalada_m2']<stability['sv_oei_min_aprox_m2'] and g['vv']<ctrl['vv_max']-1e-9:
                g['vv']=min(ctrl['vv_max'],g['vv']*fac);tail_change=True
        target=mission['masa_despegue_requerida_kg'];res=(target-m)/m
        state=(selected['ws_n_m2'],selected['tw'])
        hist.append({'iteracion':it,'mtow_kg':m,'mtow_balance_kg':target,'residuo_relativo':res,'ws_n_m2':ws,'tw':tw,
                     'vh':c['geometria']['vh'],'vv':c['geometria']['vv'],'oew_kg':weight['oew_vvip_kg'],'fuel_inicial_kg':mission['combustible_vuelo_kg']})
        if progress and (it==1 or it%10==0): progress(f'Iteración {it}: MTOW {m/1000:.1f} t, residuo {res:+.3e}, W/S {ws:.0f}')
        stable_point=previous is not None and state[0]==ws and abs(state[1]-tw)<max(1e-6,c['solver']['tolerancia_relativa'])
        if abs(res)<c['solver']['tolerancia_relativa'] and stable_point and not tail_change: break
        new_mass=m+c['solver']['relajacion']*(target-m)
        if it>3 and not tail_change and selected['ws_n_m2']==ws and abs(selected['tw']-tw)<.005:
            prev=hist[-2];rp=prev['mtow_balance_kg']-prev['mtow_kg'];rr=target-m
            denominator=rr-rp
            if abs(denominator)>1e-6:
                secant=m-rr*(m-prev['mtow_kg'])/denominator
                if .85*m<secant<1.15*m: new_mass=secant
        previous=state;ws=selected['ws_n_m2'];tw+=.6*(selected['tw']-tw)
        m=new_mass
        if not math.isfinite(m) or not 10000<m<2e6: raise ValueError('Cierre integrado divergente: revisar masas, motor, polar y misión')
    else: raise RuntimeError('Cierre integrado sin convergencia; revisar hipótesis o malla')
    point=selected
    geo=dimensionar(m,point,c,zones,models['longitud']);c['_geometria_actual']=geo
    finalpolar=parametros_estado(c,11000,c['mision']['mach_crucero'],geo)
    c['aerodinamica']={**basea,**{k:finalpolar[k] for k in ('cd0','clmax_clean','clmax_to','clmax_landing','clmax_approach')}}
    low=parametros_estado(c,c['aeropuerto']['altitud_m'],.25,geo)
    for name in ('cd0_to','cd0_landing','cd0_approach'): c['aerodinamica'][name]=low[name]
    weight=pesos.masas(m,c,models['oew'],geometry=geo,modelo_componentes=c.get('_modelo_componentes'))
    dry=weight['oew_vvip_kg']+weight['payload_kg']
    maximum=c.get('reabastecimiento',{}).get('masa_max_vuelo_kg') or m*c.get('reabastecimiento',{}).get('factor_masa_max_vuelo',1.)
    numerical_tolerance=max(.05,m*c['solver']['tolerancia_relativa'])
    c['mision']['tolerancia_combustible_kg']=numerical_tolerance
    mission=calcular_mision_4(m,ws,c,segments,mapa,masa_seca_kg=dry,
             capacidad_combustible_kg=geo['combustible']['capacidad_kg'],masa_max_vuelo_kg=maximum)
    diagram=Restricciones(c,mapa,tables).curvas(m,mission,xs)
    limitar_volumen(diagram,geo,mission,ws,c)
    finalpoint=Restricciones(c,mapa,tables).seleccionar(diagram)
    if finalpoint['ws_n_m2']!=ws or abs(finalpoint['tw']-point['tw'])>1e-4:
        raise RuntimeError('Punto de diseño cambió al verificar estado final; se requiere recierre')
    stability=comprobar(c,geo,weight,mission,m,point,mapa)
    to=despegue(ws,point['tw'],c,mapa,320);land=aterrizaje(ws,diagram['beta_landing'],c,400)
    bfl=campo_compensado(ws,point['tw'],c,mapa,200)
    closure=mission['masa_despegue_requerida_kg']-m
    fuel_peak=mission['max_combustible_mision_kg'];maxmass=mission['max_masa_vuelo_kg']
    checks=[]
    def add(name,val,lim,unit,ok): checks.append({'comprobacion':name,'valor':val,'limite':lim,'unidad':unit,'cumple':bool(ok)})
    add('Cierre de masa',closure,m*c['solver']['tolerancia_relativa'],'kg',abs(closure)/m<c['solver']['tolerancia_relativa'])
    add('Envergadura',geo['ala']['envergadura_m'],c['geometria']['envergadura_max_m'],'m',geo['ala']['envergadura_m']<=c['geometria']['envergadura_max_m'])
    add('Combustible máximo incluido rampa y contactos',fuel_peak,geo['combustible']['capacidad_kg'],'kg',fuel_peak<=geo['combustible']['capacidad_kg']+numerical_tolerance)
    add('Masa máxima en vuelo',maxmass,maximum,'kg',maxmass<=maximum+numerical_tolerance)
    for row in checks:
        if row['unidad']=='kg': row['tolerancia_numerica_kg']=numerical_tolerance
    add('Campo compensado conceptual',bfl['total_m'],c['aeropuerto']['pista_to_m'],'m',bfl['total_m']<=c['aeropuerto']['pista_to_m']*1.001)
    add('Pista landing aproximada',land['total_m'],c['aeropuerto']['pista_landing_m'],'m',land['total_m']<=c['aeropuerto']['pista_landing_m'])
    add('Margen estático mínimo',stability['margen_estatico_min'],c['estabilidad']['margen_estatico_min'],'MAC',stability['margen_estatico_min']>=c['estabilidad']['margen_estatico_min'])
    add('Trim lineal todos los casos',sum(not r['cumple'] for r in stability.get('trim',[])),0,'casos fuera límites',stability.get('trim_cumple',False))
    add('Cola vertical OEI simplificada',stability['sv_instalada_m2'],stability['sv_oei_min_aprox_m2'],'m²',stability['sv_instalada_m2']>=stability['sv_oei_min_aprox_m2'])
    add('Conservación de combustible',mission['balance_combustible_residuo_kg'],.1,'kg',abs(mission['balance_combustible_residuo_kg'])<.1)
    warnings=['Modelo conceptual integrado: componentes, aerodinámica y control requieren calibración independiente.',
              'Campo compensado aproximado; no sustituye prestaciones certificadas.']
    warnings.extend(mission.get('advertencias_mision',[]))
    warnings.extend('No satisface: '+r['comprobacion'] for r in checks if not r['cumple'])
    for name,model in models.items():
        if model.n and not model.x_min<=m<=model.x_max: warnings.append(f'Referencia estadística {name} extrapolada: [{model.x_min:.0f},{model.x_max:.0f}] kg')
    trace=deepcopy(c.get('estimaciones_resueltas',{}))
    trace.update(finalpolar.get('estimaciones_aplicadas',{}))
    for key,value in low.get('estimaciones_aplicadas',{}).items():
        if key.endswith(('_to','_landing','_approach')):trace[key]=value
    for key,value in finalpolar.get('estimaciones_factores_forma',{}).items():trace['factor_forma.'+key]=value
    if weight.get('estimacion_vacio'):trace['masas.vacio']=weight['estimacion_vacio']
    if geo['fuselaje'].get('estimacion_longitud'):trace['geometria.longitud_fuselaje_m']=geo['fuselaje']['estimacion_longitud']
    for row in weight.get('componentes',[]):
        for value in row.get('estimaciones_historicas',[]):trace['componentes.'+value['componente']]=value
    for value in trace.values():warnings.extend(value.get('advertencias',[]))
    if c.get('_opciones_estimacion',{}).get('permitir_mezcla_ediciones'):
        warnings.append('Mezcla explícita de ediciones habilitada: inspeccionar edición y fuente por parámetro.')
    if c.get('_entradas_manuales') is not None:c['entradas_manuales_estimaciones']=deepcopy(c['_entradas_manuales'])
    for key in ('vh','vv'):
        if 'geometria.'+key in trace:
            trace['geometria.'+key]['valor_final_tras_control']=c['geometria'][key]
    return {'version_modelo':'4.1-raymer','mtow_kg':m,'punto_diseno':point,'pesos':weight,'mision':mission,
            'estimaciones_aplicadas':trace,'opciones_estimacion_aplicadas':deepcopy(c.get('_opciones_estimacion',{})),
            'polar_crucero_final':finalpolar,'polar_baja_velocidad_final':low,
            'geometria':geo,'estabilidad':stability,'diagrama':diagram,'despegue':to,'aterrizaje':land,'campo_compensado':bfl,
            'historial':hist,'residuo_masa_kg':closure,'comprobaciones':checks,'advertencias':warnings,
            'reparto_vacio':weight['componentes'] if weight.get('componentes') else pesos.repartir_vacio(weight,allocation),
            'factible_comprobaciones_implementadas':all(r['cumple'] for r in checks),
            'configuracion_cerrada':{k:v for k,v in c.items() if not k.startswith('_')}}


def sensibilidad_integrada(cfg,tables,models,segments,zones,allocation,root,progress=None,base_result=None,checkpoint=None):
    """Redimensiona cada caso; no reutiliza flags de factibilidad nominal."""
    rows=[]
    items=[('alcance_nmi','mision',cfg['sensibilidad']['alcances_nmi']),
           ('interior_vvip_adicional_kg','masas',cfg['sensibilidad']['interiores_kg']),
           ('factor_tsfc','propulsion',cfg['sensibilidad']['factores_tsfc'])]
    for parameter,section,values in items:
        for value in values:
            if progress: progress(f'Sensibilidad completa: {parameter}={value}')
            c=deepcopy(cfg);c[section][parameter]=value
            c['solver']['estrategia']='puntos_fijos'
            c['solver']['preferir_ws_semilla']=True
            # Sensibilidad local del diseño nominal: todos los candidatos se
            # cierran y verifican. No se afirma una búsqueda global de óptimo.
            center=c['solver'].get('semilla_ws_n_m2',c['seleccion']['ws_objetivo_n_m2'])
            radius=c.get('sensibilidad',{}).get('radio_busqueda_ws_n_m2',600.)
            c['seleccion']['ws_min_n_m2']=max(cfg['seleccion']['ws_min_n_m2'],center-radius)
            c['seleccion']['ws_max_n_m2']=min(cfg['seleccion']['ws_max_n_m2'],center+radius)
            c['seleccion']['ws_objetivo_n_m2']=center
            c['solver']['max_iteraciones_por_candidato']=40
            row={'parametro':parameter,'valor':value,'mtow_kg':None,'combustible_kg':None,'factible':False}
            row['malla_ws_min']=c['seleccion']['ws_min_n_m2'];row['malla_ws_max']=c['seleccion']['ws_max_n_m2']
            try:
                r=base_result if base_result is not None and value==cfg[section][parameter] else resolver_integrado(c,tables,models,segments,zones,allocation,root)
                row.update(mtow_kg=r['mtow_kg'],combustible_kg=r['mision']['combustible_vuelo_kg'],
                           combustible_recibido_kg=r['mision']['combustible_recibido_kg'],
                           ws_n_m2=r['punto_diseno']['ws_n_m2'],tw=r['punto_diseno']['tw'],
                           factible=r['factible_comprobaciones_implementadas'],
                           estado='convergido en malla local; todas comprobaciones recalculadas',
                           incumplimientos='; '.join(x['comprobacion'] for x in r['comprobaciones'] if not x['cumple']))
            except (ValueError,RuntimeError) as exc: row.update(estado='sin solución convergida en malla local; no prueba inviabilidad global',error=str(exc))
            rows.append(row)
            if checkpoint:checkpoint(rows)
    return rows
