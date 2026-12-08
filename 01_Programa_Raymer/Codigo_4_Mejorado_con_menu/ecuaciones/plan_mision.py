"""Descomposición cinemática de distancia al destino, sin ajustar consumo.

Se integra velocidad horizontal por Simpson con pasos máximos como los de
trayectoria. Las particiones adicionales por rating/contacto del integrador
pueden producir una diferencia de cuadratura, que debe verificarse al
refinar el paso; no se afirma igualdad analítica al último decimal.
"""
import math
from .atmosfera import isa
from .reabastecimiento import numero,plan_contacto


def _condiciones(seg,cfg,h_previous=None):
    req=cfg['mision'];kind=seg.get('tipo','trayectoria')
    h0=numero(seg,'altitud_m',cfg['aeropuerto']['altitud_m'] if h_previous is None else h_previous)
    h1=numero(seg,'altitud_fin_m',h0)
    m0=numero(seg,'mach',req['mach_crucero']);m1=numero(seg,'mach_fin',m0)
    if min(h0,h1)<0 or min(m0,m1)<=0:raise ValueError('Perfil de alcance: altitud no negativa y Mach positivo requeridos')
    if kind in ('crucero','alternativo','espera','reserva_tiempo','reabastecimiento') and (h1!=h0 or m1!=m0):
        raise ValueError('Perfil de alcance: tramo nivelado exige altitud y Mach constantes')
    if kind=='alternativo':
        duration=float(req['alternativo_nmi'])*1852/(m0*isa(h0)['a_m_s'])
    elif kind=='espera':
        duration=numero(seg,'duracion_s',req.get('espera_min',0.)*60)
    elif kind=='reabastecimiento':
        duration=plan_contacto(seg,cfg)['duracion_s']
    else:
        duration=numero(seg,'duracion_s',0.)
    if not math.isfinite(duration) or duration<0:raise ValueError('Duración de alcance no negativa/finita requerida')
    energy=cfg['mision'].get('perfil_ascenso')=='energia_disponible' and kind in ('ascenso','step_climb')
    if kind in ('ascenso','descenso','step_climb','trayectoria') and duration<=0 and not energy:
        raise ValueError('Transición de alcance requiere duración positiva')
    if kind in ('ascenso','step_climb') and h1<=h0:raise ValueError('Ascenso requiere altitud final mayor')
    if kind=='descenso' and h1>=h0:raise ValueError('Descenso requiere altitud final menor')
    return h0,h1,m0,m1,duration


def distancia_transicion(seg,cfg,*,altitud_previa_m=None):
    if cfg['mision'].get('perfil_ascenso')=='energia_disponible' and seg.get('tipo') in ('ascenso','step_climb'):
        raise ValueError('Distancia de ascenso por energía depende de masa/empuje; usar cierre dinámico de misión')
    h0,h1,m0,m1,duration=_condiciones(seg,cfg,altitud_previa_m)
    dt_max=cfg['mision']['paso_integracion_s']
    if not math.isfinite(dt_max) or dt_max<=0:raise ValueError('Paso de integración de alcance debe ser positivo/finito')
    if duration==0:return 0.
    dh=(h1-h0)/duration
    def horizontal(t):
        f=t/duration;v=(m0+(m1-m0)*f)*isa(h0+(h1-h0)*f)['a_m_s']
        if abs(dh)>=v:raise ValueError('Transición de alcance con velocidad vertical imposible')
        return math.sqrt(v*v-dh*dh)
    t=0.;distance=0.
    while t<duration-1e-9:
        dt=min(dt_max,duration-t)
        distance+=dt*(horizontal(t)+4*horizontal(t+dt/2)+horizontal(t+dt))/6
        t+=dt
    return distance


def preparar_alcance(cfg,segments):
    target=cfg['mision'].get('alcance_total_destino_nmi',cfg['mision'].get('alcance_transporte_objetivo_nmi'))
    if target is None:return
    target=float(target)
    if not math.isfinite(target) or target<=0:raise ValueError('Alcance al destino debe ser positivo/finito')
    fraction=sum(numero(s,'valor') for s in segments if s['grupo']=='mision' and s['tipo']=='crucero')
    if abs(fraction-1)>1e-8:raise ValueError('El alcance al destino requiere fracciones de crucero que sumen1')
    distance=0.;details=[];h_previous=cfg['aeropuerto']['altitud_m'];previous=None
    for seg in segments:
        kind=seg['tipo']
        if kind=='fraccion':
            previous=None
            continue
        h0,h1,m0,m1,duration=_condiciones(seg,cfg,h_previous)
        if previous is not None and (abs(h0-previous[0])>1e-5 or abs(m0-previous[1])>1e-7):
            raise ValueError('Perfil de alcance: discontinuidad de altitud/Mach; añadir trayectoria de transición')
        if seg['grupo']=='mision' and kind!='crucero':
            energy=cfg['mision'].get('perfil_ascenso')=='energia_disponible' and kind in ('ascenso','step_climb')
            delta=None if energy else distancia_transicion(seg,cfg,altitud_previa_m=h_previous)
            if delta is not None:distance+=delta
            details.append({'segmento':seg.get('nombre',kind),'tipo':kind,'altitud_inicio_m':h0,
                'altitud_fin_m':h1,'mach_inicio':m0,'mach_fin':m1,'duracion_s':duration,
                'alcance_horizontal_nmi':None if delta is None else delta/1852,
                'metodo':'energía disponible; pendiente cierre masa/alcance' if energy else 'cinemática prescrita'})
        h_previous=h1;previous=(h1,m1)
    cruise=target-distance/1852
    if cruise<=0:raise ValueError('Las transiciones superan el alcance al destino solicitado')
    cfg['mision']['alcance_nmi']=cruise
    cfg['mision']['desglose_alcance']={'objetivo_destino_nmi':target,'transiciones_nmi':distance/1852,
        'crucero_nmi':cruise,'reservas_excluidas':True,'detalle_transiciones':details,
        'metodo':'cinemática del perfil; Simpson con paso máximo, sin ajuste de consumo',
        'limite_numerico':'Verificar suma de trayectoria y refinamiento temporal; particiones por rating pueden cambiar el error de cuadratura.'}
    if cfg['mision'].get('perfil_ascenso')=='energia_disponible':
        cfg['mision']['desglose_alcance'].update(metodo='Cierre dinámico de misión: crucero y distancia de ascenso dependen de masa/energía',
            pendiente_cierre_dinamico=True,crucero_nmi=None,transiciones_nmi=None,
            semilla_crucero_nmi=cruise)
