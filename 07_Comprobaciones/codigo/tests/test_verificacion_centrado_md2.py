"""Pruebas de la hoja de centrado propia y de la comprobación final de la MD-2."""
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(_RP("02_Codigo")))

from centrado import hoja_centrado as hc  # noqa: E402
from verificacion_md2 import md2_final as md2  # noqa: E402

pytestmark = pytest.mark.skipif(not hc.CASO.exists(), reason="sin el caso de ALAS")


@pytest.fixture(scope="module")
def centrado():
    return hc.calcular()


def test_reproduce_curva_alas(centrado):
    assert centrado["error_max_frente_a_curva_ALAS_pct"] < 0.2


def test_estados_alas(centrado):
    c = centrado["casos"]["ALAS"]
    assert c["OEW"]["pct"] == pytest.approx(17.97, abs=0.02)
    assert c["ZFW"]["pct"] == pytest.approx(20.01, abs=0.02)


def test_cad_adelanta_el_centrado(centrado):
    a, c = centrado["casos"]["ALAS"], centrado["casos"]["CAD"]
    for e in ("OEW", "ZFW"):
        assert c[e]["pct"] < a[e]["pct"]
    assert c["masa_t"][-1] == pytest.approx(a["masa_t"][-1])


def test_masa_conservada():
    bal = hc.leer_caso()["balance"]
    _, rf08 = hc.leer_cargas_cad()
    m_alas, _ = hc.momento(hc.oew_alas(bal))
    m_cad, _ = hc.momento(hc.oew_cad(bal, rf08))
    assert m_cad == pytest.approx(m_alas)


def test_breguet_con_extraccion_reproduce_capitulo_8():
    assert md2.masa_final(md2.MTOW_T, 12.0) == pytest.approx(253.4, abs=0.1)
    assert md2.masa_final(md2.MTOW_T, 12.0, ext=0.0) == pytest.approx(
        md2.MTOW_T * math.exp(-0.4 * 12 / 17.95))


def test_tiempo_inverso_de_masa_final():
    m1 = md2.masa_final(300.0, 3.0, 1.05)
    assert md2.tiempo_hasta(300.0, m1, 1.05) == pytest.approx(3.0)


def test_caso_capitulo_8():
    c = md2.caso(md2.ZFW_CAP8_T, 1.0)
    assert c["margen_tramos_2_6_t"] == pytest.approx(47.3, abs=0.2)
    assert c["contactos_2_5_t"] == pytest.approx(84.0, abs=0.2)
    assert c["autonomia_sin_reabastecer_h"] == pytest.approx(18.7, abs=0.05)
