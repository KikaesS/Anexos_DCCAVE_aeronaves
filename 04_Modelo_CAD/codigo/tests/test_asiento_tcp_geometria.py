"""Pruebas de la geometría del asiento plegable de tripulante (04_Modelo_CAD/codigo/cad/asiento_tcp_geometria.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_asiento_tcp_geometria.py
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
import asiento_tcp_geometria as tg  # noqa: E402

C = tg.Cotas()


class TestPiezas(unittest.TestCase):
    def test_cerradas_y_orientadas(self) -> None:
        for nombre, (v, f) in {"arnes": tg.arnes(C), "hebilla": tg.hebilla(C),
                               "escuadra": ag.prisma(tg.escuadra(C), 0.212, 0.222, "y")}.items():
            self.assertTrue(ag.es_cerrada_y_coherente(f), nombre)
            self.assertGreater(ag.volumen(v, f), 0.0, nombre)

    def test_cinta(self) -> None:
        v, f = tg.cinta((0, 0, 0), (0, 0, 1), (1, 0, 0), 0.05, 0.004)
        self.assertAlmostEqual(ag.volumen(v, f), 0.05 * 0.004)
        np.testing.assert_allclose(v[:, 0].min(), 0.0, atol=1e-12)    # apoyada sobre la cara, hacia +x


class TestDisposicion(unittest.TestCase):
    def test_dentro_de_la_huella(self) -> None:
        v, _ = tg.arnes(C)
        for p in (v, tg.hebilla(C)[0]):
            self.assertGreaterEqual(p[:, 0].min(), 0.0)
            self.assertLessEqual(p[:, 0].max(), C.fondo)
            self.assertLessEqual(np.abs(p[:, 1]).max(), C.ancho / 2)
        self.assertLessEqual(C.y_rail + C.seccion_rail / 2, C.ancho / 2)

    def test_arnes_sobre_respaldo_y_cojin(self) -> None:
        v, _ = tg.arnes(C)
        self.assertGreater(v[:, 2].min(), C.z_cojin)
        self.assertGreater(v[v[:, 2] > C.respaldo_z[0] + 0.05][:, 0].min(), C.respaldo_x[1])

    def test_piezas_no_se_cruzan(self) -> None:
        self.assertLessEqual(C.semiancho_asiento, C.y_escuadra[0])
        self.assertLessEqual(C.semiancho_respaldo, C.y_rail - C.seccion_rail / 2)
        self.assertLess(C.caja_z[1], C.z_bandeja[0])
        self.assertLess(C.respaldo_z[1], C.cabezal_z[0])
        self.assertGreaterEqual(C.respaldo_x[0], C.seccion_rail)


class TestAtlas(unittest.TestCase):
    """Texturas tomadas de los asientos de pasajero: ficheros presentes y regiones dentro del atlas."""

    ATLAS = _RP("") / "04_Modelo_CAD/modelos/interior/modelos_externos/ojv_asiento_business"

    def test_ficheros(self) -> None:
        for f in ("atlas_color.png", "atlas_normal.png"):
            self.assertTrue((self.ATLAS / f).is_file(), f)

    def test_regiones(self) -> None:
        for nombre, (x0, y0, x1, y1) in tg.REGIONES.items():
            self.assertTrue(0 <= x0 < x1 <= tg.LADO_ATLAS and 0 <= y0 < y1 <= tg.LADO_ATLAS, nombre)
        self.assertTrue(set(tg.PIEZA_REGION.values()) <= set(tg.REGIONES))


if __name__ == "__main__":
    unittest.main()
