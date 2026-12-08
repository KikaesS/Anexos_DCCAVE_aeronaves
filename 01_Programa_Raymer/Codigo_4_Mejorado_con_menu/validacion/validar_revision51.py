"""Ejecuta casos completos con el programa principal y conserva todos los fallos.

Requiere preparar_casos51, variantes51 y preparar_vvip51. No reajusta datos.
Los resultados con vacío conocido son controles de misión, no predicción de We.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import subprocess,sys,json,argparse,hashlib,time
ROOT=Path(__file__).resolve().parents[1]
IDS=['b737_800','b777_300er','b787_8','b747_8i']
def core_hash():
 paths=[ROOT/'main.py']
 for directory in ('ecuaciones','motor_calculo'):
  paths.extend((ROOT/directory).glob('*.py'))
 return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
def jobs():
 for id in IDS:yield 'historico',id,f'{id}.json'
 for id in IDS[:2]:yield 'motor_publicado',id,f'{id}_motor_publicado.json'
 for id in IDS:yield 'vacio_conocido',id,f'{id}_vacio_conocido.json'
 yield 'vvip','vvip_raymer','vvip_raymer_inicial.json'
def main():
 p=argparse.ArgumentParser();p.add_argument('--grupos',default='historico,motor_publicado,vacio_conocido,vvip');p.add_argument('--procesos',type=int,default=2);a=p.parse_args()
 dest=ROOT/'resultados_revision51/final';dest.mkdir(parents=True,exist_ok=True)
 selected=[j for j in jobs() if j[0] in a.grupos.split(',')]
 def run(job):
  group,id,file=job;config=ROOT/'datos/casos/revision51'/file;out=dest/group/id;out.mkdir(parents=True,exist_ok=True)
  before=core_hash();start=time.time();r=subprocess.run([sys.executable,'-B','-u','-X','utf8',str(ROOT/'main.py'),'--config',str(config),'--salida',str(out),'--sin-graficos','--sin-sensibilidad'],cwd=ROOT,text=True,encoding='utf-8',errors='replace',capture_output=True)
  (out/'ejecucion.log').write_text(r.stdout+'\n'+r.stderr,encoding='utf-8')
  row={'grupo':group,'avion':id,'codigo_salida':r.returncode,'duracion_s':time.time()-start,'config':str(config.relative_to(ROOT)),'sha256_config':hashlib.sha256(config.read_bytes()).hexdigest(),'codigo_estable_durante_corrida':before==core_hash(),'sha256_core':before}
  if r.returncode==0:
   data=json.loads((out/'resultados.json').read_text(encoding='utf-8-sig'))
   row.update(mtow_kg=data['mtow_kg'],oew_kg=data['pesos']['oew_vvip_kg'],empuje_por_motor_n=data['geometria']['propulsion']['empuje_motor_sin_instalar_n'],fuel_inicial_kg=data['mision']['combustible_vuelo_kg'],fuel_recibido_kg=data['mision']['combustible_recibido_kg'],gobernante=data['punto_diseno']['restriccion_gobernante'],fallos=[v['comprobacion'] for v in data['comprobaciones'] if not v['cumple']],residuo_balance_kg=data['mision']['balance_combustible_residuo_kg'],residuo_alcance_m=data['mision'].get('residuo_alcance_destino_m'))
  else:row['error']=(r.stderr or r.stdout)[-1800:]
  (out/'resumen_corrida.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
  print(json.dumps({k:v for k,v in row.items() if k!='sha256_core'},ensure_ascii=False),flush=True);return row
 with ThreadPoolExecutor(max_workers=max(1,min(4,a.procesos))) as pool:
  rows=[future.result() for future in as_completed([pool.submit(run,j) for j in selected])]
 (dest/('ejecuciones_'+a.grupos.replace(',','_')+'.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 return 1 if any(r['codigo_salida'] for r in rows) else 0
if __name__=='__main__':raise SystemExit(main())
