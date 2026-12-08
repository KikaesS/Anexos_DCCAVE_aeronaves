"""Balances y rechazo de misiones receptoras imposibles, con tasa finita."""
from copy import deepcopy
from pathlib import Path
import unittest
import tempfile
from motor_calculo.solver import cargar
from ecuaciones.mision import calcular_mision_4
from ecuaciones.trayectoria import integrar_trayectoria
from ecuaciones.reabastecimiento import plan_contacto
from ecuaciones.propulsion import MapaMotor
from validacion.analizar_reabastecimiento import analizar_resultado, guardar

ROOT = Path(__file__).resolve().parents[1]


class MapaConstante:
    def evaluar(self, h, mach):
        return 1.0, 0.5


def tramo(name, fraction):
    return {"nombre": name, "tipo": "crucero", "grupo": "mision", "valor": fraction,
            "altitud_m": 6000, "mach": 0.6}


def contacto(name="Contacto", success=1, rate=10, duration=600):
    return {"nombre": name, "tipo": "reabastecimiento", "grupo": "mision",
            "altitud_m": 6000, "mach": 0.6, "duracion_s": duration,
            "tasa_transferencia_kg_s": rate, "eficiencia_transferencia": 0.95,
            "reserva_min_precontacto_kg": 500, "contacto_exitoso": success}


