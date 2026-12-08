"""Interpolación bilineal de lapse y TSFC en tablas editables."""
import csv
import math
from .atmosfera import G


class MapaMotor:
    def __init__(self, path, factor_tsfc=1.0):
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=";")
            if not {'altitud_m','mach','alpha','tsfc_h_inv'}.issubset(reader.fieldnames or []):
                raise ValueError('Mapa requiere altitud_m, mach, alpha y tsfc_h_inv; no admite empuje absoluto sin referencia')
            self.tiene_ratings = 'rating' in (reader.fieldnames or [])
            self.rows = [{k: (v if k=='rating' else float(v)) for k, v in r.items()} for r in reader]
        if not self.rows or any(not math.isfinite(v) for row in self.rows for k,v in row.items() if k!='rating'):
            raise ValueError("Mapa motor debe contener datos numéricos finitos")
        self.h = sorted({r["altitud_m"] for r in self.rows})
        self.m = sorted({r["mach"] for r in self.rows})
        self.ratings_disponibles = sorted({r.get('rating','takeoff') for r in self.rows})
        if 'takeoff' not in self.ratings_disponibles or set(self.ratings_disponibles)-{'takeoff','max_continuo','go_around'}:
            raise ValueError('Deck: rating debe ser takeoff, max_continuo o go_around y debe incluir takeoff')
        self.grids = {}
        for rating in self.ratings_disponibles:
            rows=[r for r in self.rows if r.get('rating','takeoff')==rating]
            grid={(r['altitud_m'],r['mach']):r for r in rows}
            if len(grid)!=len(self.h)*len(self.m) or len(rows)!=len(grid):
                raise ValueError('mapa_motor.csv debe ser una malla completa sin duplicados por rating')
            self.grids[rating]=grid
        self.grid = self.grids['takeoff']
        if any(r["alpha"] <= 0 or r["tsfc_h_inv"] <= 0 for r in self.rows):
            raise ValueError("alpha y TSFC deben ser positivos")
        if min(self.h) < 0 or min(self.m) < 0:
            raise ValueError("Altitud/Mach de mapa no negativos")
        if not math.isfinite(factor_tsfc) or factor_tsfc <= 0:
            raise ValueError("factor_tsfc debe ser positivo")
        self.factor_tsfc = factor_tsfc
        if abs(self.evaluar(0, 0)[0] - 1) > 1e-8:
            raise ValueError("alpha(0 m, Mach 0) debe ser 1: referencia neta instalada SL")

    @staticmethod
    def intervalo(axis, x):
        if not math.isfinite(x):
            raise ValueError("Consulta motor debe ser finita")
        if x < axis[0]-1e-10 or x > axis[-1]+1e-10:
            raise ValueError(f"Motor fuera de tabla: {x:g}; rango {axis[0]:g} a {axis[-1]:g}")
        for lo, hi in zip(axis, axis[1:]):
            if lo <= x <= hi:
                return lo, hi, (x-lo)/(hi-lo)
        return axis[-1], axis[-1], 0.0

    def evaluar(self, h, mach, rating='takeoff'):
        if rating not in self.grids:
            raise ValueError('Rating no disponible en el deck: '+rating)
        grid=self.grids[rating]
        lo, hi, t = self.intervalo(self.h, h)
        ml, mh, u = self.intervalo(self.m, mach)
        vals = []
        for key in ["alpha", "tsfc_h_inv"]:
            a = (1-u)*grid[lo, ml][key] + u*grid[lo, mh][key]
            b = (1-u)*grid[hi, ml][key] + u*grid[hi, mh][key]
            vals.append((1-t)*a + t*b)
        return vals[0], vals[1]*self.factor_tsfc


