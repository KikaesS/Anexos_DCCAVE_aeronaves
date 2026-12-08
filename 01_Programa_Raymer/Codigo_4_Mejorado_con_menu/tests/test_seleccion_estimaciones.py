"""QA del acoplamiento: selectores, polar efectiva, pesos y ambigüedades.

Los JSON temporales ejercitan preparar_configuracion sin tocar entradas
originales. Se usan la geometría y condiciones fijas del ensayo 747.
"""
from copy import deepcopy
import json
import math
from pathlib import Path
import shutil
import tempfile
import unittest

from ecuaciones.raymer import (preparar_configuracion, resolver_parametro,
                               cargar_catalogo, estimar)
from ecuaciones.aerodinamica import parametros_estado, buildup, carga_empuje
from ecuaciones.atmosfera import G, isa
from ecuaciones.propulsion import MapaMotor
from ecuaciones.trayectoria import integrar_trayectoria
from ecuaciones.actuaciones import Restricciones, aterrizaje
from ecuaciones.campo import campo_compensado
from ecuaciones import pesos
from motor_calculo.informe4 import publico
from validacion.analizar_reabastecimiento import cargar_contexto

ROOT = Path(__file__).resolve().parents[1]


class SeleccionEstimaciones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = ROOT/"validacion/reproduccion_747"
        cls.base = json.loads((directory/"config_747.json").read_text(encoding="utf-8-sig"))
        cls.geometry = json.loads((directory/"geometria_747.json").read_text(encoding="utf-8-sig"))
        cls.model = json.loads((ROOT/"datos/modelo_componentes.json").read_text(encoding="utf-8-sig"))
        cls.catalog = cargar_catalogo(ROOT)
        cls.tables = json.loads((ROOT/"datos/tablas.json").read_text(encoding="utf-8-sig"))
        cls.motor = MapaMotor(ROOT/"datos/mapa_motor.csv")

    def cfg(self):
        cfg = deepcopy(self.base)
        cfg.pop("estimaciones", None)
        for key in ("_opciones_estimacion", "_entradas_manuales", "_raymer_catalogo"):
            cfg.pop(key, None)
        cfg["_geometria_actual"] = deepcopy(self.geometry)
        cfg["_modelo_componentes"] = deepcopy(self.model)
        return cfg

    def preparar(self, cfg, params, **extra):
        opts = {"activo": True, "edicion": "edicion_6", "clase": "jet_transport",
                "entradas": {"mach_max": .92}, "parametros": params, **extra}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"opciones.json"
            path.write_text(json.dumps(opts), encoding="utf-8")
            cfg["estimaciones"] = {"archivo": str(path)}
            preparar_configuracion(cfg, ROOT)
        return cfg

    def test_modelo_actual_preserva_polar_pesos_y_pistas_baseline(self):
        original = self.cfg()
        before = parametros_estado(original, 0., .25)
        mass_before = pesos.masas(447695., original, None, self.geometry, self.model)
        cfg = self.preparar(self.cfg(), {key: {"modo": "modelo_actual"} for key in (
            "aerodinamica.ar", "aerodinamica.e", "aerodinamica.cd0", "masas.fraccion_vacio")})
        after = parametros_estado(cfg, 0., .25)
        for key in ("cd0", "cd0_to", "cd0_landing", "clmax_clean", "clmax_to", "clmax_landing", "k"):
            self.assertEqual(before[key], after[key])
        mass_after = pesos.masas(447695., cfg, None, self.geometry, self.model)
        self.assertEqual(mass_before["oew_vvip_kg"], mass_after["oew_vvip_kg"])
        cfg["aerodinamica"].update({k: after[k] for k in ("cd0", "cd0_to", "cd0_landing", "clmax_to", "clmax_landing")})
        ws = 447695.*G/554.
        tw = 4*299800.*.97/(447695.*G)
        field = campo_compensado(ws, tw, cfg, self.motor, 320)
        landing = aterrizaje(ws, 312071./447695., cfg, 320)
        # Este ensayo comprueba que Actual no activa Raymer. Las fórmulas
        # físicas de campo tienen oráculos propios y pueden corregirse sin
        # convertir la cifra del programa anterior en una referencia real.
        original["aerodinamica"].update({k: before[k] for k in ("cd0", "cd0_to", "cd0_landing", "clmax_to", "clmax_landing")})
        field_before=campo_compensado(ws,tw,original,self.motor,320)
        landing_before=aterrizaje(ws,312071./447695.,original,320)
        self.assertAlmostEqual(field["total_m"],field_before["total_m"],places=10)
        self.assertAlmostEqual(landing["total_m"],landing_before["total_m"],places=10)

    def test_cd0_manual_fijo_aunque_iteracion_sobrescriba_aero(self):
        cfg = self.cfg()
        cfg["aerodinamica"]["cd0"] = .02137
        cfg["reabastecimiento"]["delta_cd0_receptor"] = .0012
        self.preparar(cfg, {"aerodinamica.cd0": {"modo": "manual"}})
        self.assertEqual(cfg["_entradas_manuales"]["aerodinamica.cd0"], .02137)
        for _ in range(4):
            state = parametros_estado(cfg, 11000., .85)
            self.assertAlmostEqual(state["cd0"], .02137+.0012, places=13)
            cfg["aerodinamica"]["cd0"] = state["cd0"]  # Igual que el cierre integrado.
        self.assertEqual(cfg["_entradas_manuales"]["aerodinamica.cd0"], .02137)

    def test_cd0_historico_reemplaza_buildup_y_receptor_una_vez(self):
        cfg = self.cfg()
        cfg["reabastecimiento"]["delta_cd0_receptor"] = .0007
        self.preparar(cfg, {
            "aerodinamica.cfe": {"modo": "historico", "correlacion": "cf_equivalente", "clase": "civil_transport"},
            "aerodinamica.swet_s": {"modo": "manual", "valor": 6.1},
            "aerodinamica.cd0": {"modo": "historico", "correlacion": "cd0"}})
        raw = buildup(deepcopy(self.geometry), cfg, 11000., .85)
        state = parametros_estado(cfg, 11000., .85)
        selected = .0026*6.1
        self.assertAlmostEqual(state["cd0"], selected+.0007, places=13)
        self.assertNotAlmostEqual(state["cd0"], raw["cd0"]+selected+.0007, places=6)
        self.assertAlmostEqual(state["cd0_to"], selected+.0007+raw["cd0_to"]-raw["cd0"], places=13)
        cfg["aerodinamica"]["cd0"] = state["cd0"]
        self.assertAlmostEqual(parametros_estado(cfg, 11000., .85)["cd0"], state["cd0"], places=13)

    def test_ar_manual_frente_a_rango_historico_explicito(self):
        manual = self.preparar(self.cfg(), {"aerodinamica.ar": {"modo": "manual", "valor": 9.4}})
        historical = self.preparar(self.cfg(), {"aerodinamica.ar": {
            "modo": "historico", "correlacion": "ar", "posicion_rango": .5}})
        self.assertEqual(manual["aerodinamica"]["ar"], 9.4)
        self.assertEqual(historical["aerodinamica"]["ar"], 8.75)
        self.assertEqual(historical["estimaciones_resueltas"]["aerodinamica.ar"]["rango_recomendado"], [7.5, 10.])
        self.assertEqual(historical["_entradas_manuales"]["aerodinamica.ar"], self.base["aerodinamica"]["ar"])

    def test_oswald_llega_a_k_en_mision_y_matching(self):
        cfg = self.preparar(self.cfg(), {"aerodinamica.e": {
            "modo": "historico", "correlacion": "oswald", "clase": "normal_swept_wing"}})
        expected_e = cfg["estimaciones_resueltas"]["aerodinamica.e"]["valor"]
        self.assertEqual(cfg["aerodinamica"]["e"], expected_e)
        expected_k = 1/(math.pi*cfg["aerodinamica"]["ar"]*expected_e)
        _, trajectory = integrar_trayectoria(400000., 554., 11000., 11000., .85, .85,
            120., cfg, self.motor, masa_referencia_kg=447695.)
        self.assertTrue(all(abs(st["k"]-expected_k) < 1e-13 for st in trajectory["estados"]))
        cfg["aerodinamica"]["cd0"] = parametros_estado(cfg, 11000., .85)["cd0"]
        mission = {"masa_destino_kg": .75*447695., "segmentos": [{"beta_fin": .997}],
                   "estados_nivelados": [{"h": 11000., "mach": .85, "beta": .9}]}
        diagram = Restricciones(cfg, self.motor, self.tables).curvas(447695., mission, [7000.])
        atm = isa(11000.)
        q = .5*atm["rho_kg_m3"]*(.85*atm["a_m_s"])**2
        # Un estado de crucero sin rating declarado usa máximo continuo,
        # no el rating de despegue que asumía el oráculo del código4.
        alpha = self.motor.evaluar(11000., .85)[0]*cfg['propulsion'].get('factor_max_continuo',1.)
        expected = carga_empuje(7000., q, cfg["aerodinamica"]["cd0"], expected_k, .9, alpha)
        self.assertAlmostEqual(diagram["curvas_tw"]["crucero_y_reservas"][0], expected, places=12)

    def test_we_global_historico_o_manual_no_duplica_crew(self):
        for key, choice, empty_expected in (
                ("masas.fraccion_vacio", {"modo": "historico", "correlacion": "fraccion_vacio_basica"},
                 .97*400000.**-.06*400000.),
                ("masas.vacio_sin_crew_kg", {"modo": "manual", "valor": 180000.}, 180000.),
                ("masas.fraccion_vacio", {"modo": "manual", "valor": .45}, 180000.)):
            with self.subTest(key=key, mode=choice["modo"]):
                cfg = self.cfg()
                cfg["masas"].update(crew_incluido_oew_referencia_kg=10000., tripulantes=12,
                    masa_por_tripulante_kg=100., interior_vvip_adicional_kg=0.,
                    sistemas_adicionales_kg=0., redundancia_adicional_kg=0.)
                self.preparar(cfg, {key: choice})
                result = pesos.masas(400000., cfg, None, self.geometry, self.model)
                self.assertAlmostEqual(result["vacio_sin_crew_kg"], empty_expected, places=7)
                self.assertAlmostEqual(result["oew_vvip_kg"], empty_expected+1200., places=7)
                self.assertEqual(result["crew_referencia_deducido_kg"], 0.)

    def test_ar_edicion7_ausente_no_se_rellena_desde6(self):
        with self.assertRaisesRegex(ValueError, "no está documentado"):
            self.preparar(self.cfg(), {"aerodinamica.ar": {"modo": "historico", "correlacion": "ar"}}, edicion="edicion_7")

    def test_global_fraccion_y_we_manual_simultaneos_rechazados(self):
        with self.assertRaisesRegex(ValueError, "Conflicto"):
            self.preparar(self.cfg(), {
                "masas.fraccion_vacio": {"modo": "historico", "correlacion": "fraccion_vacio_basica"},
                "masas.vacio_sin_crew_kg": {"modo": "manual", "valor": 180000.}})

    def test_componentes_raymer_y_we_global_ambiguos_rechazados(self):
        with self.assertRaisesRegex(ValueError, "Conflicto"):
            self.preparar(self.cfg(), {
                "masas.fraccion_vacio": {"modo": "historico", "correlacion": "fraccion_vacio_basica"}},
                componentes={"ala": {"modo": "historico", "edicion": "edicion_6", "entradas": {}}})

    def test_mezcla_ediciones_requiere_autorizacion_explicita(self):
        with self.assertRaisesRegex(ValueError, "Mezcla de ediciones"):
            self.preparar(self.cfg(), {"masas.fraccion_vacio": {
                "modo": "historico", "correlacion": "fraccion_vacio_basica", "edicion": "edicion_7"}})

    def test_mezcla_ediciones_explicita_respeta_fuente_seleccionada(self):
        cfg = self.preparar(self.cfg(), {"masas.fraccion_vacio": {
            "modo": "historico", "correlacion": "fraccion_vacio_basica", "edicion": "edicion_7"}},
            permitir_mezcla_ediciones=True)
        result = pesos.masas(400000., cfg, None, self.geometry, self.model)
        self.assertEqual(result["estimacion_vacio"]["edicion"], "edicion_7")
        self.assertAlmostEqual(result["vacio_sin_crew_kg"], 1.202*400000.**-.072*400000., places=7)

    def test_auxiliares_sin_metodo_dependiente_se_rechazan(self):
        for path, value in (("aerodinamica.cfe", .006),
                            ("aerodinamica.swet_s", 12.),
                            ("aerodinamica.k_ld", 30.)):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "requiere"):
                self.preparar(self.cfg(), {path: {"modo": "manual", "valor": value}})
        # L/D manual ya fija el valor: los auxiliares no deben presentarse
        # como efectivos cuando la ecuación que los consume queda anulada.
        for path, value in (("aerodinamica.swet_s", 12.), ("aerodinamica.k_ld", 30.)):
            with self.subTest(path=path, ld="manual"), self.assertRaisesRegex(ValueError, "requiere"):
                self.preparar(self.cfg(), {
                    path: {"modo": "manual", "valor": value},
                    "aerodinamica.ld_max": {"modo": "manual", "valor": 20.},
                    "aerodinamica.cd0": {"modo": "historico", "correlacion": "cd0_desde_ldmax"}})

    def test_kl_d_seleccionado_manual_o_historico_alimenta_ld_y_cd0(self):
        for selection in ({"modo": "manual", "valor": 30.},
                          {"modo": "historico", "correlacion": "k_ld", "clase": "military_jet"}):
            with self.subTest(selection=selection):
                cfg = self.preparar(self.cfg(), {
                    "aerodinamica.k_ld": selection,
                    "aerodinamica.swet_s": {"modo": "manual", "valor": 6.1},
                    "aerodinamica.ld_max": {"modo": "historico", "correlacion": "ld_maximo"},
                    "aerodinamica.cd0": {"modo": "historico", "correlacion": "cd0_desde_ldmax"}})
                # K=14 de la clase seleccionada difiere del K=15.5 de la
                # clase global usada por LD; debe prevalecer el selector.
                kld = 14. if selection["modo"] == "historico" else 30.
                result = parametros_estado(cfg, 11000., .85)
                expected_ld = kld*math.sqrt(cfg["aerodinamica"]["ar"]/6.1)
                self.assertAlmostEqual(result["estimaciones_aplicadas"]["aerodinamica.ld_max"]["valor"], expected_ld, places=12)
                expected_cd0 = math.pi*cfg["aerodinamica"]["ar"]*cfg["aerodinamica"]["e"]/(4*expected_ld**2)
                self.assertAlmostEqual(result["cd0"], expected_cd0+cfg["reabastecimiento"].get("delta_cd0_receptor", 0.), places=13)

    def test_taper_historico_usa_flecha_manual_aplicada_antes(self):
        cfg = self.preparar(self.cfg(), {
            "geometria.flecha_cuarto_cuerda_deg": {"modo": "manual", "valor": 20.},
            "geometria.taper": {"modo": "historico", "correlacion": "taper_grafica"}})
        self.assertEqual(cfg["geometria"]["flecha_cuarto_cuerda_deg"], 20.)
        # OLS exponencial independiente a la gráfica, fijado en QA adicional.
        self.assertAlmostEqual(cfg["geometria"]["taper"], .21393255548778198, places=13)

    def test_tsfc_referencia_por_selector_prevalece_sobre_global(self):
        cfg = self.preparar(self.cfg(), {
            "propulsion.tsfc_crucero_h_inv": {
                "modo": "manual", "valor": .6,
                "entradas": {"altitud_referencia_motor_m": 9000.}}},
            entradas={"mach_max": .92, "altitud_referencia_motor_m": 11000.})
        mach = cfg["mision"]["mach_crucero"]
        scaled = MapaMotor(ROOT/"datos/mapa_motor.csv", cfg["propulsion"]["factor_tsfc"])
        self.assertAlmostEqual(scaled.evaluar(9000., mach)[1], .6, places=13)
        self.assertNotAlmostEqual(scaled.evaluar(11000., mach)[1], .6, places=6)
        trace = cfg["estimaciones_resueltas"]["propulsion.tsfc_crucero_h_inv"]
        self.assertEqual(trace["altitud_referencia_motor_m"], 9000.)
        self.assertEqual(trace["mach_referencia_motor"], mach)

    def crear_snapshot_externo(self, directory, materialized=True):
        """Fixture público; el JSON de origen se retira antes de restaurar."""
        base = Path(directory)
        opts = json.loads((ROOT/"datos/opciones_estimacion.json").read_text(encoding="utf-8-sig"))
        opts["parametros"]["aerodinamica.cd0"].update(modo="manual")
        opts["parametros"]["aerodinamica.cd0"].pop("valor", None)
        opts["parametros"]["aerodinamica.e"].update(modo="historico", correlacion="oswald")
        external = base/"opciones_fuera_del_codigo.json"
        external.write_text(json.dumps(opts), encoding="utf-8")
        cfg = publico(self.cfg())
        cfg["estimaciones"] = {"archivo": str(external)}
        cfg["entradas_manuales_estimaciones"] = {"aerodinamica.cd0": .023}
        cfg["reabastecimiento"]["delta_cd0_receptor"] = .0003
        cfg["aerodinamica"]["cd0"] = .0233  # Valor derivado en el cierre anterior.
        cfg["mision"]["archivo_segmentos"] = "datos/segmentos_mision.csv"
        out = base/"salida"
        snapshot = out/"entradas_utilizadas"
        (snapshot/"datos").mkdir(parents=True)
        shutil.copytree(ROOT/"datos/raymer", snapshot/"datos/raymer")
        shutil.copy2(ROOT/"datos/opciones_estimacion.json", snapshot/"datos/opciones_estimacion.json")
        for name in ("modelo_componentes.json", "mapa_motor.csv", "segmentos_mision.csv"):
            shutil.copy2(ROOT/"datos"/name, snapshot/name)
        if materialized:
            (snapshot/"datos/opciones_estimacion_aplicadas.json").write_text(json.dumps(opts), encoding="utf-8")
        result_path = out/"resultados.json"
        result_path.write_text(json.dumps({"configuracion_cerrada": cfg,
                                          "opciones_estimacion_aplicadas": opts}), encoding="utf-8")
        external.unlink()
        return result_path, opts, snapshot

    def test_snapshot_materializado_restaura_sin_archivo_externo_y_sin_deriva(self):
        with tempfile.TemporaryDirectory() as td:
            path, expected_options, snapshot = self.crear_snapshot_externo(td)
            _, cfg, _, _, sources = cargar_contexto(path)
            self.assertEqual(cfg["_opciones_estimacion"], expected_options)
            self.assertEqual(cfg["_entradas_manuales"]["aerodinamica.cd0"], .023)
            self.assertEqual(cfg["estimaciones"]["archivo"], "datos/opciones_estimacion_aplicadas.json")
            self.assertTrue(Path(cfg["_raymer_catalogo"]["_raiz"]).is_relative_to(snapshot))
            self.assertTrue(Path(sources["segmentos"]).is_relative_to(snapshot))
            self.assertTrue(Path(sources["mapa_motor"]).is_relative_to(snapshot))
            polar = parametros_estado(cfg, 11000., .85, self.geometry)
            self.assertAlmostEqual(polar["cd0"], .0233, places=13)
            self.assertEqual(polar["estimaciones_aplicadas"]["aerodinamica.cd0"]["metodo"], "manual")
            self.assertEqual(polar["estimaciones_aplicadas"]["aerodinamica.e"]["edicion"], "edicion_6")

    def test_snapshot_anterior_restaura_opciones_guardadas_sin_origen_externo(self):
        with tempfile.TemporaryDirectory() as td:
            path, expected_options, _ = self.crear_snapshot_externo(td, materialized=False)
            _, cfg, _, _, _ = cargar_contexto(path)
            self.assertEqual(cfg["_opciones_estimacion"], expected_options)
            self.assertAlmostEqual(parametros_estado(cfg, 11000., .85, self.geometry)["cd0"], .0233, places=13)

    def test_config_explicita_conserva_override_frente_a_opciones_del_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            path, archived_options, _ = self.crear_snapshot_externo(td)
            options = deepcopy(archived_options)
            options["parametros"]["aerodinamica.cd0"]["valor"] = .027
            options["parametros"]["aerodinamica.e"]["modo"] = "modelo_actual"
            override_options = Path(td)/"opciones_override.json"
            override_options.write_text(json.dumps(options), encoding="utf-8")
            config = json.loads(path.read_text(encoding="utf-8"))["configuracion_cerrada"]
            config["estimaciones"] = {"archivo": str(override_options)}
            config_path = Path(td)/"requisitos_override.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            _, cfg, _, _, sources = cargar_contexto(path, config_path)
            self.assertEqual(cfg["_opciones_estimacion"], options)
            self.assertEqual(sources["configuracion"], str(config_path.resolve()))
            self.assertAlmostEqual(parametros_estado(cfg, 11000., .85, self.geometry)["cd0"], .0273, places=13)


if __name__ == "__main__":
    unittest.main()
