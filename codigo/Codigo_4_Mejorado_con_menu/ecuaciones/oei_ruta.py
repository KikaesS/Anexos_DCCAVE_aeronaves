"""Envolvente y descenso OEI conceptuales, sin AFM, terreno ni despacho.

14CFR25.123 publica reducciones de gradiente bruto a neto; no prescribe
mantener altitud de crucero después del fallo. Aquí se calcula capacidad a
máximo continuo y se informa por separado de cualquier requisito del usuario.
"""
from copy import deepcopy
import math
from .atmosfera import isa,G
from .aerodinamica import parametros_estado
from .propulsion import estado_motor,empuje_referencia_n,incremento_cd_oei,gasto_combustible_kg_s


def punto_oei(cfg,geometry,mapa,masa_kg,h_m,mach,motores_operativos=None):
    if masa_kg<=0:raise ValueError('Masa OEI positiva requerida')
    n=cfg['propulsion']['numero_motores'];op=n-1 if motores_operativos is None else motores_operativos
    if not 1<=op<n:raise ValueError('Análisis OEI requiere al menos un motor inoperativo')
    at=isa(h_m);v=mach*at['a_m_s'];q=.5*at['rho_kg_m3']*v*v
    area=geometry['ala']['superficie_m2'];cl=masa_kg*G/(q*area)
    polar=parametros_estado(cfg,h_m,mach,geometry)
    motor=estado_motor(cfg,mapa,h_m,mach,rating='max_continuo',motores_operativos=op)
    available=geometry['propulsion']['empuje_total_neto_n']*motor['alpha']
    drag=q*area*(polar['cd0']+incremento_cd_oei(cfg)*(n-op)+polar['k']*cl*cl)
    gross=(available-drag)/(masa_kg*G)
    reduction=({2:.011,3:.014,4:.016}[n] if n-op==1 else {3:.003,4:.005}.get(n,0.))
    return {'altitud_m':h_m,'mach':mach,'masa_kg':masa_kg,'motores_operativos':op,
        'empuje_disponible_n':available,'resistencia_n':drag,'gradiente_bruto':gross,
        'reduccion_neta':reduction,'gradiente_neto':gross-reduction,'roc_m_s':v*gross,
        'velocidad_m_s':v,'cl':cl,'clmax':polar['clmax_clean'],
        'perdida_cumple':cl<=polar['clmax_clean'],'tsfc_h_inv':motor['tsfc_h_inv'],
        'rating':'max_continuo','origen_rating':motor['origen_rating']}


def mejor_punto(cfg,geometry,mapa,masa_kg,h_m,motores_operativos=None):
    settings=cfg.get('oei_ruta',{})
    lo=max(min(mapa.m),settings.get('mach_min',.25));hi=min(max(mapa.m),settings.get('mach_max',cfg['mision']['mach_crucero']))
    if lo<=0 or hi<lo:raise ValueError('Rango Mach OEI inválido para el mapa disponible')
    points=[punto_oei(cfg,geometry,mapa,masa_kg,h_m,lo+(hi-lo)*i/30,motores_operativos) for i in range(31)]
    valid=[p for p in points if p['perdida_cumple']]
    if not valid:return None
    return max(valid,key=lambda p:p['roc_m_s'])


