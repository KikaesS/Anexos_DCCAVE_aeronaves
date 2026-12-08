"""Pruebas del mapeo del interior del VC-25A sobre el 747-8I (04_Modelo_CAD/codigo/cad/af1_montaje.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_af1_montaje.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import af1_montaje as m  # noqa: E402

RAIZ = _RP("")
VENTANAS = RAIZ / "04_Modelo_CAD/modelos/boeing-747-8i/scripts/ventanas_747_8i.json"


class TestEscalas(unittest.TestCase):
    def test_base_a_escala_real(self) -> None:
        # Anchura de fuselaje del modelo base: 6.22 m -> 6.50 m reales (ACAP 747-8)
        self.assertAlmostEqual(6.22 * m.K_BASE, 6.50, delta=0.02)

    def test_cabina_assets_a_escala_real(self) -> None:
        # Anchura entre paneles laterales de los assets (6.68) -> unos 6.1-6.2 m útiles
        self.assertTrue(6.05 < 6.68 * m.S_ASSET < 6.25)

    def test_puertas_base_cercanas_al_documento(self) -> None:
        diff = m.estaciones_puertas_base() - np.array(m.dist.PUERTAS_PRINCIPAL_M)
        self.assertLess(np.abs(diff).max(), 0.25)        # con el estirado longitudinal al ACAP

    def test_longitud_acap(self) -> None:
        self.assertAlmostEqual((m.X_PROA_BASE - m.X_COLA_BASE) * m.K_X, m.L_FUSELAJE_ACAP_M, places=9)
        self.assertTrue(1.0 < m.K_X / m.K_BASE < 1.02)

    def test_puerta_superior(self) -> None:
        p = m.puerta_superior()
        self.assertAlmostEqual(p["s_borde_delantero"], 14.54, delta=0.005)
        self.assertAlmostEqual(p["s_borde_trasero"], 15.81, delta=0.005)
        self.assertLess(p["s_borde_delantero"], p["s_borde_delantero_interior"])
        self.assertLess(p["s_borde_trasero_interior"], p["s_borde_trasero"])
        self.assertAlmostEqual(p["s_centro"], 15.2, delta=0.3)   # figura 2.7.1 del ACAP, medida a escala
        self.assertLess(p["umbral_sobre_suelo_superior"][1], p["dintel_sobre_suelo_superior"][0])


class TestTransformacionEstaciones(unittest.TestCase):
    def test_puertas_documento_caen_en_puertas_base(self) -> None:
        sb = m.doc_a_base(np.array(m.dist.PUERTAS_PRINCIPAL_M))
        np.testing.assert_allclose(sb, m.estaciones_puertas_base(), atol=1e-9)

    def test_inversa(self) -> None:
        s = np.linspace(0, 66, 50)
        np.testing.assert_allclose(m.base_a_doc(m.doc_a_base(s)), s, atol=1e-9)

    def test_monotona(self) -> None:
        s = np.linspace(0, 70, 200)
        self.assertTrue(np.all(np.diff(m.doc_a_base(s)) > 0))


class TestBloques(unittest.TestCase):
    def setUp(self) -> None:
        self.tabla = m.bloques()

    def test_destinos_contiguos_sin_huecos(self) -> None:
        t = sorted((b.t0, b.t1) for b in self.tabla)
        self.assertEqual(t[0][0], 0.0)
        for (a0, a1), (b0, b1) in zip(t[:-1], t[1:]):
            self.assertAlmostEqual(a1, b0, places=9)

    def test_origenes_sin_solape(self) -> None:
        a = sorted((b.a0, b.a1) for b in self.tabla)
        for (x0, x1), (y0, y1) in zip(a[:-1], a[1:]):
            self.assertLessEqual(x1, y0 + 1e-9)

    def test_suite_conserva_escala(self) -> None:
        self.assertAlmostEqual(self.tabla[0].k, 1.0, places=6)

    def test_fin_en_cocina_trasera(self) -> None:
        fin = max(b.t1 for b in self.tabla)
        self.assertAlmostEqual(fin, float(m.doc_a_base(65.5)), places=6)

    def test_estacion_lineal_en_bloque(self) -> None:
        b = self.tabla[2]
        self.assertAlmostEqual(float(b.estacion(b.a0)), b.t0)
        self.assertAlmostEqual(float(b.estacion(b.a1)), b.t1)

    def test_cortes_unicos_y_ordenados(self) -> None:
        c = m.cortes_asset(self.tabla)
        self.assertTrue(np.all(np.diff(c) > 1e-3))
        for b in self.tabla:
            self.assertIn(b.a0, c)

    def test_zona_doc_de_bloque(self) -> None:
        conf = next(b for b in self.tabla if b.nombre == "Conferencias")
        z = m.zona_doc(0.5 * (conf.t0 + conf.t1), m.dist.Cubierta.PRINCIPAL)
        self.assertEqual(z.nombre, "Sala de conferencias")


class TestDoblePasillo(unittest.TestCase):
    R = 2.23

    def test_extremos(self) -> None:
        y = np.array([m.W_LAT_MUNDO, m.y_pasillo_mundo(), -m.W_LAT_MUNDO])
        np.testing.assert_allclose(m.mapa_doble_pasillo(y, self.R), [m.W_LAT_MUNDO, self.R, -self.R])

    def test_continua_y_monotona(self) -> None:
        y = np.linspace(-m.W_LAT_MUNDO, m.W_LAT_MUNDO, 2001)
        f = m.mapa_doble_pasillo(y, self.R)
        self.assertTrue(np.all(np.diff(f) > 0))
        self.assertLess(np.abs(np.diff(f)).max(), 0.01)

    def test_pasillos_simetricos_de_ancho_documento(self) -> None:
        cara = 2.83
        r = m.semiancho_salas(cara)
        self.assertAlmostEqual(cara - r, m.dist.ANCHO_PASILLO_M)
        self.assertGreaterEqual(cara - r, m.dist.ANCHO_PASILLO_MIN_CS25_M)

    def test_peso_entre_puertas(self) -> None:
        p = m.estaciones_puertas_base()
        self.assertEqual(float(m.peso_doble_pasillo(0.5 * (p[0] + p[-1]))), 1.0)
        self.assertEqual(float(m.peso_doble_pasillo(2.0)), 0.0)
        self.assertEqual(float(m.peso_doble_pasillo(64.0)), 0.0)
        self.assertAlmostEqual(float(m.peso_doble_pasillo(p[0])), 0.5, places=1)


class TestVentanas(unittest.TestCase):
    def test_pares_sin_cruzar_puertas(self) -> None:
        x = np.r_[np.arange(10) * 0.508, 7.0 + np.arange(4) * 0.508]
        p = m.pares_ventanas(x, 0.508)
        self.assertEqual(len(p), 5 + 2)
        self.assertTrue(np.all(np.diff(np.sort(p)) > 0.9))

    def test_sueltas_complementan_pares(self) -> None:
        x = np.r_[np.arange(7) * 0.508, 7.0 + np.arange(4) * 0.508, 12.0]
        p = m.pares_ventanas(x, 0.508)
        s = m.ventanas_sueltas(x, 0.508)
        self.assertEqual(2 * len(p) + len(s), len(x))
        np.testing.assert_allclose(sorted(s), [0.0, 12.0])

    def test_ajuste_a_pares_exacto(self) -> None:
        pares = np.array([0.0, 1.016, 2.032])
        idx, d = m.ajustar_a_pares(np.array([0.1, 1.9]), pares)
        np.testing.assert_array_equal(idx, [0, 2])
        np.testing.assert_allclose(np.array([0.1, 1.9]) + d, [0.0, 2.032])

    def test_ajuste_sin_repetir_par(self) -> None:
        idx, _ = m.ajustar_a_pares(np.array([0.0, 0.05]), np.array([0.0, 1.016]))
        self.assertEqual(len(set(idx.tolist())), 2)

    @unittest.skipUnless(VENTANAS.exists(), "falta ventanas_747_8i.json")
    def test_paso_medido_en_textura(self) -> None:
        x = np.array(json.loads(VENTANAS.read_text(encoding="utf-8"))["filas"]["principal_izquierdo"]["x"])
        d = -np.diff(x)
        paso = np.median(d[(d > 0.4) & (d < 0.6)])
        self.assertAlmostEqual(paso * m.K_BASE, m.PASO_VENTANA_REAL_M, delta=0.005)
        # El estirado longitudinal separa las ventanas en la misma proporción (0.516 m)
        self.assertAlmostEqual(paso * m.K_X, m.PASO_VENTANA_REAL_M * m.K_X / m.K_BASE, delta=0.005)


if __name__ == "__main__":
    unittest.main()
