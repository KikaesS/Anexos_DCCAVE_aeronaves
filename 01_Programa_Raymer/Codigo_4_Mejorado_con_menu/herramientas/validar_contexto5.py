"""Auditoría documental de un resultado guardado; nunca ejecuta el solver.

Uso: python herramientas/validar_contexto5.py resultados/resultados.json
     python herramientas/validar_contexto5.py --autoprueba
Sólo escribe si se proporciona --salida. No sustituye validación física.
"""
import argparse
import json
import math
from pathlib import Path


def finite(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def rows(value):
    if isinstance(value,list):return [r for r in value if isinstance(r,dict)]
    if isinstance(value,dict):return rows(value.get('filas',value.get('casos',[])))
    return []


def validar_contexto5(result,cfg=None):
    cfg=cfg or result.get('configuracion_cerrada',{})
    diag=result.get('diagnostico5',{});diag=diag if isinstance(diag,dict) else {}
    mission=result.get('mision',{});weights=result.get('pesos',{})
    checks=[];missing=[];warnings=[]

    def add(id,state,evidence,limit):
        checks.append(dict(id=id,estado=state,evidencia=evidence,limite=limit))
        if state=='NO_DISPONIBLE':missing.append(id)

    keys=['combustible_inicial_kg','combustible_recibido_kg','combustible_consumido_kg','combustible_final_kg']
    vals=[mission.get(k) for k in keys]
    if all(finite(v) for v in vals):
        residue=vals[0]+vals[1]-vals[2]-vals[3]
        add('conservacion_fuel','CUMPLE' if abs(residue)<=.1 else 'NO_CUMPLE',{'residuo_recalculado_kg':residue,'componentes':dict(zip(keys,vals))},'Inicial + recibido neto - consumido - final; |residuo|<=0.1 kg. No valida TSFC.')
        add('fuel_no_negativo_resumen','CUMPLE' if min(vals)>=-.1 else 'NO_CUMPLE',{'minimo_kg':min(vals)},'Las cuatro magnitudes resumidas deben ser no negativas; no sustituye revisar todos los subpasos.')
    else:add('conservacion_fuel','NO_DISPONIBLE',{'faltan':[k for k in keys if not finite(mission.get(k))]},'Requiere cuatro magnitudes finitas; no se sustituyen por cero.')
    m=result.get('mtow_kg');empty=weights.get('oew_vvip_kg');payload=weights.get('payload_kg');fuel=mission.get('combustible_inicial_kg',mission.get('combustible_vuelo_kg'))
    if all(finite(v) for v in [m,empty,payload,fuel]):
        residual=m-empty-payload-fuel
        tol=cfg.get('solver',{}).get('tolerancia_relativa',0.)
        tol=max(.1,abs(m)*tol) if finite(tol) else .1
        add('cierre_masa_resumen','CUMPLE' if abs(residual)<=tol else 'NO_CUMPLE',{'residuo_kg':residual,'tolerancia_kg':tol},'MTOW - OEW de configuración - payload - fuel inicial. No valida OEW.')
    else:add('cierre_masa_resumen','NO_DISPONIBLE','Faltan MTOW, OEW, payload o fuel inicial.','Entradas finitas y convención coherente de crew.')
    matching=diag.get('matching') or result.get('diagrama',{})
    matching=matching if isinstance(matching,dict) else {}
    x=matching.get('ws_n_m2',[]);x=x if isinstance(x,list) else []
    curves=matching.get('curvas_tw',{});curves=curves if isinstance(curves,dict) else {}
    if len({v for v in x if finite(v)})<2:
        add('malla_matching','NO_DISPONIBLE',{'puntos_distintos_finitos':len({v for v in x if finite(v)})},'Al menos dos W/S para dibujar una curva; un punto no define región factible.')
    else:
        malformed=[name for name,values in curves.items() if not isinstance(values,list) or len(values)!=len(x)]
        add('malla_matching','CUMPLE' if curves and not malformed else 'NO_CUMPLE',{'n':len(x),'curvas':list(curves),'longitudes_incompatibles':malformed},'Longitudes de curvas coherentes; huecos/infinito de inviabilidad deben seguir explícitos, no recortarse.')
    actual_checks=rows(result.get('comprobaciones'))
    if actual_checks:
        failed=[r.get('comprobacion',r.get('id','sin nombre')) for r in actual_checks if r.get('cumple') is False]
        contradictory=result.get('factible_comprobaciones_implementadas') is True and bool(failed)
        add('estado_global_coherente','NO_CUMPLE' if contradictory else 'CUMPLE',{'flag_global':result.get('factible_comprobaciones_implementadas'),'incumplimientos':failed},'El flag global no puede declarar cumplimiento si hay filas negativas. CUMPLE aquí sólo significa coherencia documental.')
        unknown=[r.get('comprobacion',r.get('id','sin nombre')) for r in actual_checks if not isinstance(r.get('cumple'),bool)]
        add('comprobaciones_implementadas','NO_CUMPLE' if failed else 'NO_DISPONIBLE' if unknown else 'CUMPLE',{'incumplimientos':failed,'sin_estado':unknown},'Sólo las condiciones implementadas y registradas; no equivale a validación de aeronave completa.')
    else:add('estado_global_coherente','NO_DISPONIBLE','No hay comprobaciones individuales.','No inferir cumplimiento de una lista vacía.')
    motor=rows(diag.get('margenes_motor'))
    if motor:
        unknown=[i for i,r in enumerate(motor) if not r.get('rating') or not finite(r.get('motores_operativos')) or not all(finite(r.get(k)) for k in ['empuje_requerido_n','empuje_disponible_n','ratio','margen_n'])]
        failed=[i for i,r in enumerate(motor) if finite(r.get('ratio')) and r['ratio']>1.000001 or finite(r.get('margen_n')) and r['margen_n']<-.1]
        add('motor_rating_y_estado','NO_DISPONIBLE' if unknown else 'NO_CUMPLE' if failed else 'CUMPLE',{'filas':len(motor),'filas_sin_datos':unknown,'estados_insuficientes':failed},'Empuje requerido/disponible con rating y motores operativos; ratio<=1 y margen>=0 en estados calculados. No valida el deck.')
    else:add('motor_rating_y_estado','NO_DISPONIBLE','Sin márgenes motor por estados.','Requiere demanda, disponibilidad, rating y motores operativos.')
    for key,note in [('crucero_motor','TSFC usada y utilización del motor en crucero.'),('oei_ruta','OEI en ruta/techo, separado del segundo segmento.'),('payload_range','Matriz calculada de carga/alcance, con condiciones y factibilidad.'),('incertidumbre','Casos calculados; no fabricar intervalos probabilísticos.'),('convergencia_sensibilidad','Contraste numérico de pasos/mallas, no exactitud física.')]:
        data=rows(diag.get(key))
        add(key,'DOCUMENTADO' if data else 'NO_DISPONIBLE',{'filas':len(data)},note+' Presencia de filas no prueba cumplimiento físico.')
    events=rows(mission.get('eventos_reabastecimiento'))
    if 'eventos_reabastecimiento' in mission and not events:
        received=mission.get('combustible_recibido_kg')
        add('aar_sin_contactos','CUMPLE' if finite(received) and abs(received)<=.1 else 'NO_CUMPLE' if finite(received) else 'NO_DISPONIBLE',{'fuel_recibido_kg':received},'Sin contactos declarados debe haber transferencia neta cero.')
    if any(e.get('contacto_exitoso') is False for e in events):warnings.append('Hay contactos fallidos; verificar la política de combustible inicial fijo y la reserva precontacto. El fallo sigue consumiendo.')
    comparison=rows(diag.get('comparacion_747'))
    anchored=[r.get('magnitud') for r in comparison if any(s in str(r.get('rol','')).lower() for s in ['entrada','ancla','manual','fijad'])]
    if anchored:warnings.append('Magnitudes 747 fijadas/ancladas no son evidencia independiente: '+', '.join(str(s) for s in anchored))
    warnings.append('Una auditoría de balances, estructura y etiquetas no acredita física, aeronave completa ni certificación.')
    state='CON_DISCREPANCIAS' if any(c['estado']=='NO_CUMPLE' for c in checks) else 'CON_DATOS_PENDIENTES' if missing else 'CONSISTENTE_DOCUMENTALMENTE'
    return dict(estado=state,alcance='Auditoría de resultado guardado; no se ejecutaron trayectorias, solver ni una validación independiente nueva.',
        comprobaciones=checks,datos_faltantes=missing,advertencias=warnings)


def autoprueba():
    # Oráculos aritméticos mínimos, más estados ausentes y contradictorios.
    missing=validar_contexto5({})
    assert missing['estado']=='CON_DATOS_PENDIENTES'
    assert next(r for r in missing['comprobaciones'] if r['id']=='conservacion_fuel')['estado']=='NO_DISPONIBLE'
    base={'mision':{'combustible_inicial_kg':100.,'combustible_recibido_kg':40.,'combustible_consumido_kg':120.,'combustible_final_kg':20.}}
    good=validar_contexto5(base)
    assert next(r for r in good['comprobaciones'] if r['id']=='conservacion_fuel')['estado']=='CUMPLE'
    base['mision']['combustible_consumido_kg']=121.
    assert validar_contexto5(base)['estado']=='CON_DISCREPANCIAS'
    contradictory={'comprobaciones':[{'comprobacion':'caso negativo','cumple':False}],'factible_comprobaciones_implementadas':True}
    assert validar_contexto5(contradictory)['estado']=='CON_DISCREPANCIAS'
    singleton={'diagrama':{'ws_n_m2':[6000.],'curvas_tw':{'crucero':[.3]}}}
    assert next(r for r in validar_contexto5(singleton)['comprobaciones'] if r['id']=='malla_matching')['estado']=='NO_DISPONIBLE'
    noaar={'mision':{'eventos_reabastecimiento':[],'combustible_recibido_kg':10.}}
    assert validar_contexto5(noaar)['estado']=='CON_DISCREPANCIAS'
    return {'autopruebas':6,'estado':'correctas','alcance':'integridad documental; no validación física'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('resultado',type=Path,nargs='?');parser.add_argument('--config',type=Path)
    parser.add_argument('--salida',type=Path);parser.add_argument('--autoprueba',action='store_true')
    args=parser.parse_args()
    if args.autoprueba:data=autoprueba()
    else:
        if args.resultado is None:parser.error('Indicar resultado JSON o --autoprueba')
        result=json.loads(args.resultado.read_text(encoding='utf-8-sig'))
        cfg=json.loads(args.config.read_text(encoding='utf-8-sig')) if args.config else None
        data=validar_contexto5(result,cfg)
    text=json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)
    if args.salida:
        args.salida.parent.mkdir(parents=True,exist_ok=True);args.salida.write_text(text,encoding='utf-8')
    print(text)
    return 1 if data.get('estado')=='CON_DISCREPANCIAS' else 0


if __name__=='__main__':raise SystemExit(main())
