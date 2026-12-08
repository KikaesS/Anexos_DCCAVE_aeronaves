"""Pruebas de 04_Modelo_CAD/codigo/cad/radomo_dorsal.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_radomo_dorsal.py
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
import radomo_dorsal as rd  # noqa: E402


class TestPerfil(unittest.TestCase):
    def test_lagrima(self) -> None:
        u = np.linspace(0, 1, 2001)
        f = rd.perfil(u)
        self.assertAlmostEqual(f[0], 0.0)
        self.assertAlmostEqual(f[-1], 0.0, places=6)
        self.assertAlmostEqual(u[np.argmax(f)], rd.U_MAX, delta=0.002)
        self.assertAlmostEqual(f.max(), 1.0, places=5)
        self.assertTrue((np.diff(f[u < rd.U_MAX]) > 0).all())        # crece hasta el máximo
        self.assertTrue((np.diff(f[u > rd.U_MAX + 0.01]) < 0).all())  # y decrece hasta la cola

    def test_longitud(self) -> None:
        self.assertAlmostEqual(rd.S_DOC[1] - rd.S_DOC[0], 10.4)


class TestSeccion(unittest.TestCase):
    def test_sobre_piel_plana(self) -> None:
        c = rd.seccion(1.0, lambda y: 5.0)
        self.assertAlmostEqual(c[:, 0].max() - c[:, 0].min(), rd.ANCHO_M)
        self.assertAlmostEqual(c[:, 1].max(), 5.0 + rd.ALTO_M)
        self.assertAlmostEqual(c[:, 1].min(), 5.0 - rd.EMPOTRADO_M)
        # Simétrica respecto al plano y = 0
        np.testing.assert_allclose(np.sort(c[:, 0]), np.sort(-c[:, 0]), atol=1e-12)

    def test_sigue_la_piel_curva(self) -> None:
        piel = lambda y: 5.0 - 0.1 * y ** 2  # noqa: E731
        c = rd.seccion(1.0, piel)
        borde = np.argmax(c[:, 0])
        self.assertAlmostEqual(c[borde, 1], piel(c[borde, 0]))


if __name__ == "__main__":
    unittest.main()
