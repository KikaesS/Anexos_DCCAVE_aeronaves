"""Correlaciones Raymer trazables, con tablas editables y ediciones aisladas.

Las fórmulas son explícitas: ningún CSV/JSON se ejecuta como código. Un rango
recomendado, una curva publicada y un ajuste de puntos tienen etiquetas
distintas. No se rellena una edición con datos de otra.
"""
from copy import deepcopy
import csv
import hashlib
import json
import math
from pathlib import Path

KG_LB = 2.2046226218487757
N_M2_PSF = 47.88025898033584
FT_M = .3048
ROOT = Path(__file__).resolve().parents[1]


def cargar_catalogo(root=None):
    folder = Path(root or ROOT)/'datos/raymer'
    result = json.loads((folder/'catalogo.json').read_text(encoding='utf-8-sig'))
    result['_raiz'] = str(folder.resolve())
    result['_filas'] = {}
    result['_avisos_datos'] = {}
    for edition in result['ediciones'].values():
        for spec in edition['correlaciones'].values():
            name = spec.get('archivo_csv')
            if name and name not in result['_filas']:
                path = (folder/name).resolve()
                if not path.is_relative_to(folder.resolve()):
                    raise ValueError('Tabla Raymer fuera de su carpeta')
                with path.open(encoding='utf-8-sig', newline='') as f:
                    result['_filas'][name] = list(csv.DictReader(f, delimiter=';'))
                digest=hashlib.sha256(path.read_bytes()).hexdigest()
                expected=spec.get('sha256_csv_original')
                result['_avisos_datos'][name]=[] if not expected or digest==expected else ['Tabla modificada respecto a la transcripción verificada; los coeficientes actuales son una variante del usuario']
    return result


def _number(value, label):
    try:
        x = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('Dato Raymer no numérico: '+label) from exc
    if not math.isfinite(x):
        raise ValueError('Dato Raymer no finito: '+label)
    return x


def _positive(inputs, key):
    value = _number(inputs.get(key), key)
    if value <= 0:
        raise ValueError('Raymer requiere '+key+' positivo')
    return value


def _row(spec, cls, catalog):
    if not spec.get('archivo_csv'):
        return spec.get('coeficientes', {})
    rows = catalog['_filas'][spec['archivo_csv']]
    column = spec.get('columna_clase', 'aircraft_class')
    aliases = spec.get('alias_clases', {})
    cls = aliases.get(cls, cls)
    matches = [r for r in rows if r.get(column) == cls and all(r.get(k)==v for k,v in spec.get('filtro',{}).items())]
    if len(matches) != 1:
        raise ValueError(f'Raymer: {spec.get("id",spec["formula_id"])} no tiene una fila única para {cls}')
    return matches[0]


def _coefficient(row, spec, key, default=None):
    column = spec.get('columnas', {}).get(key, key)
    value = row.get(column)
    if value in (None, ''):
        if default is not None:
            return default
        raise ValueError('Falta coeficiente '+column+' en tabla Raymer')
    return _number(value, column)


def flecha_borde_ataque_deg(ar, taper, quarter_sweep_deg):
    if ar <= 0 or not 0 < taper <= 1 or not 0 <= quarter_sweep_deg < 75:
        raise ValueError('Geometría no válida para convertir la flecha')
    return math.degrees(math.atan(math.tan(math.radians(quarter_sweep_deg))+(1-taper)/(ar*(1+taper))))


def _fit(points, method):
    if len(points) < 3:
        raise ValueError('Se necesitan al menos tres puntos para el ajuste histórico')
    if method == 'potencial':
        if any(min(x,y)<=0 for x,y in points):
            raise ValueError('Ajuste log-log requiere puntos positivos')
        xs,ys=zip(*[(math.log(x),math.log(y)) for x,y in points])
    elif method == 'exponencial':
        if any(y<=0 for x,y in points):
            raise ValueError('Ajuste exponencial requiere Y positiva')
        xs,ys=zip(*[(x,math.log(y)) for x,y in points])
    elif method == 'coseno':
        xs,ys=zip(*[(math.cos(math.radians(x)),y) for x,y in points])
    elif method == 'lineal':
        xs,ys=zip(*points)
    else:
        raise ValueError('Ajuste de puntos Raymer no admitido: '+method)
    mx,my=sum(xs)/len(xs),sum(ys)/len(ys)
    den=sum((x-mx)**2 for x in xs)
    if den<=0:
        raise ValueError('Puntos históricos sin variación en X')
    b=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/den
    a=my-b*mx
    sst=sum((y-my)**2 for y in ys)
    sse=sum((a+b*x-y)**2 for x,y in zip(xs,ys))
    return (math.exp(a) if method in ('potencial','exponencial') else a),b,1-sse/sst if sst else None