def estado_motor(cfg, mapa, h, mach, rating='takeoff', motores_operativos=None,
                 tiempo_s=None, delta_isa_k=0):
    """Alpha neto instalado sobre el TOTAL TO SL de N motores, no por motor.

    CSV legado: alpha/TSFC sintéticos; MCT conserva su forma multiplicada por
    factor_max_continuo. Deck opcional: columna rating y misma referencia TO SL
    para TODOS los ratings; no renormalizar MCT a1 ni aplicar otro factor MCT.
    No modela bleed, térmica ni instalación variable. Un límite temporal debe
    proceder del motor elegido; no se asignan cinco minutos a cualquier motor.
    """
    from .atmosfera import isa
    p=cfg['propulsion'];n=p['numero_motores']
    op=n if motores_operativos is None else motores_operativos
    if n not in (2,3,4) or type(op) is not int or not 1<=op<=n:
        raise ValueError('Número de motores operativos inválido')
    if rating not in ('takeoff','max_continuo','go_around'):
        raise ValueError('Rating desconocido: '+rating)
    warnings=[]
    if getattr(mapa,'tiene_ratings',False):
        alpha,tsfc=mapa.evaluar(h,mach,rating=rating)
        origin='deck por rating aportado; referencia común TO neta instalada SL'
    else:
        alpha,tsfc=mapa.evaluar(h,mach)
        origin='mapa legado; sin deck por rating'
        if rating=='max_continuo':
            factor=p.get('factor_max_continuo',1.)
            if not math.isfinite(factor) or not 0<factor<=1:
                raise ValueError('factor_max_continuo debe estar en (0,1]')
            alpha*=factor
            warnings.append('MCT aproximado con factor SL y mismo lapse/TSFC legado; no deck continuo validado')
        elif rating=='go_around':
            warnings.append('Go-around usa rating takeoff legado; no respuesta transitoria de motor')
    if not math.isfinite(delta_isa_k):raise ValueError('Delta ISA no finito')
    if delta_isa_k:
        alpha*=min(1.,isa(h,delta_isa_k)['rho_kg_m3']/isa(h)['rho_kg_m3'])
        warnings.append('Corrección de día cálido por densidad: aproximación, no deck térmico')
    limit=None
    if rating in ('takeoff','go_around'):
        key='limite_tiempo_takeoff_oei_s' if op<n else 'limite_tiempo_takeoff_s'
        limit=p.get(key,p.get('limite_tiempo_takeoff_s'))
        if limit is not None and (not math.isfinite(limit) or limit<=0):
            raise ValueError('Límite temporal de rating debe ser positivo')
    if tiempo_s is not None and (not math.isfinite(tiempo_s) or tiempo_s<0):
        raise ValueError('Tiempo de rating inválido')
    temporal=(tiempo_s<=limit) if limit is not None and tiempo_s is not None else (True if rating=='max_continuo' else None)
    if temporal is None:warnings.append('Duración del rating no verificada: falta límite documentado o tiempo acumulado')
    if temporal is False:warnings.append('Tiempo acumulado excede límite del rating; no se cambia de rating silenciosamente')
    return dict(alpha=alpha*op/n,tsfc_h_inv=tsfc,rating=rating,motores_operativos=op,
        numero_motores=n,fraccion_motores_operativos=op/n,origen_rating=origin,
        limite_tiempo_s=limit,rating_temporal_cumple=temporal,advertencias=warnings)


def empuje_referencia_n(cfg,m0=None,tw=None):
    """Empuje TO neto SL TOTAL. Un motor fijo no crece al cerrar masa."""
    p=cfg['propulsion'];mode=p.get('modo_empuje','dimensionado')
    if mode=='fijo':
        thrust=p.get('empuje_motor_sin_instalar_n');eta=p['eta_instalacion_sl']
        if thrust is None or not math.isfinite(thrust) or thrust<=0 or not 0<eta<=1:
            raise ValueError('Motor fijo requiere empuje_motor_sin_instalar_n positivo y eta válida')
        return p['numero_motores']*thrust*eta
    if mode!='dimensionado':raise ValueError('modo_empuje debe ser fijo o dimensionado')
    if m0 is None or tw is None or min(m0,tw)<=0:
        raise ValueError('Motor dimensionado requiere masa y T/W positivos')
    return m0*G*tw


def tw_disponible(cfg,m0,tw_dimensionado=None):
    if not math.isfinite(m0) or m0<=0:raise ValueError('Masa de referencia inválida')
    return empuje_referencia_n(cfg,m0,tw_dimensionado)/(m0*G)


def incremento_cd_oei(cfg):
    """Windmill y trim/yaw son incrementos CD separados, sumados una vez.

    No pretende resolver equilibrio lateral: cd0_trim_oei es una hipótesis
    explícita, cero por defecto. El windmill legado se conserva (.003).
    """
    ap=cfg['aeropuerto'];p=cfg['propulsion']
    dead=p.get('cd0_motor_parado',ap.get('cd0_motor_parado',.003))
    yaw=p.get('cd0_trim_oei',ap.get('cd0_trim_oei',0.))
    if any(not math.isfinite(x) or x<0 for x in (dead,yaw)):
        raise ValueError('Incrementos CD OEI deben ser no negativos y finitos')
    return dead+yaw


def polar_fase(cfg,h,mach):
    """Polar a la altura/Mach de la fase; fallback prescrito sin geometría."""
    from .aerodinamica import parametros_estado,factor_inducido
    if cfg['aerodinamica'].get('metodo','prescrito')=='buildup' and not cfg.get('_geometria_actual'):
        a=cfg['aerodinamica']
        return {**a,'k':factor_inducido(a['ar'],a['e']),
            'advertencias':['Falta geometría actual: fase usa coeficientes suministrados, sin recalcular buildup local']}
    return parametros_estado(cfg,h,mach)


def alpha_oei(alpha_aeo, motores):
    if motores not in (2, 3, 4):
        raise ValueError("Se admiten 2, 3 o 4 motores")
    if not math.isfinite(alpha_aeo) or alpha_aeo <= 0:
        raise ValueError("Lapse de empuje debe ser finito y positivo")
    return alpha_aeo * (motores-1)/motores


def gasto_combustible_kg_s(tsfc_h_inv, empuje_n):
    """TSFC normalizada cT [1/h]: dm/dt=cT*T/(3600*g).

    No introducir kg/(N*h) directamente en esta función.
    """
    if not math.isfinite(tsfc_h_inv) or tsfc_h_inv <= 0 or not math.isfinite(empuje_n) or empuje_n < 0:
        raise ValueError("TSFC positiva y empuje no negativo, ambos finitos")
    return tsfc_h_inv * empuje_n / (3600 * G)
