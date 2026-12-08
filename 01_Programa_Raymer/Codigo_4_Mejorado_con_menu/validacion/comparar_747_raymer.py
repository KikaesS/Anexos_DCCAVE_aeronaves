"""Contraste parcial Raymer/747-8, sin dimensionar de nuevo ni calibrar.

Predicciones de pesos y longitud son independientes del OEW/longitud usados
como referencia. El ensayo de campo conserva MTOW, MLW, geometría, motor,
CLmax y parámetros de pista. Sólo cambia CD0 y/o e, uno a uno y combinados.
Un oráculo aritmético verifica la fórmula; no mide precisión aeronáutica.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import csv
from datetime import datetime,timezone
import hashlib
from html import escape
import json
import math
from pathlib import Path
import sys

DEFAULT_ROOT=Path(__file__).resolve().parents[1]


def finite(value):
    return isinstance(value,(int,float)) and math.isfinite(value)


def json_clean(obj):
    if isinstance(obj,dict):
        return {k:json_clean(v) for k,v in obj.items()}
    if isinstance(obj,(list,tuple)):
        return [json_clean(x) for x in obj]
    if isinstance(obj,float) and not math.isfinite(obj):
        return None
    return obj


def write_csv(path,rows):
    if not rows:
        return
    keys=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,keys,delimiter=';')
        writer.writeheader()
        writer.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list,tuple)) else v for k,v in json_clean(row).items()} for row in rows)


def manifest(root):
    files=[*sorted((root/'ecuaciones').glob('*.py')),
        root/'datos/requisitos.json',root/'datos/modelo_componentes.json',
        root/'datos/mapa_motor.csv',root/'datos/raymer/catalogo.json',
        *sorted((root/'datos/raymer/edicion_6').glob('*.csv')),
        *sorted((root/'datos/raymer/edicion_7').glob('*.csv')),
        root/'fuentes_pdf/Boeing_747_8_ACAP_Rev_E_2026.pdf',
        root/'validacion/reproduccion_747/ensayo_747.py',
        root/'validacion/reproduccion_747/ensayo_campo_747.py',
        root/'validacion/validar_raymer.py',root/'validacion/comparar_747_raymer.py']
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}


def run(root,*,mach_max=.90,crew_kg=1200.,swet_s=6.3):
    """Calcula sin cambiar archivos de entrada ni coeficientes.

    Mmax y crew son hipótesis declaradas, no una identificación automática
    de datos publicados. Swet/S6.3 es el marcador aproximado «Boeing747»
    del libro6, no una superficie mojada oficial del747-8.
    """
    root=Path(root).resolve()
    if min(mach_max,swet_s)<=0 or crew_kg<0 or not all(map(math.isfinite,(mach_max,crew_kg,swet_s))):
        raise ValueError('Mmax y Swet/S positivos y crew no negativo, todos finitos')
    if str(root) not in sys.path:
        sys.path.insert(0,str(root))
    from validacion.reproduccion_747.ensayo_campo_747 import cargar_apis,ensayo,REFERENCIAS
    cargar_apis(root) # Rechaza mezcla de checkouts antes de construir geometría.
    from validacion.reproduccion_747.ensayo_747 import build_case,REF
    from validacion.validar_raymer import oraculo_basico,oraculo_refinado_v6,oraculo_refinado_v7
    from ecuaciones.raymer import cargar_catalogo,estimar,flecha_borde_ataque_deg
    from ecuaciones.aerodinamica import parametros_estado
    from ecuaciones.propulsion import MapaMotor
    before=manifest(root)
    cfg,geo,ws,tw=build_case(root)
    # build_case no ejecuta el loader de estimaciones. El ensayo aísla aero
    # mediante valores prescritos calculados explícitamente, no override oculto.
    cfg.pop('_opciones_estimacion',None)
    cfg_before=deepcopy(cfg);geo_before=deepcopy(geo)
    cat=cargar_catalogo(root)
    ar=REF['envergadura_m']**2/REF['superficie_alar_m2']
    sweep=cfg['geometria']['flecha_cuarto_cuerda_deg']
    sweep_le=flecha_borde_ataque_deg(ar,cfg['geometria']['taper'],sweep)
    common=dict(mtow_kg=REF['mtow_kg'],ar=ar,tw=tw,ws_n_m2=ws,mach_max=mach_max,
        mach_crucero=cfg['mision']['mach_crucero'],swet_s=swet_s,cfe=.0026,
        e=cfg['aerodinamica']['e'],sweep_deg=sweep,sweep_le_deg=sweep_le,kvs=1.)
    checks=[]

    def historical(id,edition,cls,oracle,inputs=None):
        answer=estimar(id,inputs or common,edition,cls,cat)
        checks.append(dict(id=id,edicion=edition,clase=cls,calculado=answer['valor'],
            esperado_oraculo=oracle,residuo=answer['valor']-oracle,
            coincide_aritmeticamente=math.isclose(answer['valor'],oracle,rel_tol=2e-12,abs_tol=2e-12),
            tolerancia_relativa_numerica=2e-12,nota='Tolerancia numérica, no umbral de precisión física'))
        return answer

    weights=[];lengths=[];thrust=[]
    for edition in ('edicion_6','edicion_7'):
        for method,id in [('básica','fraccion_vacio_basica'),('refinada','fraccion_vacio_refinada')]:
            oracle=(oraculo_basico(REF['mtow_kg'],edition) if method=='básica' else
                (oraculo_refinado_v6 if edition=='edicion_6' else oraculo_refinado_v7)(REF['mtow_kg'],ar,tw,ws,mach_max))
            answer=historical(id,edition,'jet_transport',oracle)
            we=REF['mtow_kg']*answer['valor'];conditional_oew=we+crew_kg
            weights.append(dict(edicion=edition,metodo=method,fraccion_We_W0=answer['valor'],
                We_predicho_kg=we,crew_supuesto_kg=crew_kg,OEW_condicional_predicho_kg=conditional_oew,
                OEW_Boeing_referencia_kg=REF['oew_kg'],diferencia_condicional_kg=conditional_oew-REF['oew_kg'],
                diferencia_condicional_pct=100*(conditional_oew/REF['oew_kg']-1),
                parcial=True,precision_global_metodo=None,
                nota='We excluye crew; OEW comparado añade crew supuesto. Boeing no desglosa la configuración/crew equivalente en esta tabla. No usa OEW conocido como entrada predictora.',
                entradas=common if method=='refinada' else {'mtow_kg':REF['mtow_kg'],'kvs':1.},traza_api=answer))
        length_oracle=(.287*REF['mtow_kg']**.43 if edition=='edicion_6' else .69*REF['mtow_kg']**.36)
        answer=historical('longitud_fuselaje',edition,'jet_transport',length_oracle)
        lengths.append(dict(edicion=edition,longitud_predicha_m=answer['valor'],
            longitud_Boeing_m=REF['longitud_m'],diferencia_m=answer['valor']-REF['longitud_m'],
            diferencia_pct=100*(answer['valor']/REF['longitud_m']-1),parcial=True,
            nota='Preestimación por masa; no se fuerza el resultado a cabina conocida. C2=0 para esta clase: Mmax no cambia longitud.',traza_api=answer))
        tw_oracle=(.267*mach_max**.363 if edition=='edicion_6' else .297*mach_max**.35)
        answer=historical('tw_referencia',edition,'jet_transport',tw_oracle)
        thrust.append(dict(edicion=edition,mach_max_supuesto=mach_max,tw_historico=answer['valor'],
            tw_motor_real_con_eta_supuesta=tw,diferencia=answer['valor']-tw,
            parcial=True,nota='T/W histórico SL estático instalado. Rating motor real EASA; eta=.97 y ausencia de bleed/power penalties son hipótesis, no un T/W instalado medido.',traza_api=answer))

    ars=[]
    for position,oracle in [(0.,7.5),(.5,8.75),(1.,10.)]:
        answer=historical('ar','edicion_6','jet_transport',oracle,{**common,'posicion_rango':position})
        ars.append(dict(posicion_rango=position,ar_seleccionado=answer['valor'],ar_747_condicionado_S=ar,
            ar_min=7.5,ar_max=10.,dentro_del_rango=7.5<=ar<=10.,
            nota='Rango típico publicado, no regresión ni predicción individual. S554m² es auxiliar fijada, no tabla ACAP consultada.',traza_api=answer))

    cfe_answer=historical('cf_equivalente','edicion_6','civil_transport',.0026)
    ld_answer=historical('ld_maximo','edicion_6','civil_jet',15.5*math.sqrt(ar/swet_s))
    cd_answer=historical('cd0','edicion_6','jet_transport',.0026*swet_s)
    e_answer=historical('oswald','edicion_6','normal_swept_wing',
        4.61*(1-.045*ar**.68)*math.cos(math.radians(sweep_le))**.15-3.1)
    e_hist=e_answer['valor']
    cd_from_ld=historical('cd0_desde_ldmax','edicion_6','jet_transport',
        math.pi*ar*common['e']/(4*ld_answer['valor']**2),{**common,'ld_max':ld_answer['valor']})
    cd_from_ld_e=historical('cd0_desde_ldmax','edicion_6','jet_transport',
        math.pi*ar*e_hist/(4*ld_answer['valor']**2),{**common,'ld_max':ld_answer['valor'],'e':e_hist})
    wet_sum=(geo['ala']['superficie_mojada_m2']+geo['fuselaje']['superficie_mojada_m2']+
        sum(x['superficie_mojada_m2'] for x in geo['superficies_detalle'].values())+geo['nacelas']['superficie_mojada_total_m2'])
    base_sl=parametros_estado(cfg,0.,.25,geo)
    base_cruise=parametros_estado(cfg,11000.,.85,geo)
    aero=dict(swet_s_historico=swet_s,swet_s_incertidumbre_lectura=.1,
        origen_swet_s='Figura3.6 p40/PDF70: marcador Boeing747, no dato oficial747-8',
        swet_s_geometrico_aproximado=wet_sum/REF['superficie_alar_m2'],
        sweep_quarter_deg=sweep,sweep_le_deg=sweep_le,
        cfe6=cfe_answer,ld_max6=ld_answer,cd0_equivalente6=cd_answer,e6=e_answer,
        cd0_desde_ld_e_actual=cd_from_ld,cd0_desde_ld_e6=cd_from_ld_e,
        baseline_SL_M025=base_sl,baseline_crucero_h11000_M085=base_cruise,
        fuente_polar_747_publicada=None,parcial=True,
        advertencias=['Cfe*Swet/S, CD0 inferido desde L/D y buildup son métodos alternativos; no se suman.',
            'L/D máximo, e y CD0 calculados no se contrastan contra una polar747 publicada: aquí no está disponible.',
            'e6 de ala barrida se usa con flecha LE, sin sustituirla por cuarto de cuerda ni recortar un valor bajo.',
            'La correlación de L/D y la polar de Cfe/e pueden no coincidir: son estimaciones empíricas distintas, no una identidad conjunta.'])

    field_cases=[];field_rows=[]
    mapa=MapaMotor(root/'datos/mapa_motor.csv',cfg['propulsion']['factor_tsfc'])
    variants=[('modelo_actual',False,False),('solo_cd0_cfe6',True,False),
        ('solo_e6',False,True),('cd0_cfe6_y_e6',True,True)]
    for name,use_cd,use_e in variants:
        c=deepcopy(cfg)
        c['aerodinamica']['metodo']='prescrito'
        for key in ('cd0','cd0_to','cd0_landing','cd0_approach','clmax_clean','clmax_to','clmax_landing','clmax_approach'):
            c['aerodinamica'][key]=base_sl[key]
        if use_cd:
            c['aerodinamica']['cd0']=cd_answer['valor']
            for phase in ('to','landing','approach'):
                c['aerodinamica']['cd0_'+phase]=cd_answer['valor']+base_sl['cd0_'+phase]-base_sl['cd0']
        if use_e:
            c['aerodinamica']['e']=e_hist
        report=ensayo(c,geo,mapa,mtow_kg=REF['mtow_kg'],mlw_kg=REF['mlw_kg'],
            area_m2=REF['superficie_alar_m2'],envergadura_m=REF['envergadura_m'],
            empuje_motor_sin_instalar_n=REF['empuje_motor_sin_instalar_n'],codigo=root)
        for row in report['resultados']:
            reason=None
            if not finite(row['modelo_m']):
                detail=report['detalle_integracion'][str(row['pasos'])]
                if row['ensayo']=='campo_compensado_conceptual':
                    gradient=detail['campo_compensado'].get('gradiente_oei')
                    reason=('Aceleración OEI insuficiente en rama integrada; gradiente aéreo OEI positivo'
                        if finite(gradient) and gradient>0 else 'Ascenso/aceleración OEI insuficiente en el modelo')
                else:
                    reason='Sin solución de fuerzas en la integración del modelo'
            row.update(caso=name,cd0=c['aerodinamica']['cd0'],e=c['aerodinamica']['e'],
                solucion_finita=finite(row['modelo_m']),comparacion_parcial=True,
                causa_no_solucion=reason,
                modificacion='CD0 equivalente6' if use_cd and not use_e else 'e6' if use_e and not use_cd else 'CD0 equivalente6 y e6' if use_cd else 'ninguna')
            field_rows.append(row)
        field_cases.append(dict(caso=name,parametros=report['entrada'],resultados=report['resultados'],
            detalle_integracion=report['detalle_integracion'],limites=report['limitaciones']))
    for row in field_rows:
        base=next(r for r in field_rows if r['caso']=='modelo_actual' and r['ensayo']==row['ensayo'] and r['pasos']==row['pasos'])
        row['delta_vs_modelo_actual_m']=row['modelo_m']-base['modelo_m'] if finite(row['modelo_m']) and finite(base['modelo_m']) else None
    after=manifest(root)
    report=dict(aeronave='Boeing747-8 Intercontinental',generado_utc=datetime.now(timezone.utc).isoformat(),
        objetivo='Comparar preestimaciones históricas y aislar efecto de CD0/e en campo, sin calibrar ni redimensionar',
        referencia=REF,referencias_boeing=REFERENCIAS,
        fuentes_raymer={edition:cat['ediciones'][edition].get('fuente') for edition in ('edicion_6','edicion_7')},
        datos_fijados=['MTOW447695kg','MLW312071kg','b68.4m','L76.25m','4motores rating299800N sin instalar',
            'S554m² auxiliar heredada, no atribuida a tabla Boeing','geometría y masas de campo sin cierre de diseño'],
        hipotesis_auxiliares=dict(mach_max=mach_max,mach_max_origen='Hipótesis de diseño para correlaciones, no dato Boeing verificado',
            crew_kg=crew_kg,crew_origen='Hipótesis para convención We→OEW; Boeing no desglosa crew equivalente aquí',
            swet_s=swet_s,swet_s_origen=aero['origen_swet_s'],eta_instalacion=.97,
            auxiliares_geometricos='SH140m²,SV80m²,D6.5m,t/c.12,taper.28,flecha cuarto37.5°,nacelas y mojadas aproximadas',
            auxiliares_campo=cfg['aeropuerto'],hipersustentacion=cfg['_modelo_componentes']['hipersustentacion'],
            motores='Rating estático EASA real; lapse/TSFC sintético y eta supuesta no constituyen deck GEnx'),
        predicciones_pesos=weights,predicciones_longitud=lengths,rango_ar=ars,predicciones_tw=thrust,
        aero=aero,campo=field_cases,campo_filas=field_rows,oraculos=checks,
        controles=dict(todos_oraculos_coinciden=all(x['coincide_aritmeticamente'] for x in checks),
            cfg_original_preservada=cfg==cfg_before,geometria_preservada=geo==geo_before,
            archivos_entrada_estables=before==after,calibracion_realizada=False,
            solver_mtow_ejecutado=False,OEW_publicado_usado_como_prediccion=False),
        sha256_entradas_antes=before,sha256_entradas_despues=after,
        limitaciones=['Un avión y datos de planificación no estiman precisión global, accuracy ni MAPE de un método.',
            'Diferencias de OEW son condicionales a crew/convenciones/configuración; no se prescribe un umbral de aprobación físico.',
            'AR,S,SH,SV,t/c,flecha,mojadas,CLmax y configuración de flaps reales no están todos verificados por Boeing.',
            'En campo se congela la polar SL/M.25 actual como el harness previo; sólo CD0 y/o e cambian. Incrementos de configuración y CLmax se conservan como hipótesis.',
            'Oswald6 es una correlación de ala normal, sin validación de e con flaps/tren/efecto suelo747; aplicarlo también en campo es una transferencia provisional del modelo, no un valor de despegue certificado.',
            'L/D máximo, Cfe y Oswald no se suman como mejoras; no son tres calibraciones independientes de una polar real.',
            'Menor e aumenta resistencia inducida: puede alargar/impedir despegue OEI y acortar aterrizaje por mayor drag al frenar; eso no acredita mejora global.',
            'No hay modelo de frenos en mojado, transición aérea curva, flaps20/30 explícitos ni demostración de certificación.',
            'La discrepancia editorial747-8F/747-8 de la curva Boeing de despegue continúa sin resolver.',
            'Si un resultado de campo no es finito, se registra como sin solución, no como distancia cero.',
            'Las masas por componentes calibradas al747 no se presentan como validación independiente ni se usan para acertar OEW en estas predicciones.'])
    return json_clean(report)


def html_report(report):
    def fmt(value):
        if value is None:
            return '—'
        if isinstance(value,bool):
            return 'sí' if value else 'no'
        if isinstance(value,(int,float)):
            if 0<abs(value)<1:
                return f'{value:.6f}'
            return f'{value:,.3f}'
        return escape(str(value))
    def table(rows,columns):
        head=''.join('<th>'+escape(label)+'</th>' for _,label in columns)
        body=''.join('<tr>'+''.join('<td>'+fmt(row.get(key))+'</td>' for key,_ in columns)+'</tr>' for row in rows)
        return '<div class="scroll"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>'
    weights=table(report['predicciones_pesos'],[('edicion','Edición'),('metodo','Método'),('We_predicho_kg','We sin crew (kg)'),('OEW_condicional_predicho_kg','OEW con crew supuesto (kg)'),('OEW_Boeing_referencia_kg','OEW Boeing (kg)'),('diferencia_condicional_pct','Diferencia condicional (%)')])
    lengths=table(report['predicciones_longitud'],[('edicion','Edición'),('longitud_predicha_m','Longitud estimada (m)'),('longitud_Boeing_m','Boeing (m)'),('diferencia_m','Diferencia (m)')])
    thrust=table(report['predicciones_tw'],[('edicion','Edición'),('tw_historico','T/W histórico'),('tw_motor_real_con_eta_supuesta','Rating real × eta supuesta'),('diferencia','Diferencia')])
    ar=table(report['rango_ar'],[('posicion_rango','Posición en rango'),('ar_seleccionado','AR seleccionado'),('ar_747_condicionado_S','b²/S747, S auxiliar')])
    selected=[r for r in report['campo_filas'] if r['pasos']==640 and r['ensayo']!='despegue_AEO_aproximado']
    field=table(selected,[('caso','Caso'),('ensayo','Cálculo'),('cd0','CD0 limpio'),('e','e'),('modelo_m','Distancia (m)'),('delta_vs_modelo_actual_m','Cambio vs base (m)'),('referencia_min_m','Boeing mín. visual (m)'),('referencia_max_m','Boeing máx. visual (m)'),('comparacion','Lectura parcial'),('causa_no_solucion','Motivo si no hay solución')])
    a=report['aero']
    aero=table([dict(metodo=name,valor=a[key]['valor']) for name,key in [('L/D máximo6','ld_max6'),('Cfe6','cfe6'),('CD0=Cfe*Swet/S','cd0_equivalente6'),('Oswald6 LE','e6'),('CD0 desde L/D y e actual','cd0_desde_ld_e_actual'),('CD0 desde L/D y e6','cd0_desde_ld_e6')]], [('metodo','Método alternativo'),('valor','Valor')])
    limitations=''.join('<li>'+escape(x)+'</li>' for x in report['limitaciones'])
    controls=''.join('<li>'+escape(k)+': '+fmt(v)+'</li>' for k,v in report['controles'].items())
    h=report['hipotesis_auxiliares']
    base_bfl=next(r['modelo_m'] for r in selected if r['caso']=='modelo_actual' and r['ensayo']=='campo_compensado_conceptual')
    base_land=next(r['modelo_m'] for r in selected if r['caso']=='modelo_actual' and r['ensayo']=='pista_aterrizaje_factorizada')
    oews=[r['OEW_condicional_predicho_kg'] for r in report['predicciones_pesos']]
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>747: contraste parcial con Raymer</title><style>body{{font:16px/1.5 system-ui,sans-serif;color:#183047;background:#f6f8fb;max-width:1200px;margin:36px auto;padding:0 24px}}h1,h2{{line-height:1.2}}section{{background:white;border:1px solid #dce4ed;border-radius:10px;padding:22px;margin:20px 0}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:10px;text-align:right;border-bottom:1px solid #dce4ed;vertical-align:top}}th{{background:#edf3f8}}td:first-child,th:first-child{{text-align:left}}.scroll{{overflow:auto}}.note{{border-left:4px solid #d49b35;padding:12px 18px;background:#fff6df}}small{{color:#536679}}li{{margin-bottom:8px}}a{{color:#126396}}</style>
    <h1>Boeing 747-8: contraste parcial con Raymer</h1><p>Las estimaciones de OEW con crew supuesto van de {fmt(min(oews))} a {fmt(max(oews))} kg, frente a 220128 kg de referencia. El campo base predice {fmt(base_bfl)} m de despegue compensado y {fmt(base_land)} m de pista de aterrizaje; ambos quedan por debajo de las lecturas visuales Boeing.</p><p>Predicciones históricas y efecto de cambiar aerodinámica en campo. Geometría, masas y motor fijados; sin calibración ni cierre de MTOW.</p>
    <p class="note"><strong>No es una validación global.</strong> La verificación aritmética confirma fórmulas/unidades. Las diferencias con Boeing dependen de convenciones e hipótesis y no tienen un umbral de aprobación inventado.</p>
    <section><h2>Entradas y fuentes</h2><p>MTOW 447695 kg; MLW 312071 kg; b 68.4 m; L 76.25 m. S 554 m² se conserva como entrada auxiliar. Cuatro motores de 299800 N sin instalar y eta=.97 supuesta. Mmax={fmt(h['mach_max'])} y crew={fmt(h['crew_kg'])} kg son hipótesis explícitas.</p><p>Swet/S={fmt(h['swet_s'])}±0.1 procede del marcador Boeing 747 de Raymer 6; no se atribuye al 747-8. Swet/S geométrico aproximado del modelo: {fmt(a['swet_s_geometrico_aproximado'])}. Flecha cuarto={fmt(a['sweep_quarter_deg'])}°; LE={fmt(a['sweep_le_deg'])}°.</p><p>Referencia: <a href="{escape(report['referencias_boeing']['url'])}">Boeing ACAP, revisión E enero 2026</a>, masas PDF 14, dimensiones PDF 16, campo PDF 40/44. Raymer 6 procede del libro 2018; Raymer 7, de capturas/apuntes revisados y separados en el catálogo.</p></section>
    <section><h2>Pesos: predicción, no reproducción del ancla</h2><p>We excluye crew. Se añade exclusivamente crew supuesto para comparar condicionalmente con OEW 220128 kg. El OEW conocido no entra en las fórmulas predictoras.</p>{weights}</section>
    <section><h2>Longitud y selección inicial</h2>{lengths}<p>La disposición real de cabina tiene prioridad sobre estas tendencias de preestimación.</p>{ar}<p>AR7.5–10 es un rango típico, no una regresión. Coincidir con el rango no demuestra precisión.</p>{thrust}</section>
    <section><h2>Aerodinámica histórica</h2>{aero}<p>Estas estimaciones son alternativas y pueden ser inconsistentes entre sí. No se suman. Falta una polar publicada747 comparable para validarlas.</p></section>
    <section><h2>Campo con aerodinámica variada</h2><p>Resultados con 640 pasos. Se mantienen MTOW/MLW, S/b, CLmax, configuración de pista e incrementos CD0 de flaps/tren. Sólo se sustituye CD0 limpio y/o e. Los CSV incluyen 160/320/640 pasos para verificar discretización.</p>{field}<p>Una distancia no finita se muestra «—»: sin solución del modelo. Con e6 la rama de aceleración OEI no se completa, aunque el gradiente aéreo permanece positivo. Menor e también puede reducir aterrizaje por mayor resistencia durante la frenada; no representa una mejora integral. Este e histórico no está validado para la configuración de flaps/tren del 747.</p></section>
    <section><h2>Verificación y límites</h2><ul>{controls}</ul><ul>{limitations}</ul></section>
    <p><a href="comparacion_747_raymer.json">JSON completo y trazabilidad</a> · <a href="pesos.csv">Pesos CSV</a> · <a href="longitudes.csv">Longitudes CSV</a> · <a href="aerodinamica.csv">Aero CSV</a> · <a href="campo.csv">Campo CSV</a> · <a href="oraculos.csv">Oráculos CSV</a></p><small>Generado {escape(report['generado_utc'])}. Una aeronave no permite estimar precisión de toda la familia.</small></html>'''


def main():
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codigo',type=Path,default=DEFAULT_ROOT)
    parser.add_argument('--salida',type=Path)
    parser.add_argument('--mach-max',type=float,default=.90,help='Hipótesis explícita; no dato Boeing verificado')
    parser.add_argument('--crew-kg',type=float,default=1200.,help='Hipótesis para convertir We a OEW')
    parser.add_argument('--swet-s',type=float,default=6.3,help='Marcador Boeing747 aproximado Fig3.6 Raymer6')
    args=parser.parse_args();root=args.codigo.resolve()
    out=(args.salida or root/'validacion/resultados_raymer/747').resolve()
    out.mkdir(parents=True,exist_ok=True)
    report=run(root,mach_max=args.mach_max,crew_kg=args.crew_kg,swet_s=args.swet_s)
    (out/'comparacion_747_raymer.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    for name,key in [('pesos','predicciones_pesos'),('longitudes','predicciones_longitud'),('tw','predicciones_tw'),('ar','rango_ar'),('campo','campo_filas'),('oraculos','oraculos')]:
        write_csv(out/(name+'.csv'),report[key])
    aero_rows=[dict(parametro=key,valor=report['aero'][key]['valor'],edicion='edicion_6',
        referencia_boeing_polar=None,comparacion_parcial=True,traza_api=report['aero'][key])
        for key in ('cfe6','ld_max6','cd0_equivalente6','e6','cd0_desde_ld_e_actual','cd0_desde_ld_e6')]
    write_csv(out/'aerodinamica.csv',aero_rows)
    (out/'comparacion_747_raymer.html').write_text(html_report(report),encoding='utf-8')
    summary=dict(salida=str(out),controles=report['controles'],
        pesos=[{k:r[k] for k in ('edicion','metodo','OEW_condicional_predicho_kg','diferencia_condicional_pct')} for r in report['predicciones_pesos']],
        campo640=[{k:r[k] for k in ('caso','ensayo','modelo_m','delta_vs_modelo_actual_m')} for r in report['campo_filas'] if r['pasos']==640])
    print(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False))
    return 0 if all(report['controles'][k] for k in ('todos_oraculos_coinciden','cfg_original_preservada','geometria_preservada','archivos_entrada_estables')) else 2


if __name__=='__main__':raise SystemExit(main())
