"""Matching trazable de los PDF de revisión, sin modificar las entradas.

WS del selector se expresa en N/m2; x=m/S en kg/m2. TW siempre se refiere
al empuje total instalado TO/SL y a la masa de diseño. Crucero: tabla sin
extrapolación, polar fija o lapse aproximado Scholz5.28 con fuente explícita.
"""
import math
from itertools import combinations
from functools import lru_cache

from .atmosfera import G, isa


def clmax_para_matching(cfg, m0=None):
    """Mismos CLmax elegidos para la polar y las restricciones preliminares.

    Un selector activo sustituye la entrada base; la elección no se pierde
    por leer directamente cfg.aerodinamica en el matching. Si se selecciona
    el buildup actual, hereda primero su estimación de hipersustentación.
    No se convierte una correlación de CLmax en una predicción certificada.
    """
    aero = dict(cfg['aerodinamica'])
    trace = {}
    if aero.get('metodo') == 'buildup':
        from .aerodinamica import hipersustentacion
        aero.update(hipersustentacion(cfg, cfg.get('_modelo_componentes')))
    from .raymer import contexto, opciones, resolver_parametro
    active = opciones(cfg).get('activo', False)
    data = contexto(cfg, m0=m0) if active else None
    for name in ('clmax_to', 'clmax_landing'):
        path = 'aerodinamica.' + name
        answer = resolver_parametro(cfg, path, {**data, 'fase': name.removeprefix('clmax_')}) if active else None
        if answer is None:
            answer = {'valor': aero[name], 'metodo': 'hipersustentacion_buildup' if aero.get('metodo') == 'buildup' else 'entrada_configuracion',
                      'edicion': None, 'unidad': 'adimensional'}
        trace[path] = answer
        aero[name] = _positivo(answer['valor'], path)
    return aero, trace


