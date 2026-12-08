"""Cierre y verificación separados, con diagnóstico aun si el diseño no cumple.

La búsqueda compara candidatos cerrados, nunca el crecimiento de una aeronave
fijada. Una solución numérica no se declara válida por omitir restricciones.
"""
from copy import deepcopy
import math
from pathlib import Path
from ecuaciones.atmosfera import G
from ecuaciones import pesos
from ecuaciones.geometria import dimensionar
from ecuaciones.aerodinamica import parametros_estado
from ecuaciones.propulsion import MapaMotor,tw_disponible
from ecuaciones.mision import calcular_mision_4,DisparoInviable
from ecuaciones.ascenso_energia import AscensoInviable
from ecuaciones.actuaciones import Restricciones,despegue,aterrizaje
from ecuaciones.campo import campo_compensado
from ecuaciones.estabilidad import comprobar


def mapa_del_caso(root,cfg):
    return MapaMotor(Path(root)/cfg['propulsion'].get('archivo_mapa_motor','datos/mapa_motor.csv'),cfg['propulsion'].get('factor_tsfc',1.))


def geometria_y_pesos(c,m,ws,tw,models,zones):
    c['_tw_actual']=tw
    point={'ws_n_m2':ws,'tw':tw}
    geo=dimensionar(m,point,c,zones,models['longitud']);c['_geometria_actual']=geo
    high=parametros_estado(c,11000.,c['mision']['mach_crucero'],geo)
    low=parametros_estado(c,c['aeropuerto']['altitud_m'],.25,geo)
    for key in ('clmax_clean','clmax_to','clmax_landing','clmax_approach'):
        c['aerodinamica'][key]=low[key]
    weight=pesos.masas(m,c,models['oew'],geo,c.get('_modelo_componentes'))
    return geo,weight,high,low


def limites_volumen(diagram,geo,mission,ws,cfg):
    rho=cfg['combustible']['densidad_kg_m3'];f=geo['combustible']
    needed=mission['max_combustible_mision_kg']*(1+cfg['combustible'].get('margen_capacidad',0.))-f['central_util_m3']*rho
    if needed>0:diagram['limites_ws_max']['capacidad_combustible']=ws*(f['alas_util_m3']*rho/needed)**(2/3)


def _cobertura_rating(mission,diagram,ws,takeoff,field):
    """Una condición sin límite documentado queda sin verificar, no aprobada."""
    samples=[('trayectoria',s.get('rating_temporal_cumple')) for s in mission['estados_trayectoria']]
    samples.extend(('actuacion '+s['fase'],s.get('rating_temporal_cumple'))
        for s in diagram.get('fases_actuacion',[]) if abs(s['ws_n_m2']-ws)<1e-7)
    samples.extend([('despegue',takeoff.get('rating_temporal_cumple')),
                    ('campo compensado OEI',field.get('rating_temporal_cumple')),
                    ('campo compensado AEO',field.get('rating_temporal_aeo_cumple'))])
    return {'condiciones_evaluadas':len(samples),'limites_conocidos_cumplidos':sum(v is True for _,v in samples),
        'limites_conocidos_incumplidos':sum(v is False for _,v in samples),
        'sin_verificacion_temporal':sum(v is None for _,v in samples),
        'origenes_sin_verificacion':sorted(set(k for k,v in samples if v is None)),
        'cobertura_completa':all(v is not None for _,v in samples)}


