"""Informe de conclusión conceptual, con resultados, límites y datos ausentes.

Extiende exportar de informe4 conservando sus CSV, snapshot y procedencia.
No altera el solver ni convierte una comprobación documental en certificación.
"""
import base64
import csv
from datetime import datetime,timezone
import hashlib
import html
import io
import json
import math
import shutil
from pathlib import Path

from . import informe4


TABLES={
    'fases_actuacion':('Condiciones de cada restricción','Altitud, Mach, configuración, beta, rating y motores operativos de cada evaluación; una condición sin tiempo no verifica duración.'),
    'razones_empuje':('Razones de empuje y condición gobernante','Demanda y selección en las condiciones declaradas; no sustituye la comprobación de todos los estados.'),
    'margenes_motor':('Márgenes de empuje por estado','Rating y número de motores operativos forman parte de cada condición. Ratio >1 o margen negativo requiere atención.'),
    'crucero_motor':('Crucero y TSFC usada','Demanda/disponibilidad no equivale automáticamente a posición de palanca. Un mapa sintético no valida TSFC frente a potencia.'),
    'oei_ruta':('Motor inoperativo en ruta y techo','No confundir comprobación de segundo segmento con prestaciones OEI en ruta. Revisar Mach, beta y corrección neta de cada fila.'),
    'capacidad_tanques':('Capacidades y tanques','Revisar origen, sentido del límite y combustible utilizable; una geometría no certifica un tanque.'),
    'payload_range':('Casos de carga útil y alcance','Sólo puntos efectivamente calculados. No se infiere una envolvente a partir del caso nominal.'),
    'incertidumbre':('Hipótesis e incertidumbre','Casos deterministas y rangos de supuestos no son intervalos estadísticos de confianza.'),
    'convergencia_sensibilidad':('Sensibilidad a discretización y convergencia','Sólo demuestra estabilidad numérica de las magnitudes comparadas, no exactitud física.'),
    'drift_down':('Descenso OEI cuasiestacionario','Sin terreno, viento, hielo, transitorio ni AFM. La velocidad se optimiza por rejilla dentro del mapa.'),
    'fallo_contactos':('Fallo de contactos con combustible inicial fijo','Se mantiene la carga nominal. El diagnóstico de continuación no planifica un desvío ni garantiza llegada.'),
    'perfil_ascenso':('Duración del ascenso y demanda de motor','Se conserva avión, combustible inicial y alcance al destino. El cambio es un escenario explícito de perfil, no una corrección automática de los requisitos.'),
    'descenso':('Demanda de resistencia adicional en descenso','DeltaCD requerido frente al disponible declarado. Dimensionar un aerofreno requiere geometría, estructura, control y datos independientes.'),
    'comparacion_747':('Contraste con Boeing 747 y papel de cada magnitud','Una entrada o ancla reconstruida no es una predicción independiente. No interpretar como error porcentual un intervalo o una misión de condiciones incompatibles.'),
}


def publico(value):
    if isinstance(value,dict):return {str(k):publico(v) for k,v in value.items() if not str(k).startswith('_')}
    if isinstance(value,(list,tuple)):return [publico(v) for v in value]
    if isinstance(value,float) and not math.isfinite(value):return None
    if isinstance(value,Path):return str(value)
    return value


def filas(value):
    if isinstance(value,list):return [r for r in value if isinstance(r,dict)]
    if isinstance(value,dict):return filas(value.get('filas',value.get('casos',[])))
    return []


def numero(value):
    if value is None:return 'NO DISPONIBLE'
    if isinstance(value,bool):return 'SÍ' if value else 'NO'
    if isinstance(value,(int,float)):
        return f'{value:,.5g}' if math.isfinite(value) else 'NO FINITO / SIN SOLUCIÓN'
    if isinstance(value,(dict,list)):return json.dumps(publico(value),ensure_ascii=False,sort_keys=True)
    return str(value)


