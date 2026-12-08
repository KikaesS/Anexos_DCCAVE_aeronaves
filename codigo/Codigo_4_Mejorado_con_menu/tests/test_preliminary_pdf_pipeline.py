"""Native PDF cases: independent balance, applied matching and physical failures."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest

from ecuaciones.atmosfera import G
from ecuaciones.entradas_mejorado import cargar_entradas
from motor_calculo.solver import cargar, resolver

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / 'datos/casos_pdf_sizing'


def load_case(name):
    return cargar(ROOT, CASES / (name + '.json'))


def solve(values):
    cfg, tables, models, _, segments, zones, distribution = values
    return resolver(cfg, tables, models, segments, zones, distribution, ROOT)


def zero_of_mass_balance(empty_fraction, fuel_fraction):
    """Bisection of mass conservation, independent from relaxed fixed point."""
    lo, hi = 20000., 200000.
    for _ in range(100):
        mid = (lo + hi) / 2
        residual = mid * (1 - empty_fraction(mid) - fuel_fraction) - 15570.
        if residual > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def independent_reference(refined=False, real_polar=False):
    """ISA/Breguet and published coefficients; no sizing helper is imported."""
    gas, temperature = 287.05287, 216.65
    pressure = 101325 * (temperature / 288.15) ** (G / (gas * .0065))
    rho = pressure / (gas * temperature)
    speed = .78 * math.sqrt(1.4 * gas * temperature)
    ldmax = 15.5 * math.sqrt(9.5 / 6.)
    climb = 1.0065 - .0325 * .78 if refined else .985
    if real_polar:
        efficiency = 1.78 * (1 - .045 * 9.5 ** .68) - .64
        induced = 1 / (math.pi * 9.5 * efficiency)
        ldmax = 1 / (2 * math.sqrt(.016 * induced))
        q = .5 * rho * speed * speed
        # Solve the segment fraction by bisection instead of the model's
        # relaxed iteration. Weight at mean cruise mass is specified here.
        lo, hi = .01, 1.
        for _ in range(100):
            fraction = (lo + hi) / 2
            cl = .5 * .97 * climb * (1 + fraction) * (600 * G) / q
            ld = cl / (.016 + induced * cl * cl)
            target = math.exp(-5556000 * .5 / (3600 * speed * ld))
            if fraction > target:
                hi = fraction
            else:
                lo = fraction
        cruise = (lo + hi) / 2
    else:
        cruise = math.exp(-5556000 * .5 / (3600 * speed * .866 * ldmax))
    wait = math.exp(-2700 * .4 / (3600 * ldmax))
    fuel = 1.06 * (1 - .97 * climb * cruise * wait * .995)
    if refined:
        def empty(mass):
            pounds = mass / .45359237
            psf = 600 * G * .3048 ** 2 / 4.4482216152605
            return .869 * pounds ** (-.037) * 9.5 ** .398 * .30 ** .100 * psf ** (-.161) * .82 ** .050
    else:
        empty = lambda mass: 1.202 * mass ** (-.072)
    return zero_of_mass_balance(empty, fuel), fuel


class NativePreliminaryPdfPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.initial_values = load_case('pdf2_raymer_v4_initial')
        cls.initial = solve(cls.initial_values)

    def test_native_first_order_and_refined_against_independent_balance(self):
        for name, refined in [('pdf2_raymer_v4_first_order', False),
                              ('pdf2_raymer_v4_first_order_refinado', True)]:
            with self.subTest(case=name):
                result = solve(load_case(name))
                expected, fuel_fraction = independent_reference(refined=refined)
                self.assertAlmostEqual(result['m0_kg'], expected, delta=.002)
                self.assertAlmostEqual(result['combustible_kg'] / result['m0_kg'], fuel_fraction, places=12)
                self.assertEqual(result['payload_kg'], 15000.)
                self.assertEqual(result['crew_kg'], 570.)
                self.assertEqual(result['deltas_vacio_kg'], 0.)
                self.assertTrue(result['comprobaciones_del_balance']['balance_cumple'])

    def test_initial_real_polar_uses_exact_balance_without_double_0866(self):
        expected, fuel_fraction = independent_reference(refined=True, real_polar=True)
        result = self.initial
        self.assertAlmostEqual(result['m0_kg'], expected, delta=.002)
        self.assertAlmostEqual(result['combustible_kg'] / result['m0_kg'], fuel_fraction, places=11)
        self.assertAlmostEqual(result['ws_n_m2'], 600 * G, places=8)
        self.assertAlmostEqual(result['tw'], .30, places=12)
        self.assertAlmostEqual(result['S_m2'], result['m0_kg'] / 600, places=8)
        self.assertGreater(result['ld_crucero'], 18.)
        self.assertNotAlmostEqual(result['m0_kg'], 79800., delta=100.)

    def test_associated_first_order_uses_its_original_polar_and_selector_block(self):
        comparison = self.initial['primer_orden_asociado']
        self.assertEqual(comparison['estado'], 'calculado')
        first = comparison['resultado']
        expected, _ = independent_reference()
        self.assertAlmostEqual(first['m0_kg'], expected, delta=.002)
        self.assertAlmostEqual(first['ld_max'], 15.5 * math.sqrt(9.5 / 6.), places=10)
        self.assertNotAlmostEqual(first['ld_max'], self.initial['ld_max'], places=3)

    def test_tail_controls_and_cabin_follow_closed_geometry(self):
        result = self.initial
        geometry = result['geometria']
        wing, tail, fuselage = geometry['ala'], geometry['empenajes'], geometry['fuselaje']
        expected_length = .69 * result['m0_kg'] ** .36
        self.assertAlmostEqual(fuselage['longitud_m'], expected_length, places=8)
        self.assertAlmostEqual(tail['brazo_horizontal_m'], .5 * expected_length, places=8)
        self.assertAlmostEqual(tail['brazo_vertical_m'], .5 * expected_length, places=8)
        self.assertAlmostEqual(tail['horizontal_m2'], wing['mac_m'] * result['S_m2'] / (.5 * expected_length), places=8)
        self.assertAlmostEqual(tail['vertical_m2'], .09 * result['b_m'] * result['S_m2'] / (.5 * expected_length), places=8)
        controls = result['prelayout_pdf']['superficies_mando']
        for name, fraction, area in [('alerones', .05, result['S_m2']),
                                     ('elevador', .25, tail['horizontal_m2']),
                                     ('timon', .32, tail['vertical_m2'])]:
            self.assertAlmostEqual(controls[name]['superficie_m2'], fraction * area, places=9)
        cabin = result['prelayout_pdf']['cabina']
        self.assertEqual(sum(row['pasajeros'] for row in cabin['clases']), 150)
        self.assertAlmostEqual(cabin['longitud_lopa_m'], 28.39, places=10)
        self.assertAlmostEqual(cabin['longitud_zonas_m'], 28.45, places=10)
        self.assertAlmostEqual(cabin['diametro_minimo_geometrico_m'], 3.77, places=10)
        self.assertTrue(cabin['cumple_ancho'])
        self.assertTrue(cabin['cumple_longitud'])

    def test_minimum_tw_and_maximum_ws_are_applied_to_mass_and_area(self):
        results = {}
        for criterion in ('minimo_tw', 'maximo_ws'):
            values = load_case('pdf1_v4b_motor_fijo')
            cfg = values[0]
            cfg['propulsion']['modo_empuje'] = 'dimensionado'
            cfg['initial_sizing']['punto_diseno']['criterio'] = criterion
            result = solve(values)
            chosen = result['matching']['punto_elegido']
            with self.subTest(criterion=criterion):
                self.assertTrue(result['punto_diseno_aplicado']['aplicado'])
                self.assertAlmostEqual(result['ws_n_m2'], chosen['ws_n_m2'], delta=1e-6)
                self.assertAlmostEqual(result['tw'], chosen['tw'], delta=1e-8)
                self.assertAlmostEqual(result['S_m2'], result['m0_kg'] * G / chosen['ws_n_m2'], places=7)
                self.assertTrue(result['comprobaciones_del_balance']['balance_cumple'])
                self.assertLess(abs(result['historial_balance'][-1]['residuo_punto_diseno']), 1e-8)
            results[criterion] = result
        self.assertLessEqual(results['minimo_tw']['tw'], results['maximo_ws']['tw'] + 1e-9)
        self.assertGreaterEqual(results['maximo_ws']['ws_n_m2'], results['minimo_tw']['ws_n_m2'] - 1e-6)

    def test_fixed_motor_is_preserved_at_closed_mass(self):
        result = solve(load_case('pdf1_v4b_motor_fijo'))
        self.assertAlmostEqual(result['empuje_total_neto_n'], 240000., places=7)
        self.assertAlmostEqual(result['tw'] * result['m0_kg'] * G, 240000., places=7)
        chosen = result['matching']['punto_motor_fijo']
        self.assertIsNotNone(chosen)
        self.assertAlmostEqual(result['ws_n_m2'], chosen['ws_n_m2'], delta=1e-6)
        self.assertAlmostEqual(result['S_m2'], chosen['S_m2'], places=7)
        self.assertAlmostEqual(result['ws_n_m2']/G,627.2,places=7)
        # La malla del caso nativo debe incluir el límite físico; no cortar
        # accidentalmente en el extremo557 de una tabla meramente auxiliar.
        self.assertAlmostEqual(result['matching']['puntos']['B']['ws_kg_m2'],627.2,places=7)

    def test_comparison_does_not_apply_suggested_point(self):
        values = load_case('pdf1_v4b_motor_fijo')
        cfg = values[0]
        initial_ws = cfg['seleccion']['ws_objetivo_n_m2']
        cfg['initial_sizing']['punto_diseno'].update(criterio='maximo_ws', aplicar=False)
        result = solve(values)
        self.assertAlmostEqual(result['ws_n_m2'], initial_ws, places=9)
        self.assertFalse(result['matching']['aplicado_al_balance'])
        self.assertAlmostEqual(result['matching']['punto_calculado']['ws_n_m2'], initial_ws, places=8)
        self.assertGreater(result['matching']['punto_elegido']['ws_n_m2'], initial_ws)
        # Los límites operativos deben pertenecer al avión cerrado, aunque
        # se muestre en paralelo el óptimo sugerido sin aplicarlo.
        self.assertEqual(result['matching']['factible'],all(r['cumple'] for r in result['matching']['comprobaciones']))
        for scenario in result['matching']['escenarios_operativos']:
            if 'aterrizaje_pista' in scenario['calculos']:
                data=scenario['calculos']['aterrizaje_pista']
                expected=result['S_m2']*.119*scenario['sigma']*2.8*1600
                self.assertAlmostEqual(data['masa_landing_max_kg'],expected,places=5)

    def test_bad_external_polar_does_not_discard_other_academic_results(self):
        from ecuaciones.academicos_mejorado import evaluar_academicos
        cfg={'academicos':{'polar_externa':{'archivo':'archivo_inexistente_qa.csv','Sref_m2':100.},
            'pendiente_ala':{'ar':8.,'mach':.3,'flecha_50_deg':20.}}}
        result=evaluar_academicos(cfg,{},ROOT)
        self.assertEqual(result['polar_externa']['estado'],'entrada_invalida')
        self.assertEqual(result['pendiente_ala']['estado'],'calculado')

    def test_bad_approach_or_tank_capacity_returns_failed_checks(self):
        values = load_case('pdf2_raymer_v4_initial')
        cfg = values[0]
        cfg['seleccion']['ws_objetivo_n_m2'] = 700 * G
        cfg['combustible'].update(tanque_central_util_m3=0., utilizacion_volumen=.001)
        result = solve(values)
        self.assertTrue(result['calculo_convergido'])
        self.assertFalse(result['factible_comprobaciones_implementadas'])
        failures = [row['nombre'] for row in result['comprobaciones_preliminares'] if not row['cumple']]
        self.assertIn('capacidad de combustible conceptual', failures)
        self.assertIn('aterrizaje pista y aproximación', failures)
        self.assertLess(result['matching']['punto_calculado']['margen_ws_kg_m2'], 0.)

    def test_outside_cruise_table_is_not_silently_extrapolated(self):
        values = load_case('pdf2_raymer_v4_initial')
        cfg = values[0]
        cfg['initial_sizing']['punto_diseno'].update(incluir_crucero=True,
            exigir_dominio_crucero=True, crucero={'modo':'tabulada'},
            puntos_crucero=[{'ws_kg_m2':280.,'tw':.341,'h_m':12500.},
                            {'ws_kg_m2':557.,'tw':.183,'h_m':8000.}])
        result = solve(values)
        self.assertTrue(result['calculo_convergido'])
        self.assertFalse(result['factible_comprobaciones_implementadas'])
        self.assertFalse(result['matching']['punto_calculado']['dominio_admisible'])
        self.assertNotIn('crucero', result['matching']['punto_calculado'])

    def test_zara_default_legacy_remains_the_existing_reference(self):
        path = ROOT / 'datos/casos_zara/initial_calibrado.json'
        loaded = cargar_entradas(ROOT, base=path)
        values = cargar(ROOT, path, configuracion=loaded)
        saved = deepcopy(values[0])
        legacy = solve(values)
        explicit = list(values)
        explicit[0] = deepcopy(saved)
        explicit[0]['initial_sizing']['punto_diseno'] = {'metodo':'legacy', 'aplicar':False}
        other = solve(explicit)
        self.assertAlmostEqual(legacy['m0_kg'], other['m0_kg'], places=7)
        self.assertLess(abs(legacy['m0_kg'] / 369500. - 1), .003)
        self.assertAlmostEqual(legacy['empuje_total_neto_n'], 4 * 299800., places=5)
        self.assertEqual(values[0], saved)


if __name__ == '__main__':
    unittest.main()
