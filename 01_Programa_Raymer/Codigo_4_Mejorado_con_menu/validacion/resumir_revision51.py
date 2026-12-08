"""Informe íntegro de las corridas; conserva errores y el papel de cada dato."""
from pathlib import Path
import json,csv,html,hashlib
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
LABELS={'historico':'Inicial: vacío global Raymer6, sin OEW impuesta','motor_publicado':'Inicial: TSFC específica','vacio_conocido':'Inicial: OEW conocida como entrada','vvip':'VVIP: Raymer6 y dos contactos'}
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,obj):Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def fmt(v,places=2):return 'No disponible' if v is None else f'{v:,.{places}f}'
def main():
 from validar_revision51 import core_hash,jobs
 current=core_hash()
 refs={r['id']:r for r in read(ROOT/'datos/benchmarks51/benchmarks51.json')['aeronaves']}
 rows=[];runs=[]
 for p in sorted((ROOT/'resultados_revision51/final').glob('*/*/resumen_corrida.json')):
  row=read(p)
  if not row.get('codigo_estable_durante_corrida') or row.get('sha256_core')!=current:
   raise RuntimeError('Corrida anterior al código congelado o modificada durante ejecución: '+str(p))
  if hashlib.sha256((ROOT/row['config']).read_bytes()).hexdigest()!=row['sha256_config']:
   raise RuntimeError('La configuración ha cambiado desde la corrida: '+str(p))
  runs.append(row)
  if row['avion'] not in refs:continue
  ref=refs[row['avion']];q={k:v for k,v in row.items() if k!='sha256_core'}
  if row['codigo_salida']==0:
   q.update(mtow_referencia_kg=ref['mtow_kg'],oew_referencia_kg=ref['oew_kg'],rating_motor_referencia_n=ref['empuje_to_por_motor_n'],
    delta_masa_pct=100*(row['mtow_kg']/ref['mtow_kg']-1),delta_empuje_pct=100*(row['empuje_por_motor_n']/ref['empuje_to_por_motor_n']-1),
    oew_es_entrada=row['grupo']=='vacio_conocido',comparacion='condicional: reglas de misión y deck no equiparados')
   q['criterio_exploratorio_10masa_15empuje']=abs(q['delta_masa_pct'])<=10 and abs(q['delta_empuje_pct'])<=15
  rows.append(q)
 expected={(group,id) for group,id,_ in jobs()}
 if {(r['grupo'],r['avion']) for r in runs}!=expected:
  raise RuntimeError('Faltan corridas del conjunto final o hay casos inesperados')
 save(ROOT/'resultados_revision51/final/ejecuciones_finales_codigo_congelado.json',runs)
 out=ROOT/'resultados_revision51/resumen';out.mkdir(parents=True,exist_ok=True)
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with (out/'comparacion_multiavion.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fields,delimiter=';');w.writeheader();w.writerows(rows)
 tests=read(ROOT/'validacion/resultados_codigo5/pruebas/pruebas.json')
 if any(current.get(k)!=v for k,v in tests['sha256'].items() if k in current):
  raise RuntimeError('Las pruebas guardadas no corresponden al código actual')
 excel=read(ROOT/'validacion/resultados_revision51/excel/auditoria_excel.json')
 first=read(ROOT/'validacion/resultados_revision51/first_order/comparativa_first_order.json')
 field=read(ROOT/'validacion/resultados_revision51/campo_fijo/comparativa_campo_fijo51.json')
 base=read(ROOT/'validacion/baseline51/RESUMEN_VALIDACION_CODIGO_5_0.json')
 convergence=read(ROOT/'resultados_revision51/convergencia/comparacion.json')
 reference=next(r['mtow_kg'] for r in rows if r['grupo']=='vacio_conocido' and r['avion']=='b747_8i' and r['codigo_salida']==0)
 for row in convergence:
  if row['codigo_salida']==0:row['delta_masa_vs_control_pct']=100*(row['mtow_kg']/reference-1)
 data={'fecha_utc':datetime.now(timezone.utc).isoformat(),'version':'5.1','validacion_fisica_completa':False,
  'sin_ajuste_coeficientes_Raymer':True,'comparaciones':rows,'corridas':runs,
  'software':{k:v for k,v in tests.items() if k!='sha256'},'excel':excel['resumen'],
  'first_order':first['first_order_cerrado'],'campo_fijo':field['resultados'],'baseline_5_0':base['casos'],
  'convergencia_747_control':convergence,'codigo_congelado_verificado_en_11_corridas':True,
  'limites':['OEW conocida es entrada y no valida pesos. W/S/AR proceden de dimensiones auxiliares.',
   'El anclaje TSFC aporta un punto; la forma del mapa sigue siendo sintética.',
   'Curvas Boeing con typical mission rules: reservas reales no completamente cuantificadas.',
   'Las diferencias se muestran bajo hipótesis, sin afirmar igualdad de condiciones ni certificación.',
   'Un mínimo requerido de empuje conceptual no equivale necesariamente al rating instalado comercial.']}
 save(ROOT/'RESUMEN_REVISION_5_1.json',data)
 save(ROOT/'RESUMEN_VALIDACION_CODIGO_5.json',data)
 figure=out/'comparacion.png'
 import matplotlib;matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 ids=['b737_800','b747_8i','b777_300er','b787_8'];x=list(range(4))
 fig,axes=plt.subplots(1,2,figsize=(13,5),layout='constrained')
 for ax,key,title,limit in zip(axes,['delta_masa_pct','delta_empuje_pct'],['Diferencia de MTOW','Diferencia de empuje por motor'],[10,15]):
  for i,(group,label,color) in enumerate([('historico','Vacío global Raymer6','#3e7399'),('vacio_conocido','OEW conocida como entrada','#ba8545')]):
   values=[next((r.get(key,float('nan')) for r in rows if r['grupo']==group and r['avion']==id),float('nan')) for id in ids]
   ax.bar([v+(-.18 if i==0 else .18) for v in x],values,width=.34,label=label,color=color)
  ax.axhline(0,color='#303b46',lw=.8);ax.axhspan(-limit,limit,color='#51875b',alpha=.10)
  ax.axhline(limit,color='#51875b',ls='--',lw=.7);ax.axhline(-limit,color='#51875b',ls='--',lw=.7)
  ax.set_xticks(x,['737-800','747-8I','777-300ER','787-8']);ax.set_ylabel('% frente a referencia');ax.set_title(title);ax.grid(axis='y',alpha=.15)
 axes[0].legend(fontsize=9,loc='best');fig.suptitle('Contrastes condicionales: la OEW impuesta no es una predicción de masas',fontsize=13)
 fig.savefig(figure,dpi=150);plt.close(fig)
 def table(rs,columns):
  def cell(value):return 'No calculado' if value is None else fmt(value) if isinstance(value,(float,int)) else str(value)
  return '<table><thead><tr>'+''.join('<th>'+html.escape(label)+'</th>' for _,label in columns)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(cell(r.get(k)))+'</td>' for k,_ in columns)+'</tr>' for r in rs)+'</tbody></table>'
 panels=[]
 for group,label in LABELS.items():
  selected=[r for r in rows if r['grupo']==group]
  if selected:
   display=[dict(avion=r['avion'],masa_t=r['mtow_kg']/1000 if 'mtow_kg' in r else None,masa_delta=r.get('delta_masa_pct'),motor_kn=r['empuje_por_motor_n']/1000 if 'empuje_por_motor_n' in r else None,motor_delta=r.get('delta_empuje_pct'),fallos='; '.join(r.get('fallos',[])) or r.get('error','Ninguno de los implementados')) for r in selected]
   panels.append('<section><h2>'+label+'</h2>'+('<p class="note">OEW se impone a partir de la referencia. Comprueba misión y empuje bajo hipótesis; no demuestra que Raymer prediga ese vacío.</p>' if group=='vacio_conocido' else '')+table(display,[('avion','Avión'),('masa_t','MTOW t'),('masa_delta','Δ masa %'),('motor_kn','Motor kN'),('motor_delta','Δ empuje %'),('fallos','Condiciones no satisfechas')])+'</section>')
 for r in runs:
  if r['grupo']=='vvip':
   if r['codigo_salida']==0:
    panels.append('<section><h2>VVIP con dos contactos</h2><p>No existe una aeronave real equivalente para validar este diseño. MTOW: '+fmt(r['mtow_kg']/1000)+' t; OEW: '+fmt(r['oew_kg']/1000)+' t; combustible inicial: '+fmt(r['fuel_inicial_kg']/1000)+' t; recibido: '+fmt(r['fuel_recibido_kg']/1000)+' t. Condiciones no satisfechas: '+html.escape('; '.join(r['fallos']) or 'ninguna de las implementadas')+'.</p></section>')
   else:panels.append('<section><h2>VVIP con dos contactos: no cerrado</h2><p>'+html.escape(r.get('error','Fallo registrado'))+'</p></section>')
 firstrows=[dict(avion=r['avion'],metodo=r['metodo_vacio'],m0_t=r['m0_kg']/1000 if r.get('m0_kg') is not None else None,dm=r.get('delta_m0_pct'),dt=r.get('delta_rating_condicionado_pct'),error=r.get('error','')) for r in first['first_order_cerrado']]
 body='''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Revisión5.1 — sizing Raymer</title><style>body{font:16px system-ui;color:#223242;background:#f4f6f8;margin:0}main{max-width:1320px;margin:auto;padding:32px}h1{font-size:32px}h2{font-size:23px}section,.hero{background:white;padding:24px;border-radius:12px;margin:20px 0}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:10px;border-bottom:1px solid #dfe5eb;vertical-align:top}th{background:#edf3f6}.note{border-left:4px solid #b7833d;padding:12px;background:#fff7e9}a{color:#1c6089}img{width:100%;height:auto}li{margin:8px 0}.small{font-size:13px;color:#596977}@media(max-width:800px){main{padding:12px}section{overflow:auto}}</style><main><div class="hero"><p>RESULTADO_FECHA · Código5.1</p><h1>Discrepancias de masas y empujes: correcciones y contraste</h1><p>Se corrigieron la coherencia de la polar, el dimensionamiento circular por ascenso y dos errores de despegue. Las tablas publicadas de Raymer se conservan sin reajustar sus coeficientes.</p><p class="note"><b>El modelo sigue siendo conceptual.</b> Los resultados de las regresiones solas y los controles con OEW conocida se muestran separados. La convergencia y una coincidencia de MTOW no validan una aeronave completa.</p></div>'''
 body+='<section><h2>Qué cambió</h2><ul><li>CD0, L/Dmáx, k y e proceden de una misma polar inicial; las fuentes6/7 se mantienen separadas.</li><li>El ascenso por energía calcula su duración. La demanda observada sólo es diagnóstico; el mínimo independiente para superar resistencia y cumplir ROC sí dimensiona el motor.</li><li>Se cierran conjuntamente distancia al destino y combustible, manteniendo AAR y reservas.</li><li>El despegue limita CL y sustentación de suelo coherentemente y busca equilibrios tardíos de VEF, siempre con V1&lt;VLOF.</li><li>Primer orden tiene balance e informe propios; TSFC de Raymer, manual y catálogo de motor son opciones explícitas.</li><li>Las semillas geométricas demasiado pequeñas permiten un rescate acotado y trazable; no cambian coeficientes ni crecen motores fijados.</li></ul><p><a href="CAMBIOS_CODIGO_5_1.md">Cambios y fórmulas</a> · <a href="COMO_USAR_CODIGO_5_1.txt">Instrucciones</a> · <a href="datos/benchmarks51/README.md">Datos y fuentes</a></p></section>'
 body+='<section><h2>Comparación de tamaños</h2><p class="note">Las regresiones globales sin ancla todavía no reproducen satisfactoriamente los cuatro aviones. Al cerrar combustible y vacío, pequeños sesgos se amplifican; una ley global previa al layout tampoco valida el peso de un fuselaje/hardware conservado. Para comprobar esa misión se utiliza el control separado con OEW conocida. Para predecir un derivado hacen falta pesos por componentes y auxiliares documentados.</p><p>Bandas: ±10% de masa y ±15% de empuje, criterios exploratorios del estudio. No son tolerancias de fabricante. El ala usa W/S y AR de referencia auxiliar; las condiciones de misión y motor siguen siendo condicionales.</p><img src="resultados_revision51/resumen/comparacion.png" alt="Diferencias condicionales de masa y empuje"></section>'+''.join(panels)
 fieldrows=[dict(avion=r['avion'],ensayo=r['ensayo'],metros=r['modelo_m'],intervalo=str(r['referencia_min_m'])+'–'+str(r['referencia_max_m'])) for r in field['resultados'] if r['pasos']==640 and 'aeo' not in r['ensayo'].lower()]
 werows=[dict(avion=r['avion'],we_t=r['We_sin_crew_estimado_kg']/1000,oew_t=r['OEW_publicado_incluye_crew_kg']/1000,delta=r['diferencia_condicional_We_vs_OEW_pct']) for r in field['We_a_MTOW_TW_oficial_fijo'] if r['edicion']=='edicion_6' and r['metodo']=='fraccion_vacio_refinada']
 body+='<section><h2>Vacío refinado6 evaluado a MTOW publicada</h2><p>Esta comprobación aísla la correlación de pesos del cierre de combustible. T/W procede del rating publicado y una instalación supuesta0.97; W/S, AR y Mmáx son entradas. We excluye crew y OEW la incluye sin cuantificarla, por lo que se muestra una diferencia condicional, no un error exacto de We. Un ajuste cercano aquí puede amplificarse al cerrar el diseño completo.</p>'+table(werows,[('avion','Avión'),('we_t','We estimada t'),('oew_t','OEW publicada t'),('delta','Diferencia condicional %')])+'</section>'
 body+='<section><h2>Campo a masas y motor publicados</h2><p>Comparación con SL/ISA/seco, TO aMTOW y aterrizaje aMLW. Se conservan motor, ala y masas. Configuración de flaps, CLmax, frenos y lapse siguen siendo hipótesis; no hay equivalencia de AFM. En787 la solución deV1 es muy tardía y requiere límitesVR/VMCG/VMU para aceptarse operacionalmente.</p>'+table(fieldrows,[('avion','Avión'),('ensayo','Ensayo'),('metros','Modelo m'),('intervalo','Lectura Boeing m')])+'</section>'
 body+='<section><h2>Primer orden: no confundir precisión aparente con validación</h2><p>Método inicial: balance del capítulo3, Breguet y0.866·L/Dmáx en crucero óptimo supuesto. En estas corridas el ascenso usa la ecuación6.9, según las opciones guardadas; no una fracción fija universal. Se muestran ambas fórmulas globales de vacío. En747 la coincidencia de MTOW básica compensa un vacío demasiado bajo con combustible más alto; no valida ambos cálculos.</p>'+table(firstrows,[('avion','Avión'),('metodo','Vacío6'),('m0_t','M0 conceptual t'),('dm','Δ masa %'),('dt','Δ empuje %'),('error','Error de ejecución')])+'<p>M0 conceptual incluye la fracción histórica de arranque/taxi/despegue. No es automáticamente la misma masa al soltar frenos de ACAP. <a href="validacion/resultados_revision51/primer_orden_sensibilidad/sensibilidad.json">Sensibilidades deterministas y entradas</a>.</p></section>'
 body+='<section><h2>Ascenso con duración calculada</h2><p>Estas figuras usan los estados guardados del ascenso inicial. No aumentan el motor para alcanzar un tiempo impuesto ni constituyen contraste con un perfil de vuelo real.</p>'
 for name in ('747_control','vvip'):
  image='resultados_revision51/resumen/ascenso_energia_'+name+'.png'
  if (ROOT/image).exists():body+='<img src="'+image+'" alt="Ascenso energético '+name+'">'
 body+='</section>'
 convergence_display=[dict(caso=r['caso'],masa_t=r['mtow_kg']/1000 if r.get('mtow_kg') is not None else None,delta=r.get('delta_masa_vs_control_pct'),alcance=r.get('residuo_alcance_m'),error=r.get('error','')) for r in convergence]
 body+='<section><h2>Convergencia del control747</h2><p>Semillas ±20% y pasos de tiempo/altitud reducidos a la mitad, conservando OEW conocida e hipótesis del control. La semilla baja necesitó una recuperación geométrica acotada, registrada en su resultado. Estos ensayos comprueban estabilidad numérica; no validan pesos ni prestaciones.</p>'+table(convergence_display,[('caso','Ensayo'),('masa_t','MTOW t'),('delta','Δ frente al control %'),('alcance','Residual alcance m'),('error','Error')])+'<p><a href="resultados_revision51/convergencia/comparacion.json">Comparación de convergencia</a>. Las11corridas finales y las250pruebas se contrastaron con los hashes del código entregado.</p></section>'
 for rel,label in [('historico/b747_8i','747 con vacío global Raymer6'),('vacio_conocido/b747_8i','747 con OEW conocida'),('vvip/vvip_raymer','VVIP con dos contactos')]:
  body+='<p><a href="resultados_revision51/final/'+rel+'/informe.html">Informe detallado y gráficos: '+label+'</a></p>'
 body+='<section><h2>Verificación y límites que quedan</h2><p>'+str(tests['pruebas'])+' pruebas de software; '+str(tests['fallos'])+' fallos y '+str(tests['errores'])+' errores. Excel: '+str(excel['resumen']['recalculadas'])+' fórmulas recalculadas y8 contrastes de ecuaciones. No se ejecutó recalculación nativa de Microsoft Excel.</p><ul>'+''.join('<li>'+html.escape(s)+'</li>' for s in data['limites'])+'<li>Siguen faltando polar y deck por rating/throttle validados, perfiles y reservas equivalentes, estructura/CG/control y límites de despegueVMCG/VMU/VR. El descenso puede necesitar aerofrenos sin dimensionar.</li></ul><p><a href="validacion/resultados_revision51/campo_fijo/comparativa_campo_fijo51.json">Campo a masas publicadas</a> · <a href="validacion/resultados_revision51/campo_fijo_antes_correccion/comparativa_campo_fijo51.json">Antes de corregir el suelo</a> · <a href="resultados_revision51/resumen/comparacion_multiavion.csv">Tabla completa CSV</a> · <a href="RESUMEN_REVISION_5_1.json">Datos del informe</a></p></section>'
 body+='<p class="small">Los PDF y manifiestos con URL/páginas/SHA256 están en fuentes_pdf. Se registran también los casos fallidos; combustible cargado no equivale a combustible quemado. Este documento no declara certificación ni validación física completa.</p></main></html>'
 body=body.replace('RESULTADO_FECHA',data['fecha_utc'][:10]+' UTC')
 (ROOT/'RESUMEN_REVISION_5_1.html').write_text(body,encoding='utf-8')
 (ROOT/'RESUMEN_VALIDACION_CODIGO_5.html').write_text(body,encoding='utf-8')
 print(json.dumps({'corridas':len(runs),'correctas':sum(r['codigo_salida']==0 for r in runs),'comparaciones':len(rows),'pruebas':tests['pruebas']},ensure_ascii=False))
if __name__=='__main__':main()
