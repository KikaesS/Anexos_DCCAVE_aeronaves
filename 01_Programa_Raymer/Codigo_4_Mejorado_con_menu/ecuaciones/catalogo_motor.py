"""Anclaje opcional de TSFC a un punto publicado, sin inventar un deck.

La forma h/M del CSV sigue siendo una hipótesis. No sustituye una variante
ausente por un vecino ni convierte empuje estático en TSFC de crucero.
"""
from pathlib import Path
import csv,math
from .propulsion import MapaMotor

def aplicar_catalogo_motor(cfg,root):
 p=cfg['propulsion'];mode=p.get('fuente_tsfc','selectores')
 if mode=='selectores':return
 if mode!='catalogo_motor':raise ValueError('fuente_tsfc debe ser selectores o catalogo_motor')
 if not p.get('aceptar_forma_mapa_sintetico',False):
  raise ValueError('Un punto TSFC no define un mapa: declare aceptar_forma_mapa_sintetico=true para trasladar explícitamente la forma del CSV')
 path=Path(root)/p.get('archivo_catalogo_tsfc','datos/benchmarks51/tsfc_motor_nasa2020.csv')
 name=p.get('motor_tsfc')
 with path.open(encoding='utf-8-sig',newline='') as f:
  rows=[r for r in csv.DictReader(f,delimiter=';') if r['motor_solicitado']==name and r['tipo_fila']=='exacto_publicado']
 if len(rows)!=1:raise ValueError('TSFC exacta de motor ausente o ambigua: '+str(name)+'. No se sustituye automáticamente por otra variante.')
 row=rows[0];value=float(row['c_peso_h_1']);h=float(row['altitud_crucero_m']);mach=float(row['mach_crucero'])
 if not all(math.isfinite(v) for v in (value,h,mach)) or value<=0:raise ValueError('Punto TSFC inválido')
 model=MapaMotor(Path(root)/p.get('archivo_mapa_motor','datos/mapa_motor.csv'),1.)
 rating=p.get('rating_referencia_tsfc','max_continuo') if model.tiene_ratings else 'takeoff'
 base=model.evaluar(h,mach,rating=rating)[1]
 previous=cfg.setdefault('estimaciones_resueltas',{}).get('propulsion.tsfc_crucero_h_inv')
 p['factor_tsfc']=value/base
 trace={'valor':value,'unidad':'1/h (consumo en peso / empuje)','metodo':'anclaje_monopunto_catalogo_motor',
  'edicion':None,'motor':name,'fuente':row,'altitud_referencia_motor_m':h,'mach_referencia_motor':mach,
  'factor_mapa':p['factor_tsfc'],'tsfc_base_referencia_h_inv':base,'rating_referencia':rating,
  'selector_sustituido':previous,
  'advertencias':['Punto TSFC publicado en compilación NASA; no es un deck de fabricante.',
    'La dependencia de altitud, Mach y rating fuera del punto procede del mapa configurado; no queda validada por este anclaje.',
    'No hay dependencia de throttle, sangrados, envejecimiento o instalación verificada.']}
 cfg['_tsfc_catalogo']=trace
 cfg['estimaciones_resueltas']['propulsion.tsfc_crucero_h_inv']=trace