def estimar(id, entradas, edicion='edicion_6', clase='jet_transport', catalogo=None):
    """Devuelve valor, método, convención, fuente y avisos de UNA edición.

    Entradas canónicas SI: mtow_kg, ar, tw, ws_n_m2, mach_max,
    mach_crucero, sweep_le_deg, swet_s, e, cfe, clmax_perfil.
    Un valor imposible se rechaza: no se recorta para hacer pasar el diseño.
    """
    cat = catalogo if catalogo is not None else cargar_catalogo()
    edition = cat['ediciones'].get(edicion)
    if edition is None:
        raise ValueError('Edición Raymer desconocida: '+edicion)
    spec = edition['correlaciones'].get(id)
    if spec is None:
        raise ValueError(f'{id} no está documentado en {edicion}; seleccionar manual u otra edición explícitamente')
    method=spec['formula_id']
    row=_row(spec,clase,cat) if method not in ('ajuste_puntos','high_lift_complete') else {}
    coef=lambda key,default=None:_coefficient(row,spec,key,default)
    warnings=list(cat.get('_avisos_datos',{}).get(spec.get('archivo_csv'),[]))
    inputs=dict(entradas)
    kvs=_number(inputs.get('kvs',1.),'kvs')
    if kvs not in (1.,1.04):
        raise ValueError('Kvs Raymer debe ser 1 (fija) o 1.04 (variable)')
    details={}
    if method=='empty_basic':
        m=_positive(inputs,'mtow_kg')
        value=coef('a_mks')*m**coef('C')*kvs
        details.update(convencion='We excluye tripulación, payload y combustible',unidad_peso_formula='kg')
    elif method in ('empty_refined_v6','empty_refined_v7'):
        w=_positive(inputs,'mtow_kg')*KG_LB
        ws=_positive(inputs,'ws_n_m2')/N_M2_PSF
        product=w**coef('C1')*_positive(inputs,'ar')**coef('C2')*_positive(inputs,'tw')**coef('C3')*ws**coef('C4')*_positive(inputs,'mach_max')**coef('C5')
        value=(coef('a')+coef('b')*product)*kvs if method=='empty_refined_v6' else coef('a')*product*kvs
        details.update(convencion='We excluye tripulación, payload y combustible',unidad_peso_formula='lb',unidad_carga_alar_formula='lb/ft²',peso_formula=w,carga_alar_formula=ws)
    elif method in ('aspect_ratio_mach','thrust_weight_mach'):
        if method=='aspect_ratio_mach' and row.get('valor_min') not in (None,''):
            lo,hi=coef('valor_min'),coef('valor_max')
            fraction=_number(inputs.get('posicion_rango',.5),'posicion_rango')
            if not 0<=fraction<=1 or lo>hi:
                raise ValueError('Posición/rango de AR histórico inválido')
            value=lo+(hi-lo)*fraction
            details.update(rango_recomendado=[lo,hi],posicion_rango=fraction,
                           nota='Rango publicado para transporte; no es una regresión ajustada a sus extremos')
        elif method=='aspect_ratio_mach' and row.get('valor') not in (None,''):
            value=coef('valor')
        else:
            value=coef('a')*_positive(inputs,spec.get('entrada_mach','mach_max'))**coef('C')
    elif method=='length_power_mach':
        value=coef('a_mks')*_positive(inputs,'mtow_kg')**coef('C1')*_positive(inputs,'mach_max')**coef('C2',0.)
    elif method=='class_constant':
        value=coef('valor')*spec.get('factor_conversion',1.)
        if id=='rugosidad' and row.get('k_ft'):
            converted=float(row['k_ft'])*FT_M
            if abs(value-converted)>max(1e-12,.02*converted):
                if not inputs.get('usar_conversion_fps',False):
                    raise ValueError('Rugosidad impresa FPS/MKS inconsistente; revisar fuente o elegir usar_conversion_fps explícitamente')
                value=converted
                warnings.append('Rugosidad: conversión FPS elegida explícitamente ante discrepancia métrica impresa')
    elif method=='class_range':
        lo,hi=coef('valor_min'),coef('valor_max')
        fraction=_number(inputs.get('posicion_rango',.5),'posicion_rango')
        if not 0<=fraction<=1 or lo>hi:
            raise ValueError('Rango histórico o posición de selección inválidos')
        value=lo+(hi-lo)*fraction
        details.update(rango_recomendado=[lo,hi],posicion_rango=fraction)
    elif method=='ld_wetted':
        k=_positive(inputs,'k_ld') if inputs.get('usar_k_ld_manual',False) else coef('k_ld')
        value=k*math.sqrt(_positive(inputs,'ar')/_positive(inputs,'swet_s'))
        details.update(k_ld_usado=k, convencion='L/D máximo de estimación inicial; no L/D al CL real ni a todo Mach')
        if edicion=='edicion_7' and not inputs.get('usar_k_ld_manual',False):
            warnings.append('KLD=15.5 procede de una cita del apunte adaptado, no de una tabla completa verificada de edición 7')
    elif method=='form_factor_ala':
        tc=_positive(inputs,'espesor_relativo')
        xp=_positive(inputs,'x_c_espesor_maximo')
        mach=_positive(inputs,'mach_estado')
        if mach>=1:
            raise ValueError('Factor de forma Raymer sólo subsonico; no usar en Mach >=1')
        if inputs.get('mach_divergencia_resistencia') is not None:
            if mach>=_positive(inputs,'mach_divergencia_resistencia'):
                raise ValueError('Factor de forma por encima del Mach de divergencia de resistencia')
        else:
            warnings.append('Factor de forma válido hasta Mach de divergencia; este límite no se ha determinado en el modelo')
        if not 0<xp<1 or not 0<tc<.5:
            raise ValueError('Factor de forma: x/c y t/c fuera del dominio geométrico')
        sweep=inputs.get('sweep_max_thickness_deg')
        if sweep is None:
            ar=_positive(inputs,'ar'); taper=_positive(inputs,'taper')
            quarter=_number(inputs.get('sweep_deg'),'sweep_deg')
            sweep=math.degrees(math.atan(math.tan(math.radians(quarter))-4*(xp-.25)*(1-taper)/(ar*(1+taper))))
            details['flecha_espesor_maximo_calculada_deg']=sweep
        sweep=_number(sweep,'sweep_max_thickness_deg')
        if not 0<=sweep<75:
            raise ValueError('Factor de forma de ala fuera del dominio de flecha')
        value=(1+coef('coefficient_thickness')/xp*tc+coef('thickness_power_coefficient')*tc**coef('thickness_power'))*coef('mach_coefficient')*mach**coef('mach_exponent')*math.cos(math.radians(sweep))**coef('cos_exponent')
    elif method in ('form_factor_fuselaje','form_factor_nacela'):
        ratio=_positive(inputs,'finura')
        value=coef('constant')+coef('f_inverse_coefficient')*ratio**coef('f_inverse_exponent')+coef('f_coefficient',0.)*ratio
    elif method=='cf_laminar':
        value=coef('coefficient')*_positive(inputs,'reynolds')**coef('re_exponent')
    elif method=='reynolds_cutoff':
        ratio=_positive(inputs,'longitud_m')/_positive(inputs,'rugosidad_m')
        exponent=coef('mach_exponent')
        mach=_positive(inputs,'mach_estado') if exponent else 1.
        value=coef('coefficient')*ratio**coef('length_ratio_exponent')*mach**exponent
    elif method=='cd0_wetted':
        value=_positive(inputs,'cfe')*_positive(inputs,'swet_s')
    elif method=='cd0_from_ldmax':
        value=math.pi*_positive(inputs,'ar')*_positive(inputs,'e')/(4*_positive(inputs,'ld_max')**2)
    elif method in ('oswald','oswald_low_sweep'):
        ar=_positive(inputs,'ar')
        sweep=_number(inputs.get('sweep_le_deg'),'sweep_le_deg')
        if not 0<=sweep<75:
            raise ValueError('Flecha LE fuera de dominio geométrico')
        straight_row=_row(spec,spec.get('clase_recta','normal_straight_wing'),cat) if spec.get('archivo_csv') else row
        swept_row=_row(spec,spec.get('clase_barrida','normal_swept_wing'),cat) if method=='oswald' and spec.get('archivo_csv') else row
        def oswald_from_data(data,angle):
            c=lambda key:_coefficient(data,spec,key)
            return c('coefficient')*(1-c('ar_coefficient')*ar**c('ar_exponent'))*math.cos(math.radians(angle))**c('cos_exponent')+c('offset')
        straight=oswald_from_data(straight_row,0.)
        swept=lambda angle:oswald_from_data(swept_row,angle)
        if method=='oswald_low_sweep':
            if sweep>30 and not inputs.get('permitir_fuera_dominio',False):
                raise ValueError('La fuente de esta edición sólo documenta Oswald de ala recta/poca flecha; no usar para LE>30°')
            value=straight
            if sweep>30:
                warnings.append('Oswald de poca flecha extrapolado a LE>30° por petición explícita')
        elif sweep==0:
            value=straight
            row=straight_row
        elif sweep<30:
            value=straight+(swept(30)-straight)*sweep/30
            details['filas_coeficientes_interpolacion']={'recta':deepcopy(straight_row),'barrida_evaluada_a_30_deg':deepcopy(swept_row)}
            details['fraccion_interpolacion_flecha']=sweep/30
            row={'book_page':straight_row.get('book_page'),'pdf_page':straight_row.get('pdf_page'),
                 'nota':'Interpolación entre dos filas; ver filas_coeficientes_interpolacion, no una sola ley.'}
        else:
            value=swept(sweep)
            row=swept_row
        details['flecha_usada']='borde de ataque (LE), no cuarto de cuerda'
        details['dominio_publicado']='AR y flechas normales; excluye planeadores de alto AR. La fuente no publica cotas numéricas de AR.'
        details['configuracion_fuente']='Estimación subsónica de resistencia debida a sustentación; no es una correlación de e con flaps desplegados.'
        if not 0<value<=1:
            raise ValueError(f'Oswald histórico produce e={value:.6g} fuera de (0,1]; revisar dominio, no recortar')
        if not .7<=value<=.85:
            citation='apunte adaptado a edición 7 PDF11' if method=='oswald_low_sweep' else 'edición 6 p444'
            warnings.append('Oswald fuera de la banda típica 0.70–0.85 citada en '+citation+'; la banda no es un límite ni justifica recortar el resultado. Revisar aplicabilidad y validar e independientemente.')
        if method=='oswald_low_sweep':
            warnings.append('Se aplica la regla del apunte adaptado a edición 7 para LE≤30°; no se ha verificado el capítulo 12 completo de esa edición.')
        else:
            warnings.append('Método Oswald simplificado: Raymer6 p444 recomienda el método de succión de borde de ataque para una mejor estimación; no se modela aquí su dependencia de Mach/CL.')
    elif method=='clmax_clean':
        if inputs.get('ar',6.)<coef('ar_min_approx',5.):
            raise ValueError('CLmax limpio Raymer: correlación indicada para AR aproximadamente mayor que 5')
        value=coef('eta_3d')*_positive(inputs,'clmax_perfil')*math.cos(math.radians(_number(inputs.get('sweep_deg'),'sweep_deg')))
    elif method=='clmax_increment':
        value=coef('eta_3d')*_positive(inputs,'delta_clmax_perfil')*_positive(inputs,'fraccion_ala_flap')*math.cos(math.radians(_number(inputs.get('sweep_hinge_deg'),'sweep_hinge_deg')))
    elif method=='high_lift_complete':
        clean=estimar('clmax_limpio',inputs,edicion,clase,cat)
        warnings.extend(clean.get('advertencias',[]))
        rows=cat['_filas'][spec['archivo_csv']]
        def increment(device,fraction,extension,sweep):
            if device in ('ninguno','none',''):
                return 0.
            matches=[r for r in rows if r['device']==device]
            if len(matches)!=1:
                raise ValueError('Dispositivo hipersustentador no documentado: '+device)
            data=matches[0]
            if not 0<=fraction<=1 or extension<1 or not 0<=sweep<75:
                raise ValueError('Área, extensión o flecha del dispositivo no válida')
            delta=float(data['increment_coefficient'])*extension**float(data['chord_extension_exponent'])
            return float(clean['fila_coeficientes']['coefficient'])*delta*fraction*math.cos(math.radians(sweep))
        flap=increment(inputs.get('flap_device','double_slotted'),_number(inputs.get('flapped_wing_fraction'),'flapped_wing_fraction'),
            _positive(inputs,'flap_chord_extension_ratio'),_number(inputs.get('sweep_hinge_deg'),'sweep_hinge_deg'))
        slat=increment(inputs.get('slat_device','slat'),_number(inputs.get('slatted_wing_fraction'),'slatted_wing_fraction'),
            _positive(inputs,'slat_chord_extension_ratio'),_number(inputs.get('sweep_le_deg'),'sweep_le_deg'))
        phase=inputs.get('fase','landing')
        factor=1.
        if phase=='to':
            factor=_positive(inputs,'factor_incremento_to')
            if not .6<=factor<=.8:
                raise ValueError('Guía de incremento TO Raymer: elegir factor entre 0.6 y 0.8')
        elif phase not in ('landing','approach'):
            raise ValueError('Fase no definida para hipersustentación Raymer')
        value=clean['valor']+factor*(flap+slat)
        details.update(clmax_limpio=clean['valor'],incremento_flap=flap,incremento_slat=slat,
                       factor_configuracion=factor,dependencia_limpio=clean,nota='Sflapped/Sref es fracción de ALA afectada; cprima/c es cuerda total extendida, no cuerda del flap')
    elif method=='climb_fraction_jet':
        value=coef('a')+coef('b')*_positive(inputs,spec.get('entrada_mach','mach_max'))
        if value>1:
            raise ValueError('Fracción de ascenso >1: fuera de dominio de la correlación')
    elif method=='ajuste_puntos':
        rows=cat['_filas'][spec['archivo_csv']]
        class_col=spec.get('columna_clase','aircraft_class')
        selected_class=spec.get('alias_clases',{}).get(clase,clase)
        selected=[r for r in rows if r.get(class_col)==selected_class]
        points=[(_number(r['x'],'x'),_number(r['y'],'y')) for r in selected]
        fit=spec.get('metodo_ajuste','potencial')
        a,b,r2=_fit(points,fit)
        x=_number(inputs.get(spec['entrada_x']),spec['entrada_x'])
        if fit=='potencial': value=a*x**b
        elif fit=='exponencial': value=a*math.exp(b*x)
        elif fit=='coseno': value=a+b*math.cos(math.radians(x))
        else: value=a+b*x
        bounds=[min(p[0] for p in points),max(p[0] for p in points)]
        if not bounds[0]<=x<=bounds[1]:
            if not inputs.get('permitir_fuera_dominio',False):
                raise ValueError('Consulta fuera del rango digitizado '+str(bounds))
            warnings.append('Extrapolación de puntos digitizados fuera de '+str(bounds))
        if selected and selected[0].get('ar_min'):
            ar=_positive(inputs,'ar')
            lo,hi=float(selected[0]['ar_min']),float(selected[0]['ar_max'])
            if not lo<=ar<=hi:
                if not inputs.get('permitir_fuera_dominio',False):
                    raise ValueError(f'Gráfica CLmax requiere AR en [{lo},{hi}], no AR={ar}')
                warnings.append('Extrapolación de AR fuera del dominio explícito de la gráfica')
        if id=='taper_grafica' and value<.2:
            warnings.append('Curva de carga aproximadamente elíptica SIN torsión: Raymer desaconseja taper mucho menor que 0.2 salvo alas delta; revisar torsión y pérdida')
        def fitted(px):
            if fit=='potencial':return a*px**b
            if fit=='exponencial':return a*math.exp(b*px)
            if fit=='coseno':return a+b*math.cos(math.radians(px))
            return a+b*px
        residuals=[fitted(px)-py for px,py in points]
        uncertainty=max(float(r.get('y_uncertainty') or 0.) for r in selected)
        max_error=max(abs(v) for v in residuals)
        if max_error>uncertainty:
            warnings.append('El residuo máximo del ajuste supera la incertidumbre de lectura de los puntos; inspeccionar curva y residuos')
        details.update(ajuste={'a':a,'b':b,'r2':r2,'n':len(points),'rango_x':bounds,'tipo':fit},
            rmse_lecturas=math.sqrt(sum(v*v for v in residuals)/len(residuals)),residuo_maximo_lecturas=max_error,
            incertidumbre_lectura_y=uncertainty,
            nota_ajuste='Ajuste propio a puntos leídos de una curva; R² mide reproducción de esa lectura, no precisión del avión')
    else:
        raise ValueError('Fórmula Raymer no implementada: '+method)
    if not math.isfinite(value) or value<=0:
        raise ValueError(f'{id}: resultado histórico no positivo/finito ({value})')
    if id.startswith('fraccion_vacio') and value>=1:
        raise ValueError('Fracción vacía Raymer >=1; fuera del dominio útil')
    if method in ('empty_basic','empty_refined_v6','empty_refined_v7'):
        warnings.append('Estimación global previa al layout; no valida pesos por componentes. Raymer6 p149 desaconseja usar las ecuaciones refinadas en estudios de optimización tras definir el layout.')
    if row.get('y_uncertainty') not in (None,''):
        details.update(incertidumbre_lectura_y=_number(row['y_uncertainty'],'y_uncertainty'),
                       tipo_incertidumbre='lectura visual del gráfico; no dispersión histórica ni intervalo de confianza')
    source=spec.get('fuente',edition.get('fuente',{}))
    metadata=source.get('metadatos',{}) if isinstance(source,dict) else {}
    book_page=row.get('book_page') or row.get('pagina_libro') or row.get('pagina_impresa') or spec.get('pagina_libro') or (source.get('pagina_libro') if isinstance(source,dict) else None) or metadata.get('book_page')
    pdf_page=row.get('pdf_page') or row.get('pagina_pdf') or spec.get('pagina_pdf') or (source.get('pagina_pdf') if isinstance(source,dict) else None) or metadata.get('pdf_page')
    return dict(valor=value,unidad=spec.get('unidad','adimensional'),id=id,edicion=edicion,
        clase=clase,metodo=spec.get('tipo','correlacion_publicada'),formula_id=method,
        fuente=source,pagina=book_page,pagina_pdf=pdf_page,restricciones=deepcopy(spec.get('restricciones',{})),
        fila_coeficientes=row,entradas_evaluadas=inputs,advertencias=warnings,**details)


