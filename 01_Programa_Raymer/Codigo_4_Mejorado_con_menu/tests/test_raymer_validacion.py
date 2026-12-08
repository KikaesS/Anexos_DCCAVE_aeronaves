"""Oráculos independientes: unidades, semántica de peso y atribución Excel."""
import math
from pathlib import Path
from copy import deepcopy
import unittest
from validacion.validar_raymer import (BASICAS, LB_PER_KG, MAPA_EXCEL, S2, S3,
                                      ROOT, cargar_modulo, validar_motor, verificar_semantica_crew,
                                      oraculo_basico, oraculo_refinado_v7, oraculo_refinado_v6)


class OraculosRaymer(unittest.TestCase):
    def test_puntos_manuales_por_edicion(self):
        self.assertAlmostEqual(oraculo_basico(400000, "edicion_6"), .44735071394362025, places=13)
        self.assertAlmostEqual(oraculo_basico(400000, "edicion_7"), .4748496784923285, places=13)
        self.assertNotEqual(oraculo_basico(400000, "edicion_6"), oraculo_basico(400000, "edicion_7"))

    def test_coeficientes_mks_fps_impresos_redondeados(self):
        for edition, (a_kg, a_lb, exponent) in BASICAS.items():
            fraction_kg = oraculo_basico(400000, edition)
            fraction_lb = a_lb*(400000*LB_PER_KG)**exponent
            self.assertLess(abs(fraction_kg/fraction_lb-1), .01)

    def test_geometria_variable_es_factor104_y_crew_no_en_we(self):
        fixed = oraculo_basico(447695, "edicion_6")
        variable = oraculo_basico(447695, "edicion_6", kvs=1.04)
        self.assertAlmostEqual(variable/fixed, 1.04, places=13)
        empty = fixed*447695
        self.assertAlmostEqual(empty, 198927.6003019018, places=6)
        self.assertAlmostEqual(empty+1200, 200127.6003019018, places=6)

    def test_invalidos_no_son_cero(self):
        for mass in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                oraculo_basico(mass)
        with self.assertRaises(KeyError):
            oraculo_basico(400000, "edicion_inexistente")

    def test_refinada_conversiones_independientes(self):
        mass, ar, tw, ws, mach = 400000, 8.5, .3, 7000, .85
        # Conversión escrita desde N=lbf*4.44822 y ft=m*.3048;
        # no usa el conversor de la implementación contrastada.
        psf = ws*(.3048**2)/4.4482216152605
        pounds = mass/.45359237
        expected = .869*pounds**-.037*ar**.398*tw**.1*psf**-.161*mach**.05
        self.assertAlmostEqual(oraculo_refinado_v7(mass, ar, tw, ws, mach), expected, places=13)
        expected6 = (.32+.66*pounds**-.13*ar**.3*tw**.06*psf**-.05*mach**.05)
        self.assertAlmostEqual(oraculo_refinado_v6(mass, ar, tw, ws, mach), expected6, places=13)
        self.assertNotAlmostEqual(expected6, expected, places=3)

    def test_atribucion_no_convierte_loftin_en_raymer(self):
        rows = {(r[0], r[1]): r for r in MAPA_EXCEL}
        self.assertIn("Loftin", rows[S3, "C88"][3])
        self.assertIn("Raymer", rows[S2, "C11"][3])
        self.assertIn("Scholz", rows[S3, "C22"][3])


@unittest.skipUnless((ROOT/"datos/raymer/catalogo.json").exists(), "Catálogo en preparación; ejecutar de nuevo al completarlo")
class MotorRaymerReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.module, cls.catalog = validar_motor(ROOT)

    def test_oraculos_publicados_por_edicion(self):
        failures = [r for r in self.report["casos"] if not r["coincide"]]
        self.assertEqual(failures, [])
        self.assertTrue(self.report["todos_rechazos_correctos"])
        self.assertTrue(self.report["manual"]["cero_conservado"])

    def test_pesos_no_deduce_crew_referencia_raymer(self):
        result = verificar_semantica_crew(ROOT, self.catalog)
        self.assertTrue(result["crew_una_sola_vez"])
        self.assertTrue(result["no_descuenta_crew_referencia"])

    def test_editar_coeficiente_oswald_en_memoria_modifica_resultado(self):
        inputs = {"ar": 8.5, "sweep_le_deg": 40.}
        module = self.module
        original = module.estimar("oswald", inputs, "edicion_6", "normal_swept_wing", self.catalog)["valor"]
        edited = deepcopy(self.catalog)
        spec = edited["ediciones"]["edicion_6"]["correlaciones"]["oswald"]
        rows = edited["_filas"][spec["archivo_csv"]]
        row = next(r for r in rows if r["aircraft_class"] == "normal_swept_wing")
        column = spec.get("columnas", {}).get("coefficient", "coefficient")
        row[column] = str(float(row[column])*1.01)
        changed = module.estimar("oswald", inputs, "edicion_6", "normal_swept_wing", edited)["valor"]
        self.assertNotAlmostEqual(original, changed, places=8)
        unchanged = module.estimar("oswald", inputs, "edicion_6", "normal_swept_wing", self.catalog)["valor"]
        self.assertEqual(original, unchanged)


if __name__ == "__main__":
    unittest.main()
