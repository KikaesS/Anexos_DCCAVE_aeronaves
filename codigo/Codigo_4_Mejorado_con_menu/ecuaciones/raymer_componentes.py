"""Pesos estructurales Raymer, edición sexta (2018), Ecs. 15.25--15.30.

API opt-in independiente del cierre existente::

    calcular_componente('ala', entradas_si, catalogo=None)

Las entradas son SI y explícitas. La implementación convierte kg a lb,
metros a ft (longitud del tren a INCHES), m² a ft² y m/s a KNOTS, aplica
una de seis fórmulas escritas aquí y convierte el resultado lb a kg.
No ejecuta strings del CSV y no añade motores, equipos, asientos o cabina.

``masa_diseno_kg`` representa Wdg, peso de diseño de vuelo, que el llamador
debe elegir; no se sustituye automáticamente por MTOW. ``nz_ultimo`` y
``nl_ultimo`` ya son factores últimos: no se aplica 1.5 silenciosamente.
Los coeficientes y exponentes se leen del CSV editable de esta edición.
El capítulo15 no proporciona intervalos numéricos de validación para todas
estas ecuaciones. Aplicarlas no valida físicamente una aeronave nueva.
"""
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TABLE='component_weights_transport.csv'
KG_PER_LB=.45359237
M_PER_FT=.3048
M_PER_IN=.0254
M_S_PER_KNOT=1852./3600.
COMPONENTES={
    'ala':('wing','15.25',574),
    'cola_horizontal':('horizontal_tail','15.26',574),
    'cola_vertical':('vertical_tail','15.27',574),
    'fuselaje':('fuselage','15.28',574),
    'tren_principal':('main_landing_gear','15.29',574),
    'tren_morro':('nose_landing_gear','15.30',575),
}


def cargar_catalogo(carpeta=None):
    """Carga exclusivamente edición6; carpeta alternativa para calibrar copias.

    El catálogo devuelto contiene ``edicion``, ``filas`` y ``fuente``.
    También se admite el catálogo general de raymer.py, si éste contiene
    la tabla ``edicion_6/component_weights_transport.csv`` en ``_filas``.
    """
    folder=Path(carpeta) if carpeta is not None else ROOT/'datos/raymer/edicion_6'
    registry=json.loads((folder/'registry.json').read_text(encoding='utf-8-sig'))
    if registry.get('edicion')!=6 or registry.get('anio')!=2018:
        raise ValueError('Pesos por componentes requieren Raymer edición6 (2018)')
    path=folder/TABLE
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f,delimiter=';'))
    verified=next((r.get('sha256_csv_original') for r in registry['correlaciones'] if r.get('archivo_csv')==TABLE),None)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    return {'edicion':6,'filas':rows,'fuente':{
        'source_id':registry['source_id'],'edicion':6,'anio':2018,
        'titulo':registry['titulo'],'autor':registry['autor'],'isbn':registry['isbn'],
        'archivo_pdf':registry['archivo_fuente'],'sha256_pdf':registry['sha256_fuente'],
        'archivo_coeficientes':str(path.resolve()),'sha256_coeficientes':digest,
        'sha256_coeficientes_original':verified,'variante_usuario':verified is None or digest!=verified,
    }}


def _filas_fuente(catalogo):
    cat=cargar_catalogo() if catalogo is None else catalogo
    if not isinstance(cat,dict):
        raise ValueError('Catálogo de componentes debe ser un diccionario cargado')
    if 'filas' in cat:
        if cat.get('edicion')!=6:
            raise ValueError('No mezclar ediciones: componentes sólo Raymer6')
        return cat['filas'],dict(cat.get('fuente',{}))
    # Adaptador para el catálogo general; clave explícita de la edición6.
    key='edicion_6/'+TABLE
    rows=cat.get('_filas',{}).get(key)
    if rows is None:
        raise ValueError('El catálogo no contiene '+key)
    edition=cat.get('ediciones',{}).get('edicion_6',{})
    source=edition.get('fuente',{})
    return rows,dict(source) if isinstance(source,dict) else {'referencia':source}


def _numero(value,key):
    try:
        result=float(value)
    except (TypeError,ValueError) as exc:
        raise ValueError('Falta entrada/coeficiente numérico: '+key) from exc
    if not math.isfinite(result):
        raise ValueError('Entrada/coeficiente no finito: '+key)
    return result


