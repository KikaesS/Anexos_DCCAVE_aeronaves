"""Pruebas de 04_Modelo_CAD/codigo/cad/bodega_geometria.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_bodega_geometria.py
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
import bodega_geometria as bg  # noqa: E402


class TestDesplazamiento(unittest.TestCase):
    def test_cuadrado(self) -> None:
        q = bg.desplazar_poligono([(0, 0), (1, 0), (1, 1), (0, 1)], 0.1)
        np.testing.assert_allclose(q, [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)], atol=1e-12)

    def test_sentido_horario_y_perfil_ake(self) -> None:
        P = np.array(bg.PERFIL_AKE)
        for poli in (P, P[::-1]):
            q = bg.desplazar_poligono(poli, 0.02)
            self.assertTrue(np.all(q.min(0) > P.min(0)) and np.all(q.max(0) < P.max(0)))

    def test_cotas_ake(self) -> None:
        P = np.array(bg.PERFIL_AKE)
        self.assertAlmostEqual(P[1, 0] - P[0, 0], 1.562)     # base
        self.assertAlmostEqual(np.ptp(P[:, 0]), 2.007)        # anchura total
        self.assertAlmostEqual(np.ptp(P[:, 1]), 1.626)        # altura
        self.assertLess(bg.FONDO_AKE, bg.BASE_AKE)


class TestRodillos(unittest.TestCase):
    def test_paso(self) -> None:
        x = bg.posiciones_rodillos(2.0, 0.25, 0.08)
        self.assertLessEqual(np.diff(x).max(), 0.25 + 1e-12)
        self.assertAlmostEqual(x[0], 0.08)
        self.assertAlmostEqual(x[-1], 1.92)


if __name__ == "__main__":
    unittest.main()
