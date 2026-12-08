"""Perturbaciones deterministas de primer orden, sin calibración ni solver.

Los porcentajes elegidos son escenarios, no desviaciones estadísticas ni IC.
Conserva las entradas originales y la procedencia efectiva de cada corrida.
"""
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from motor_calculo.solver import cargar
from ecuaciones.first_order import first_order

OUT=ROOT/'validacion/resultados_revision51/primer_orden_sensibilidad'


def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    files={};rows=[];runs=[];controls=[]
    def preserve(path):
        path=Path(path).resolve()
        try:relative=path.relative_to(ROOT)
        except ValueError:relative=Path('externos')/path.name
        key=relative.as_posix()
        if key not in files:
            content=path.read_bytes();target=OUT/'entradas'/relative
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
            files[key]={'ruta_original':str(path),'copia':str(target.relative_to(OUT)),
                'sha256':hashlib.sha256(content).hexdigest(),'bytes':len(content)}
        return key
    for file in [ROOT/'datos/benchmarks51/benchmarks51.json',ROOT/'datos/benchmarks51/tsfc_motor_nasa2020.csv',
        ROOT/'ecuaciones/first_order.py',ROOT/'ecuaciones/raymer.py',ROOT/'ecuaciones/catalogo_motor.py',
        ROOT/'ecuaciones/propulsion.py',ROOT/'motor_calculo/solver.py']:
        preserve(file)
    # Coeficientes y registros quedan preservados, incluso las filas que no
    # se consumen; las dependencias efectivas se distinguen en cada resultado.
    for file in (ROOT/'datos/raymer').rglob('*'):
        if file.is_file() and file.suffix in ('.csv','.json') and 'auditoria' not in str(file):preserve(file)
    refs=json.loads((ROOT/'datos/benchmarks51/benchmarks51.json').read_text(encoding='utf-8-sig'))
    reference={x['id']:x for x in refs['aeronaves']}

    def load(file):
        preserve(file)
        c,_,_,_,segs,_,_=cargar(ROOT,config_path=file,etapa='first_order')
        for section,key in [('estimaciones','archivo'),('mision','archivo_segmentos'),
            ('geometria','archivo_zonas_cabina'),('masas','archivo_reparto_vacio'),
            ('masas','archivo_payload'),('masas','archivo_inventario_vvip'),('propulsion','archivo_mapa_motor')]:
            if c.get(section,{}).get(key):preserve(ROOT/c[section][key])
        return c,segs

    def run(key,label,cfg,segs,source,base=None,options=None,perturbation=None):
        saved=deepcopy(cfg)
        answer=first_order(ROOT,cfg,segs,options)
        if cfg!=saved:raise AssertionError('El cálculo modificó la entrada')
        expected=answer['We_kg']+answer['crew_kg']+answer['deltas_vacio_kg']+answer['payload_kg']+answer['combustible_kg']
        error=expected-answer['m0_kg']
        tol=answer['comprobaciones_del_balance']['tolerancia_kg']
        if abs(error)>tol or answer['payload_kg']!=cfg['masas']['payload_kg'] or answer['m0_kg']<=answer['payload_kg']:
            raise AssertionError('Balance independiente de masa/payload incumplido')
        inferred=answer['estimaciones_aplicadas']['aerodinamica.e']['dependencias']
        we=answer['estimaciones_aplicadas'].get('masas.fraccion_vacio',answer['estimaciones_aplicadas'].get('masas.vacio_sin_crew_kg'))
        row={'avion':key,'escenario':label,'archivo_configuracion':source,
            'sha256_configuracion':files[source]['sha256'],
            'm0_kg':answer['m0_kg'],'delta_m0_pct_vs_base':0. if base is None else 100*(answer['m0_kg']/base['m0_kg']-1),
            'MTOW_publicada_kg':reference[key]['mtow_kg'],
            'delta_m0_pct_vs_publicada':100*(answer['m0_kg']/reference[key]['mtow_kg']-1),
            'We_kg':answer['We_kg'],'crew_kg':answer['crew_kg'],'deltas_vacio_kg':answer['deltas_vacio_kg'],
            'payload_kg':answer['payload_kg'],'combustible_kg':answer['combustible_kg'],
            'suma_masas_kg':expected,'residuo_independiente_kg':error,'tolerancia_balance_kg':tol,
            'balance_payload_comprobado':True,'tsfc_crucero_evaluado_h_inv':answer['tsfc_crucero_h_inv'],
            'tsfc_espera_h_inv':answer['estimaciones_aplicadas']['tsfc_espera']['valor'],
            'swet_s':inferred['aerodinamica.swet_s']['valor'],'ld_max':answer['ld_max'],
            'factor_tecnologia_oew':cfg['masas'].get('factor_tecnologia_oew',1.),
            'metodo_vacio_solicitado':(options or {}).get('metodo_vacio',cfg.get('primer_orden',{}).get('metodo_vacio','selector')),
            'metodo_vacio_efectivo':we.get('id',we['metodo']),
            'empuje_motor_sin_instalar_n':answer['empuje_motor_sin_instalar_n'],
            'fuente_tsfc_metodo':answer['estimaciones_aplicadas']['tsfc_crucero']['metodo'],
            'reserva_politica':answer['politica_reservas']}
        payload={'resumen':row,'perturbacion':perturbation or {'tipo':'ninguna'},
            'entrada_en_memoria':{k:deepcopy(v) for k,v in cfg.items() if k!='_raymer_catalogo'},
            'opciones_argumento':options,'resultado':answer}
        dump(OUT/'corridas'/f'{key}_{label}.json',payload)
        rows.append(row);runs.append(str((OUT/'corridas'/f'{key}_{label}.json').relative_to(OUT)))
        return answer

    for key in ('b737_800','b777_300er','b787_8','b747_8i'):
        file=ROOT/f'datos/casos/revision51/{key}.json';cfg,segs=load(file);source=preserve(file)
        if cfg.get('primer_orden',{}).get('metodo_vacio')!='basico':
            raise ValueError('El caso no contiene primer_orden.metodo_vacio=basico después de variantes51: '+key)
        base=run(key,'base_basico6',cfg,segs,source)
        if base['estimaciones_aplicadas']['masas.fraccion_vacio']['id']!='fraccion_vacio_basica':
            raise AssertionError('La base no usa realmente básica6')
        run(key,'control_selector',cfg,segs,source,base,{'metodo_vacio':'selector'},
            {'tipo':'control de política; respeta selector global existente, no sensibilidad básica'})
        for factor in (.9,1.1):
            # Perturbación conjunta del consumo crucero/espera; no modifica
            # el empuje ni simula una nueva familia de motor.
            wait=base['estimaciones_aplicadas']['tsfc_espera']['valor']
            run(key,'tsfc_'+str(factor).replace('.','p'),cfg,segs,source,base,
                {'tsfc_crucero_h_inv':base['tsfc_crucero_h_inv']*factor,'tsfc_espera_h_inv':wait*factor},
                {'tipo':'TSFC crucero y espera por el mismo factor, demás entradas fijas','factor':factor,
                    'fuente_base_crucero':base['estimaciones_aplicadas']['tsfc_crucero'],
                    'fuente_base_espera':base['estimaciones_aplicadas']['tsfc_espera']})
            c=deepcopy(cfg);wet=base['estimaciones_aplicadas']['aerodinamica.e']['dependencias']['aerodinamica.swet_s']['valor']
            c['_opciones_estimacion']['origen_swet_s']='seleccion'
            c['_opciones_estimacion']['parametros']['aerodinamica.swet_s']={'modo':'manual','valor':wet*factor}
            run(key,'swet_'+str(factor).replace('.','p'),c,segs,source,base,None,
                {'tipo':'Swet/S manual; Cfe y KLD fijos; polar coherente recalculada','factor':factor,
                    'fuente_base':base['estimaciones_aplicadas']['aerodinamica.e']['dependencias']['aerodinamica.swet_s']})
        for factor in (.95,1.05):
            c=deepcopy(cfg);c['masas']['factor_tecnologia_oew']=cfg['masas'].get('factor_tecnologia_oew',1.)*factor
            run(key,'we_'+str(factor).replace('.','p'),c,segs,source,base,None,
                {'tipo':'Multiplicador de We calculado, no delta constante de OEW; demás entradas fijas','factor':factor})
        if key in ('b737_800','b777_300er'):
            nasa_file=ROOT/f'datos/casos/revision51/{key}_motor_publicado.json'
            nasa,segs_n=load(nasa_file)
            run(key,'motor_nasa_publicado',nasa,segs_n,preserve(nasa_file),base,None,
                {'tipo':'Comparación de fuentes, no selección/calibración por resultado favorable',
                    'ancla_fuente':nasa.get('_tsfc_catalogo'),
                    'nota':'El ancla publicada es M.80/10668m. El valor consumido a h/M de cálculo usa forma de mapa sintético explícita.'})

    aar_file=ROOT/'datos/casos/revision51/vvip_raymer_inicial.json'
    aar,segments=load(aar_file)
    try:first_order(ROOT,aar,segments)
    except ValueError as exc:
        controls.append({'id':'rechazo_AAR','archivo':preserve(aar_file),'rechazado':True,
            'error':str(exc),'AAR_presente':any(s.get('tipo')=='reabastecimiento' for s in segments)})
    else:raise AssertionError('First-order aceptó misión AAR indebidamente')
    dump(OUT/'sensibilidad.json',{'modelo':'5.1_first_order','determinista':True,'intervalo_confianza':False,
        'validacion_fisica':False,'sin_ajuste_coeficientes':True,
        'hipotesis':['Variaciones independientes respecto de base básica6 exacta después de variantes51.',
            'TSFC varía crucero y espera juntos; Swet/S y factorWe se varían por separado.',
            'Los porcentajes son escenarios, no distribución de incertidumbre ni IC.',
            'Control selector puede usar otra correlación global y no se mezcla con las seis perturbaciones.',
            'Contraste OEW/MTOW está condicionado por payload, reservas, definiciones y geometría de entrada.',
            'NASA publica una compilación de puntos de motores, no un deck ni campaña certificada por fila.'],
        'tabla':rows,'controles':controls,'corridas':runs,'archivos_preservados':files})
    with (OUT/'sensibilidad.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,list(rows[0]),delimiter=';');writer.writeheader();writer.writerows(rows)
    summary={}
    for key in reference:
        selected=[r for r in rows if r['avion']==key]
        if selected:summary[key]={r['escenario']:{'m0_t':r['m0_kg']/1000,'delta_vs_base_pct':r['delta_m0_pct_vs_base'],
            'tsfc_h_inv':r['tsfc_crucero_evaluado_h_inv']} for r in selected}
    print(json.dumps({'resumen':summary,'controles':controls,'corridas':len(rows)},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
