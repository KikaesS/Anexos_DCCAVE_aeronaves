"""Ensayos reproducibles de desarrollo; no ajusta coeficientes a resultados reales."""
from pathlib import Path
import json,sys,time,argparse
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from motor_calculo.solver import cargar,resolver

def caso_747():
 c=json.loads((ROOT/'datos/casos/codigo5/747_raymer6.json').read_text(encoding='utf-8-sig'))
 c['version_modelo']='5.1'
 c['nombre']='747-8I — revisión5.1, sizing inicial condicional'
 c['estimaciones']['opciones']={'estrategia_aerodinamica':'raymer_first_order','parametros':{
  'masas.fraccion_vacio':{'modo':'historico','correlacion':'fraccion_vacio_refinada'},
  'seleccion.tw_min':{'modo':'historico','correlacion':'tw_referencia'}}}
 c['mision'].update(perfil_ascenso='energia_disponible',fraccion_empuje_ascenso=.94)
 c['solver'].update(semilla_tw=.30,estrategia='candidato_objetivo')
 # Dimensiones de cola conocidas sólo aproximadas; control no se usa para
 # calibrar el cierre de masas ni motor, y sus avisos se conservan.
 return c

def main():
 p=argparse.ArgumentParser();p.add_argument('--guardar',action='store_true');p.add_argument('--prescrito',action='store_true');a=p.parse_args()
 c=caso_747()
 if a.prescrito:c['mision']['perfil_ascenso']='prescrito'
 out=ROOT/'resultados_revision51/ensayo747';out.mkdir(parents=True,exist_ok=True)
 (out/'entrada.json').write_text(json.dumps(c,indent=2,ensure_ascii=False),encoding='utf-8')
 args=cargar(ROOT,configuracion=c);start=time.time()
 try:
  r=resolver(args[0],args[1],args[2],args[4],args[5],args[6],ROOT,progress=lambda s:print(s,flush=True))
  if a.guardar:(out/'resultado.json').write_text(json.dumps(r,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
  print(json.dumps({'masa':r['mtow_kg'],'oew':r['masas']['oew_vvip_kg'] if 'masas' in r else None,
    'punto':r['punto_diseno'],'fuel':r['mision']['combustible_vuelo_kg'],
    'fallos':[q for q in r['comprobaciones'] if not q['cumple']], 'segundos':time.time()-start},indent=2,ensure_ascii=False))
 except Exception as exc:
  import traceback;traceback.print_exc();return 1
 return 0
if __name__=='__main__':raise SystemExit(main())
