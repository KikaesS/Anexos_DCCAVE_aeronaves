"""Pruebas de 04_Modelo_CAD/codigo/cad/suelos_zonas.py y de los motivos de suelo de patrones_tapiceria.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_suelos_zonas.py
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
import suelos_zonas as sz  # noqa: E402


class TestTabla(unittest.TestCase):
    def test_sin_solapes(self) -> None:
        for cub in (sz.PRINCIPAL, sz.SUPERIOR, sz.INFERIOR):
            zs = sorted((z for z in sz.ZONAS if z.cubierta == cub), key=lambda z: z.s0)
            for a, b in zip(zs, zs[1:]):
                self.assertLessEqual(a.s1, b.s0 + 1e-9, (a.nombre, b.nombre))
            for z in zs:
                self.assertLess(z.s0, z.s1)
                self.assertIn(z.tipo, sz.TIPOS)

    def test_franjas_de_puerta_neutras(self) -> None:
        for s0, s1 in sz.FRANJAS_PUERTA:
            for s in np.linspace(s0 + 0.01, s1 - 0.01, 5):
                self.assertIsNone(sz.zona_en(sz.PRINCIPAL, s))
            self.assertAlmostEqual(s1 - s0, 1.20, delta=0.05)

    def test_consulta(self) -> None:
        self.assertEqual(sz.zona_en(sz.PRINCIPAL, 5.0).nombre, "Suite presidencial")
        self.assertEqual(sz.zona_en(sz.PRINCIPAL, 15.30).tipo, "Conferencias")      # límite: tramo [s0, s1)
        self.assertEqual(sz.zona_en(sz.SUPERIOR, 15.0).tipo, "Comunicaciones")
        self.assertIsNone(sz.zona_en(sz.INFERIOR, 30.0))
        self.assertIn(8.85, sz.cortes(sz.PRINCIPAL))
        self.assertEqual(sz.cortes(sz.SUPERIOR), sorted(set(sz.cortes(sz.SUPERIOR))))

    def test_inferior_liso_y_materiales(self) -> None:
        for z in sz.ZONAS:
            if z.cubierta == sz.INFERIOR:
                self.assertIsNone(sz.TIPOS[z.tipo].motivo)
            elif sz.TIPOS[z.tipo].motivo is not None:
                self.assertIn(sz.TIPOS[z.tipo].motivo, pt.MOTIVOS)
        self.assertEqual(sz.nombre_material("Estado mayor"), "Deco_Suelo_Estado_mayor")


class TestMotivos(unittest.TestCase):
    def test_periodicos_y_acotados(self) -> None:
        for nombre, f in pt.MOTIVOS.items():
            m = f(128)
            self.assertEqual(m.shape, (128, 128), nombre)
            self.assertTrue((m >= -1).all() and (m <= 1).all(), nombre)
            self.assertGreater(np.mean(m != 0), 0.03, nombre)                        # hay dibujo
            self.assertGreater(np.mean(m == 0), 0.3, nombre)                         # domina el fondo
            np.testing.assert_allclose(m[:, :64], m[:, 64:], atol=1e-12, err_msg=nombre)

    def test_tono_sobre_tono(self) -> None:
        base = "#7f9db5"
        rgb = pt.hex_a_rgb(base)
        np.testing.assert_allclose(rgb, (0x7F / 255, 0x9D / 255, 0xB5 / 255))
        for nombre, f in pt.MOTIVOS.items():
            img = pt.tono_sobre_tono(f(128), base, contraste=0.12)
            lum = img.mean(-1)
            # Contraste de Michelson entre trazos y fondo dentro del 10–15 % pedido
            self.assertLessEqual((lum.max() - lum.min()) / (lum.max() + lum.min()), 0.15, nombre)
            # Tono dominante cercano al de la clave
            self.assertLess(np.abs(np.median(img.reshape(-1, 3), 0) - rgb).max(), 0.05, nombre)

    def test_menos_saturado_que_la_clave(self) -> None:
        img = pt.tono_sobre_tono(np.zeros((4, 4)), "#c9a66b", saturacion=0.85)
        sat = lambda c: np.ptp(c)  # noqa: E731
        self.assertLess(sat(img[0, 0]), sat(pt.hex_a_rgb("#c9a66b")))

    def test_srgb_lineal(self) -> None:
        np.testing.assert_allclose(pt.srgb_a_lineal([0.0, 1.0]), [0.0, 1.0])
        self.assertAlmostEqual(float(pt.srgb_a_lineal(0.5)), 0.2140, places=3)


if __name__ == "__main__":
    unittest.main()