def _incorporar_requisito_oei(result):
    """Propaga el requisito explícito a la factibilidad después del diagnóstico."""
    detail=result.get('diagnostico5',{}).get('oei_detalle') or {}
    check=detail.get('comprobacion_mantener_crucero') or {}
    if not check.get('exigido',False):return
    points=check.get('puntos',[])
    value=min((p.get('gradiente_bruto',-math.inf) for p in points),default=-math.inf)
    row={'comprobacion':'Mantener crucero OEI solicitado','valor':value,'limite':0.,
         'unidad':'gradiente bruto mínimo con CL admisible','cumple':bool(check.get('cumple',False))}
    result['comprobaciones'].append(row)
    result['factible_comprobaciones_implementadas']=all(r['cumple'] for r in result['comprobaciones'])
    context=result['validacion_contextual']
    context['comprobaciones'].append({'id':row['comprobacion'],
        'estado':'satisfecha' if row['cumple'] else 'no_satisfecha','evidencia':value,'limite':0.})
    context['estado']='conceptual_consistente_con_hipotesis' if result['factible_comprobaciones_implementadas'] else 'conceptual_con_incumplimientos'
    if not row['cumple']:result['advertencias'].append('No satisface: '+row['comprobacion'])


def _ajustar_colas(c,geo,weight,mission,m,point,mapa,stability):
    """Redimensionado reversible desde mínimos originales, sin memoria de máximos.

    El crecimiento irreversible retenía una cola sobredimensionada por una
    iteración transitoria y cambiaba el resultado al cambiar la masa semilla.
    Vertical: equilibrio simplificado directo. Horizontal: primera región
    admisible de una rejilla y bisección local; no optimización de estructura.
    Las masas/CG vuelven a calcularse en la siguiente iteración exterior.
    """
    ctrl=c.get('control',{});g=c['geometria']
    if not ctrl.get('redimensionar_colas',False):return False
    base=c['_colas_base'];wing=geo['ala'];s=wing['superficie_m2']
    desired={};changed=False
    for volume,side,size in [('vh','horizontal',wing['mac_m']),('vv','vertical',wing['envergadura_m'])]:
        area_key='superficie_'+side+'_m2';arm=g['brazo_'+side+'_m'];den=s*size
        minimum=(base[area_key]*arm/den if area_key in base else base[volume])
        maximum=max(minimum,ctrl[volume+'_max'])
        if volume=='vv':
            required=stability['sv_oei_min_aprox_m2']*arm/den
            desired[volume]=max(minimum,min(maximum,required*(1+1e-6)))
        elif not ctrl.get('activo',False):desired[volume]=minimum
        else:
            def feasible(value):
                trial=deepcopy(geo);trial['empenajes']['horizontal_m2']=value*den/arm
                case=deepcopy(c);case['geometria']['vh']=value
                state=comprobar(case,trial,weight,mission,m,point,mapa)
                return state['margen_estatico_min']>=c['estabilidad']['margen_estatico_min'] and state.get('trim_cumple',False)
            if feasible(minimum):desired[volume]=minimum
            else:
                low=minimum;found=None
                for i in range(1,21):
                    high=minimum+(maximum-minimum)*i/20
                    if feasible(high):found=high;break
                    low=high
                if found is None:desired[volume]=maximum
                else:
                    for _ in range(15):
                        mid=(low+found)/2
                        if feasible(mid):found=mid
                        else:low=mid
                    desired[volume]=found
        current=(g[area_key]*arm/den if area_key in g else g[volume])
        target=desired[volume]
        if abs(target-current)>max(1e-8,1e-6*abs(current)):changed=True
        g[volume]=target
        if area_key in g:g[area_key]=target*den/arm
    c['dimensionado_colas5']={'metodo':'mínimos originales; vertical directa, horizontal rejilla20+bisección local',
        'base':deepcopy(base),'vh':desired['vh'],'vv':desired['vv'],
        'limite':'Estática/trim lineales y timón simplificado; no garantiza factibilidad ni mínimo estructural.'}
    return changed


