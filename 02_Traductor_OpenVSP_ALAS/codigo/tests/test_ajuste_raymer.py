"""Pruebas de las variantes de tren del avión de Raymer (sin lanzar ALAS)."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(_RP("02_Codigo") / "vsp3_a_alas"))
import ajuste_raymer as aj  # noqa: E402

pytestmark = pytest.mark.skipif(not aj.BASE_RAYMER.exists(), reason="falta el caso de Raymer")


def test_fraccion_de_morro_y_su_inversa():
    # Caso de análisis de Raymer: morro a 7.74 m, principal efectivo a 37.245 m y
    # centro de gravedad de despegue a 35.902 m dan el 4.6 % que informa ALAS.
    assert aj.fraccion_morro(37.245, 35.902, 7.74) == pytest.approx(0.0455, abs=5e-4)
    x = aj.x_principal_para(0.08, 35.902, 7.74)
    assert aj.fraccion_morro(x, 35.902, 7.74) == pytest.approx(0.08)


def test_retrasar_tren_mueve_solo_el_principal(tmp_path):
    base = aj.BASE_RAYMER.read_text(encoding="utf-8")
    nuevo = yaml.safe_load(aj.retrasar_tren(base, 1.1))["landing_gear"]
    viejo = yaml.safe_load(base)["landing_gear"]
    L = viejo["reference_station_fuselage_length_m"]
    for f0, f1 in zip(viejo["reference_mlg_x_fractions"], nuevo["reference_mlg_x_fractions"]):
        assert (f1 - f0) * L == pytest.approx(1.1, abs=1e-3)
    assert nuevo["reference_nlg_x_fraction"] == viejo["reference_nlg_x_fraction"]
    assert nuevo["reference_wheelbase_m"] == pytest.approx(viejo["reference_wheelbase_m"] + 1.1, abs=1e-3)
    assert nuevo["reference_body_wheelbase_m"] == pytest.approx(
        viejo["reference_body_wheelbase_m"] + 1.1, abs=1e-3)


def test_generar_no_toca_la_base(tmp_path):
    antes = aj.BASE_RAYMER.read_bytes()
    casos = aj.generar([0.6, -0.2], destino=tmp_path)
    assert aj.BASE_RAYMER.read_bytes() == antes
    assert [c.stem for c in casos] == ["Raymer_MD1_tren_mas060cm", "Raymer_MD1_tren_menos020cm"]
    assert all(c.exists() and c.with_suffix(".yaml").exists() for c in casos)


def test_morro_min_fija_la_pareja_de_cargas():
    texto = aj.BASE_RAYMER.read_text(encoding="utf-8") if aj.BASE_RAYMER.exists() else None
    if texto is None:
        pytest.skip("falta el caso base del avión de Raymer")
    lg = yaml.safe_load(aj.fijar_morro_min(texto, 0.0531))["mass_model"]
    assert lg["pct_load_nlg_min"] == pytest.approx(0.0531)
    assert lg["pct_load_mlg_max"] == pytest.approx(0.9469)
    assert aj.carpeta_morro(0.0531).name == "ajuste_morro0531"


def test_morro_min_no_crea_claves_en_el_tren():
    if not aj.BASE_RAYMER.exists():
        pytest.skip("falta el caso base del avión de Raymer")
    cfg = yaml.safe_load(aj.fijar_morro_min(aj.BASE_RAYMER.read_text(encoding="utf-8"), 0.0531))
    assert "pct_load_nlg_min" not in cfg["landing_gear"]
    assert "pct_load_mlg_max" not in cfg["landing_gear"]
