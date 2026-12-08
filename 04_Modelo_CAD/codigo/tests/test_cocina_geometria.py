"""Pruebas de la geometría paramétrica de la cocina (04_Modelo_CAD/codigo/cad/cocina_geometria.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_cocina_geometria.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import aseo_geometria as ag  # noqa: E402
import cocina_geometria as cg  # noqa: E402

C = cg.Cotas()


class TestDisposicion(unittest.TestCase):
    def test_huecos_dentro_de_los_laterales(self) -> None:
        y = C.centros_huecos()
        self.assertEqual(len(y), C.n_carros)
        self.assertAlmostEqual(y.mean(), 0.0)
        np.testing.assert_allclose(np.diff(y), C.paso)
        self.assertGreaterEqual(y.min() - C.ancho_carro / 2, -C.ancho / 2 + C.lateral)
        self.assertLessEqual(y.max() + C.ancho_carro / 2, C.ancho / 2 - C.lateral)

    def test_carro_cabe_en_su_hueco(self) -> None:
        holgura = (C.paso - 0.012 - C.ancho_carro) / 2      # separadores de 12 mm
        self.assertGreater(holgura, 0.0)
        self.assertLess(C.alto_carro, C.z_estante)
        self.assertLess(C.fondo_carro, C.fondo - C.espesor_trasero)

    def test_unidades_bajo_la_encimera(self) -> None:
        self.assertLess(C.z_estante + C.espesor_estante, C.z_encimera - C.espesor_encimera)
        self.assertLess(C.z_encimera, C.z_armario[0])
        self.assertEqual([C.tipo_unidad(i) for i in range(3)], ["contenedor", "horno", "contenedor"])


class TestRevestimiento(unittest.TestCase):
    """En el modelo aislado ninguna pieza atraviesa el revestimiento curvo."""

    def test_modulo_libre_hasta_la_encimera(self) -> None:
        z = np.linspace(0.0, C.z_encimera, 40)
        self.assertTrue(np.all(C.y_pared(z) < -C.ancho / 2))

    def test_armario_retirado_del_revestimiento(self) -> None:
        ya = cg.y0_armario(C)
        self.assertGreater(ya, float(C.y_pared(C.z_armario[1])))
        self.assertGreater(ya, -C.ancho / 2)                 # el armario se estrecha por la curva
        self.assertLess(ya, 0.0)

    def test_panel_trasero(self) -> None:
        p = cg.seccion_trasera(C, C.z_armario[1])
        v, f = ag.prisma(p, 0.0, C.espesor_trasero, "x")
        self.assertTrue(ag.es_cerrada_y_coherente(f))
        self.assertGreater(ag.volumen(v, f), 0.0)
        self.assertTrue(np.all(p[:, 0] >= C.y_pared(p[:, 1]) + 0.004))

    def test_ruedas(self) -> None:
        v, f = cg.ruedas(C, 0.0)
        self.assertTrue(ag.es_cerrada_y_coherente(f))
        self.assertAlmostEqual(v[:, 2].min(), 0.0, places=9)


class TestModuloEnCaja(unittest.TestCase):
    def test_ajuste_a_la_caja(self) -> None:
        for fondo, ancho, n in ((1.0, 1.91, 6), (0.90, 1.90, 6), (1.0, 2.80, 8)):
            k = cg.Cotas.para_caja(fondo, ancho, 2.5)
            self.assertEqual(k.n_carros, n)
            self.assertAlmostEqual(k.ancho, ancho)
            self.assertAlmostEqual(k.fondo_total, fondo)
            self.assertFalse(k.curva)
            self.assertAlmostEqual(cg.y0_armario(k), -ancho / 2)

    def test_armario_bajo_el_techo(self) -> None:
        k = cg.Cotas.para_caja(1.0, 1.0, 1.85)
        self.assertLessEqual(k.z_armario[1], 1.80)

    def test_caja_demasiado_pequena(self) -> None:
        with self.assertRaises(ValueError):
            cg.Cotas.para_caja(0.6, 1.0, 2.5)
        with self.assertRaises(ValueError):
            cg.Cotas.para_caja(1.0, 0.2, 2.5)


if __name__ == "__main__":
    unittest.main()
