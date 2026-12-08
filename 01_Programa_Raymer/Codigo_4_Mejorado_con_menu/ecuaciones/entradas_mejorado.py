"""Carga reproducible de requisitos, misión, perfiles y selectores.

No modifica los archivos leídos. Precedencia: base < requisitos < perfil <
parámetros por fila < misión CSV explícita. El cálculo conserva sus trazas.
"""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import math
from .raymer import PARAMETROS, cargar_catalogo


def leer_json(path):
    p=Path(path).expanduser().resolve()
    value=json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(value,dict):raise ValueError('El archivo debe contener un objeto JSON: '+str(p))
    return value,{'archivo':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}


def combinar(base,patch):
    result=deepcopy(base)
    for key,value in patch.items():
        if str(key).startswith('_') and key!='_ayuda':
            raise ValueError('No se admiten claves internas en entradas del usuario: '+key)
        result[key]=combinar(result.get(key,{}),value) if isinstance(value,dict) else deepcopy(value)
    return result


def validar_finitos(value,path=''):
    if isinstance(value,dict):
        for key,val in value.items():validar_finitos(val,path+'.'+key)
    elif isinstance(value,list):
        for i,val in enumerate(value):validar_finitos(val,path+f'[{i}]')
    elif isinstance(value,(int,float)) and not math.isfinite(value):
        raise ValueError('Número no finito: '+path)


def opciones_perfil(root,cfg,name):
    """Un perfil activa sólo métodos compatibles, no todos los CSV a la vez."""
    if name not in ('conservar','manual','historico_6','historico_7','componentes'):
        raise ValueError('Perfil desconocido: '+str(name))
    if name=='conservar':return None
    out={'activo':True,'edicion':'edicion_6' if name!='historico_7' else 'edicion_7',
         'clase':'jet_transport','permitir_mezcla_ediciones':False,'permitir_fuera_dominio':False,
         'entradas':{'mach_max':cfg.get('limites',{}).get('mach_max',.90),'kvs':1.,
                     'aircraft_name':'Boeing 747'},'parametros':{},'componentes':{}}
    for key in PARAMETROS:out['parametros'][key]={'modo':'modelo_actual'}
    if name=='manual':
        for key in PARAMETROS:
            section,field=key.split('.')
            value=cfg.get(section,{}).get(field)
            if isinstance(value,(int,float)) and value>0:
                out['parametros'][key]={'modo':'manual','valor':value}
        out['nota']='Sólo se fijan campos numéricos presentes; los ausentes conservan los selectores del caso base. Para vacío manual aporte We o fracción vacía.'
        return out
    if name=='componentes':
        out['estrategia_aerodinamica']='actual'
        out['nota']='Desglose por componentes con layout e hipótesis explícitas; no se garantiza precisión por elegir este perfil.'
        return out
    catalog=cargar_catalogo(root)['ediciones'][out['edicion']]['correlaciones']
    preferred={'aerodinamica.ar':'ar','aerodinamica.swet_s':'swet_s',
               'aerodinamica.cfe':'cf_equivalente','aerodinamica.k_ld':'k_ld',
               'aerodinamica.ld_max':'ld_maximo','aerodinamica.cd0':'cd0',
               'seleccion.tw_min':'tw_referencia','seleccion.ws_objetivo_n_m2':'ws_tipico',
               'masas.fraccion_vacio':'fraccion_vacio_basica',
               'propulsion.tsfc_crucero_h_inv':'tsfc_crucero',
               'geometria.vh':'volumen_cola_h','geometria.vv':'volumen_cola_v',
               'geometria.longitud_fuselaje_m':'longitud_fuselaje'}
    for path,method in preferred.items():
        if method in catalog:
            out['parametros'][path]={'modo':'historico','correlacion':method,'edicion':out['edicion'],'posicion_rango':.5}
    out['estrategia_aerodinamica']='raymer_first_order'
    out['nota']='AR/WS/TW y demás filas disponibles se estiman realmente. Rangos usan posición0.5 declarada; categorías de Swet requieren aeronave de referencia, no regresión continua.'
    if name=='historico_7':
        out['nota']+=' La edición7 aportada es parcial: complete manualmente AR, Cfe, Swet/S, KLD y fracciones de misión; no se importan tablas6 automáticamente.'
    return out


