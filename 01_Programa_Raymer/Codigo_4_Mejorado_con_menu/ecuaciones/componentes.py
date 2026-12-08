"""Escalado relativo por componentes, sin atribuirlo a FLOPS.

Cada masa base es f_i*(OEW_ref-crew_ref)*producto((x/x_ref)**p_i).
Fracciones, exponentes y estaciones son hipótesis visibles en JSON. El ancla
reproduce un OEW de referencia; no constituye validación de sus componentes.
"""
from functools import lru_cache
import json
import math
from pathlib import Path


@lru_cache(maxsize=1)
def modelo_predeterminado():
    """Datos del modelo; tratar el resultado como solo lectura."""
    path = Path(__file__).resolve().parents[1] / "datos" / "modelo_componentes.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def obtener_modelo(cfg=None, modelo=None):
    if modelo is not None:
        return modelo
    configured=(cfg or {}).get("_modelo_componentes")
    return configured if configured is not None else modelo_predeterminado()


def positivo(valor, nombre):
    if not isinstance(valor, (int, float)) or not math.isfinite(valor) or valor <= 0:
        raise ValueError(f"{nombre} debe ser positivo y finito")
    return valor


def variables(m0, cfg, geometry):
    """Magnitudes dimensionales SI y coseno de flecha para los escalados."""
    wing, fus = geometry["ala"], geometry["fuselaje"]
    g, p = cfg["geometria"], cfg["masas"]
    if not 0 <= g["flecha_cuarto_cuerda_deg"] < 75:
        raise ValueError("Modelo por componentes admite flecha de 0 a menos de 75 grados")
    vals = {
        "mtow":m0, "superficie":wing["superficie_m2"],
        "envergadura":wing["envergadura_m"],
        "ar":wing["envergadura_m"]**2/wing["superficie_m2"],
        "espesor_relativo":g["espesor_relativo"],
        "cos_flecha":math.cos(math.radians(g["flecha_cuarto_cuerda_deg"])),
        "longitud":fus["longitud_m"], "diametro":fus["diametro_equivalente_m"],
        "horizontal":geometry["empenajes"]["horizontal_m2"],
        "vertical":geometry["empenajes"]["vertical_m2"],
        "empuje_motor":geometry["propulsion"]["empuje_motor_neto_n"],
        "numero_motores":cfg["propulsion"]["numero_motores"],
        "n_ultimo":p.get("n_ultimo", 3.75),
        "factor_sistemas":p.get("factor_sistemas", 1.0),
        "factor_tren":p.get("factor_tren", 1.0)
    }
    for key, val in vals.items():
        positivo(val, key)
    return vals


def variables_referencia(modelo):
    r = modelo["referencia"]
    return {"mtow":r["mtow_kg"], "superficie":r["superficie_m2"],
            "envergadura":r["envergadura_m"], "ar":r["envergadura_m"]**2/r["superficie_m2"],
            "espesor_relativo":r["espesor_relativo"],
            "cos_flecha":math.cos(math.radians(r["flecha_deg"])),
            "longitud":r["longitud_m"], "diametro":r["diametro_m"],
            "horizontal":r["horizontal_m2"], "vertical":r["vertical_m2"],
            "empuje_motor":r["empuje_motor_neto_n"], "numero_motores":r["numero_motores"],
            "n_ultimo":r["n_ultimo"], "factor_sistemas":r["factor_sistemas"],
            "factor_tren":r["factor_tren"]}


