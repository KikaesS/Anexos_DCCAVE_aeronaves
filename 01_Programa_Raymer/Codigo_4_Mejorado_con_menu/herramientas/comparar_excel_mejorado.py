"""Compara la hoja aportada con la salida real y con un banco armonizado.

El banco no calibra la aeronave: selecciona Loftin, agrupa sus fases y
normaliza c/L/D de espera para comprobar únicamente las ecuaciones comunes.
"""
from pathlib import Path
from copy import deepcopy
import csv, hashlib, html, json, math
from ecuaciones.excel_hoja import LibroExcel
from ecuaciones.first_order import first_order
from ecuaciones.atmosfera import G

S1='1.) Preliminary Sizing I';S2='2.) Max. Glide Ratio in Cruise';S3='3.) Preliminary Sizing II'


def comparar(root,cfg,result,path,out=None):
    book=LibroExcel(path)
    if any(s not in book.sheets for s in (S1,S2,S3)):
        raise ValueError('Este adaptador requiere las tres hojas originales A-C_Preliminary_Sizing; no identifica otros libros por posición')
    baseline=book.verificar_cache_original()
    if baseline['coinciden']!=baseline['total']:
        raise ValueError('El libro tiene valores guardados no reproducibles por sus fórmulas; revisar caché/versión antes de comparar')
    a=cfg['aerodinamica'];m=cfg['mision'];opt=cfg.get('primer_orden',{})
    mass=result.get('m0_kg',result.get('mtow_kg'))
    if mass is None:raise ValueError('Resultado sin masa de referencia')
    point=result.get('punto_diseno',{})
    tw=result.get('tw',point.get('tw'));ws=result.get('ws_n_m2',point.get('ws_n_m2'))
    if tw is None or ws is None:raise ValueError('Resultado sin T/W o W/S para el contraste')
    ld=result.get('ld_max')
    polar=result.get('polar_crucero_final',{})
    if ld is None:ld=1/(2*math.sqrt(polar['cd0']*polar['k']))
    cd=result.get('cd0_base_limpia',polar.get('cd0'))
    k=result.get('k',polar.get('k'));e=1/(math.pi*a['ar']*k)
    speed=result.get('velocidad_crucero_m_s',opt.get('velocidad_crucero_m_s'))
    if speed is None:
        from ecuaciones.atmosfera import isa
        speed=m['mach_crucero']*isa(opt.get('altitud_crucero_m',10668))['a_m_s']
    ct=result.get('tsfc_crucero_h_inv')
    source_ct='salida de sizing'
    if ct is None:
        states=[s for s in result.get('mision',{}).get('estados_trayectoria',[]) if s.get('tipo')=='crucero']
        if not states:raise ValueError('Comparación integrada requiere al menos un estado de crucero con TSFC evaluada')
        ct=states[0]['tsfc_h_inv'];source_ct='primer estado real de crucero; una celda del Excel no reproduce variación de TSFC de toda la misión'
    from ecuaciones.convenciones_mision import alcance_preliminar
    payload=cfg['masas']['payload_kg'];nominal=alcance_preliminar(m)['principal_equivalente_nmi']
    changes={(S1,'C49'):a['ar'],(S1,'C59'):cfg['propulsion']['numero_motores'],
        (S2,'C25'):ld,(S3,'C9'):e,(S3,'C12'):m['mach_crucero'],(S3,'C16'):G,
        (S3,'C43'):ws/G,(S3,'C44'):tw,(S3,'C47'):opt.get('altitud_crucero_m',10668),
        (S3,'C52'):speed,(S3,'C55'):nominal,(S3,'C57'):m.get('alternativo_nmi',0.),
        (S3,'C59'):'no',(S3,'C61'):0.,(S3,'C64'):ct/(3600*G),(S3,'C70'):m.get('espera_min',30.)*60,
        (S3,'C95'):0,(S3,'C96'):payload}
    sheet=book.evaluar(changes)
    values={name:sheet.cell(S3,cell) for name,cell in {'mtow_kg':'C99','oew_kg':'C101','fuel_kg':'C102','S_m2':'C103','T_instalado_n':'C104'}.items()}
    bench=deepcopy(cfg);bench['masas'].update(tripulantes=0,payload_kg=payload,
        interior_vvip_adicional_kg=0.,sistemas_adicionales_kg=0.,redundancia_adicional_kg=0.,
        factor_tecnologia_oew=1.,margen_integracion_fraccion_oew_final=0.)
    bench['mision'].update(alcance_total_destino_nmi=sheet.cell(S3,'C55'),
        alternativo_nmi=sheet.cell(S3,'C63')/1852,espera_min=sheet.cell(S3,'C70')/60,
        contingencia_fraccion_trip=0.,reserva_final_kg=0.)
    bench['mision'].pop('alcance_nominal_destino_nmi',None)
    bench['mision'].pop('reserva_tiempo_fraccion',None)
    bench['propulsion'].update(modo_empuje='dimensionado',eta_instalacion_sl=1.)
    wet=6. # Sólo factoriza el CD0 suministrado; no es una estimación Swet.
    bench['_opciones_estimacion']={'activo':True,'edicion':'edicion_6','clase':'jet_transport',
        'entradas':{'mach_max':.9},'parametros':{
            'aerodinamica.ar':{'modo':'manual','valor':a['ar']},
            'aerodinamica.swet_s':{'modo':'manual','valor':wet},
            'aerodinamica.cfe':{'modo':'manual','valor':sheet.cell(S3,'C10')/wet},
            'aerodinamica.ld_max':{'modo':'manual','valor':sheet.cell(S3,'C7')},
            'seleccion.tw_min':{'modo':'manual','valor':tw},
            'seleccion.ws_objetivo_n_m2':{'modo':'manual','valor':ws},
            'masas.fraccion_vacio':{'modo':'manual','valor':sheet.cell(S3,'C88')},
            'masas.vacio_sin_crew_kg':{'modo':'modelo_actual'}},'componentes':{}}
    factor=math.sqrt(3)/2
    bench['primer_orden']={'metodo_vacio':'selector','reservas':'explicitas',
        'velocidad_crucero_m_s':speed,'factor_ld_crucero':factor,'tsfc_crucero_h_inv':ct,
        'tsfc_espera_h_inv':ct/factor,'fraccion_start':.995,
        'fraccion_ascenso':.98**2,'fraccion_aterrizaje':.99**2*.992,'fraccion_descenso':1.,
        'semilla_m0_kg':300000.,'relajacion':1.,'tolerancia_relativa':1e-12}
    denominator=1-sheet.cell(S3,'C86')-sheet.cell(S3,'C90')
    native=first_order(root,bench,[]) if denominator>0 else None
    observed={'mtow_kg':mass,'oew_kg':result.get('OEW_modelo_kg',result.get('pesos',{}).get('oew_vvip_kg')),
        'fuel_kg':result.get('combustible_kg',result.get('mision',{}).get('combustible_vuelo_kg')),
        'S_m2':result.get('S_m2',result.get('geometria',{}).get('ala',{}).get('superficie_m2')),
        'T_instalado_n':tw*mass*G}
    controlled=({'mtow_kg':native['m0_kg'],'oew_kg':native['OEW_modelo_kg'],'fuel_kg':native['combustible_kg'],
                'S_m2':native['S_m2'],'T_instalado_n':native['empuje_total_neto_n']} if native else {k:None for k in values})
    def rows(other):return [{'magnitud':k,'excel':v,'codigo':other[k],
        'diferencia':other[k]-v if other[k] is not None else None,
        'diferencia_pct':100*(other[k]/v-1) if other[k] is not None else None} for k,v in values.items()]
    report={'fuente':str(book.path),'sha256':book.sha256,'formulas_originales_verificadas':baseline['total'],
        'origen_tsfc':source_ct,'entradas_excel':[{'hoja':s,'celda':c,'valor':v} for (s,c),v in changes.items()],
        'comparacion_modelos_distintos':rows(observed),'equivalencia_ecuaciones_comunes':rows(controlled),
        'equivalencia_cumple':all(abs(controlled[k]-v)<max(.001,1e-8*abs(v)) for k,v in values.items()) if native else None,
        'balance_excel_admisible':denominator>0,'denominador_loftin':denominator,
        'diagnostico':('Banco armonizado calculado.' if native else 'Loftin + combustible >=1: la hoja devuelve masa negativa/no física. El solver no se fuerza a reproducir un avión imposible.'),
        'limitaciones':['El libro original usa Loftin; el modelo seleccionado puede usar Raymer o componentes.',
            'El banco conserva vacío Loftin sin crew/equipos adicionales; no valida la predicción VVIP.',
            'T/W, W/S y aerodinámica son entradas comunes; no se compara la selección automática del matching.',
            'c_espera_efectivo=c_crucero/(sqrt(3)/2) conserva c/L/D; no representa el motor físico.',
            'Espera nativa del libro=30min internacional. No se añade otra vez la contingencia como distancia.',
            'No es ejecución nativa de Microsoft Excel. Ninguna fórmula o archivo de entrada se modifica.'],
        'original_intacto':hashlib.sha256(book.path.read_bytes()).hexdigest()==book.sha256}
    if out:
        out=Path(out);out.mkdir(parents=True,exist_ok=True)
        (out/'comparacion_excel.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        with (out/'entradas_excel.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['hoja','celda','valor'],delimiter=';');w.writeheader();w.writerows(report['entradas_excel'])
        text='<h1>Comparación con las fórmulas del Excel</h1><p>'+html.escape(report['diagnostico'])+'</p>'
        for title,key in [('Modelos seleccionados: las diferencias no son un error algebraico','comparacion_modelos_distintos'),('Banco armonizado de ecuaciones comunes','equivalencia_ecuaciones_comunes')]:
            text+='<h2>'+title+'</h2><table><tr><th>Magnitud</th><th>Excel</th><th>Programa</th><th>Diferencia %</th></tr>'
            for r in report[key]:text+='<tr>'+''.join('<td>'+html.escape(str(r[c]))+'</td>' for c in ('magnitud','excel','codigo','diferencia_pct'))+'</tr>'
            text+='</table>'
        text+='<ul>'+''.join('<li>'+html.escape(x)+'</li>' for x in report['limitaciones'])+'</ul>'
        (out/'comparacion_excel.html').write_text('<!doctype html><meta charset="utf-8"><style>body{font:17px system-ui;max-width:1100px;margin:40px auto}td,th{padding:9px;border-bottom:1px solid #ddd}th{background:#173b5a;color:white}</style>'+text,encoding='utf-8')
    return report
