"""Oráculos independientes de hipersustentación, forma y curvas digitizadas.

Los puntos escritos aquí son lecturas de las Figuras 4.14, 4.24 y 5.3,
no aeronaves de validación. Los ajustes se contrastan con statistics, sin
llamar al ajustador interno del modelo. Sólo se editan copias temporales CSV.
"""
from copy import deepcopy
import csv
import hashlib
import math
from pathlib import Path
import shutil
import statistics
import tempfile
import unittest

from ecuaciones.raymer import cargar_catalogo, estimar


ROOT = Path(__file__).resolve().parents[1]
THICKNESS_SUB = [(0., .157), (.25, .152), (.5, .146), (.75, .141), (.95, .136)]
THICKNESS_SUP = [(1., .055), (1.5, .043), (2., .036), (2.5, .033),
                 (3., .031), (3.5, .031), (4., .033)]
TAPER = [(0., .45), (10., .32), (20., .22), (30., .15),
         (40., .10), (50., .065), (60., .04)]
CLMAX_DOUBLE = [(0., 2.99), (10., 2.93), (20., 2.79), (30., 2.59),
                (40., 2.32), (50., 2.), (60., 1.63)]


def cos_deg(angle):
    return math.cos(math.radians(angle))


def fit_oracle(points, method):
    """OLS con la biblioteca estándar y residuos en las unidades de lectura."""
    xs, ys = zip(*points)
    if method == "exponencial":
        regression = statistics.linear_regression(xs, [math.log(y) for y in ys])
        a, b = math.exp(regression.intercept), regression.slope
        predict = lambda x: a*math.exp(b*x)
        r2 = statistics.correlation(xs, [math.log(y) for y in ys])**2
    elif method == "coseno":
        transformed = [cos_deg(x) for x in xs]
        regression = statistics.linear_regression(transformed, ys)
        a, b = regression.intercept, regression.slope
        predict = lambda x: a+b*cos_deg(x)
        r2 = statistics.correlation(transformed, ys)**2
    else:
        regression = statistics.linear_regression(xs, ys)
        a, b = regression.intercept, regression.slope
        predict = lambda x: a+b*x
        r2 = statistics.correlation(xs, ys)**2
    residuals = [predict(x)-y for x, y in points]
    return a, b, r2, predict, max(map(abs, residuals)), math.sqrt(statistics.mean(r*r for r in residuals))


