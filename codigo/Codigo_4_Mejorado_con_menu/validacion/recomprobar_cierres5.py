"""Reevaluación final de cierres calculados previamente por main.py.

No realiza otra búsqueda ni redimensiona colas. Recalcula misión, pesos,
restricciones y controles en el mismo estado cerrado; exige que las magnitudes
numéricas coincidan antes de conservar los escenarios ya calculados.
"""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from motor_calculo.solver import cargar
from motor_calculo.integrado5 import _finalizar,mapa_del_caso
from motor_calculo.graficos5 import generar5
from motor_calculo.informe5 import exportar5
from motor_calculo.informe import json_write

def main():
    sources=[]
    for name in ('manifest_fuentes.json','manifest_raymer.json','manifest_reproduccion_747.json','manifest_oei_ruta5.json','manifest_propulsion_codigo5.json'):
        obj=json.loads((ROOT/'fuentes_pdf'/name).read_text(encoding='utf-8-sig'))
        sources+=obj if isinstance(obj,list) else obj.get('fuentes',[])
    rows=[]
    for name in ['747_verificacion','747_dimensionamiento','747_raymer6','vvip']:
        out=ROOT/'resultados_codigo5'/name
        raw=(out/'resultados.json').read_bytes();old=json.loads(raw.decode('utf-8-sig'))
        cfg,tables,models,audit,profile,zones,allocation=cargar(ROOT,configuracion=old['configuracion_cerrada'])
        mode=old['modo_analisis'];point=old['punto_diseno']
        fuel=old['mision']['combustible_inicial_kg'] if mode=='verificar_aeronave' else None
        r=_finalizar(cfg,tables,models,profile,zones,allocation,ROOT,old['mtow_kg'],point['ws_n_m2'],point['tw'],old['historial'],mapa_del_caso(ROOT,cfg),mode,fuel)
        differences={k:r['mision'][k]-old['mision'][k] for k in ['combustible_inicial_kg','combustible_consumido_kg','combustible_final_kg']}
        differences['oew_kg']=r['pesos']['oew_vvip_kg']-old['pesos']['oew_vvip_kg']
        if max(abs(x) for x in differences.values())>.2:raise ValueError('El cierre cambió numéricamente: '+str(differences))
        for key in ('convergencia_sensibilidad','incertidumbre','payload_range','perfil_ascenso','fallo_contactos','analisis_adicionales_alcance'):
            if key in old['diagnostico5']:r['diagnostico5'][key]=old['diagnostico5'][key]
        r['analisis_puntos_diseno']=old.get('analisis_puntos_diseno',[])
        evidence={'caso':name,'fecha_utc':datetime.now(timezone.utc).isoformat(),'resultado_main_previo_sha256':hashlib.sha256(raw).hexdigest(),
            'diferencias_recalculo_kg':differences,'metodo':'Reevaluación del cierre previamente resuelto por main; sin nueva búsqueda. Escenarios conservados tras exigir coincidencia<=0.2kg.'}
        r['recomprobacion_final5']=evidence
        images=generar5(r,r['configuracion_cerrada'],audit,models,[],tables,out/'graficos')
        exportar5(r,cfg,tables,audit,[],ROOT,out,images,sources)
        json_write(out/'estado_ejecucion.json',{'estado':'completado con comprobaciones no satisfechas' if not r['factible_comprobaciones_implementadas'] else 'completado',
            'version_modelo':'5.0','modo_analisis':mode,'graficos':len(images),'factible_comprobaciones_implementadas':r['factible_comprobaciones_implementadas'],
            'recomprobacion_final5':evidence,'validacion_aeronave_completa':'No acreditada; diagnóstico conceptual'})
        rows.append(evidence);print(name,differences,flush=True)
    destination=ROOT/'validacion/resultados_codigo5/recomprobacion_final.json'
    destination.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