def _get(cfg,path,default=None):
    obj=cfg
    for part in path.split('.'):
        if not isinstance(obj,dict) or part not in obj:
            return default
        obj=obj[part]
    return obj


def _set(cfg,path,value):
    parts=path.split('.')
    obj=cfg
    for part in parts[:-1]:
        obj=obj.setdefault(part,{})
    obj[parts[-1]]=value


def opciones(cfg):
    return cfg.get('_opciones_estimacion',{})


def seleccion(cfg,path):
    opts=opciones(cfg)
    return opts.get('parametros',{}).get(path,{}) if opts.get('activo',False) else {}


ESTRATEGIAS_AERODINAMICAS=('por_parametro','actual','raymer_cfe','raymer_ld','raymer_first_order')
_RUTAS_RESISTENCIA=('e','swet_s','cfe','k_ld','ld_max','cd0','cd0_to','cd0_landing','cd0_approach',
                    'factor_forma_ala','factor_forma_fuselaje','factor_forma_nacela')


def expandir_estrategia(opts):
    """Resolver la estrategia de resistencia en una COPIA de las elecciones.

    AR, geometría y CLmax conservan sus selectores independientes. No escribe
    archivos ni transforma un dato de la edición 6 en dato de la 7.
    """
    result=deepcopy(opts)
    strategy=result.get('estrategia_aerodinamica','por_parametro')
    if strategy not in ESTRATEGIAS_AERODINAMICAS:
        raise ValueError('Estrategia aerodinámica no admitida: '+str(strategy))
    wet_origin=result.get('origen_swet_s','seleccion')
    if wet_origin not in ('seleccion','geometria_actual'):
        raise ValueError('origen_swet_s debe ser seleccion o geometria_actual')
    if wet_origin=='geometria_actual' and strategy!='raymer_first_order':
        raise ValueError('origen_swet_s=geometria_actual sólo está conectado a raymer_first_order')
    if strategy=='por_parametro':
        return result
    params=result.setdefault('parametros',{})
    previous=result.get('estrategia_resuelta',{})
    if previous.get('nombre')==strategy and previous.get('origen_swet_s','seleccion')==wet_origin and previous.get('parametros_efectivos')==params:
        return result
    original=deepcopy(params)
    # Conservar la eleccion explicita de onda al reconstruir el selector CD0.
    # No activar onda por defecto ni modificar su tabla fisica.
    cd0_passthrough={}
    if 'incluir_onda_modelo_actual' in original.get('aerodinamica.cd0',{}):
        cd0_passthrough['incluir_onda_modelo_actual']=deepcopy(original['aerodinamica.cd0']['incluir_onda_modelo_actual'])
    edition=result.get('edicion','edicion_6')
    def actual(name):
        params['aerodinamica.'+name]={'modo':'modelo_actual'}
    def complete(name,correlation):
        path='aerodinamica.'+name
        if params.get(path,{}).get('modo','modelo_actual')=='modelo_actual':
            params[path]={'modo':'historico','correlacion':correlation,'edicion':edition}
    def require_manual(name):
        path='aerodinamica.'+name
        if params.get(path,{}).get('modo')!='manual':
            raise ValueError(f'{strategy}: {path} necesita selección manual explícita; su tabla no está disponible en {edition}')
    if strategy=='actual':
        for name in _RUTAS_RESISTENCIA: actual(name)
    else:
        for name in ('factor_forma_ala','factor_forma_fuselaje','factor_forma_nacela'): actual(name)
        if strategy=='raymer_first_order':
            # e será una inferencia de coherencia de polar, no otra ley
            # empírica independiente que contradiga CD0 y L/D seleccionados.
            actual('e')
            manual_cd0=params.get('aerodinamica.cd0',{}).get('modo')=='manual'
            if not manual_cd0:
                params['aerodinamica.cd0']={'modo':'historico','correlacion':'cd0','edicion':edition,**cd0_passthrough}
            else:actual('cfe')  # CD0 impuesto es una alternativa a Cfe*Swet/S.
            needs_wet=not manual_cd0 or params.get('aerodinamica.ld_max',{}).get('modo')!='manual'
            if wet_origin=='geometria_actual' or not needs_wet:actual('swet_s')
            if edition=='edicion_7':
                if needs_wet and wet_origin!='geometria_actual':require_manual('swet_s')
                if not manual_cd0:require_manual('cfe')
            else:
                if needs_wet and wet_origin!='geometria_actual':complete('swet_s','swet_s')
                if not manual_cd0:complete('cfe','cf_equivalente')
            if params.get('aerodinamica.ld_max',{}).get('modo')=='manual':
                actual('k_ld')
            else:
                complete('ld_max','ld_maximo')
                if edition=='edicion_7':require_manual('k_ld')
                else:complete('k_ld','k_ld')
        else:
            complete('e','oswald')
        if strategy=='raymer_cfe':
            actual('k_ld');actual('ld_max')
            params['aerodinamica.cd0']={'modo':'historico','correlacion':'cd0','edicion':edition,**cd0_passthrough}
            if edition=='edicion_7':
                require_manual('swet_s');require_manual('cfe')
            else:
                complete('swet_s','swet_s');complete('cfe','cf_equivalente')
        elif strategy=='raymer_ld':
            actual('cfe')
            params['aerodinamica.cd0']={'modo':'historico','correlacion':'cd0_desde_ldmax','edicion':edition,**cd0_passthrough}
            if params.get('aerodinamica.ld_max',{}).get('modo')=='manual':
                # L/D impuesto hace inoperantes las dos dependencias de su ley.
                actual('swet_s');actual('k_ld')
            else:
                complete('ld_max','ld_maximo')
                if edition=='edicion_7':
                    require_manual('swet_s');require_manual('k_ld')
                else:
                    complete('swet_s','swet_s');complete('k_ld','k_ld')
    changed={key:{'original':original.get(key,{'modo':'modelo_actual'}),'efectivo':deepcopy(value)}
             for key,value in params.items() if original.get(key,{'modo':'modelo_actual'})!=value}
    ignored=[key for key,value in changed.items()
             if value['original'].get('modo','modelo_actual')!='modelo_actual'
             and value['efectivo'].get('modo')=='modelo_actual']
    replaced=[key for key,value in changed.items()
              if value['original'].get('modo','modelo_actual')!='modelo_actual']
    result['estrategia_resuelta']={'nombre':strategy,'edicion':edition,'origen_swet_s':wet_origin,
        'alcance':'Sólo resistencia/polar; AR, geometría y CLmax conservan sus selectores.',
        'parametros_originales':original,'cambios':changed,'selecciones_ignoradas':ignored,
        'selecciones_reemplazadas':replaced,
        'parametros_efectivos':deepcopy(params),
        'nota':'Expansión en memoria; el archivo de opciones no se ha modificado.'}
    return result


