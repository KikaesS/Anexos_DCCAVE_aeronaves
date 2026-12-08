"""Pruebas de 04_Modelo_CAD/codigo/cad/patrones_tapiceria.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_patrones_tapiceria.py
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
import patrones_tapiceria as pt  # noqa: E402


def _cerca(img, color, tol=0.02) -> float:
    """Fracción de píxeles de un color dado."""
    return float(np.mean(np.all(np.abs(img - color) < tol, axis=-1)))


class TestRombos(unittest.TestCase):
    def setUp(self) -> None:
        self.img = pt.rombos(64, celdas=2)

    def test_rango_y_forma(self) -> None:
        self.assertEqual(self.img.shape, (64, 64, 3))
        self.assertTrue(0.0 <= self.img.min() and self.img.max() <= 1.0)

    def test_periodico(self) -> None:                     # con 2 celdas, periodo de media tesela
        np.testing.assert_allclose(self.img[:, :32], self.img[:, 32:], atol=1e-12)
        np.testing.assert_allclose(self.img[:32], self.img[32:], atol=1e-12)

    def test_colores(self) -> None:
        img = pt.rombos(256, celdas=2)
        self.assertGreater(_cerca(img, pt.ORO), 0.05)
        self.assertGreater(_cerca(img, pt.BERENJENA), 0.2)


class TestEmblemas(unittest.TestCase):
    def test_periodico_y_colores(self) -> None:
        img = pt.emblemas(64, columnas=4, filas=4)
        np.testing.assert_allclose(img[:, :16], img[:, 16:32], atol=1e-12)
        np.testing.assert_allclose(img[:32], img[32:], atol=1e-12)        # tresbolillo: periodo de dos filas
        grande = pt.emblemas(256)
        self.assertGreater(_cerca(grande, pt.AZUL), 0.3)
        self.assertGreater(_cerca(grande, pt.ROJO), 0.05)


class TestSobrio(unittest.TestCase):
    def test_menos_contraste(self) -> None:
        for f in (pt.rombos, pt.emblemas):
            vivo, sobrio = f(128), f(128, sobrio=True)
            self.assertLess(np.ptp(sobrio.mean(-1)), np.ptp(vivo.mean(-1)))
            self.assertLess(sobrio.std(), vivo.std())


class TestPoster(unittest.TestCase):
    def test_fondo_reloj(self) -> None:
        img = pt.fondo_reloj(100, 150)
        self.assertEqual(img.shape, (150, 100, 3))
        self.assertGreater(_cerca(img, pt.CREMA), 0.1)

    def test_degradado(self) -> None:
        img = pt.oscurecer_hacia_abajo(np.ones((10, 4, 3)), 0.4)
        self.assertAlmostEqual(img[0].max(), 0.4)
        self.assertAlmostEqual(img[-1].min(), 1.0)

    def test_mosaico(self) -> None:
        self.assertEqual(pt.mosaico(np.zeros((8, 4, 3)), 3, 2).shape, (16, 12, 3))


if __name__ == "__main__":
    unittest.main()