def _proponer_semilla_recuperada(c,m,m_original,intentos,exc):
    """Globalización acotada de la semilla, sin cambiar TW ni coeficientes."""
    policy=c['solver'].get('recuperacion_semilla_geometria',{})
    if not policy.get('activo',True):return None
    if c.get('analisis',{}).get('modo','dimensionar')!='dimensionar':return None
    if c['mision'].get('perfil_ascenso')!='energia_disponible':return None
    cause=getattr(exc,'causa_codigo',getattr(exc,'codigo',None))
    if cause!='perdida':return None
    factor=policy.get('factor_por_intento',1.10)
    max_attempts=policy.get('max_intentos',3)
    max_ratio=policy.get('factor_max_total',1.35)
    if (not math.isfinite(factor) or factor<=1 or type(max_attempts) is not int
            or max_attempts<0 or not math.isfinite(max_ratio) or max_ratio<1):
        raise ValueError('Política de recuperación de semilla inválida')
    if intentos>=max_attempts:return None
    new=min(m*factor,m_original*max_ratio,2e6*(1-1e-12))
    return new if new>m*(1+1e-10) else None


def _candidato(cfg,tables,models,segments,zones,allocation,root,ws,progress=None):
    c=deepcopy(cfg);m=c['solver']['semilla_mtow_kg'];tw=c['solver'].get('semilla_tw',c['seleccion']['tw_min'])
    c['_colas_base']={key:c['geometria'][key] for key in ('vh','vv','superficie_horizontal_m2','superficie_vertical_m2') if key in c['geometria']}
    mapa=mapa_del_caso(root,c);history=[];last=None
    m_original=m;recovery=[];mission_succeeded=False
    maxit=c['solver'].get('max_iteraciones_por_candidato',c['solver']['max_iteraciones'])
    for it in range(1,maxit+1):
        tw=tw_disponible(c,m,tw)
        geo,weight,_,_=geometria_y_pesos(c,m,ws,tw,models,zones)
        dry=weight['oew_vvip_kg']+weight['payload_kg']
        try:
            mission=calcular_mision_4(m,ws,c,segments,mapa,masa_seca_kg=dry,comprobar_limites=False)
        except (DisparoInviable,AscensoInviable) as exc:
            # Sólo recuperar la semilla anterior a la primera misión resuelta.
            # Una pérdida posterior a ese punto es un fallo real de iteración,
            # no se convierte en una excusa para seguir creciendo.
            if mission_succeeded:raise
            next_m=_proponer_semilla_recuperada(c,m,m_original,len(recovery),exc)
            if next_m is None:
                if recovery:
                    raise ValueError(f'Recuperación de semilla agotada tras {len(recovery)} intentos; '
                        f'última referencia {m:.3f} kg. No demuestra inviabilidad global. Último fallo: {exc}') from exc
                raise
            next_tw=tw_disponible(c,next_m,tw)
            recovery.append({'iteracion_solver':it,'causa':getattr(exc,'causa_codigo',getattr(exc,'codigo',None)),
                'semilla_anterior_kg':m,'semilla_nueva_kg':next_m,'factor_real':next_m/m,
                'superficie_anterior_m2':geo['ala']['superficie_m2'],'superficie_nueva_m2':next_m*G/ws,
                'ws_n_m2':ws,'tw_anterior':tw,'tw_nuevo':next_tw,
                'empuje_total_anterior_n':geo['propulsion']['empuje_total_neto_n'],
                'empuje_total_nuevo_n':next_m*G*next_tw,
                'motor_fijo':c['propulsion'].get('modo_empuje')=='fijo',
                'estado_fallo':deepcopy(exc.estado),
                'intervalo_combustible_kg':getattr(exc,'intervalo_combustible_kg',None)})
            if progress:progress(f'Semilla geométrica insuficiente: {m/1000:.2f}→{next_m/1000:.2f} t, '
                f'reintento {len(recovery)}; causa {recovery[-1]["causa"]}. TW/coeficientes no se recalibran.')
            m=next_m;tw=next_tw;last=None
            continue
        mission_succeeded=True
        diagram=Restricciones(c,mapa,tables).curvas(m,mission,[ws])
        required=max(c['seleccion']['tw_min'],diagram['envolvente_tw'][0]*(1+c['seleccion']['margen_tw']))
        fixed=c['propulsion'].get('modo_empuje','dimensionado')=='fijo'
        target_tw=tw if fixed else min(c['seleccion']['tw_max'],required)
        stability=comprobar(c,geo,weight,mission,m,{'ws_n_m2':ws,'tw':tw},mapa)
        changed=_ajustar_colas(c,geo,weight,mission,m,{'ws_n_m2':ws,'tw':tw},mapa,stability)
        target=mission['masa_despegue_requerida_kg'];res=(target-m)/m
        history.append({'iteracion':it,'mtow_kg':m,'mtow_balance_kg':target,'residuo_relativo':res,
            'ws_n_m2':ws,'tw':tw,'tw_exigido':required,'vh':c['geometria']['vh'],'vv':c['geometria']['vv'],
            'oew_kg':weight['oew_vvip_kg'],'fuel_inicial_kg':mission['combustible_vuelo_kg']})
        if progress and (it==1 or it%15==0):progress(f'W/S {ws:.0f}, iteración {it}: {m/1000:.2f} t; residuo {res:+.2e}')
        tol=c['solver']['tolerancia_relativa']
        if abs(res)<tol and abs(target_tw-tw)<max(1e-6,tol) and not changed:break
        new=m+c['solver']['relajacion']*(target-m)
        if last is not None and it>3 and not changed and abs(target_tw-tw)<.005:
            prev_m,prev_res=last;den=(target-m)-prev_res
            if abs(den)>1e-6:
                sec=m-(target-m)*(m-prev_m)/den
                if .85*m<sec<1.15*m:new=sec
        last=(m,target-m);m=new;tw+=.6*(target_tw-tw)
        if not math.isfinite(m) or not 10000<m<2e6:raise ValueError('Cierre de masa divergente o fuera de dominio conceptual10-2000t')
    else:raise RuntimeError('Candidato sin convergencia de masa/empuje/colas')
    result=_finalizar(c,tables,models,segments,zones,allocation,root,m,ws,tw,history,mapa,'dimensionar')
    result['recuperacion_semilla_geometria']={'semilla_original_kg':m_original,'intentos':recovery,
        'alcance':'Sólo entrada al dominio numérico; todos los límites finales se verifican sin cambios.'}
    if recovery:result['advertencias'].append(f'Se recuperó una semilla geométrica insuficiente mediante {len(recovery)} reintentos acotados; consultar recuperacion_semilla_geometria.')
    return result