def medir_swet_s_geometria(geometry):
    """Sumar áreas mojadas geométricas, sin fricción, forma ni interferencia.

    Las cinco partidas son obligatorias: evitar que un layout incompleto
    produzca una razón optimista por omisión. Son superficies auxiliares del
    programa (o las suministradas explícitamente), no una lectura Raymer/CAD.
    """
    paths={'ala':('ala','superficie_mojada_m2'),
        'fuselaje':('fuselaje','superficie_mojada_m2'),
        'cola_horizontal':('superficies_detalle','horizontal','superficie_mojada_m2'),
        'cola_vertical':('superficies_detalle','vertical','superficie_mojada_m2'),
        'nacelas':('nacelas','superficie_mojada_total_m2')}
    def required(parts):
        value=geometry
        try:
            for key in parts:value=value[key]
        except (KeyError,TypeError) as exc:
            raise ValueError('Swet/S geométrico requiere geometría completa: '+'.'.join(parts)) from exc
        return _positive({'valor':value},'valor')
    wing_area=required(('ala','superficie_m2'))
    parts={name:required(path) for name,path in paths.items()}
    wet=sum(parts.values())
    return {'valor':wet/wing_area,'unidad':'adimensional','edicion':None,
        'metodo':'geometria_actual_hipotesis','formula_id':'suma_swet_componentes_dividida_S',
        'formula':'(Swet_ala+Swet_fuselaje+Swet_H+Swet_V+Swet_nacelas)/S',
        'fuente':{'tipo':'geometría auxiliar actual del programa o layout explícito',
            'nota':geometry.get('nota_geometria_auxiliar','Hipótesis de superficies mojadas suministradas en la geometría; no CAD ni lectura histórica Raymer.')},
        'superficies_mojadas_m2':parts,'superficie_mojada_total_m2':wet,
        'superficie_referencia_m2':wing_area,
        'advertencias':['Swet/S procede de superficies geométricas auxiliares; no del marcador 747 de Fig.3.6. No incluye Cf, FF ni Q ni valida el área mojada real.']}


def _origen_swet_geometria(cfg):
    opts=opciones(cfg)
    return (opts.get('activo',False) and opts.get('estrategia_aerodinamica')=='raymer_first_order'
        and opts.get('origen_swet_s','seleccion')=='geometria_actual')


