"""Compara semilla y discretización; conserva hipótesis del caso747 de control."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import subprocess,sys,json
ROOT=Path(__file__).resolve().parents[1]
def main():
 source=ROOT/'datos/casos/revision51/b747_8i_vacio_conocido.json'
 base=json.loads(source.read_text(encoding='utf-8-sig'))
 out=ROOT/'resultados_revision51/convergencia';out.mkdir(parents=True,exist_ok=True)
 cases=[]
 for name,factor,dt,dh in [('semilla_080',.8,60,100),('semilla_120',1.2,60,100),('paso_mitad',1.,30,50)]:
  c=json.loads(json.dumps(base));c['solver']['semilla_mtow_kg']*=factor
  c['mision'].update(paso_integracion_s=dt,paso_altitud_energia_m=dh)
  p=out/(name+'.json');p.write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf-8');cases.append((name,p))
 def run(item):
  name,c=item;dest=out/name;dest.mkdir(exist_ok=True)
  p=subprocess.run([sys.executable,'-B','-u','-X','utf8',str(ROOT/'main.py'),'--config',str(c),'--salida',str(dest),'--sin-graficos','--sin-sensibilidad'],cwd=ROOT,text=True,encoding='utf-8',errors='replace',capture_output=True)
  (dest/'ejecucion.log').write_text(p.stdout+'\n'+p.stderr,encoding='utf-8')
  row={'caso':name,'codigo_salida':p.returncode}
  if p.returncode==0:
   r=json.loads((dest/'resultados.json').read_text(encoding='utf-8-sig'));row.update(mtow_kg=r['mtow_kg'],fuel_kg=r['mision']['combustible_vuelo_kg'],tw=r['punto_diseno']['tw'],residuo_alcance_m=r['mision']['residuo_alcance_destino_m'])
  else:row['error']=(p.stderr or p.stdout)[-1500:]
  print(json.dumps(row,ensure_ascii=False),flush=True);return row
 with ThreadPoolExecutor(max_workers=2) as pool:rows=[f.result() for f in as_completed([pool.submit(run,x) for x in cases])]
 (out/'comparacion.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding='utf-8')
 return int(any(r['codigo_salida'] for r in rows))
if __name__=='__main__':raise SystemExit(main())
