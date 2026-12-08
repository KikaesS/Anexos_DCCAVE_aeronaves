"""Controles de referencia del matching y de sus convenciones físicas.

Los fixtures proceden de PDF1 pp2-5/10-11 y Scholz5.28 p5-17. Ninguna
prueba abre los PDF, necesita red ni ejecuta la aplicación instalada.
"""
import copy
import math
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ecuaciones.atmosfera import G
from ecuaciones.dimensionamiento_pdf import alpha_loftin_scholz, evaluar_diseno


def configuracion_pdf1():
    return {
        'initial_sizing': {'punto_diseno': {
            'metodo': 'loftin_pdf1', 'criterio': 'motor_fijo', 'aplicar': True,
            'incluir_crucero': True, 'exigir_dominio_crucero': True,
            'crucero': {'modo': 'loftin_altitud_libre', 'bpr': 5,
                'cl_diseno': .36, 'ld_crucero': 16.887,
                'altitud_min_m': 0, 'altitud_max_m': 12500, 'beta': 1.}}},
        'aerodinamica': {'ar': 9.5, 'clmax_to': 2.2, 'clmax_landing': 2.8},
        'aeropuerto': {'pista_to_m': 2336., 'pista_landing_m': 1600.,
                      'beta_landing_diseno': .85},
        'mision': {'mach_crucero': .78},
        'propulsion': {'numero_motores': 2, 'modo_empuje': 'fijo',
                      'empuje_motor_sin_instalar_n': 120000., 'eta_instalacion_sl': 1.},
        'seleccion': {'ws_min_n_m2': 300 * G, 'ws_max_n_m2': 1000 * G,
                     'ws_objetivo_n_m2': 600 * G, 'tw_min': .3},
    }