def _finalizar(c,tables,models,segments,zones,allocation,root,m,ws,tw,history,mapa,mode,fuel_fixed=None):
    tw=tw_disponible(c,m,tw)
    geo,weight,polar,low=geometria_y_pesos(c,m,ws,tw,models,zones)
    dry=weight['oew_vvip_kg']+weight['payload_kg']
    capacity=geo['combustible']['capacidad_kg']
    published=c.get('limites_aeronave',{}).get('capacidad_combustible_kg')
    effective_capacity=min(capacity,published) if published is not None else capacity
    maximum=c.get('limites_aeronave',{}).get('mtow_kg',m*c.get('reabastecimiento',{}).get('factor_masa_max_vuelo',1.))
    mission=calcular_mision_4(m,ws,c,segments,mapa,masa_seca_kg=dry,
        combustible_inicial_kg=fuel_fixed,comprobar_limites=False,permitir_deficit_diagnostico=True)
    from .solver import malla
    xs=sorted(set([*malla(c),ws]))
    diagram=Restricciones(c,mapa,tables).curvas(m,mission,xs)
    limites_volumen(diagram,geo,mission,ws,c)
    maxima=diagram['limites_ws_max']
    diagram['limite_ws_max_con_margen']=min((v if key=='capacidad_combustible' else v/(1+c['seleccion']['margen_ws']) for key,v in maxima.items()),default=math.inf)
    ix=xs.index(ws);demand=diagram['envolvente_tw'][ix]
    governing=max(diagram['curvas_tw'],key=lambda k:diagram['curvas_tw'][k][ix])
    point={'ws_n_m2':ws,'tw':tw,'restriccion_gobernante':governing,
        'curva_actuacion_mas_exigente':governing,'tw_requerido_con_margen':demand*(1+c['seleccion']['margen_tw']),
        'criterio':'Aeronave fijada: se verifica capacidad, no se redimensiona' if mode=='verificar_aeronave' else 'Candidato cerrado; selección por proximidad si cumple; diagnóstico si no cumple'}
    stability=comprobar(c,geo,weight,mission,m,point,mapa)
    to=despegue(ws,tw,c,mapa,320);landing=aterrizaje(ws,diagram['beta_landing'],c,400)
    bfl=campo_compensado(ws,tw,c,mapa,200)
    checks=[]
    def add(name,value,limit,unit,ok):
        checks.append({'comprobacion':name,'valor':value,'limite':limit,'unidad':unit,'cumple':bool(ok)})
    tol=max(.1,m*c['solver']['tolerancia_relativa']);closure=mission['masa_despegue_requerida_kg']-m
    add('Balance de masa inicial',closure,tol,'kg',abs(closure)<=tol)
    add('Conservación de combustible',mission['balance_combustible_residuo_kg'],.1,'kg',abs(mission['balance_combustible_residuo_kg'])<=.1)
    add('Balance y reservas de misión',mission['violaciones_mision'],[],
        'sin violaciones de combustible/reserva precontacto',mission['factible_balance_mision'])
    add('Reserva final y contingencia',mission['combustible_final_kg'],mission['reserva_final_exigida_kg'],'kg mínimo',mission['combustible_final_kg']+tol>=mission['reserva_final_exigida_kg'])
    fuel_samples=[mission['combustible_inicial_kg'],mission['combustible_final_kg']]
    fuel_samples.extend(s['combustible_kg'] for s in mission['estados_trayectoria'])
    fuel_samples.extend(s[key] for s in mission['segmentos'] for key in ('combustible_inicio_kg','combustible_fin_kg'))
    min_fuel=min(fuel_samples)
    add('Combustible no agotado',min_fuel,0.,'kg mínimo',min_fuel>=-tol)
    add('Envergadura',geo['ala']['envergadura_m'],c['geometria']['envergadura_max_m'],'m máximo',geo['ala']['envergadura_m']<=c['geometria']['envergadura_max_m']+1e-6)
    for name,limit in maxima.items():
        if name=='capacidad_combustible':continue  # Se comprueba la capacidad real, no su escalado a otra ala.
        usable=limit/(1+c['seleccion']['margen_ws'])
        add('W/S: '+name+' con margen',ws,usable,'N/m² máximo',ws<=usable+1e-5)
    capacity_needed=mission['max_combustible_mision_kg']*(1+c['combustible'].get('margen_capacidad',0.))
    add('Capacidad efectiva de combustible',capacity_needed,effective_capacity,'kg máximo incluido margen',capacity_needed<=effective_capacity+tol)
    add('Masa máxima de vuelo',mission['max_masa_vuelo_kg'],maximum,'kg máximo',mission['max_masa_vuelo_kg']<=maximum+tol)
    add('T/W cubre restricciones con margen',tw,point['tw_requerido_con_margen'],'mínimo',tw+1e-5>=point['tw_requerido_con_margen'])
    states=mission['estados_trayectoria']
    ratio=max((s.get('ratio_empuje',s['empuje_requerido_n']/(geo['propulsion']['empuje_total_neto_n']*s['alpha'])) for s in states),default=0.)
    add('Empuje disponible en toda trayectoria',ratio,1.,'ratio máximo',ratio<=1+1e-5)
    stall=max((s['cl']/s['clmax'] for s in states),default=0.)
    add('CL no supera CLmax por fase',stall,1.,'ratio máximo',stall<=1+1e-5)
    rating_coverage=_cobertura_rating(mission,diagram,ws,to,bfl)
    false_times=rating_coverage['limites_conocidos_incumplidos']
    add('Límites temporales de rating conocidos',false_times,0,'condiciones fuera de límite conocido',false_times==0)
    unsupported=max((s['drag_adicional_descenso_n']-s.get('capacidad_drag_adicional_n',0.) for s in states),default=0.)
    add('Resistencia adicional de descenso disponible',unsupported,1.,'N sin dimensionar máximo',unsupported<=1.)
    add('Campo compensado conceptual',bfl['total_m'],c['aeropuerto']['pista_to_m'],'m máximo',bfl['total_m']<=c['aeropuerto']['pista_to_m']*1.001)
    add('Pista de aterrizaje conceptual',landing['total_m'],c['aeropuerto']['pista_landing_m'],'m máximo',landing['total_m']<=c['aeropuerto']['pista_landing_m'])
    if c.get('control',{}).get('activo',False):
        add('Margen estático',stability['margen_estatico_min'],c['estabilidad']['margen_estatico_min'],'MAC mínimo',stability['margen_estatico_min']>=c['estabilidad']['margen_estatico_min'])
        add('Trim lineal',sum(not r['cumple'] for r in stability.get('trim',[])),0,'casos no cumplidos',stability.get('trim_cumple',False))
    add('Cola vertical OEI simplificada',stability['sv_instalada_m2'],stability['sv_oei_min_aprox_m2'],'m² mínimo',stability['sv_instalada_m2']>=stability['sv_oei_min_aprox_m2'])
    limits=c.get('limites_aeronave',{})
    for key,name,value in [('mzfw_kg','MZFW publicado',dry),('mlw_kg','MLW publicado',mission['masa_destino_kg']),
        ('empuje_motor_sin_instalar_n','Rating máximo de motor fijado',geo['propulsion']['empuje_motor_sin_instalar_n'])]:
        if key in limits:add(name,value,limits[key],'máximo',value<=limits[key]+tol*(0 if key.endswith('_n') else 1)+1e-5*limits[key])
    trace=deepcopy(c.get('estimaciones_resueltas',{}));trace.update(polar.get('estimaciones_aplicadas',{}))
    if weight.get('estimacion_vacio'):trace['masas.vacio']=weight['estimacion_vacio']
    if geo['fuselaje'].get('estimacion_longitud'):trace['geometria.longitud_fuselaje_m']=geo['fuselaje']['estimacion_longitud']
    warnings=(list(mission['advertencias_mision'])+polar.get('advertencias',[])
        +diagram.get('advertencias_actuaciones',[])+weight.get('estimacion_vacio',{}).get('advertencias',[]))
    if not rating_coverage['cobertura_completa']:
        warnings.append('Cobertura temporal de ratings incompleta: hay condiciones sin límite documentado o tiempo conocido; no se declaran verificadas.')
    warnings.extend('No satisface: '+r['comprobacion'] for r in checks if not r['cumple'])
    result={'version_modelo':'5.1','modo_analisis':mode,'calculo_convergido':True,
        'mtow_kg':m,'punto_diseno':point,'pesos':weight,'mision':mission,'geometria':geo,
        'polar_crucero_final':polar,'polar_baja_velocidad_final':low,'estabilidad':stability,'diagrama':diagram,
        'despegue':to,'aterrizaje':landing,'campo_compensado':bfl,'historial':history,'residuo_masa_kg':closure,
        'comprobaciones':checks,'advertencias':list(dict.fromkeys(warnings)),
        'cobertura_rating_temporal':rating_coverage,
        'estimaciones_aplicadas':trace,'opciones_estimacion_aplicadas':deepcopy(c.get('_opciones_estimacion',{})),
        'reparto_vacio':weight.get('componentes') or pesos.repartir_vacio(weight,allocation),
        'factible_comprobaciones_implementadas':all(r['cumple'] for r in checks),
        'configuracion_cerrada':{k:v for k,v in c.items() if not k.startswith('_')}}
    from .diagnostico5 import adjuntar
    result=adjuntar(result,c,tables,root,mapa)
    if not rating_coverage['cobertura_completa']:
        result['validacion_contextual']['datos_faltantes'].append('Límites temporales de rating o tiempos por fase sin cobertura completa; consulte cobertura_rating_temporal.')
    if c.get('oei_ruta',{}).get('exigir_mantener_crucero',False) and not c.get('oei_ruta',{}).get('activo',True):
        raise ValueError('No se puede exigir mantener crucero OEI con análisis OEI desactivado')
    _incorporar_requisito_oei(result)
    return result


