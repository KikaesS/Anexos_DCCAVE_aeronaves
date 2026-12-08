"""Informe específico: el balance rápido no hereda verificaciones de vuelo."""
from pathlib import Path
import html,json,hashlib,csv
from datetime import datetime,timezone
from .informe5 import publico

def exportar(result,cfg,root,out,sources):
 root,out=Path(root),Path(out);out.mkdir(parents=True,exist_ok=True)
 def save(name,value):
  (out/name).write_text(json.dumps(publico(value),ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
 save('resultados.json',result);save('requisitos_entrada.json',cfg);save('fuentes_consultadas.json',sources)
 save('estimaciones_aplicadas.json',result['estimaciones_aplicadas'])
 save('opciones_estimacion_aplicadas.json',result['opciones_estimacion_aplicadas'])
 stage=result.get('etapa','first_order')
 lines=['CÓDIGO_4_MEJORADO — '+stage.upper(),str(cfg.get('nombre','')),
  ('Balance global conceptual. Sin comprobación de campo, control, tanques, techo o misión integrada.' if stage=='first_order' else 'Initial sizing: polar al CL medio, fases, matching académico y combustible. No certificación.'),
  f"M0 conceptual: {result['m0_kg']:.2f} kg",f"We sin tripulación: {result['We_kg']:.2f} kg",
  f"Combustible: {result['combustible_kg']:.2f} kg",f"Empuje por motor sin instalar: {result['empuje_motor_sin_instalar_n']:.2f} N",
  f"T/W instalado de referencia: {result['tw']:.6f}; W/S: {result['ws_n_m2']:.2f} N/m²",
  'L/D de crucero: '+str(result['ld_crucero']),
  'Reservas: '+result['politica_reservas'],
  'Balance: '+json.dumps(result['comprobaciones_del_balance'],ensure_ascii=False),
  'Desglose de masas: '+json.dumps(result.get('desglose_masas',{}),ensure_ascii=False),
  '',*result['advertencias']]
 (out/'resultados.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
 with (out/'iteraciones.csv').open('w',encoding='utf-8-sig',newline='') as f:
  rows=result['historial_balance'];w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter=';');w.writeheader();w.writerows(rows)
 body='<!doctype html><html lang="es"><meta charset="utf-8"><title>Código4 mejorado · '+stage+'</title><style>body{font:17px system-ui;max-width:1000px;margin:40px auto;padding:20px}pre{white-space:pre-wrap;line-height:1.65}h1{color:#184e70}</style><h1>Dimensionamiento · '+stage+'</h1><pre>'+html.escape('\n'.join(lines))+'</pre></html>'
 (out/'informe.html').write_text(body,encoding='utf-8')
 paths=[root/'main.py']
 for name in ['ecuaciones','motor_calculo','datos','fuentes_pdf']:
  paths.extend(p for p in (root/name).rglob('*') if p.is_file() and p.suffix in ('.py','.json','.csv','.pdf') and '__pycache__' not in p.parts)
 save('manifest_ejecucion.json',{'fecha_utc':datetime.now(timezone.utc).isoformat(),'version_modelo':result['version_modelo'],'etapa':stage,
  'calculo_convergido':True,'valido_solo_primer_orden':stage=='first_order','sha256':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}})
