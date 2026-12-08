"""Ascenso por potencia excedente: el tiempo es resultado, no requisito.

Balance de energía específica (NASA-TM-89659, 1987, pp.46–48, Ecs.26–27):
    V*(T-D)/(m*g) = dh/dt + V/g*dV/dt.
Para una ley V(h), hdot=(T-D)*V/[m*g*(1+V/g*dVdh)]. Se integran masa,
tiempo y distancia horizontal con h como variable independiente. No es un
optimizador de velocidades ni un modelo AFM; usa L≈W, aire quieto y polar
cuasiestacionaria. La calidad del mapa/TSFC sigue siendo la de las entradas.
https://ntrs.nasa.gov/citations/19880002303
https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/forces-in-a-climb/
"""
from bisect import bisect_left, bisect_right
import math

from .atmosfera import isa, G
from .aerodinamica import parametros_estado
from .propulsion import estado_motor, empuje_referencia_n, incremento_cd_oei, gasto_combustible_kg_s


class AscensoInviable(ValueError):
    """Un perfil no realizable; conserva causa/estado para el diagnóstico."""
    def __init__(self,codigo,mensaje,estado=None):
        super().__init__('Ascenso por energía inviable ['+codigo+']: '+mensaje)
        self.codigo=codigo
        self.estado=estado or {}


