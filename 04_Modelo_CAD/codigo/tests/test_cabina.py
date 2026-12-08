"""Pruebas de la distribución de cabina propuesta (04_Modelo_CAD/codigo/cabina).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_cabina.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(_RP("02_Codigo") / "cabina"))
sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))

import distribucion as d  # noqa: E402
import fig_esquemas_cabina as fe  # noqa: E402

INFORME_CAD = _RP("") / "04_Modelo_CAD/modelos/interior/informe_montaje_af1.json"


class TestOcupacion(unittest.TestCase):
    def test_plazas_por_grupo_cumplen_rf01_a_rf05(self) -> None:
        self.assertEqual(d.plazas_por_grupo(), d.OCUPACION_REQUERIDA)

    def test_total_rf06(self) -> None:
        self.assertEqual(sum(d.plazas_por_grupo().values()), d.OCUPACION_TOTAL)


class TestAreasRF09(unittest.TestCase):
    def test_ocho_areas_presentes(self) -> None:
        presentes = {z.area for z in d.ZONAS}
        for area in d.AREAS_RF09:
            self.assertIn(area, presentes)

    def test_anchura_util_minima(self) -> None:
        self.assertGreaterEqual(2 * d.SEMIANCHO_CABINA_M, 5.5)

    def test_pasillo_cumple_cs25_815(self) -> None:
        self.assertGreaterEqual(d.ANCHO_PASILLO_M, d.ANCHO_PASILLO_MIN_CS25_M)

    def test_doble_pasillo_cubre_todas_las_puertas(self) -> None:
        x0, x1 = d.X_PASILLOS
        for xd in d.PUERTAS_PRINCIPAL_M:
            self.assertTrue(x0 <= xd <= x1)

    def test_superficie_estado_mayor_por_puesto(self) -> None:
        z = next(z for z in d.ZONAS if z.area is d.Area.ESTADO_MAYOR)
        self.assertGreater(d.superficie(z) / z.total_plazas, 2.0)


class TestGeometria(unittest.TestCase):
    def test_sin_solapes_ni_huecos(self) -> None:
        for c in d.Cubierta:
            self.assertEqual(d.solapes(c), [], c)
            self.assertEqual(d.huecos(c), [], c)

    def test_puertas_libres(self) -> None:
        """Cada puerta queda dentro de su propia zona libre y de ninguna otra."""
        for xd in d.PUERTAS_PRINCIPAL_M:
            zonas = [z for z in d.zonas_de(d.Cubierta.PRINCIPAL) if z.x0 < xd < z.x1]
            self.assertEqual(len(zonas), 1)
            self.assertIs(zonas[0].area, d.Area.PUERTA)

    def test_cubierta_superior_dentro_de_la_joroba(self) -> None:
        self.assertLessEqual(d.LIMITES_CUBIERTA[d.Cubierta.SUPERIOR][1],
                             d.FIN_CUBIERTA_SUPERIOR_M)

    @unittest.skipUnless(INFORME_CAD.exists(), "falta informe_montaje_af1.json")
    def test_semiancho_coincide_con_panel_del_cad(self) -> None:
        """La semianchura útil coincide con la cara interior del panel medida en el CAD."""
        informe = json.loads(INFORME_CAD.read_text(encoding="utf-8"))
        cara = informe["cotas"]["cara_revestimiento_principal"]
        self.assertAlmostEqual(d.SEMIANCHO_CABINA_M, cara, delta=0.01)

    def test_semiancho_nulo_fuera_de_cubierta(self) -> None:
        self.assertEqual(float(d.semiancho(d.Cubierta.PRINCIPAL, 70.0)), 0.0)
        self.assertAlmostEqual(float(d.semiancho(d.Cubierta.PRINCIPAL, 30.0)),
                               d.SEMIANCHO_CABINA_M)


class TestSalidas(unittest.TestCase):
    def test_csv_tiene_una_fila_por_zona(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "zonas.csv"
            fe.escribir_csv(ruta)
            filas = ruta.read_text(encoding="utf-8-sig").strip().splitlines()
        self.assertEqual(len(filas), len(d.ZONAS) + 1)

    def test_figuras_se_construyen(self) -> None:
        import matplotlib.pyplot as plt

        for fig in (fe.figura_cubiertas(), fe.figura_seccion()):
            self.assertGreater(len(fig.axes), 0)
            plt.close(fig)


if __name__ == "__main__":
    unittest.main()
