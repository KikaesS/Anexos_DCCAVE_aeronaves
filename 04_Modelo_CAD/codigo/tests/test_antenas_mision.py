"""Pruebas de 04_Modelo_CAD/codigo/cad/antenas_mision.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_antenas_mision.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import antenas_mision as am  # noqa: E402
import radomo_dorsal as rd  # noqa: E402


class TestTerminales(unittest.TestCase):
    def test_caben_en_el_radomo(self) -> None:
        for t in am.TERMINALES:
            self.assertGreaterEqual(am.holgura_min(t), am.HOLGURA_M, t.nombre)

    def test_en_tandem_sin_solape(self) -> None:
        a, k = am.TERMINALES
        self.assertLess(am.puntos(a)[:, 0].max(), am.puntos(k)[:, 0].min())
        for t in am.TERMINALES:
            P = am.puntos(t)
            self.assertGreater(P[:, 0].min(), rd.S_DOC[0])
            self.assertLess(P[:, 0].max(), rd.S_DOC[1])
            self.assertGreaterEqual(P[:, 2].min(), 0.0)              # sobre la piel

    def test_envolvente(self) -> None:
        s_max = rd.S_DOC[0] + rd.U_MAX * (rd.S_DOC[1] - rd.S_DOC[0])
        self.assertAlmostEqual(am.envolvente(s_max, 0.0), rd.ALTO_M, places=4)
        self.assertEqual(am.envolvente(s_max, rd.ANCHO_M), 0.0)
        self.assertEqual(am.envolvente(rd.S_DOC[0] - 1.0, 0.0), 0.0)


class TestPalas(unittest.TestCase):
    def test_reconocimiento(self) -> None:
        self.assertEqual(am.pala_de(17.30), (True, None))             # bajo el radomo: se elimina
        self.assertEqual(am.pala_de(48.20), (True, "Antena_VHF_Dorsal_1"))
        self.assertEqual(am.pala_de(30.0), (False, None))

    def test_nombres(self) -> None:
        nombres = [n for n in am.PALAS.values() if n]
        self.assertEqual(len(nombres), len(set(nombres)))
        self.assertTrue(all(n.startswith(("Antena_VHF_", "Antena_UHF_")) for n in nombres))
        self.assertEqual(len(nombres), 5)


if __name__ == "__main__":
    unittest.main()
