"""Prueba los archivos y perfiles a través de main.py, igual que los lanzadores."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json,os,subprocess,sys,hashlib

ROOT=Path(__file__).resolve().parents[1]


def main():
    dest=ROOT/'resultados_validacion/carga_cli';dest.mkdir(exist_ok=True,parents=True)
    common=['--sin-graficos','--sin-sensibilidad']
    cases=[('entradas_mixtas',['--requisitos','datos/ejemplos/requisitos_mision.json','--parametros','datos/ejemplos/parametros_mixtos.json',
        '--guardar-configuracion',str(dest/'snapshot.json'),'--md2','ambos'],0),
        ('manual',['--perfil-estimacion','manual'],0),
        ('historico6',['--config','datos/casos_zara/primer_orden.json','--perfil-estimacion','historico_6'],0),
        ('componentes',['--perfil-estimacion','componentes'],0),
        ('historico7_incompleto',['--config','datos/casos_zara/primer_orden.json','--perfil-estimacion','historico_7'],2),
        ('historico7_completado',['--config','datos/casos_zara/primer_orden.json','--perfil-estimacion','historico_7',
            '--parametros','datos/ejemplos/parametros_edicion7_completada.json'],0),
        ('md2_contacto_finito',['--requisitos','datos/ejemplos/md2_contacto_finito.json','--md2','polar'],0)]
    paths=[*list((ROOT/'datos/ejemplos').glob('*.json')),*list((ROOT/'datos/casos_zara').glob('*.json')),
        ROOT/'datos/referencia/A-C_Preliminary_Sizing.xlsx']
    def hashes():return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    before=hashes()
    def run(case):
        name,args,expected=case;folder=dest/name
        command=[sys.executable,str(ROOT/'main.py'),*args,*common,'--salida',str(folder)]
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',MPLCONFIGDIR=str(ROOT/'tmp_pruebas/matplotlib'))
        p=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=180)
        (dest/(name+'.log')).write_bytes(p.stdout+p.stderr)
        state=json.loads((folder/'estado_ejecucion.json').read_text(encoding='utf-8'))
        report={'caso':name,'argumentos':args,'salida':p.returncode,'salida_esperada':expected,
            'cumple':p.returncode==expected,'estado':state}
        if expected==0 and p.returncode==0:
            answer=json.loads((folder/'resultados.json').read_text(encoding='utf-8'))
            report['m0_kg']=answer.get('m0_kg',answer.get('mtow_kg'))
            report['balance_cumple']=answer.get('comprobaciones_del_balance',{}).get('balance_cumple')
        return report
    with ThreadPoolExecutor(max_workers=3) as pool:reports=list(pool.map(run,cases))
    snapshot=dest/'snapshot.json'
    if snapshot.exists():reports.append(run(('snapshot_recargado',['--config',str(snapshot)],0)))
    ref=next(r for r in reports if r['caso']=='entradas_mixtas')
    for row in reports:
        if row['caso'] in ('manual','snapshot_recargado'):
            row['mismo_resultado_entradas']=abs(row.get('m0_kg',0)-ref.get('m0_kg',1))<.001
            row['cumple']=row['cumple'] and row['mismo_resultado_entradas']
    unchanged=before==hashes()
    result={'cumple':all(r['cumple'] for r in reports) and unchanged,'entradas_intactas':unchanged,
        'casos':reports,'nota':'La salida0 significa cálculo terminado; consulte checks físicos y datos pendientes de cada modelo.'}
    (dest/'VALIDACION_CARGA.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['cumple'] else 1


if __name__=='__main__':raise SystemExit(main())
