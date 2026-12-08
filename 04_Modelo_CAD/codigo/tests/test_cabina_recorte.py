"""Pruebas de los criterios de recorte de la cabina de vuelo (04_Modelo_CAD/codigo/cad/cabina_recorte.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_cabina_recorte.py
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
import cabina_recorte as cr  # noqa: E402


def pieza(centro, lado=0.2) -> np.ndarray:
    c = np.asarray(centro, float)
    return np.array([c - lado / 2, c + lado / 2])


class TestPapeles(unittest.TestCase):
    def test_papel_objeto(self) -> None:
        self.assertEqual(cr.papel_objeto("ControlPanels__0"), "conservar")
        self.assertEqual(cr.papel_objeto("UpperNavScreen_Material #261_0"), "pantalla")
        self.assertIsNone(cr.papel_objeto("Chair_Material"))
        self.assertIsNone(cr.papel_objeto("Desconocido"))


class TestConservar(unittest.TestCase):
    X0 = sum(cr.REGION_X) / 2

    def test_pieza_central(self) -> None:
        self.assertTrue(cr.conservar(pieza((self.X0, cr.Y_EJE, 0.5))))

    def test_fuera_de_region(self) -> None:
        self.assertFalse(cr.conservar(pieza((cr.REGION_X[1] + 0.5, cr.Y_EJE, 0.5))))
        self.assertFalse(cr.conservar(pieza((self.X0, cr.Y_EJE, cr.REGION_Z[1] + 0.3))))

    def test_montante_lateral(self) -> None:
        self.assertFalse(cr.conservar(pieza((self.X0, cr.Y_EJE + cr.SEMIANCHO_CENTRO + 0.2, 0.5))))

    def test_pieza_grande(self) -> None:
        self.assertFalse(cr.conservar(pieza((self.X0, cr.Y_EJE, 0.4), lado=cr.LADO_MAX + 0.1)))


class TestPiezasSueltas(unittest.TestCase):
    def test_componentes(self) -> None:
        grupos = cr.piezas_sueltas([(0, 1, 2), (2, 3, 4), (5, 6, 7)], 9)
        self.assertCountEqual([sorted(g) for g in grupos], [[0, 1, 2, 3, 4], [5, 6, 7], [8]])


class TestPantallas(unittest.TestCase):
    def setUp(self) -> None:
        self.img = np.full((20, 20, 3), 0.6)                    # marco gris
        self.img[5:15, 5:15] = (0.1, 0.2, 0.8)                  # pantalla azul
        self.img[9, 7:12] = (1.0, 1.0, 1.0)                     # texto blanco dentro

    def test_rellenar_huecos(self) -> None:
        m = np.zeros((1, 10), bool)
        m[0, [1, 5]] = True
        self.assertTrue(cr.rellenar_huecos(m, 4)[0, 1:6].all())
        self.assertFalse(cr.rellenar_huecos(m, 3)[0, 2:5].any())

    def test_mascara_cubre_texto(self) -> None:
        m = cr.mascara_pantalla(self.img, hueco_max=8)
        self.assertTrue(m[5:15, 5:15].all())
        self.assertFalse(m[:5].any() or m[:, :5].any())

    def test_pantalla_neutra_y_mapas(self) -> None:
        m = cr.mascara_pantalla(self.img, hueco_max=8)
        out = cr.pantalla_neutra(self.img, True, m)
        self.assertEqual(len(np.unique(out[m], axis=0)), 1)     # pantalla uniforme, sin logotipo
        np.testing.assert_array_equal(out[~m], self.img[~m])    # marcos intactos
        nor = cr.mapa_neutro(np.random.default_rng(0).random((20, 20, 3)), m, normal=True)
        np.testing.assert_allclose(nor[m], np.broadcast_to((0.5, 0.5, 1.0), nor[m].shape))


if __name__ == "__main__":
    unittest.main()