def _positivo(value, name, cero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(name + ' debe ser numérico')
    if not math.isfinite(value) or (value < 0 if cero else value <= 0):
        raise ValueError(name + ' fuera de dominio')
    return float(value)


def _fraccion(value, name):
    value = _positivo(value, name)
    if value > 1:
        raise ValueError(name + ' debe estar en (0,1]')
    return value


def _interp(table, x, key, abscisa='ws_kg_m2'):
    """Interpolación lineal estricta: None significa fuera de dominio."""
    if not table or x < table[0][abscisa] - 1e-9 or x > table[-1][abscisa] + 1e-9:
        return None
    if x <= table[0][abscisa]:
        return table[0][key]
    for left, right in zip(table, table[1:]):
        if x <= right[abscisa]:
            t = (x - left[abscisa]) / (right[abscisa] - left[abscisa])
            return left[key] + t * (right[key] - left[key])
    return table[-1][key]


def _raiz(func, left, right):
    fl, fr = func(left), func(right)
    if fl is None or fr is None or fl * fr > 0:
        return None
    if abs(fl) < 1e-13:
        return left
    if abs(fr) < 1e-13:
        return right
    for _ in range(65):
        mid = (left + right) / 2
        fm = func(mid)
        if fm is None:
            return None
        if fl * fm <= 0:
            right = mid
        else:
            left, fl = mid, fm
    return (left + right) / 2


def _limite_masa_polar(thrust, area, q, cd0, k, gradiente):
    """T >= q*S*CD0 + k*(m*g)^2/(q*S) + m*g*gradiente."""
    a = k * G * G / (q * area)
    b = G * gradiente
    c = q * area * cd0 - thrust
    if c >= 0:
        return 0.
    # Forma estable de la raíz positiva de la cuadrática.
    return -2 * c / (b + math.sqrt(b * b - 4 * a * c))


def alpha_loftin_scholz(h_m, bpr):
    """Scholz ec.5.28, capítulo5 p.5-17; aproximación para Mcr próximo a.8.

    Ratio de empuje de crucero/TO, no deck de motor. La altura de la
    correlación está en km aunque la interfaz recibe metros.
    """
    h_m = _positivo(h_m, 'altitud lapse', True)
    bpr = _positivo(bpr, 'bpr', True)
    value = (.0013 * bpr - .0397) * h_m / 1000 - .0248 * bpr + .7125
    if not 0 < value <= 1:
        raise ValueError('Lapse Scholz fuera de dominio positivo; revisar altura/BPR')
    return value


def _escenarios(scenarios, cfg, cd0, k, m0, area, thrust, kL, kTO):
    """Topes de masa con ala y motor fijos; entradas incompletas se informan."""
    out = []
    n = cfg['propulsion']['numero_motores']
    aero = cfg['aerodinamica']
    rho0 = isa(0)['rho_kg_m3']
    for index, scenario in enumerate(scenarios):
        result = {'nombre': scenario.get('nombre', 'escenario_' + str(index + 1)),
                  'calculos': {}, 'advertencias': [], 'completo': True,
                  'masa_estructural_kg': m0, 'empuje_instalado_total_n': thrust}
        limits = []
        if thrust is None:
            result.update(completo=False, error='Falta empuje instalado para límites operativos')
            out.append(result)
            continue
        if 'pista_to_m' in scenario or 'pista_landing_m' in scenario:
            if not all(key in scenario for key in ('altitud_m', 'delta_isa_k')):
                result['completo'] = False
                result['advertencias'].append('Campo: declarar altitud_m y delta_isa_k explícitos')
            else:
                try:
                    atmosphere = isa(scenario['altitud_m'], scenario['delta_isa_k'])
                    sigma = atmosphere['rho_kg_m3'] / rho0
                    result['sigma'] = sigma
                    if 'pista_to_m' in scenario:
                        length = _positivo(scenario['pista_to_m'], 'pista_to_m escenario')
                        cl = _positivo(scenario.get('clmax_to', aero['clmax_to']), 'clmax_to escenario')
                        alpha = _fraccion(scenario.get('alpha_to', 1.), 'alpha_to escenario')
                        mass = math.sqrt(length * area * sigma * cl * thrust * alpha / (kTO * G))
                        result['calculos']['despegue_pista'] = {'masa_to_max_kg': mass,
                            'margen_masa_kg': mass - m0, 'alpha_to': alpha, 'clmax_to': cl,
                            'fuente_clmax': 'escenario.clmax_to' if 'clmax_to' in scenario else 'aerodinamica_resuelta_del_caso',
                            'modelo': 'inversión empírica 5.10, ala y empuje fijos'}
                        limits.append(mass)
                        result['advertencias'].append('La escala sigma es empírica; alpha_to adicional sólo si se declara sin duplicar una corrección del modelo de motor')
                    if 'pista_landing_m' in scenario:
                        length = _positivo(scenario['pista_landing_m'], 'pista_landing_m escenario')
                        cl = _positivo(scenario.get('clmax_landing', aero['clmax_landing']), 'clmax_landing escenario')
                        ml = area * kL * sigma * cl * length
                        item = {'masa_landing_max_kg': ml, 'referencia_pista': 'seca factorada', 'clmax_landing': cl,
                                'fuente_clmax': 'escenario.clmax_landing' if 'clmax_landing' in scenario else 'aerodinamica_resuelta_del_caso'}
                        if 'beta_landing' in scenario:
                            beta = _fraccion(scenario['beta_landing'], 'beta_landing escenario')
                            item['masa_to_equivalente_max_kg'] = ml / beta
                            limits.append(ml / beta)
                        else:
                            result['advertencias'].append('Aterrizaje: sin beta_landing no se convierte masa de aterrizaje en masa de despegue')
                        result['calculos']['aterrizaje_pista'] = item
                except (ValueError, TypeError, KeyError) as exc:
                    result['completo'] = False
                    result['advertencias'].append(str(exc))
        for phase, required in (('oei_ruta', ('altitud_m', 'mach', 'alpha', 'gradiente')),
                                ('techo', ('altitud_m', 'mach', 'alpha', 'roc_m_s'))):
            if phase not in scenario:
                continue
            data = scenario[phase]
            if not all(key in data for key in required):
                result['completo'] = False
                result['advertencias'].append(phase + ': faltan entradas ' + ', '.join(required))
                continue
            try:
                atmosphere = isa(data['altitud_m'], data.get('delta_isa_k', 0.))
                velocity = _positivo(data['mach'], phase + '.mach') * atmosphere['a_m_s']
                q = .5 * atmosphere['rho_kg_m3'] * velocity ** 2
                alpha = _fraccion(data['alpha'], phase + '.alpha')
                available = thrust * alpha * ((n - 1) / n if phase == 'oei_ruta' else 1.)
                gradient = (_positivo(data['gradiente'], phase + '.gradiente', True)
                            if phase == 'oei_ruta' else _positivo(data['roc_m_s'], phase + '.roc_m_s', True) / velocity)
                mass = _limite_masa_polar(available, area, q, cd0, k, gradient)
                item = {'masa_fase_max_kg': mass, 'alpha_aeo_sobre_to_sl': alpha,
                        'fraccion_motores_operativos': (n - 1) / n if phase == 'oei_ruta' else 1.,
                        'modelo': 'polar prescrita y empuje explícito, no trayectoria integrada'}
                if 'beta' in data:
                    beta = _fraccion(data['beta'], phase + '.beta')
                    item['masa_to_equivalente_max_kg'] = mass / beta
                    limits.append(mass / beta)
                else:
                    result['advertencias'].append(phase + ': sin beta no se convierte a masa de despegue')
                result['calculos'][phase] = item
            except (ValueError, TypeError, KeyError) as exc:
                result['completo'] = False
                result['advertencias'].append(str(exc))
        result['masa_to_operativa_max_kg'] = min([m0] + limits)
        result['penalizacion_masa_kg'] = m0 - result['masa_to_operativa_max_kg']
        result['cumple_masa_diseno_calculos_disponibles'] = all(m0 <= limit + 1e-6 for limit in limits)
        if not result['calculos']:
            result['completo'] = False
            result['advertencias'].append('No hay una condición operativa completa para evaluar')
        out.append(result)
    return out


def evaluar_diseno(cfg, cd0, k, m0_kg, tw_instalado=None):
    """Devuelve matching, A/B/C y propuesta de selección, sin mutar cfg.

    `initial_sizing.punto_diseno`: metodo loftin_pdf1/raymer_v4; criterio
    manual/minimo_tw/maximo_ws/motor_fijo; aplicar informa al llamador.
    `puntos_crucero` contiene {ws_kg_m2,tw,h_m} tabulados en la fuente.
    Fuera del dominio no se extrapola: completo=False. Con
    exigir_dominio_crucero=True el candidato queda además inadmisible.
    """
    m0 = _positivo(m0_kg, 'm0_kg')
    cd0 = _positivo(cd0, 'cd0')
    k = _positivo(k, 'k')
    options = cfg.get('initial_sizing', {})
    settings = options.get('punto_diseno', {})
    method = settings.get('metodo', 'loftin_pdf1')
    criterion = settings.get('criterio', 'manual')
    if method not in ('loftin_pdf1', 'raymer_v4'):
        raise ValueError('Método PDF desconocido: ' + str(method))
    if criterion not in ('manual', 'minimo_tw', 'maximo_ws', 'motor_fijo'):
        raise ValueError('Criterio de diseño desconocido: ' + str(criterion))
    aero, clmax_sources = clmax_para_matching(cfg, m0)
    airport = cfg['aeropuerto']
    n = cfg['propulsion']['numero_motores']
    if type(n) is not int or n not in (2, 3, 4):
        raise ValueError('Matching admite 2, 3 o 4 motores')
    ar = _positivo(aero['ar'], 'ar')
    clto = _positivo(aero['clmax_to'], 'clmax_to')
    cllanding = _positivo(aero['clmax_landing'], 'clmax_landing')
    bl = _fraccion(airport['beta_landing_diseno'], 'beta_landing_diseno')
    kL = _positivo(settings.get('kL_kg_m3', .119 if method == 'loftin_pdf1' else .107), 'kL_kg_m3')
    kTO = _positivo(settings.get('kTO_m3_kg', 2.34), 'kTO_m3_kg')
    kAPP = _positivo(settings.get('kAPP_sqrt_m_s', 1.70), 'kAPP_sqrt_m_s')
    tofl = _positivo(airport['pista_to_m'], 'pista_to_m')
    lfl = _positivo(airport['pista_landing_m'], 'pista_landing_m')
    # Una base de matching explícita sigue siendo una hipótesis distinta.
    # Si no se declara, el aeropuerto del caso es la condición de referencia.
    base_h = settings.get('altitud_base_m', airport.get('altitud_m', 0.))
    base_dt = settings.get('delta_isa_base_k', airport.get('delta_isa_k', 0.))
    atmosphere = isa(base_h, base_dt)
    rho = atmosphere['rho_kg_m3']
    sigma = rho / isa(0)['rho_kg_m3']
    landing_runway = kL * sigma * cllanding * lfl / bl
    factor_vapp = _positivo(settings.get('factor_vapp_vs', 1.23), 'factor_vapp_vs')
    vmax = settings.get('vapp_max_m_s')
    if vmax is None and settings.get('vapp_max_kt') is not None:
        vmax = _positivo(settings['vapp_max_kt'], 'vapp_max_kt') * 1852 / 3600
    landing_approach = None
    if vmax is not None:
        vmax = _positivo(vmax, 'vapp_max_m_s')
        landing_approach = .5 * rho * (vmax / factor_vapp) ** 2 * cllanding / (bl * G)
    landing_mode = settings.get('limite_aterrizaje', 'pista' if method == 'loftin_pdf1' else 'aproximacion')
    if landing_mode not in ('pista', 'aproximacion', 'ambos'):
        raise ValueError('limite_aterrizaje debe ser pista, aproximacion o ambos')
    if landing_mode in ('aproximacion', 'ambos') and landing_approach is None:
        raise ValueError('El límite por aproximación requiere vapp_max_kt o vapp_max_m_s explícito')
    landing_limit = (landing_runway if landing_mode == 'pista' else landing_approach
                     if landing_mode == 'aproximacion' else min(landing_runway, landing_approach))
    low_cd0 = _positivo(settings.get('cd0_baja_velocidad', options.get('cd0_baja_velocidad', .02)), 'cd0_baja_velocidad')
    e_flaps = _fraccion(settings.get('e_flaps', options.get('e_flaps', .7)), 'e_flaps')
    def efficiency(cl, gear=0.):
        drag = low_cd0 + max(0., .05 * cl - .055) + gear + cl * cl / (math.pi * ar * e_flaps)
        return cl / drag
    eto = efficiency(clto / 1.2 ** 2)
    eapp = efficiency(cllanding / 1.3 ** 2)
    eland = efficiency(cllanding / 1.3 ** 2, .015)
    gto, gapp = {2: (.024, .021), 3: (.027, .024), 4: (.030, .027)}[n]
    floors = {'segundo_segmento_oei': n / (n - 1) * (1 / eto + gto),
              'aproximacion_oei': bl * n / (n - 1) * (1 / eapp + gapp)}
    if settings.get('incluir_aterrizaje_aeo', False):
        floors['aterrizaje_aeo'] = bl * (1 / eland + .032)
    slope = kTO / (tofl * sigma * clto)
    cruise = settings.get('crucero', {})
    table = sorted(settings.get('puntos_crucero', []), key=lambda row: row['ws_kg_m2'])
    for i, row in enumerate(table):
        for key in ('ws_kg_m2', 'tw', 'h_m'):
            _positivo(row[key], 'puntos_crucero.' + key, key == 'h_m')
        if i and row['ws_kg_m2'] <= table[i - 1]['ws_kg_m2']:
            raise ValueError('Abscisas repetidas en puntos_crucero')
    include_cruise = bool(settings.get('incluir_crucero', bool(table or cruise)))
    cruise_mode = cruise.get('modo', 'tabulada' if table else 'polar_fija')
    strict_domain = bool(settings.get('exigir_dominio_crucero', False))
    hcr = cruise.get('altitud_m', options.get('altitud_crucero_m', 10668.))
    acr = isa(hcr)
    mach = _positivo(cfg['mision']['mach_crucero'], 'mach_crucero')
    velocity = mach * acr['a_m_s']
    qcr = .5 * acr['rho_kg_m3'] * velocity ** 2
    beta = _fraccion(cruise.get('beta', options.get('beta_inicio_crucero_matching', 1.)), 'beta_crucero')
    alpha = cruise.get('alpha', settings.get('alpha_crucero', options.get('alpha_crucero_sobre_empuje_to')))
    if alpha is not None:
        alpha = _fraccion(alpha, 'alpha_crucero')
    clrange = math.sqrt(cd0 / (3 * k))
    emax = 1 / (2 * math.sqrt(cd0 * k))
    design_cl = _positivo(cruise.get('cl_diseno', clrange), 'crucero.cl_diseno')
    design_ld = _positivo(cruise.get('ld_crucero', math.sqrt(3) / 2 * emax), 'crucero.ld_crucero')
    free_hmin = cruise.get('altitud_min_m', 0.)
    free_hmax = cruise.get('altitud_max_m', 12500.)
    bpr = cruise.get('bpr', settings.get('bpr', cfg['propulsion'].get('bpr')))
    if include_cruise and cruise_mode not in ('tabulada', 'polar_fija', 'loftin_altitud_libre'):
        raise ValueError('Crucero admite tabulada, polar_fija o loftin_altitud_libre')
    if include_cruise and cruise_mode == 'tabulada' and len(table) < 2:
        raise ValueError('Crucero tabulado requiere al menos dos puntos')
    if include_cruise and cruise_mode == 'polar_fija' and alpha is None:
        raise ValueError('Crucero de altura fija requiere alpha explícita')
    if include_cruise and cruise_mode == 'loftin_altitud_libre':
        _positivo(free_hmin, 'crucero.altitud_min_m', True)
        _positivo(free_hmax, 'crucero.altitud_max_m')
        if free_hmax <= free_hmin:
            raise ValueError('Intervalo de altitudes de crucero no creciente')
        isa(free_hmin)
        isa(free_hmax)
        if bpr is None:
            raise ValueError('Crucero Loftin requiere bpr explícito')
        alpha_loftin_scholz(free_hmin, bpr)
        alpha_loftin_scholz(free_hmax, bpr)
    if tw_instalado is not None:
        tw_instalado = _positivo(tw_instalado, 'tw_instalado')
    elif cfg['propulsion'].get('modo_empuje') == 'fijo':
        propulsion = cfg['propulsion']
        thrust = _positivo(propulsion['empuje_motor_sin_instalar_n'], 'empuje_motor_sin_instalar_n')
        eta = _fraccion(propulsion['eta_instalacion_sl'], 'eta_instalacion_sl')
        tw_instalado = n * thrust * eta / (m0 * G)
    @lru_cache(maxsize=16384)
    def evaluate(x):
        curves = {'despegue': slope * x, **floors}
        altitude = None
        cruise_value = None
        if include_cruise and cruise_mode == 'tabulada':
            cruise_value = _interp(table, x, 'tw')
            altitude = _interp(table, x, 'h_m')
        elif include_cruise and cruise_mode == 'polar_fija':
            ws = x * G
            cruise_value = beta / alpha * (qcr * cd0 / (beta * ws) + beta * ws * k / qcr)
            altitude = hcr
        elif include_cruise:
            # q = gamma_air/2 * M^2 * p; CL=beta*x*g/q.
            pressure = beta * x * G / (.7 * mach * mach * design_cl)
            if isa(free_hmax)['p_pa'] - 1e-6 <= pressure <= isa(free_hmin)['p_pa'] + 1e-6:
                lower, upper = free_hmin, free_hmax
                for _ in range(60):
                    mid = (lower + upper) / 2
                    if isa(mid)['p_pa'] > pressure:
                        lower = mid
                    else:
                        upper = mid
                altitude = (lower + upper) / 2
                cruise_value = beta / (alpha_loftin_scholz(altitude, bpr) * design_ld)
        if cruise_value is not None:
            curves['crucero'] = cruise_value
        governing = max(curves, key=curves.get)
        required = curves[governing]
        known = not include_cruise or cruise_value is not None
        landing_ok = x <= landing_limit + 1e-8
        return {'ws_kg_m2': x, 'ws_n_m2': x * G, **curves,
                'crucero_evaluado': known if include_cruise else False,
                'altitud_crucero_matching_m': altitude,
                'tw_requerido': required, 'restriccion_activa': governing,
                'restricciones_activas': [name for name, value in curves.items() if abs(value - required) <= 1e-9],
                'aterrizaje_admisible': landing_ok,
                'dominio_admisible': known or not strict_domain,
                'completo_matching': known and include_cruise,
                'vapp_requerida_m_s': factor_vapp * math.sqrt(2 * G * bl * x / (rho * cllanding))}
    selection = cfg.get('seleccion', {})
    manual_x = _positivo(selection.get('ws_objetivo_n_m2', 600 * G), 'ws_objetivo_n_m2') / G
    xmin = _positivo(settings.get('ws_min_kg_m2', selection.get('ws_min_n_m2', 10 * G) / G), 'ws_min_kg_m2')
    xmax = _positivo(settings.get('ws_max_kg_m2', selection.get('ws_max_n_m2', max(1000., landing_limit * 1.1) * G) / G), 'ws_max_kg_m2')
    if xmax <= xmin:
        raise ValueError('El intervalo de WS debe ser creciente')
    steps = settings.get('intervalos_malla', 160)
    if type(steps) is not int or not 20 <= steps <= 2000:
        raise ValueError('intervalos_malla debe ser entero entre 20 y 2000')
    nodes = {xmin + (xmax - xmin) * i / steps for i in range(steps + 1)}
    nodes.update(x for x in (landing_limit, landing_runway, landing_approach, manual_x,
                             qcr * math.sqrt(cd0 / k) / (beta * G)) if x is not None and xmin <= x <= xmax)
    nodes.update(row['ws_kg_m2'] for row in table if xmin <= row['ws_kg_m2'] <= xmax)
    if include_cruise and cruise_mode == 'loftin_altitud_libre':
        nodes.update(.7 * mach * mach * isa(h)['p_pa'] * design_cl / (beta * G)
                     for h in (free_hmin, free_hmax)
                     if xmin <= .7 * mach * mach * isa(h)['p_pa'] * design_cl / (beta * G) <= xmax)
    curve_names = ['despegue', *floors] + (['crucero'] if include_cruise else [])
    intervals = sorted(nodes)
    def difference(x, left_name, right_name):
        row = evaluate(x)
        left = row.get(left_name)
        right = row.get(right_name) if right_name is not None else tw_instalado
        return None if left is None or right is None else left - right
    pairs = list(combinations(curve_names, 2))
    if tw_instalado is not None:
        pairs.extend((name, None) for name in curve_names)
    for name1, name2 in pairs:
        func = lambda x, a=name1, b=name2: difference(x, a, b)
        for left, right in zip(intervals, intervals[1:]):
            root = _raiz(func, left, right)
            if root is not None:
                nodes.add(root)
    rows = [evaluate(x) for x in sorted(nodes)]
    feasible = [row for row in rows if row['aterrizaje_admisible'] and row['dominio_admisible']]
    def point(row, available, name):
        if row is None:
            return None
        margins = {key: available - row[key] for key in curve_names if key in row}
        return {**row, 'nombre': name, 'tw': available, 'tw_disponible': available,
                'm0_kg': m0, 'S_m2': m0 / row['ws_kg_m2'],
                'b_m': math.sqrt(ar * m0 / row['ws_kg_m2']),
                'empuje_total_neto_n': available * m0 * G,
                'margenes_tw': margins, 'margen_ws_kg_m2': landing_limit - row['ws_kg_m2'],
                'restricciones_activas_punto':([key for key,value in margins.items() if abs(value)<=1e-9]
                    + (['aterrizaje'] if abs(landing_limit-row['ws_kg_m2'])<=1e-8 else [])
                    + (['motor_instalado'] if name=='C_motor_fijo' else [])),
                'factible': row['aterrizaje_admisible'] and row['dominio_admisible'] and min(margins.values()) >= -1e-9}
    pa = pb = pc = None
    if feasible:
        min_tw = min(row['tw_requerido'] for row in feasible)
        row_a = max((row for row in feasible if row['tw_requerido'] <= min_tw + 1e-10), key=lambda row: row['ws_kg_m2'])
        row_b = max(feasible, key=lambda row: row['ws_kg_m2'])
        pa = point(row_a, row_a['tw_requerido'], 'A_minimo_tw')
        pb = point(row_b, row_b['tw_requerido'], 'B_maximo_ws')
        if tw_instalado is not None:
            possible = [row for row in feasible if row['tw_requerido'] <= tw_instalado + 1e-10]
            if possible:
                pc = point(max(possible, key=lambda row: row['ws_kg_m2']), tw_instalado, 'C_motor_fijo')
    manual_tw = tw_instalado if tw_instalado is not None else _positivo(selection.get('tw_min', .3), 'tw_min')
    manual = point(evaluate(manual_x), manual_tw, 'manual')
    chosen = {'manual': manual, 'minimo_tw': pa, 'maximo_ws': pb, 'motor_fijo': pc}[criterion]
    machmax = settings.get('mach_max', cfg['mision'].get('mach_max'))
    twstat = .297 * _positivo(machmax, 'mach_max') ** .350 if machmax is not None else None
    checks = []
    if chosen is None:
        checks.append({'nombre': 'punto de diseño disponible', 'cumple': False,
                       'detalle': 'No existe candidato para el criterio y dominio configurados'})
    else:
        checks.extend([{'nombre': 'aterrizaje pista y aproximación', 'cumple': chosen['aterrizaje_admisible'],
                        'valor_kg_m2': chosen['ws_kg_m2'], 'limite_kg_m2': landing_limit},
                       {'nombre': 'empuje en restricciones evaluadas', 'cumple': chosen['tw'] + 1e-9 >= chosen['tw_requerido'],
                        'valor_tw': chosen['tw'], 'limite_tw': chosen['tw_requerido']},
                       {'nombre': 'dominio de crucero requerido', 'cumple': chosen['dominio_admisible']}])
    warnings = ['Modelo preliminar de matching; no demuestra certificación ni sustituye trayectoria y motor reales.']
    for answer in clmax_sources.values():
        warnings.extend(answer.get('advertencias', []))
    if base_h != 0 or base_dt != 0:
        warnings.append('La condición de base corrige la densidad de las restricciones; la pérdida real de empuje del motor con altitud y temperatura requiere un deck o una corrección adicional explícita.')
    if not include_cruise:
        warnings.append('Crucero no impuesto en la envolvente: comprobarlo con un modelo o tabla declarados.')
    if table and cruise_mode=='tabulada':
        warnings.append('Crucero tabulado: interpolación lineal de datos redondeados; fuera de dominio no se extrapola.')
    if chosen is not None and include_cruise and not chosen['crucero_evaluado']:
        warnings.append('El punto elegido está fuera del dominio de crucero: su comprobación permanece pendiente.')
    if method == 'raymer_v4':
        warnings.append('TW estadístico y WS de crucero son estimaciones iniciales; la factibilidad proviene de las restricciones evaluadas.')
    if include_cruise and cruise_mode == 'loftin_altitud_libre':
        warnings.append('Lapse Scholz5.28 aproximado para Mcr≈0.8, no deck real; altura y CL de diseño se resuelven por la presión ISA.')
    thrust = tw_instalado * m0 * G if tw_instalado is not None else (chosen['empuje_total_neto_n'] if chosen else None)
    area = chosen['S_m2'] if chosen else m0 / manual_x
    scenarios = _escenarios(settings.get('escenarios_operativos', []), {**cfg, 'aerodinamica': aero}, cd0, k, m0, area, thrust, kL, kTO)
    return {'metodo': method, 'criterio': criterion, 'aplicar': bool(settings.get('aplicar', False)),
            'curvas': rows, 'puntos': {'A': pa, 'B': pb, 'C': pc},
            'punto_minimo_tw': pa, 'punto_maximo_ws': pb, 'punto_motor_fijo': pc,
            'punto_manual': manual, 'punto_elegido': chosen,
            'limite_ws_aterrizaje_kg_m2': landing_limit,
            'limite_ws_pista_kg_m2': landing_runway,
            'limite_ws_aproximacion_kg_m2': landing_approach,
            'limite_aterrizaje_aplicado': landing_mode,
            'velocidad_aproximacion_implicita_m_s': kAPP * math.sqrt(lfl),
            'cl_optimo_alcance': clrange, 'ld_max': emax,
            'ld_maximo_alcance': math.sqrt(3) / 2 * emax,
            'ws_crucero_objetivo_kg_m2': qcr * clrange / (beta * G),
            'ws_crucero_objetivo_n_m2': qcr * clrange / beta,
            'tw_historico_raymer': twstat, 'mach_max_correlacion': machmax,
            'alpha_crucero': alpha, 'beta_crucero': beta, 'beta_segundo_segmento': 1.,
            'sigma': sigma, 'comprobaciones': checks,
            'factible': all(check['cumple'] for check in checks),
            'completo_matching': chosen is not None and chosen['completo_matching'],
            'escenarios_operativos': scenarios,
            'hipotesis': {'m0_kg': m0, 'cd0': cd0, 'k': k, 'ar': ar, 'kL_kg_m3': kL,
                'kTO_m3_kg': kTO, 'kAPP_sqrt_m_s': kAPP, 'beta_landing': bl,
                'altitud_base_m': base_h, 'delta_isa_base_k': base_dt,
                'fuente_altitud_base': 'punto_diseno.altitud_base_m' if 'altitud_base_m' in settings else 'aeropuerto.altitud_m',
                'fuente_delta_isa_base': 'punto_diseno.delta_isa_base_k' if 'delta_isa_base_k' in settings else 'aeropuerto.delta_isa_k',
                'clmax_to': clto, 'clmax_landing': cllanding,
                'fuentes_clmax': clmax_sources,
                'limite_aterrizaje_aplicado': landing_mode,
                'crucero_modo': cruise_mode if include_cruise else 'no_impuesto',
                'crucero_altitud_referencia_m': hcr, 'factor_vapp_vs': factor_vapp,
                'crucero_cl_diseno': design_cl, 'crucero_ld_diseno': design_ld,
                'crucero_altitud_min_m': free_hmin, 'crucero_altitud_max_m': free_hmax,
                'crucero_bpr': bpr,
                'e_to': eto, 'e_app': eapp, 'cd0_baja_velocidad': low_cd0,
                'e_flaps': e_flaps, 'exigir_dominio_crucero': strict_domain,
                'techo_hot_high_y_driftdown_no_dimensionan_base': True,
                'empuje_referencia': 'total neto instalado TO SL de todos los motores'},
            'fuente': 'PDF1 Dimensionamiento_preliminar_aeronave_V4b pp2-5,10-11; PDF2 Raymer initial sizing',
            'fuentes': {'matching': 'PDF1 pp2-5; corrección motor fijo pp10-11',
                        'crucero_tabulado': settings.get('fuente_puntos_crucero', 'tabla aportada por el usuario'),
                        'lapse_scholz_5_28': 'https://www.fzt.haw-hamburg.de/pers/Scholz/HOOU/AircraftDesign_5_PreliminarySizing.pdf p5-17 (PDF17)',
                        'raymer': 'PDF2: CL óptimo de alcance, aproximación1.23VS y TW=.297*Mmax^.350'},
            'nota': 'Hot-and-high, OEI en ruta y techo se informan como escenarios con límites de masa.',
            'advertencias': warnings}
