"""Ejecutar análisis reproducibles del Codigo4 desde su propia carpeta."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from motor_calculo.solver import cargar,resolver
from motor_calculo.integrado import sensibilidad_integrada
from motor_calculo.informe import json_write,csv_write
from motor_calculo.informe4 import exportar
from validacion.auditar_excel import auditar,guardar_csv
from validacion.validar_regresion import analizar
from validacion.analizar_reabastecimiento import analizar_resultado,guardar
from ecuaciones.propulsion import MapaMotor

# USO: lea COMO_USAR_CODIGO_4.txt antes de editar los datos.
# Las rutas de datos se resuelven desde la carpeta de este programa.
ROOT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sin-sensibilidad',action='store_true')
    parser.add_argument('--sin-graficos',action='store_true')
    parser.add_argument('--reutilizar-nominal',action='store_true',help='Reutiliza resultado cuyo código/datos se verifican con el manifiesto')
    args=parser.parse_args();out=ROOT/'validacion/resultados';out.mkdir(exist_ok=True,parents=True)
    cfg,tables,models,audit,segments,zones,allocation=cargar(ROOT)
    # Este análisis reescribe resultados/ y validacion/resultados/. Conserve
    # antes las ejecuciones que quiera comparar en otras carpetas.
    nominal=ROOT/'resultados/resultados.json'
    reused=False
    # Incluso cambiar comentarios/ayudas cambia los hashes: si no coinciden,
    # se recalcula el nominal. No modifique manifiestos para forzar su uso.
    if args.reutilizar_nominal and nominal.exists() and (nominal.parent/'manifest_ejecucion.json').exists():
        import hashlib
        manifest=json.loads((nominal.parent/'manifest_ejecucion.json').read_text(encoding='utf-8'))
        tracked={name:digest for name,digest in manifest['sha256'].items() if name.startswith(('ecuaciones/','ecuaciones\\','motor_calculo/','motor_calculo\\','datos/','datos\\')) or name=='main.py'}
        reused=bool(tracked) and all((ROOT/name).is_file() and hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest for name,digest in tracked.items())
    if reused:
        print('Reutilizando nominal: hashes de código y datos coinciden.',flush=True)
        r=json.loads(nominal.read_text(encoding='utf-8'))
    else:
        r=resolver(cfg,tables,models,segments,zones,allocation,ROOT,progress=lambda s:print(s,flush=True))
    # El Excel sirve como contraste; no importa requisitos automáticamente.
    excel=auditar(ROOT/'datos_origen/A-C_Preliminary_Sizing.xlsx')
    json_write(out/'auditoria_excel.json',excel)
    guardar_csv(out/'formulas_excel.csv',excel['formulas']);guardar_csv(out/'contrastes_excel_codigo.csv',excel['contrastes_codigo'])
    regression=analizar(ROOT,r)
    json_write(out/'validacion_regresion.json',regression)
    guardar_csv(out/'leave_one_family_out.csv',regression['validacion_cruzada'])
    guardar_csv(out/'benchmarks_independientes.csv',regression['benchmarks'])
    guardar_csv(out/'escala_vvip.csv',regression['escala_vvip'])
    cases=analizar_resultado(r,r['configuracion_cerrada'],segments,MapaMotor(ROOT/'datos/mapa_motor.csv',cfg['propulsion']['factor_tsfc']),progress=lambda s:print('Reabastecimiento: '+s,flush=True))
    guardar(cases,out/'reabastecimiento')
    seed=deepcopy(cfg);seed['solver'].update(semilla_mtow_kg=r['mtow_kg'],semilla_ws_n_m2=r['punto_diseno']['ws_n_m2'],semilla_tw=r['punto_diseno']['tw'])
    sens=[] if args.sin_sensibilidad else sensibilidad_integrada(seed,tables,models,segments,zones,allocation,ROOT,progress=lambda s:print(s,flush=True),base_result=r,
        checkpoint=lambda rows:json_write(out/'sensibilidad_integrada.json',rows))
    json_write(out/'sensibilidad_integrada.json',sens);csv_write(out/'sensibilidad_integrada.csv',sens)
    images=[]
    if not args.sin_graficos:
        from motor_calculo.graficos4 import generar
        images=generar(r,r['configuracion_cerrada'],audit,models,sens,tables,ROOT/'resultados/graficos')
    sources=json.loads((ROOT/'fuentes_pdf/manifest_fuentes.json').read_text(encoding='utf-8'))
    exportar(r,cfg,tables,audit,sens,ROOT,ROOT/'resultados',images,sources)
    json_write(ROOT/'resultados/estado_ejecucion.json',{'estado':'completado','convergido':True,'factible_comprobaciones_implementadas':r['factible_comprobaciones_implementadas'],'version_modelo':'4.0','graficos':len(images)})
    with (out/'pruebas_automaticas.txt').open('w',encoding='utf-8') as f:
        tests=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','tests','-v'],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
    summary={'pruebas_exit_code':tests.returncode,'excel':excel['resumen'],
        'contrastes_excel_correctos':sum(x.get('coincide_1e_9') is True for x in excel['contrastes_codigo']),
        'reabastecimiento_casos':len(cases['casos']),'reabastecimiento_nominal_cumple':cases['nominal_repetido_cumple'],
        'sensibilidad_casos':len(sens),'sensibilidad_factibles':sum(x.get('factible',False) for x in sens),
        'mtow_kg':r['mtow_kg'],'nominal_checks':r['factible_comprobaciones_implementadas'],
        'nota':'Pruebas de consistencia y comparaciones acotadas; no validación completa ni certificación de aeronave.'}
    json_write(out/'resumen_analisis.json',summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    return 0 if tests.returncode==0 and cases['nominal_repetido_cumple'] else 2


if __name__=='__main__': raise SystemExit(main())