def contexto(cfg,m0=None,geometry=None,point=None):
    opts=opciones(cfg)
    result=dict(opts.get('entradas',{}))
    a,g=cfg['aerodinamica'],cfg['geometria']
    result.update(mtow_kg=m0 or (geometry or {}).get('masa_diseno_kg') or cfg['solver']['semilla_mtow_kg'],ar=a['ar'],e=a['e'],taper=g['taper'],
        mach_crucero=cfg['mision']['mach_crucero'],mach_max=result.get('mach_max'),
        sweep_deg=g['flecha_cuarto_cuerda_deg'],sweep_le_deg=flecha_borde_ataque_deg(a['ar'],g['taper'],g['flecha_cuarto_cuerda_deg']),
        tw=(point or {}).get('tw',cfg['seleccion']['tw_min']),
        ws_n_m2=(point or {}).get('ws_n_m2',cfg['seleccion']['ws_objetivo_n_m2']),
        permitir_fuera_dominio=opts.get('permitir_fuera_dominio',False))
    if geometry is not None and 'ala' in geometry and 'propulsion' in geometry:
        result['tw']=geometry['propulsion']['empuje_total_neto_n']/(result['mtow_kg']*9.80665)
        result['ws_n_m2']=result['mtow_kg']*9.80665/geometry['ala']['superficie_m2']
        wet=geometry['ala'].get('superficie_mojada_m2',0.)+geometry['fuselaje'].get('superficie_mojada_m2',0.)
        wet+=sum(t.get('superficie_mojada_m2',0.) for t in geometry.get('superficies_detalle',{}).values())
        wet+=geometry.get('nacelas',{}).get('superficie_mojada_total_m2',0.)
        if wet>0: result.setdefault('swet_s',wet/geometry['ala']['superficie_m2'])
    if _origen_swet_geometria(cfg):
        layout=geometry if geometry is not None else cfg.get('_geometria_actual')
        if layout is not None:
            measurement=medir_swet_s_geometria(layout)
            result['medicion_swet_geometria']=measurement
            result['swet_s']=measurement['valor']
    return result


def resolver_parametro(cfg,path,inputs=None):
    spec=seleccion(cfg,path)
    mode=spec.get('modo','modelo_actual')
    if _origen_swet_geometria(cfg) and path in ('aerodinamica.swet_s','aerodinamica.e'):
        data=dict(inputs if inputs is not None else contexto(cfg))
        measurement=data.get('medicion_swet_geometria')
        if measurement is None and cfg.get('_geometria_actual') is not None:
            measurement=medir_swet_s_geometria(cfg['_geometria_actual'])
            data['medicion_swet_geometria']=measurement
        if measurement is None:
            # Durante cargar aún no hay layout. Se resolverá en cada polar
            # con la geometría vigente, sin congelar la razón de la semilla.
            return None
        if path=='aerodinamica.swet_s':return deepcopy(measurement)
        return _inferencia_inicial(cfg,data)
    if path=='aerodinamica.e' and opciones(cfg).get('activo') and opciones(cfg).get('estrategia_aerodinamica')=='raymer_first_order':
        return _inferencia_inicial(cfg,inputs)
    if mode=='modelo_actual':
        return None
    if mode=='manual':
        value=spec.get('valor',cfg.get('_entradas_manuales',{}).get(path,_get(cfg,path)))
        value=_number(value,path)
        if value<0 or (value==0 and path!='geometria.flecha_cuarto_cuerda_deg'):
            raise ValueError('Valor manual no positivo: '+path)
        if path=='aerodinamica.e' and value>1:
            raise ValueError('Eficiencia de Oswald manual fuera de (0,1]')
        if (path.startswith('geometria.taper') and value>1) or (path=='geometria.espesor_relativo' and value>=.5):
            raise ValueError('Razón geométrica manual fuera del dominio físico: '+path)
        if path=='geometria.flecha_cuarto_cuerda_deg' and value>=75:
            raise ValueError('Flecha manual fuera del dominio geométrico [0,75)')
        if path=='masas.fraccion_vacio' and value>=1:
            raise ValueError('Fracción vacía manual debe ser menor que uno')
        unit={'masas.vacio_sin_crew_kg':'kg','geometria.longitud_fuselaje_m':'m',
              'seleccion.ws_objetivo_n_m2':'N/m²','propulsion.tsfc_crucero_h_inv':'1/h',
              'geometria.flecha_cuarto_cuerda_deg':'deg'}.get(path,'adimensional')
        return dict(valor=value,metodo='manual',edicion=None,unidad=unit,advertencias=[])
    if mode!='historico':
        raise ValueError('Modo de estimación no admitido para '+path+': '+mode)
    opts=opciones(cfg)
    data=dict(inputs if inputs is not None else contexto(cfg))
    # La API estimar admite geometrías explícitas. En un cierre, en cambio,
    # los auxiliares locales no pueden cambiar el ala usada por la polar.
    protected=('ar','sweep_deg','sweep_le_deg') if path.startswith('aerodinamica.') else ()
    if spec.get('correlacion')=='cd0_desde_ldmax': protected+=('e','ld_max')
    if opciones(cfg).get('estrategia_aerodinamica')=='raymer_first_order' and path.startswith('aerodinamica.'):
        protected+=('swet_s','cfe','k_ld','ld_max')
    for key in protected:
        local=spec.get('entradas',{}).get(key)
        current=data.get(key)
        if local is not None and current is not None and not math.isclose(_number(local,key),_number(current,key),rel_tol=1e-10,abs_tol=1e-12):
            raise ValueError(f'{path}: auxiliar {key} no corresponde a la geometría/polar actual; cambiar su selector en lugar de sobreescribir una dependencia')
    data.update(spec.get('entradas',{}))
    data['posicion_rango']=spec.get('posicion_rango',.5)
    return estimar(spec['correlacion'],data,spec.get('edicion',opts['edicion']),spec.get('clase',opts['clase']),cfg['_raymer_catalogo'])


def inferir_polar_inicial(ar,cd0,ld_max):
    """Identidad algebraica, NO regresión ni fórmula empírica de Oswald.

    Se eligen dos estimaciones globales (CD0 y L/Dmax) de la misma hipótesis
    inicial y se infiere el único k de una polar parabólica compatible.
    No incluye onda/receptor ni cambios de configuración añadidos después.
    """
    data={'ar':ar,'cd0':cd0,'ld_max':ld_max}
    ar=_positive(data,'ar');cd0=_positive(data,'cd0');ld_max=_positive(data,'ld_max')
    k=1/(4*cd0*ld_max**2)
    e=1/(math.pi*ar*k)
    if not 0<e<=1:
        raise ValueError(f'Inferencia inicial produce e={e:.6g} fuera de (0,1]; CD0/L/D/AR incompatibles con el dominio del modelo, no recortar')
    return {'cd0_base_limpia':cd0,'ld_max_objetivo':ld_max,'k_inferido':k,'e_inferida':e,
        'formula_k':'k=1/(4*CD0*(L/Dmax)^2)','formula_e':'e=1/(pi*AR*k)',
        'metodo':'inferencia_algebraica_de_polar_parabolica',
        'nota':'Coherencia interna de dos estimaciones globales; no medición de e ni validación física.'}


def _inferencia_inicial(cfg,inputs=None):
    data=dict(inputs if inputs is not None else contexto(cfg))
    dependencies={}
    manual_cd0=seleccion(cfg,'aerodinamica.cd0').get('modo')=='manual'
    names=(() if seleccion(cfg,'aerodinamica.ld_max').get('modo')=='manual' else ('swet_s',)) if manual_cd0 else ('swet_s','cfe')
    for name in names:
        path='aerodinamica.'+name
        answer=resolver_parametro(cfg,path,data)
        if answer is None:raise ValueError('Primera estimación requiere selección explícita de '+path)
        data[name]=answer['valor'];dependencies[path]=answer
    if seleccion(cfg,'aerodinamica.ld_max').get('modo')!='manual':
        answer=resolver_parametro(cfg,'aerodinamica.k_ld',data)
        if answer is None:raise ValueError('Primera estimación requiere KLD explícito o L/D máximo manual')
        data['k_ld']=answer['valor'];data['usar_k_ld_manual']=True
        dependencies['aerodinamica.k_ld']=answer
    ld=resolver_parametro(cfg,'aerodinamica.ld_max',data)
    cd=resolver_parametro(cfg,'aerodinamica.cd0',data)
    if ld is None or cd is None:raise ValueError('Primera estimación requiere CD0 y L/D máximo globales explícitos')
    dependencies['aerodinamica.ld_max']=ld
    dependencies['aerodinamica.cd0']=cd
    inference=inferir_polar_inicial(data['ar'],cd['valor'],ld['valor'])
    warnings=['e y k inferidos algebraicamente de CD0 y L/D máximo; no son la correlación Oswald12.48/12.49 ni un ajuste a aeronaves.']
    for answer in dependencies.values():warnings.extend(answer.get('advertencias',[]))
    return {'valor':inference['e_inferida'],'unidad':'adimensional','edicion':None,
        'metodo':'inferencia_algebraica_primera_estimacion','formula_id':'e_from_cd0_ldmax',
        'fuente':{'tipo':'identidad de polar parabólica aplicada a las dependencias declaradas',
            'nota':'Los coeficientes se atribuyen sólo en cada dependencia, no se publica una nueva ley Oswald Raymer.'},
        'ediciones_datos':sorted({answer['edicion'] for answer in dependencies.values() if answer.get('edicion')}),
        'dependencias':dependencies,'inferencia':inference,'advertencias':list(dict.fromkeys(warnings))}