def resolver5(cfg,tables,models,segments,zones,allocation,root,progress=None):
    mode=cfg.get('analisis',{}).get('modo','dimensionar')
    if mode=='verificar_aeronave':
        c=deepcopy(cfg);known=c.get('aeronave_fijada',{})
        for key in ('mtow_kg','superficie_alar_m2','envergadura_m','longitud_m'):
            if known.get(key,0)<=0:raise ValueError('Aeronave fijada requiere '+key)
        if c['propulsion'].get('modo_empuje')!='fijo':raise ValueError('Verificar aeronave requiere motor fijo, sin crecimiento de rating')
        c['control']['redimensionar_colas']=False
        m=known['mtow_kg'];ws=m*G/known['superficie_alar_m2'];tw=tw_disponible(c,m)
        c['aerodinamica']['ar']=known['envergadura_m']**2/known['superficie_alar_m2']
        # Las dimensiones conocidas prevalecen sobre los selectores de diseño.
        # Conservar qué se ignoró, sin presentarlo como estimación aplicada.
        fixed_values={'aerodinamica.ar':(c['aerodinamica']['ar'],'adimensional'),
            'geometria.superficie_alar_m2':(known['superficie_alar_m2'],'m²'),
            'geometria.envergadura_m':(known['envergadura_m'],'m'),
            'geometria.longitud_fuselaje_m':(known['longitud_m'],'m')}
        effective=c.get('_opciones_estimacion',{}).get('parametros',{})
        trace=c.setdefault('estimaciones_resueltas',{})
        ignored=c.setdefault('estimaciones_ignoradas_por_aeronave_fijada',{})
        for key,(value,unit) in fixed_values.items():
            original=effective.get(key,{})
            if original.get('modo','modelo_actual')!='modelo_actual' or key in trace:
                ignored[key]={'seleccion_original':deepcopy(original),
                    'estimacion_previa':deepcopy(trace.get(key)), 'valor_fijado':value,
                    'motivo':'La verificación de aeronave conserva sus dimensiones conocidas; no evalúa este selector de dimensionamiento.'}
            if key in effective:effective[key]={'modo':'modelo_actual'}
            trace[key]={'valor':value,'unidad':unit,'metodo':'entrada_aeronave_fijada',
                'edicion':None,'advertencias':[],
                'fuente':'Configuración del caso: aeronave_fijada; no predicción de una correlación.'}
        if c.get('_opciones_estimacion',{}).get('estrategia_resuelta'):
            c['_opciones_estimacion']['estrategia_resuelta']['parametros_efectivos']=deepcopy(effective)
        # Oswald pudo haberse calculado antes con el AR del selector ignorado.
        # Recalcular su elección explícita con AR=b²/S de la aeronave fijada.
        from ecuaciones.raymer import resolver_parametro,contexto
        oswald=resolver_parametro(c,'aerodinamica.e',contexto(c,m0=m))
        if oswald is not None:
            c['aerodinamica']['e']=oswald['valor'];trace['aerodinamica.e']=oswald
        geo,weight,_,_=geometria_y_pesos(c,m,ws,tw,models,zones)
        dry=weight['oew_vvip_kg']+weight['payload_kg']
        fuel=known.get('combustible_inicial_kg',m-dry)
        if fuel<0:raise ValueError('Masa fija menor que vacío y payload')
        return _finalizar(c,tables,models,segments,zones,allocation,root,m,ws,tw,[],mapa_del_caso(root,c),mode,fuel)
    if mode!='dimensionar':raise ValueError('Modo debe ser dimensionar o verificar_aeronave')
    from .solver import malla
    candidates=sorted(malla(cfg),key=lambda x:(abs(x-cfg['seleccion']['ws_objetivo_n_m2']),x))
    strategy=cfg['solver'].get('estrategia','malla_completa')
    if strategy in ('candidato_objetivo','objetivo'):candidates=[cfg['seleccion']['ws_objetivo_n_m2']]
    elif strategy=='objetivo_y_vecinos':candidates=candidates[:1+2*cfg['solver'].get('numero_vecinos',2)]
    elif strategy not in ('malla_completa','puntos_fijos'):raise ValueError('Estrategia de búsqueda5 desconocida')
    attempts=[];closed=[]
    for ws in candidates:
        if progress:progress(f'Cerrando candidato W/S={ws:.1f} N/m²')
        try:
            r=_candidato(cfg,tables,models,segments,zones,allocation,root,ws,progress)
            failures=[q['comprobacion'] for q in r['comprobaciones'] if not q['cumple']]
            attempts.append({'ws_n_m2':ws,'mtow_kg':r['mtow_kg'],'estado':'convergido','factible':not failures,'incumplimientos':failures})
            r['analisis_puntos_diseno']=deepcopy(attempts)
            if not failures:return r
            closed.append(r)
        except (ValueError,RuntimeError) as exc:
            attempts.append({'ws_n_m2':ws,'estado':'sin cierre','factible':False,'error':str(exc)})
    if not closed:raise ValueError('Ningún candidato convergió: '+'; '.join(x.get('error','') for x in attempts[:4]))
    # Elegir diagnóstico reproducible por menor número de fallos, luego cercanía
    # al objetivo; no devolver accidentalmente el último candidato de la malla.
    selected=min(closed,key=lambda r:(sum(not q['cumple'] for q in r['comprobaciones']),abs(r['punto_diseno']['ws_n_m2']-cfg['seleccion']['ws_objetivo_n_m2'])))
    selected['analisis_puntos_diseno']=attempts
    selected['advertencias'].append('Ningún candidato estudiado satisface todo. Se muestra el cerrado con menos incumplimientos; no un óptimo ni prueba de inviabilidad global.')
    return selected