def integrar_ascenso_energia(masa_inicial,area,h0,h1,mach0,mach1,cfg,mapa,*,
        fraccion_empuje=1.0,rating_motor='max_continuo',schedule=None,
        masa_referencia_kg=None,guardar=True,tipo_segmento='ascenso',
        motores_operativos=None,rating_anterior=None,tiempo_rating_inicial_s=0.0,
        configuracion=None,tiempo_max_s=None,cache_aerodinamica=None):
    """Devuelve (masa_final, detalle), compatible con integrar_trayectoria.

    rating_motor se mantiene durante todo el segmento; un límite conocido
    excedido genera AscensoInviable, nunca un cambio de rating automático.
    fraccion_empuje multiplica el empuje disponible de dicho rating (0<f<=1).
    La TSFC del mapa se conserva a esa fracción: no hay deck de throttle.
    schedule opcional: lista ordenada de {altitud_m,mach}, que cubre h0..h1;
    sus Mach en los extremos deben coincidir con mach0/mach1. Por defecto se
    usa Mach lineal. Configuración predeterminada clean, sin despliegue de
    flaps automático por altitud. El llamador define TO por tramo si procede.

    mision.paso_altitud_energia_m (50 m por defecto) y paso_integracion_s
    limitan el paso; paso doble RK4 controla error de tiempo/masa/distancia.
    mision.tiempo_max_ascenso_s (14400 s) es un tope de diagnóstico, no una
    duración de diseño. No incluye transferencia de combustible ni viento.
    """
    vals=(masa_inicial,area,h0,h1,mach0,mach1,fraccion_empuje,tiempo_rating_inicial_s)
    if any(not math.isfinite(v) for v in vals):raise ValueError('Entradas de ascenso deben ser finitas')
    if min(masa_inicial,area,mach0,mach1)<=0 or h0<0 or h1<=h0 or h1>20000:
        raise ValueError('Ascenso requiere masa/área/Mach positivos y 0<=h0<h1<=20000m')
    if not 0<fraccion_empuje<=1 or tiempo_rating_inicial_s<0:
        raise ValueError('Fracción de empuje en (0,1] y tiempo acumulado no negativo requeridos')
    if rating_motor not in ('takeoff','max_continuo','go_around'):raise ValueError('Rating de ascenso desconocido')
    config=configuracion or 'clean'
    if config not in ('clean','to','approach','landing'):raise ValueError('Configuración de ascenso desconocida')
    n=cfg['propulsion']['numero_motores']
    operating=n if motores_operativos is None else motores_operativos
    if type(operating) is not int or not 1<=operating<=n:raise ValueError('Número de motores operativos inválido')
    reference_mass=masa_inicial if masa_referencia_kg is None else masa_referencia_kg
    if not math.isfinite(reference_mass) or reference_mass<=0:raise ValueError('Masa de referencia de ascenso inválida')
    reference_thrust=empuje_referencia_n(cfg,reference_mass,cfg.get('_tw_actual',cfg['seleccion']['tw_min']))
    req=cfg['mision']
    dt_max=req['paso_integracion_s']
    dh_max=req.get('paso_altitud_energia_m',50.)
    timeout=req.get('tiempo_max_ascenso_s',14400.) if tiempo_max_s is None else tiempo_max_s
    delta=req.get('delta_isa_k',0.)
    if any(not math.isfinite(v) or v<=0 for v in (dt_max,dh_max,timeout)) or not math.isfinite(delta):
        raise ValueError('Pasos y duración máxima de ascenso deben ser positivos y finitos')
    points=[(h0,mach0),(h1,mach1)] if schedule is None else [(float(p['altitud_m']),float(p['mach'])) for p in schedule]
    if len(points)<2 or any(not math.isfinite(h) or not math.isfinite(m) or m<=0 for h,m in points):
        raise ValueError('Schedule requiere al menos dos puntos de altitud/Mach finitos y Mach positivo')
    if any(b[0]<=a[0] for a,b in zip(points,points[1:])) or points[0][0]>h0 or points[-1][0]<h1:
        raise ValueError('Schedule debe crecer estrictamente en altitud y cubrir h0..h1')
    axes=[p[0] for p in points]
    def speed_law(h,left=False):
        i=(bisect_left(axes,h) if left else bisect_right(axes,h))-1
        i=max(0,min(i,len(points)-2));(ha,ma),(hb,mb)=points[i:i+2]
        slope=(mb-ma)/(hb-ha)
        return ma+slope*(h-ha),slope
    if any(abs(speed_law(h)[0]-m)>1e-8 for h,m in ((h0,mach0),(h1,mach1))):
        raise ValueError('Mach inicial/final no coincide con el schedule explícito')
    cuts=sorted(set([h0,h1]+[h for h in axes if h0<h<h1]+([11000.] if h0<11000<h1 else [])))
    cache=cache_aerodinamica if cache_aerodinamica is not None else {}
    cd_oei=incremento_cd_oei(cfg)*(n-operating) if operating<n else 0.
    previous_elapsed=tiempo_rating_inicial_s if rating_anterior==rating_motor else 0.
    warnings=['Ascenso cuasiestacionario con L aproximadamente W; sin optimizar velocidad, sin viento ni AFM.',
              'Tiempo calculado con empuje disponible; no se aumenta el motor para cumplir una duración de ascenso.']
    if fraccion_empuje<1:
        warnings.append('TSFC de rating conservada a empuje parcial: no existe dependencia throttle independiente en este modelo.')
    states=[]

    def evaluate(h,y,left=False):
        mass,t,distance=y
        if not math.isfinite(mass) or mass<=0:raise AscensoInviable('masa_agotada','Masa total no positiva',{'h':h,'masa_kg':mass})
        mach,dmdh=speed_law(h,left)
        at_key=('energia_atmosfera',h,delta)
        if at_key not in cache:cache[at_key]=isa(h,delta)
        at=cache[at_key];v=mach*at['a_m_s']
        dadh=-.0065*at['a_m_s']/(2*at['T_k']) if h<11000 or (left and h==11000) else 0.
        dvdh=dmdh*at['a_m_s']+mach*dadh
        factor=1+v/G*dvdh
        q=.5*at['rho_kg_m3']*v*v;cl=mass*G/(q*area)
        key=(h,mach)
        if key not in cache:cache[key]=parametros_estado(cfg,h,mach)
        polar=cache[key]
        cd0=polar['cd0' if config=='clean' else 'cd0_'+config]+cd_oei
        k=polar.get('k_'+config,polar['k']);clmax=polar['clmax_'+config]
        cd=cd0+k*cl*cl;drag=q*area*cd
        key=('energia_motor',h,mach,rating_motor,operating,delta)
        if key not in cache:
            cache[key]=estado_motor(cfg,mapa,h,mach,rating=rating_motor,motores_operativos=operating,delta_isa_k=delta)
        motor=cache[key];alpha=motor['alpha'];available=reference_thrust*alpha
        thrust=fraccion_empuje*available;excess=thrust-drag
        base={'h':h,'mach':mach,'masa_kg':mass,'tiempo_local_s':t,'cl':cl,'clmax':clmax,
            'factor_energia':factor,'resistencia_n':drag,'empuje_disponible_n':available,
            'empuje_requerido_n':thrust,'rating':rating_motor}
        if factor<=1e-8:raise AscensoInviable('factor_energia','1+V/g*dVdh no positivo o singular',base)
        if cl>clmax*(1+1e-10):raise AscensoInviable('perdida','CL supera CLmax de la configuración',base)
        if excess<=0:raise AscensoInviable('sin_potencia_excedente','El empuje aplicado no supera la resistencia',base)
        hdot=excess*v/(mass*G*factor)
        if not math.isfinite(hdot) or not 0<hdot<v:
            raise AscensoInviable('cinematica','Velocidad vertical no positiva o mayor que velocidad verdadera',base)
        rating_elapsed=previous_elapsed+t;limit=motor['limite_tiempo_s']
        temporal=True if rating_motor=='max_continuo' else rating_elapsed<=limit+1e-8 if limit is not None else None
        if temporal is False:raise AscensoInviable('limite_rating','Tiempo acumulado supera el límite conocido; dividir el perfil por rating',dict(base,tiempo_rating_s=rating_elapsed,limite_tiempo_rating_s=limit))
        burn=gasto_combustible_kg_s(motor['tsfc_h_inv'],thrust)
        dvdt=dvdh*hdot
        energy=drag+mass*G*hdot/v+mass*dvdt
        st={**base,'beta':mass/reference_mass,'velocidad_m_s':v,'q_pa':q,'cd':cd,'ld':cl/cd,
            'cd0':cd0,'k':k,'configuracion':config,'dhdt_m_s':hdot,'dh_dt_m_s':hdot,
            'dvdt_m_s2':dvdt,'dv_dt_m_s2':dvdt,'dV_dh':dvdh,
            'empuje_energia_n':energy,'residuo_energia_n':energy-thrust,
            'alpha':alpha,'tsfc_h_inv':motor['tsfc_h_inv'],'gasto_combustible_kg_s':burn,
            'motores_operativos':operating,'ratio_empuje':fraccion_empuje,'throttle_requerido':fraccion_empuje,
            'margen_empuje_n':available-thrust,'origen_rating':motor['origen_rating'],
            'tiempo_rating_s':rating_elapsed,'limite_tiempo_rating_s':limit,'rating_temporal_cumple':temporal,
            'empuje_idle_n':0.,'transferencia_neta_kg_s':0.,'consumo_fuera_capacidad':False,
            'drag_adicional_descenso_n':0.,'capacidad_drag_adicional_n':0.,'drag_adicional_cumple':True,
            'tipo':tipo_segmento,'metodo_trayectoria':'energia_disponible'}
        return (-burn/hdot,1/hdot,math.sqrt(v*v-hdot*hdot)/hdot),st,motor['advertencias']

    def rk4(h,y,dh):
        a,sa,wa=evaluate(h,y)
        b,sb,wb=evaluate(h+dh/2,tuple(v+dh*d/2 for v,d in zip(y,a)))
        c,sc,wc=evaluate(h+dh/2,tuple(v+dh*d/2 for v,d in zip(y,b)))
        d,sd,wd=evaluate(h+dh,tuple(v+dh*d for v,d in zip(y,c)),left=True)
        result=tuple(v+dh*(aa+2*bb+2*cc+dd)/6 for v,aa,bb,cc,dd in zip(y,a,b,c,d))
        return result,[sa,sb,sc,sd],wa+wb+wc+wd

    h=h0;y=(masa_inicial,0.,0.);steps=0;minimum=maximum=masa_inicial
    _,first,ww=evaluate(h,y);warnings.extend(ww)
    end=first
    if guardar:states.append(first)
    while h<h1-1e-8:
        if y[1]>=timeout:raise AscensoInviable('tiempo_maximo','No alcanza la altitud dentro del límite de diagnóstico',{'h':h,'tiempo_local_s':y[1],'tiempo_max_s':timeout})
        _,start,_=evaluate(h,y)
        next_cut=next(c for c in cuts if c>h+1e-8)
        dh=min(dh_max,next_cut-h,start['dh_dt_m_s']*dt_max)
        if dh<=max(1.,abs(h))*1e-13:
            raise AscensoInviable('sin_progreso_numerico','Tasa de ascenso demasiado pequeña para resolver el avance',start)
        for attempt in range(30):
            whole,_,_=rk4(h,y,dh)
            middle,part1,w1=rk4(h,y,dh/2)
            refined,part2,w2=rk4(h+dh/2,middle,dh/2)
            elapsed=refined[1]-y[1]
            error=max(abs(refined[0]-whole[0])/.002,abs(refined[1]-whole[1])/.02,
                      abs(refined[2]-whole[2])/.2)
            if error<=1 and elapsed<=dt_max*(1+1e-6):break
            dh*=.5
        else:raise AscensoInviable('error_integracion','RK4 no converge al reducir el paso',start)
        h+=dh;y=refined;steps+=1
        if y[1]>timeout:raise AscensoInviable('tiempo_maximo','No alcanza la altitud dentro del límite de diagnóstico',{'h':h,'tiempo_local_s':y[1],'tiempo_max_s':timeout})
        accepted=part1+part2
        _,end,we=evaluate(h,y,left=h==h1)
        accepted.append(end)
        minimum=min(minimum,*(s['masa_kg'] for s in accepted));maximum=max(maximum,*(s['masa_kg'] for s in accepted))
        warnings.extend(w1+w2+we)
        if guardar:states.extend(accepted)
        if steps>100000:raise AscensoInviable('pasos_maximos','Límite numérico de subpasos alcanzado',end)
    if any(w.startswith('Duración del rating no verificada') for w in warnings) and end['rating_temporal_cumple'] is True:
        warnings=[w for w in warnings if not w.startswith('Duración del rating no verificada')]
    return y[0],{'masa_final_kg':y[0],'combustible_consumido_kg':masa_inicial-y[0],
        'combustible_recibido_kg':0.,'alcance_horizontal_m':y[2],'duracion_s':y[1],
        'duracion_calculada_s':y[1],'masa_min_subpasos_kg':minimum,'masa_max_subpasos_kg':maximum,
        'estados':states,'velocidad_m_s':first['velocidad_m_s'],'alpha':first['alpha'],
        'tsfc_h_inv':first['tsfc_h_inv'],'rating_final':rating_motor,
        'tiempo_rating_final_s':previous_elapsed+y[1],'factible_ascenso':True,
        'altitud_final_m':h,'mach_final':end['mach'],'subpasos_aceptados':steps,
        'advertencias_ascenso':list(dict.fromkeys(warnings)),
        'modelo_trayectoria':'ascenso por energía disponible, Mach(h), RK4 en altitud'}
