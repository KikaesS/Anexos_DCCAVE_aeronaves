"""Gráficos del ascenso libre desde estados guardados, sin repetir la misión."""
from pathlib import Path
import csv,json
ROOT=Path(__file__).resolve().parents[1]

def main():
 import matplotlib;matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 out=ROOT/'resultados_revision51/resumen';out.mkdir(exist_ok=True)
 for rel,name in [('vacio_conocido/b747_8i','747_control'),('vvip/vvip_raymer','vvip')]:
  directory=ROOT/'resultados_revision51/final'/rel
  run=json.loads((directory/'resumen_corrida.json').read_text(encoding='utf-8-sig'))
  if run['codigo_salida']!=0:continue
  with (directory/'trayectoria.csv').open(encoding='utf-8-sig',newline='') as f:
   rows=[r for r in csv.DictReader(f,delimiter=';') if r.get('metodo_trayectoria')=='energia_disponible']
  if not rows:continue
  first=rows[0]['segmento'];rows=[r for r in rows if r['segmento']==first]
  h=[float(r['h'])/1000 for r in rows];t=[float(r['tiempo_local_s'])/60 for r in rows]
  fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
  axes[0,0].plot(t,h);axes[0,0].set(xlabel='Tiempo local [min]',ylabel='Altitud [km]',title='Tiempo calculado para la subida inicial')
  axes[0,1].plot([float(r['mach']) for r in rows],h);axes[0,1].set(xlabel='Mach',ylabel='Altitud [km]',title='Programa de velocidad supuesto')
  axes[1,0].plot(h,[float(r['dhdt_m_s']) for r in rows]);axes[1,0].set(xlabel='Altitud [km]',ylabel='Velocidad vertical [m/s]',title='Exceso de potencia y aceleración incluidos')
  axes[1,1].plot(h,[float(r['empuje_requerido_n'])/1000 for r in rows],label='Empuje utilizado')
  axes[1,1].plot(h,[float(r['resistencia_n'])/1000 for r in rows],label='Resistencia')
  axes[1,1].set(xlabel='Altitud [km]',ylabel='Fuerza total [kN]',title='Fuerzas bajo el rating configurado');axes[1,1].legend()
  for ax in axes.flat:ax.grid(alpha=.2)
  fig.suptitle(('747 con OEW conocida' if name=='747_control' else 'VVIP con dos contactos')+' · ascenso energético inicial\nHipótesis de polar, velocidad y mapa de motor; sin contraste con un perfil AFM',fontsize=13)
  for suffix in ('.png','.svg'):fig.savefig(out/('ascenso_energia_'+name+suffix),dpi=145)
  plt.close(fig)
  print(json.dumps({'caso':rel,'duracion_min':max(t),'altitud_final_km':h[-1],'estados':len(rows)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