def calcular_componente(id,entradas,catalogo=None):
    """Devuelve masa_kg, fuente, fórmula, entradas usadas y advertencias.

    No hay valores geométricos, cargas ni factores K implícitos. Los factores
    normales K=1 del libro pueden proporcionarse explícitamente. ``catalogo``
    permite editar coeficientes sin ejecutar el campo documental formula_text.
    Sólo se admiten los identificadores de ``COMPONENTES``.
    """
    if id not in COMPONENTES:
        raise ValueError('Componente Raymer no admitido: '+str(id))
    if not isinstance(entradas,dict):
        raise ValueError('Entradas de componente deben ser un diccionario SI')
    component,equation,page=COMPONENTES[id]
    rows,source=_filas_fuente(catalogo)
    matches=[r for r in rows if r.get('component')==component and str(r.get('equation'))==equation]
    if len(matches)!=1:
        raise ValueError('Se requiere una fila única de '+component+' Eq'+equation)
    row=matches[0]
    if row.get('aircraft_class')!='cargo_transport' or row.get('source_id')!='raymer_6_2018':
        raise ValueError('Fila fuera de la clase cargo/transport o de Raymer6')
    used={}
    british={}
    warnings=['Estimación estadística para aeronaves cargo/transporte convencionales; requiere contraste/calibración con aeronaves semejantes.']
    if source.get('variante_usuario'):
        warnings.append('Tabla de componentes modificada respecto a transcripción verificada, o sin hash original; variante del usuario')

    def value(key,zero=False):
        x=_numero(entradas.get(key),key)
        if x<0 or (x==0 and not zero):
            raise ValueError(key+' debe ser '+('no negativo' if zero else 'positivo'))
        used[key]=x
        return x

    def mass(key,symbol):
        x=value(key)/KG_PER_LB
        british[symbol]=x
        return x

    def length(key,symbol,inches=False):
        x=value(key)/(M_PER_IN if inches else M_PER_FT)
        british[symbol]=x
        return x

    def area(key,symbol):
        x=value(key)/M_PER_FT**2
        british[symbol]=x
        return x

    def number(key,symbol=None,zero=False):
        x=value(key,zero)
        british[symbol or key]=x
        return x

    def count(key,symbol):
        x=number(key,symbol)
        if not x.is_integer():
            raise ValueError(key+' debe ser un recuento entero')
        return x

    def sweep(key,symbol):
        x=_numero(entradas.get(key),key)
        if not -90<x<90:
            raise ValueError(key+' requiere coseno positivo (-90,90 grados)')
        used[key]=x
        british[symbol+'_deg']=x
        return math.radians(x)

    def coeff(key):
        return _numero(row.get(key),key)

    def thickness():
        x=number('espesor_relativo_raiz','tc_root')
        if x>=1:
            raise ValueError('Espesor relativo raíz debe ser menor que1')
        return x

    a=coeff('A')
    if id=='ala':
        w=mass('masa_diseno_kg','Wdg');nz=number('nz_ultimo','Nz')
        s=area('superficie_m2','Sw');ar=number('ar','AR');tc=thickness()
        taper=number('taper','taper');angle=sweep('flecha_cuarto_deg','sweep_quarter')
        controls=area('area_control_m2','Scsw')
        if controls>s:
            raise ValueError('Área de control alar no puede superar área del ala')
        weight=a*(w*nz)**coeff('wdg_nz_exponent')*s**coeff('sw_exponent')*ar**coeff('ar_exponent')*tc**coeff('tc_root_exponent')*(1+taper)**coeff('one_plus_taper_exponent')*math.cos(angle)**coeff('cos_sweep_exponent')*controls**coeff('scsw_exponent')
    elif id=='fuselaje':
        w=mass('masa_diseno_kg','Wdg');nz=number('nz_ultimo','Nz')
        l=length('longitud_estructural_m','L');s=area('superficie_mojada_m2','Sf')
        depth=length('profundidad_estructural_m','D');span=length('envergadura_m','Bw')
        taper=number('taper_ala','taper');angle=sweep('flecha_ala_cuarto_deg','sweep_quarter')
        kdoor=number('kdoor','Kdoor');klg=number('klg','Klg')
        kws=coeff('kws_coefficient')*(1+2*taper)/(1+taper)*(span/l)*math.tan(angle)
        if 1+kws<=0:
            raise ValueError('Factor1+Kws de fuselaje no positivo; revisar geometría/dominio')
        british['Kws']=kws
        weight=a*kdoor*klg*(w*nz)**coeff('wdg_nz_exponent')*l**coeff('l_exponent')*s**coeff('sf_exponent')*(1+kws)**coeff('one_plus_kws_exponent')*(l/depth)**coeff('fineness_exponent')
    elif id=='cola_horizontal':
        w=mass('masa_diseno_kg','Wdg');nz=number('nz_ultimo','Nz')
        width=length('ancho_fuselaje_m','Fw');span=length('envergadura_m','Bh')
        s=area('superficie_m2','Sht');arm=length('brazo_m','Lt')
        ky=length('radio_giro_cabeceo_m','Ky');angle=sweep('flecha_cuarto_deg','sweep_ht')
        ar=number('ar','Ah');elevator=area('area_elevador_m2','Se');kuht=number('kuht','Kuht')
        if elevator>s:
            raise ValueError('Área de elevador no puede superar área de cola horizontal')
        weight=a*kuht*(1+width/span)**coeff('width_span_ratio_exponent')*w**coeff('wdg_exponent')*nz**coeff('nz_exponent')*s**coeff('sht_exponent')*arm**coeff('lt_exponent')*ky**coeff('ky_exponent')*math.cos(angle)**coeff('cos_sweep_exponent')*ar**coeff('ah_exponent')*(1+elevator/s)**coeff('elevator_ratio_exponent')
    elif id=='cola_vertical':
        w=mass('masa_diseno_kg','Wdg');nz=number('nz_ultimo','Nz')
        ratio=number('altura_ht_sobre_hv','Ht/Hv',zero=True)
        s=area('superficie_m2','Svt');arm=length('brazo_m','Lt')
        kz=length('radio_giro_guinada_m','Kz');angle=sweep('flecha_cuarto_deg','sweep_vt')
        ar=number('ar','Av');tc=thickness()
        weight=a*(1+ratio)**coeff('ht_hv_exponent')*w**coeff('wdg_exponent')*nz**coeff('nz_exponent')*arm**coeff('lt_exponent')*s**coeff('svt_exponent')*kz**coeff('kz_exponent')*math.cos(angle)**coeff('cos_sweep_exponent')*ar**coeff('av_exponent')*tc**coeff('tc_root_exponent')
    elif id=='tren_principal':
        w=mass('masa_aterrizaje_kg','Wl');nl=number('nl_ultimo','Nl')
        l=length('longitud_extendida_m','Lm',inches=True)
        wheels=count('numero_ruedas','Nmw');struts=count('numero_amortiguadores','Nmss')
        speed=value('velocidad_stall_m_s')/M_S_PER_KNOT;british['Vstall']=speed
        kmp=number('kmp','Kmp')
        weight=a*kmp*w**coeff('wl_exponent')*nl**coeff('nl_exponent')*l**coeff('lm_exponent')*wheels**coeff('nmw_exponent')*struts**coeff('nmss_exponent')*speed**coeff('vstall_exponent')
    else: # tren_morro
        w=mass('masa_aterrizaje_kg','Wl');nl=number('nl_ultimo','Nl')
        l=length('longitud_extendida_m','Ln',inches=True)
        wheels=count('numero_ruedas','Nnw');knp=number('knp','Knp')
        weight=a*knp*w**coeff('wl_exponent')*nl**coeff('nl_exponent')*l**coeff('ln_exponent')*wheels**coeff('nnw_exponent')
    kg=weight*KG_PER_LB
    if not math.isfinite(kg) or kg<=0:
        raise ValueError('Peso calculado no positivo/finito; revisar entradas/coeficientes')
    row_hash=hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()
    source.update(edicion=6,anio=2018,book_page=page,pdf_page=page+30,equation=equation,
        source_id='raymer_6_2018',sha256_fila_aplicada=row_hash)
    return dict(masa_kg=kg,fuente=source,formula={'id':'raymer6_transport_'+component,'equation':equation,
        'coefficient_A':a,'expression_after_A':row.get('formula_text',''),'fila_coeficientes':dict(row)},
        entradas_usadas=used,advertencias=warnings,entradas_britanicas=british,resultado_lb=weight,
        convencion_unidades={'masa':'lb','longitudes':'ft, EXCEPTO tren Lm/Ln inches','areas':'ft2','velocidad_stall':'knots'})