class DimensionamientoPDFTests(unittest.TestCase):
    CD0 = .016
    # Polar auxiliar coherente con Emax19.5. La curva PDF1 usa CL/E
    # declarados de forma independiente, tal como lo hace el documento.
    K = .041091387245233396

    @classmethod
    def setUpClass(cls):
        cls.base_cfg = configuracion_pdf1()
        cls.base = evaluar_diseno(cls.base_cfg, cls.CD0, cls.K, 79800.)

    def evaluar(self, cfg=None, masa=79800., tw_instalado=None):
        return evaluar_diseno(cfg or configuracion_pdf1(), self.CD0, self.K,
                              masa, tw_instalado=tw_instalado)

    def test_01_vertices_a_b_c_reproducen_pdf1(self):
        expected = {
            'A': (545.6325834142535, .24843949353777883, 146.25226283345782, 194421.46091232024),
            'B': (627.2, .2855790784557907, 127.23214285714288, 223485.8107651307),
            'C': (627.2, .3066815678129108, 127.23214285714288, 240000.),
        }
        for name, values in expected.items():
            with self.subTest(point=name):
                point = self.base['puntos'][name]
                for field, expected_value in zip(('ws_kg_m2', 'tw', 'S_m2', 'empuje_total_neto_n'), values):
                    self.assertAlmostEqual(point[field], expected_value, places=7)
                self.assertTrue(point['factible'])
                self.assertTrue(point['completo_matching'])

    def test_02_landing_modernizado_e_historico_son_distintos(self):
        self.assertAlmostEqual(self.base['limite_ws_pista_kg_m2'], 627.2, places=10)
        cfg = configuracion_pdf1()
        cfg['initial_sizing']['punto_diseno']['kL_kg_m3'] = .107
        result = self.evaluar(cfg)
        self.assertAlmostEqual(result['limite_ws_pista_kg_m2'], 563.9529411764705, places=10)
        self.assertAlmostEqual(result['puntos']['A']['ws_kg_m2'], 545.6325834142535, places=7)

    def test_03_unidades_de_carga_alar_y_empuje(self):
        point = self.base['puntos']['C']
        self.assertAlmostEqual(point['ws_n_m2'], 6150.73088, places=8)
        self.assertAlmostEqual(point['ws_n_m2'] / point['ws_kg_m2'], 9.80665, places=10)
        self.assertAlmostEqual(point['S_m2'] * point['ws_n_m2'], 79800 * 9.80665, places=7)
        self.assertAlmostEqual(point['tw'] * 79800 * 9.80665, 240000., places=7)
        self.assertAlmostEqual(point['b_m'], 34.7664400987915, places=8)

    def test_04_lapse_primario_5_28_no_lapse_inventado(self):
        self.assertAlmostEqual(alpha_loftin_scholz(12500., 5.), .1735, places=12)
        self.assertAlmostEqual(alpha_loftin_scholz(8000., 5.), .3229, places=12)
        self.assertAlmostEqual(alpha_loftin_scholz(0., 5.), .5885, places=12)
        with self.assertRaises(ValueError):
            alpha_loftin_scholz(30000., 5.)

    def test_05_crucero_se_resuelve_en_altura_y_no_mtow_fl410(self):
        point = self.base['puntos']['A']
        self.assertAlmostEqual(point['altitud_crucero_matching_m'], 8136.879609832675, places=6)
        self.assertAlmostEqual(point['crucero'], .18600944934878116, places=10)
        self.assertLess(point['crucero'], point['segundo_segmento_oei'])
        self.assertNotIn('techo_inicial', point['restricciones_activas'])
        self.assertAlmostEqual(self.base['puntos']['C']['altitud_crucero_matching_m'],
                               7164.645377036417, places=6)

    def test_06_raymer_aproximacion_no_impone_pista_no_pedida(self):
        cfg = configuracion_pdf1()
        cfg['propulsion']['modo_empuje'] = 'dimensionado'
        cfg['initial_sizing']['punto_diseno'].update(
            metodo='raymer_v4', criterio='manual', vapp_max_kt=135., mach_max=.9)
        result = self.evaluar(cfg)
        self.assertEqual(result['limite_aterrizaje_aplicado'], 'aproximacion')
        self.assertAlmostEqual(result['limite_ws_pista_kg_m2'], 563.9529411764705, places=9)
        self.assertAlmostEqual(result['limite_ws_aproximacion_kg_m2'], 655.9319819808121, places=8)
        self.assertGreater(result['limite_ws_aterrizaje_kg_m2'], 600.)
        self.assertTrue(result['punto_manual']['aterrizaje_admisible'])
        self.assertAlmostEqual(result['tw_historico_raymer'], .2862472530018915, places=12)
        self.assertAlmostEqual(result['velocidad_aproximacion_implicita_m_s'], 68., places=12)

    def test_07_cl_optimo_alcance_y_ws_son_coherentes(self):
        result = self.base
        self.assertAlmostEqual(result['ld_max'], 19.5, places=10)
        self.assertAlmostEqual(result['cl_optimo_alcance'], .3602665679743265, places=8)
        self.assertAlmostEqual(result['ws_crucero_objetivo_kg_m2'], 373.0252131045776, places=7)
        self.assertAlmostEqual(result['ws_crucero_objetivo_n_m2'] / G,
                               result['ws_crucero_objetivo_kg_m2'], places=9)

    def test_08_sigma_de_altura_es_relativa_al_nivel_del_mar(self):
        cfg = configuracion_pdf1()
        cfg['initial_sizing']['punto_diseno'].update(altitud_base_m=1500., delta_isa_base_k=20.)
        result = self.evaluar(cfg)
        self.assertAlmostEqual(result['sigma'], .8058377203247625, places=12)
        self.assertNotAlmostEqual(result['sigma'], .9329758713136728, places=4)

    def test_09_region_vacia_devuelve_puntos_nulos_sin_abortar(self):
        cfg = configuracion_pdf1()
        cfg['initial_sizing']['punto_diseno'].update(ws_min_kg_m2=700., ws_max_kg_m2=1000.)
        result = self.evaluar(cfg)
        self.assertEqual(result['puntos'], {'A': None, 'B': None, 'C': None})
        self.assertIsNone(result['punto_elegido'])
        self.assertFalse(result['factible'])
        self.assertTrue(result['curvas'])

    def test_10_motor_insuficiente_no_crece_automaticamente(self):
        cfg = configuracion_pdf1()
        cfg['propulsion']['empuje_motor_sin_instalar_n'] = 50000.
        result = self.evaluar(cfg)
        self.assertIsNone(result['punto_motor_fijo'])
        self.assertFalse(result['factible'])
        self.assertIsNotNone(result['punto_minimo_tw'])
        self.assertEqual(cfg['propulsion']['empuje_motor_sin_instalar_n'], 50000.)

    def test_11_candidato_manual_inadmisible_informa_margenes(self):
        cfg = configuracion_pdf1()
        cfg['initial_sizing']['punto_diseno']['criterio'] = 'manual'
        cfg['seleccion']['ws_objetivo_n_m2'] = 700 * G
        result = self.evaluar(cfg)
        point = result['punto_elegido']
        self.assertFalse(point['factible'])
        self.assertFalse(point['aterrizaje_admisible'])
        self.assertAlmostEqual(point['margen_ws_kg_m2'], -72.8, places=8)
        self.assertIn('despegue', point['margenes_tw'])
        self.assertTrue(any(not check['cumple'] for check in result['comprobaciones']))

    def test_12_perdida_de_un_motor_se_aplica_una_vez(self):
        for engines, expected in ((2, .24843949353777883),
                                  (3, .19082962015333412),
                                  (4, .17362632902518586)):
            cfg = configuracion_pdf1()
            cfg['propulsion']['numero_motores'] = engines
            with self.subTest(engines=engines):
                result = self.evaluar(cfg)
                self.assertAlmostEqual(result['punto_manual']['segundo_segmento_oei'], expected, places=10)
        self.assertEqual(self.base['beta_segundo_segmento'], 1.)

    def test_13_entrada_no_se_muta_y_t_instalado_es_total(self):
        cfg = configuracion_pdf1()
        before = copy.deepcopy(cfg)
        result = self.evaluar(cfg, tw_instalado=.32)
        self.assertEqual(cfg, before)
        self.assertAlmostEqual(result['punto_motor_fijo']['tw'], .32, places=12)
        self.assertAlmostEqual(result['punto_motor_fijo']['empuje_total_neto_n'],
                               .32 * 79800 * G, places=7)

    def test_14_raices_mantienen_el_optimo_al_cambiar_la_malla(self):
        cfg = configuracion_pdf1()
        cfg['initial_sizing']['punto_diseno']['intervalos_malla'] = 20
        coarse = self.evaluar(cfg)
        cfg['initial_sizing']['punto_diseno']['intervalos_malla'] = 197
        fine = self.evaluar(cfg)
        for name in ('A', 'B', 'C'):
            with self.subTest(point=name):
                self.assertAlmostEqual(coarse['puntos'][name]['ws_kg_m2'],
                                       fine['puntos'][name]['ws_kg_m2'], places=7)
        self.assertEqual(set(coarse['puntos']['A']['restricciones_activas']),
                         {'despegue', 'segundo_segmento_oei'})

    def test_15_tabla_crucero_no_extrapola_dominio(self):
        cfg = configuracion_pdf1()
        settings = cfg['initial_sizing']['punto_diseno']
        settings.update(criterio='manual', puntos_crucero=[
            {'ws_kg_m2': 280., 'tw': .341, 'h_m': 12500.},
            {'ws_kg_m2': 557., 'tw': .183, 'h_m': 8000.}])
        settings['crucero'] = {'modo': 'tabulada'}
        result = self.evaluar(cfg)
        self.assertFalse(result['punto_elegido']['dominio_admisible'])
        self.assertFalse(result['completo_matching'])
        self.assertIsNone(result['punto_elegido']['altitud_crucero_matching_m'])
        self.assertNotIn('crucero', result['punto_elegido'])
        self.assertFalse(result['factible'])

    def test_16_polar_fija_requiere_alpha_y_beta_coherentes(self):
        cfg = configuracion_pdf1()
        settings = cfg['initial_sizing']['punto_diseno']
        settings['crucero'] = {'modo': 'polar_fija', 'altitud_m': 11000., 'beta': .9}
        with self.assertRaisesRegex(ValueError, 'alpha'):
            self.evaluar(cfg)
        settings['crucero']['alpha'] = .2
        result = self.evaluar(cfg)
        self.assertTrue(result['punto_manual']['crucero_evaluado'])
        self.assertEqual(result['punto_manual']['altitud_crucero_matching_m'], 11000.)
        self.assertAlmostEqual(result['beta_crucero'], .9, places=12)
        self.assertGreater(result['punto_manual']['crucero'], 0.)

    def test_17_escenarios_limitan_masa_sin_redimensionar_motor(self):
        cfg = configuracion_pdf1()
        cfg['initial_sizing']['punto_diseno']['escenarios_operativos'] = [
            {'nombre': 'caliente y alto', 'altitud_m': 1500., 'delta_isa_k': 20., 'pista_to_m': 2336.,
             'oei_ruta': {'altitud_m': 6000., 'mach': .5, 'alpha': .35, 'gradiente': .012, 'beta': .9},
             'techo': {'altitud_m': 11000., 'mach': .78, 'alpha': .2, 'roc_m_s': 2.54, 'beta': .9}},
            {'nombre': 'sin condición de campo', 'pista_to_m': 1000.},
        ]
        result = self.evaluar(cfg)
        scenario = result['escenarios_operativos'][0]
        self.assertTrue(scenario['completo'])
        self.assertAlmostEqual(scenario['calculos']['despegue_pista']['masa_to_max_kg'],
                               74234.76379523381, places=6)
        self.assertLess(scenario['masa_to_operativa_max_kg'], 79800.)
        self.assertEqual(scenario['masa_estructural_kg'], 79800.)
        self.assertAlmostEqual(scenario['empuje_instalado_total_n'], 240000., places=7)
        self.assertFalse(result['escenarios_operativos'][1]['completo'])
        self.assertTrue(result['escenarios_operativos'][1]['advertencias'])

    def test_18_datos_invalidos_se_distinguen_de_inviabilidad(self):
        with self.assertRaisesRegex(ValueError, 'm0_kg'):
            self.evaluar(masa=-1.)
        with self.assertRaisesRegex(ValueError, 'cd0'):
            evaluar_diseno(configuracion_pdf1(), math.nan, self.K, 79800.)
        cfg = configuracion_pdf1()
        cfg['propulsion']['numero_motores'] = 1
        with self.assertRaisesRegex(ValueError, 'motores'):
            self.evaluar(cfg)
        cfg = configuracion_pdf1()
        cfg['initial_sizing']['punto_diseno'].update(metodo='raymer_v4')
        with self.assertRaisesRegex(ValueError, 'vapp_max'):
            self.evaluar(cfg)


if __name__ == '__main__':
    unittest.main(verbosity=2)
