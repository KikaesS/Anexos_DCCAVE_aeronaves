"""Pruebas del extractor de resultados de ALAS (03_Simulaciones_ALAS/codigo/extraccion_alas).

Ejecución desde la raíz del proyecto:
    python -m unittest discover -s 00_Comun/codigo/tests -p "test_extraer_alas.py" -v

Las pruebas con salidas reales de ALAS se omiten si la carpeta no existe.
"""
from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import math
import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(_RP("02_Codigo") / "extraccion_alas"))

import extraer_alas as ea  # noqa: E402
import graficas  # noqa: E402
import lectores  # noqa: E402

CALIBRADO = ea.SALIDAS / "b747_8i_calibrado"
HAY_SALIDA = (CALIBRADO / "design_database.json").exists()

SVG_SINTETICO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">
  <rect x="50" y="20" width="300" height="200" fill="none" stroke="#555555"/>
  <text x="50" y="225" text-anchor="middle" dominant-baseline="hanging">0</text>
  <text x="200" y="225" text-anchor="middle" dominant-baseline="hanging">5</text>
  <text x="350" y="225" text-anchor="middle" dominant-baseline="hanging">10</text>
  <text x="45" y="220" text-anchor="end" dominant-baseline="central">1</text>
  <text x="45" y="120" text-anchor="end" dominant-baseline="central">10</text>
  <text x="45" y="20" text-anchor="end" dominant-baseline="central">100</text>
  <text x="200" y="250" text-anchor="middle" dominant-baseline="hanging">Tiempo t [s]</text>
  <polyline points="50,220 200,120 350,20" fill="none" stroke="#1f77b4"/>
  <line x1="260" y1="40" x2="278" y2="40" stroke="#1f77b4"/>
  <text x="284" y="40" text-anchor="start" dominant-baseline="central">Serie A</text>
  <text x="200" y="10" text-anchor="middle">Masa 12.5 t (40%)</text>