class MisionReceptor(unittest.TestCase):
    def setUp(self):
        self.cfg = cargar(ROOT)[0]
        # Pruebas de conservación aisladas del buildup/solver geométrico.
        self.cfg["aerodinamica"]["metodo"] = "prescrito"
        self.cfg["mision"].update(alcance_nmi=1500, contingencia_fraccion_trip=0.03,
                                reserva_final_kg=1000, taxi_previo_kg=200,
                                paso_integracion_s=60)
        self.kw = dict(masa_seca_kg=100000, capacidad_combustible_kg=80000,
                       masa_max_vuelo_kg=190000)
        self.map = MapaConstante()

    def run_mission(self, segments, **kwargs):
        options = dict(self.kw)
        options.update(kwargs)
        return calcular_mision_4(150000, 6000, self.cfg, segments, self.map, **options)

    def assert_balance(self, result):
        self.assertAlmostEqual(result["combustible_inicial_kg"]+result["combustible_recibido_kg"],
                               result["combustible_consumido_kg"]+result["combustible_final_kg"], places=6)
        self.assertAlmostEqual(result["masa_despegue_requerida_kg"],
                               100000+result["combustible_inicial_kg"], places=6)
        self.assertGreaterEqual(result["combustible_final_kg"]+0.05,
                                result["reserva_final_exigida_kg"])

    def test_sin_transferencia_y_cero_tasa(self):
        base = self.run_mission([tramo("Cruise", 1)])
        self.assert_balance(base)
        zero = self.run_mission([tramo("A", 0.5), contacto(rate=0), tramo("B", 0.5)])
        self.assert_balance(zero)
        self.assertEqual(zero["combustible_recibido_kg"], 0)
        self.assertGreater(zero["combustible_consumido_kg"], base["combustible_consumido_kg"])

    def test_un_contacto_no_es_masa_gratis(self):
        segments = [tramo("A", 0.4), contacto(), tramo("B", 0.6)]
        r = self.run_mission(segments)
        self.assert_balance(r)
        event = r["eventos_reabastecimiento"][0]
        self.assertEqual(event["bruto_kg"], 6000)
        self.assertEqual(event["neto_kg"], 5700)
        self.assertGreater(event["consumido_contacto_kg"], 0)
        self.assertAlmostEqual(event["combustible_despues_kg"],
            event["combustible_antes_kg"]+event["neto_kg"]-event["consumido_contacto_kg"], places=6)
        nominal = self.run_mission([tramo("A", 0.4), contacto(rate=0), tramo("B", 0.6)])
        self.assertLess(r["combustible_inicial_kg"], nominal["combustible_inicial_kg"])

    def test_varios_contactos_cronologicos(self):
        r = self.run_mission([tramo("A", .3), contacto("Uno"), tramo("B", .3),
                              contacto("Dos"), tramo("C", .4)])
        self.assert_balance(r)
        self.assertEqual(len(r["eventos_reabastecimiento"]), 2)
        self.assertLess(r["eventos_reabastecimiento"][0]["tiempo_inicio_s"],
                        r["eventos_reabastecimiento"][1]["tiempo_inicio_s"])

    def test_crucero_no_declara_alcance_con_mach_variable(self):
        s=tramo('Crucero variable',1.)
        s['mach_fin']=.5
        with self.assertRaisesRegex(ValueError,'constantes'):
            self.run_mission([s])

    def test_mas_de_dos_contactos(self):
        s=[tramo('A',.25),contacto('Uno',rate=3),tramo('B',.25),contacto('Dos',rate=3),
           tramo('C',.25),contacto('Tres',rate=3),tramo('D',.25)]
        r=self.run_mission(s)
        self.assert_balance(r)
        self.assertEqual(len(r['eventos_reabastecimiento']),3)

    def test_fallo_con_misma_carga_no_rescata_mision(self):
        nominal = [tramo("A", .3), contacto(), tramo("B", .7)]
        r = self.run_mission(nominal)
        failed = deepcopy(nominal)
        failed[1]["contacto_exitoso"] = 0
        with self.assertRaisesRegex(ValueError, "Misión inviable"):
            self.run_mission(failed, combustible_inicial_kg=r["combustible_inicial_kg"])
        recovered = self.run_mission(failed)
        self.assertEqual(recovered["combustible_recibido_kg"], 0)
        self.assertFalse(recovered["eventos_reabastecimiento"][0]["contacto_exitoso"])
        self.assertGreater(recovered["combustible_inicial_kg"], r["combustible_inicial_kg"])

    def test_sobrecapacidad_en_contacto_rechazada(self):
        with self.assertRaisesRegex(ValueError, "capacidad"):
            self.run_mission([tramo("A", .1), contacto(rate=100, duration=600), tramo("B", .9)],
                             capacidad_combustible_kg=30000)

    def test_masa_maxima_durante_contacto_rechazada(self):
        with self.assertRaisesRegex(ValueError, "masa máxima"):
            self.run_mission([tramo("A", .1), contacto(rate=100, duration=600), tramo("B", .9)],
                             masa_max_vuelo_kg=140000)

    def test_reserva_antes_contacto_y_rampa(self):
        s = [tramo("A", .5), contacto(), tramo("B", .5)]
        s[1]["reserva_min_precontacto_kg"] = 10000
        r = self.run_mission(s)
        self.assertGreaterEqual(r["eventos_reabastecimiento"][0]["combustible_antes_kg"]+0.05, 10000)
        self.assertAlmostEqual(r["combustible_rampa_kg"]-r["combustible_inicial_kg"], 200)
        with self.assertRaisesRegex(ValueError, "Disparo inviable"):
            self.run_mission(s, capacidad_combustible_kg=5000)

    def test_objetivo_contacto_corta_transferencia_no_consumo(self):
        c = contacto()
        c["combustible_objetivo_bruto_kg"] = 3000
        p = plan_contacto(c, self.cfg)
        self.assertEqual(p["duracion_transferencia_s"], 300)
        self.assertEqual(p["duracion_s"], 600)
        self.assertEqual(p["neto_kg"], 2850)

    def test_limites_diferidos_solo_para_cierre_interno(self):
        segments = [tramo("A", .5), contacto(), tramo("B", .5)]
        r = self.run_mission(segments, capacidad_combustible_kg=None,
                             masa_max_vuelo_kg=None, comprobar_limites=False)
        self.assert_balance(r)
        self.assertFalse(r["limites_mision_verificados"])
        self.assertIsNone(r["factible_comprobaciones_mision"])
        self.assertTrue(any("Límites diferidos" in x for x in r["advertencias_mision"]))
        with self.assertRaisesRegex(ValueError, "capacidad y masa máxima"):
            self.run_mission(segments, capacidad_combustible_kg=None, masa_max_vuelo_kg=None)

    def test_transicion_de_altitud_no_puede_teletransportarse(self):
        segments = [tramo("A", .5), tramo("B", .5)]
        segments[1]["altitud_m"] = 11000
        with self.assertRaisesRegex(ValueError, "discontinuidad"):
            self.run_mission(segments)

    def test_mapa_rechaza_nan_y_consulta_no_finita(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"map.csv"
            p.write_text("altitud_m;mach;alpha;tsfc_h_inv\n0;0;1;nan\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "finitos"):
                MapaMotor(p)
        actual = MapaMotor(ROOT/"datos/mapa_motor.csv")
        with self.assertRaisesRegex(ValueError, "finita"):
            actual.evaluar(float("nan"), .6)

    def test_auditoria_registra_fallos_con_carga_nominal(self):
        segments = [tramo("A", .3), contacto("Uno"), tramo("B", .3),
                    contacto("Dos"), tramo("C", .4)]
        nominal = self.run_mission(segments)
        fixture = {"mtow_kg": 150000, "punto_diseno": {"ws_n_m2": 6000, "tw": .8},
                   "mision": nominal, "pesos": {"oew_vvip_kg": 100000, "payload_kg": 0},
                   "geometria": {"combustible": {"capacidad_kg": 80000}}}
        self.cfg.setdefault("reabastecimiento", {})["masa_max_vuelo_kg"] = 190000
        audit = analizar_resultado(fixture, self.cfg, segments, self.map)
        self.assertTrue(audit["nominal_repetido_cumple"])
        failure = next(x for x in audit["casos"] if x["caso"] == "fallo_todos_contactos")
        self.assertTrue(failure["combustible_inicial_fijo"])
        self.assertEqual(failure["combustible_inicial_kg"], nominal["combustible_inicial_kg"])
        self.assertIsNotNone(failure["error"])
        self.assertEqual(failure["estado"], "inviable o no evaluable")
        comparable = [r for r in audit["casos"] if r["caso"].startswith("comparacion_")]
        self.assertEqual(len(comparable), 3)
        self.assertTrue(all(not row["combustible_inicial_fijo"] for row in comparable))
        times = [r["duracion_total_s"] for r in comparable if r["duracion_total_s"] is not None]
        self.assertTrue(all(abs(t-times[0]) < 1e-5 for t in times))
        with tempfile.TemporaryDirectory() as td:
            guardar(audit, td)
            self.assertTrue((Path(td)/"analisis_reabastecimiento.json").is_file())
            self.assertTrue((Path(td)/"analisis_reabastecimiento.csv").is_file())

    def test_energia_ascenso_descenso_y_trayectoria_imposible(self):
        cfg = deepcopy(self.cfg)
        flat, _ = integrar_trayectoria(150000, 250, 6000, 6000, .6, .6, 600, cfg, self.map)
        climb, details = integrar_trayectoria(150000, 250, 6000, 9000, .6, .6, 600, cfg, self.map)
        self.assertLess(climb, flat)
        self.assertTrue(all(x["dh_dt_m_s"] == 5 for x in details["estados"]))
        self.assertTrue(all(x["empuje_requerido_n"] > 0 for x in details["estados"]))
        with self.assertRaisesRegex(ValueError, "Trayectoria imposible"):
            integrar_trayectoria(150000, 250, 0, 10000, .4, .4, 1, cfg, self.map)


if __name__ == "__main__":
    unittest.main()
