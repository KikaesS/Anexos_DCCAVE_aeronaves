"""Pruebas del modelo aerodinámico del 747-8I (03_Simulaciones_ALAS/codigo/aerodinamica_747).

Ejecución desde la raíz del proyecto:
    python -m pytest 03_Simulaciones_ALAS/codigo/tests/test_aerodinamica_747.py -v
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(_RP("02_Codigo")))

from aerodinamica_747 import geometria_747 as geo  # noqa: E402
from aerodinamica_747 import polares_747 as pl  # noqa: E402
from aerodinamica_747 import transonico_747 as tr  # noqa: E402
from aerodinamica_747.ejecutar_747 import RUTA_JSON, ejecutar  # noqa: E402

CFG = geo.Configuracion747()


@pytest.fixture(scope="module")
def avion():
    return geo.construir_avion(CFG)


@pytest.fixture(scope="module")
def polar_crucero() -> pl.Polar:
    return pl.calcular_polar(0.855, 10668.0, np.arange(-4.5, 7.51, 1.0), CFG)


@pytest.fixture(scope="module")
def resultados() -> dict:
    if not RUTA_JSON.exists():
        ejecutar(guardar_figuras=False)
    return json.loads(RUTA_JSON.read_text(encoding="utf-8"))


# --------------------------------------------------------------------- geometría

class TestGeometria:
    def test_envergadura(self, avion):
        assert avion.wings[0].span(type="y") == pytest.approx(68.40, rel=5e-3)
        assert avion.b_ref == pytest.approx(68.40)

    def test_superficie_bruta(self, avion):
        assert geo.superficie_bruta(CFG.ala) == pytest.approx(602.9, abs=0.1)
        assert avion.wings[0].area(type="projected") == pytest.approx(602.9, rel=5e-3)
        assert avion.s_ref == pytest.approx(602.9, abs=0.1)

    def test_alargamiento(self, avion):
        ala = avion.wings[0]
        A = ala.span(type="y") ** 2 / ala.area(type="projected")
        assert A == pytest.approx(7.76, rel=1e-2)

    def test_cuerda_media_aerodinamica(self):
        mac, y_mac, x_mac = geo.cuerda_media_aerodinamica(CFG.ala)
        assert mac == pytest.approx(10.53, abs=0.02)
        assert y_mac == pytest.approx(12.80, abs=0.02)
        assert x_mac == pytest.approx(32.83, abs=0.05)

    def test_flechas_cuarto_cuerda(self):
        fl_in, fl_out = geo.flecha_cuarto_cuerda(CFG.ala)
        assert fl_in == pytest.approx(37.0, abs=0.1)
        assert fl_out == pytest.approx(39.3, abs=0.1)

    def test_punta_acotada_en_acap(self):
        # Borde de ataque de la punta a 51.94 m del morro (ACAP 2-5).
        assert CFG.ala.x_ba(CFG.ala.semienvergadura) == pytest.approx(51.94, abs=0.05)

    def test_trapecio_basico_reproduce_superficie_boeing(self):
        assert geo.superficie_trapecio_boeing(CFG.ala) == pytest.approx(554.0, rel=1e-2)

    def test_estabilizador_envergadura_acap(self, avion):
        assert avion.wings[1].span(type="y") == pytest.approx(21.99, rel=5e-3)

    def test_espesor_decreciente(self, avion):
        tc = [x.airfoil.max_thickness() for x in avion.wings[0].xsecs]
        assert all(a >= b - 1e-6 for a, b in zip(tc[:-1], tc[1:]))
        assert tc[0] == pytest.approx(0.12, abs=0.005)
        assert tc[-1] == pytest.approx(0.08, abs=0.005)

    def test_superficie_mojada_razonable(self, avion):
        sw = geo.superficies_mojadas(avion, CFG)
        relacion = sw["Total"] / geo.superficie_bruta(CFG.ala)
        # Raymer, fig. 3.6: transportes a reacción entre 5 y 7 aproximadamente.
        assert 4.5 < relacion < 7.0
        assert sw["Ala"] < 2.1 * geo.superficie_expuesta(CFG.ala)


# ------------------------------------------------------------------- transónico

class TestKornLock:
    def test_mdd_decrece_con_cl_y_espesor(self):
        assert tr.mach_divergencia_korn(0.6, 0.10, 35.0) < tr.mach_divergencia_korn(0.4, 0.10, 35.0)
        assert tr.mach_divergencia_korn(0.5, 0.12, 35.0) < tr.mach_divergencia_korn(0.5, 0.08, 35.0)

    def test_onda_nula_bajo_critico(self):
        assert float(tr.resistencia_onda_lock(0.70, 0.80)) < 1e-6
        assert float(tr.resistencia_onda_lock(0.90, 0.80)) == pytest.approx(20 * 0.1**4, rel=0.05)


# ------------------------------------------------------------------------ polar

class TestPolar:
    def test_cl_monotono(self, polar_crucero):
        assert np.all(np.diff(polar_crucero.CL) > 0)

    def test_rango_cl(self, polar_crucero):
        assert polar_crucero.CL.min() < 0.05
        assert polar_crucero.CL.max() > 0.75

    def test_resistencia_fisica(self, polar_crucero):
        p = polar_crucero
        assert np.all(p.CD > 0)
        assert np.all(p.CDi >= 0)
        assert np.all(p.CD > p.CDi)
        assert 0.010 < p.CD.min() < 0.030
        cdp_total = sum(p.CDp.values())
        assert np.allclose(p.CD, cdp_total + p.CDi, rtol=1e-6, atol=1e-7)

    def test_polar_convexa_en_rama_positiva(self, polar_crucero):
        p = polar_crucero
        m = p.CL > 0.1
        # dCD/dCL creciente: la polar es convexa en el rango de crucero.
        dcd = np.diff(p.CD[m]) / np.diff(p.CL[m])
        assert np.all(np.diff(dcd) > 0)

    def test_eficiencia_maxima_plausible(self, polar_crucero):
        met = pl.metricas_polar(polar_crucero)
        assert 14.0 < met.LD_max < 24.0
        assert 0.3 < met.CL_LD_max < 0.7
        assert met.CL_alcance < met.CL_LD_max
        assert met.LD_alcance == pytest.approx(0.866 * met.LD_max)

    def test_ajuste_parabolico(self, polar_crucero):
        A = CFG.ala.envergadura**2 / geo.superficie_bruta(CFG.ala)
        aj = pl.ajustar_parabola(polar_crucero.CL, polar_crucero.CD, (0.1, 0.6), "simetrica", A)
        assert aj.rms < 5e-4
        assert aj.error_rel_max < 0.05
        assert 0.5 < aj.oswald < 1.0
        assert aj.CD0 > 0 and aj.K > 0

    def test_cambio_referencia_conserva_oswald(self):
        s1, s2, b = 602.9, 554.0, 68.4
        K1 = 0.055
        K2 = pl.cambiar_referencia(K1, s1, s2, "K")
        assert pl.oswald(K1, b**2 / s1) == pytest.approx(pl.oswald(K2, b**2 / s2))

    def test_raymer(self):
        assert pl.ld_max_raymer(7.76, 6.0) == pytest.approx(15.5 * np.sqrt(7.76 / 6.0))


# --------------------------------------------------------------------- resultados

class TestResultados:
    CLAVES = ("geometria", "superficie_mojada_m2", "Swet_Sref", "casos", "desglose_crucero",
              "sustentacion", "vlm_M025", "raymer", "hipotesis", "limitaciones",
              "sensibilidad_crucero", "contraste")
    CASOS = ("crucero_M0855_FL350", "crucero_M080_FL350", "baja_velocidad_M025_SL")

    def test_claves(self, resultados):
        for k in self.CLAVES:
            assert k in resultados, k
        for c in self.CASOS:
            assert c in resultados["casos"], c
            caso = resultados["casos"][c]
            for k in ("CL", "CD", "metricas_polar", "ajuste_simetrico", "ajuste_desplazado"):
                assert k in caso, (c, k)
            assert {"S_bruta", "S_boeing"} <= set(caso["ajuste_simetrico"])

    def test_desglose_suma_total(self, resultados):
        d = resultados["desglose_crucero"]["CL_alcance"]
        suma = sum(d[k] for k in pl.COMPONENTES) + d["Inducida"]
        assert suma == pytest.approx(d["Total"], rel=2e-2)

    def test_sensibilidad_mach(self, resultados):
        c = resultados["casos"]
        assert c["crucero_M080_FL350"]["metricas_polar"]["LD_max"] > \
            c["crucero_M0855_FL350"]["metricas_polar"]["LD_max"]
