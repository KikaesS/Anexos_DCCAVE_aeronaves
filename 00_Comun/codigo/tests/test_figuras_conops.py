"""Pruebas de las figuras del capítulo de definición de la misión (00_Comun/codigo/figuras).

Ejecución desde la raíz del proyecto:
    python -m unittest discover -s 00_Comun/codigo/tests -v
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

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))

import fig_amenazas_fases as fa  # noqa: E402
import fig_hemp as fh  # noqa: E402
import fig_perfiles_mision as fp  # noqa: E402


class TestFormaOndaE1(unittest.TestCase):
    """La forma de onda E1 debe cumplir los parámetros de la IEC 61000-2-9."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.par = fh.parametros_e1()

    def test_pico_50_kV_m(self) -> None:
        self.assertAlmostEqual(self.par.pico, 50e3, delta=0.01 * 50e3)

    def test_tiempo_subida_2_5_ns(self) -> None:
        # Tolerancia de la norma: 2.5 ± 0.5 ns
        self.assertAlmostEqual(self.par.subida_10_90, 2.5e-9, delta=0.5e-9)

    def test_anchura_media_altura_23_ns(self) -> None:
        # Tolerancia de la norma: 23 ± 5 ns
        self.assertAlmostEqual(self.par.fwhm, 23e-9, delta=5e-9)

    def test_pico_hacia_5_ns(self) -> None:
        self.assertAlmostEqual(self.par.instante_pico, 5e-9, delta=1e-9)

    def test_campo_nulo_en_t0(self) -> None:
        self.assertAlmostEqual(float(fh.campo_e1(np.array([0.0]))[0]), 0.0)

    def test_e2_orden_100_V_m(self) -> None:
        e = fh.campo_e2(np.array([1e-6, 1e-4]))
        self.assertTrue(np.all((e > 80.0) & (e <= 100.0)))


class TestMatrizAmenazas(unittest.TestCase):
    """Coherencia de los datos de la figura de amenazas por fase."""

    def test_dimensiones(self) -> None:
        self.assertEqual(fa.EXPOSICION.shape, (len(fa.AMENAZAS), len(fa.FASES)))

    def test_niveles_validos(self) -> None:
        self.assertTrue(np.all((fa.EXPOSICION >= 0) & (fa.EXPOSICION <= 3)))
        self.assertEqual(len(fa.NIVELES), len(fa.COLORES_NIVEL))

    def test_perfil_ordenado_y_en_tierra_en_los_extremos(self) -> None:
        self.assertTrue(np.all(np.diff(fa.PERFIL_X) > 0))
        self.assertEqual(fa.PERFIL_X[0], 0.0)
        self.assertEqual(fa.PERFIL_X[-1], len(fa.FASES))
        self.assertEqual(fa.PERFIL_Z[0], 0.0)
        self.assertEqual(fa.PERFIL_Z[-1], 0.0)

    def test_crucero_por_encima_del_alcance_manpads(self) -> None:
        en_crucero = (fa.PERFIL_X >= 3.0) & (fa.PERFIL_X <= 5.0)
        self.assertTrue(np.all(fa.PERFIL_Z[en_crucero] > fa.ALCANCE_MANPADS_KM))


