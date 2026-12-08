"""Pruebas de las láminas A4 de la propuesta de interior (04_Modelo_CAD/codigo/cabina).

Las pruebas que leen las vistas renderizadas se omiten si aún no se ha ejecutado
render_propuesta_blender.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_lamina_propuesta.py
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

RAIZ = _RP("")
RENDER = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "render"
HAY_RENDER = (RENDER / "vistas.json").exists()

sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

import distribucion as d  # noqa: E402

if HAY_RENDER:
    import lamina_propuesta as lp  # noqa: E402


@unittest.skipUnless(HAY_RENDER, "faltan las vistas renderizadas")
class TestNumeracion(unittest.TestCase):
    def test_numeros_unicos_y_consecutivos(self) -> None:
        self.assertEqual(sorted(lp.NUM.values()), list(range(1, len(lp.NUM) + 1)))

    def test_puertas_sin_numero(self) -> None:
        esperadas = {z.nombre for z in d.ZONAS if z.area is not d.Area.PUERTA}
        self.assertEqual(set(lp.NUM), esperadas)


@unittest.skipUnless(HAY_RENDER, "faltan las vistas renderizadas")
class TestVistas(unittest.TestCase):
    def test_encuadres_coherentes(self) -> None:
        for clave in ("planta_superior", "planta_principal", "planta_inferior",
                      "seccion_longitudinal"):
            m = lp.META[clave]
            w, h = m["px"]
            e = m["extent"]
            # Píxeles cuadrados: la escala horizontal y la vertical coinciden
            self.assertAlmostEqual(w / (e[1] - e[0]), h / (e[3] - e[2]), delta=1.0)

    def test_zonas_dejan_libres_los_pasillos(self) -> None:
        import shapely

        x0, x1 = lp.sb(d.X_PASILLOS[0]), lp.sb(d.X_PASILLOS[1])
        pasillo = shapely.box(x0 + 0.1, lp.R_FACHADA + 0.02, x1 - 0.1, 5.0)
        for nombre, geom, _, _ in lp.zonas_planta("principal"):
            self.assertLess(geom.intersection(pasillo).area, 1e-6, nombre)

    def test_rellenar_huecos(self) -> None:
        img = np.zeros((9, 9, 4))
        img[1:8, 1:8, 3] = 1.0
        img[3:6, 3:6, 3] = 0.0                # hueco interior
        out = lp.rellenar_huecos(img)
        self.assertTrue(np.all(out[3:6, 3:6, 3] == 1.0))
        self.assertTrue(np.all(out[0, :, 3] == 0.0))


if __name__ == "__main__":
    unittest.main()
