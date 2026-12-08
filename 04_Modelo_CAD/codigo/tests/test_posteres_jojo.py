"""Pruebas de 04_Modelo_CAD/codigo/cad/posteres_jojo.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_posteres_jojo.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import posteres_jojo as pj  # noqa: E402


def _imagen(w: int, h: int, color=(200, 30, 120)) -> Image.Image:
    return Image.fromarray(np.full((h, w, 3), color, np.uint8))


class TestFormato(unittest.TestCase):
    def test_orientacion(self) -> None:
        self.assertEqual(pj.formato(700, 1000), pj.VERTICAL)
        self.assertEqual(pj.formato(1710, 900), pj.APAISADO)


class TestEncajar(unittest.TestCase):
    def test_recorte_si_proporcion_parecida(self) -> None:
        out = pj.encajar(_imagen(700, 1000), pj.VERTICAL)          # 0.70 frente a 0.667
        self.assertEqual(out.size, pj.VERTICAL)
        a = np.asarray(out)
        self.assertTrue(np.all(a == (200, 30, 120)))               # sin paspartú

    def test_paspartu_si_proporcion_distinta(self) -> None:
        out = pj.encajar(_imagen(1710, 900), pj.APAISADO)          # 1.90 frente a 1.50
        self.assertEqual(out.size, pj.APAISADO)
        a = np.asarray(out)
        np.testing.assert_array_equal(a[0, 450], pj.FONDO)         # franja superior negra
        np.testing.assert_array_equal(a[300, 450], (200, 30, 120))
        np.testing.assert_array_equal(a[300, 0], (200, 30, 120))   # ocupa todo el ancho


class TestPreparar(unittest.TestCase):
    def test_convierte_y_limpia(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            origen, salida = Path(d, "o"), Path(d, "s")
            origen.mkdir()
            salida.mkdir()
            (salida / "Deco_Poster_viejo.png").write_bytes(b"x")
            _imagen(300, 450).save(origen / "01_a.png")
            _imagen(400, 300).save(origen / "02_b.webp")
            (origen / "notas.txt").write_text("no es imagen")
            rutas = pj.preparar(origen, salida)
            self.assertEqual([r.name for r in rutas], ["Deco_Poster_01_a.png", "Deco_Poster_02_b.png"])
            self.assertFalse((salida / "Deco_Poster_viejo.png").exists())
            self.assertEqual(Image.open(rutas[1]).size, pj.APAISADO)


if __name__ == "__main__":
    unittest.main()
