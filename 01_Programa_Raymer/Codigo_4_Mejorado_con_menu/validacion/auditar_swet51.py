"""Áreas mojadas auxiliares a MTOW publicada; sin CFD ni cierre del solver."""
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from motor_calculo.solver import cargar
from ecuaciones.geometria import dimensionar
from ecuaciones.raymer import medir_swet_s_geometria


def main():
    source=ROOT/'datos/benchmarks51/benchmarks51.json'
    refs=json.loads(source.read_text(encoding='utf-8-sig'))['aeronaves']
    out=ROOT/'validacion/resultados_revision51/first_order';out.mkdir(parents=True,exist_ok=True)
    rows=[];details=[]
    for ref in refs:
        key=ref['id'];file=ROOT/f'datos/casos/revision51/{key}.json'
        cfg,_,models,_,_,zones,_=cargar(ROOT,config_path=file)
        point={'ws_n_m2':cfg['seleccion']['ws_objetivo_n_m2'],'tw':cfg['seleccion']['tw_min']}
        geo=dimensionar(ref['mtow_kg'],point,cfg,zones,models['longitud'])
        answer=medir_swet_s_geometria(geo)
        row={'avion':key,'MTOW_publicada_kg':ref['mtow_kg'],
            'S_layout_m2':geo['ala']['superficie_m2'],'b_layout_m':geo['ala']['envergadura_m'],
            'L_layout_m':geo['fuselaje']['longitud_m'],'D_layout_m':geo['fuselaje']['diametro_equivalente_m'],
            'SH_layout_m2':geo['empenajes']['horizontal_m2'],'SV_layout_m2':geo['empenajes']['vertical_m2'],
            'TW_historico_instalado':point['tw'],'Swet_total_m2':answer['superficie_mojada_total_m2'],
            'Swet_S_geometria':answer['valor'],'marcador_747_fig3_6':6.3,
            'cambio_razon_vs_marcador_pct':100*(answer['valor']/6.3-1),
            **{'Swet_'+part+'_m2':area for part,area in answer['superficies_mojadas_m2'].items()},
            'nota':'Áreas auxiliares: ala/colas con factores, cuerpo equivalente y nacelas cilíndricas escaladas con el empuje histórico. No CAD/CFD ni Swet publicada.'}
        rows.append(row)
        details.append({'avion':key,'sha256_caso':hashlib.sha256(file.read_bytes()).hexdigest(),
            'configuracion_analisis':cfg.get('analisis',{}),'punto_dimensionado':point,
            'medicion':answer,'geometria':geo})
    report={'validacion_fisica':False,'sin_calibracion':True,
        'sha256_benchmarks':hashlib.sha256(source.read_bytes()).hexdigest(),
        'alcance':'Geometría generada a MTOW publicada y W/S/AR/L/colas/empúje seleccionados del caso; sin solver, Cf, FF ni Q.',
        'restricciones':['S, AR y L introducidas no son predicciones independientes.',
            'Las colas y nacelas incluyen hipótesis auxiliares; las áreas mojadas no son mediciones reales.',
            'El marcador747 6.3 es sólo un comparador de origen explícito, no una constante general validada.'],
        'tabla':rows,'detalles':details}
    (out/'swet_geometria_MTOW.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    with (out/'swet_geometria_MTOW.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,list(rows[0]),delimiter=';');writer.writeheader();writer.writerows(rows)
    print(json.dumps(rows,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
