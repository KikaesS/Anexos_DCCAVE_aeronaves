"""Casos reproducibles del documento Zara y comprobaciones adicionales.

Los valores publicados son referencias de contraste, nunca entradas al
solver ni objetivos usados para ajustar los coeficientes de Raymer.
"""
from pathlib import Path
from copy import deepcopy
import csv,hashlib,html,json,math
from ecuaciones.entradas_mejorado import cargar_entradas,opciones_perfil
from ecuaciones.atmosfera import G
from ecuaciones.md2_mejorado import simular_md2
from motor_calculo.solver import cargar,resolver
from motor_calculo.informe_first_order import exportar
from motor_calculo.informe_mejorado import completar_informe,guardar_json


def generar_casos(root):
    root=Path(root);folder=root/'datos/casos_zara';folder.mkdir(parents=True,exist_ok=True)
    archive=root/'datos/requisitos_base_heredado.json'
    if not archive.exists():archive.write_bytes((root/'datos/requisitos.json').read_bytes())
    base=json.loads(archive.read_text(encoding='utf-8-sig'))
    base['version_modelo']='5.1'
    base['version_distribucion']='codigo_4_MEJORADO_1.0'
    base['analisis']={'modo':'dimensionar','etapa':'first_order'}
    base['masas'].update(ocupantes_totales=101,tripulantes=30,masa_por_tripulante_kg=100.,
        payload_kg=12785.,crew_incluido_oew_referencia_kg=0.,interior_vvip_adicional_kg=0.,
        sistemas_adicionales_kg=10000.,redundancia_adicional_kg=0.,factor_tecnologia_oew=1.,
        margen_integracion_fraccion_oew_final=0.,metodo_oew='raymer_historico',
        archivo_payload='',archivo_inventario_vvip='')
    base['mision'].update(alcance_nmi=5980.,alcance_total_destino_nmi=5980.,mach_crucero=.85,
        alcance_nominal_destino_nmi=5980.,reserva_tiempo_fraccion=.10,
        alternativo_nmi=320.,espera_min=30.,contingencia_fraccion_trip=0.,reserva_final_kg=0.,
        archivo_segmentos='datos/segmentos_mision.csv')
    base['aerodinamica'].update(ar=68.4**2/554,e=.742,cd0=.0144,metodo='prescrito',
        clmax_clean=1.4,clmax_to=2.23,clmax_landing=2.66,clmax_approach=2.66)
    base['propulsion'].update(numero_motores=4,eta_instalacion_sl=1.,modo_empuje='dimensionado',
        empuje_motor_sin_instalar_n=299800.,factor_tsfc=1.,fuente_tsfc='selectores')
    base['reabastecimiento']['delta_cd0_receptor']=0.
    base['geometria'].update(envergadura_min_m=65.,envergadura_max_m=80.,diametro_m=6.50,
        x_lemac_m=32.83)
    base['aeropuerto'].update(pista_to_m=2900.,pista_landing_m=2200.,delta_isa_k=15.,beta_landing_diseno=.70)
    base['seleccion'].update(ws_objetivo_n_m2=685*G,ws_min_n_m2=300*G,ws_max_n_m2=1000*G,tw_min=.285,tw_max=.65)
    base['solver'].update(semilla_mtow_kg=300000.,tolerancia_relativa=1e-9)
    base['primer_orden']={'metodo_vacio':'basico','reservas':'explicitas','altitud_crucero_m':10668.,
        'tsfc_crucero_h_inv':.5,'tsfc_espera_h_inv':.4,'fraccion_start':.970,'fraccion_ascenso':.985,
        'fraccion_aterrizaje':.995,'factor_ld_crucero':.866,'multiplicador_combustible':1.06,
        'semilla_m0_kg':300000.,'tolerancia_relativa':1e-10,'relajacion':.6}
    base['initial_sizing']={'altitud_crucero_m':10668.,'tsfc_crucero_h_inv':.570,'tsfc_espera_h_inv':.456,
        'fraccion_start':.970,'fraccion_ascenso':1.0065-.0325*.85,'fraccion_descenso':.990,
        'fraccion_aterrizaje':.995,'multiplicador_combustible':1.06,'metodo_crucero':'masa_media_breguet',
        'volumen_combustible_referencia_m3':238.609,'superficie_referencia_tanque_m2':554.,
        'alpha_crucero_sobre_empuje_to':.20,'beta_inicio_crucero_matching':.970*.985,
        'roc_inicio_crucero_m_s':1.524,'cd0_baja_velocidad':.0135,'e_flaps':.7,
        'semilla_m0_kg':300000.,'tolerancia_relativa':1e-10}
    base['zara']={'documento':'main_informe_zara-1.pdf','paginas_requisitos':[13,15,16,28,33],
        'alcance_nominal_nmi':5980.,'alcance_equivalente_con_reservas_nmi':6898.,
        'nota':'6898=5980*1.10+320. Se guardan nominal, reserva temporal y alternativo separados; se suman una sola vez en etapas preliminares.',
        'margen_6pct':'1.06 se reproduce por declaración del PDF para fuel no utilizable/consumo superior; es distinto del margen de integración OEW.',
        'md2':{'duracion_h':72.,'intervalo_contactos_h':12.,'tiempo_ascenso_s':1800.,
            'duracion_contacto_s':0.,'altitud_orbita_m':9144.,'bank_deg':20.,'cas_min_kt':230.,
            'cas_max_kt':260.,'tsfc_espera_h_inv':.456,
            'nota':'Breguet ideal reproduce la Tabla5. Polar con CAS y banco es un contraste adicional; caudal/tiempo reales de AAR no publicados.'}}
    refpanels=[{'y0':0.,'y1':14.08,'c0':16.70,'c1':8.97,'x_le0':21.43,'x_le1':21.43+14.08*math.tan(math.radians(41.7))},
        {'y0':14.08,'y1':34.2,'c0':8.97,'c1':3.03,'x_le0':21.43+14.08*math.tan(math.radians(41.7)),
         'x_le1':21.43+34.2*math.tan(math.radians(41.7))}]
    base['academicos']={'ala_multitramo':refpanels,
        'pendiente_ala':{'ar':68.4**2/554,'mach':.25,'flecha_50_deg':35.,'eta_perfil':.95,'s_expuesta_s':.82},
        'scissors':{'x_cg':[.10+i*.01 for i in range(41)],'cl':1.2,'cm0':-.05,'xa':.25,
            'aw':5.5,'ah':4.,'eta_h':.9,'downwash':.35,'lh_mac':3.5,'clh_min':-1.1,
            'clh_max':1.1,'margen_estatico':.05},
        'cargas_ala':{'masa_kg':'@m0_kg','b_m':'@b_m','factor_carga':2.5},
        'nota':'Paneles del747 base(pp36–37), no ala nueva. DATCOM/scissors y carga elíptica usan hipótesis docentes explícitas; no derivadas medidas del VVIP. Datos ausentes permanecen pendientes.'}
    ar=base['aerodinamica']['ar']
    choices={'activo':True,'edicion':'edicion_6','clase':'jet_transport','permitir_mezcla_ediciones':False,
        'permitir_fuera_dominio':False,'estrategia_aerodinamica':'raymer_first_order',
        'entradas':{'mach_max':.90,'kvs':1.},'parametros':{
            'aerodinamica.ar':{'modo':'manual','valor':ar},
            'aerodinamica.swet_s':{'modo':'manual','valor':6.0,'nota':'Hipótesis del PDF Zara, p34; figura Raymer6 leída~6.3, no confundir.'},
            'aerodinamica.cfe':{'modo':'historico','correlacion':'cf_equivalente'},
            'aerodinamica.k_ld':{'modo':'historico','correlacion':'k_ld'},
            'aerodinamica.ld_max':{'modo':'historico','correlacion':'ld_maximo'},
            'aerodinamica.cd0':{'modo':'historico','correlacion':'cd0'},
            'masas.fraccion_vacio':{'modo':'historico','correlacion':'fraccion_vacio_basica'},
            'masas.vacio_sin_crew_kg':{'modo':'modelo_actual'},
            'geometria.longitud_fuselaje_m':{'modo':'manual','valor':74.22},
            'seleccion.ws_objetivo_n_m2':{'modo':'manual','valor':685*G},
            'seleccion.tw_min':{'modo':'manual','valor':.285}},'componentes':{}}
    cases=[]
    def add(name,c,opt,reference=None,note=''):
        c['nombre']='Zara · '+name;c['zara']['nota_caso']=note
        path=folder/(name+'.json');op=folder/('opciones_'+name+'.json')
        c['estimaciones']={'archivo':op.relative_to(root).as_posix(),'opciones':{}}
        op.write_text(json.dumps(opt,ensure_ascii=False,indent=2),encoding='utf-8')
        path.write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf-8')
        cases.append({'caso':name,'archivo':path.relative_to(root).as_posix(),'mtow_publicada_kg':reference,'nota':note})
    add('primer_orden',deepcopy(base),deepcopy(choices),220300.,'Reproduce pp33–35, incluida la hipótesis Swet/S=6.0 y factor1.06.')
    c=deepcopy(base);o=deepcopy(choices)
    c['masas']['factor_tecnologia_oew']=1.073/.97
    c['primer_orden'].update(tsfc_crucero_h_inv=.563,factor_ld_crucero=1.)
    o['parametros']['aerodinamica.ld_max']={'modo':'manual','valor':18.25}
    add('primer_orden_calibrado',c,o,310200.,'Reproduce p41: A=1.073 y pareja L/Dcr=18.25,c=.563. Factor documental, no calibración nueva ni medición de motor.')
    for calibrated in (False,True):
        c=deepcopy(base);o=deepcopy(choices)
        c['analisis']['etapa']='initial_sizing';c['propulsion']['modo_empuje']='fijo'
        c['masas']['factor_tecnologia_oew']=1.05 if calibrated else 1.
        o['estrategia_aerodinamica']='actual'
        o['parametros']['aerodinamica.e']={'modo':'manual','valor':.742}
        o['parametros']['aerodinamica.cd0']={'modo':'manual','valor':.0144}
        o['parametros']['masas.fraccion_vacio']={'modo':'historico','correlacion':'fraccion_vacio_refinada'}
        name='initial_calibrado' if calibrated else 'initial_sin_calibrar'
        add(name,c,o,369500. if calibrated else 296800.,'Reproduce pp44–46: motor fijo4×299.8kN, polar/consumo emparejados y vacío refinado. La tripulación de la referencia OEW requiere armonización para una calibración física.')
    c=deepcopy(base);o=opciones_perfil(root,c,'historico_6')
    add('historico_6',c,o,None,'Usa realmente AR,WS,TW,Swet y demás estimaciones disponibles6; no es reproducción de los parámetros manuales de Zara.')
    c=deepcopy(base);o=deepcopy(choices);c['primer_orden']['multiplicador_combustible']=1.
    add('primer_orden_sin_6pct',c,o,None,'Sensibilidad al factor adicional de combustible; no se presenta como corrección obligatoria del libro.')
    source=json.loads((folder/'initial_calibrado.json').read_text(encoding='utf-8'))
    sourceopts=json.loads((folder/'opciones_initial_calibrado.json').read_text(encoding='utf-8'))
    source['initial_sizing']['metodo_crucero']='polar_analitica'
    add('initial_polar_analitica',source,sourceopts,None,'Integra exactamente la variación de masa con polar parabólica fija en vez de Breguet a masa media; no modelo CFD.')
    metadata={'fuente_pdf':'C:/Users/<usuario>/Downloads/main_informe_zara-1.pdf','casos':cases,
        'requisitos':{'ocupantes':101,'tripulantes':30,'payload_kg':12785,'equipos_kg':10000,
            'rango_equipos_kg':[8000,12000],'ruta_nmi':5980,'alternativo_nmi':320,'reserva_tiempo_fraccion':.10,
            'espera_min':30,'pista_to_m':2900,'pista_landing_m':2200,'delta_isa_to_k':15,
            'envergadura_m':[65,80],'l_max_m':80,'altura_max_m':24.4,'md2_h':72,'intervalo_aar_h':12,'contactos':5},
        'discrepancias_documentales':['ZaraSwet/S6.0 frente a lecturafigura6~6.3; se mantienen dos casos.',
            'El incremento receptor legado0.0003 no pertenece a la polar de Tabla24. La reproducción documental usa0; los incrementos de misión deben declararse para el diseño operativo.',
            'Tabla24 presenta redondeos de LD/e/CD0; el cálculo usa sus CD0=.0144,e=.742 y AR exacto, no fuerza LD publicado.',
            'El texto p42 menciona masa de aterrizaje para segundo segmento; la Tabla26(.182) corresponde a MTOW. El programa usa beta=1 para TO y.70 para aproximación.',
            'Tabla29 no incluye crew en su fila de vacío con equipos; el programa informa We,crew,equipos y OEW por separado.',
            'RamaA no calculada en el PDF. MD2B parte del combustible MD1 hastaW0; no se usa toda capacidad geométrica si excede MTOW.']}
    metadata['discrepancias_documentales'].append('MD2 verifica también el primer tramo, que ya consumió calentamiento/ascenso: comprobar sólo12.5h desdeW0 no garantiza que sea el tramo de menor reserva.')
    (folder/'requisitos_documento.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    return metadata


def ejecutar(root,out,*,excel=None,graficos=True):
    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    file=root/'datos/casos_zara/requisitos_documento.json'
    metadata=json.loads(file.read_text(encoding='utf-8')) if file.exists() else generar_casos(root)
    from validacion.auditar_historicos_mejorado import auditar
    audit=auditar(root,out/'auditoria_historicos')
    if not audit['cumple']:raise ValueError('La auditoría histórica previa no se satisface')
    summary=[];all_results={};all_cfg={}
    for case in metadata['casos']:
        print('Resolviendo '+case['caso'],flush=True)
        filename=root/case['archivo'];loaded=cargar_entradas(root,base=filename)
        cfg,tables,models,reg,segments,zones,allocation=cargar(root,filename,configuracion=loaded)
        result=resolver(cfg,tables,models,segments,zones,allocation,root)
        destination=out/case['caso'];destination.mkdir(exist_ok=True)
        sources=json.loads((root/'documentacion/FUENTES_PROYECTO.json').read_text(encoding='utf-8-sig'))
        exportar(result,cfg,root,destination,sources)
        completar_informe(result,cfg,root,destination,excel=excel,graficos=graficos)
        expected=case['mtow_publicada_kg'];error=(100*(result['m0_kg']/expected-1)) if expected else None
        summary.append({'caso':case['caso'],'etapa':result['etapa'],'mtow_kg':result['m0_kg'],
            'oew_kg':result['OEW_modelo_kg'],'fuel_kg':result['combustible_kg'],'S_m2':result['S_m2'],
            'b_m':result['b_m'],'tw':result['tw'],'motor_kN':result['empuje_motor_sin_instalar_n']/1000,
            'mtow_publicada_kg':expected,'diferencia_documento_pct':error,
            'balance_cumple':result['comprobaciones_del_balance']['balance_cumple'],
            'nota':case['nota']})
        all_results[case['caso']]=result;all_cfg[case['caso']]=cfg
    result=all_results['initial_calibrado'];cfg=all_cfg['initial_calibrado'];destination=out/'initial_calibrado'
    md2={'Breguet_documento':simular_md2(result,cfg,modelo='documento'),
         'polar_CAS_viraje':simular_md2(result,cfg,modelo='polar')}
    for name,data in md2.items():guardar_json(destination/('MD2_'+name+'.json'),data)
    degraded=simular_md2(result,cfg,modelo='polar',omitir_contacto=1)
    guardar_json(destination/'MD2_contacto1_perdido.json',degraded)
    # Refinamiento de paso independiente, sin redimensionar ni retocar datos.
    fine=simular_md2(result,cfg,modelo='polar',paso_s=30.)
    convergence={'masa_final_delta_kg':fine['combustible_final_kg']-md2['polar_CAS_viraje']['combustible_final_kg'],
        'fuel_recibido_delta_kg':fine['combustible_recibido_kg']-md2['polar_CAS_viraje']['combustible_recibido_kg']}
    guardar_json(destination/'convergencia_MD2.json',convergence)
    completar_informe(result,cfg,root,destination,excel=excel,graficos=graficos,md2=md2)
    guardar_json(out/'RESUMEN_ZARA.json',{'casos':summary,'MD2':{k:{x:v for x,v in d.items() if x!='estados'} for k,d in md2.items()},
        'contacto_perdido':{k:v for k,v in degraded.items() if k not in ('estados','contactos')},
        'convergencia_MD2':convergence,'discrepancias_documentales':metadata['discrepancias_documentales']})
    with (out/'RESUMEN_ZARA.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]),delimiter=';');w.writeheader();w.writerows(summary)
    table='<table><tr><th>Caso</th><th>MTOW [t]</th><th>Fuel [t]</th><th>S [m²]</th><th>b [m]</th><th>Frente al PDF</th></tr>'
    for r in summary:
        table+='<tr><td><a href="'+r['caso']+'/informe_mejorado.html">'+html.escape(r['caso'])+'</a></td>'+''.join('<td>'+str(round(r[k]/(1000 if k in ('mtow_kg','fuel_kg') else 1),3))+'</td>' for k in ('mtow_kg','fuel_kg','S_m2','b_m'))+'<td>'+('—' if r['diferencia_documento_pct'] is None else str(round(r['diferencia_documento_pct'],3))+' %')+'</td></tr>'
    body='<h1>Código_4_MEJORADO · Casos Zara</h1><p>Resultados del programa principal, sin introducir las masas publicadas como objetivos ni ajustar coeficientes para reproducirlas.</p>'+table+'</table>'
    body+='<h2>MD2, mismo avión del initial sizing calibrado</h2><ul>'
    for name,d in md2.items():body+='<li>'+name+': '+str(round(d['combustible_recibido_kg']/1000,2))+' t recibidas; margen tras reserva '+str(round(d['margen_reserva_kg']/1000,2))+' t. Transferencia necesaria, capacidad del cisterna sin verificar.</li>'
    body+='</ul><p><a href="initial_calibrado/informe_mejorado.html">Gráficos de MD2 y análisis por temas</a></p><h2>Discrepancias y límites del documento</h2><ul>'+''.join('<li>'+html.escape(x)+'</li>' for x in metadata['discrepancias_documentales'])+'</ul>'
    body+='<p>La reproducción documental, la comprobación numérica y la validación física son resultados diferentes. Los casos con envergadura menor de65m no satisfacen la envolvente4F elegida. El motor y los consumos calibrados no constituyen un deck real. La cobertura completa y los datos pendientes se detallan en documentacion/.</p>'
    (out/'RESUMEN_ZARA.html').write_text('<!doctype html><meta charset="utf-8"><title>Casos Zara · Código4 mejorado</title><style>body{font:17px/1.6 system-ui;max-width:1150px;margin:40px auto;color:#19354e}td,th{padding:10px;border-bottom:1px solid #ddd;text-align:right}th{background:#183c5a;color:white}td:first-child{text-align:left}a{color:#17609a}</style>'+body,encoding='utf-8')
    print('Casos resueltos: '+str(out/'RESUMEN_ZARA.html'),flush=True)
    return summary
