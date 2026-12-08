"""Pruebas de 04_Modelo_CAD/codigo/cad/bandera_eeuu.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_bandera_eeuu.py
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
import bandera_eeuu as be  # noqa: E402


class TestBandera(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.img = be.bandera(390, sobre=1)

    def test_proporcion(self) -> None:
        h, w, _ = self.img.shape
        self.assertEqual(h, 390)
        self.assertEqual(w, round(1.9 * 390))

    def test_franjas(self) -> None:
        col = self.img[:, -5]                                           # fuera del cantón
        rojo = np.all(np.abs(col - be.ROJO) < 0.02, axis=1)
        franjas = np.flatnonzero(np.diff(rojo.astype(int)) != 0)
        self.assertEqual(len(franjas) + 1, 13)                          # 13 franjas
        self.assertTrue(rojo[0] and rojo[-1])                           # roja arriba y abajo

    def test_estrellas(self) -> None:
        c = be.centros_estrellas()
        self.assertEqual(len(c), 50)
        self.assertTrue(np.all((c[:, 0] < be.D) & (c[:, 1] < be.C)))
        for u, v in c:                                                  # centro blanco
            px = self.img[int(v * 390), int(u * 390)]
            np.testing.assert_allclose(px, 1.0, atol=0.05)

    def test_area_estrella(self) -> None:
        r = 1.0
        g = np.linspace(-1, 1, 801)
        U, V = np.meshgrid(g, g)
        area = be._dentro_estrella(U, V, r).mean() * 4.0
        ri = r * np.sin(np.radians(18)) / np.sin(np.radians(126))
        self.assertAlmostEqual(area, 5 * r * ri * np.sin(np.radians(36)), delta=0.01)
        self.assertTrue(be._dentro_estrella(np.array(0.0), np.array(-0.95), r))   # punta superior
        self.assertFalse(be._dentro_estrella(np.array(0.0), np.array(0.95), r))   # hueco inferior


if __name__ == "__main__":
    unittest.main()
