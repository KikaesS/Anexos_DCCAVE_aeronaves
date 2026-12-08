"""Pruebas del dibujo vectorial de la propuesta de interior (04_Modelo_CAD/codigo/cabina/vectorial.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_vectorial_cabina.py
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

sys.path.insert(0, str(_RP("02_Codigo") / "cabina"))

import vectorial as vz  # noqa: E402


class TestCorte(unittest.TestCase):
    def test_interseccion_triangulo_plano(self) -> None:
        p = np.array([[[0.0, 0.0, -1.0], [1.0, 0.0, 1.0], [-1.0, 0.0, 1.0]]])
        seg = vz._interseccion_plano(p, p[..., 2], 0.0)
        self.assertEqual(seg.shape, (1, 2, 3))
        xs = sorted(seg[0, :, 0])
        np.testing.assert_allclose(xs, [-0.5, 0.5], atol=1e-12)

    def test_triangulo_sin_cruce(self) -> None:
        p = np.array([[[0.0, 0.0, 1.0], [1.0, 0.0, 2.0], [0.0, 1.0, 3.0]]])
        self.assertEqual(len(vz._interseccion_plano(p, p[..., 2], 0.0)), 0)

    def test_poche_solo_secciones_delgadas(self) -> None:
        def rect(x0, y0, x1, y1):
            esquinas = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            return [(esquinas[i], esquinas[(i + 1) % 4]) for i in range(4)]

        muro = rect(0.0, 0.0, 3.0, 0.08)           # muro de 8 cm
        recinto = rect(0.0, 1.0, 5.0, 6.0)          # recinto de 5 x 5 m
        p = vz.poligonos_corte(np.array(muro + recinto, dtype=float))
        self.assertIsNotNone(p)
        self.assertAlmostEqual(p.area, 3.0 * 0.08, places=6)


class TestContorno(unittest.TestCase):
    def test_union_de_triangulos(self) -> None:
        t = np.array([[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]], dtype=float)
        c = vz._contorno(t)
        self.assertAlmostEqual(c.area, 1.0, places=3)

    def test_triangulos_degenerados_descartados(self) -> None:
        t = np.array([[[0, 0], [1, 0], [2, 0]]], dtype=float)
        self.assertIsNone(vz._contorno(t))


@unittest.skipUnless((vz.RENDER / "geometria.npz").exists(), "falta geometria.npz")
class TestVistas(unittest.TestCase):
    def test_planta_principal_ordenada_y_con_mobiliario(self) -> None:
        obs = vz.proyectar_cache(vz.vista_planta("principal"))
        prof = [o.profundidad for o in obs]
        self.assertEqual(prof, sorted(prof, reverse=True))
        self.assertTrue(any(o.cat == "mueble" for o in obs))
        self.assertTrue(all(o.cubierta in ("piel", "principal") for o in obs))


if __name__ == "__main__":
    unittest.main()


def _anillo(r: float, n: int = 64, hueco: tuple[float, float] | None = None) -> np.ndarray:
    """Segmentos de una circunferencia; hueco = (ángulo inicial, final) sin segmentos."""
    a = np.linspace(0.0, 2 * np.pi, n + 1)
    p = np.stack([r * np.cos(a), r * np.sin(a)], axis=1)
    seg = np.stack([p[:-1], p[1:]], axis=1)
    if hueco is not None:
        m = 0.5 * (a[:-1] + a[1:])
        seg = seg[(m < hueco[0]) | (m > hueco[1])]
    return seg


class TestContinuidad(unittest.TestCase):
    """Correcciones de discontinuidades de las láminas."""

    def test_recorte_de_triangulo_por_el_plano(self) -> None:
        # Un vértice más allá del plano w = 0: queda el triángulo pequeño
        q = np.array([[[0.0, 0.0, 1.0], [1.0, 0.0, -1.0], [0.0, 1.0, -1.0]]])
        t, i = vz.recortar_triangulos(q, 0.0)
        self.assertEqual(len(t), 1)
        self.assertTrue((t[..., 2] >= -1e-12).all())
        np.testing.assert_allclose(t[0, 1], [0.5, 0.0, 0.0])
        # Dos vértices más allá: cuadrilátero en dos triángulos
        q2 = q * np.array([1.0, 1.0, -1.0])      # mismo triángulo con w cambiado de signo
        t, i = vz.recortar_triangulos(q2, 0.0)
        self.assertEqual(len(t), 2)
        self.assertTrue((i == 0).all())

    def test_recorte_conserva_area_proyectada(self) -> None:
        q = np.array([[[0.0, 0.0, -1.0], [2.0, 0.0, 1.0], [0.0, 2.0, 1.0]]])
        t, _ = vz.recortar_triangulos(q, 0.0)
        a, b = t[:, 1, :2] - t[:, 0, :2], t[:, 2, :2] - t[:, 0, :2]
        area = float(np.sum(0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])))
        self.assertAlmostEqual(area, 2.0 - 0.5, places=9)    # 2 menos el triángulo de 0.5

    def test_contorno_cerrado_salva_juntas(self) -> None:
        # Una junta de 0.2 m (puerta de carga) no impide cerrar la sección
        rec = vz.contorno_cerrado(_anillo(3.0, hueco=(0.0, 0.066)))
        self.assertIsNotNone(rec)
        self.assertAlmostEqual(rec.area, np.pi * 9, delta=0.6)
        # Un hueco de 2 m deja el contorno abierto
        self.assertIsNone(vz.contorno_cerrado(_anillo(3.0, hueco=(0.0, 0.7))))

    def test_poche_piel_de_grosor_constante(self) -> None:
        doble = np.concatenate([_anillo(3.0), _anillo(3.03, n=40)])
        poche = vz.poche_piel(doble, grosor=0.04)
        self.assertAlmostEqual(poche.area / (2 * np.pi * 3.03), 0.04, delta=0.005)

    def test_unir_piel_en_un_objeto(self) -> None:
        from shapely.geometry import box

        def ob(nombre, cat, g):
            return vz.ObjetoVista(nombre, cat, "piel", 0.0, g, np.zeros((0, 2, 2)),
                                  np.zeros((0, 2, 2)))
        obs = [ob("fuselage", "piel", box(0, 0, 10, 2).difference(box(4, 1.5, 6, 2))),
               ob("cargo1", "piel", box(4, 1.5, 6, 2)), ob("silla", "mueble", box(1, 1, 2, 2))]
        res = vz.unir_piel(obs)
        piel = [o for o in res if o.cat == "piel"]
        self.assertEqual(len(piel), 1)
        self.assertAlmostEqual(piel[0].contorno.area, 20.0, places=3)
        self.assertEqual(len(res), 2)

    def test_silueta_rectangular_y_escalera(self) -> None:
        from shapely.geometry import box
        peine = box(0, 0, 1, 2).difference(box(0.9, 0.1, 1.0, 1.9))
        self.assertAlmostEqual(vz.silueta(peine).area, 2.0, places=6)
        circulo = box(0, 0, 1, 1).buffer(0.5)
        r = vz.silueta(circulo, rectangulos=False)
        self.assertLess(r.area, circulo.minimum_rotated_rectangle.area)


class TestFormasDeLamina(unittest.TestCase):
    """Envolventes que eliminan escalones y huecos sin información."""

    def test_envolvente_rellena_recortes_laterales(self) -> None:
        from shapely.geometry import box
        piel = box(0, -3, 10, 3).difference(box(4, 1, 6, 3)).difference(box(4, -3, 6, -1))
        env = vz.envolvente_longitudinal(piel)
        self.assertAlmostEqual(env.area, 60.0 - 8.0, delta=0.5)   # solo queda el estrechamiento
        self.assertTrue(env.contains(box(1, -2.9, 3, 2.9)))

    def test_interior_sin_escalones_de_panel(self) -> None:
        # Panel lateral en dos tramos con un escalón de 5 cm y cierre en los extremos
        segs = np.array([[[0, 2.0], [5, 2.0]], [[5, 2.05], [10, 2.05]],
                         [[0, -2.0], [10, -2.0]], [[0, -2.0], [0, 2.0]],
                         [[10, -2.0], [10, 2.05]], [[5, 2.0], [5, 2.05]]])
        interior = vz.interior_corte(segs)
        self.assertLessEqual(len(interior.exterior.coords), 6)


class TestFormaSimple(unittest.TestCase):
    def test_asiento_escalonado_a_una_forma(self) -> None:
        sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
        import lamina_propuesta as lp
        from shapely.geometry import box
        escalones = box(0, 0, 0.5, 0.1).union(box(0.1, 0.1, 0.5, 0.2)).union(box(0.2, 0.2, 0.5, 0.3))
        f = lp.forma_simple(escalones)
        self.assertEqual(f.geom_type, "Polygon")
        self.assertAlmostEqual(f.area, f.convex_hull.area, places=9)   # sin escalones
        self.assertGreater(f.area, escalones.area)