def _number(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def _estado_bool(value):
    return 'CUMPLE' if value is True else 'NO CUMPLE' if value is False else 'NO DISPONIBLE'


def _list(value):
    if value is None:return []
    return value if isinstance(value,list) else [value]


def resumen5(result,cfg):
    hist=filas(result.get('historial'))
    converged=result.get('convergido',result.get('calculo_convergido'))
    residual=hist[-1].get('residuo_relativo') if hist else None
    tolerance=cfg.get('solver',{}).get('tolerancia_relativa')
    if converged is None and _number(residual) and _number(tolerance):converged=abs(residual)<=tolerance
    checks=filas(result.get('comprobaciones'))
    context=result.get('validacion_contextual',{})
    if not isinstance(context,dict):context={'estado':'NO DISPONIBLE','advertencias':['Formato contextual no reconocido.']}
    return dict(caso=cfg.get('nombre','Caso sin nombre'),version_modelo=result.get('version_modelo'),
        convergencia_numerica=('EVALUACIÓN FIJA COMPLETADA; sin iteración de masa' if result.get('modo_analisis')=='verificar_aeronave' and converged else _estado_bool(converged)),residuo_relativo_final=residual,tolerancia_relativa=tolerance,
        comprobaciones_implementadas=_estado_bool(result.get('factible_comprobaciones_implementadas')),
        comprobaciones_satisfechas=sum(r.get('cumple') is True for r in checks),
        comprobaciones_no_satisfechas=sum(r.get('cumple') is False for r in checks),
        comprobaciones_sin_estado=sum(r.get('cumple') not in (True,False) for r in checks),
        estado_contextual=context.get('estado','NO DISPONIBLE'),alcance_contextual=context.get('alcance','NO DISPONIBLE'),
        validacion_aeronave_completa='NO ACREDITADA por este cálculo conceptual',
        fecha_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'))


def tablas5(result,cfg,sens):
    diag=result.get('diagnostico5',{});diag=diag if isinstance(diag,dict) else {}
    context=result.get('validacion_contextual',{});context=context if isinstance(context,dict) else {}
    mission=result.get('mision',{});weights=result.get('pesos',{})
    tables={key:filas(diag.get(key)) for key in TABLES}
    tables['fases_actuacion']=filas(result.get('diagrama',{}).get('fases_actuacion'))
    tables['comprobaciones_contextuales']=filas(context.get('comprobaciones'))
    tables['comprobaciones_calculo']=filas(result.get('comprobaciones'))
    tables['sensibilidad']=filas(sens)
    tables['datos_faltantes']=[r if isinstance(r,dict) else {'dato':str(r)} for r in _list(context.get('datos_faltantes'))]
    tables['eventos_contacto']=filas(mission.get('eventos_reabastecimiento'))
    tables['raymer_aplicabilidad']=[{'parametro':name,**value} for name,value in result.get('estimaciones_aplicadas',{}).items() if isinstance(value,dict)]
    metrics=[('MTOW al despegue',result.get('mtow_kg'),'kg'),('We sin tripulación',weights.get('vacio_sin_crew_kg'),'kg'),
        ('OEW de la configuración con crew',weights.get('oew_vvip_kg'),'kg'),('Payload',weights.get('payload_kg'),'kg'),
        ('Fuel inicial al despegue',mission.get('combustible_inicial_kg',mission.get('combustible_vuelo_kg')),'kg'),
        ('Fuel recibido NETO',mission.get('combustible_recibido_kg'),'kg'),('Transferencia BRUTA',mission.get('combustible_recibido_bruto_kg'),'kg'),
        ('Fuel consumido misión y reservas',mission.get('combustible_consumido_kg'),'kg'),('Fuel final tras reservas',mission.get('combustible_final_kg'),'kg'),
        ('Consumo de misión principal',mission.get('trip_kg'),'kg'),('Consumo de segmentos de reserva',mission.get('reserva_segmentos_kg'),'kg'),
        ('Contingencia retenida',mission.get('contingencia_kg'),'kg'),('Reserva final + contingencia',mission.get('reserva_final_exigida_kg'),'kg'),
        ('Fuel al destino',mission.get('combustible_destino_kg'),'kg'),('Residuo balance combustible',mission.get('balance_combustible_residuo_kg'),'kg'),
        ('Residuo cierre de masa',result.get('residuo_masa_kg'),'kg')]
    tables['balance_masas_combustible']=[dict(magnitud=n,valor=v,unidad=u,estado='DISPONIBLE' if v is not None else 'NO DISPONIBLE') for n,v,u in metrics]
    return tables


def _csv(rows):
    output=io.StringIO(newline='')
    if not rows:return 'estado\nNO DISPONIBLE: sin filas documentadas\n'
    flat=[{k:json.dumps(publico(v),ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list)) else publico(v) for k,v in row.items()} for row in rows]
    fields=list(dict.fromkeys(k for row in flat for k in row))
    writer=csv.DictWriter(output,fieldnames=fields,delimiter=';');writer.writeheader();writer.writerows(flat)
    return output.getvalue().replace('\r\n','\n')


def _dump(path,data):
    path.write_text(json.dumps(publico(data),ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def _critical(rows):
    def rank(row):
        failed=row.get('cumple') is False or row.get('factible') is False or any(s in str(row.get('estado','')).lower() for s in ('no cumple','no_cumple','fallo','incumpl'))
        margin=row.get('margen_n')
        return (0 if failed or (_number(margin) and margin<0) else 1,margin if _number(margin) else 0)
    return sorted(rows,key=rank)


def _html_table(rows,filename=None,limit=150):
    if not rows:return '<p class="missing">NO DISPONIBLE: no hay filas documentadas para esta ejecución.</p>'
    columns=list(dict.fromkeys(k for row in rows for k in row))
    selected=_critical(rows)[:limit]
    text='<div class="tablewrap"><table><thead><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in columns)+'</tr></thead><tbody>'
    for row in selected:
        bad=row.get('cumple') is False or row.get('factible') is False or (_number(row.get('margen_n')) and row['margen_n']<0)
        text+='<tr'+(' class="badrow"' if bad else '')+'>'+''.join('<td>'+html.escape(numero(row.get(k)))+'</td>' for k in columns)+'</tr>'
    text+='</tbody></table></div>'
    if len(rows)>limit:text+=f'<p>Se muestran {limit} de {len(rows)} filas, con incumplimientos/márgenes críticos primero. El CSV contiene todas las filas.</p>'
    if filename:
        data=base64.b64encode(_csv(rows).encode('utf-8-sig')).decode('ascii')
        text+=f'<p><a download="{html.escape(filename)}" href="data:text/csv;base64,{data}">Descargar {html.escape(filename)} ({len(rows)} filas)</a></p>'
    return text


LIMITES=[
    'El cierre numérico y las comprobaciones implementadas no equivalen a validación física de aeronave completa ni a certificación.',
    'Una magnitud fijada manualmente, un límite de entrada o un ancla de OEW reconstruida no cuentan como predicción independiente.',
    'Motor: identificar rating, motores operativos y base instalado/no instalado. TSFC sintética sin dependencia de potencia no es un engine deck real.',
    'Peso: armonizar We sin crew con OEW comercial. Un método global y una suma por componentes son alternativas, no términos adicionales.',
    'Aerodinámica: justificar superficie mojada, Cfe/FF, interferencias, CLmax y resistencia de onda. No sumar dos métodos alternativos de CD0.',
    'AAR: el modelo del receptor y transferencias prescritas no acredita cisterna, encuentro, compatibilidad, estelas ni disponibilidad operacional.',
    'Reservas: distinguir consumo explícito, contingencia retenida y reserva final; declarar si el alcance es crucero, ruta hasta destino o total con reservas.',
    'CG/trim: estaciones y derivadas de entrada no sustituyen inercias, modos dinámicos ni autoridad no lineal.',
    'Campo: curvas conceptuales AEO/OEI y frenado no sustituyen prestaciones certificadas bajo condiciones equivalentes.',
    'Sensibilidad: una malla de hipótesis calculadas no es una distribución de probabilidad ni una envolvente payload-range validada.',
    '747: usar intervalos de referencia y condiciones compatibles. Las reglas de reserva de Boeing no identificadas impiden atribuir toda discrepancia a error de consumo.',
]


def texto5(result,cfg,summary,tables):
    lines=['INFORME DE CONCLUSIÓN CONCEPTUAL · CÓDIGO 5','Caso: '+str(summary['caso'])]
    for key in ['version_modelo','convergencia_numerica','comprobaciones_implementadas','estado_contextual','validacion_aeronave_completa']:
        lines.append(key+': '+numero(summary.get(key)))
    lines.append('Alcance contextual: '+numero(summary.get('alcance_contextual')))
    lines.append(f"Comprobaciones del cálculo: {summary['comprobaciones_satisfechas']} satisfechas; {summary['comprobaciones_no_satisfechas']} no satisfechas; {summary['comprobaciones_sin_estado']} sin estado.")
    context=result.get('validacion_contextual',{})
    context=context if isinstance(context,dict) else {}
    warnings=list(_list(result.get('advertencias')))+list(_list(context.get('advertencias')))
    if warnings:lines+=['','ADVERTENCIAS']+[str(w) for w in dict.fromkeys(str(w) for w in warnings)]
    for key,data in tables.items():
        heading=TABLES.get(key,(key.replace('_',' ').capitalize(),''))[0]
        lines+=['',heading.upper(),'-'*len(heading)]
        if not data:
            if key=='eventos_contacto' and 'eventos_reabastecimiento' in result.get('mision',{}):lines.append('NO APLICA: no hay contactos configurados en este resultado.')
            elif key=='raymer_aplicabilidad' and 'estimaciones_aplicadas' in result:lines.append('NO APLICA: no se registraron sustituciones históricas/manuales; consultar el método actual y sus límites.')
            else:lines.append('NO DISPONIBLE: no se documentaron filas; no se asume cumplimiento.')
        else:
            for row in _critical(data)[:50]:lines.append(' | '.join(k+'='+numero(v) for k,v in row.items()))
            if len(data)>50:lines.append(f'{len(data)} filas totales. Todas están en {key}5.csv; se priorizan aquí las críticas.')
    lines+=['','LÍMITES PARA LA CONCLUSIÓN']+['- '+t for t in LIMITES]
    lines+=['','TRAZABILIDAD','Ver entradas_utilizadas/, manifest_ejecucion.json, manifest_informe5.json y diagnostico5.json.',
        'Los datos no disponibles no se han sustituido por cero. La evidencia histórica leída no equivale a una validación repetida en esta ejecución.']
    return '\n'.join(lines)+'\n'


def exportar5(result,cfg,tables,audit,sens,root,out,images,sources):
    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    closed=publico(result.get('configuracion_cerrada',cfg));safe=publico(result)
    required=('mtow_kg','pesos','mision','geometria','punto_diseno','historial','comprobaciones','diagrama','estabilidad')
    base_complete=all(key in safe for key in required)
    detail='NO DISPONIBLE: faltan bloques del resultado para exportar el detalle completo compatible.'
    if base_complete:
        # Exportador real: conserva datos/CSV, snapshot y hashes sin reimplementar el cierre.
        informe4.exportar(safe,cfg,tables,audit,sens,root,out,images,sources)
        detail=(out/'resultados.txt').read_text(encoding='utf-8-sig').replace('DIMENSIONAMIENTO CONCEPTUAL VVIP — CÓDIGO 4','DETALLE DEL CÁLCULO · CÓDIGO 5')
        (out/'detalle_calculo.txt').write_text(detail,encoding='utf-8-sig')
        # Las entradas fuera de datos/ también deben quedar reproducibles.
        # Se copian bajo un nombre seguro y se reescribe sólo el snapshot.
        snapshot=out/'entradas_utilizadas'
        replay=json.loads((snapshot/'requisitos.json').read_text(encoding='utf-8-sig'))
        replay['carpeta_base_datos']='.'
        files=[]
        locations=[('propulsion','archivo_mapa_motor'),('mision','archivo_segmentos'),
            ('geometria','archivo_zonas_cabina'),('masas','archivo_reparto_vacio'),
            ('masas','archivo_payload'),('masas','archivo_inventario_vvip')]
        for section,key in locations:
            value=closed.get(section,{}).get(key)
            if not value:continue
            origin=(root/value).resolve()
            if not origin.is_file():raise ValueError('Entrada del cálculo no disponible para snapshot: '+str(origin))
            digest=hashlib.sha256(origin.read_bytes()).hexdigest()
            target=Path('datos/entradas_caso')/(digest[:12]+'_'+origin.name)
            (snapshot/target).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(origin,snapshot/target)
            replay[section][key]=target.as_posix()
            files.append({'campo':section+'.'+key,'origen':str(origin),'copia':target.as_posix(),'sha256':digest})
        model=closed.get('archivo_modelo_componentes')
        if model:
            origin=(root/model).resolve();digest=hashlib.sha256(origin.read_bytes()).hexdigest()
            target=Path('datos/entradas_caso')/(digest[:12]+'_'+origin.name)
            shutil.copy2(origin,snapshot/target);replay['archivo_modelo_componentes']=target.as_posix()
            files.append({'campo':'archivo_modelo_componentes','origen':str(origin),'copia':target.as_posix(),'sha256':digest})
        _dump(snapshot/'requisitos.json',replay)
        _dump(snapshot/'manifest_entradas_caso5.json',files)
        execution=json.loads((out/'manifest_ejecucion.json').read_text(encoding='utf-8-sig'))
        execution['sha256']['configuracion_cerrada_snapshot']=hashlib.sha256((snapshot/'requisitos.json').read_bytes()).hexdigest()
        execution['entradas_caso5']=files
        _dump(out/'manifest_ejecucion.json',execution)
    else:
        _dump(out/'resultados.json',safe)
        _dump(out/'configuracion_recibida5.json',closed)
    summary=resumen5(safe,closed);new_tables=tablas5(safe,closed,sens)
    report=texto5(safe,closed,summary,new_tables)
    (out/'resultados.txt').write_text(report,encoding='utf-8-sig')
    (out/'conclusion_conceptual5.txt').write_text(report,encoding='utf-8-sig')
    _dump(out/'resumen5.json',summary);_dump(out/'diagnostico5.json',safe.get('diagnostico5',{}))
    _dump(out/'validacion_contextual.json',safe.get('validacion_contextual',{'estado':'NO DISPONIBLE'}))
    for key,data in new_tables.items():
        no_aar=key=='eventos_contacto' and not data and 'eventos_reabastecimiento' in safe.get('mision',{})
        no_overrides=key=='raymer_aplicabilidad' and not data and 'estimaciones_aplicadas' in safe
        content='estado;nota\nNO_APLICA;sin contactos configurados\n' if no_aar else 'estado;nota\nNO_APLICA;sin sustituciones históricas o manuales registradas\n' if no_overrides else _csv(data)
        (out/(key+'5.csv')).write_text(content,encoding='utf-8-sig')
    page='''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Conclusión conceptual · Código 5</title><style>
body{font:15px/1.6 system-ui,Segoe UI,sans-serif;background:#edf2f6;color:#26384b;margin:0}main{max-width:1220px;margin:30px auto;padding:0 20px}header{background:#193e5c;color:white;padding:28px;border-radius:12px}h1{font-size:29px;line-height:1.2}h2{font-size:22px}h3{font-size:17px}section{background:white;padding:25px;margin:20px 0;border-radius:12px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:15px}.metric{padding:12px;background:#f0f4f7;border-radius:6px}.metric strong{display:block;font-size:19px}.missing,.caution{padding:12px 16px;border-left:4px solid #a47b35;background:#fff5e6}.badrow{background:#fff0ee}.tablewrap{overflow:auto;max-height:550px}table{border-collapse:collapse;white-space:nowrap;font-size:12px;width:100%}td,th{padding:8px 10px;border-bottom:1px solid #dde5ec;text-align:left}th{position:sticky;top:0;background:#e9f0f5}img{width:100%;height:auto}figure{margin:20px 0}figcaption{font-size:13px;color:#526477}details{margin:15px 0}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.55 Consolas,monospace}a{color:#12638b}nav{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}footer{font-size:13px;margin:25px 0}@media print{main{margin:0}section{break-inside:avoid}.tablewrap{max-height:none}nav{display:none}}</style><main>'''
    page+='<header><h1>Conclusión del estudio conceptual · Código 5</h1><p>'+html.escape(str(summary['caso']))+'</p><p>'+html.escape(str(summary['fecha_utc']))+'</p></header>'
    page+='<nav><a href="#conclusion">Conclusión</a><a href="#pendientes">Datos pendientes</a><a href="#tablas">Diagnósticos</a><a href="#figuras">Gráficos</a><a href="#alcance">Alcance y evidencia</a></nav>'
    page+='<section id="conclusion"><h2>Tres preguntas distintas</h2><div class="metrics">'
    for name,value in [('Convergencia numérica',summary['convergencia_numerica']),('Comprobaciones implementadas',summary['comprobaciones_implementadas']),('Evaluación contextual',summary['estado_contextual'])]:page+='<div class="metric">'+html.escape(name)+'<strong>'+html.escape(numero(value))+'</strong></div>'
    page+='</div><p class="caution">'+html.escape(summary['validacion_aeronave_completa'])+'. Resolver las ecuaciones y satisfacer sus límites no acredita todos los supuestos físicos ni una aeronave certificada.</p>'
    page+='<p>Alcance documentado: '+html.escape(numero(summary['alcance_contextual']))+'</p>'
    page+=f"<p>{summary['comprobaciones_satisfechas']} comprobaciones satisfechas, {summary['comprobaciones_no_satisfechas']} no satisfechas y {summary['comprobaciones_sin_estado']} sin estado documentado.</p>"
    page+=_html_table(new_tables['comprobaciones_calculo'],'comprobaciones_calculo5.csv')+'</section>'
    context=safe.get('validacion_contextual',{});context=context if isinstance(context,dict) else {}
    warnings=list(_list(safe.get('advertencias')))+list(_list(context.get('advertencias')))
    page+='<section id="pendientes"><h2>Datos pendientes y condiciones de uso</h2>'+_html_table(new_tables['datos_faltantes'],'datos_faltantes5.csv')
    if warnings:page+='<h3>Advertencias de esta ejecución</h3><ul>'+''.join('<li>'+html.escape(str(w))+'</li>' for w in dict.fromkeys(str(w) for w in warnings))+'</ul>'
    page+='</section><section id="tablas"><h2>Diagnósticos y balances</h2>'
    page+='<h3>Balance de masas y combustible</h3><p>Inicial + recibido neto − consumido − final = residuo. La transferencia no se añade al MTOW inicial. Las reservas retenidas no son un segundo consumo.</p>'+_html_table(new_tables['balance_masas_combustible'],'balance_masas_combustible5.csv')
    for key,(heading,note) in TABLES.items():
        page+='<details'+(' open' if key in ('razones_empuje','capacidad_tanques') else '')+'><summary>'+html.escape(heading)+'</summary><p>'+html.escape(note)+'</p>'+_html_table(new_tables[key],key+'5.csv')+'</details>'
    for key,heading in [('eventos_contacto','Contactos exitosos y fallidos'),('sensibilidad','Sensibilidad ejecutada'),('raymer_aplicabilidad','Manuales, fuentes Raymer y aplicabilidad'),('comprobaciones_contextuales','Comprobaciones contextuales')]:
        page+='<details><summary>'+heading+'</summary>'
        if key=='eventos_contacto' and not new_tables[key] and 'eventos_reabastecimiento' in safe.get('mision',{}):page+='<p>NO APLICA: esta ejecución no contiene contactos configurados.</p>'
        elif key=='raymer_aplicabilidad' and not new_tables[key] and 'estimaciones_aplicadas' in safe:page+='<p>NO APLICA: no se registraron sustituciones históricas/manuales. Consultar el método actual y sus límites.</p>'
        else:page+=_html_table(new_tables[key],key+'5.csv')
        page+='</details>'
    page+='</section><section id="figuras"><h2>Gráficos del caso</h2>'
    graph_manifest={}
    if images:
        manifest_path=Path(images[0]).parent/'manifest_graficos5.json'
        if manifest_path.exists():
            try:graph_manifest={r['png']:r for r in json.loads(manifest_path.read_text(encoding='utf-8')).get('figuras',[])}
            except (OSError,ValueError,KeyError):graph_manifest={}
    displayed=[]
    for value in images:
        path=Path(value)
        if not path.is_file():page+='<p class="missing">NO DISPONIBLE: imagen '+html.escape(path.name)+'</p>';continue
        metadata=graph_manifest.get(path.name,{})
        page+='<figure><img alt="'+html.escape(metadata.get('titulo',path.stem))+'" src="data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode('ascii')+'"><figcaption>'+html.escape(metadata.get('nota','Ver datos de esta ejecución; la figura no acredita validación física.'))+'</figcaption></figure>'
        displayed.append({'archivo':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    if not images:page+='<p class="missing">NO DISPONIBLE: gráficos no generados en esta ejecución.</p>'
    page+='</section><section id="alcance"><h2>Alcance válido de la conclusión</h2><ul>'+''.join('<li>'+html.escape(t)+'</li>' for t in LIMITES)+'</ul>'
    page+='<details><summary>Detalle de cálculo compatible y evidencia leída</summary><pre>'+html.escape(detail)+'</pre></details>'
    page+='<details><summary>Informe textual de conclusión</summary><pre>'+html.escape(report)+'</pre></details></section>'
    page+='<footer>Los CSV incorporados contienen todas las filas documentadas. Consultar entradas_utilizadas/, manifest_ejecucion.json y manifest_informe5.json para identificar datos, código y evidencia. NO DISPONIBLE nunca significa cero ni cumplimiento.</footer></main></html>'
    (out/'informe.html').write_text(page,encoding='utf-8')
    _dump(out/'manifest_informe5.json',dict(fecha_utc=summary['fecha_utc'],exportacion_base_completa=base_complete,
        esquema='diagnostico5 y validacion_contextual opcionales; ausencias explícitas',
        imagenes=displayed,archivos_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file() and (p.name.endswith('5.csv') or p.name in ('resumen5.json','diagnostico5.json','validacion_contextual.json','informe.html','resultados.txt'))},
        validacion_fisica='NO ACREDITADA por esta exportación'))


exportar=exportar5
