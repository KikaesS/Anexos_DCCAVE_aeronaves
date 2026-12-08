"""Pruebas de la definición en planta del interior del avión presidencial (04_Modelo_CAD/codigo/cad/af1_estructura.py).

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_af1_estructura.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import itertools
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path[:0] = [str(_RP("02_Codigo") / "cad"),
                str(_RP("02_Codigo") / "cabina")]
import af1_estructura as e  # noqa: E402

# Límites obtenidos contra la piel en el ensamblado (informe_montaje_af1.json)
LIM = e.Limites(principal=(2.0, 63.9), superior=(4.5, 22.6), inferior_proa=(8.05, 23.5),
                inferior_popa=(41.45, 54.2))
P = e.C.PRINCIPAL


def huella(c: e.Caja) -> tuple:
    return c.s0, c.s1, c.y0, c.y1


class TestTabiques(unittest.TestCase):
    def setUp(self) -> None:
        self.t = e.tabiques(LIM)

    def test_nombres_unicos(self) -> None:
        nombres = [t.nombre for t in self.t]
        self.assertEqual(len(nombres), len(set(nombres)))

    def test_salas_cerradas_con_puerta_a_cada_pasillo(self) -> None:
        for sala in e.SALAS_CERRADAS:
            fachadas = [t for t in self.t if t.tipo == "fachada" and sala in t.nombre]
            self.assertEqual(len(fachadas), 2, sala)
            self.assertEqual({np.sign(t.y0) for t in fachadas}, {1.0, -1.0})
            for t in fachadas:
                self.assertEqual(len(t.puertas), 1, t.nombre)

    def test_puertas_dentro_del_tabique(self) -> None:
        for t in self.t:
            for p in t.puertas:
                if t.tipo == "fachada":
                    self.assertTrue(t.s0 + p.ancho / 2 <= p.centro <= t.s1 - p.ancho / 2, t.nombre)
                elif not t.completo:
                    self.assertTrue(t.y0 + p.ancho / 2 <= p.centro <= t.y1 - p.ancho / 2, t.nombre)

    def test_fachadas_dejan_pasillos_libres(self) -> None:
        # Pasillo entre la fachada y el revestimiento lateral (2.83 m)
        for t in self.t:
            if t.tipo == "fachada":
                libre = e.CARA_LATERAL - abs(t.y0) - e.ESPESOR_TABIQUE / 2
                self.assertGreaterEqual(libre, 0.50, t.nombre)

    def test_mamparos_extremos_en_los_limites(self) -> None:
        d = {t.nombre: t for t in self.t}
        self.assertAlmostEqual(d["MD_Bulkhead_Forward"].s0, LIM.principal[0])
        self.assertAlmostEqual(d["MD_Bulkhead_Aft"].s0, LIM.principal[1])


class TestMonumentos(unittest.TestCase):
    def setUp(self) -> None:
        self.c = [c for c in e.cajas(LIM) if c.cubierta is P and c.tipo in ("cocina", "aseo", "armario")]
        self.t = [t for t in e.tabiques(LIM) if t.cubierta is P]

    def test_monumentos_no_se_solapan(self) -> None:
        for a, b in itertools.combinations(self.c, 2):
            self.assertFalse(e.solape_planta(a, b), (a.nombre, b.nombre))

    def test_monumentos_no_cortan_tabiques(self) -> None:
        for c in self.c:
            for t in self.t:
                self.assertFalse(e.solape_planta(huella(c), e.huella_tabique(t), margen=1e-6),
                                 (c.nombre, t.nombre))

    def test_reservas_de_paso_libres_de_monumentos(self) -> None:
        for r in e.reservas_de_paso(LIM):
            for c in self.c:
                self.assertFalse(e.solape_planta(r, c), (r.nombre, c.nombre))

    def test_cocina_trasera_ante_el_mamparo_de_popa(self) -> None:
        g = next(c for c in self.c if c.nombre == "MD_Galley_Aft")
        self.assertLessEqual(g.s1, LIM.principal[1] - e.ESPESOR_TABIQUE)


class TestEscaleras(unittest.TestCase):
    def test_caracol(self) -> None:
        pel = e.peldanos_caracol(2.6, 15, -math.pi / 2)
        self.assertEqual(len(pel), 14)
        z = [p.z_top for p in pel]
        self.assertTrue(np.all(np.diff(z) > 0))
        self.assertAlmostEqual(np.diff(z)[0], 2.6 / 15)
        self.assertLess(z[-1], 2.6)
        self.assertTrue(all(p.theta1 > p.theta0 for p in pel))

    def test_trampillas_sobre_las_escaleras_inferiores(self) -> None:
        (_, a0, a1), (_, b0, b1) = e.trampillas()
        self.assertTrue(a0 <= e.escalera_inferior_proa()[1] <= a1)
        self.assertTrue(b0 <= e.escalera_inferior_popa()[1] <= b1)


class TestGeometria(unittest.TestCase):
    def test_rect_redondeado(self) -> None:
        c = e.rect_redondeado(1.0, 0.6, 0.1)
        np.testing.assert_allclose(c.min(axis=0), (-0.5, -0.3), atol=1e-12)
        np.testing.assert_allclose(c.max(axis=0), (0.5, 0.3), atol=1e-12)
        # Sentido antihorario: área con signo positiva
        x, y = c[:, 0], c[:, 1]
        area = 0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)
        self.assertGreater(area, 0.0)
        self.assertAlmostEqual(area, 0.6 - (4 - math.pi) * 0.01, delta=2e-3)

    def test_encajar_sin_obstaculos(self) -> None:
        d = e.encajar(np.array([0.9, 0.0]), np.array([1.4, 0.5]), np.array([0.0, 0.0]),
                      np.array([1.0, 1.0]), np.empty((0, 4)))
        np.testing.assert_allclose(d, (-0.4, 0.0), atol=1e-9)

    def test_encajar_esquiva_obstaculo(self) -> None:
        d = e.encajar(np.array([0.0, 0.0]), np.array([0.5, 0.5]), np.array([0.0, 0.0]),
                      np.array([2.0, 2.0]), np.array([[0.0, 0.6, 0.0, 0.6]]))
        lo = np.array([0.0, 0.0]) + d
        self.assertFalse(e.solape_planta((lo[0], lo[0] + 0.5, lo[1], lo[1] + 0.5), (0.0, 0.6, 0.0, 0.6)))
        self.assertAlmostEqual(float(np.hypot(*d)), 0.6, delta=0.051)

    def test_encajar_imposible(self) -> None:
        self.assertIsNone(e.encajar(np.array([0.0, 0.0]), np.array([2.0, 0.5]), np.array([0.0, 0.0]),
                                    np.array([1.0, 1.0]), np.empty((0, 4))))

    def test_salas_con_mobiliario_de_diseno(self) -> None:
        for sala in ("Suite presidencial", "Despacho presidencial", "Sala de conferencias"):
            self.assertNotIn(sala, e.SALAS_CON_MOBILIARIO_VC25A)


class TestModelosExternos(unittest.TestCase):
    """Los modelos que usa el montaje existen y constan en el registro de licencias."""

    EXTERNOS = _RP("") / "04_Modelo_CAD/modelos/interior/modelos_externos"
    SCRIPT = _RP("02_Codigo") / "cad/ensamblar_interior_af1.py"

    def rutas(self) -> list[str]:
        import re
        return re.findall(r'^\s+"\w+": \("([^"]+)"', self.SCRIPT.read_text(encoding="utf-8"), re.M)

    def test_ficheros_presentes(self) -> None:
        rutas = self.rutas()
        self.assertGreaterEqual(len(rutas), 9)
        for r in rutas:
            self.assertTrue((self.EXTERNOS / r).is_file(), r)

    def test_licencias_registradas(self) -> None:
        texto = (self.EXTERNOS / "LICENCIAS.md").read_text(encoding="utf-8")
        for r in self.rutas():
            self.assertIn(f"`{r.split('/')[0]}`", texto, r)


class TestTexturasAmbientCG(unittest.TestCase):
    """Cada textura de ambientCG que citan los scripts de cad/ está descargada y registrada en LICENCIAS.md."""

    CAD = _RP("02_Codigo") / "cad"
    EXTERNOS = _RP("") / "04_Modelo_CAD/modelos/interior/modelos_externos"

    def test_texturas(self) -> None:
        import re
        nombres = set()
        for f in self.CAD.glob("*.py"):
            nombres |= set(re.findall(r'"((?:Fabric|Marble|Metal|Plastic|Rubber)\d{3}[A-C]?)"', f.read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(nombres), 8)
        licencias = (self.EXTERNOS / "LICENCIAS.md").read_text(encoding="utf-8")
        for n in sorted(nombres):
            d = self.EXTERNOS / f"acg_{n}"
            self.assertTrue((d / f"{n}_1K-JPG_NormalGL.jpg").is_file(), n)
            self.assertIn(f"`acg_{n}`", licencias, n)


if __name__ == "__main__":
    unittest.main()
