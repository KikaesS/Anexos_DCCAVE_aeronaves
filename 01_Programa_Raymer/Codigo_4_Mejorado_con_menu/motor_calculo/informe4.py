"""Informes Codigo4: balances explícitos, evidencia, alcance y trazabilidad."""
import base64
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path
import shutil
from .informe import json_write, csv_write


def publico(obj):
    """Excluir cachés/objetos internos del solver de los snapshots públicos."""
    if isinstance(obj, dict):
        return {str(k): publico(v) for k, v in obj.items() if not str(k).startswith('_')}
    if isinstance(obj, (list, tuple)):
        return [publico(v) for v in obj]
    return obj


def numero(value, digits=3):
    if value is None:
        return 'no disponible'
    if isinstance(value, bool):
        return 'sí' if value else 'no'
    if isinstance(value, (int, float)):
        return f'{value:,.{digits}f}' if math.isfinite(value) else 'no finito / sin solución'
    return str(value)


def filas_csv(rows):
    return [{k: json.dumps(publico(v), ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v
             for k, v in row.items()} for row in rows]


def evidencia_guardada(root):
    """Leer evidencia existente; no ejecutar ni declarar una validación nueva."""
    root = Path(root)
    evidence = []
    for name in ['auditoria_excel.json', 'validacion_regresion.json','validacion_raymer.json']:
        candidates = [root/'validacion/resultados'/name, root/'resultados_validacion'/name,
                      root/'validacion/resultados_raymer/ecuaciones_excel'/name]
        path = next((p for p in candidates if p.exists()), None)
        if path is None:
            evidence.append({'archivo': name, 'estado': 'pendiente: informe de validación no encontrado'})
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            row = {'archivo': str(path.relative_to(root)), 'sha256_informe': hashlib.sha256(path.read_bytes()).hexdigest(),
                   'estado': 'evidencia existente leída; no se ejecutó de nuevo en este cálculo', 'resumen': data.get('resumen')}
            hashes = data.get('sha256', {})
            if hashes:
                discrepancies = [name for name, digest in hashes.items()
                                 if not (root/name).is_file() or hashlib.sha256((root/name).read_bytes()).hexdigest() != digest]
                row['vigencia_datos_codigo'] = 'coincide con hashes actuales' if not discrepancies else 'obsoleta o fuente no disponible'
                row['hashes_discrepantes'] = discrepancies
            else:
                row['vigencia_datos_codigo'] = 'no acreditada: el informe no contiene hashes de código'
            if name == 'auditoria_excel.json':
                row['contrastes_codigo'] = data.get('contrastes_codigo', [])
                book = data.get('libro', {})
                source = Path(book.get('archivo', ''))
                row['sha256_excel'] = book.get('sha256')
                row['fuente_excel_disponible_coincide'] = bool(source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest() == book.get('sha256'))
            elif name=='validacion_regresion.json':
                row['benchmarks'] = data.get('benchmarks', [])
            else:
                row['alcance']=data.get('alcance')
                row['aritmetica_raymer']=data.get('raymer',{}).get('todos_oraculos_coinciden')
                row['excel_original_preservado']=data.get('excel',{}).get('original_preservado')
            evidence.append(row)
        except (OSError, ValueError, TypeError) as error:
            evidence.append({'archivo': str(path), 'estado': 'no se pudo leer evidencia', 'error': str(error)})
    return evidence


def matriz_alcance(cfg, result):
    weight_method = result['pesos'].get('metodo_oew', 'estadistico')
    aero_method = cfg.get('aerodinamica', {}).get('metodo', 'prescrito')
    return [
        {'bloque': 'Requisitos y misión', 'estado': 'parametrizado', 'limite': 'Justificar misión VVIP, aeropuertos, ocupantes y base de certificación'},
        {'bloque': 'Cierre masa/misión/actuaciones', 'estado': 'integrado', 'limite': 'Convergencia numérica no demuestra viabilidad física'},
        {'bloque': 'Peso vacío', 'estado': weight_method, 'limite': result['pesos'].get('convencion_pesos',result['pesos'].get('nota_componentes','Ver método y fuentes seleccionadas; no ejecución FLOPS'))},
        {'bloque': 'Aerodinámica', 'estado': aero_method, 'limite': 'Cf/formas conceptuales y onda tabulada hipotética; faltan polares validadas'},
        {'bloque': 'Trayectorias y reservas', 'estado': result['mision'].get('modelo_mision', 'conceptual'), 'limite': 'Perfil puntual prescrito; revisar drag adicional y motor real'},
        {'bloque': 'Reabastecimiento receptor', 'estado': 'balance y contactos configurados', 'limite': 'Sin cisterna, disponibilidad, acoplamiento de estelas ni certificación AAR'},
        {'bloque': 'Campo compensado', 'estado': 'accelerate-go/stop conceptual', 'limite': 'Sin transición completa, viento, pendiente, pavimento mojado o frenos calientes'},
        {'bloque': 'Ala/fuselaje/colas/nacelas', 'estado': 'geometría paramétrica conceptual', 'limite': 'Sin CAD verificado, estructura detallada, aeroelasticidad o bodega/evacuación completas'},
        {'bloque': 'Hipersustentación', 'estado': 'estimación por área y coeficientes', 'limite': 'No predice separación ni valida la geometría de slats/flaps'},
        {'bloque': 'CG y trim', 'estado': 'componentes/tanques y equilibrio lineal', 'limite': 'Estaciones y derivadas supuestas; autoridad de mando pendiente de validación'},
        {'bloque': 'Estabilidad dinámica', 'estado': 'pendiente', 'limite': 'Faltan inercias y derivadas para modos longitudinales y laterales'},
        {'bloque': 'Tren, sistemas y economía', 'estado': 'parcial / pendiente', 'limite': 'Pesos/estaciones no sustituyen integración, arquitectura, seguridad ni costes'},
        {'bloque': 'Validación independiente', 'estado': 'ver evidencia guardada', 'limite': 'Regresión fuera de familia y equivalencias Excel no validan avión completo'},
    ]


def texto(result, cfg, tables, audit, sens, sources, evidence=None):
    m, w, g = result['mision'], result['pesos'], result['geometria']
    p = result['punto_diseno']
    lines = ['DIMENSIONAMIENTO CONCEPTUAL VVIP — CÓDIGO 4',
             'Ejecución UTC: '+datetime.now(timezone.utc).isoformat(timespec='seconds'),
             'Caso: '+str(cfg.get('nombre', 'sin nombre')),
             'Modelo: '+str(result.get('version_modelo')),
             'Cálculo convergido. Comprobaciones implementadas: '+('todas satisfechas' if result.get('factible_comprobaciones_implementadas') else 'hay condiciones NO satisfechas'),
             'Resultado conceptual; no constituye validación de aeronave ni certificación.']
    def title(label):
        lines.extend(['', label.upper(), '='*len(label)])
    def values(data):
        for label, value in data.items():
            lines.append(f'{label}: {numero(value)}')
    title('Entradas y convenciones')
    values({'Alcance prescrito [nmi]': cfg['mision']['alcance_nmi'], 'Mach nominal': cfg['mision']['mach_crucero'],
            'Ocupantes totales': cfg['masas']['ocupantes_totales'], 'Tripulantes': cfg['masas']['tripulantes'],
            'Payload explícito [kg]': w['payload_kg'], 'Método OEW': w.get('metodo_oew'),
            'Método aerodinámico': cfg['aerodinamica'].get('metodo', 'prescrito'),
            'Número de motores': cfg['propulsion']['numero_motores']})
    lines.extend(['SI interno: kg, N, m, s. W/S en N/m². TSFC normalizada en 1/h.',
                  'MTOW se refiere a soltar frenos; taxi previo se añade aparte en rampa.',
                  'T_SL es empuje neto instalado. Un rating nominal público no es un engine deck.',
                  'El alcance horizontal total integra trayectorias, contactos y reservas; no equivale al alcance de crucero prescrito.'])
    title('Balance de masa y combustible')
    labels = [('MTOW al soltar frenos [kg]', result['mtow_kg']), ('OEW VVIP incluido crew [kg]', w['oew_vvip_kg']),
              ('Payload [kg]', w['payload_kg']), ('Masa seca OEW + payload [kg]', m.get('masa_seca_kg')),
              ('Combustible INICIAL al despegue [kg]', m.get('combustible_inicial_kg', m.get('combustible_vuelo_kg'))),
              ('Combustible en RAMPA incluido taxi [kg]', m.get('combustible_rampa_kg')),
              ('Combustible RECIBIDO neto en vuelo [kg]', m.get('combustible_recibido_kg')),
              ('Transferencia BRUTA requerida [kg]', m.get('combustible_recibido_bruto_kg')),
              ('Combustible CONSUMIDO en misión y reservas [kg]', m.get('combustible_consumido_kg')),
              ('Combustible FINAL después de reservas [kg]', m.get('combustible_final_kg')),
              ('Reserva final + contingencia exigidas [kg]', m.get('reserva_final_exigida_kg')),
              ('Consumo de la misión principal [kg]', m.get('trip_kg')),
              ('Consumo en segmentos de reserva [kg]', m.get('reserva_segmentos_kg')),
              ('Contingencia conservada [kg]', m.get('contingencia_kg')),
              ('Máximo combustible en rampa/misión [kg]', m.get('max_combustible_mision_kg')),
              ('Capacidad geométrica de combustible [kg]', g['combustible']['capacidad_kg']),
              ('Masa máxima observada en vuelo [kg]', m.get('max_masa_vuelo_kg')),
              ('Masa al destino normal [kg]', m.get('masa_destino_kg')),
              ('Residuo del cierre MTOW [kg]', result.get('residuo_masa_kg')),
              ('Residuo de conservación de combustible [kg]', m.get('balance_combustible_residuo_kg'))]
    values(dict(labels))
    lines.extend(['Conservación: fuel inicial + recibido neto − consumido − fuel final = residuo.',
                  'Combustible inicial, recibido y consumido son magnitudes diferentes; el recibido no se suma al MTOW inicial.',
                  'La contingencia y reserva final son combustible retenido: no se deben sumar de nuevo al consumo.',
                  'El máximo incluye estados de contacto y carga de rampa; revisar límites de masa y tanque simultáneamente.'])
    title('Valores manuales y estimaciones históricas aplicadas')
    trace=result.get('estimaciones_aplicadas',{})
    lines.append('Sin elecciones alternativas: se conserva el modelo actual.' if not trace else 'Ver estimaciones_aplicadas.json/.csv: valor, fórmula, edición, coeficientes, unidades y avisos.')
    for key,value in trace.items():
        lines.append(key+' | '+json.dumps(value,ensure_ascii=False,sort_keys=True))
    lines.append('Un rango típico no es una regresión. El R² de puntos leídos mide la reproducción de una curva publicada, no el error de predicción de una aeronave.')
    title('Punto de diseño y campo conceptual')
    values({'W/S [N/m²]': p['ws_n_m2'], 'T/W neto instalado': p['tw'], 'Restricción gobernante': p.get('restriccion_gobernante'),
            'Criterio de selección': p.get('criterio'), 'Iteraciones': len(result['historial'])})
    for name in ['campo_compensado', 'despegue', 'aterrizaje']:
        lines.append(name.upper())
        values(result.get(name, {}))
    title('Comprobaciones implementadas')
    for c in result['comprobaciones']:
        lines.append(f"{'SATISFACE' if c['cumple'] else 'NO SATISFACE'} | {c['comprobacion']} | valor {numero(c['valor'], 6)} | límite {numero(c['limite'], 6)} | {c.get('unidad', '')}")
    values({key: m.get(key) for key in ['factible_balance_mision', 'limites_mision_verificados', 'factible_comprobaciones_mision']})
    title('Componentes y geometría')
    lines.append(w.get('nota_componentes', 'OEW estadístico / reparto conceptual; ver datos y método.'))
    for row in w.get('componentes', result.get('reparto_vacio', [])):
        lines.append(f"{row.get('grupo')} | {numero(row.get('masa_kg'))} kg | x={numero(row.get('x_m'))} m | {row.get('metodo', '')}")
    for group, data in g.items():
        lines.append(str(group).upper())
        if isinstance(data, dict):
            for key, val in data.items():
                if not isinstance(val, (dict, list)):
                    lines.append('  '+key+': '+numero(val))
    title('CG y trim lineal')
    st = result['estabilidad']
    values({'Punto neutro [MAC]': st.get('x_np_mac'), 'Margen estático mínimo [MAC]': st.get('margen_estatico_min'),
            'Trim satisface todos los casos calculados': st.get('trim_cumple'), 'Residuo máximo de trim': st.get('residuo_trim_max'),
            'Casos CG': len(st.get('casos_cg', [])), 'Condiciones de trim': len(st.get('trim', []))})
    lines.append(st.get('nota', ''))
    for row in sorted(st.get('casos_cg', []), key=lambda r: r['margen_estatico'])[:5]:
        lines.append('CG crítico: '+json.dumps(row, ensure_ascii=False))
    failed = [r for r in st.get('trim', []) if not r.get('cumple')]
    for row in failed[:12]:
        lines.append('TRIM FUERA DE LÍMITES: '+json.dumps(row, ensure_ascii=False))
    if len(failed) > 12:
        lines.append(f'Otros {len(failed)-12} casos fuera de límites en trim.csv.')
    title('Contactos de reabastecimiento')
    events = m.get('eventos_reabastecimiento', [])
    if not events:
        lines.append('No hay contactos en esta ejecución.')
    for event in events:
        lines.append(json.dumps(publico(event), ensure_ascii=False, sort_keys=True))
    lines.append('Se modela exclusivamente el receptor y la transferencia prescrita. La masa/caudal del cisterna, disponibilidad y certificación del encuentro quedan pendientes.')
    title('Sensibilidad con cierre completo')
    if not sens:
        lines.append('No ejecutada en este cálculo (--sin-sensibilidad).')
    for row in sens:
        lines.append(json.dumps(publico(row), ensure_ascii=False, sort_keys=True))
    title('Evidencia de validación guardada')
    for row in evidence or []:
        lines.append(json.dumps(row, ensure_ascii=False, sort_keys=True))
    if not evidence:
        lines.append('Pendiente: no se ha leído evidencia de validación.')
    lines.append('Equivalencias Excel y validación cruzada de regresiones convencionales no validan el buildup, el mapa motor, el AAR, trim o la aeronave completa.')
    title('Hipótesis y límites materiales')
    lines.extend(['Pesos: método seleccionado arriba; Raymer We excluye crew. Correlaciones y repartos requieren calibración independiente; no es una ejecución de FLOPS.',
                  'Aerodinámica: resistencia por componentes y onda tabulada hipotética. Interferencias, mojadas y CLmax requieren datos independientes.',
                  'Motor: mapa sintético; no se ha obtenido un deck comercial ni se valida el rendimiento instalado.',
                  'Trayectoria: modelo puntual de energía con perfil prescrito. No simula guiado de encuentro ni estelas del cisterna.',
                  'Campo: accelerate-go/stop aproximados y velocidad crítica calculada; no prestaciones certificadas.',
                  'Control: modelo lineal con derivadas y límites de entrada; sin estabilidad dinámica ni control no lineal.',
                  'Geometría: definición paramétrica de componentes; faltan CAD/CFD y validación estructural.',
                  'La selección de W/S y T/W según restricciones no implica una optimización global del diseño.'])
    title('Advertencias del cálculo')
    lines.extend('- '+str(a) for a in result.get('advertencias', []))
    title('Matriz de alcance frente a la memoria de referencia')
    for row in matriz_alcance(cfg, result):
        lines.append(f"{row['bloque']} | {row['estado']} | {row['limite']}")
    lines.append('La memoria regional es una referencia de metodología; no se han transferido sus cifras, hélices o arquitectura al reactor VVIP.')
    title('Fuentes y reproducción')
    rows = sources if isinstance(sources, list) else sources.get('fuentes', []) if isinstance(sources, dict) else []
    for source in rows:
        lines.append(json.dumps(publico(source), ensure_ascii=False, sort_keys=True))
    lines.extend(['entradas_utilizadas/requisitos.json contiene la configuración cerrada, sin claves internas.',
                  'entradas_utilizadas/requisitos_entrada.json conserva la entrada original pública.',
                  'manifest_ejecucion.json registra hashes de código, datos, fuentes y evidencia leída.',
                  'Comprobar estado_ejecucion.json: resultados anteriores pueden permanecer tras un intento fallido.'])
    return '\n'.join(lines)+'\n'


def exportar(result, cfg, tables, audit, sens, root, out, images, sources):
    root, out = Path(root), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    closed = publico(result.get('configuracion_cerrada', cfg))
    evidence = evidencia_guardada(root)
    report = texto(result, closed, tables, audit, sens, sources, evidence)
    (out/'resultados.txt').write_text(report, encoding='utf-8-sig')
    json_write(out/'resultados.json', publico(result))
    json_write(out/'regresiones_ajustadas.json', audit)
    json_write(out/'validacion_consultada.json', evidence)
    json_write(out/'estimaciones_aplicadas.json',result.get('estimaciones_aplicadas',{}))
    json_write(out/'opciones_estimacion_aplicadas.json',result.get('opciones_estimacion_aplicadas',{}))
    m, st = result['mision'], result['estabilidad']
    tables_out = {'mision.csv': m['segmentos'], 'trayectoria.csv': m.get('estados_trayectoria', []),
                  'eventos_reabastecimiento.csv': m.get('eventos_reabastecimiento', []), 'iteraciones.csv': result['historial'],
                  'componentes.csv': result['pesos'].get('componentes', result.get('reparto_vacio', [])),
                  'cg.csv': st.get('casos_cg', []), 'trim.csv': st.get('trim', []),
                  'campo_compensado.csv': [result.get('campo_compensado', {})],
                  'sensibilidad.csv': sens, 'comprobaciones.csv': result['comprobaciones'],
                  'matriz_alcance.csv': matriz_alcance(closed, result),
                  'estimaciones_aplicadas.csv':[dict(parametro=k,**v) for k,v in result.get('estimaciones_aplicadas',{}).items()]}
    for filename, rows in tables_out.items():
        if rows and any(rows):
            csv_write(out/filename, filas_csv(rows))
        else:
            (out/filename).write_text('estado\nno hay filas en esta ejecución\n', encoding='utf-8-sig')
    d = result['diagrama']
    restrictions = [{'ws_n_m2': x, **{key: values[i] for key, values in d['curvas_tw'].items()},
                     'envolvente_tw': d['envolvente_tw'][i]} for i, x in enumerate(d['ws_n_m2'])]
    csv_write(out/'restricciones.csv', restrictions)
    for name, a in audit.items():
        csv_write(out/('datos_ajuste_'+name+'.csv'), filas_csv(a['datos']))
    snapshot = out/'entradas_utilizadas'
    snapshot.mkdir(exist_ok=True)
    json_write(snapshot/'requisitos.json', closed)
    json_write(snapshot/'requisitos_entrada.json', publico(cfg))
    json_write(snapshot/'fuentes_consultadas.json', publico(sources))
    for path in (root/'datos').iterdir():
        if path.is_file() and path.name != 'requisitos.json':
            shutil.copy2(path, snapshot/path.name)
    # Copia jerárquica para reproducir selectores y tablas históricas editadas.
    shutil.copytree(root/'datos',snapshot/'datos',dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('graficas','graficas_originales','__pycache__'))
    # Materializar elecciones efectivas también si procedían de un JSON externo.
    if result.get('opciones_estimacion_aplicadas'):
        json_write(snapshot/'datos/opciones_estimacion_aplicadas.json',result['opciones_estimacion_aplicadas'])
        snapshot_closed=publico(closed)
        snapshot_closed['estimaciones']={'archivo':'datos/opciones_estimacion_aplicadas.json'}
        json_write(snapshot/'requisitos.json',snapshot_closed)
    paths = []
    for directory in ['ecuaciones', 'motor_calculo', 'datos', 'fuentes_pdf']:
        paths.extend(p for p in (root/directory).rglob('*') if p.is_file()
                     and '__pycache__' not in p.parts and p.suffix.lower() in {'.py', '.csv', '.json', '.pdf', '.md', '.txt'})
    paths.append(root/'main.py')
    paths.append(root/'configurar_estimaciones.py')
    paths.extend((root/'validacion').rglob('*.py'))
    paths.extend((root/'herramientas').glob('*.py'))
    hashes = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    hashes['configuracion_cerrada_snapshot'] = hashlib.sha256((snapshot/'requisitos.json').read_bytes()).hexdigest()
    effective_options=snapshot/'datos/opciones_estimacion_aplicadas.json'
    if effective_options.exists():hashes['opciones_efectivas_snapshot']=hashlib.sha256(effective_options.read_bytes()).hexdigest()
    json_write(out/'manifest_ejecucion.json', {'fecha_utc': datetime.now(timezone.utc).isoformat(), 'sha256': hashes,
               'version_modelo': result.get('version_modelo'), 'convencion': 'SI; fuel inicial/recibido/consumido/final separados; MTOW al soltar frenos',
               'calculo_convergido': True, 'factible_comprobaciones_implementadas': result.get('factible_comprobaciones_implementadas'),
               'validacion_aeronave_completa': 'pendiente; los contrastes documentados tienen alcance limitado'})
    figures = []
    for path in images:
        path = Path(path)
        data = base64.b64encode(path.read_bytes()).decode('ascii')
        figures.append(f'<figure><img src="data:image/png;base64,{data}" alt="{html.escape(path.stem)}"></figure>')
    flag = bool(result.get('factible_comprobaciones_implementadas'))
    checks_html = ''.join('<tr><td>'+html.escape(str(c['comprobacion']))+'</td><td>'+('Satisface' if c['cumple'] else 'NO SATISFACE')+'</td><td>'+html.escape(numero(c['valor']))+'</td><td>'+html.escape(numero(c['limite']))+'</td><td>'+html.escape(c.get('unidad',''))+'</td></tr>' for c in result['comprobaciones'])
    page = '''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Código 4 — Concepto VVIP</title><style>
body{font:16px/1.6 system-ui,sans-serif;margin:0;background:#edf1f4;color:#253746}main{max-width:1120px;margin:auto;background:white;padding:36px 28px}h1{font-size:30px;line-height:1.2}h2{font-size:21px;margin-top:30px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px}.metric{border-bottom:2px solid #476c7b;padding:12px 0}.metric strong{display:block;font-size:24px}.flag{border-left:4px solid #b57b36;padding:10px 18px;background:#fff8ec}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;text-align:left;border-bottom:1px solid #dce3e7}th{background:#e9eff2}img{width:100%;height:auto}figure{margin:35px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.6 ui-monospace,Consolas,monospace} @media print{main{padding:0}figure{break-inside:avoid}body{background:white}}</style><main><h1>Dimensionamiento conceptual VVIP · Código 4</h1>'''
    page += '<p>'+html.escape(str(closed.get('nombre', 'Concepto VVIP')))+'</p>'
    page += '<div class="metrics">'
    metrics = [('MTOW al despegue', result['mtow_kg']), ('Fuel inicial', m.get('combustible_inicial_kg', m['combustible_vuelo_kg'])),
               ('Fuel recibido neto', m.get('combustible_recibido_kg', 0)), ('Fuel consumido', m.get('combustible_consumido_kg')), ('Fuel final', m.get('combustible_final_kg'))]
    for label, value in metrics:
        page += '<div class="metric">'+html.escape(label)+'<strong>'+html.escape(numero(value/1000 if value is not None else None, 1))+' t</strong></div>'
    page += '</div><p class="flag">Cálculo convergido. '+('Todas las comprobaciones implementadas se satisfacen.' if flag else 'Hay comprobaciones implementadas que NO se satisfacen.')+' Modelo conceptual pendiente de validación de aeronave completa y certificación.</p>'
    page += '<h2>Comprobaciones del caso</h2><table><thead><tr><th>Comprobación</th><th>Resultado</th><th>Valor</th><th>Límite</th><th>Unidad</th></tr></thead><tbody>'+checks_html+'</tbody></table>'
    page += ''.join(figures)+'<h2>Informe y evidencia</h2><pre>'+html.escape(report)+'</pre></main></html>'
    (out/'informe.html').write_text(page, encoding='utf-8')
