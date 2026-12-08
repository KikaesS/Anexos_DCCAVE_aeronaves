"""Pruebas de la figura de masa y centrado del tren."""

import pytest

from tren import figura_masa_cg as f


def test_conversion_cma_reproduce_alas():
    # ALAS: despegue de ruta al 29.93 % y MTOW al 27.00 % de la CMA.
    assert f.pct_cma(35.959) == pytest.approx(29.93, abs=0.02)
    assert f.pct_cma(35.672) == pytest.approx(27.00, abs=0.02)


@pytest.mark.skipif(not f.CASO.exists(), reason="sin caso de ALAS")
def test_figura_se_genera(tmp_path):
    destino = f.figura(tmp_path / "masa_cg.svg")
    assert destino.stat().st_size > 1000
