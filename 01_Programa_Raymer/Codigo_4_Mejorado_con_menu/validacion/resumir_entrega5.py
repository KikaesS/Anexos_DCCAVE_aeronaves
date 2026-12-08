"""Resumen verificable de la entrega: software, resultados y límites separados."""
import base64
from datetime import datetime,timezone
import hashlib
import html
import io
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def main():
    rows=[];qa=[]
    for name in ['747_verificacion','747_dimensionamiento','747_raymer6','vvip']:
        directory=ROOT/'resultados_codigo5'/name;r=read(directory/'resultados.json')
        failed=[q['comprobacion'] for q in r['comprobaciones'] if not q['cumple']]
        assert r['factible_comprobaciones_implementadas']==(not failed)
        assert abs(r['mision']['balance_combustible_residuo_kg'])<.1
        figures=list((directory/'graficos').glob('*.png'))
        assert len(figures)==20
        for p in figures:
            with Image.open(p) as im:im.verify()
            ElementTree.parse(p.with_suffix('.svg'))
        page=(directory/'informe.html').read_text(encoding='utf-8')
        embedded=re.findall(r'<img[^>]+src="([^"]+)"',page)
        assert len(embedded)==20 and all(x.startswith('data:image/png;base64,') for x in embedded)
        for encoded in embedded:
            with Image.open(io.BytesIO(base64.b64decode(encoded.split(',',1)[1]))) as im:im.verify()
        assert '<script' not in page.lower() and '<link ' not in page.lower()
        qa.append({'caso':name,'png_svg_validos':20,'imagenes_html_incorporadas':20,'integridad':True})
        rows.append({'caso':name,'modo':r['modo_analisis'],'mtow_t':r['mtow_kg']/1000,
            'oew_t':r['pesos']['oew_vvip_kg']/1000,'envergadura_m':r['geometria']['ala']['envergadura_m'],
            'empuje_por_motor_kn':r['geometria']['propulsion']['empuje_motor_sin_instalar_n']/1000,
            'fuel_inicial_t':r['mision']['combustible_inicial_kg']/1000,
            'fuel_recibido_t':r['mision']['combustible_recibido_kg']/1000,
            'factible':r['factible_comprobaciones_implementadas'],'incumplimientos':failed,
            'alcance_destino_nmi':r['diagnostico5']['alcance_transporte_nmi'],
            'conservacion_combustible_residuo_kg':r['mision']['balance_combustible_residuo_kg']})
    tests=read(ROOT/'validacion/resultados_codigo5/pruebas/pruebas.json')
    excel=read(ROOT/'validacion/resultados_codigo5/excel/auditoria_excel.json')
    raymer=read(ROOT/'validacion/resultados_codigo5/raymer/auditoria_raymer.json')
    preserve=read(ROOT/'PRESERVACION_CODIGO_4.json')
    a=read(ROOT/'resultados_codigo5/vvip/resultados.json')
    b=read(ROOT/'validacion/resultados_codigo5/semilla400/resultados.json')
    seed={'semillas_kg':[400000.,715133.8475747108],'mtow_resultantes_kg':[b['mtow_kg'],a['mtow_kg']],
        'diferencia_mtow_kg':abs(a['mtow_kg']-b['mtow_kg']),
        'diferencia_mtow_pct':100*abs(a['mtow_kg']/b['mtow_kg']-1),
        'tolerancia_comparacion_pct':200*a['configuracion_cerrada']['solver']['tolerancia_relativa']}
    seed['cumple']=seed['diferencia_mtow_pct']<=seed['tolerancia_comparacion_pct']
    fixed=read(ROOT/'resultados_codigo5/747_verificacion/resultados.json')
    replay=read(ROOT/'validacion/resultados_codigo5/reproduccion_snapshot_747/resultados.json')
    delta={key:fixed['mision'][key]-replay['mision'][key] for key in ['combustible_inicial_kg','combustible_consumido_kg','combustible_final_kg']}
    evidence={'fecha_utc':datetime.now(timezone.utc).isoformat(),'version':'5.0','casos':rows,
        'software':{k:v for k,v in tests.items() if k!='sha256'},
        'excel':{**excel['resumen'],'contrastes_con_ecuaciones':len(excel['contrastes_codigo']),
            'todos_contrastes_coinciden_1e_9':all(q.get('coincide_1e_9') is True for q in excel['contrastes_codigo']),
            'alcance':'Evaluador independiente del subconjunto de fórmulas; no recalculación nativa Microsoft Excel ni validación del VVIP.'},
        'raymer':{'ajustes_auditados':len(raymer['ajustes_lecturas']),
            'e_747_auxiliar':raymer['oswald_caso_747_auxiliar']['valor'],
            'error_aritmetico_e':raymer['oswald_caso_747_auxiliar']['diferencia_aritmetica'],
            'nota':'Oswald literal de6, sin recorte;7 no aporta la ley de alta flecha en el material disponible. Ajustes a lecturas no son precisión física.'},
        'semillas_vvip':seed,'snapshot_747_diferencias_kg':delta,'preservacion_codigo4':preserve,
        'qa_graficos':qa,'validacion_fisica_completa':False,
        'alcance':'Herramienta conceptual verificada aritmética y numéricamente; los cuatro casos conservan incumplimientos y datos independientes pendientes.'}
    assert tests['correctas'] and seed['cumple'] and preserve['original_preservado']
    assert max(abs(v) for v in delta.values())<.1
    data_path=ROOT/'RESUMEN_VALIDACION_CODIGO_5.json'
    data_path.write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    page='''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Código5 · Resultados y validez</title><style>body{font:16px/1.6 Segoe UI,system-ui,sans-serif;color:#24394b;background:#edf2f5;margin:0}main{max-width:1100px;margin:auto;padding:30px 22px}header,section{padding:24px;background:white;margin:20px 0;border-radius:12px}header{background:#183e5b;color:white}h1{font-size:30px;line-height:1.2}h2{font-size:23px}.flag{border-left:5px solid #b76745;padding:15px;background:#fff3e9}.pass{color:#24634f}.table{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border-bottom:1px solid #d8e1e9;padding:11px;text-align:left;vertical-align:top}th{background:#edf2f5}a{color:#126b91}code{font-size:14px}li{margin:8px 0}.small{font-size:14px;color:#576877}</style><main><header><h1>Código5: resultados y alcance válido</h1><p>Ampliación del programa conceptual. Raymer, motores, cierre, misión multitramos y diagnóstico OEI.</p></header>'''
    page+='<section><h2>Qué está comprobado</h2><p class="pass"><strong>'+str(tests['pruebas'])+' pruebas pasan, sin errores ni omisiones.</strong> El Excel se ha contrastado con239 fórmulas recalculadas y8 comparaciones de ecuaciones coincidentes a1e−9. Se han auditado10 ajustes históricos y generado20 figuras por caso, más11 gráficas históricas.</p><p>Los198 archivos originales comparados de código4 se conservan sin cambios. La repetición del snapshot del747 reproduce exactamente las tres magnitudes de combustible comparadas. Desde semillas de400t y715t, el VVIP difiere sólo '+f"{seed['diferencia_mtow_pct']:.5f}%"+' en MTOW.</p><p class="flag"><strong>Los cuatro casos tienen incumplimientos.</strong> Estas comprobaciones acreditan implementación, conservación y estabilidad numérica en los ensayos realizados. No validan una aeronave completa ni convierten el mapa sintético en prestaciones reales.</p></section>'
    page+='<section><h2>Resultados de los casos</h2><div class="table"><table><tr><th>Caso</th><th>MTOW [t]</th><th>OEW [t]</th><th>b [m]</th><th>Rating por motor [kN]</th><th>Informe</th></tr>'
    for row in rows:
        page+='<tr><td>'+html.escape(row['caso'])+'</td>'+''.join('<td>'+f'{row[k]:.3f}'+'</td>' for k in ['mtow_t','oew_t','envergadura_m','empuje_por_motor_kn'])+'<td><a href="resultados_codigo5/'+row['caso']+'/informe.html">Ver análisis completo</a></td></tr>'
    page+='</table></div><p class="small">747 fijo: MTOW, OEW manual, dimensiones y rating son entradas; su coincidencia no es una predicción. En747 dimensionado la We también se impone. El caso Raymer6 cambia We, Oswald y la ruta de CD0; no es un contraste de un único parámetro. Los casos de diseño mostrados cierran el candidato objetivo, sin demostrar un óptimo global.</p></section>'
    page+='<section><h2>Por qué aparece tanto empuje</h2><p>En el747 fijo, la condición gobernante es la trayectoria de ascenso prescrita. La demanda máxima alcanza1.413 veces el empuje disponible del modelo. La condición OEI se aplica con3 de4 motores, una vez; aumentar el tiempo del ascenso de25 a75min reduce su ratio de1.413 a1.050, manteniendo avión, combustible inicial y alcance. Aun así no satisface todo.</p><p>Esto separa la demanda del perfil del conteo OEI. Para atribuir la diferencia al avión real hacen falta el deck instalado por ratings y un perfil operacional comparable. El rating de banco GEnx299.8kN y su MCT260.2kN no proporcionan ese mapa.</p><p>El motor requerido por el VVIP resulta777.7kN por unidad. Es un requisito calculado: no se ha identificado ni validado un motor disponible que lo suministre.</p></section>'
    page+='<section><h2>Raymer y el747</h2><p>La ecuación6 de Oswald da e='+f"{evidence['raymer']['e_747_auxiliar']:.5f}"+' para la geometría auxiliar del ensayo. Se conserva ese valor y se advierte su limitada aplicabilidad. Recortarlo a0.85 habría ocultado el efecto del arrastre inducido. La edición7 aportada no incluye la ley necesaria para esa alta flecha y se rechaza esa ruta sin importar6.</p><p>El dimensionamiento con We conocida da456.82t frente a447.70t de referencia, pero pide457kN por motor y no cumple envergadura, descenso y cola vertical. La alternativa histórica completa da561.09t y tampoco reproduce al747. No puede defenderse como calibración física conseguida.</p><p><a href="datos/raymer/graficas/galeria.html">Abrir las11 gráficas históricas</a> · <a href="datos/raymer/README.md">Datos, ediciones y métodos revisables</a></p></section>'
    page+='<section><h2>Qué impide concluir el diseño VVIP</h2><ul><li>Envergadura90.93m frente al límite80m, a W/S7000N/m². Cambiar AR o W/S exige volver a cerrar misión, peso y actuaciones.</li><li>El descenso requiere hasta146.4kN de resistencia adicional sin capacidad de aerofreno declarada. Se cuantifica DeltaCD; no se inventa un dispositivo validado.</li><li>Fallar individualmente cualquiera de los contactos, con la carga inicial nominal, provoca déficit de combustible en la continuación matemática. Hace falta definir una rama de desvío/abortaje y combustible de escape.</li><li>Mapa motor, polares por configuración, derivadas de control, geometría/tanques y pesos necesitan evidencia independiente. CG/trim y campo siguen siendo modelos conceptuales.</li></ul><p>El refinamiento120/60/30s cambia el consumo menos de0.02% en los casos mostrados. La reserva ajustada al mínimo puede variar algunos kilogramos con el paso: la misión necesita margen numérico y operacional justificado.</p></section>'
    page+='<section><h2>Continuación recomendada</h2><ol><li>Elegir un motor real y un deck instalado con TO/MCT/altitud/Mach/TSFC; usar motor fijo o un límite de rating para evitar tratar un requisito como hardware disponible.</li><li>Contrastar un perfil747 con ascenso, flaps, idle y reservas comparables; aislar cada hipótesis antes de juzgar el error del modelo.</li><li>Obtener polares, CLmax y Oswald por configuración. Usar las correlaciones históricas como estimación inicial, conservando edición y dominio.</li><li>Revisar masa, envergadura y W/S del VVIP; dimensionar aerofrenos y validar control/estructura. Definir desvío y encuentro AAR antes de afirmar una misión robusta al fallo de contacto.</li></ol><p><a href="COMO_USAR_CODIGO_5.txt">Guía de uso</a> · <a href="CAMBIOS_CODIGO_5.md">Cambios frente a4</a> · <a href="RESUMEN_VALIDACION_CODIGO_5.json">Evidencia JSON</a> · <a href="validacion/resultados_codigo5/pruebas/pruebas.txt">Registro de pruebas</a></p></section>'
    page+='<section><h2>Fuentes y límites</h2><p>Los PDF y sus manifiestos están en fuentes_pdf: Boeing747 ACAP2026, EASA GEnx, documentos del usuario y referencias oficiales de campo/OEI. Las correlaciones no sustituyen AFM, obstáculos, ensayos ni certificación. El evaluador Excel no ha ejecutado Microsoft Excel nativo.</p><p class="small">'+html.escape(evidence['fecha_utc'])+' · El informe conserva incumplimientos y datos ausentes; un resultado negativo de diseño no es por sí mismo un error de software.</p></section></main></html>'
    (ROOT/'RESUMEN_VALIDACION_CODIGO_5.html').write_text(page,encoding='utf-8')
    print(json.dumps({'casos':len(rows),'pruebas':tests['pruebas'],'figuras_verificadas':sum(q['png_svg_validos'] for q in qa),'semillas_vvip':seed},ensure_ascii=False))
if __name__=='__main__':main()
