"""Recalcula los cuatro ejemplos PDF con el programa principal, sin calibrar.

Ejecutar con el mismo Python científico del programa. Cada caso conserva
entradas, balance, informe y figuras en una carpeta independiente.
"""
from pathlib import Path
import argparse
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
CASOS=('pdf2_raymer_v4_first_order','pdf2_raymer_v4_first_order_refinado',
       'pdf2_raymer_v4_initial','pdf1_v4b_motor_fijo')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--salida',type=Path,default=ROOT/'validacion_sizing_pdf_20261020')
    args=parser.parse_args();out=args.salida.resolve();out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for name in CASOS:
        folder=out/name
        command=[sys.executable,'-X','utf8',str(ROOT/'main.py'),'--config',str(ROOT/'datos/casos_pdf_sizing'/f'{name}.json'),
            '--salida',str(folder),'--sin-sensibilidad']
        run=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        folder.mkdir(exist_ok=True)
        (folder/'registro_verificacion.txt').write_text(run.stdout+'\n'+run.stderr,encoding='utf-8')
        if run.returncode:raise RuntimeError(name+': ejecución fallida, ver registro')
        r=json.loads((folder/'resultados.json').read_text(encoding='utf-8'))
        row={key:r.get(key) for key in ('etapa','m0_kg','We_kg','OEW_modelo_kg','combustible_kg','S_m2','b_m','tw',
            'empuje_motor_sin_instalar_n','ld_crucero','cd0_base_limpia','comprobaciones_del_balance','factible_comprobaciones_implementadas')}
        row.update(caso=name,informe=name+'/informe_mejorado.html')
        matching=r.get('matching',{})
        row['puntos_matching']={key:({k:p[k] for k in ('ws_kg_m2','tw','S_m2','empuje_total_neto_n')} if p else None) for key,p in matching.get('puntos',{}).items()}
        row['punto_diseno_aplicado']=r.get('punto_diseno_aplicado')
        row['comprobaciones_preliminares']=r.get('comprobaciones_preliminares',[])
        rows.append(row);print(name+': '+str(round(r['m0_kg'],3))+' kg',flush=True)
    (out/'RESUMEN.json').write_text(json.dumps({'casos':rows,'alcance':'Verificación analítica y reproducción documental; no validación experimental ni certificación.'},ensure_ascii=False,indent=2),encoding='utf-8')
    import html
    body='<h1>Verificación del dimensionamiento preliminar</h1><p>Los cuatro casos ejecutan main.py. Se conservan entradas, resultados, gráficas y balances. No se ajustan coeficientes para obtener una masa prefijada.</p><table><tr><th>Caso</th><th>M0 [t]</th><th>Combustible [t]</th><th>S [m²]</th><th>b [m]</th><th>Balance</th><th>Comprobaciones físicas implementadas</th></tr>'
    for r in rows:
        body+='<tr><td><a href="'+r['informe']+'">'+html.escape(r['caso'])+'</a></td>'+''.join('<td>'+str(round(r[k]/1000 if k in ('m0_kg','combustible_kg') else r[k],3))+'</td>' for k in ('m0_kg','combustible_kg','S_m2','b_m'))+'<td>'+str(r['comprobaciones_del_balance']['balance_cumple'])+'</td><td>'+{True:'Satisfechas',False:'NO satisfechas',None:'No determinadas'}.get(r['factible_comprobaciones_implementadas'],'No determinadas')+'</td></tr>'
        failures=[c['nombre'] for c in r['comprobaciones_preliminares'] if not c['cumple']]
        if failures:body+='<tr><td colspan="7">'+html.escape(r['caso']+': revisar '+', '.join(failures))+'.</td></tr>'
    body+='</table><p>Primer orden ideal y sizing con polar al CL real usan hipótesis diferentes. Los 79,8 t redondeados del apunte no constituyen una referencia experimental. El PDF1 no fija una misión completa: se ha usado la del PDF2 como ejemplo declarado.</p><p><a href="../documentacion/REVISION_SIZING_PDF.md">Cambios y cobertura</a> · <a href="../documentacion/GUIA_ENTRADAS_FUNCIONES.md">Entradas del resto de funciones</a> · <a href="RESUMEN.json">Datos completos del resumen</a></p>'
    (out/'RESUMEN.html').write_text('<!doctype html><html lang="es"><meta charset="utf-8"><title>Verificación sizing PDF</title><style>body{font:17px/1.6 system-ui;max-width:1100px;margin:40px auto;padding:20px;color:#193d47}table{border-collapse:collapse;width:100%}th,td{padding:12px;border-bottom:1px solid #cbd8d7;text-align:left}a{color:#176b57}</style>'+body+'</html>',encoding='utf-8')
    return 0


if __name__=='__main__':raise SystemExit(main())