class TestGeneracion(unittest.TestCase):
    """Las figuras se generan en SVG y PNG."""

    def test_ficheros(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for modulo, nombre in ((fh, "hemp.svg"), (fa, "amenazas.svg")):
                ruta = modulo.generar(Path(tmp) / nombre)
                with self.subTest(figura=nombre):
                    self.assertTrue(ruta.exists())
                    self.assertTrue(ruta.with_suffix(".png").exists())
                    self.assertGreater(ruta.stat().st_size, 10_000)


if __name__ == "__main__":
    unittest.main()


class TestPerfilesMision(unittest.TestCase):
    """Coherencia de los perfiles esquemáticos de las misiones de diseño."""

    def test_dimensiones(self) -> None:
        for p in (fp.MD1, fp.MD2):
            self.assertEqual(len(p.x), len(p.h_ft))
            self.assertEqual(len(p.segmentos), len(p.estaciones) - 1)

    def test_abscisa_creciente(self) -> None:
        for p in (fp.MD1, fp.MD2):
            self.assertTrue(np.all(np.diff(p.x) > 0))

    def test_estaciones_ordenadas_y_extremos(self) -> None:
        for p in (fp.MD1, fp.MD2):
            self.assertEqual(p.estaciones[0], 0)
            self.assertEqual(p.estaciones[-1], len(p.x) - 1)
            self.assertTrue(np.all(np.diff(p.estaciones) > 0))

    def test_empieza_y_acaba_en_tierra(self) -> None:
        for p in (fp.MD1, fp.MD2):
            self.assertEqual(p.h_ft[0], 0)
            self.assertEqual(p.h_ft[-1], 0)

    def test_punto_p_en_crucero(self) -> None:
        # P debe estar entre el inicio y el fin del crucero de la MD-1
        x_ini, x_fin = fp.MD1.x[fp.MD1.estaciones[2]], fp.MD1.x[fp.MD1.estaciones[3]]
        self.assertTrue(x_ini < fp.X_P_MD1 < x_fin)
        self.assertGreater(fp.altitud_p_ft(), 30_000)

    def test_ramas_enlazan_con_md2(self) -> None:
        # La rama A termina en el inicio de la órbita (estación 2) y la rama B en el
        # inicio del despegue tras repostar (estación 0)
        self.assertEqual(fp.RAMA_A_X[-1], fp.MD2.x[fp.MD2.estaciones[2]])
        self.assertEqual(fp.RAMA_B_X[-1], fp.MD2.x[fp.MD2.estaciones[0]])
        self.assertEqual(fp.RAMA_B_H_FT[-1], 0)

    def test_genera_svg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            salida = fp.generar(Path(tmp) / "perfiles.svg")
            self.assertTrue(salida.exists())
            self.assertTrue(salida.with_suffix(".png").exists())


class TestExportarEditables(unittest.TestCase):
    """Las copias editables deben conservar el texto como elementos <text>."""

    def test_svg_con_texto(self) -> None:
        import exportar_editables as ee
        with tempfile.TemporaryDirectory() as tmp:
            salidas = ee.exportar(Path(tmp))
            self.assertEqual(len(salidas), len(ee.MODULOS) + len(ee.fig_perfiles_mision.PANELES))
            for s in salidas:
                svg = s.read_text(encoding="utf-8")
                self.assertIn("<text", svg)
                self.assertNotIn('<text style=', svg)
                self.assertNotIn("DejaVu", svg)
                self.assertIn('font-family="Times New Roman"', svg)
                self.assertFalse(s.with_suffix(".png").exists())


class TestDiagramaModos(unittest.TestCase):
    """El diagrama de modos debe ser un SVG válido con un grupo por modo y por transición."""

    def test_svg_valido_y_grupos(self) -> None:
        import xml.etree.ElementTree as ET
        import fig_modos_operacion as fm
        raiz = ET.fromstring(fm.construir_svg())
        ids = {e.get("id") for e in raiz.iter() if e.get("id")}
        for clave in fm.MODOS:
            self.assertIn(f"modo_{clave}", ids)
        for t in fm.TRANSICIONES:
            self.assertIn(f"transicion_{t.clave}", ids)

    def test_cajas_dentro_del_lienzo(self) -> None:
        import fig_modos_operacion as fm
        for m in fm.MODOS.values():
            self.assertTrue(0 <= m.x and m.x + fm.W_CAJA <= fm.ANCHO)
            self.assertTrue(0 <= m.y and m.y + fm.H_CAJA <= fm.ALTO)

    def test_texto_editable(self) -> None:
        import fig_modos_operacion as fm
        svg = fm.construir_svg()
        self.assertIn('font-family="Times New Roman"', svg)
        self.assertIn("<text", svg)


class TestFigurasSvgEditables(unittest.TestCase):
    """Figuras SVG escritas a mano: amenazas, nodo C2."""

    def test_amenazas_coherentes_con_datos(self) -> None:
        import xml.etree.ElementTree as ET
        import fig_amenazas_editable as fe
        self.assertEqual(len(fe.ROTULOS), len(fa.AMENAZAS))
        self.assertNotIn("Defensa aérea de largo alcance", fa.AMENAZAS)
        self.assertTrue(fa.FASES[0].startswith("Preparación"))
        raiz = ET.fromstring(fe.construir_svg())
        ids = {e.get("id") for e in raiz.iter() if e.get("id")}
        for i in range(len(fe.ROTULOS)):
            self.assertIn(f"fila_{i + 1}", ids)
        self.assertIn("grupo_HEMP", ids)

    def test_nodo_c2_sin_enlace_directo_a_submarinos(self) -> None:
        import fig_nodo_c2 as fc
        destinos_aeronave = {e[2] for e in fc.ENLACES if e[0] == "aeronave"}
        self.assertNotIn("submarinos", destinos_aeronave)
        self.assertIn(("e6b", "submarinos"), {(e[0], e[2]) for e in fc.ENLACES})

    def test_nodos_c2_dentro_del_lienzo(self) -> None:
        import fig_nodo_c2 as fc
        for n in fc.NODOS.values():
            self.assertTrue(0 <= n.x and n.x + n.w <= fc.ANCHO)
            self.assertTrue(0 <= n.y and n.y + n.h <= fc.ALTO)


class TestDistanciasMD1(unittest.TestCase):
    """Las distancias del mapa deben coincidir con las del texto (≈ 5910 y ≈ 33 nm)."""

    def test_distancias(self) -> None:
        import fig_ruta_md1 as fr
        self.assertEqual(fr.redondeo_10(fr.distancia_nm(fr.KADW, fr.RJTT)), 5910)
        self.assertEqual(round(fr.distancia_nm(fr.RJTT, fr.RJAA)), 33)

    def test_geodesica_extremos(self) -> None:
        import fig_ruta_md1 as fr
        lon, lat = fr.geodesica(fr.KADW, fr.RJTT, 10)
        self.assertAlmostEqual(lon[0], fr.KADW.lon)
        self.assertAlmostEqual(lat[-1], fr.RJTT.lat)
        self.assertEqual(len(lon), 12)


class TestRutaMD1(unittest.TestCase):
    """La ruta de la MD-1 debe evitar el territorio ruso y medir unas 5980 nm."""

    @classmethod
    def setUpClass(cls) -> None:
        import fig_ruta_md1 as fr
        cls.fr = fr

    def test_extremos(self) -> None:
        self.assertEqual(self.fr.RUTA_MD1[0], self.fr.KADW)
        self.assertEqual(self.fr.RUTA_MD1[-1], self.fr.RJTT)

    def test_longitud(self) -> None:
        d = self.fr.distancia_ruta_nm()
        self.assertAlmostEqual(d, 5975.0, delta=10.0)
        # El rodeo frente a la ortodrómica es pequeño
        self.assertLess(d / self.fr.distancia_nm(self.fr.KADW, self.fr.RJTT), 1.02)

    def test_alejada_de_rusia(self) -> None:
        # Puntos costeros rusos próximos a la ortodrómica (lon, lat)
        rusia = ((166.0, 55.2), (167.7, 54.7), (158.65, 53.0), (156.7, 50.9),
                 (152.2, 46.9), (148.8, 45.5), (146.7, 43.8), (-173.2, 64.4),
                 (177.5, 64.7))
        lon, lat = self.fr.trazado_ruta()
        for lo, la in rusia:
            _, _, d = self.fr.GEOD.inv(np.full(lon.shape, lo), np.full(lat.shape, la), lon, lat)
            with self.subTest(punto=(lo, la)):
                self.assertGreater(d.min() / self.fr.NM_EN_M, 150.0)