def sensibilidad5(cfg,tables,models,segments,zones,allocation,root,base_result=None,progress=None):
    rows=[]
    for group,key,values in [('mision','alcance_nmi',cfg['sensibilidad']['alcances_nmi']),
        ('masas','interior_vvip_adicional_kg',cfg['sensibilidad']['interiores_kg']),
        ('propulsion','factor_tsfc',cfg['sensibilidad']['factores_tsfc'])]:
        for value in values:
            c=deepcopy(cfg);c[group][key]=value
            c['solver']['estrategia']='candidato_objetivo'
            if group=='masas':c['masas']['archivo_inventario_vvip']=''
            if group=='mision':
                c['mision'].pop('alcance_transporte_objetivo_nmi',None)
                c['mision'].pop('desglose_alcance',None)
            if group=='propulsion':
                # El selector TSFC ya se resolvió al cargar; escalar la tasa
                # efectiva es una perturbación local, no releer las opciones.
                c[group][key]=cfg[group][key]*value
            try:
                unchanged=(value==1. if group=='propulsion' else value==cfg[group][key])
                result=base_result if unchanged and base_result is not None else resolver5(c,tables,models,segments,zones,allocation,root,progress)
                rows.append({'parametro':key,'valor':value,'mtow_kg':result['mtow_kg'],'combustible_kg':result['mision']['combustible_vuelo_kg'],
                    'factible':result['factible_comprobaciones_implementadas'],'estado':'convergido','contexto':result['validacion_contextual']['estado']})
            except (ValueError,RuntimeError) as exc:rows.append({'parametro':key,'valor':value,'factible':False,'estado':'sin cierre','error':str(exc)})
    return rows
