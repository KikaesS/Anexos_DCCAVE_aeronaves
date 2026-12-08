"""Contraste de campo con cuatro aviones fijados; no cierra ni calibra masas.

Ejecutar desde cualquier carpeta: python -B validacion/campo_bench51.py
Las configuraciones originales sólo se leen. La geometría auxiliar, polar,
eficiencia de instalación y mapa sintético siguen siendo hipótesis.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motor_calculo.solver import cargar
from ecuaciones.atmosfera import G
from ecuaciones.geometria import dimensionar
from ecuaciones.aerodinamica import parametros_estado
from ecuaciones.propulsion import MapaMotor, incremento_cd_oei, tw_disponible, estado_motor, polar_fase
from ecuaciones.actuaciones import despegue, aterrizaje
from ecuaciones.campo import campo_compensado, limitar_cl_suelo
from ecuaciones.atmosfera import isa
from ecuaciones.raymer import contexto, estimar


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def public(value):
    if isinstance(value, dict):
        return {k: public(v) for k, v in value.items() if not k.startswith('_')}
    if isinstance(value, list):
        return [public(v) for v in value]
    return value


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fields, delimiter=';')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: 'NO_DISPONIBLE' if v is None else json.dumps(clean(v), ensure_ascii=False) if isinstance(v, (dict, list)) else clean(v) for k, v in row.items()})


def interpretar(total, reference):
    if not math.isfinite(total):
        return {'posicion_intervalo': 'SIN_SOLUCION_FINITA', 'distancia_firmada_intervalo_m': None,
                'desviacion_centro_intervalo_pct_orientativa': None}
    lo, hi = reference
    center = (lo + hi) / 2
    return {'posicion_intervalo': 'DEBAJO' if total < lo else 'ENCIMA' if total > hi else 'DENTRO',
            'distancia_firmada_intervalo_m': total - lo if total < lo else total - hi if total > hi else 0.,
            'desviacion_centro_intervalo_pct_orientativa': 100 * (total / center - 1)}


def escribir_resumen(report, out, max_steps):
    def num(value):
        return 'NO FINITO / NO DISPONIBLE' if value is None else f'{value:,.2f}'
    lines = ['# Campo y pesos con aeronave fijada, revisión 5.1', '',
             'Se fijan masas publicadas, dimensiones y rating de banco por motor. S y eta=0,97 son hipótesis. No se ejecuta el cierre de masa ni se ajustan coeficientes.', '',
             '| Aeronave | Operación | Masa, kg | Modelo, m | Intervalo ACAP, m | Posición |',
             '|---|---|---:|---:|---:|---|']
    for row in report['resultados']:
        if row.get('pasos') != max_steps:
            continue
        reference = 'No equivalente a BFL' if row['referencia_min_m'] is None else f"{row['referencia_min_m']}–{row['referencia_max_m']}"
        lines.append(f"| {row['avion']} | {row['ensayo']} | {num(row['masa_kg'])} | {num(row['modelo_m'])} | {reference} | {row.get('posicion_intervalo', 'Descriptivo')} |")
    lines += ['', 'Las diferencias respecto al centro del intervalo son orientativas; no son errores exactos de prestaciones. Aterrizaje se evalúa a MLW. Una rama no finita o un campo sin equilibrio se conserva en el CSV/JSON.', '',
              '## Pesos Raymer a MTOW publicada y T/W oficial fijado', '',
              '| Aeronave | Edición | Método | We sin crew, kg | Diferencia condicional frente a OEW, % |',
              '|---|---|---|---:|---:|']
    for row in report['We_a_MTOW_TW_oficial_fijo']:
        lines.append(f"| {row['avion']} | {row['edicion']} | {row['metodo']} | {num(row['We_sin_crew_estimado_kg'])} | {num(row['diferencia_condicional_We_vs_OEW_pct'])} |")
    lines += ['', 'We de Raymer excluye crew; el OEW publicado lo incluye sin cuantificarlo. Estos porcentajes no son un error independiente de We conocido. Las ediciones 6/7 se evalúan aisladamente; no se combina una polar 7 con datos heredados 6.', '',
              '## Alcance y reproducción', '',
              '- `comparativa_campo_fijo51.json` conserva configuración efectiva, selectores, geometría, polar, hipótesis, hashes y todas las ramas por resolución.',
              '- `campo_fijo51.csv` contiene 160/320/640 pasos; `resumen_campo_fijo51.csv` la resolución mayor.',
              '- `fuerzas_rodaje51.csv` descompone sustentación, arrastre y aceleración AEO/OEI bajo las hipótesis del código.',
              '- `We_TW_oficial_fijo51.csv` usa rating oficial × eta=0,97. El contraste first-order anterior se conserva aparte y utiliza su T/W histórico.', '',
              f"Código estable durante esta corrida: **{report['codigo_estable_durante_ensayo']}**.", '',
              'Limitaciones:', '']
    lines.extend('- ' + note for note in report['limitaciones'])
    (out / 'RESUMEN_CAMPO_FIJO51.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def contexto_fijo(root, ref):
    path = root / f"datos/casos/revision51/{ref['id']}.json"
    original_hash = digest(path)
    cfg, tables, models, audit, segments, zones, allocation = cargar(root, config_path=path)
    c = deepcopy(cfg)
    m, area, span = ref['mtow_kg'], ref['superficie_auxiliar_m2'], ref['envergadura_m']
    c.setdefault('analisis', {})['modo'] = 'verificar_aeronave'
    c['aeronave_fijada'] = {'mtow_kg': m, 'superficie_alar_m2': area,
                          'envergadura_m': span, 'longitud_m': ref['longitud_m']}
    c['aerodinamica']['ar'] = span * span / area
    c['aeropuerto'].update(altitud_m=0., delta_isa_k=0.)
    c['propulsion'].update(modo_empuje='fijo', empuje_motor_sin_instalar_n=ref['empuje_to_por_motor_n'],
                          eta_instalacion_sl=.97, numero_motores=ref['motores'])
    # Son los límites documentados de los motores escogidos; no un rating nuevo.
    c['propulsion'].update(limite_tiempo_takeoff_s=300., limite_tiempo_takeoff_oei_s=600.)
    ws, tw = m * G / area, tw_disponible(c, m)
    c['_tw_actual'] = tw
    point = {'ws_n_m2': ws, 'tw': tw}
    geometry = dimensionar(m, point, c, zones, models['longitud'])
    c['_geometria_actual'] = geometry
    polar = parametros_estado(c, 0., .25, geometry)
    # Igual que el adaptador integrado: los CLmax de la geometría actual pasan
    # a la configuración de fase; CD0 y k se siguen consultando localmente.
    for key in ('clmax_clean', 'clmax_to', 'clmax_landing', 'clmax_approach'):
        c['aerodinamica'][key] = polar[key]
    map_path = root / c['propulsion'].get('archivo_mapa_motor', 'datos/mapa_motor.csv')
    mapa = MapaMotor(map_path, c['propulsion'].get('factor_tsfc', 1.))
    options = c.get('_opciones_estimacion', {})
    inputs = options.get('entradas', {})
    high_lift = deepcopy(c.get('_modelo_componentes', {}).get('hipersustentacion', {}))
    high_lift.update(c['aerodinamica'].get('hipersustentacion', {}))
    frame = {'config': str(path.relative_to(root)), 'config_sha256': original_hash,
             'mapa': str(map_path.relative_to(root)) if map_path.is_relative_to(root) else str(map_path),
             'mapa_sha256': digest(map_path), 'configuracion_efectiva': public(c),
             'opciones_efectivas': public(options), 'geometria_fijada': geometry,
             'seleccion_resistencia': {k: v for k, v in options.get('parametros', {}).items()
                                      if k in ('aerodinamica.cd0', 'aerodinamica.e', 'aerodinamica.swet_s', 'aerodinamica.cfe', 'aerodinamica.ld_max') or 'factor_forma' in k},
             'nota_desglose_CD0': 'Si aplicar_polar sustituye CD0, el desglose_resistencia_modelo_actual es el buildup anterior, no la suma aplicada a fuerzas. La polar efectiva manda.',
             'polar_SL_M025': polar, 'masa_to_kg': m, 'masa_landing_kg': ref['mlw_kg'],
             'area_auxiliar_m2': area, 'ws_to_n_m2': ws, 'beta_landing': ref['mlw_kg'] / m,
             'empuje_banco_por_motor_n': ref['empuje_to_por_motor_n'],
             'eta_instalacion_hipotesis': .97, 'tw_total_neto_SL': tw,
             'empuje_total_neto_SL_n': tw * m * G,
             'estrategia_aerodinamica': options.get('estrategia_aerodinamica'),
             'hipersustentacion_modelo_actual': high_lift,
             'selectores_clmax': {k: v for k, v in options.get('parametros', {}).items() if 'clmax' in k},
             'hipotesis': {'clmax_perfil_modelo_actual': high_lift.get('clmax_perfil_limpio'),
                'eficiencia_3d_modelo_actual': high_lift.get('eficiencia_3d'),
                'fraccion_flap_modelo_actual': high_lift.get('fraccion_superficie_flap'),
                'fraccion_slat_modelo_actual': high_lift.get('fraccion_superficie_slat'),
                'eficiencia_flap_modelo_actual': high_lift.get('eficiencia_flap'),
                'eficiencia_slat_modelo_actual': high_lift.get('eficiencia_slat'),
                'delta_cl_perfil_flap_to': high_lift.get('delta_clmax_perfil_flap_to'),
                'delta_cl_perfil_flap_landing': high_lift.get('delta_clmax_perfil_flap_landing'),
                'clmax_perfil_selector': inputs.get('clmax_perfil'),
                'flap_device': inputs.get('flap_device'), 'slat_device': inputs.get('slat_device'),
                'flapped_wing_fraction': inputs.get('flapped_wing_fraction'),
                'slatted_wing_fraction': inputs.get('slatted_wing_fraction'),
                'sweep_hinge_deg': inputs.get('sweep_hinge_deg'),
                'factor_incremento_to': inputs.get('factor_incremento_to'),
                'e_configuracion': c['aerodinamica'].get('e_configuracion'),
                'e_limpio_efectivo': 1 / (math.pi * c['aerodinamica']['ar'] * polar['k']),
                'e_to_efectivo': 1 / (math.pi * c['aerodinamica']['ar'] * polar.get('k_to', polar['k'])),
                'e_landing_efectivo': 1 / (math.pi * c['aerodinamica']['ar'] * polar.get('k_landing', polar['k'])),
                'k_to': polar.get('k_to', polar['k']), 'k_landing': polar.get('k_landing', polar['k']),
                'cd0_to': polar['cd0_to'], 'cd0_landing': polar['cd0_landing'],
                'clmax_to': polar['clmax_to'], 'clmax_landing': polar['clmax_landing'],
                'delta_cd_tren_to': c['aerodinamica'].get('delta_cd_tren_to', 0.),
                'incremento_cd_oei': incremento_cd_oei(c),
                'nota': 'Dispositivos/CLmax no están vinculados a grados de flap certificados. e de fase hereda limpio salvo entrada expresa. FF/CD0 sólo se interpretan según selector efectivo; ver polar y desglose.'}}
    opt_path = root / cfg.get('estimaciones', {}).get('archivo', '')
    if opt_path.is_file():
        frame['opciones_archivo_sha256'] = digest(opt_path)
    component_path = root / c.get('archivo_modelo_componentes', 'datos/modelo_componentes.json')
    if component_path.is_file():
        frame['modelo_componentes_sha256'] = digest(component_path)
    return c, geometry, mapa, frame


def fuerzas_rodaje(c, mapa, frame):
    """Descompone fuerzas del modelo, sin ajustar CL ni resolver otra pista."""
    ws, tw = frame['ws_to_n_m2'], frame['tw_total_neto_SL']
    ap, n = c['aeropuerto'], c['propulsion']['numero_motores']
    atm = isa(0., 0.)
    ref = polar_fase(c, 0., .25)
    vlof = ap['factor_vlof_vs'] * math.sqrt(2 * ws / (atm['rho_kg_m3'] * ref['clmax_to']))
    result = []
    for ratio in (.8, .9, .95, .98, 1.):
        v = ratio * vlof
        mach = v / atm['a_m_s']
        p = polar_fase(c, 0., mach)
        q = .5 * atm['rho_kg_m3'] * v * v
        demand_cl = ap['cl_rodaje'] + max(0., (ratio - .8) / .2) * (.9 * p['clmax_to'] - ap['cl_rodaje'])
        cl = limitar_cl_suelo(demand_cl, q, ws)
        lift_demand = q * demand_cl / ws
        lift = q * cl / ws
        drag = q * (p['cd0_to'] + c['aerodinamica'].get('delta_cd_tren_to', 0.) + p.get('k_to', p['k']) * cl * cl) / ws
        rolling = ap['mu_rodaje'] * (1 - min(lift, 1.))
        for op in (n, n - 1):
            engine = estado_motor(c, mapa, 0., mach, motores_operativos=op)
            dead = q * incremento_cd_oei(c) / ws if op < n else 0.
            required = drag + rolling + dead
            available = tw * engine['alpha']
            result.append({'fraccion_vlof': ratio, 'velocidad_m_s': v, 'mach': mach,
                           'motores_operativos': op, 'cl_rodaje': cl,
                           'cl_solicitado': demand_cl, 'cl_limitado_por_contacto': cl < demand_cl,
                           'sustentacion_sobre_peso_sin_limitar': lift_demand,
                           'sustentacion_sobre_peso_usada': min(lift, 1.),
                           'drag_sobre_peso': drag, 'rodadura_sobre_peso': rolling,
                           'drag_oei_sobre_peso': dead, 'demanda_tw_local': required,
                           'tw_disponible_local': available,
                           'aceleracion_m_s2': G * (available - required),
                           'nota': 'Diagnóstico de las hipótesis del integrador. No son fuerzas medidas ni una pista alternativa.'})
    return result


def ejecutar(root=ROOT, salida=None, pasos=(160, 320, 640)):
    root = Path(root).resolve()
    out = Path(salida) if salida else root / 'validacion/resultados_revision51/campo_fijo'
    out.mkdir(parents=True, exist_ok=True)
    source = root / 'datos/benchmarks51/benchmarks51.json'
    database = json.loads(source.read_text(encoding='utf-8-sig'))
    hashes_before = {str(p.relative_to(root)): digest(p) for p in (root / 'ecuaciones').glob('*.py')}
    rows, details, contexts, force_rows, weight_rows = [], {}, {}, [], []
    for ref in database['aeronaves']:
        key = ref['id']
        print('Campo fijado: ' + key, flush=True)
        try:
            c, geometry, mapa, context = contexto_fijo(root, ref)
            contexts[key] = context
            force_rows.extend({'avion': key, **r} for r in fuerzas_rodaje(c, mapa, context))
            data = contexto(c, m0=ref['mtow_kg'], geometry=geometry,
                            point={'ws_n_m2': context['ws_to_n_m2'], 'tw': context['tw_total_neto_SL']})
            for edition in ('edicion_6', 'edicion_7'):
                for method in ('fraccion_vacio_basica', 'fraccion_vacio_refinada'):
                    answer = estimar(method, data, edition, 'jet_transport', c.get('_raymer_catalogo'))
                    we = ref['mtow_kg'] * answer['valor']
                    weight_rows.append({'avion': key, 'edicion': edition, 'metodo': method,
                        'mtow_fijo_kg': ref['mtow_kg'], 'We_sin_crew_estimado_kg': we,
                        'OEW_publicado_incluye_crew_kg': ref['oew_kg'],
                        'diferencia_condicional_We_vs_OEW_pct': 100 * (we / ref['oew_kg'] - 1),
                        'crew_publicado_kg': None, 'TW_total_neto_fijo': data['tw'],
                        'WS_n_m2': data['ws_n_m2'], 'AR': data['ar'], 'Mmax_hipotesis': data['mach_max'],
                        'trazabilidad_correlacion': answer,
                        'nota': 'We excluye crew; OEW lo incluye sin cuantificarlo. Comparación condicionada, no error de We conocido. T/W usa rating oficial×eta0.97, distinto al histórico del contraste first-order reutilizado.'})
            ws, tw, beta = context['ws_to_n_m2'], context['tw_total_neto_SL'], context['beta_landing']
            details[key] = {}
            for n in pasos:
                print(f'  {n} pasos', flush=True)
                result_aeo = despegue(ws, tw, c, mapa, pasos=n)
                result_bfl = campo_compensado(ws, tw, c, mapa, pasos=n)
                result_ldg = aterrizaje(ws, beta, c, pasos=n)
                details[key][str(n)] = {'despegue_aeo': result_aeo, 'campo_compensado': result_bfl, 'aterrizaje': result_ldg}
                for name, answer, runway in [('despegue_AEO_no_BFL', result_aeo, None),
                        ('campo_compensado_conceptual', result_bfl, ref['pista_to']),
                        ('aterrizaje_factorizado_seco', result_ldg, ref['pista_landing'])]:
                    total = answer['total_m']
                    row = {'avion': key, 'ensayo': name, 'pasos': n,
                           'masa_kg': ref['mlw_kg'] if runway is ref['pista_landing'] else ref['mtow_kg'],
                           'area_auxiliar_m2': context['area_auxiliar_m2'], 'ws_to_n_m2': ws,
                           'beta_landing': beta, 'tw_total_neto_SL_fijo': tw,
                           'rating_banco_por_motor_n': ref['empuje_to_por_motor_n'], 'eta_instalacion_hipotesis': .97,
                           'mu_rodaje_hipotesis': c['aeropuerto']['mu_rodaje'],
                           'mu_frenada_hipotesis': c['aeropuerto']['mu_frenada'],
                           'tiempo_rotacion_s_hipotesis': c['aeropuerto']['tiempo_rotacion_s'],
                           'reaccion_fallo_s_hipotesis': c['aeropuerto'].get('reaccion_fallo_s', 2.),
                           'margen_stop_s': c['aeropuerto'].get('margen_adicional_stop_s', 2.),
                           'factor_vlof_vs_hipotesis': c['aeropuerto']['factor_vlof_vs'],
                           'factor_vtd_vs_hipotesis': c['aeropuerto']['factor_vtd_vs'],
                           'distancia_aerea_landing_m_hipotesis': c['aeropuerto']['distancia_aerea_landing_m'],
                           'factor_pista_landing_hipotesis': c['aeropuerto']['factor_pista_landing'],
                           'modelo_m': total, 'estado_numerico': 'FINITO' if math.isfinite(total) else 'NO_FINITO',
                           'referencia_min_m': runway['intervalo_m'][0] if runway else None,
                           'referencia_max_m': runway['intervalo_m'][1] if runway else None,
                           'fuente': runway['fuente'] if runway else None,
                           'pagina_pdf': runway['pagina_pdf'] if runway else None,
                           'pagina_impresa': runway['pagina_impresa'] if runway else None,
                           'condiciones_referencia': runway if runway else None,
                           'comparabilidad': 'CONDICIONAL' if runway else 'NO_EQUIVALENTE_A_PISTA_BFL',
                           'error_exacto_pct': None,
                           'equilibrado': answer.get('equilibrado'), 'gradiente_oei': answer.get('gradiente_oei'),
                           'max_L_solicitada_sobre_W_suelo': answer.get('max_sustentacion_solicitada_sobre_peso_suelo'),
                           'max_L_sobre_W_suelo': answer.get('max_sustentacion_sobre_peso_suelo'),
                           'min_normal_sobre_W_suelo': answer.get('min_normal_sobre_peso_suelo'),
                           'subpasos_cl_limitado': answer.get('subpasos_cl_suelo_limitado'),
                           'v1_m_s': answer.get('v1_m_s'), 'v2_m_s': answer.get('v2_m_s'),
                           'vtd_m_s': answer.get('vtd_m_s'), 'suelo_m': answer.get('suelo_m'),
                           'advertencias': answer.get('advertencias', []),
                           **context['hipotesis']}
                    if runway:
                        row.update(interpretar(total, runway['intervalo_m']))
                    rows.append(row)
        except (ValueError, RuntimeError, KeyError) as exc:
            details[key] = {'error': str(exc)}
            rows.append({'avion': key, 'ensayo': 'ERROR_PREPARACION', 'error': str(exc), 'comparabilidad': 'NO_EVALUADO'})
    for row in rows:
        group = [r for r in rows if r['avion'] == row['avion'] and r['ensayo'] == row['ensayo'] and 'pasos' in r]
        if group:
            final = max(group, key=lambda r: r['pasos'])
            delta = row['modelo_m'] - final['modelo_m']
            row['diferencia_vs_paso_mas_fino_m'] = delta if math.isfinite(delta) else None
    first_path = root / 'validacion/resultados_revision51/first_order/comparativa_first_order.json'
    reused = {}
    if first_path.is_file():
        previous = json.loads(first_path.read_text(encoding='utf-8-sig'))
        reused = {'archivo': str(first_path.relative_to(root)), 'sha256': digest(first_path),
                  'sha256_benchmarks_del_informe': previous.get('sha256_benchmarks'),
                  'catalogo_coincide': previous.get('sha256_benchmarks') == digest(source),
                  'We_a_MTOW': previous.get('We_a_MTOW', []),
                  'nota': 'Se reutiliza el contraste ya ejecutado sin recalcular el solver first-order. We excluye crew; OEW incluye servicios no cuantificados.'}
        write_csv(out / 'We_a_MTOW_reutilizado.csv', reused['We_a_MTOW'])
    hashes_after = {str(p.relative_to(root)): digest(p) for p in (root / 'ecuaciones').glob('*.py')}
    report = {'version': '51.1', 'sin_calibracion': True, 'solver_integrado_ejecutado': False,
              'validacion_fisica_completa': False, 'sha256_benchmarks': digest(source),
              'ecuaciones_sha256': hashes_before, 'codigo_estable_durante_ensayo': hashes_before == hashes_after,
              'resultados': clean(rows), 'detalle_integracion': clean(details),
              'contextos': clean(contexts), 'pesos_reutilizados': reused,
              'We_a_MTOW_TW_oficial_fijo': weight_rows, 'fuerzas_rodaje': force_rows,
              'limitaciones': ['Masas, geometría y rating son entradas fijadas: no se contabilizan como predicciones.',
                'S, geometría auxiliar, dispositivos, CLmax, Oswald por fase, drag, frenada, rotación y fase aérea siguen siendo hipótesis.',
                'eta0.97 es hipótesis, no factor instalado publicado; el lapse al acelerar sigue siendo sintético.',
                'No hay relación certificada entre nuestros CLmax y los flaps óptimos/20/30deg de cada curva.',
                'TO AEO no equivale a BFL. Sólo campo compensado conceptual se coteja con la referenciaTO.',
                'Aterrizaje aMLW publicada; nunca extrapolado aMTOW.',
                'Los intervalos ACAP y sus centros sólo permiten diferencias orientativas; no errores exactos ni aprobados de certificación.',
                'La igualdad de algunas condiciones ambientales no resuelve las diferencias de motor, flaps, CG, sangrados o frenos.']}
    (out / 'comparativa_campo_fijo51.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    write_csv(out / 'campo_fijo51.csv', clean(rows))
    write_csv(out / 'We_TW_oficial_fijo51.csv', clean(weight_rows))
    write_csv(out / 'fuerzas_rodaje51.csv', clean(force_rows))
    final_rows = [r for r in rows if r.get('pasos') == max(pasos)]
    write_csv(out / 'resumen_campo_fijo51.csv', clean(final_rows))
    escribir_resumen(clean(report), out, max(pasos))
    print(json.dumps([{k: r.get(k) for k in ('avion', 'ensayo', 'modelo_m', 'posicion_intervalo', 'equilibrado')} for r in clean(final_rows)], ensure_ascii=False, indent=2), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--salida', type=Path)
    parser.add_argument('--pasos', type=int, nargs='+', default=[160, 320, 640])
    args = parser.parse_args()
    ejecutar(ROOT, args.salida, tuple(args.pasos))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
