"""Lanzador de los mismos casos que muestra la ventana de configuración."""
from pathlib import Path
import json,os,subprocess,sys
from configurar_codigo5 import CASES
ROOT=Path(__file__).resolve().parent
def main():
 print('CÓDIGO5.1 — Ejecutar el caso con las opciones guardadas\n')
 last=ROOT/'ultima_configuracion5.json'
 for i,(label,_,_,_) in enumerate(CASES,1):print(f'{i}. {label}')
 if last.exists():print('U. Último caso guardado en la ventana de configuración')
 chosen=input('\nNúmero de caso (o U): ').strip()
 if chosen.lower()=='u' and last.exists():
  row=json.loads(last.read_text(encoding='utf-8-sig'));config=Path(row['config']);output=Path(row['salida'])
 else:
  try:idx=int(chosen)-1
  except ValueError:return 2
  if not 0<=idx<len(CASES):return 2
  _,cfg,_,out=CASES[idx];config=ROOT/cfg;output=ROOT/out
 print('Requisitos: '+str(config)+'\nResultados: '+str(output))
 rc=subprocess.run([sys.executable,'-B',str(ROOT/'main.py'),'--config',str(config),'--salida',str(output),'--sin-sensibilidad'],cwd=ROOT).returncode
 if rc==0 and (output/'informe.html').exists():
  if os.name=='nt':os.startfile(str(output/'informe.html'))
 return rc
if __name__=='__main__':raise SystemExit(main())