def estimar_componentes(m0, cfg, geometry, modelo=None):
    """Devuelve filas de vacío sin crew; con estaciones para el cálculo de CG.

    Las partidas de tripulación e incrementos VVIP se añaden en pesos.masas.
    Se usa z=0 en el eje de referencia del fuselaje, positivo hacia arriba.
    """
    model = obtener_modelo(cfg, modelo)
    current, reference = variables(m0, cfg, geometry), variables_referencia(model)
    rows = model["componentes"]
    fractions = [r["fraccion_vacio_ref"] for r in rows]
    if not rows or any(not math.isfinite(f) or f < 0 for f in fractions) or abs(sum(fractions)-1) > 1e-8:
        raise ValueError("Fracciones de componentes deben ser no negativas y sumar uno")
    ref_empty = positivo(model["referencia"]["oew_kg"]-model["referencia"]["crew_kg"], "Vacío de referencia sin crew")
    tech = positivo(cfg["masas"]["factor_tecnologia_oew"], "Factor tecnológico")
    lf, diam = current["longitud"], current["diametro"]
    le = geometry["ala"].get("x_lemac_m",cfg["estabilidad"]["x_lemac_fraccion_lf"]*lf)
    out = []
    for component in rows:
        scale, ratios = 1.0, {}
        for key, power in component["exponentes"].items():
            if key not in current or not math.isfinite(power):
                raise ValueError(f"Exponente o variable inválida en {component['grupo']}: {key}")
            ratio = current[key]/positivo(reference[key], f"Referencia {key}")
            ratios[key] = ratio
            scale *= ratio**power
        mass = ref_empty*component["fraccion_vacio_ref"]*scale*tech
        if not math.isfinite(mass) or mass < 0:
            raise ValueError(f"Masa no válida en componente {component['grupo']}")
        station = component["estacion"]
        if station["tipo"] == "ala":
            x = le+station["mac"]*geometry["ala"]["mac_m"]
        elif station["tipo"] == "fuselaje":
            x = station["x_fraccion_lf"]*lf
        else:
            raise ValueError("Tipo de estación de componente desconocido")
        z = station.get("z_fraccion_d", 0)*diam
        if not (math.isfinite(x) and math.isfinite(z)):
            raise ValueError("Estaciones de componente no finitas")
        out.append({"grupo":component["grupo"], "masa_kg":mass, "x_m":x, "z_m":z,
                    "masa_referencia_kg":ref_empty*component["fraccion_vacio_ref"],
                    "factor_escala":scale*tech, "ratios":ratios,
                    "categoria":"vacio_sin_crew", "metodo":"escalado conceptual calibrable"})
    return aplicar_seleccion_historica(out,m0,cfg,geometry)


GRUPOS_RAYMER={
    'ala':'Ala',
    'fuselaje':'Fuselaje',
    'cola_horizontal':'Estabilizador horizontal',
    'cola_vertical':'Estabilizador vertical',
    'tren_principal':'Tren de aterrizaje',
    'tren_morro':'Tren de aterrizaje',
}


def _selecciones_historicas(cfg):
    """Opciones de componentes activas; nunca suplanta una edición ausente."""
    options=cfg.get('_opciones_estimacion',{})
    if not options.get('activo',False):
        return {}
    specs=options.get('componentes',{})
    if not isinstance(specs,dict):
        raise ValueError('opciones_estimacion.componentes debe ser un objeto')
    selected={}
    for component,spec in specs.items():
        if component not in GRUPOS_RAYMER:
            raise ValueError('Componente histórico no admitido: '+component)
        if not isinstance(spec,dict):
            raise ValueError('La selección de '+component+' debe ser un objeto')
        mode=spec.get('modo','modelo_actual')
        if mode not in ('modelo_actual','historico'):
            raise ValueError('Modo de componente no admitido: '+str(mode))
        if mode=='historico':
            if spec.get('edicion',options.get('edicion','edicion_6'))!='edicion_6':
                raise ValueError('Pesos por componentes sólo documentados en edicion_6')
            if not isinstance(spec.get('entradas',{}),dict):
                raise ValueError('Entradas auxiliares de '+component+' deben ser un objeto SI')
            selected[component]=spec
    if ('tren_principal' in selected)!=('tren_morro' in selected):
        raise ValueError('Tren Raymer requiere principal y morro históricos juntos; no hay reparto supuesto del tren actual')
    return selected


