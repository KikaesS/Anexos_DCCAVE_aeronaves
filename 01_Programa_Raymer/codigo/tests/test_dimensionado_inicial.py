"""Pruebas del dimensionado inicial (01_Programa_Raymer/codigo/dimensionado_inicial).

Ejecución desde la raíz del proyecto:
    python -m unittest discover -s 00_Comun/codigo/tests -v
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

sys.path.insert(0, str(_RP("02_Codigo") / "dimensionado_inicial"))

import aerodinamica as aero  # noqa: E402
import atmosfera as atm  # noqa: E402
import pesos  # noqa: E402
import restricciones as rest  # noqa: E402


class TestAtmosfera(unittest.TestCase):
    """Valores tabulados de la ISA (ISO 2533)."""

    def test_nivel_del_mar(self) -> None:
        e = atm.isa(0.0)
        self.assertAlmostEqual(e.T, 288.15, places=2)
        self.assertAlmostEqual(e.p, 101_325.0, delta=1.0)
        self.assertAlmostEqual(e.rho, 1.225, places=3)
        self.assertAlmostEqual(e.a, 340.29, delta=0.05)

    def test_tropopausa(self) -> None:
        e = atm.isa(11_000.0)
        self.assertAlmostEqual(e.T, 216.65, places=2)
        self.assertAlmostEqual(e.p, 22_632.0, delta=5.0)
        self.assertAlmostEqual(e.rho, 0.3639, places=3)

    def test_estratosfera(self) -> None:
        self.assertAlmostEqual(atm.isa(15_000.0).p, 12_045.0, delta=10.0)

    def test_isa_mas_15(self) -> None:
        self.assertAlmostEqual(atm.isa(0.0, 15.0).sigma, 288.15 / 303.15, places=4)


class TestPesosV4(unittest.TestCase):
    """Reproduce el ejemplo de los apuntes de Raymer V4 (birreactor de 150 plazas)."""

    def test_breguet_crucero(self) -> None:
        f = pesos.fraccion_crucero(5_556_000.0, 0.5, 230.0, 16.9)
        self.assertAlmostEqual(f, 0.820, places=3)

    def test_espera(self) -> None:
        self.assertAlmostEqual(pesos.fraccion_espera(2700.0, 0.4, 19.5), 0.985, places=3)

    def test_w0_primer_orden(self) -> None:
        mision = pesos.Mision([pesos.Segmento("TO", 0.970), pesos.Segmento("CL", 0.985),
                               pesos.Segmento("CR", 0.820), pesos.Segmento("LT", 0.985),
                               pesos.Segmento("LD", 0.995)])
        self.assertAlmostEqual(mision.wf_w0, 0.246, places=3)
        res = pesos.resolver_w0(15_570.0, mision.wf_w0,
                                lambda w: pesos.we_w0_estadistica(w, 1.202, -0.072))
        self.assertAlmostEqual(res.w0 / 1000.0, 72.0, delta=1.0)

    def test_punto_fijo_converge(self) -> None:
        we = lambda w: pesos.we_w0_estadistica(w)  # noqa: E731
        hist = pesos.iteraciones_punto_fijo(20_000.0, 0.30, we, 0.0, 50_000.0, n=40)
        res = pesos.resolver_w0(20_000.0, 0.30, we)
        self.assertAlmostEqual(hist[-1][1], res.w0, delta=1.0)


class TestPesosRefinados(unittest.TestCase):
    """Tabla 6.1 de Raymer aplicada al 747-8I."""

    def test_747_8i(self) -> None:
        f = pesos.we_w0_refinada(447_695.0, 8.45, 0.273, 808.0, 0.90)
        self.assertAlmostEqual(f, 0.4685, delta=0.002)

    def test_ascenso_mach(self) -> None:
        self.assertAlmostEqual(pesos.fraccion_aceleracion_ascenso(0.8), 0.9805, places=4)


class TestAerodinamica(unittest.TestCase):

    def test_kld_v4(self) -> None:
        self.assertAlmostEqual(aero.ld_max_alargamiento_mojado(9.5, 6.0), 19.5, delta=0.05)

    def test_alcance_maximo(self) -> None:
        cd0, a, e = 0.018, 8.5, 0.8
        ld = aero.ld_polar(aero.cl_alcance_maximo(cd0, a, e), cd0, a, e)
        self.assertAlmostEqual(ld / aero.ld_max_polar(cd0, a, e), math.sqrt(3) / 2, places=6)

    def test_ld_carga_alar(self) -> None:
        cd0, a, e, q = 0.016, 9.5, 0.77, 9630.0
        cl = aero.cl_ld_max(cd0, a, e)
        ld = aero.ld_carga_alar(q, cd0, cl * q, a, e)
        self.assertAlmostEqual(ld, aero.ld_max_polar(cd0, a, e), places=6)


class TestRestricciones(unittest.TestCase):

    def test_aterrizaje_inversa(self) -> None:
        cl = rest.cl_max_desde_aterrizaje(563.3, 1980.0)
        self.assertAlmostEqual(rest.carga_alar_aterrizaje(cl, 1980.0), 563.3, places=6)

    def test_despegue_inversa(self) -> None:
        cl = rest.cl_max_desde_despegue(808.0, 0.273, 3100.0)
        self.assertAlmostEqual(rest.tw_despegue(808.0, 3100.0, cl), 0.273, places=9)

    def test_segundo_segmento_scholz(self) -> None:
        # Gradiente nulo y E = 10 con dos motores: T/W = 2 (1/10)
        self.assertAlmostEqual(rest.tw_ascenso(2, 0.0, 10.0), 0.2, places=9)

    def test_empuje_relativo(self) -> None:
        alfa = rest.empuje_relativo_crucero(8.0, 35_000.0 * atm.FT)
        self.assertTrue(0.15 < alfa < 0.30)

    def test_crucero_minimo_en_ld_max(self) -> None:
        h, m, cd0, a, e = 10_668.0, 0.85, 0.018, 8.5, 0.8
        q = atm.presion_dinamica(h, m)
        ws_opt = q * aero.cl_ld_max(cd0, a, e) / atm.G0
        tw = [rest.tw_crucero(ws, h, m, cd0, a, e, 1.0, 1.0) for ws in (0.9 * ws_opt, ws_opt, 1.1 * ws_opt)]
        self.assertLess(tw[1], tw[0])
        self.assertLess(tw[1], tw[2])
        self.assertAlmostEqual(tw[1], 1.0 / aero.ld_max_polar(cd0, a, e), places=6)


if __name__ == "__main__":
    unittest.main()
