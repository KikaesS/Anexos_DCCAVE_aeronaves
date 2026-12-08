"""Resumen del prelayout del apunte Raymer V4; hipótesis editables, no CAD.

No deduce CLmax de un área de flap ni autoridad de control de estas áreas.
Los bloques DATCOM, estabilidad y control conservan sus entradas específicas.
"""
import math


def resumir_geometria(cfg,geometry,zonas):
    wing=geometry['ala'];tail=geometry['empenajes'];fus=geometry['fuselaje']
    opt=cfg.get('initial_sizing',{}).get('geometria_preliminar',{})
    s=wing['superficie_m2'];lf=fus['longitud_m'];d=fus['diametro_equivalente_m']
    wet=sum(x['superficie_mojada_m2'] for x in [wing,fus,*geometry['superficies_detalle'].values()])+geometry['nacelas']['superficie_mojada_total_m2']
    controls={}
    for name,key,base in [('alerones','fraccion_alerones_s',s),('elevador','fraccion_elevador_sh',tail['horizontal_m2']),('timon','fraccion_timon_sv',tail['vertical_m2'])]:
        if key in opt:
            f=opt[key]
            if not isinstance(f,(int,float)) or not math.isfinite(f) or not 0<f<1:
                raise ValueError(key+' debe ser una fracción finita en (0,1)')
            controls[name]={'estado':'estimado_por_fraccion','fraccion':f,'superficie_base_m2':base,'superficie_m2':f*base}
        else:controls[name]={'estado':'pendiente','dato_requerido':'initial_sizing.geometria_preliminar.'+key}
    cabin={'zonas':zonas,'longitud_zonas_m':sum(float(z['longitud_m']) for z in zonas),
           'longitud_adoptada_m':fus['longitud_cabina_m'],'diametro_adoptado_m':d}
    data=opt.get('cabina')
    if data:
        # Disposición en planta: ancho máximo requerido entre las clases.
        rows=[];widths=[]
        for c in data['clases']:
            pax,seats,pitch,width=c['pasajeros'],c['asientos_por_fila'],c['pitch_m'],c['ancho_asiento_m']
            if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0 for v in (pax,seats,pitch,width)) or pax!=int(pax) or seats!=int(seats):
                raise ValueError('Clase LOPA requiere pasajeros/asientos enteros positivos y dimensiones positivas')
            nr=math.ceil(pax/seats)
            rows.append({'clase':c.get('nombre','clase'),'pasajeros':pax,'filas':nr,'plazas':nr*seats,'longitud_m':nr*pitch})
            widths.append(seats*width)
        for key in ('ancho_pasillos_total_m','holguras_total_m','espesor_estructura_total_m','longitud_servicios_m'):
            if not math.isfinite(data[key]) or data[key]<0:raise ValueError('LOPA '+key+' requiere valor no negativo finito')
        diameter=min_width=max(widths)+data['ancho_pasillos_total_m']+data['holguras_total_m']
        diameter+=data['espesor_estructura_total_m']
        length=sum(r['longitud_m'] for r in rows)+data['longitud_servicios_m']
        cabin.update(clases=rows,ancho_interior_minimo_m=min_width,diametro_minimo_geometrico_m=diameter,
            longitud_lopa_m=length,cumple_ancho=d>=diameter,cumple_longitud=fus['longitud_cabina_m']+1e-8>=length,
            nota='Sección y longitudes rectangulares aproximadas; contenedor, evacuación, curvatura y pasillos requieren layout detallado.')
    return {'ala':wing,'fuselaje':fus,'empenajes':tail,'finura_fuselaje':lf/d,
        'superficie_mojada_total_m2':wet,'swet_s_geometrico':wet/s,'superficies_mando':controls,'cabina':cabin,
        'fuente':'Dimensionamiento_preliminar_aeronave_Raymer_V4 (1).pdf, pp impresas13-16 y notas19-20',
        'limites':['Áreas de mando conceptuales según fracciones adoptadas; no validan eficacia ni dimensionan bisagras.',
            'CLmax es una entrada/estimación independiente: falta verificar el sistema de hipersustentación.',
            'Los volúmenes de cola no sustituyen estabilidad, trim ni control OEI.']}