STATIC_PATHS=('geometria.flecha_cuarto_cuerda_deg','aerodinamica.ar',
    'geometria.taper','geometria.espesor_relativo','geometria.vh','geometria.vv',
    'geometria.ar_horizontal','geometria.ar_vertical','geometria.taper_horizontal','geometria.taper_vertical',
    'aerodinamica.swet_s','aerodinamica.cfe','aerodinamica.k_ld',
    'aerodinamica.e','seleccion.tw_min','seleccion.ws_objetivo_n_m2')


PARAMETROS={
    'aerodinamica.ar':('Alargamiento del ala (AR)', ['ar']),
    'aerodinamica.e':('Eficiencia de Oswald', ['oswald']),
    'aerodinamica.swet_s':('Relación superficie mojada / alar', ['swet_s']),
    'aerodinamica.cfe':('Coeficiente de fricción equivalente', ['cf_equivalente']),
    'aerodinamica.k_ld':('Factor histórico K de L/D', ['k_ld']),
    'aerodinamica.ld_max':('L/D máximo de referencia', ['ld_maximo']),
    'aerodinamica.cd0':('CD0 limpio', ['cd0','cd0_desde_ldmax']),
    'geometria.taper':('Estrechamiento del ala', ['taper_tipico','taper_grafica']),
    'geometria.espesor_relativo':('Espesor relativo del ala', ['espesor_grafica']),
    'geometria.flecha_cuarto_cuerda_deg':('Flecha a 1/4 de cuerda [°]', []),
    'geometria.longitud_fuselaje_m':('Longitud del fuselaje [m]', ['longitud_fuselaje']),
    'geometria.vh':('Volumen de cola horizontal', ['volumen_cola_h']),
    'geometria.vv':('Volumen de cola vertical', ['volumen_cola_v']),
    'geometria.ar_horizontal':('Alargamiento de cola horizontal', ['ar_cola_horizontal']),
    'geometria.ar_vertical':('Alargamiento de cola vertical', ['ar_cola_vertical']),
    'geometria.taper_horizontal':('Estrechamiento de cola horizontal', ['taper_cola_horizontal']),
    'geometria.taper_vertical':('Estrechamiento de cola vertical', ['taper_cola_vertical']),
    'seleccion.tw_min':('T/W mínimo de referencia', ['tw_referencia','tw_tipico']),
    'seleccion.ws_objetivo_n_m2':('W/S objetivo [N/m²]', ['ws_tipico']),
    'masas.fraccion_vacio':('Fracción vacía We/W0 (sin crew)', ['fraccion_vacio_basica','fraccion_vacio_refinada']),
    'masas.vacio_sin_crew_kg':('Masa vacía We manual [kg]', []),
    'propulsion.tsfc_crucero_h_inv':('TSFC de crucero [1/h]', ['tsfc_crucero']),
}
for _phase in ('to','landing','approach'):
    PARAMETROS['aerodinamica.cd0_'+_phase]=('CD0 '+_phase,[])
for _phase in ('clean','to','landing','approach'):
    PARAMETROS['aerodinamica.clmax_'+_phase]=('CLmax '+_phase,
        ['clmax_limpio','clmax_limpio_tipico','clmax_grafica'] if _phase=='clean' else ['clmax_dispositivos','clmax_aterrizaje_tipico','clmax_grafica'])
for _part in ('ala','fuselaje','nacela'):
    PARAMETROS['aerodinamica.factor_forma_'+_part]=('Factor de forma '+_part,['factor_forma_'+_part])


def validar_opciones(opts,catalogo):
    """Detectar elecciones incompatibles antes de iniciar un cierre largo."""
    opts=expandir_estrategia(opts)
    edition=opts.get('edicion','edicion_6')
    if edition not in catalogo['ediciones']:
        raise ValueError('Edición Raymer desconocida: '+edition)
    if not opts.get('clase'):
        raise ValueError('Seleccionar una clase histórica explícita')
    active=[]
    for path,spec in opts.get('parametros',{}).items():
        if path not in PARAMETROS:
            raise ValueError('Parámetro de estimación desconocido: '+path)
        mode=spec.get('modo','modelo_actual')
        if mode not in ('modelo_actual','manual','historico'):
            raise ValueError('Modo no admitido: '+mode)
        if mode=='historico':
            ed=spec.get('edicion',edition)
            if ed!=edition and not opts.get('permitir_mezcla_ediciones',False):
                raise ValueError('Mezcla de ediciones Raymer no autorizada explícitamente: '+path)
            available=catalogo['ediciones'].get(ed,{}).get('correlaciones',{})
            correlation=spec.get('correlacion')
            if correlation not in available:
                raise ValueError(f'{correlation} no está documentado en {ed}; elegir manual o una edición explícita')
            if correlation not in PARAMETROS[path][1]:
                raise ValueError('Correlación incompatible con '+path+': '+str(correlation))
        if mode!='modelo_actual': active.append(path)
    weight=[p for p in active if p in ('masas.fraccion_vacio','masas.vacio_sin_crew_kg')]
    if len(weight)>1:
        raise ValueError('Conflicto: elegir fracción vacía o masa vacía manual, no ambas')
    components=opts.get('componentes',{})
    if set(components)-{'ala','fuselaje','cola_horizontal','cola_vertical','tren_principal','tren_morro'}:
        raise ValueError('Componente Raymer no implementado')
    chosen=[k for k,v in components.items() if v.get('modo','modelo_actual')!='modelo_actual']
    if weight and chosen:
        raise ValueError('Conflicto: masa vacía global y pesos por componentes son alternativas')
    for k in chosen:
        spec=components[k]
        if spec.get('modo')!='historico':
            raise ValueError('Componentes: seleccionar modelo_actual o historico')
        ed=spec.get('edicion',edition)
        if ed!='edicion_6':
            raise ValueError('Pesos por componentes sólo transcritos de edición 6')
        if ed!=edition and not opts.get('permitir_mezcla_ediciones',False):
            raise ValueError('Mezcla de ediciones Raymer en componentes no autorizada')
    if ('tren_principal' in chosen)!=('tren_morro' in chosen):
        raise ValueError('Seleccionar ambos trenes Raymer para sustituir el grupo combinado')
    coherent=opts.get('estrategia_aerodinamica')=='raymer_first_order'
    manual_cd0_coherent=coherent and opts.get('parametros',{}).get('aerodinamica.cd0',{}).get('modo')=='manual'
    if 'aerodinamica.ld_max' in active:
        cd=opts.get('parametros',{}).get('aerodinamica.cd0',{})
        if not (manual_cd0_coherent or cd.get('modo')=='historico' and (cd.get('correlacion')=='cd0_desde_ldmax' or coherent and cd.get('correlacion')=='cd0')):
            raise ValueError('L/D máximo seleccionado requiere CD0 histórico cd0_desde_ldmax para aplicarlo a la polar')
    if 'aerodinamica.cd0' in active and any(p.startswith('aerodinamica.factor_forma_') for p in active):
        raise ValueError('CD0 global y factores de forma del buildup son alternativas; elegir sólo un método de resistencia')
    cd=opts.get('parametros',{}).get('aerodinamica.cd0',{})
    cd_method=cd.get('correlacion') if cd.get('modo')=='historico' else None
    ld=opts.get('parametros',{}).get('aerodinamica.ld_max',{})
    derived_ld=(cd_method=='cd0_desde_ldmax' or coherent and cd_method=='cd0' or manual_cd0_coherent) and ld.get('modo','modelo_actual')!='manual'
    if 'aerodinamica.cfe' in active and cd_method!='cd0':
        raise ValueError('Cfe seleccionado requiere CD0 histórico cd0=Cfe*Swet/S para afectar al cálculo')
    if 'aerodinamica.swet_s' in active and not (cd_method=='cd0' or derived_ld):
        raise ValueError('Swet/S seleccionado requiere CD0=Cfe*Swet/S o L/D histórico aplicado a CD0')
    if 'aerodinamica.k_ld' in active and not derived_ld:
        raise ValueError('K_LD seleccionado requiere L/D histórico aplicado mediante cd0_desde_ldmax')


