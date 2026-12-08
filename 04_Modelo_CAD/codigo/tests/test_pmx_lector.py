"""Pruebas de 04_Modelo_CAD/codigo/cad/pmx_lector.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_pmx_lector.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import pmx_lector as pl  # noqa: E402

RAIZ = _RP("")
MIH = RAIZ / "04_Modelo_CAD/modelos/interior/modelos_externos/mmd_deco_made_in_heaven/modelo.pmx"


def _txt(s: str) -> bytes:
    b = s.encode("utf-16-le")
    return struct.pack("<i", len(b)) + b


def _pmx_minimo() -> bytes:
    """Dos triángulos con dos materiales; un vértice con cada tipo de pesos BDEF1, BDEF2, BDEF4 y SDEF."""
    out = b"PMX " + struct.pack("<f", 2.0) + bytes([8, 0, 1, 1, 1, 1, 1, 1, 1])
    out += _txt("prueba") + _txt("test") + _txt("comentario") + _txt("comment")
    verts = [((0, 0, 0), (0.0, 0.0), 0), ((1, 0, 0), (1.0, 0.0), 1), ((0, 1, 0), (0.0, 1.0), 2),
             ((0, 0, 1), (0.5, 0.25), 3)]
    out += struct.pack("<i", len(verts))
    for p, uv, tipo in verts:
        out += struct.pack("<3f3f2f", *p, 0, 0, 1, *uv) + struct.pack("<4f", 9, 9, 9, 9)   # 1 UV extra
        out += bytes([tipo]) + {0: struct.pack("<b", 0), 1: struct.pack("<bbf", 0, 1, 0.5),
                                 2: struct.pack("<bbbb4f", 0, 1, 2, 3, 0.25, 0.25, 0.25, 0.25),
                                 3: struct.pack("<bbf9f", 0, 1, 0.5, *range(9))}[tipo]
        out += struct.pack("<f", 1.0)
    caras = [0, 1, 2, 0, 2, 3]
    out += struct.pack("<i", len(caras)) + bytes(caras)
    out += struct.pack("<i", 1) + _txt("tex\\cuerpo.png")
    out += struct.pack("<i", 2)
    for nom, tex, toon_propio in (("piel", 0, True), ("ojos", -1, False)):
        out += _txt(nom) + _txt(nom) + struct.pack("<4f", 1, 0.5, 0.25, 1) + bytes(12 + 4 + 12 + 1 + 16 + 4)
        out += struct.pack("<bb", tex, -1) + bytes([0])
        out += bytes([0]) + struct.pack("<b", -1) if toon_propio else bytes([1, 3])
        out += _txt("") + struct.pack("<i", 3)
    return out


class TestPMXMinimo(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.ruta = Path(self.dir.name, "m.pmx")
        self.ruta.write_bytes(_pmx_minimo())
        self.mod = pl.leer_pmx(self.ruta)

    def tearDown(self) -> None:
        self.dir.cleanup()

    def test_cabecera_y_geometria(self) -> None:
        self.assertEqual(self.mod.nombre, "prueba")
        self.assertEqual(self.mod.comentario, "comentario")
        np.testing.assert_allclose(self.mod.vertices[2], (0, 0, 1))          # y_PMX → z
        np.testing.assert_allclose(self.mod.vertices[3], (0, 1, 0))
        np.testing.assert_allclose(self.mod.uv[2], (0, 0))                   # v invertida
        np.testing.assert_array_equal(self.mod.caras, [[2, 1, 0], [3, 2, 0]])  # sentido invertido

    def test_materiales(self) -> None:
        a, b = self.mod.materiales
        self.assertEqual(a.textura, self.ruta.parent / "tex/cuerpo.png")
        self.assertIsNone(b.textura)
        self.assertEqual(self.mod.caras_de_material().tolist(), [0, 1])

    def test_no_pmx(self) -> None:
        p = Path(self.dir.name, "x.pmx")
        p.write_bytes(b"PMD xxxxxxxx")
        with self.assertRaises(ValueError):
            pl.leer_pmx(p)


@unittest.skipUnless(MIH.exists(), "modelo de Made in Heaven no disponible")
class TestMadeInHeaven(unittest.TestCase):
    def test_lectura(self) -> None:
        mod = pl.leer_pmx(MIH)
        self.assertEqual(len(mod.caras), sum(m.n_caras for m in mod.materiales))
        self.assertTrue(np.all((mod.caras >= 0) & (mod.caras < len(mod.vertices))))
        alto = np.ptp(mod.vertices[:, 2])
        self.assertGreater(alto, max(np.ptp(mod.vertices[:, 0]), np.ptp(mod.vertices[:, 1])) * 0.5)
        self.assertTrue(any(m.textura is not None and m.textura.exists() for m in mod.materiales))

    def test_pose_vpd(self) -> None:
        mod = pl.leer_pmx(MIH)
        pose = pl.leer_vpd(MIH.parent / "pose.vpd")
        self.assertTrue(all(h in {b.nombre for b in mod.huesos} for h in pose))
        np.testing.assert_allclose(pl.posar(mod, {}), mod.vertices, atol=1e-9)        # pose vacía: reposo
        V = pl.posar(mod, pose)
        self.assertEqual(V.shape, mod.vertices.shape)
        self.assertGreater(np.abs(V - mod.vertices).max(), 0.5)


class TestPosar(unittest.TestCase):
    def test_giro_de_un_hueso_hijo(self) -> None:
        """Brazo horizontal (hueso 1, hijo del 0) girado 90° alrededor del eje y del PMX: baja en vertical."""
        huesos = [pl.HuesoPMX("raiz", np.zeros(3), -1), pl.HuesoPMX("brazo", np.array((1.0, 0, 1.0)), 0)]
        V = np.array(((2.0, 0, 1.0), (0.0, 0, 0)))
        mod = pl.ModeloPMX("t", "", V, np.zeros((2, 2)), np.zeros((0, 3), int), [], huesos,
                           np.array(((1, -1, -1, -1), (0, -1, -1, -1))), np.array(((1.0, 0, 0, 0), (1.0, 0, 0, 0))))
        s = np.sqrt(0.5)
        # Eje y del PMX = eje z de Blender: giro en el plano horizontal x–y de Blender
        out = pl.posar(mod, {"brazo": (np.zeros(3), np.array((0.0, s, 0.0, s)))})
        np.testing.assert_allclose(out[1], V[1])
        self.assertAlmostEqual(np.linalg.norm(out[0] - (1.0, 0, 1.0)), 1.0)
        self.assertAlmostEqual(out[0][2], 1.0)                                         # sigue a la misma altura
        self.assertAlmostEqual(abs(out[0][1]), 1.0)


if __name__ == "__main__":
    unittest.main()
