"""Pruebas de la geometría paramétrica del aseo (04_Modelo_CAD/codigo/cad/aseo_geometria.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_aseo_geometria.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import aseo_geometria as g  # noqa: E402

C = g.Cotas()


class TestMallas(unittest.TestCase):
    """Cada pieza es una variedad cerrada, orientada y con normales hacia fuera."""

    PIEZAS = {
        "taza": (g.taza, 2), "asiento": (g.asiento, 0), "tapa": (g.tapa, 2), "lavabo": (g.lavabo, 2),
        "cortador": (g.cortador_lavabo, 2),
        "revestimiento": (lambda c: g.prisma(g.seccion_revestimiento(c), 0.0, c.largo, "x"), 2),
        "mamparo_puerta": (lambda c: g.prisma(g.seccion_mamparo(c, hueco=(-0.06, 0.46, 1.88)), 0.0, 0.02, "x"), 2),
    }

    def test_cerradas_y_orientadas(self) -> None:
        for nombre, (f, chi) in self.PIEZAS.items():
            v, caras = f(C)
            self.assertTrue(g.es_cerrada_y_coherente(caras), nombre)
            self.assertEqual(g.euler(v, caras), chi, nombre)
            self.assertGreater(g.volumen(v, caras), 0.0, nombre)

    def test_volumen_cilindro(self) -> None:
        v, f = g.cilindro((0, 0, 0), (0.3, 0.4, 0.0), 0.1, n=256)
        self.assertAlmostEqual(g.volumen(v, f), math.pi * 0.01 * 0.5, delta=1e-4)

    def test_volumen_prisma(self) -> None:
        cuadrado = np.array(((0, 0), (2, 0), (2, 1), (0, 1)), float)
        v, f = g.prisma(cuadrado, 0.0, 3.0, "y")
        self.assertAlmostEqual(g.volumen(v, f), 6.0)


class TestContornos(unittest.TestCase):
    def test_contorno_taza(self) -> None:
        p = g.contorno_taza(0.25, 0.175, 128)
        np.testing.assert_allclose(p[:, 0].min(), -0.25, atol=1e-12)
        np.testing.assert_allclose(p[:, 0].max(), 0.25, atol=1e-12)
        self.assertAlmostEqual(np.abs(p[:, 1]).max(), 0.175, delta=1e-3)
        area = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
        self.assertGreater(area, math.pi * 0.25 * 0.175 * 0.9)  # trasera más llena que una elipse

    def test_perfil_redondeado(self) -> None:
        p = g.perfil_redondeado(0.07, 0.022, 0.009)
        np.testing.assert_allclose(p.min(0), (-0.035, -0.011), atol=1e-12)
        np.testing.assert_allclose(p.max(0), (0.035, 0.011), atol=1e-12)

    def test_pared_curva(self) -> None:
        self.assertAlmostEqual(float(g.y_pared(C.z_ecuador, C)), C.y_pared)
        z = np.linspace(0.0, C.alto, 50)
        self.assertTrue(np.all(g.y_pared(z, C) >= C.y_pared - 1e-12))


class TestEncaje(unittest.TestCase):
    """Relaciones entre piezas: apoyos, holguras y ausencia de interferencias groseras."""

    def test_tapa_apoya_en_el_carenado(self) -> None:
        psi = g.angulo_tapa(C)
        self.assertGreater(psi, math.pi / 2)
        self.assertLess(psi, math.radians(110))
        v, _ = g.tapa(C)
        bajo = v[v[:, 2] < C.z_carenado]
        self.assertGreaterEqual(bajo[:, 0].min(), C.x_carenado - 1e-6)

    def test_asiento_sobre_la_taza(self) -> None:
        vt, _ = g.taza(C)
        va, _ = g.asiento(C)
        self.assertAlmostEqual(vt[:, 2].max(), C.z_borde)
        self.assertGreater(va[:, 2].min(), C.z_borde)
        self.assertGreater(va[:, 0].min(), C.x_carenado)

    def test_inodoro_colocado_dentro_del_modulo(self) -> None:
        for pieza in (g.taza, g.asiento, g.tapa):
            v = g.colocar_inodoro(pieza(C)[0], C)
            self.assertGreater(v[:, 0].min(), C.x_mueble)
            self.assertLess(v[:, 0].max(), C.largo)
            self.assertGreater(v[:, 1].min(), float(g.y_pared(C.z_borde, C)))
            self.assertLess(v[:, 1].max(), C.y_int)

    def test_colocar_inodoro_es_giro(self) -> None:
        p = np.array(((0.0, C.y_taza, 0.0), (1.0, C.y_taza, 0.0), (0.0, C.y_taza + 1.0, 0.0)))
        q = g.colocar_inodoro(p, C)
        np.testing.assert_allclose(q[0], (C.x_inodoro, C.y_apoyo, 0.0))
        np.testing.assert_allclose(q[1] - q[0], (0.0, 1.0, 0.0))
        np.testing.assert_allclose(q[2] - q[0], (-1.0, 0.0, 0.0))

    def test_lavabo_dentro_de_la_encimera(self) -> None:
        v, _ = g.lavabo(C)
        self.assertGreater(v[:, 0].min(), 0.012)
        self.assertLess(v[:, 0].max(), C.x_mueble)
        self.assertLess(v[:, 1].max(), C.y_int - 0.012)
        self.assertGreater(v[:, 2].min(), 0.0)



class TestModuloEnCaja(unittest.TestCase):
    """Cotas de los módulos de paredes planas que se colocan en las cajas del ensamblado."""

    def test_ocupa_la_caja(self) -> None:
        for fondo, ancho in ((1.25, 1.16), (2.15, 1.49)):
            k = g.Cotas.para_caja(fondo, ancho, 2.5)
            self.assertFalse(k.curva)
            self.assertAlmostEqual(k.fondo_total, fondo)
            self.assertAlmostEqual(k.y_int + k.espesor - (k.y_pared - k.espesor), ancho)
            self.assertAlmostEqual(float(g.y_pared(1.0, k)), k.y_pared)
            y0, y1 = k.puerta_y
            self.assertGreater(y0, k.y_pared)
            self.assertLess(y1, k.y_int)

    def test_piezas_dentro_del_modulo_plano(self) -> None:
        k = g.Cotas.para_caja(1.25, 1.16, 2.5)
        for pieza in (g.taza, g.asiento, g.tapa):
            v = g.colocar_inodoro(pieza(k)[0], k)
            self.assertGreater(v[:, 0].min(), k.x_mueble)
            self.assertLess(v[:, 0].max(), k.largo)
            self.assertGreaterEqual(v[:, 1].min(), k.y_pared)
        v, _ = g.lavabo(k)
        self.assertLess(v[:, 1].max(), k.y_int)

    def test_caja_demasiado_pequena(self) -> None:
        with self.assertRaises(ValueError):
            g.Cotas.para_caja(0.9, 1.0, 2.5)


if __name__ == "__main__":
    unittest.main()
