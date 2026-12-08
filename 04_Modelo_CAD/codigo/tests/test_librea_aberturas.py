"""Pruebas de 04_Modelo_CAD/codigo/cad/librea_aberturas.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_librea_aberturas.py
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
import librea_aberturas as la  # noqa: E402


class TestFormas(unittest.TestCase):
    def test_rectangulo_redondeado(self) -> None:
        P = np.array([(0.0, 0.0), (0.49, 0.0), (0.0, 0.29), (0.49, 0.29), (0.6, 0.0)])
        dentro = la.dentro_redondeado(P, 0.5, 0.3, 0.1)
        np.testing.assert_array_equal(dentro, [True, True, True, False, False])   # la esquina queda fuera

    def test_ventana_y_marco(self) -> None:
        P, marco = la.muestras_ventana(0.24, 0.34, 0.08, 0.025, 0.005)
        self.assertTrue(marco.any() and (~marco).any())
        self.assertLessEqual(np.abs(P[:, 0]).max(), 0.12 + 0.025 + 1e-9)
        self.assertTrue(np.all(la.dentro_redondeado(P[~marco], 0.12, 0.17, 0.08)))

    def test_contorno_es_un_trazo(self) -> None:
        P = la.muestras_contorno(10.0, 11.0, 0.0, 2.0, 0.12, 0.025, 0.004)
        c = P - np.array((10.5, 1.0))
        self.assertFalse(np.any(la.dentro_redondeado(c, 0.5 - 0.02, 1.0 - 0.02, 0.10)))
        self.assertTrue(np.all(la.dentro_redondeado(c, 0.5 + 0.0126, 1.0 + 0.0126, 0.1326)))


class TestEstampar(unittest.TestCase):
    def test_pixel(self) -> None:
        img = np.zeros((8, 8, 4))
        la.estampar(img, np.array([(0.5, 0.25)]), (1, 0, 0, 1))
        self.assertEqual(img[2, 4, 0], 1.0)
        self.assertEqual(img.sum(), 2.0)


class TestFilas(unittest.TestCase):
    def test_completar_sin_tocar_huecos_previos(self) -> None:
        xp = 30.0
        s = np.array([14.0, 15.0, 16.1, 16.6, 17.1, 19.2, 19.7])       # hueco de puerta y hueco a rellenar
        out = np.sort(xp - np.array(la.completar_fila(xp - s, 16.5, 21.0, 0.5, xp)))
        self.assertNotIn(14.5, np.round(out, 3))                       # el hueco de la puerta no se rellena
        self.assertLessEqual(np.diff(out[out >= 16.5]).max(), 0.5 + 1e-9)
        self.assertLessEqual(out.max(), 21.0)
        self.assertGreater(out.max(), 20.5)

    def test_clasificar(self) -> None:
        self.assertEqual(la.clasificar_ventana(10.1, [10.0], 0.54, 0.145), "puerta")
        self.assertEqual(la.clasificar_ventana(10.7, [10.0], 0.54, 0.145), "tapada")
        self.assertEqual(la.clasificar_ventana(11.0, [10.0], 0.54, 0.145), "libre")


if __name__ == "__main__":
    unittest.main()
