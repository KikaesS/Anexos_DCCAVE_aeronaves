"""Pruebas de 04_Modelo_CAD/codigo/cad/reparto_posteres.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_reparto_posteres.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import reparto_posteres as rp  # noqa: E402


class TestIntervalos(unittest.TestCase):
    def test_tramos(self) -> None:
        ys = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
        libres = [True, True, False, True, True, True]
        r = rp.intervalos_desde_muestras(ys, libres, 0.1)
        self.assertEqual(len(r), 2)
        self.assertAlmostEqual(r[0][0], -0.05)
        self.assertAlmostEqual(r[0][1], 0.15)
        self.assertAlmostEqual(r[1][0], 0.25)
        self.assertAlmostEqual(r[1][1], 0.55)

    def test_vacio(self) -> None:
        self.assertEqual(rp.intervalos_desde_muestras([0.0, 0.1], [False, False], 0.1), [])


class TestRepartir(unittest.TestCase):
    def test_rotatorio_y_centrado(self) -> None:
        col, sob = rp.repartir([(-2.0, -0.5), (0.5, 2.0)], [0.5, 0.5, 0.5], sep=0.15, borde=0.05)
        self.assertEqual(sob, [])
        por_int = {i: [(k, y) for i_, k, y in col if i_ == i] for i in (0, 1)}
        self.assertEqual([k for k, _ in por_int[0]], [0, 2])        # turno: 0 → intervalo 0, 1 → 1, 2 → 0
        self.assertEqual([k for k, _ in por_int[1]], [1])
        self.assertAlmostEqual(por_int[1][0][1], 1.25)              # solo, centrado
        y0, y2 = por_int[0][0][1], por_int[0][1][1]
        self.assertAlmostEqual(0.5 * (y0 + y2), -1.25)              # grupo centrado
        self.assertAlmostEqual(y2 - y0, 0.65)                       # ancho + separación

    def test_sin_solapes_ni_salidas(self) -> None:
        intervalos = [(-2.1, -0.6), (0.6, 2.1), (-1.7, 1.7)]
        anchos = [0.5, 0.9, 0.5, 0.5, 0.9, 0.5, 0.5, 0.9, 0.5, 0.5]
        col, sob = rp.repartir(intervalos, anchos)
        self.assertEqual(len(col) + len(sob), len(anchos))
        for i, (a, b) in enumerate(intervalos):
            tramos = sorted((y - anchos[k] / 2, y + anchos[k] / 2) for i_, k, y in col if i_ == i)
            for (p0, p1), (q0, _) in zip(tramos, tramos[1:]):
                self.assertLessEqual(p1 + 0.15, q0 + 1e-9)
            if tramos:
                self.assertGreaterEqual(tramos[0][0], a + 0.05 - 1e-9)
                self.assertLessEqual(tramos[-1][1], b - 0.05 + 1e-9)

    def test_no_cabe(self) -> None:
        col, sob = rp.repartir([(0.0, 0.5)], [0.9])
        self.assertEqual(col, [])
        self.assertEqual(sob, [0])


if __name__ == "__main__":
    unittest.main()