def preparar_configuracion(cfg,root):
    """Activa selectores sin alterar resultados si todos usan modelo_actual."""
    configured=cfg.get('estimaciones',{})
    filename=configured.get('archivo')
    if not filename:
        return cfg
    path=Path(root)/filename
    opts=json.loads(path.read_text(encoding='utf-8-sig'))
    if configured.get('opciones'):
        patch=configured['opciones']
        opts.update({k:v for k,v in patch.items() if k!='parametros'})
        opts.setdefault('parametros',{}).update(patch.get('parametros',{}))
    opts=expandir_estrategia(opts) if opts.get('activo',False) else opts
    cfg['_opciones_estimacion']=opts
    if not opts.get('activo',False):
        return cfg
    cfg['_raymer_catalogo']=cargar_catalogo(root)
    validar_opciones(opts,cfg['_raymer_catalogo'])
    cfg['_entradas_manuales']=deepcopy(cfg.get('entradas_manuales_estimaciones',
        {key:_get(cfg,key) for key in opts.get('parametros',{})}))
    trace={}
    for key in STATIC_PATHS:
        answer=resolver_parametro(cfg,key)
        if answer is not None:
            _set(cfg,key,answer['valor'])
            trace[key]=answer
    # Fallar en la carga ante valores manuales inválidos; no esperar al solver.
    for key,spec in opts.get('parametros',{}).items():
        if spec.get('modo')=='manual' and key not in STATIC_PATHS:
            resolver_parametro(cfg,key)
    cfg['estimaciones_resueltas']=trace
    # La elección de pesos se resuelve en cada iteración, con el MTOW actual.
    mode=seleccion(cfg,'masas.fraccion_vacio').get('modo')
    if mode in ('historico','manual'):
        cfg['masas']['metodo_oew']='raymer_historico' if mode=='historico' else 'fraccion_vacio_manual'
    if seleccion(cfg,'masas.vacio_sin_crew_kg').get('modo')=='manual':
        cfg['masas']['metodo_oew']='vacio_manual'
    if any(v.get('modo')=='historico' for v in opts.get('componentes',{}).values()):
        cfg['masas']['metodo_oew']='componentes'
        if '_modelo_componentes' not in cfg:
            cfg['_modelo_componentes']=json.loads((Path(root)/'datos/modelo_componentes.json').read_text(encoding='utf-8-sig'))
    if any(k.startswith('aerodinamica.factor_forma_') and v.get('modo','modelo_actual')!='modelo_actual' for k,v in opts.get('parametros',{}).items()) and cfg['aerodinamica'].get('metodo')!='buildup':
        raise ValueError('Los factores de forma requieren aerodinámica metodo=buildup')
    fuel=resolver_parametro(cfg,'propulsion.tsfc_crucero_h_inv')
    if fuel is not None:
        from .propulsion import MapaMotor
        mapa_path=cfg['propulsion'].get('archivo_mapa_motor','datos/mapa_motor.csv')
        model=MapaMotor(Path(root)/mapa_path,1.)
        h=seleccion(cfg,'propulsion.tsfc_crucero_h_inv').get('entradas',{}).get('altitud_referencia_motor_m',
            opts.get('entradas',{}).get('altitud_referencia_motor_m',11000.))
        mach=cfg['mision']['mach_crucero']
        rating=cfg['propulsion'].get('rating_referencia_tsfc','max_continuo' if str(cfg.get('version_modelo','')).startswith('5') else 'takeoff')
        if model.tiene_ratings:
            original=model.evaluar(h,mach,rating=rating)[1]
        else:
            original=model.evaluar(h,mach)[1]
        cfg['propulsion']['factor_tsfc']=fuel['valor']/original
        fuel.update(nota='Se escala la forma del mapa sintético para alcanzar este TSFC de crucero; no se crea un deck real',factor_mapa=cfg['propulsion']['factor_tsfc'],altitud_referencia_motor_m=h,mach_referencia_motor=mach)
        fuel.update(archivo_mapa_motor=mapa_path,rating_referencia=rating,
            tsfc_base_referencia_h_inv=original,nota_rating='Rating separado en CSV' if model.tiene_ratings else 'Mapa sin separación de ratings; TSFC compartida como hipótesis')
        trace['propulsion.tsfc_crucero_h_inv']=fuel
    return cfg