class RaymerAdicionales(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = cargar_catalogo(ROOT)

    def estimate(self, name, inputs, aircraft_class="jet_transport", catalog=None):
        return estimar(name, inputs, "edicion_6", aircraft_class,
                       self.catalog if catalog is None else catalog)

    def high_lift_inputs(self, **changes):
        data = dict(ar=8.5, clmax_perfil=1.8, sweep_deg=37.5,
                    sweep_le_deg=40., sweep_hinge_deg=30.,
                    flap_device="double_slotted", flapped_wing_fraction=.65,
                    flap_chord_extension_ratio=1.2,
                    slat_device="slat", slatted_wing_fraction=.8,
                    slat_chord_extension_ratio=1.1,
                    factor_incremento_to=.7, fase="landing")
        data.update(changes)
        return data

    def form_inputs(self, **changes):
        data = dict(ar=68.4**2/554., taper=.28, sweep_deg=37.5,
                    espesor_relativo=.12, x_c_espesor_maximo=.5,
                    mach_estado=.85)
        data.update(changes)
        return data

    def test_high_lift_coeficiente09_y_flechas_de_cada_superficie(self):
        result = self.estimate("clmax_dispositivos", self.high_lift_inputs())
        clean = .9*1.8*cos_deg(37.5)
        flap = .9*(1.6*1.2)*.65*cos_deg(30.)
        slat = .9*(.4*1.1)*.8*cos_deg(40.)
        self.assertAlmostEqual(result["clmax_limpio"], clean, places=13)
        self.assertAlmostEqual(result["incremento_flap"], flap, places=13)
        self.assertAlmostEqual(result["incremento_slat"], slat, places=13)
        self.assertAlmostEqual(result["valor"], clean+flap+slat, places=13)
        self.assertEqual(float(result["dependencia_limpio"]["fila_coeficientes"]["coefficient"]), .9)

    def test_high_lift_to_reduce_solo_incrementos_no_clmax_limpio(self):
        landing = self.estimate("clmax_dispositivos", self.high_lift_inputs())
        takeoff = self.estimate("clmax_dispositivos", self.high_lift_inputs(fase="to"))
        expected = landing["clmax_limpio"]+.7*(landing["incremento_flap"]+landing["incremento_slat"])
        self.assertAlmostEqual(takeoff["valor"], expected, places=13)
        self.assertGreater(takeoff["valor"], .7*landing["valor"])
        approach = self.estimate("clmax_dispositivos", self.high_lift_inputs(fase="approach"))
        self.assertEqual(approach["valor"], landing["valor"])

    def test_high_lift_sin_dispositivos_y_exponente_cuerda(self):
        data = self.high_lift_inputs(flap_device="none", slat_device="ninguno",
                                    flapped_wing_fraction=0., slatted_wing_fraction=0.,
                                    flap_chord_extension_ratio=1., slat_chord_extension_ratio=1.)
        self.assertAlmostEqual(self.estimate("clmax_dispositivos", data)["valor"],
                               .9*1.8*cos_deg(37.5), places=13)
        plain = self.estimate("clmax_dispositivos", self.high_lift_inputs(flap_device="plain_and_split"))
        self.assertAlmostEqual(plain["incremento_flap"], .9*.9*.65*cos_deg(30.), places=13)
        fowler = self.estimate("clmax_dispositivos", self.high_lift_inputs(flap_device="fowler"))
        self.assertAlmostEqual(fowler["incremento_flap"], .9*1.3*1.2*.65*cos_deg(30.), places=13)

    def test_high_lift_dominios_rechazan_datos_imposibles(self):
        changes = [dict(flapped_wing_fraction=1.01), dict(slatted_wing_fraction=-.01),
                   dict(flap_chord_extension_ratio=.99), dict(slat_chord_extension_ratio=.99),
                   dict(sweep_hinge_deg=75.), dict(sweep_le_deg=-1.),
                   dict(flap_device="dispositivo_inventado"), dict(ar=4.),
                   dict(fase="to", factor_incremento_to=.59),
                   dict(fase="to", factor_incremento_to=.81), dict(fase="crucero"),
                   dict(clmax_perfil=float("nan"))]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.estimate("clmax_dispositivos", self.high_lift_inputs(**change))

    def test_factor_forma_flecha_desde_coordenadas_trapezoidales(self):
        data = self.form_inputs()
        semi_span = 68.4/2
        root_chord = 2*554/(68.4*(1+.28))
        tip_chord = .28*root_chord
        # Posiciones longitudinales: la línea del cuarto de cuerda define el
        # borde de ataque de la punta; después se sitúa el espesor máximo.
        tip_le = semi_span*math.tan(math.radians(37.5))+.25*(root_chord-tip_chord)
        root_max = .5*root_chord
        tip_max = tip_le+.5*tip_chord
        sweep = math.degrees(math.atan2(tip_max-root_max, semi_span))
        expected = (1+.6/.5*.12+100*.12**4)*1.34*.85**.18*cos_deg(sweep)**.28
        result = self.estimate("factor_forma_ala", data)
        self.assertLess(sweep, 37.5)
        self.assertAlmostEqual(result["flecha_espesor_maximo_calculada_deg"], sweep, places=12)
        self.assertAlmostEqual(result["valor"], expected, places=13)
        explicit = self.estimate("factor_forma_ala", self.form_inputs(sweep_max_thickness_deg=sweep))
        self.assertAlmostEqual(explicit["valor"], expected, places=13)

    def test_factor_forma_xc_cuarto_y_flecha_explicita_no_usar_le(self):
        quarter = self.estimate("factor_forma_ala", self.form_inputs(x_c_espesor_maximo=.25))
        self.assertAlmostEqual(quarter["flecha_espesor_maximo_calculada_deg"], 37.5, places=12)
        explicit = self.estimate("factor_forma_ala", self.form_inputs(sweep_max_thickness_deg=30., sweep_le_deg=55.))
        expected = (1+.6/.5*.12+100*.12**4)*1.34*.85**.18*cos_deg(30.)**.28
        self.assertAlmostEqual(explicit["valor"], expected, places=13)

    def test_factor_forma_limites_mach_y_mdd_explicitos(self):
        changes = [dict(mach_estado=0.), dict(mach_estado=1.), dict(mach_estado=1.2),
                   dict(espesor_relativo=.5), dict(x_c_espesor_maximo=1.),
                   dict(x_c_espesor_maximo=0.), dict(sweep_max_thickness_deg=75.),
                   dict(sweep_max_thickness_deg=-.1), dict(mach_estado=float("inf")),
                   dict(mach_divergencia_resistencia=.85)]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.estimate("factor_forma_ala", self.form_inputs(**change))
        permitted = self.estimate("factor_forma_ala", self.form_inputs(mach_divergencia_resistencia=.86))
        unknown = self.estimate("factor_forma_ala", self.form_inputs())
        self.assertTrue(any("divergencia" in warning for warning in unknown["advertencias"]))
        self.assertFalse(any("límite no se ha determinado" in warning for warning in permitted["advertencias"]))

    def check_fit(self, name, inputs, points, method, aircraft_class="jet_transport"):
        result = self.estimate(name, inputs, aircraft_class)
        a, b, r2, predict, maximum, rmse = fit_oracle(points, method)
        self.assertAlmostEqual(result["ajuste"]["a"], a, places=12)
        self.assertAlmostEqual(result["ajuste"]["b"], b, places=12)
        self.assertAlmostEqual(result["ajuste"]["r2"], r2, places=12)
        self.assertAlmostEqual(result["residuo_maximo_lecturas"], maximum, places=12)
        self.assertAlmostEqual(result["rmse_lecturas"], rmse, places=12)
        self.assertEqual(result["ajuste"]["n"], len(points))
        self.assertEqual(result["ajuste"]["tipo"], method)
        self.assertEqual(result["metodo"], "ajuste_propio_a_grafica")
        self.assertIn("no precisión del avión", result["nota_ajuste"])
        return result, predict

    def test_espesor_subsonico_ajuste_independiente_y_punto_m075(self):
        result, predict = self.check_fit("espesor_grafica", dict(mach_max=.75), THICKNESS_SUB, "lineal")
        self.assertAlmostEqual(result["valor"], predict(.75), places=13)
        self.assertAlmostEqual(result["valor"], .1406637781629116, places=13)
        self.assertLess(abs(result["valor"]-.141), result["incertidumbre_lectura_y"])
        self.assertFalse(any("residuo máximo" in w for w in result["advertencias"]))

    def test_espesor_supersonico_rama_separada_y_ajuste_pobre_visible(self):
        result, predict = self.check_fit("espesor_grafica", dict(mach_max=1.), THICKNESS_SUP,
                                         "lineal", "supersonic_conventional")
        self.assertAlmostEqual(result["valor"], predict(1.), places=13)
        self.assertAlmostEqual(result["valor"], .04760714285714286, places=13)
        self.assertGreater(abs(result["valor"]-.055), result["incertidumbre_lectura_y"])
        self.assertLess(result["ajuste"]["r2"], .70)
        self.assertTrue(any("residuo máximo" in w for w in result["advertencias"]))
        self.assertEqual(result["ajuste"]["rango_x"], [1., 4.])
        self.assertLess(result["valor"], self.estimate("espesor_grafica", dict(mach_max=.95))["valor"])

    def test_taper_exponencial_logr2_no_oculta_residuo_en_unidades_fisicas(self):
        result, predict = self.check_fit("taper_grafica", dict(sweep_deg=0.), TAPER, "exponencial")
        self.assertAlmostEqual(result["valor"], predict(0.), places=13)
        self.assertAlmostEqual(result["valor"], .47739026320269806, places=13)
        self.assertGreater(result["ajuste"]["r2"], .997)
        self.assertGreater(result["residuo_maximo_lecturas"], .02)
        self.assertTrue(any("residuo máximo" in w for w in result["advertencias"]))
        narrow = self.estimate("taper_grafica", dict(sweep_deg=40.))
        self.assertTrue(any("SIN torsión" in w for w in narrow["advertencias"]))

    def test_clmax_coseno_lectura_y_dominio_ar(self):
        result, predict = self.check_fit("clmax_grafica", dict(sweep_deg=30., ar=6.), CLMAX_DOUBLE, "coseno")
        self.assertAlmostEqual(result["valor"], predict(30.), places=13)
        self.assertLess(abs(result["valor"]-2.59), .03)
        self.assertLess(result["residuo_maximo_lecturas"], .03)
        self.assertFalse(any("residuo máximo" in w for w in result["advertencias"]))
        for ar in (4., 8.):
            self.assertEqual(self.estimate("clmax_grafica", dict(sweep_deg=30., ar=ar))["valor"], result["valor"])
        for ar in (3.99, 8.445):
            with self.subTest(ar=ar), self.assertRaises(ValueError):
                self.estimate("clmax_grafica", dict(sweep_deg=30., ar=ar))
        extra = self.estimate("clmax_grafica", dict(sweep_deg=30., ar=8.445, permitir_fuera_dominio=True))
        self.assertTrue(any("Extrapolación de AR" in w for w in extra["advertencias"]))

    def test_graficas_no_extrapolan_silenciosamente_y_nan_invalido(self):
        queries = [("espesor_grafica", dict(mach_max=.97)),
                   ("espesor_grafica", dict(mach_max=1.)),
                   ("taper_grafica", dict(sweep_deg=61.)),
                   ("clmax_grafica", dict(sweep_deg=-.1, ar=6.)),
                   ("clmax_grafica", dict(sweep_deg=float("nan"), ar=6.))]
        for name, inputs in queries:
            with self.subTest(name=name, inputs=inputs), self.assertRaises(ValueError):
                self.estimate(name, inputs)
        extra = self.estimate("espesor_grafica", dict(mach_max=.97, permitir_fuera_dominio=True))
        self.assertTrue(any("Extrapolación de puntos" in w for w in extra["advertencias"]))
        # La edición 7 no adquiere estas gráficas por existir en la edición 6.
        with self.assertRaises(ValueError):
            estimar("espesor_grafica", dict(mach_max=.85), "edicion_7", "jet_transport", self.catalog)

    def test_csv_limpio_modificado_propaga_coeficiente_y_proveniencia(self):
        source = ROOT/"datos/raymer/edicion_6/clmax_clean.csv"
        original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        baseline = self.estimate("clmax_dispositivos", self.high_lift_inputs())
        with tempfile.TemporaryDirectory(prefix="raymer_qa_") as directory:
            copied_root = Path(directory)
            shutil.copytree(ROOT/"datos/raymer", copied_root/"datos/raymer")
            copied_csv = copied_root/"datos/raymer/edicion_6/clmax_clean.csv"
            with copied_csv.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, delimiter=";")
                fields, rows = reader.fieldnames, list(reader)
            rows[0]["coefficient"] = "0.8"
            with copied_csv.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fields, delimiter=";")
                writer.writeheader()
                writer.writerows(rows)
            changed_catalog = cargar_catalogo(copied_root)
            changed = self.estimate("clmax_dispositivos", self.high_lift_inputs(), catalog=changed_catalog)
            self.assertAlmostEqual(changed["valor"], baseline["valor"]*.8/.9, places=12)
            self.assertTrue(any("Tabla modificada" in w for w in changed["advertencias"]))
            self.assertTrue(any("Tabla modificada" in w for w in changed["dependencia_limpio"]["advertencias"]))
            self.assertEqual(float(changed["dependencia_limpio"]["fila_coeficientes"]["coefficient"]), .8)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original_hash)
        self.assertEqual(self.estimate("clmax_dispositivos", self.high_lift_inputs())["valor"], baseline["valor"])

    def test_coeficientes_editables_ff_e_incremento_no_hardcodeados(self):
        edited = deepcopy(self.catalog)
        specs = edited["ediciones"]["edicion_6"]["correlaciones"]
        ff_rows = edited["_filas"][specs["factor_forma_ala"]["archivo_csv"]]
        ff_row = next(row for row in ff_rows if row["aircraft_class"] == "wing_tail_pylon")
        ff_row["coefficient_thickness"] = "0.72"
        ff_result = self.estimate("factor_forma_ala", self.form_inputs(sweep_max_thickness_deg=30.), catalog=edited)
        self.assertAlmostEqual(ff_result["valor"],
                               (1+.72/.5*.12+100*.12**4)*1.34*.85**.18*cos_deg(30.)**.28, places=13)
        rows = edited["_filas"][specs["clmax_dispositivos"]["archivo_csv"]]
        next(row for row in rows if row["device"] == "double_slotted")["increment_coefficient"] = "1.8"
        lift = self.estimate("clmax_dispositivos", self.high_lift_inputs(), catalog=edited)
        self.assertAlmostEqual(lift["incremento_flap"], .9*1.8*1.2*.65*cos_deg(30.), places=13)
        self.assertAlmostEqual(self.estimate("clmax_dispositivos", self.high_lift_inputs())["incremento_flap"],
                               .9*1.6*1.2*.65*cos_deg(30.), places=13)


if __name__ == "__main__":
    unittest.main()
