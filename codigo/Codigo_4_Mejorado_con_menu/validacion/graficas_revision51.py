"""Renderiza resultados ya calculados; no vuelve a dimensionar ni inventa casos."""
from pathlib import Path
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from motor_calculo.solver import cargar
from motor_calculo.graficos5 import generar5
from motor_calculo.informe5 import exportar5
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--casos',default='historico/b747_8i,vacio_conocido/b747_8i,vvip/vvip_raymer');args=parser.parse_args()
 sources=[]
 for name in ['manifest_fuentes.json','manifest_raymer.json','manifest_reproduccion_747.json','manifest_revision51.json','manifest_benchmarks51.json']:
  path=ROOT/'fuentes_pdf'/name
  if path.exists():
   value=json.loads(path.read_text(encoding='utf-8-sig'));sources+=value if isinstance(value,list) else value.get('fuentes',[])
 for rel in args.casos.split(','):
  out=ROOT/'resultados_revision51/final'/rel;rp=out/'resultados.json'
  if not rp.exists():continue
  run=json.loads((out/'resumen_corrida.json').read_text(encoding='utf-8-sig'))
  if run['codigo_salida']!=0:continue
  r=json.loads(rp.read_text(encoding='utf-8-sig'))
  cfg,tables,models,audit,*_=cargar(ROOT,ROOT/run['config'])
  paths=generar5(r,r['configuracion_cerrada'],audit,models,[],tables,out/'graficos')
  exportar5(r,cfg,tables,audit,[],ROOT,out,paths,sources)
  print(json.dumps({'caso':rel,'graficas':len(paths)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
