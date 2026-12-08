"""Pruebas del lector/auditor de evidencia y separación de familias."""
import copy
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
from validacion.auditar_excel import Evaluador, leer_xlsx, trasladar_formula
from validacion.validar_regresion import familia, validacion_cruzada


def libro_prueba(path):
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    with ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Calc" sheetId="1" r:id="rId1"/></sheets><definedNames><definedName name="factor">\'Calc\'!$A$1</definedName></definedNames></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns}"><sheetData><row r="1"><c r="A1"><v>2</v></c><c r="B1"><f>A1^2</f><v>999</v></c><c r="C1"><f t="shared" si="0" ref="C1:C2">A1*factor</f><v>4</v></c></row><row r="2"><c r="A2"><v>3</v></c><c r="C2"><f t="shared" si="0"/><v>999</v></c></row></sheetData></worksheet>')


class AuditorExcelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"prueba.xlsx"
        libro_prueba(self.path)
        self.book = leer_xlsx(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_formula_se_recalcula_sin_usar_cache_y_reacciona_a_entrada(self):
        self.assertEqual(self.book["hojas"]["Calc"]["B1"]["cache_guardada"], 999)
        self.assertEqual(Evaluador(self.book).cell("Calc", "B1"), 4)
        altered = copy.deepcopy(self.book)
        altered["hojas"]["Calc"]["A1"]["valor_literal"] = 7
        self.assertEqual(Evaluador(altered).cell("Calc", "B1"), 49)

    def test_formula_compartida_expande_referencia_y_preserva_original(self):
        c = self.book["hojas"]["Calc"]["C2"]
        self.assertEqual(c["formula_xml_original"], "")
        self.assertEqual(c["formula"], "A2*factor")
        self.assertEqual(Evaluador(self.book).cell("Calc", "C2"), 6)
        self.assertEqual(trasladar_formula("$A1+A$1+$A$1", "C1", "D3"), "$A3+B$1+$A$1")

    def test_ciclo_y_sintaxis_desconocida_no_usan_cache_como_fallback(self):
        self.book["hojas"]["Calc"]["B1"]["formula"] = "B1+1"
        with self.assertRaisesRegex(ValueError, "circular"):
            Evaluador(self.book).cell("Calc", "B1")
        self.book["hojas"]["Calc"]["B1"]["formula"] = 'SYSTEM("cmd")'
        with self.assertRaisesRegex(ValueError, "no soportada"):
            Evaluador(self.book).cell("Calc", "B1")

    def test_fuente_permanece_identica(self):
        before = self.path.read_bytes()
        Evaluador(self.book).cell("Calc", "C2")
        self.assertEqual(before, self.path.read_bytes())


class FueraDeFamiliaTests(unittest.TestCase):
    def test_subfamilias_no_filtran_a_entrenamiento(self):
        rows = []
        for j, f in enumerate(["A330", "A340", "B747", "B777"]):
            for sub in [200, 300]:
                x = 200000+j*55000+sub*100
                rows.append({"activo": "1", "modelo": f+"_"+str(sub), "grupo": f+"-"+str(sub),
                             "mtow_kg": x, "oew_kg": 0.48*x})
        folds, summary = validacion_cruzada(rows)
        self.assertEqual(summary["familias"], 4)
        self.assertEqual(summary["grupos_retenidos"], 8)
        for row in folds:
            self.assertNotIn(row["familia_retenida"], row["familias_entrenamiento"].split(","))
            self.assertAlmostEqual(row["error_relativo"], 0, places=10)
        self.assertEqual(familia({"grupo": "B747-800"}), "B747")


if __name__ == "__main__":
    unittest.main()