</svg>"""


class TestEscalas(unittest.TestCase):
    def test_ajuste_lineal(self) -> None:
        tipo, a, b = graficas._ajustar([(50, 0), (200, 5), (350, 10)])
        self.assertEqual(tipo, "lineal")
        self.assertAlmostEqual(a + b * 125, 2.5)

    def test_ajuste_logaritmico(self) -> None:
        escala = graficas._ajustar([(220, 1), (120, 10), (20, 100)])
        self.assertEqual(escala[0], "log")
        self.assertAlmostEqual(graficas._convertir(escala, 170), math.sqrt(10), places=6)

    def test_marca_con_espacio_de_millar(self) -> None:
        self.assertTrue(graficas._es_marca("200 000"))
        self.assertEqual(graficas._valor_marca("200 000"), 200000)


class TestDigitalizacion(unittest.TestCase):
    def test_svg_sintetico(self) -> None:
        (panel,) = graficas.digitalizar(SVG_SINTETICO)
        self.assertEqual((panel.escala_x, panel.escala_y), ("lineal", "log"))
        self.assertEqual(panel.eje_x, "Tiempo t [s]")
        serie = panel.series[0]
        self.assertEqual(serie.nombre, "Serie A")
        for (x, y), (xe, ye) in zip(serie.puntos, [(0, 1), (5, 10), (10, 100)]):
            self.assertAlmostEqual(x, xe, places=6)
            self.assertAlmostEqual(y, ye, places=6)

    def test_anotaciones_sin_marcas(self) -> None:
        textos = graficas.anotaciones(SVG_SINTETICO)
        self.assertNotIn("10", textos)
        self.assertIn("Masa 12.5 t (40%)", textos)
        escalares = {e.clave: e.valor for e in graficas.escalares_de_anotaciones("prueba", textos)}
        self.assertEqual(escalares["svg.prueba.masa.masa"], 12.5)
        self.assertAlmostEqual(escalares["svg.prueba.masa.fraccion"], 0.40)


class TestLectores(unittest.TestCase):
    def test_listas_con_id(self) -> None:
        datos = {"tanks": [{"id": "centre", "usable_capacity_kg": 5.0}], "cg_m": [1.0, 2.0, 3.0]}
        claves = {e.clave: e for e in lectores.aplanar_json(datos, "x")}
        self.assertIn("tanks[centre].usable_capacity_kg", claves)
        self.assertEqual(claves["tanks[centre].usable_capacity_kg"].unidad, "kg")
        self.assertEqual(claves["cg_m[y]"].valor, 2.0)

    def test_resumen_del_registro(self) -> None:
        texto = (
            "  OEW              :     220125 kg\n"
            "  Root / break / tip chord : 16.70 /  8.97 /  3.03 m\n"
            "  Trimmed body alpha:   2.38 deg  (reported =  0.49 deg, h-stab i_h = -1.33 deg)\n"
            "  - ERROR: arrival mass exceeds MLW (actual 316219.115 kg, limit 312071.172 kg)\n"
            "--- Wingbox structural sizing ---\n"
            "  ribs / spacing   : 32 / 1.10 m installed (max 1.14 m allowable)\n"
        )
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "run.log").write_text(texto, encoding="utf-8")
            escalares, avisos = lectores.leer_runlog(Path(d))
        e = {x.clave: x for x in escalares}
        self.assertEqual(e["runlog.oew"].valor, 220125)
        self.assertEqual(e["runlog.root_break_tip_chord.tip_chord"].valor, 3.03)
        self.assertEqual(e["runlog.root_break_tip_chord.root"].unidad, "m")
        self.assertEqual(e["runlog.trimmed_body_alpha.h_stab_i_h"].valor, -1.33)
        self.assertEqual(e["runlog.wingbox_structural_sizing.ribs_spacing.ribs"].unidad, "")
        self.assertEqual(e["runlog.wingbox_structural_sizing.ribs_spacing.spacing"].unidad, "m")
        self.assertEqual((avisos[0].actual, avisos[0].limite), (316219.115, 312071.172))


class TestReparto(unittest.TestCase):
    def test_reglas(self) -> None:
        casos = {
            "weights.mtow_kg": "08", "runlog.oew": "10", "geometry.h_stab_area_m2": "14",
            "aerodynamics.static_margin": "17", "svg.dynamic_modes.dutch_roll.amortiguamiento": "18",
            "svg.payload_range.B.alcance": "10", "svg.control_surfaces.vh": "14",
            "entrada.performance.cl_max_to": "13", "feasibility.fuel_loading.dispatch.plan.trip.kg": "20",
        }
        for clave, cap in casos.items():
            with self.subTest(clave=clave):
                self.assertEqual(ea.capitulo_de_clave(clave), cap)

    def test_todas_las_graficas_tienen_capitulo(self) -> None:
        if not HAY_SALIDA:
            self.skipTest("sin salidas de ALAS")
        for svg in (CALIBRADO / "plots").glob("*.svg"):
            self.assertIn(svg.stem, ea.GRAFICA_CAP, svg.name)


@unittest.skipUnless(HAY_SALIDA, "sin salidas de ALAS")
class TestSalidaReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ej = ea.recoger("Calibrado", CALIBRADO)

    def test_codo_de_mzfw_digitalizado(self) -> None:
        # Vértice B de la polilínea frente a la etiqueta que imprime ALAS.
        (panel,) = self.ej.paneles["payload_range"]
        x, y = panel.series[0].puntos[1]
        self.assertAlmostEqual(x, self.ej.escalares["svg.payload_range.B.alcance"].valor, delta=5)
        self.assertAlmostEqual(y, self.ej.escalares["svg.payload_range.B.carga_de_pago"].valor, delta=0.05)

    def test_oew_en_la_hoja_de_centrado(self) -> None:
        (panel,) = self.ej.paneles["cg_envelope"]
        puntos = [s for s in panel.series if s.nombre.startswith("puntos")][0].puntos
        self.assertAlmostEqual(puntos[0][1] / self.ej.escalares["runlog.oew"].valor, 1.0, delta=1e-3)

    def test_nada_sin_asignar(self) -> None:
        sin = [c for c in self.ej.escalares if ea.capitulo_de_clave(c) == "X"]
        self.assertEqual(sin, [])

    def test_libro(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "r.xlsx"
            ea.Libro([self.ej]).guardar(ruta)
            wb = load_workbook(ruta)
        self.assertEqual(wb.sheetnames[0], "Índice")
        self.assertEqual(len(wb.sheetnames), len(ea.CAPITULOS) + 2)
        ws = wb["10 Dimensionado inicial"]
        textos = [c.value for c in ws["A"] if c.value]
        self.assertIn("Contraste con el ACAP del 747-8", textos)
        formulas = [c.value for fila in ws.iter_rows() for c in fila
                    if isinstance(c.value, str) and c.value.startswith("=")]
        self.assertTrue(formulas)


if __name__ == "__main__":
    unittest.main()
