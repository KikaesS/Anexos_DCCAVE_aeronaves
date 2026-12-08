"""Contraste condicional multiavión; sin recalibración ni solver integrado."""
from pathlib import Path
import csv
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from motor_calculo.solver import cargar
from ecuaciones.first_order import first_order
from ecuaciones.raymer import cargar_catalogo,contexto,estimar


def main():
    out=ROOT/'validacion/resultados_revision51/first_order';out.mkdir(parents=True,exist_ok=True)
    source=ROOT/'datos/benchmarks51/benchmarks51.json'
    database=json.loads(source.read_text(encoding='utf-8-sig'));catalog=cargar_catalogo(ROOT)
    weights=[];closings=[];feedback=[]
    for ref in database['aeronaves']:
        key=ref['id'];config=ROOT/f'datos/casos/revision51/{key}.json'
        cfg,_,_,_,segments,_,_=cargar(ROOT,config_path=config)
        m=ref['mtow_kg'];data=contexto(cfg,m0=m)
        crew=cfg['masas']['tripulantes']*cfg['masas']['masa_por_tripulante_kg']
        extra=sum(cfg['masas'].get(k,0.) for k in ('interior_vvip_adicional_kg','sistemas_adicionales_kg','redundancia_adicional_kg'))
        for edition in ('edicion_6','edicion_7'):
            for method in ('fraccion_vacio_basica','fraccion_vacio_refinada'):
                answer=estimar(method,data,edition,'jet_transport',catalog);we=m*answer['valor'];oew=we+crew+extra
                weights.append({'avion':key,'mtow_referencia_kg':m,'edicion':edition,'metodo':method,
                    'We_modelo_kg':we,'fraccion_We':answer['valor'],'crew_hipotesis_kg':crew,
                    'OEW_modelo_condicionado_kg':oew,'OEW_referencia_kg':ref['oew_kg'],
                    'delta_OEW_condicionado_pct':100*(oew/ref['oew_kg']-1),
                    'AR_hipotesis':data['ar'],'TW_instalado_entrada':data['tw'],'WS_n_m2':data['ws_n_m2'],
                    'Mmax_hipotesis':data['mach_max'],'We_referencia_disponible':False,
                    'nota':'OEW incluye crew no cuantificada; diferencia condicionada, no errorWe independiente. Peso7 aislado; sin polar7.'})
        for policy in ('refinado','basico'):
            try:
                answer=first_order(ROOT,cfg,segments,{'metodo_vacio':policy})
                (out/f'{key}_{policy}6.json').write_text(json.dumps(answer,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
                dm=100*(answer['m0_kg']/m-1);dt=100*(answer['empuje_motor_sin_instalar_n']/ref['empuje_to_por_motor_n']-1)
                closings.append({'avion':key,'metodo_vacio':policy,'edicion':'edicion_6',
                    'm0_kg':answer['m0_kg'],'mtow_referencia_kg':m,'delta_m0_pct':dm,
                    'OEW_modelo_kg':answer['OEW_modelo_kg'],'OEW_referencia_kg':ref['oew_kg'],
                    'delta_OEW_cerrado_condicionado_pct':100*(answer['OEW_modelo_kg']/ref['oew_kg']-1),
                    'combustible_modelo_kg':answer['combustible_kg'],
                    'fuel_cargado_referencia_kg':ref['payload_range']['combustible_al_soltar_frenos_kg_aprox'],
                    'empuje_por_motor_modelo_sin_instalar_n':answer['empuje_motor_sin_instalar_n'],
                    'rating_banco_referencia_n':ref['empuje_to_por_motor_n'],'delta_rating_condicionado_pct':dt,
                    'criterio_exploratorio_masa_10pct':abs(dm)<=10,'criterio_exploratorio_T_15pct':abs(dt)<=15,
                    'ambos_criterios_exploratorios':abs(dm)<=10 and abs(dt)<=15,
                    'ws_n_m2':answer['ws_n_m2'],'tw_historico_instalado':answer['tw'],
                    'ld_max':answer['ld_max'],'ld_crucero':answer['ld_crucero'],'e_inferida':answer['e_inferida'],
                    'politica_reservas':answer['politica_reservas'],
                    'nota':'Umbrales exploratorios, no estándar ni validación. Fuel cargado no es consumo; reglas/reservas y rating de banco condicionan el contraste.'})
                name='fraccion_vacio_refinada' if policy=='refinado' else 'fraccion_vacio_basica'
                fe=next(r['fraccion_We'] for r in weights if r['avion']==key and r['edicion']=='edicion_6' and r['metodo']==name)
                fw=(answer['combustible_kg']-answer['reserva_final_kg'])/answer['m0_kg']
                balance=m*(fe+fw)+crew+extra+cfg['masas']['payload_kg']+answer['reserva_final_kg']
                slope=(.32+.87*(fe-.32) if policy=='refinado' else .94*fe)+fw
                feedback.append({'avion':key,'metodo':policy,'balance_a_mtow_publicada_kg':balance,
                    'deficit_balance_en_referencia_kg':balance-m,'fraccion_combustible':fw,
                    'derivada_local_aprox_balance':slope,'amplificacion_local_aprox':1/(1-slope),
                    'supuestos':'AR,TW,WS,Mmax y fracciónfuel constantes; no sensibilidad del solver con campo/colas.'})
            except (ValueError,RuntimeError) as exc:closings.append({'avion':key,'metodo_vacio':policy,'error':str(exc)})
    report={'sin_calibracion':True,'validacion_fisica':False,
        'sha256_benchmarks':hashlib.sha256(source.read_bytes()).hexdigest(),
        'alcance':'First-order Breguet óptimo supuesto0.866 edición6; peso6/7 aislado aMTOWpublicada.',
        'restricciones':['S/AR/WS/crew son hipótesis del caso, no objetivos independientes.',
            'Reservas reales no cuantificadas; fuel cargado incluye reservas, no equivale aconsumo.',
            'OEW777/787 histórica no confirma cabina actual.','10%masa/15%T es criterio exploratorio; no estándar.'],
        'We_a_MTOW':weights,'first_order_cerrado':closings,'amplificacion_balance':feedback}
    (out/'comparativa_first_order.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    for name,rows in (('We_a_MTOW',weights),('cierre_first_order',closings),('amplificacion_balance',feedback)):
        fields=list(dict.fromkeys(k for row in rows for k in row))
        with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fields,delimiter=';');writer.writeheader();writer.writerows(rows)
    print(json.dumps({'cierre':closings,'feedback':feedback},ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':raise SystemExit(main())
