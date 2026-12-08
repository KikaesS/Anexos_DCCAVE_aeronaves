"""Contrastes del menú con resultados reales del núcleo y referencias acotadas."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
import base64
import hashlib
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch

from menu_app.comparaciones import comparar, metricas, _configuracion, _reubicar_configuracion
from menu_app.proyectos import AlmacenProyectos, _dentro, _escribir_json
from ecuaciones.entradas_mejorado import cargar_entradas, guardar_entradas
from motor_calculo.solver import cargar, resolver

ROOT = Path(__file__).resolve().parents[1]


class GestorEnsayo:
    """Sólo acceso a una carpeta temporal; no lanza ni simula el solver."""
    def __init__(self, root, folder, values):
        self.root, self.storage = root, folder
        self.store = AlmacenProyectos(root, storage=folder / "proyectos")
        self.records = {}
        self.results = {}
        for name, (result, loaded, template) in values.items():
            job = folder / name
            (job / "entradas").mkdir(parents=True)
            project = self.store.nuevo(template)
            _escribir_json(job / "proyecto.json", project)
            guardar_entradas(loaded, job / "entradas/configuracion_combinada.json")
            self.records[name] = {"id": name, "nombre": name, "estado": "completado", "accion": "calcular"}
            self.results[name] = deepcopy(result)

    def obtener(self, key):
        return deepcopy(self.records[key])

    def obtener_resultado(self, key):
        return deepcopy(self.results[key])

    def archivo(self, key, relative):
        path = _dentro(self.storage / key / relative, self.storage / key)
        if not path.is_file():
            raise FileNotFoundError(path)
        return path


class ComparacionesMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {}
        for name, template in (("initial_calibrado", "zara_inicial"), ("historico_6", "historico_6")):
            path = ROOT / "datos/casos_zara" / (name + ".json")
            loaded = cargar_entradas(ROOT, base=path)
            cfg, tables, models, _, segments, zones, allocation = cargar(ROOT, path, configuracion=loaded)
            result = resolver(cfg, tables, models, segments, zones, allocation, ROOT)
            cls.cases[name] = (result, loaded, template)

    def setUp(self):
        sandbox = ROOT / "tmp_pruebas"
        sandbox.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=sandbox)
        self.addCleanup(self.temp.cleanup)
        self.gestor = GestorEnsayo(ROOT, Path(self.temp.name), self.cases)

    def test_normaliza_integrado_sin_confundir_combustible_o_empuje(self):
        value = metricas({"mtow_kg": 100000, "pesos": {"oew_vvip_kg": 50000},
            "punto_diseno": {"tw": .3},
            "mision": {"combustible_inicial_kg": 40000, "combustible_consumido_kg": 30000,
                        "combustible_final_kg": 10000, "combustible_recibido_kg": 0, "duracion_total_s": 7200},
            "geometria": {"ala": {"superficie_m2": 200, "envergadura_m": 40},
                "propulsion": {"empuje_motor_neto_n": 90000, "empuje_motor_sin_instalar_n": 100000}}})
        self.assertEqual(value["combustible_kg"], 40000)
        self.assertEqual(value["combustible_consumido_kg"], 30000)
        self.assertEqual(value["empuje_motor_n"], 100000)
        self.assertEqual(value["combustible_recibido_kg"], 0)
        self.assertEqual(value["duracion_total_h"], 2)
        self.assertNotIn("e", value)
        self.assertNotIn("mlw_kg", value)
        self.assertEqual(metricas({"m0_kg": float("nan"), "cd0_base_limpia": True}), {})

    def test_compara_dos_calculos_y_conserva_entradas(self):
        before = deepcopy(self.gestor.results)
        report = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado", "historico_6"]})
        row = next(item for item in report["filas"] if item["id"] == "mtow_kg")
        self.assertAlmostEqual(row["valores"]["initial_calibrado"], 369232.3930607538, delta=.001)
        expected = 100 * (self.cases["historico_6"][0]["m0_kg"] / self.cases["initial_calibrado"][0]["m0_kg"] - 1)
        self.assertAlmostEqual(row["diferencia_pct"]["historico_6"], expected)
        self.assertEqual(row["rol_referencia"], "primera_ejecucion")
        thrust = next(item for item in report["filas"] if item["id"] == "empuje_motor_n")
        self.assertIn("initial_calibrado", thrust["entradas_impuestas"])
        self.assertEqual(self.gestor.results, before)
        path = self.gestor.storage / report["html_url"].removeprefix("/archivos/")
        self.assertTrue(path.is_file())
        self.assertTrue(path.with_suffix(".csv").is_file())
        self.assertTrue(path.with_suffix(".json").is_file())
        self.assertTrue(any("etapas distintas" in note for note in report["avisos"]))
        another = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"]})
        self.assertNotEqual(another["html_url"], report["html_url"])
        self.assertTrue(path.is_file())

    def test_limite_real_no_se_presenta_como_exactitud(self):
        report = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"], "referencia": "b747_8i"})
        mass = next(row for row in report["filas"] if row["id"] == "mtow_kg")
        self.assertEqual(mass["rol_referencia"], "limite")
        self.assertIn("no error de predicción", mass["interpretacion"])
        # El área auxiliar no verificada del catálogo no se convierte en dato real.
        area = next(row for row in report["filas"] if row["id"] == "S_m2")
        self.assertIsNone(area["referencia"])
        self.assertIsNone(area["diferencia_pct"]["initial_calibrado"])

    def test_referencia_propia_valida_unidades_y_ceros(self):
        with self.assertRaisesRegex(ValueError, "Unidad"):
            comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"],
                "referencia": {"datos": {"S_m2": 10}, "unidades": {"S_m2": "ft²"}}})
        report = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"],
            "referencia": {"datos": {"S_m2": 0}, "roles": {"S_m2": "medido"}, "nombre": "<prueba>"}})
        self.assertIsNone(next(row for row in report["filas"] if row["id"] == "S_m2")["diferencia_pct"]["initial_calibrado"])
        with self.assertRaisesRegex(ValueError, "finitos"):
            comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"], "referencia": {"datos": {"mtow_kg": float("inf")}}})

    def test_csv_referencia_exige_magnitudes_y_unidades_explicitas(self):
        report = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"], "referencia": {
            "nombre": "Dato medido", "fuente": "Ensayo", "tabla": [{"magnitud": "b_m", "valor": "68,4", "unidad": "m"}]}})
        self.assertEqual(report["referencia"]["datos"]["b_m"], 68.4)
        with self.assertRaisesRegex(ValueError, "magnitud desconocida"):
            comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"], "referencia": {"tabla": [{"magnitud": "masa_libras", "valor": 100, "unidad": "lb"}]}})

    def test_rechaza_trabajos_en_curso_y_duplicados(self):
        self.gestor.records["initial_calibrado"]["estado"] = "en_curso"
        with self.assertRaisesRegex(ValueError, "completadas"):
            comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"]})
        with self.assertRaisesRegex(ValueError, "distintas"):
            comparar(ROOT, self.gestor, {"trabajos": ["historico_6", "historico_6"]})

    def test_excel_real_239_formulas_y_banco_armonizado(self):
        book = ROOT / "datos/referencia/A-C_Preliminary_Sizing.xlsx"
        before = hashlib.sha256(book.read_bytes()).hexdigest()
        report = comparar(ROOT, self.gestor, {"trabajos": ["historico_6"],
            "excel": "datos/referencia/A-C_Preliminary_Sizing.xlsx"})
        entry = report["excel"][0]
        self.assertNotIn("error", entry, entry.get("error"))
        check = entry["informe"]
        self.assertEqual(check["formulas_originales_verificadas"], 239)
        self.assertTrue(check["original_intacto"])
        self.assertTrue(check["equivalencia_cumple"])
        self.assertTrue(check["balance_excel_admisible"])
        for row in check["equivalencia_ecuaciones_comunes"]:
            self.assertLess(abs(row["diferencia_pct"]), .000001)
        self.assertEqual(hashlib.sha256(book.read_bytes()).hexdigest(), before)
        self.assertTrue((self.gestor.storage / entry["html_url"].removeprefix("/archivos/")).is_file())

    def test_excel_balance_no_fisico_no_fuerza_masa_negativa(self):
        report = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"],
            "excel": "datos/referencia/A-C_Preliminary_Sizing.xlsx"})
        check = report["excel"][0]["informe"]
        self.assertFalse(check["balance_excel_admisible"])
        self.assertIsNone(check["equivalencia_cumple"])
        self.assertLess(check["denominador_loftin"], 0)
        self.assertTrue(all(row["codigo"] is None for row in check["equivalencia_ecuaciones_comunes"]))
        self.assertTrue(any("no físico" in note for note in report["avisos"]))

    def test_excel_enlaces_html_portatiles_para_dos_calculos(self):
        ids = ["initial_calibrado", "historico_6"]
        report = comparar(ROOT, self.gestor, {"trabajos": ids,
            "excel": "datos/referencia/A-C_Preliminary_Sizing.xlsx"})
        html_path = self.gestor.storage / report["html_url"].removeprefix("/archivos/")

        class Enlaces(HTMLParser):
            def __init__(self):
                super().__init__()
                self.hrefs = []

            def handle_starttag(self, tag, attrs):
                if tag == "a":
                    self.hrefs.extend(value for name, value in attrs if name == "href")

        parser = Enlaces()
        parser.feed(html_path.read_text(encoding="utf-8"))
        self.assertEqual(parser.hrefs, ["excel_" + key + "/comparacion_excel.html" for key in ids])
        # El mismo HTML se puede trasladar con todos sus hijos; no necesita
        # conservar el puerto local ni el nombre original de la ejecución.
        offline = self.gestor.storage / "archivo_descomprimido" / "comparacion_trasladada"
        shutil.copytree(html_path.parent, offline)
        for entry, href in zip(report["excel"], parser.hrefs):
            self.assertNotIn("error", entry, entry.get("error"))
            self.assertFalse(urlsplit(href).scheme)
            self.assertFalse(href.startswith("/"))
            self.assertTrue((offline / unquote(href)).is_file())
            served = urljoin("http://127.0.0.1:54321" + report["html_url"], href)
            self.assertEqual(urlsplit(served).path, entry["html_url"])
            self.assertTrue(entry["html_url"].startswith("/archivos/"))
        snapshot = json.loads(html_path.with_suffix(".json").read_text(encoding="utf-8"))
        self.assertEqual([entry["html_url"] for entry in snapshot["excel"]],
                         [entry["html_url"] for entry in report["excel"]])

    def test_excel_ajeno_o_fuera_de_datos_no_se_lee(self):
        report = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"], "excel": "../../fuera.xlsx"})
        self.assertIn("error", report["excel"][0])
        self.assertIn("Referencia no permitida", report["excel"][0]["error"])
        self.assertTrue(report["filas"])

    def test_excel_incorporado_despues_del_calculo_es_trazable(self):
        project = self.gestor.store.nuevo("zara_inicial")
        project["archivos"]["aportado.xlsx"] = {"tipo": "xlsx", "base64": base64.b64encode(
            (ROOT / "datos/referencia/A-C_Preliminary_Sizing.xlsx").read_bytes()).decode("ascii")}
        project["comparacion"]["excel"] = "asset:aportado.xlsx"
        # Una incorporación posterior prevalece sobre el asset homónimo viejo
        # de la ejecución, sin tocar éste ni los parámetros del cálculo.
        old = self.gestor.storage / "initial_calibrado/entradas/archivos/aportado.xlsx"
        old.parent.mkdir()
        old.write_bytes(b"archivo anterior")
        report = comparar(ROOT, self.gestor, {"trabajos": ["initial_calibrado"],
            "excel": "asset:aportado.xlsx", "proyecto": project})
        self.assertNotIn("error", report["excel"][0], report["excel"][0].get("error"))
        self.assertTrue(report["excel"][0]["informe"]["fuente"].endswith("libro_incorporado.xlsx"))
        self.assertEqual(old.read_bytes(), b"archivo anterior")

    def test_configuracion_se_reubica_tras_copiar_y_renombrar_ejecucion(self):
        key = "initial_calibrado"
        old_job = self.gestor.storage / key
        inputs = old_job / "entradas"
        assets = inputs / "archivos"
        assets.mkdir()
        (assets / "carga.csv").write_text("cantidad;masa_unitaria_kg;x_fraccion_lf\n1;12785;.45\n", encoding="utf-8")
        shutil.copyfile(ROOT / "datos/mapa_motor.csv", assets / "motor.csv")
        shutil.copyfile(ROOT / "datos/modelo_componentes.json", assets / "modelo.json")
        project = json.loads((old_job / "proyecto.json").read_text(encoding="utf-8"))
        shutil.copyfile(ROOT / project["configuracion"]["mision"]["archivo_segmentos"], inputs / "mision.csv")
        project["configuracion"]["masas"]["archivo_payload"] = "asset:carga.csv"
        project["configuracion"]["propulsion"]["archivo_mapa_motor"] = "asset:motor.csv"
        project["configuracion"]["archivo_modelo_componentes"] = "asset:modelo.json"
        _escribir_json(old_job / "proyecto.json", project)
        loaded = deepcopy(self.cases[key][1])
        loaded["masas"]["archivo_payload"] = str(assets / "carga.csv")
        loaded["propulsion"]["archivo_mapa_motor"] = str(assets / "motor.csv")
        loaded["archivo_modelo_componentes"] = str(assets / "modelo.json")
        loaded["mision"]["archivo_segmentos"] = str(inputs / "mision.csv")
        loaded["estimaciones"]["archivo"] = str(ROOT / "datos/opciones_estimacion.json")
        loaded["aerodinamica"]["metodo"] = "buildup"  # Obliga a leer el modelo local.
        loaded["carga_entradas"]["archivo_procedencia"] = str(old_job / "procedencia_antigua.json")
        guardar_entradas(loaded, inputs / "configuracion_combinada.json")
        # La copia posee sus propios datos y puede estar fuera del programa
        # original; no contiene un main.py en la ruta antigua ni en la nueva.
        relocated_root = Path(self.temp.name) / "distribucion_reubicada"
        shutil.copytree(ROOT / "datos", relocated_root / "datos")
        relocated = GestorEnsayo(relocated_root, relocated_root / "ejecuciones_menu", self.cases)
        new_job = relocated.storage / key
        shutil.copytree(old_job, new_job, dirs_exist_ok=True)
        old_job.rename(old_job.with_name("original_renombrado"))
        original_snapshot = (new_job / "entradas/configuracion_combinada.json").read_bytes()
        path_open = Path.open
        def abrir_solo_copia(path, *args, **kwargs):
            resolved = Path(path).resolve()
            if resolved.is_relative_to(ROOT / "datos") or resolved.is_relative_to(old_job):
                raise AssertionError("Se intentó leer una entrada de la ubicación antigua: " + str(path))
            return path_open(path, *args, **kwargs)
        with patch.object(Path, "open", new=abrir_solo_copia):
            answer = _configuracion(relocated_root, relocated, key, self.cases[key][0], project)
        self.assertEqual(answer["mision"]["archivo_segmentos"], str(new_job / "entradas/mision.csv"))
        self.assertEqual(answer["propulsion"]["archivo_mapa_motor"], str(new_job / "entradas/archivos/motor.csv"))
        self.assertEqual(answer["archivo_modelo_componentes"], str(new_job / "entradas/archivos/modelo.json"))
        self.assertEqual(answer["estimaciones"]["archivo"], str(relocated_root / "datos/opciones_estimacion.json"))
        self.assertEqual(answer["_payload_detalle"][0]["masa_unitaria_kg"], "12785")
        self.assertTrue(answer["_modelo_componentes"])
        self.assertEqual(answer["carga_entradas"]["archivo_procedencia"], str(old_job / "procedencia_antigua.json"))
        self.assertEqual((new_job / "entradas/configuracion_combinada.json").read_bytes(), original_snapshot)
        # El avión no se resuelve ni se altera: sólo se cargan sus entradas.
        self.assertEqual(relocated.obtener_resultado(key)["m0_kg"], self.cases[key][0]["m0_kg"])
        closed_result = deepcopy(self.cases[key][0])
        closed_result["configuracion_cerrada"] = deepcopy(loaded)
        closed_result["configuracion_cerrada"]["mision"]["mach_crucero"] = .79
        with patch("motor_calculo.solver.cargar", side_effect=AssertionError("No recargar ni resolver un avión ya cerrado")):
            closed = _configuracion(relocated_root, relocated, key, closed_result, project)
        self.assertEqual(closed["mision"]["mach_crucero"], .79)
        self.assertEqual(closed["mision"]["archivo_segmentos"], str(new_job / "entradas/mision.csv"))
        self.assertEqual(closed_result["configuracion_cerrada"], {**loaded, "mision": {**loaded["mision"], "mach_crucero": .79}})

    def test_reubicar_rechaza_rutas_sin_referencia_logica_y_no_toca_metadatos(self):
        project = self.gestor.store.nuevo("zara_inicial")
        config = deepcopy(project["configuracion"])
        config["propulsion"]["archivo_mapa_motor"] = "C:/copia_antigua/datos/mapa_motor.csv"
        config["nota_ruta"] = "C:/procedencia/modelo.json"
        rebound = _reubicar_configuracion(ROOT, self.gestor, "initial_calibrado", config, project)
        self.assertEqual(rebound["propulsion"]["archivo_mapa_motor"], str(ROOT / "datos/mapa_motor.csv"))
        self.assertEqual(rebound["nota_ruta"], config["nota_ruta"])
        project["configuracion"]["propulsion"]["archivo_mapa_motor"] = "C:/fuera/mapa.csv"
        config["propulsion"]["archivo_mapa_motor"] = "C:/fuera/mapa.csv"
        with self.assertRaisesRegex(ValueError, "Referencia no permitida"):
            _reubicar_configuracion(ROOT, self.gestor, "initial_calibrado", config, project)


if __name__ == "__main__":
    unittest.main()
