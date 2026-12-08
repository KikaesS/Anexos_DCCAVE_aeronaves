"""Crea caso adicional VVIP; preserva los requisitos y opciones existentes."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
def crear():
 c=json.loads((ROOT/'datos/casos/codigo5/vvip.json').read_text(encoding='utf-8-sig'))
 c.update(nombre='VVIP — Raymer6 inicial5.1, dos contactos',version_modelo='5.1')
 c['analisis']={'modo':'dimensionar','etapa':'initial_sizing'}
 c['mision'].update(perfil_ascenso='energia_disponible',fraccion_empuje_ascenso=.94,paso_altitud_energia_m=100.)
 c['estimaciones']={'archivo':'datos/casos/revision51/opciones_inicial6.json','opciones':{'parametros':{
  'seleccion.tw_min':{'modo':'historico','correlacion':'tw_referencia'},
  'geometria.longitud_fuselaje_m':{'modo':'modelo_actual'},
  'aerodinamica.ar':{'modo':'modelo_actual'}}}}
 c['nota']='Caso adicional5.1: We refinada previa a layout, polar inicial coherente, ascensos por potencia disponible. Conserva misión VVIP y AAR. No acredita estructura de colas ni disponibilidad del cisterna; revisar todas las comprobaciones.'
 c['solver'].update(estrategia='candidato_objetivo',semilla_tw=.35,max_iteraciones_por_candidato=120)
 p=ROOT/'datos/casos/revision51/vvip_raymer_inicial.json';p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf-8');return p
if __name__=='__main__':print(crear())
