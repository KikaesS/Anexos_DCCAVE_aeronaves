"""Pruebas del generador de casos de optimización (747-8I y avión de Raymer)."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import math
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(_RP("02_Codigo") / "vsp3_a_alas"))
import casos_optimizacion as co  # noqa: E402

pytestmark = pytest.mark.skipif(not co.BASE_747.exists(), reason="falta la configuración del 747-8I")


@pytest.fixture(scope="module")
def base() -> str:
    return co.BASE_747.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def casos(base) -> dict[str, dict]:
    return {c.nombre: yaml.safe_load(c.texto) for c in co.generar(base)}


def test_se_generan_cuatro_casos_por_avion(casos):
    assert len(casos) == 8
    assert sum(n.startswith("Raymer") for n in casos) == 4


def test_escala_del_ala_y_cuarto_de_cuerda_de_la_mac(base, casos):
    b, r = yaml.safe_load(base), casos["Raymer_MD1_analisis"]
    k = 65.0 / 68.4
    ib, ir = (c["optimizer"]["design_space"]["initial_design"] for c in (b, r))
    assert ir["span_m"] == pytest.approx(65.0, abs=1e-4)
    for clave in ("root_chord_m", "break_chord_m", "tip_chord_m"):
        assert ir[clave] == pytest.approx(k * ib[clave], abs=1e-4)
    assert ir["sweep_deg"] == ib["sweep_deg"]
    assert r["alas_workspace"]["design_vector"]["span_m"] == pytest.approx(65.0, abs=1e-4)
    # El punto a 35.46 m del morro, escalado alrededor de la raíz, queda fijo.
    x0b, x0r = b["geometry"]["wing"]["root_datum_x_m"], r["geometry"]["wing"]["root_datum_x_m"]
    assert x0r + k * (co.X_C4_MAC_M - x0b) == pytest.approx(co.X_C4_MAC_M, abs=1e-3)


def test_colas_conservan_el_cuarto_de_cuerda_de_su_mac(base, casos):
    b, r = yaml.safe_load(base), casos["Raymer_MD1_analisis"]
    for pref, s0, s1 in (("hstab", 140.2, 129.0), ("vstab", 72.1, 82.3)):
        eb, er = b["geometry"]["empennage"], r["geometry"]["empennage"]
        k = math.sqrt(s1 / s0)
        assert er[f"{pref}_root_chord_m"] == pytest.approx(k * eb[f"{pref}_root_chord_m"], abs=1e-3)
        xb = eb[f"{pref}_root_le_x_m"] + co.c4_mac_trapecio(
            eb[f"{pref}_root_chord_m"], eb[f"{pref}_tip_chord_m"], eb[f"{pref}_tip_le_m"][0])
        xr = er[f"{pref}_root_le_x_m"] + co.c4_mac_trapecio(
            er[f"{pref}_root_chord_m"], er[f"{pref}_tip_chord_m"], er[f"{pref}_tip_le_m"][0])
        assert xr == pytest.approx(xb, abs=2e-3)
        assert er[f"{pref}_offset_from_tail_m"] == pytest.approx(74.22 - er[f"{pref}_root_le_x_m"], abs=1e-3)


def test_motores_tren_combustible_y_masas_del_avion_de_raymer(casos):
    r = casos["Raymer_MD1_analisis"]
    assert r["geometry"]["engine"]["spanwise_positions_m"][2] == pytest.approx(20.13, abs=0.01)
    assert r["requirements"]["mtow_kg"] == 337_300.0
    assert r["mass_model"]["mlw_fraction_mtow"] == 0.70
    assert r["mass_model"]["pct_load_nlg_min"] == 0.05
    lg = r["landing_gear"]
    assert lg["reference_wheelbase_m"] == pytest.approx(27.97)
    assert lg["reference_mlg_x_fractions"][0] * 74.22 == pytest.approx(35.71, abs=1e-3)
    assert lg["reference_mlg_x_fractions"][2] * 74.22 == pytest.approx(38.78, abs=1e-3)
    assert lg["fuselage_ground_clearance_m"] == pytest.approx(2.98)
    vol = sum(t["published_usable_volume_l"] for t in r["fuel_tanks"].values()
              if isinstance(t, dict) and "published_usable_volume_l" in t)
    assert vol == pytest.approx(204_800, abs=5)
    assert r["mass_model"]["flops_transport"]["maximum_fuel_capacity_kg"] == round(204.8 * 803)


def test_carga_de_pago_y_rf08_coinciden_en_ambos_aviones(casos):
    for nombre in ("B-747-8i_MD1_analisis", "Raymer_MD1_analisis"):
        pi = casos[nombre]["cabin"]["payload_items"]
        equipos = sum(m["mass_kg"] for m in pi["point_masses"] if m["category"] == "equipment")
        mobiliario = sum(z.get("total_mass_kg") or 0.0 for z in pi["zones"])
        carga = sum(m["mass_kg"] for m in pi["point_masses"] if m["category"] == "payload")
        personas = sum(z.get("occupants") or 0 for z in pi["zones"])
        assert equipos + mobiliario == pytest.approx(18_000, abs=1)
        assert personas == 101
        assert personas * 10_255 / 101 + carga == pytest.approx(15_785, abs=1)


def test_ajustes_comunes_y_de_optimizacion(casos):
    for nombre, c in casos.items():
        o = c["optimizer"]
        assert o["objective"]["mtow_sizing"] == "payload_adjusted"
        assert o["design_space"]["engine_sized_by_requirements"] is False
        assert c["requirements"]["min_wing_loading_kg_m2"] == co.CARGA_ALAR_MIN_KG_M2
        if "_opt_" in nombre:
            etiqueta = nombre.split("_opt_")[1]
            assert o["objective"]["kind"] == co.OBJETIVOS[etiqueta]
            assert o["design_space"]["bounds"]["fuselage_length_m"] == [74.22, 74.22]
            assert o["design_space"]["bounds"]["span_m"][0] == 65.0
            assert o["solver"]["refinement"]["time_limit_s"] == 300.0
        else:
            assert "bounds" not in o["design_space"]


def test_el_747_conserva_su_geometria(base, casos):
    b, c = yaml.safe_load(base), casos["B-747-8i_MD1_analisis"]
    assert c["geometry"] == b["geometry"]
    assert c["requirements"]["mtow_kg"] == b["requirements"]["mtow_kg"]