def _entradas_derivadas_raymer(component,m0,cfg,geometry):
    """Sólo magnitudes ya definidas en la geometría/entradas del proyecto.

    Wdg=m0 es la adopción del peso actual como peso de diseño de vuelo.
    El espesor uniforme actual se interpreta como espesor raíz. Estas
    convenciones figuran en la trazabilidad; pueden sustituirse en entradas.
    Scsw, L/D estructurales, estaciones locales, radios de giro, factores K y
    datos de tren se exigen como auxiliares: no se deducen de otras magnitudes.
    """
    wing=geometry['ala'];fus=geometry['fuselaje'];g=cfg['geometria']
    tail=geometry.get('empenajes',{})
    shapes=geometry.get('superficies_detalle',{})
    data={};origins={}

    def add(key,value,origin):
        if value is not None:
            data[key]=value
            origins[key]=origin

    if component not in ('tren_principal','tren_morro'):
        add('masa_diseno_kg',m0,'Peso actual del cierre adoptado como Wdg de diseño de vuelo')
        add('nz_ultimo',cfg['masas'].get('n_ultimo'),'masas.n_ultimo; ya es último, sin multiplicar por1.5')
    if component=='ala':
        add('superficie_m2',wing['superficie_m2'],'Geometría actual del ala')
        add('ar',wing['envergadura_m']**2/wing['superficie_m2'],'b²/S del ala actual')
        add('espesor_relativo_raiz',g.get('espesor_relativo'),'Espesor uniforme del modelo actual adoptado en raíz')
        add('taper',g.get('taper'),'geometria.taper')
        add('flecha_cuarto_deg',g.get('flecha_cuarto_cuerda_deg'),'geometria.flecha_cuarto_cuerda_deg')
    elif component=='fuselaje':
        add('superficie_mojada_m2',fus.get('superficie_mojada_m2'),'Mojada geométrica aproximada del modelo actual, no CAD')
        add('envergadura_m',wing['envergadura_m'],'Envergadura actual del ala')
        add('taper_ala',g.get('taper'),'geometria.taper')
        add('flecha_ala_cuarto_deg',g.get('flecha_cuarto_cuerda_deg'),'Flecha del ala actual, cuarto de cuerda')
    elif component in ('cola_horizontal','cola_vertical'):
        name='horizontal' if component=='cola_horizontal' else 'vertical'
        shape=shapes.get(name,{})
        surface=tail.get(name+'_m2');ar=shape.get('ar')
        add('superficie_m2',surface,'Área actual de cola '+name)
        add('ar',ar,'AR de la geometría auxiliar actual de cola '+name)
        add('brazo_m',g.get('brazo_'+name+'_m'),'Brazo configurado ala-cola '+name)
        if component=='cola_horizontal':
            if surface is not None and ar is not None:
                add('envergadura_m',math.sqrt(positivo(surface,'Área horizontal')*positivo(ar,'AR horizontal')),'sqrt(SH*ARH) de geometría actual')
        else:
            add('espesor_relativo_raiz',shape.get('espesor_relativo'),'Espesor uniforme de cola actual adoptado en raíz')
    return data,origins


def aplicar_seleccion_historica(rows,m0,cfg,geometry):
    """Sustituye partidas elegidas; conserva todas las demás sin renormalizar.

    Contrato JSON::

      componentes: {ala: {modo: historico, edicion: edicion_6,
                          entradas: {area_control_m2: ...}}}

    Las entradas auxiliares SI reemplazan valores derivados cuando se dan.
    El tren principal+morro sustituye UNA partida conjunta por su suma. Las
    estaciones del reparto actual siguen siendo hipótesis configurables de CG;
    el método de pesos Raymer no proporciona nuevas estaciones.
    """
    selected=_selecciones_historicas(cfg)
    if not selected:
        return rows
    # Imports locales: geometria importa componentes durante su inicialización.
    from .raymer_componentes import calcular_componente,cargar_catalogo
    root=cfg.get('_raymer_catalogo',{}).get('_raiz')
    catalog=cargar_catalogo(Path(root)/'edicion_6' if root is not None else None)
    groups={}
    for key in selected:
        groups.setdefault(GRUPOS_RAYMER[key],[]).append(key)
    for group in groups:
        if sum(row['grupo']==group for row in rows)!=1:
            raise ValueError('Selección Raymer necesita una partida única del modelo actual: '+group)
    out=[]
    for original in rows:
        group=original['grupo']
        if group not in groups:
            out.append(original)
            continue
        estimates=[]
        for key in groups[group]:
            inputs,origins=_entradas_derivadas_raymer(key,m0,cfg,geometry)
            manual=selected[key].get('entradas',{})
            inputs.update(manual)
            origins.update({name:'Entrada auxiliar/override explícito del selector' for name in manual})
            try:
                answer=calcular_componente(key,inputs,catalog)
            except ValueError as exc:
                raise ValueError('Componente '+key+': '+str(exc)) from exc
            unused=set(manual)-set(answer['entradas_usadas'])
            if unused:
                raise ValueError('Entradas auxiliares no usadas en '+key+': '+', '.join(sorted(unused)))
            answer.update(componente=key,origen_entradas={name:origins[name] for name in answer['entradas_usadas']})
            answer['advertencias'].append('Estación de CG conservada del reparto actual; Raymer estima masa, no posición')
            if cfg['masas']['factor_tecnologia_oew']!=1.:
                answer['advertencias'].append('factor_tecnologia_oew no aplicado a esta partida histórica; resultado de fórmula sin escalado tecnológico adicional')
            estimates.append(answer)
        row=dict(original)
        row.update(masa_kg=sum(e['masa_kg'] for e in estimates),masa_modelo_actual_kg=original['masa_kg'],
            factor_escala=None,ratios={},metodo='Raymer6 cargo/transport: fórmula publicada, entradas SI convertidas a British',
            estimaciones_historicas=estimates,estacion_metodo='Estación configurable del modelo actual; no predicción Raymer')
        out.append(row)
    return out
