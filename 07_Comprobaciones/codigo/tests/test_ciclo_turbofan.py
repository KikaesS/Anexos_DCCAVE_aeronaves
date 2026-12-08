"""Pruebas del ciclo turbofán de ALAS, su calibración y el Excel."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from dataclasses import replace
from pathlib import Path

import pytest

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "motor"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "vsp3_a_alas"))

import ciclo_turbofan as ct  # noqa: E402


def test_isa_en_puntos_de_referencia():
    # ICAO Doc 7488: 288.15 K y 101 325 Pa al nivel del mar; 216.65 K y unos 22 632 Pa a 11 km.
    assert ct.isa(0.0) == (288.15, 101325.0)
    t, p = ct.isa(11000.0)
    assert t == pytest.approx(216.65)
    assert p == pytest.approx(22632.0, rel=1e-4)


def test_temperaturas_suben_en_compresion_y_bajan_en_turbinas():
    r = ct.ciclo(ct.Punto(0.85, 10668.0, 7.4, 44.7, 1.6, 1550.0))
    assert r.tt3_k < 1550.0
    assert r.tt5_k < r.tt45_k < 1550.0
    assert r.empuje_especifico_m_s > 0.0
    assert 0.0 < r.dosado < 0.05


def test_tit_por_debajo_de_t3_no_tiene_solucion():
    with pytest.raises(ValueError):
        ct.ciclo(ct.Punto(0.0, 0.0, 8.0, 44.7, 1.6, 800.0))


def test_fpr_excesivo_deja_sin_expansion_al_nucleo():
    # Con FPR alto y TIT baja la turbina de baja agota la presión del núcleo.
    with pytest.raises(ValueError, match="no expande"):
        ct.ciclo(ct.Punto(0.0, 0.0, 8.0, 44.7, 2.0, 1450.0))


def test_calibracion_reproduce_el_gasto_de_ge_con_fpr_optimo():
    c = ct.calibracion_completa(ct.GENX_2B67)
    assert c.gasto_kg_s == pytest.approx(2297.0 * ct.LB_KG, rel=1e-8)
    r1, r2 = ct.residuos(ct.GENX_2B67, c.fpr, c.tit_k)
    assert abs(r1) < 1e-8 and abs(r2) < 1e-8
    # Es un máximo: el empuje específico baja a ambos lados del FPR calibrado.
    base = ct.Punto(0.0, 0.0, 8.0, 44.7, c.fpr, c.tit_k)
    fs = ct.ciclo(base).empuje_especifico_m_s
    for d in (-0.02, 0.02):
        assert ct.ciclo(replace(base, fpr=c.fpr + d)).empuje_especifico_m_s < fs


def test_calibracion_del_genx_2b67_y_comprobaciones():
    c = ct.calibracion_completa(ct.GENX_2B67)
    assert c.fpr == pytest.approx(1.644, abs=5e-4)
    assert c.tit_k == pytest.approx(1574.5, abs=0.1)
    # T45 por debajo de la EGT máxima del TCDS (1060 °C, aguas abajo de T45).
    assert c.despegue.tt45_k - 273.15 < 1060.0
    # El ciclo de ALAS da en crucero más consumo que el 0.5 h⁻¹ de la memoria.
    assert c.crucero.tsfc_h > 0.5


def test_traductor_usa_los_valores_calibrados():
    import vsp3_a_alas as v

    c = ct.calibracion_completa(ct.GENX_2B67)
    assert v.FPR_CALIBRADO == round(c.fpr, 3)
    assert v.TIT_CALIBRADA_K == round(c.tit_k, 1)


def test_configuracion_vigente_lleva_fpr_y_tit_calibrados():
    import json

    import vsp3_a_alas as v

    cfg = json.loads((RAIZ / "03_Resultados" / "ALAS_747_8i" / "configuracion"
                      / "B-747-8i_sin_tren_ligero.json").read_text(encoding="utf-8"))
    for bloque in (cfg["geometry"]["engine"], cfg["geometry"]["engine"]["turbofan"]):
        assert bloque["fan_pressure_ratio"] == v.FPR_CALIBRADO
        assert bloque["turbine_inlet_temp_k"] == v.TIT_CALIBRADA_K


def test_excel_tiene_formulas_y_modelo_de_solver(tmp_path):
    from openpyxl import load_workbook

    import excel_calibracion as ex

    ruta = ex.generar(tmp_path / "calibracion.xlsx")
    wb = load_workbook(ruta)
    assert wb.sheetnames == ["Instrucciones", "Entradas", "Calibración", "Ciclo"]
    ciclo = wb["Ciclo"]
    assert str(ciclo["C40"].value).startswith("=")
    assert str(wb["Calibración"]["B8"].value).startswith("=")
    nombres = wb["Calibración"].defined_names
    assert nombres["solver_adj"].attr_text == "'Calibración'!$B$4:$B$5"
    assert nombres["solver_opt"].attr_text == "'Calibración'!$B$10"
    for nombre in ("FPR", "TIT", "FS_OBJ", "BPR_TO", "E_FAN"):
        assert nombre in wb.defined_names
