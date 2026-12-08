"""Pruebas de la versión simplificada en cajas (04_Modelo_CAD/codigo/cad/maqueta_cajas.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_maqueta_cajas.py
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
import maqueta_cajas as mc  # noqa: E402


def triangulos(caras) -> np.ndarray:
    return np.array([(f[0], f[i], f[i + 1]) for f in caras for i in range(1, len(f) - 1)])


def volumen_cajas(v, caras) -> float:
    return sum(ag.volumen(v, caras[6 * i:6 * i + 6]) for i in range(len(caras) // 6))


class TestCajaOrientada(unittest.TestCase):
    def test_rectangulo_girado(self) -> None:
        th = 0.6
        R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
        P = np.array([(0, 0), (2, 0), (2, 0.5), (0, 0.5), (1, 0.25)]) @ R.T
        e = mc.rectangulo_minimo(P)
        lados = sorted((np.linalg.norm(e[1] - e[0]), np.linalg.norm(e[2] - e[1])))
        np.testing.assert_allclose(lados, (0.5, 2.0), atol=1e-9)

    def test_caja_cerrada_y_positiva(self) -> None:
        P = np.random.default_rng(0).random((50, 3))
        v, f = mc.caja_orientada(P)
        self.assertTrue(ag.es_cerrada_y_coherente(f))
        self.assertGreater(ag.volumen(v, f), 0.0)
        self.assertTrue(np.all(v.min(0) <= P.min(0) + 1e-9) and np.all(v.max(0) >= P.max(0) - 1e-9))


class TestDescomposicion(unittest.TestCase):
    def test_pieza_en_L(self) -> None:
        a = ag.prisma([(0, 0), (1, 0), (1, 0.2), (0, 0.2)], 0, 0.5, "z")
        b = ag.prisma([(0, 0), (0.2, 0), (0.2, 1), (0, 1)], 0, 0.5, "z")
        V, F = ag.unir(a, b)
        v, c = mc.descomponer_en_cajas(V, triangulos(F))
        self.assertGreaterEqual(len(c) // 6, 2)
        self.assertLess(volumen_cajas(v, c), 0.5 * 0.5)          # mucho menos que la caja envolvente
        self.assertTrue(np.all(v.min(0) >= V.min(0) - 1e-6) and np.all(v.max(0) <= V.max(0) + 1e-6))

    def test_categoria(self) -> None:
        self.assertEqual(mc.categoria("MD_Galley_Aft"), "monumento")
        self.assertEqual(mc.categoria("MD_Chair_Conference_1L"), "asiento")
        self.assertEqual(mc.categoria("MD_Conference_Table"), "mueble")


if __name__ == "__main__":
    unittest.main()
