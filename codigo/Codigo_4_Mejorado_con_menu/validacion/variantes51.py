"""Contrastes de datos: Raymer literal, motor específico y vacío conocido.

La variante con vacío conocido comprueba misión/empuje. Su OEW es una entrada
y nunca cuenta como validación independiente de la correlación de masas.
"""
from copy import deepcopy
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
def crear():
 out=[]
 for id in ('b737_800','b777_300er','b787_8','b747_8i'):
  p=ROOT/'datos/casos/revision51'/f'{id}.json'
  base=json.loads(p.read_text(encoding='utf-8-sig'))
  base['primer_orden']['metodo_vacio']='basico'
  p.write_text(json.dumps(base,indent=2,ensure_ascii=False),encoding='utf-8')
  for mode in ['motor_publicado','vacio_conocido']:
   if mode=='motor_publicado' and id not in ('b737_800','b777_300er'):continue
   c=deepcopy(base);c['nombre']+=' · '+mode
   if id in ('b737_800','b777_300er'):
    c['propulsion'].update(fuente_tsfc='catalogo_motor',motor_tsfc='CFM56-7B26' if id=='b737_800' else 'GE90-115B',aceptar_forma_mapa_sintetico=True)
   if mode=='vacio_conocido':
    c['primer_orden']['metodo_vacio']='selector'
    c['estimaciones']['opciones']={'parametros':{'masas.fraccion_vacio':{'modo':'modelo_actual'},'masas.vacio_sin_crew_kg':{'modo':'manual','valor':c['referencias_comparacion']['oew_kg']}}}
    c['nota']+=' OEW conocida impuesta: este caso valida misión y motor de forma condicional, no predice el peso vacío.'
   q=p.with_name(f'{id}_{mode}.json');q.write_text(json.dumps(c,indent=2,ensure_ascii=False),encoding='utf-8');out.append(str(q.relative_to(ROOT)))
 return out
if __name__=='__main__':print(json.dumps(crear(),indent=2))
