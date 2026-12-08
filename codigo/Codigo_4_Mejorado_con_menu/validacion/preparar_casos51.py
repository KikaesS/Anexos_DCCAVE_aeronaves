"""Prepara contrastes condicionales sin ajustar coeficientes a las aeronaves.

W/S y AR se reconstruyen de las dimensiones de referencia para aislar pesos,
misión y motor. Por ello el área/envergadura resultantes NO validan una
predicción independiente del ala. S y perfil de vuelo son hipótesis declaradas.
"""
from pathlib import Path
from copy import deepcopy
import csv,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
G=9.80665

def preparar():
 data=json.loads((ROOT/'datos/benchmarks51/benchmarks51.json').read_text(encoding='utf-8-sig'))
 base=json.loads((ROOT/'datos/casos/codigo5/747_raymer6.json').read_text(encoding='utf-8-sig'))
 directory=ROOT/'datos/casos/revision51';directory.mkdir(parents=True,exist_ok=True)
 opts=json.loads((ROOT/'datos/casos/codigo5/opciones_747_raymer6.json').read_text(encoding='utf-8-sig'))
 opts['estrategia_aerodinamica']='raymer_first_order'
 opts['nota']='Polar inicial coherente, We refinada6.1, sin coeficientes ajustados a los benchmarks. Swet/S6.3 se transfiere como hipótesis; no tabla general de transportes.'
 opts['parametros']['masas.fraccion_vacio'].update(modo='historico',correlacion='fraccion_vacio_refinada')
 opts['parametros']['seleccion.tw_min'].update(modo='historico',correlacion='tw_referencia')
 # No quedan campos manuales del747 imponiendo ala/fuselaje a otras familias.
 for key in ['aerodinamica.ar','geometria.taper','geometria.espesor_relativo','geometria.flecha_cuarto_cuerda_deg','geometria.longitud_fuselaje_m','seleccion.ws_objetivo_n_m2']:
  opts['parametros'][key]['modo']='modelo_actual'
 opts['parametros']['propulsion.tsfc_crucero_h_inv'].update(modo='historico',correlacion='tsfc_crucero')
 (directory/'opciones_inicial6.json').write_text(json.dumps(opts,indent=2,ensure_ascii=False),encoding='utf-8')
 result=[]
 for a in data['aeronaves']:
  c=deepcopy(base);id=a['id'];s=a['superficie_auxiliar_m2'];ws=a['mtow_kg']*G/s
  mach=a.get('mach_crucero') or a['mach_auxiliar_ensayo'];length=a['longitud_m']
  mach_publicado=mach
  if id=='b747_8i':mach=.85
  c.update(nombre=a['variante']+' — sizing inicial5.1 condicional',version_modelo='5.1')
  c['nota']='Contraste sin ajuste a esta aeronave. W/S, AR, longitud y condiciones de misión son entradas; no se validan como resultados independientes. Reservas, Swet/S, polar de flaps y mapa sintético son hipótesis.'
  if mach!=mach_publicado:c['nota']+=f' Mach de ensayo {mach}; la curva Boeing usa {mach_publicado}. Se declara esta diferencia para permanecer dentro del mapa sintético; no se extrapola el motor.'
  c['masas'].update(tripulantes=0,crew_incluido_oew_referencia_kg=0.,payload_kg=a['payload_range']['payload_kg_aprox'],metodo_oew='raymer_historico')
  c['masas']['nota_crew']='No se inventa crew de fabricante. We Raymer sincrew se contrasta contra OEW publicada incluyendo personal: incertidumbre de convención explícita.'
  c['mision'].update(mach_crucero=mach,alcance_nmi=a['payload_range']['alcance_nmi'],alcance_transporte_objetivo_nmi=a['payload_range']['alcance_nmi'],perfil_ascenso='energia_disponible',fraccion_empuje_ascenso=.94,paso_altitud_energia_m=100.,taxi_previo_kg=0.,reserva_final_kg=0.,archivo_segmentos=f'datos/casos/revision51/{id}_mision.csv')
  c['aerodinamica'].update(ar=a['envergadura_m']**2/s)
  c['propulsion'].update(numero_motores=a['motores'],modo_empuje='dimensionado',motor_referencia=a['motor'])
  mct={'b737_800':115210.,'b777_300er':489300.,'b787_8':273600.,'b747_8i':260200.}[id]
  c['propulsion']['factor_max_continuo']=mct/a['empuje_to_por_motor_n']
  c['aeropuerto'].update(pista_to_m=sum(a['pista_to']['intervalo_m'])/2,pista_landing_m=sum(a['pista_landing']['intervalo_m'])/2,beta_landing_diseno=a['mlw_kg']/a['mtow_kg'])
  c['geometria'].update(envergadura_max_m=a['envergadura_m'],diametro_m=a['diametro_m'],brazo_horizontal_m=.38*length,brazo_vertical_m=.354*length,nariz_m=.105*length,cono_cola_m=.1574*length,archivo_zonas_cabina=f'datos/casos/revision51/{id}_zonas.csv')
  c['geometria'].pop('superficie_horizontal_m2',None);c['geometria'].pop('superficie_vertical_m2',None)
  c['geometria']['flecha_cuarto_cuerda_deg']={'b737_800':25.,'b777_300er':31.64,'b787_8':32.2,'b747_8i':37.5}[id]
  # Volumen central supuesto, no calibrado para obtener combustible correcto.
  c['combustible']['tanque_central_util_m3']=80.*s/554.
  c['seleccion'].update(ws_objetivo_n_m2=ws,ws_min_n_m2=.8*ws,ws_max_n_m2=1.2*ws,paso_ws_n_m2=.1*ws,tw_min=.25)
  c['solver'].update(semilla_mtow_kg=a['mtow_kg'],semilla_tw=.32,estrategia='candidato_objetivo',max_iteraciones_por_candidato=120)
  c['control'].update(activo=False,redimensionar_colas=False)
  c['oei_ruta'].update(activo=False,exigir_mantener_crucero=False)
  c['estimaciones']={'archivo':'datos/casos/revision51/opciones_inicial6.json','opciones':{'entradas':{'mach_max':.82 if id=='b737_800' else .90,'kvs':1.0,'altitud_referencia_motor_m':11000.}}}
  c['referencias_comparacion']={'mtow_kg':a['mtow_kg'],'oew_kg':a['oew_kg'],'superficie_alar_m2':s,'envergadura_m':a['envergadura_m'],'longitud_m':length,'empuje_motor_sin_instalar_n':a['empuje_to_por_motor_n'],'capacidad_combustible_kg':a['combustible_util_kg']}
  c['referencias_archivo']='datos/benchmarks51/benchmarks51.json'
  c['analisis']={'modo':'dimensionar','etapa':'initial_sizing'}
  c['primer_orden']={'metodo_vacio':'basico','modelo_ascenso':'jet_inicial','reservas':'explicitas'}
  c['limites_aeronave']={'mtow_kg':a['mtow_kg'],'mlw_kg':a['mlw_kg'],'mzfw_kg':a['mzfw_kg'],'capacidad_combustible_kg':a['combustible_util_kg'],'empuje_motor_sin_instalar_n':a['empuje_to_por_motor_n']}
  (directory/f'{id}.json').write_text(json.dumps(c,indent=2,ensure_ascii=False),encoding='utf-8')
  (directory/f'{id}_zonas.csv').write_text('zona;longitud_m;procedencia\nCabina agregada de ensayo;'+str(length-c['geometria']['nariz_m']-c['geometria']['cono_cola_m'])+';Longitud de referencia, sin validar distribución\n',encoding='utf-8')
  # Mismo procedimiento para las cuatro aeronaves; altura inicial común FL320
  # y escalones sucesivos FL340/360/380. Es hipótesis, no perfil Boeing.
  profile=[['Despegue','fraccion','mision',.997,'','','','',''],['Ascenso energético','ascenso','mision','',0,.35,1500,9753.6,mach]]
  for i,h in enumerate([9753.6,10363.2,10972.8,11582.4]):
   if i:profile.append([f'Escalón{i}','step_climb','mision','',h-609.6,mach,240,h,mach])
   profile.append([f'Crucero{i+1}','crucero','mision',.25,h,mach,'',h,mach])
  profile.extend([['Descenso','descenso','mision','',11582.4,mach,2100,0,.25],['Ascenso alternativo','ascenso','reserva','',0,.25,600,1500,.4],['Alternativo','alternativo','reserva','',1500,.4,'',1500,.4],['Espera','espera','reserva','',1500,.4,'',1500,.4],['Descenso alternativo','descenso','reserva','',1500,.4,600,0,.25]])
  with (directory/f'{id}_mision.csv').open('w',encoding='utf-8',newline='') as f:
   w=csv.writer(f,delimiter=';');w.writerow(['nombre','tipo','grupo','valor','altitud_m','mach','duracion_s','altitud_fin_m','mach_fin']);w.writerows(profile)
  result.append(str((directory/f'{id}.json').relative_to(ROOT)))
 return result
if __name__=='__main__':print(json.dumps(preparar(),indent=2))