def aplicar_polar(result,cfg,geometry=None,*,h_m=None,mach=None,configuracion='clean'):
    """Aplicar la ruta seleccionada a una polar limpia y sus incrementos.

    ``cd0_base_limpia`` excluye onda, receptor y configuraciones. El caller
    puede añadir después incrementos externos; debe recalcular entonces el
    L/D efectivo mediante ``diagnosticar_raymer``. Las firmas anteriores
    siguen siendo válidas.
    """
    if not opciones(cfg).get('activo',False):
        return result
    if not any(key.startswith('aerodinamica.') and spec.get('modo','modelo_actual')!='modelo_actual'
               for key,spec in opciones(cfg).get('parametros',{}).items()):
        return result
    r=dict(result)
    inputs=contexto(cfg,geometry=geometry)
    if _origen_swet_geometria(cfg) and 'medicion_swet_geometria' not in inputs:
        raise ValueError('La polar con origen_swet_s=geometria_actual requiere layout completo; no puede sustituirse por Swet/S histórico o auxiliar')
    if mach is not None: inputs['mach_estado']=mach
    if h_m is not None: inputs['altitud_estado_m']=h_m
    trace={}
    warnings=list(r.get('advertencias',[]))
    def record(path,answer):
        trace[path]=answer
        warnings.extend(answer.get('advertencias',[]))
        return answer['valor']
    def dependency(name,correlation,edition,cls):
        path='aerodinamica.'+name
        selected=resolver_parametro(cfg,path,inputs)
        if selected is not None:
            inputs[name]=record(path,selected)
        elif name in inputs and inputs[name] is not None:
            trace[path]={'valor':inputs[name], 'metodo':'modelo_actual_geometria' if name=='swet_s' and geometry is not None and name not in cfg['aerodinamica'] else 'entrada_auxiliar_explicita',
                'edicion':None,'advertencias':[], 'nota':'No es una lectura de tabla histórica.'}
        else:
            # Nunca completar una edición con la tabla de otra.
            answer=estimar(correlation,inputs,edition,cls,cfg['_raymer_catalogo'])
            inputs[name]=record(path,answer)
    for key in ('e','swet_s','cfe','k_ld'):
        value=_get(cfg,'aerodinamica.'+key,inputs.get(key))
        if value is not None: inputs[key]=value
    e=resolver_parametro(cfg,'aerodinamica.e',inputs)
    if e is not None:
        inputs['e']=record('aerodinamica.e',e)
        if not 0<inputs['e']<=1:
            raise ValueError('Eficiencia seleccionada fuera de (0,1]')
        r['k']=1/(math.pi*inputs['ar']*inputs['e'])
        if e.get('metodo')=='inferencia_algebraica_primera_estimacion':
            r['inferencia_polar_inicial']=deepcopy(e['inferencia'])
            r['k']=e['inferencia']['k_inferido']
            for path,answer in e['dependencias'].items():
                if path!='aerodinamica.cd0':record(path,deepcopy(answer))
            inputs.update(swet_s=e['dependencias']['aerodinamica.swet_s']['valor'],
                cfe=e['dependencias']['aerodinamica.cfe']['valor'],
                ld_max=e['inferencia']['ld_max_objetivo'])
            trace['aerodinamica.k']={'valor':r['k'],'unidad':'adimensional',
                'metodo':'inferencia_algebraica_primera_estimacion','edicion':None,
                'formula':e['inferencia']['formula_k'],'advertencias':[]}
    # La identidad inversa de L/D debe usar el mismo e que la polar aplicada.
    inputs['e']=1/(math.pi*inputs['ar']*r['k'])
    cd_spec=seleccion(cfg,'aerodinamica.cd0')
    cd_method=cd_spec.get('correlacion') if cd_spec.get('modo')=='historico' else None
    edition=cd_spec.get('edicion',opciones(cfg).get('edicion','edicion_6'))
    cls=cd_spec.get('clase',opciones(cfg).get('clase','jet_transport'))
    if cd_method=='cd0':
        dependency('swet_s','swet_s',edition,cls)
        dependency('cfe','cf_equivalente',edition,cls)
    if cd_method=='cd0_desde_ldmax':
        ld_spec=seleccion(cfg,'aerodinamica.ld_max')
        if ld_spec.get('modo')!='manual':
            ld_edition=ld_spec.get('edicion',edition)
            ld_cls=ld_spec.get('clase',cls)
            dependency('swet_s','swet_s',ld_edition,ld_cls)
            dependency('k_ld','k_ld',ld_edition,ld_cls)
            inputs['usar_k_ld_manual']=True  # Valor ya resuelto, incluso si viene de una tabla.
        ld=resolver_parametro(cfg,'aerodinamica.ld_max',inputs)
        if ld is None:
            ld=estimar('ld_maximo',inputs,edition,cls,cfg['_raymer_catalogo'])
            record('ld_max_auxiliar',ld)
        else:
            record('aerodinamica.ld_max',ld)
        inputs['ld_max']=ld['valor']
    newcd=resolver_parametro(cfg,'aerodinamica.cd0',inputs)
    if newcd is not None:
        old=r['cd0']
        include_wave=bool(cd_spec.get('incluir_onda_modelo_actual',False))
        wave=r.get('delta_cd_onda',0.) if include_wave else 0.
        r['cd0_modelo_actual']=old
        r['cd0_base_limpia']=newcd['valor']
        r['cd0']=newcd['valor']+wave
        r['cd0_parasita']=newcd['valor']
        r['cd_excrescencias_modelo_actual']=r.get('cd_excrescencias',0.)
        r['cd_excrescencias']=0.
        r['delta_cd_onda_modelo_actual']=r.get('delta_cd_onda',0.)
        r['delta_cd_onda']=wave
        if 'desglose_resistencia' in r:
            r['desglose_resistencia_modelo_actual']=r.pop('desglose_resistencia')
        newcd['onda_modelo_actual_solicitada']=include_wave
        newcd['onda_modelo_actual_incluida']=bool(wave)
        newcd['dependencias']={key:deepcopy(value) for key,value in trace.items()}
        newcd['nota']='CD0 base limpio sustituye al buildup y sus excrescencias. La onda sólo se conserva mediante opción explícita; incrementos de configuración/receptor son externos.'
        record('aerodinamica.cd0',newcd)
        for phase in ('to','landing','approach'):
            # El caller entrega polar limpia con incrementos de configuración.
            r['cd0_'+phase]=r['cd0']+(r['cd0_'+phase]-old)
    for phase in ('to','landing','approach'):
        answer=resolver_parametro(cfg,'aerodinamica.cd0_'+phase,inputs)
        if answer is not None:
            r['cd0_'+phase]=record('aerodinamica.cd0_'+phase,answer)
    for phase in ('clean','to','landing','approach'):
        answer=resolver_parametro(cfg,'aerodinamica.clmax_'+phase,{**inputs,'fase':phase})
        if answer is not None:
            r['clmax_'+phase]=record('aerodinamica.clmax_'+phase,answer)
    for key in ('cd0','cd0_to','cd0_landing','cd0_approach','k'):
        if _number(r[key],key)<=0: raise ValueError('Polar seleccionada no positiva: '+key)
    if trace:
        r['estimaciones_aplicadas']=trace
        r['advertencias']=list(dict.fromkeys(warnings))
        if newcd is not None:
            r['metodo']='CD0 '+newcd['metodo']+'; sustitución de CD0 del modelo actual'
    r['diagnostico_raymer']=diagnosticar_raymer(cfg,geometry,r,h_m=h_m,mach=mach,configuracion=configuracion)
    r['ld_max_efectivo_limpio']=r['diagnostico_raymer']['polar_efectiva']['ld_max_limpio']
    return r


def diagnosticar_raymer(cfg,geometry=None,polar=None,*,h_m=None,mach=None,configuracion='clean'):
    """Diagnóstico sin resolver misión ni afirmar validación física.

    Puede llamarse DESPUÉS de añadir receptor y demás incrementos para que
    ``ld_max_limpio`` describa la polar realmente consumida por el solver.
    """
    opts=opciones(cfg)
    strategy=opts.get('estrategia_resuelta',{})
    result={'estrategia':opts.get('estrategia_aerodinamica','por_parametro'),
        'edicion_principal':opts.get('edicion'), 'configuracion':configuracion,
        'altitud_m':h_m,'mach':mach,
        'estrategia_resuelta':{key:deepcopy(strategy[key]) for key in ('nombre','edicion','origen_swet_s','alcance','selecciones_ignoradas','selecciones_reemplazadas','nota') if key in strategy},
        'advertencias':[], 'validacion_fisica':False}
    if opts.get('estrategia_resuelta',{}).get('selecciones_ignoradas'):
        result['advertencias'].append('La estrategia desactiva selecciones de resistencia: '+', '.join(opts['estrategia_resuelta']['selecciones_ignoradas']))
    if polar is None: return result
    ar=cfg['aerodinamica']['ar']
    cd,k=polar['cd0'],polar['k']
    effective={'cd0_limpio_total':cd,'k':k,'e_equivalente':1/(math.pi*ar*k),
        'ld_max_limpio':1/(2*math.sqrt(cd*k)),
        'cl_ld_max_limpio':math.sqrt(cd/k),
        'cd0_base_limpia':polar.get('cd0_base_limpia',polar.get('cd0_parasita',cd)),
        'delta_cd_onda':polar.get('delta_cd_onda',0.),
        'cd_excrescencias':polar.get('cd_excrescencias',0.),
        'delta_cd0_receptor':polar.get('delta_cd0_receptor',0.),
        'nota':'Máximo de ESTA polar parabólica al h/Mach indicado; no es L/D a cualquier CL ni valida la aerodinámica.'}
    for phase in ('to','landing','approach'):
        if 'cd0_'+phase in polar:
            effective['cd0_'+phase]=polar['cd0_'+phase]
            phase_k=polar.get('k_'+phase,k)
            effective['k_'+phase]=phase_k
            effective['e_equivalente_'+phase]=1/(math.pi*ar*phase_k)
            effective['ld_max_'+phase]=1/(2*math.sqrt(polar['cd0_'+phase]*phase_k))
    result['polar_efectiva']=effective
    if polar.get('inferencia_polar_inicial'):
        result['inferencia_polar_inicial']=deepcopy(polar['inferencia_polar_inicial'])
    trace=polar.get('estimaciones_aplicadas',{})
    target=trace.get('aerodinamica.ld_max',trace.get('ld_max_auxiliar',{})).get('valor')
    if target is not None:
        effective['ld_max_objetivo_base']=target
        effective['diferencia_ld_max_efectivo_menos_objetivo']=effective['ld_max_limpio']-target
    result['advertencias'].extend(polar.get('advertencias',[]))
    result['advertencias'].append('e de configuración limpia no predice el efecto de flaps/tren sobre k; revisar selectores específicos de configuración y datos experimentales.')
    if mach is not None and any(key in trace for key in ('aerodinamica.cd0','aerodinamica.e','ld_max_auxiliar','aerodinamica.ld_max')):
        result['advertencias'].append('Ruta Raymer global subsónica: la dependencia transónica/Mach de e y CD0 no queda validada. La onda conservada es una hipótesis independiente.')
    result['advertencias']=list(dict.fromkeys(result['advertencias']))
    return result