def analizar_oei(cfg,geometry,mapa,m0,mission):
    settings=cfg.get('oei_ruta',{})
    beta=settings.get('beta',.9);mass=m0*beta
    if not math.isfinite(beta) or beta<=0:raise ValueError('Beta de estudio OEI debe ser positiva y finita')
    heights=settings.get('altitudes_m',mapa.h)
    if any(not math.isfinite(h) for h in heights):raise ValueError('Altitudes OEI deben ser finitas')
    heights=sorted(set(heights))
    rows=[]
    for h in heights:
        if min(mapa.h)<=h<=max(mapa.h):
            best=mejor_punto(cfg,geometry,mapa,mass,h)
            if best is not None:rows.append({**best,'beta':beta})
    # El techo se acota dentro del mapa. No extrapolar como si hubiera datos.
    ceiling=None;ceiling_kind='sin cruce disponible'
    for low,high in zip(rows,rows[1:]):
        if low['roc_m_s']>=0 and high['roc_m_s']<0:
            a,b=low['altitud_m'],high['altitud_m']
            for _ in range(22):
                mid=(a+b)/2;p=mejor_punto(cfg,geometry,mapa,mass,mid)
                if p is not None and p['roc_m_s']>=0:a=mid
                else:b=mid
            ceiling=(a+b)/2;ceiling_kind='cruce bruto ROC=0 dentro de mapa'
            break
    if rows and rows[-1]['roc_m_s']>=0:
        ceiling=rows[-1]['altitud_m'];ceiling_kind='igual o superior al máximo estudiado; no se conoce por encima'
    for row in rows:row.update(techo_oei_m=ceiling,techo_tipo=ceiling_kind)
    drift=[]
    if settings.get('simular_descenso',True):
        h=min(settings.get('altitud_fallo_m',11000.),max(mapa.h));t=0.;m=mass
        dt=settings.get('paso_s',30.);maximum=settings.get('duracion_max_s',3600.)
        if dt<=0 or maximum<0:raise ValueError('Paso/duración de descenso OEI inválidos')
        while t<=maximum and h>=min(mapa.h):
            p=mejor_punto(cfg,geometry,mapa,m,h)
            if p is None:break
            drift.append({**p,'tiempo_s':t,'combustible_consumido_kg':mass-m})
            if p['roc_m_s']>=-.02:break
            step=min(dt,maximum-t)
            if step<=0:break
            m-=gasto_combustible_kg_s(p['tsfc_h_inv'],p['empuje_disponible_n'])*step
            h=max(min(mapa.h),h+p['roc_m_s']*step);t+=step
            if h<=min(mapa.h):break
    # Mantener el crucero sólo es restricción cuando se solicita. Se evalúa
    # al Mach prescrito, sin sustituirlo por el Mach optimizado de drift-down.
    # Para cada condición del perfil se usa su masa más exigente observada.
    cruise_conditions={}
    explicit=any(k in settings for k in ('altitud_crucero_m','mach_crucero','masa_crucero_kg'))
    if not explicit:
        for state in mission.get('estados_trayectoria',[]):
            if state.get('tipo')!='crucero' or state.get('grupo','mision')!='mision':continue
            key=(state['h'],state['mach'])
            cruise_conditions[key]=max(cruise_conditions.get(key,0.),state['masa_kg'])
    if not cruise_conditions:
        height=settings.get('altitud_crucero_m',settings.get('altitud_fallo_m',11000.))
        mach=settings.get('mach_crucero',cfg['mision']['mach_crucero'])
        cruise_conditions[height,mach]=settings.get('masa_crucero_kg',mass)
    cruise_points=[]
    for (height,mach),cruise_mass in cruise_conditions.items():
        try:
            p=punto_oei(cfg,geometry,mapa,cruise_mass,height,mach)
            p['cumple_mantener_crucero']=p['gradiente_bruto']>=-1e-10 and p['perdida_cumple']
            cruise_points.append(p)
        except (ValueError,ZeroDivisionError) as exc:
            cruise_points.append({'altitud_m':height,'mach':mach,'masa_kg':cruise_mass,
                'cumple_mantener_crucero':False,'error':str(exc)})
    cruise_check={'exigido':bool(settings.get('exigir_mantener_crucero',False)),
        'cumple':all(p['cumple_mantener_crucero'] for p in cruise_points),
        'criterio':'Gradiente bruto >= 0 y CL <= CLmax al Mach y masa prescritos; no cumplimiento de obstáculos/AFM.',
        'origen_condiciones':'punto explícito de oei_ruta' if explicit else 'perfil de crucero; fallback punto de estudio si no hay crucero integrado',
        'puntos':cruise_points}
    return {'envolvente':rows,'drift_down':drift,'techo_oei_m':ceiling,'techo_tipo':ceiling_kind,
        'requisito_mantener_crucero':settings.get('exigir_mantener_crucero',False),
        'comprobacion_mantener_crucero':cruise_check,
        'fuente':'14CFR25.123(b), reducciones netas de gradiente; 121.191 requiere AFM y obstáculos.',
        'limites':['Modelo puntual a velocidad optimizada por rejilla; descenso cuasiestacionario, sin transitorio de desaceleración.',
            'Sin terreno, hielo, viento, aeropuertos de desvío ni AFM: no demuestra cumplimiento operacional.',
            'Mapa sintético o ratingproxy no valida el techo ni la trayectoria reales.']}