def cargar_entradas(root,*,base=None,requisitos=None,parametros=None,perfil='conservar',mision_csv=None):
    root=Path(root).resolve();files=[]
    cfg,record=leer_json(base or root/'datos/requisitos.json');files.append({'tipo':'base',**record})
    if requisitos:
        req,record=leer_json(requisitos);files.append({'tipo':'requisitos',**record})
        if 'requisitos_mision' in req:
            if 'mision' in req:raise ValueError('Use mision o requisitos_mision, no ambas secciones a la vez')
            req=dict(req);req['mision']=req.pop('requisitos_mision')
        unknown=set(req)-set(cfg)-{'academicos','zara','primer_orden','initial_sizing','limites','entradas_manuales_estimaciones','version_distribucion'}
        if unknown:raise ValueError('Secciones de requisitos desconocidas: '+', '.join(sorted(unknown)))
        cfg=combinar(cfg,req)
    option_file=cfg.get('estimaciones',{}).get('archivo')
    if option_file:
        opts,record=leer_json(root/option_file);files.append({'tipo':'opciones base',**record})
    else:opts={'activo':False,'parametros':{}}
    if cfg.get('estimaciones',{}).get('opciones'):
        opts=combinar(opts,cfg['estimaciones']['opciones'])
    base_actual=opts.get('estrategia_aerodinamica')=='actual'
    explicit=set();normalizations=[]
    profile=opciones_perfil(root,cfg,perfil)
    if profile is not None:
        if perfil=='manual':
            opts=deepcopy(opts);opts['activo']=True;opts['nota_perfil']=profile['nota']
            for key,spec in profile['parametros'].items():
                if spec.get('modo')=='manual':
                    opts.setdefault('parametros',{})[key]=spec;explicit.add(key)
            if profile['parametros']['masas.vacio_sin_crew_kg'].get('modo')=='manual':
                opts['parametros']['masas.fraccion_vacio']={'modo':'modelo_actual'}
        else:opts=profile
    if perfil=='componentes':
        cfg['aerodinamica']['metodo']='buildup';cfg['masas']['metodo_oew']='componentes'
    if parametros:
        patch,record=leer_json(parametros);files.append({'tipo':'parámetros',**record})
        if set(patch)<=set(PARAMETROS):patch={'parametros':patch}
        for name,spec in patch.get('parametros',{}).items():
            if name not in PARAMETROS:raise ValueError('Parámetro no reconocido: '+name)
            if isinstance(spec,(int,float)):
                patch['parametros'][name]={'modo':'manual','valor':spec}
        explicit.update(patch.get('parametros',{}))
        opts=combinar(opts,patch)
    resistance={'aerodinamica.'+name for name in ('e','swet_s','cfe','k_ld','ld_max','cd0',
        'cd0_to','cd0_landing','cd0_approach','factor_forma_ala','factor_forma_fuselaje','factor_forma_nacela')}
    active_explicit={k for k in explicit if opts.get('parametros',{}).get(k,{}).get('modo','modelo_actual')!='modelo_actual'}
    manual_cd0='aerodinamica.cd0' in active_explicit and opts['parametros']['aerodinamica.cd0'].get('modo')=='manual'
    switch=(bool(active_explicit & resistance) and (opts.get('estrategia_aerodinamica')=='actual' or
        base_actual and opts.get('estrategia_aerodinamica')=='por_parametro')) or (
        manual_cd0 and cfg.get('analisis',{}).get('etapa')!='first_order' and opts.get('estrategia_aerodinamica') not in ('por_parametro','raymer_first_order'))
    if switch:
        # En el núcleo legado la estrategia 'actual' anulaba incluso una fila
        # manual. La entrada más específica debe prevalecer y se registra.
        for key in resistance-explicit:opts.setdefault('parametros',{})[key]={'modo':'modelo_actual'}
        opts['estrategia_aerodinamica']='por_parametro'
        normalizations.append('Resistencia por parámetro: se respetan las filas explícitas y se desactivan auxiliares heredados que la estrategia anterior ignoraba.')
    for key,spec in opts.get('parametros',{}).items():
        if key not in PARAMETROS:raise ValueError('Parámetro no reconocido: '+key)
        if spec.get('modo','modelo_actual') not in ('modelo_actual','manual','historico'):
            raise ValueError('Modo inválido en '+key+'; use manual, historico o modelo_actual')
    # El cargador nativo lee este archivo y luego combina estas opciones.
    # Se utiliza un archivo de base existente y no se escribe en datos/.
    cfg['estimaciones']={'archivo':'datos/opciones_estimacion.json','opciones':opts}
    if mision_csv:
        p=Path(mision_csv).expanduser().resolve()
        if not p.is_file():raise ValueError('No existe el CSV de misión: '+str(p))
        cfg['mision']['archivo_segmentos']=str(p)
        files.append({'tipo':'misión CSV','archivo':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    cfg['version_distribucion']='codigo_4_MEJORADO_1.0'
    nominal=cfg.get('mision',{}).get('alcance_nominal_destino_nmi')
    if nominal is not None:
        cfg['mision']['alcance_nmi']=nominal
        cfg['mision']['alcance_total_destino_nmi']=nominal
    cfg['carga_entradas']={'perfil':perfil,'archivos':files,'normalizaciones':normalizations,
        'prioridad':'base < requisitos < perfil < selectores por parámetro < CSV explícito',
        'nota':'Los modos y fuentes efectivamente evaluados aparecen en estimaciones_aplicadas/estimaciones_resueltas.'}
    validar_finitos(cfg)
    return cfg


def guardar_entradas(cfg,path):
    """Snapshot público, sin catálogos/cache internos ni modificación de fuentes."""
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    public={k:v for k,v in cfg.items() if not k.startswith('_')}
    p.write_text(json.dumps(public,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    return p
