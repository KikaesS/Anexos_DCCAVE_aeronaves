"""Contrastes físicos de reservas, CLmax, aeropuerto y fuente TSFC.

Los balances de reserva se contrastan con una integración RK4 independiente
de dm/dt; el matching se contrasta con la ecuación de pérdida y densidad ISA.
No se ajustan resultados a las cifras redondeadas del documento.
"""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest

from ecuaciones.atmosfera import G, isa
from ecuaciones.initial_sizing_mejorado import matching_academico
from ecuaciones.dimensionamiento_pdf import clmax_para_matching
from ecuaciones.propulsion import MapaMotor
from motor_calculo.solver import cargar, resolver

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / 'datos/casos_pdf_sizing/pdf2_raymer_v4_initial.json'


def selector(cfg, path, value):
    cfg['estimaciones'].setdefault('opciones', {}).setdefault('parametros', {})[path] = {'modo':'manual', 'valor':value}


def solve(cfg):
    c, tables, models, _, segs, zones, dist = cargar(ROOT, configuracion=cfg)
    return resolver(c, tables, models, segs, zones, dist, ROOT)


class CompatibilidadInitialSizing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads(CASE.read_text(encoding='utf-8-sig'))
        cls.raw['initial_sizing']['comparar_primer_orden'] = False
        cls.base = solve(cls.raw)

    def test_base_pdf2_conserva_cierre_previo(self):
        self.assertAlmostEqual(self.base['m0_kg'], 72824.41854124697, delta=.002)
        self.assertAlmostEqual(self.base['combustible_kg'], 16999.957839010844, delta=.002)
        self.assertTrue(self.base['comprobaciones_del_balance']['balance_cumple'])

    def test_contingencia_y_reserva_contra_balance_rk4(self):
        cfg = deepcopy(self.raw)
        selector(cfg, 'masas.fraccion_vacio', .5)
        cfg['mision'].pop('reserva_final_kg')
        cfg['mision'].update(contingencia_fraccion_trip=.05, reserva_final_min_kg=1000., alternativo_nmi=200.,
                             alcance_nominal_destino_nmi=3000.,reserva_tiempo_fraccion=.1)
        cfg['initial_sizing']['metodo_crucero'] = 'polar_analitica'
        result = solve(cfg)
        # Integración independiente de beta=m/m0 con polar parabólica fija.
        atm = isa(11000.)
        speed = .78 * atm['a_m_s']
        q = .5 * atm['rho_kg_m3'] * speed * speed
        cd0 = .016
        e = 1.78 * (1 - .045 * 9.5 ** .68) - .64
        k = 1 / (math.pi * 9.5 * e)
        ws = 600 * G
        initial = .97 * .98115
        def cruise(distance_nmi):
            beta = initial
            dt = distance_nmi * 1852 / speed / 4000
            def derivative(b):
                return -.5 / 3600 * (q * cd0 / ws + k * b * b * ws / q)
            for _ in range(4000):
                k1 = derivative(beta)
                k2 = derivative(beta + dt * k1 / 2)
                k3 = derivative(beta + dt * k2 / 2)
                k4 = derivative(beta + dt * k3)
                beta += dt * (k1 + 2*k2 + 2*k3 + k4) / 6
            return beta
        ldmax = 1 / (2 * math.sqrt(cd0 * k))
        wait = math.exp(-.75 * .4 / ldmax)
        trip = cruise(3000) * .995
        final = cruise(3500) * wait * .995
        fuel_fraction = 1.06 * (1 - final + .05 * (1 - trip))
        expected_m0 = (15570. + 1000.) / (1 - .5 - fuel_fraction)
        self.assertAlmostEqual(result['m0_kg'], expected_m0, delta=.001)
        self.assertAlmostEqual(result['combustible_kg'], expected_m0 * fuel_fraction + 1000., delta=.001)
        self.assertAlmostEqual(result['combustible_contingencia_kg'], expected_m0 * 1.06 * .05 * (1-trip), delta=.001)
        self.assertEqual(result['hipotesis']['campo_reserva_final'], 'reserva_final_min_kg')
        self.assertEqual(result['desglose_combustible']['alcance_nominal_para_contingencia_nmi'],3000.)

    def test_first_order_contingencia_no_grava_reserva_tiempo(self):
        cfg = json.loads((ROOT/'datos/casos_pdf_sizing/pdf2_raymer_v4_first_order.json').read_text(encoding='utf-8-sig'))
        selector(cfg,'masas.fraccion_vacio',.5)
        cfg['primer_orden']['metodo_vacio'] = 'selector'
        cfg['mision'].update(alcance_nominal_destino_nmi=3000.,reserva_tiempo_fraccion=.1,
                             alternativo_nmi=200.,contingencia_fraccion_trip=.05)
        result = solve(cfg)
        speed = .78*isa(11000.)['a_m_s']
        ldmax = 15.5*math.sqrt(9.5/6.)
        ldc = .866*ldmax
        def cruise(distance):return math.exp(-distance*1852*.5/(3600*speed*ldc))
        nominal = .97*.985*cruise(3000)*.995
        final = .97*.985*cruise(3500)*.995*math.exp(-.75*.4/ldmax)
        fuel_fraction = 1.06*(1-final+.05*(1-nominal))
        expected_m0 = 15570./(1-.5-fuel_fraction)
        self.assertAlmostEqual(result['m0_kg'],expected_m0,delta=.001)
        self.assertAlmostEqual(result['base_contingencia']['fraccion_final_viaje_nominal'],nominal,places=12)
        self.assertEqual(result['base_contingencia']['alcance_nominal_nmi'],3000.)

    def test_alias_de_reserva_equivale_al_nombre_principal(self):
        cfg = deepcopy(self.raw)
        cfg['mision'].pop('reserva_final_kg')
        cfg['mision']['reserva_final_min_kg'] = 1000.
        alias = solve(cfg)
        cfg['mision']['reserva_final_kg'] = 1000.
        principal = solve(cfg)
        self.assertAlmostEqual(alias['m0_kg'], principal['m0_kg'], places=7)
        self.assertGreater(alias['m0_kg'], self.base['m0_kg'])
        cfg['mision']['reserva_final_kg'] = 0.
        self.assertAlmostEqual(solve(cfg)['m0_kg'], self.base['m0_kg'], places=7)

    def test_contingencia_no_se_suma_al_combustible_quemado(self):
        cfg = deepcopy(self.raw)
        cfg['mision']['contingencia_fraccion_trip'] = .05
        result = solve(cfg)
        self.assertGreater(result['m0_kg'], self.base['m0_kg'])
        data = result['desglose_combustible']
        expected = data['quemado_perfil_kg'] + data['contingencia_trip_cargada_kg'] + data['incremento_multiplicador_sobre_quemado_kg'] + data['reserva_final_kg']
        self.assertAlmostEqual(result['combustible_kg'], expected, places=7)

    def test_selector_clmax_landing_cambia_matching_y_factibilidad(self):
        cfg = deepcopy(self.raw)
        selector(cfg, 'aerodinamica.clmax_landing', 1.8)
        result = solve(cfg)
        expected = .5 * isa(0)['rho_kg_m3'] * (135*1852/3600/1.23)**2 * 1.8 / (.85*G)
        self.assertAlmostEqual(result['matching']['limite_ws_aterrizaje_kg_m2'], expected, places=9)
        self.assertFalse(result['matching']['punto_calculado']['aterrizaje_admisible'])
        self.assertEqual(result['matching']['hipotesis']['fuentes_clmax']['aerodinamica.clmax_landing']['metodo'], 'manual')

    def test_matching_legacy_tambien_respeta_selectores(self):
        cfg = deepcopy(self.raw)
        selector(cfg, 'aerodinamica.clmax_to', 1.7)
        selector(cfg, 'aerodinamica.clmax_landing', 1.8)
        prepared = cargar(ROOT, configuracion=cfg)[0]
        data = matching_academico(prepared, .016, self.base['k'], ws_values=[600.])
        sigma = 1.
        self.assertAlmostEqual(data['curvas'][0]['despegue'],2.34*600/(2336*sigma*1.7),places=12)
        self.assertAlmostEqual(data['limite_ws_aterrizaje_kg_m2'],.107*1.8*1600/.85,places=12)

    def test_escenarios_heredan_clmax_resuelto_y_respetan_override_explicito(self):
        cfg = deepcopy(self.raw)
        selector(cfg, 'aerodinamica.clmax_landing', 1.8)
        selector(cfg, 'aerodinamica.clmax_to', 1.7)
        scenario = {'nombre':'base','altitud_m':0.,'delta_isa_k':0.,
                    'pista_landing_m':1600.,'pista_to_m':2336.,'beta_landing':.85}
        cfg['initial_sizing']['punto_diseno']['escenarios_operativos'] = [scenario,{**scenario,'clmax_landing':2.6}]
        result = solve(cfg)
        first, explicit = result['matching']['escenarios_operativos']
        landing = first['calculos']['aterrizaje_pista']
        takeoff = first['calculos']['despegue_pista']
        self.assertAlmostEqual(landing['masa_landing_max_kg'],result['S_m2']*.107*1.8*1600,places=7)
        expected_to = math.sqrt(2336*result['S_m2']*1.7*result['empuje_total_neto_n']/(2.34*G))
        self.assertAlmostEqual(takeoff['masa_to_max_kg'],expected_to,places=7)
        self.assertEqual(landing['fuente_clmax'],'aerodinamica_resuelta_del_caso')
        self.assertAlmostEqual(explicit['calculos']['aterrizaje_pista']['masa_landing_max_kg'],result['S_m2']*.107*2.6*1600,places=7)
        self.assertEqual(explicit['calculos']['aterrizaje_pista']['fuente_clmax'],'escenario.clmax_landing')

    def test_clmax_historico_despegue_reduce_incrementos_y_no_limpio(self):
        cfg = deepcopy(self.raw)
        options = cfg['estimaciones'].setdefault('opciones',{})
        options['edicion'] = 'edicion_6'
        inputs = {'clmax_perfil':1.8,'sweep_hinge_deg':30.,
                  'flap_device':'double_slotted','flapped_wing_fraction':.65,
                  'flap_chord_extension_ratio':1.2,'slat_device':'slat',
                  'slatted_wing_fraction':.8,'slat_chord_extension_ratio':1.1,
                  'factor_incremento_to':.7}
        for phase in ('to','landing'):
            options.setdefault('parametros',{})['aerodinamica.clmax_'+phase] = {
                'modo':'historico','correlacion':'clmax_dispositivos','entradas':dict(inputs)}
        prepared = cargar(ROOT,configuracion=cfg)[0]
        aero, trace = clmax_para_matching(prepared)
        sweep_le = math.atan(math.tan(math.radians(25.))+(1-.24)/(9.5*(1+.24)))
        clean = .9*1.8*math.cos(math.radians(25.))
        increment = .9*1.6*1.2*.65*math.cos(math.radians(30.)) + .9*.4*1.1*.8*math.cos(sweep_le)
        self.assertAlmostEqual(aero['clmax_to'],clean+.7*increment,places=12)
        self.assertAlmostEqual(aero['clmax_landing'],clean+increment,places=12)
        self.assertLess(aero['clmax_to'],aero['clmax_landing'])
        self.assertEqual(trace['aerodinamica.clmax_to']['factor_configuracion'],.7)

    def test_altitud_y_temperatura_aeropuerto_son_default_matching(self):
        cfg = deepcopy(self.raw)
        cfg['aeropuerto'].update(altitud_m=2000., delta_isa_k=15.)
        result = solve(cfg)
        rho = isa(2000.,15.)['rho_kg_m3']
        expected = .5*rho*(135*1852/3600/1.23)**2*2.8/(.85*G)
        self.assertAlmostEqual(result['matching']['limite_ws_aterrizaje_kg_m2'],expected,places=9)
        self.assertEqual(result['matching']['hipotesis']['altitud_base_m'],2000.)
        self.assertEqual(result['matching']['hipotesis']['delta_isa_base_k'],15.)
        self.assertEqual(result['matching']['hipotesis']['fuente_altitud_base'],'aeropuerto.altitud_m')

    def test_base_matching_explicita_prevalece_y_queda_trazada(self):
        cfg = deepcopy(self.raw)
        cfg['aeropuerto'].update(altitud_m=2000., delta_isa_k=15.)
        cfg['initial_sizing']['punto_diseno'].update(altitud_base_m=0.,delta_isa_base_k=0.)
        result = solve(cfg)
        self.assertAlmostEqual(result['matching']['limite_ws_aterrizaje_kg_m2'],self.base['matching']['limite_ws_aterrizaje_kg_m2'],places=9)
        self.assertEqual(result['matching']['hipotesis']['fuente_altitud_base'],'punto_diseno.altitud_base_m')

    def test_catalogo_tsfc_prevalece_sobre_selector_y_sigue_mapa_anclado(self):
        cfg = deepcopy(self.raw)
        cfg['propulsion'].update(fuente_tsfc='catalogo_motor',motor_tsfc='CFM56-7B26',aceptar_forma_mapa_sintetico=True)
        prepared = cargar(ROOT, configuracion=cfg)[0]
        p = prepared['propulsion']
        expected = MapaMotor(ROOT/p['archivo_mapa_motor'],p['factor_tsfc']).evaluar(11000.,.78)[1]
        result = solve(cfg)
        self.assertAlmostEqual(result['tsfc_crucero_h_inv'],expected,places=12)
        self.assertNotAlmostEqual(result['tsfc_crucero_h_inv'],.5,places=3)
        self.assertGreater(result['m0_kg'],self.base['m0_kg'])
        self.assertEqual(result['fuentes_tsfc']['crucero']['metodo'],'anclaje_monopunto_catalogo_motor')
        self.assertEqual(result['fuentes_tsfc']['crucero']['selector_sustituido']['valor'],.5)

    def test_rechaza_reservas_invalidas_antes_del_balance(self):
        for changes in ({'contingencia_fraccion_trip':-.01},{'contingencia_fraccion_trip':1.1},{'reserva_final_kg':-100.}):
            with self.subTest(changes=changes):
                cfg = deepcopy(self.raw)
                cfg['mision'].update(changes)
                with self.assertRaises(ValueError):solve(cfg)


if __name__ == '__main__':
    unittest.main()
