"""Pruebas del módulo aerodinamica_13 (lectura de ALAS, MSES, cribado y figuras).

Ejecución desde la raíz del proyecto:
    python -m pytest 03_Simulaciones_ALAS/codigo/tests/test_aerodinamica_13.py -v
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(_RP("02_Codigo")))

from aerodinamica_13 import cribado_colas as cc  # noqa: E402
from aerodinamica_13 import figuras_alas as fa  # noqa: E402
from aerodinamica_13 import mses_directo as md  # noqa: E402
from aerodinamica_13 import validacion_747 as v7  # noqa: E402
from aerodinamica_13.lectura import (  # noqa: E402
    CASO_RAYMER, buscar_clave, leer_grafico, leer_series, serie,
)

hay_caso = (CASO_RAYMER / "design_database.json").exists()
requiere_caso = pytest.mark.skipif(not hay_caso, reason="falta la carpeta del caso de ALAS")

CSV = """# schema: alas.plot-data/1
# comentario
panel,series_index,series,kind,index,x,y,z,x2,y2,x_unit,y_unit,x_si,y_si,label
1,1,A,line,0,0.0,1.0,,,,m,,,,
1,1,A,line,1,1.0,2.0,,,,m,,,,
1,2,B,line,0,0.0,5.0,,,,m,,,,
2,1,A,line,0,3.0,4.0,,,,m,,,,
2,1,A,bars,1,,,,,,,,,,
"""


def test_leer_series_agrupa_por_panel_y_serie(tmp_path: Path) -> None:
    ruta = tmp_path / "datos.csv"
    ruta.write_text(CSV, encoding="utf-8")
    s = leer_series(ruta)
    assert list(s) == [(1, "A"), (1, "B"), (2, "A")]
    assert s[(1, "A")]["x"] == [0.0, 1.0]
    assert s[(1, "A")]["y"] == [1.0, 2.0]
    assert s[(2, "A")]["y"] == [4.0]  # la fila sin x ni y se descarta


@requiere_caso
def test_leer_series_y_json_del_caso_coinciden() -> None:
    csv_ = leer_series(CASO_RAYMER / "plots" / "span_loading.csv")
    js = serie(leer_grafico(CASO_RAYMER, "span_loading"), 1, "Calculated lift")
    assert np.allclose(csv_[(1, "Calculated lift")]["y"], js["y"])


def test_buscar_clave_anidada() -> None:
    assert buscar_clave({"a": [{"b": {"c": 3}}]}, "c") == 3
    assert buscar_clave({"a": 1}, "z") is None


POLAR = """ Mach 0.66 Re 1e8
   alfa     CL      CD      Cm     CDwave
 ---------------------------------------
  0.0   0.300  0.00900  -0.01  0.00010  1  1
  1.0   0.400  0.01000  -0.02  0.00020  1  1
  2.0   0.500  0.00000  -0.02  0.00030  1  1
  3.0   texto  0.01200  -0.02  0.00040  1  1
"""


def test_leer_polar_mses() -> None:
    p = md.leer_polar(POLAR)
    assert [x.alfa for x in p] == [0.0, 1.0]  # se descartan cd nulo y filas no numéricas
    assert p[1].cl == pytest.approx(0.4)
    assert p[0].cdw == pytest.approx(1e-4)


def test_leer_cp_separa_lados_y_recorta_estela() -> None:
    filas = [
        "# x y",
        "0.0 0 0.0 0 0.9",
        "0.5 0 0.1 0 -1.0",
        "1.0 0 0.2 0 -0.2",
        "1.2 0 0.3 0 0.0",  # estela
        "0.5 0 0.0 0 0.3",  # empieza el segundo lado (la columna 3 decrece)
        "1.0 0 0.1 0 0.1",
    ]
    xs, cps = md.leer_cp("\n".join(filas))
    assert len(xs) == 2
    assert xs[0].tolist() == [0.0, 0.5, 1.0]
    assert cps[0].tolist() == [0.9, -1.0, -0.2]
    assert cps[1].tolist() == [0.3, 0.1]


def _caso(cl: list[float], cd: list[float], cdw: list[float], clmax: float) -> dict:
    return {"crucero": {"cl": cl, "cd": cd, "cdw": cdw}, "mmo": {"cl": cl, "cd": cd, "cdw": cdw},
            "baja": {"cl": [0.2, 0.6, 1.0, clmax], "cd": [0.01] * 4, "cdw": [0.0] * 4}}


def test_clasificar_prefiere_menor_resistencia_y_mayor_clmax() -> None:
    cl = [0.0, 0.2, 0.4]
    bueno = {"perfil": "A", "tc": 0.10, **_caso(cl, [0.006, 0.007, 0.009], [0, 0, 0.0001], 1.3)}
    malo = {"perfil": "B", "tc": 0.12, **_caso(cl, [0.007, 0.009, 0.012], [0, 0, 0.0010], 1.0)}
    fuera = {"perfil": "C", "tc": 0.08, **_caso([0.0, 0.1], [0.006, 0.007], [0, 0], 1.2)}
    r = cc.clasificar([malo, fuera, bueno], cl_obj=0.3)
    assert [f["perfil"] for f in r] == ["A", "B"]  # C no cubre el Cl objetivo
    assert r[0]["nota"] == pytest.approx(100.0)
    assert r[1]["nota"] == pytest.approx(0.0)
    assert cc.clasificar([fuera], 0.3) == []


def test_polar_cambio_de_superficie_conserva_la_fuerza() -> None:
    p = v7.Polar(cd0=0.02, k=0.05, s=500.0)
    assert p.cd(0.5, 500.0) == pytest.approx(0.02 + 0.05 * 0.25)
    # con S_ref = 1000 m2 el CL referido se reparte y CD*S debe ser el mismo en ambas
    cl_propio, s_ref = 0.5, 1000.0
    cl_ref = cl_propio * 500.0 / s_ref
    assert p.cd(cl_ref, s_ref) * s_ref == pytest.approx(p.cd(cl_propio, 500.0) * 500.0)


def test_atmosfera_isa() -> None:
    t, rho, a = fa.atmosfera(0.0)
    assert (t, rho, a) == pytest.approx((288.15, 1.225, 340.29), rel=2e-3)
    t, rho, _ = fa.atmosfera(11000.0)
    assert t == pytest.approx(216.65) and rho == pytest.approx(0.3639, rel=2e-3)
    assert fa.atmosfera(15000.0)[0] == pytest.approx(216.65)


def test_formato_de_ejes_punto_decimal_y_miles() -> None:
    assert fa._miles(2500.0) == "2500"
    assert fa._miles(20000.0) == "20 000"
    assert fa._miles(0.35) == "0.35"
    assert fa._miles(-1.5) == "−1.5"


@requiere_caso
def test_tabla_de_modos_dinamicos() -> None:
    modos = {m["modo"]: m for m in fa.tabla_modos(CASO_RAYMER)}
    f = modos["Fugoide"]
    assert f["periodo_s"] == pytest.approx(2 * math.pi / f["polo_imag_1_s"])
    assert 0 < f["amortiguamiento"] < 0.05
    assert modos["Espiral"]["periodo_s"] is None and modos["Espiral"]["estable"]


@requiere_caso
def test_figura_planta_reparto_en_carpeta_temporal(tmp_path: Path) -> None:
    fa.aplicar_estilo()
    cifras = fa.fig_planta_reparto(CASO_RAYMER, tmp_path)
    svg = tmp_path / "planta_reparto.svg"
    assert svg.exists() and "<svg" in svg.read_text(encoding="utf-8")[:400]
    assert 0.3 < cifras["cl_local_max"] < 1.2
    assert cifras["sustentacion_alas_integrada_kN"] > 1e3


@requiere_caso
def test_main_genera_figuras_y_resultados(tmp_path: Path) -> None:
    res = tmp_path / "res.json"
    rc = fa.main([str(CASO_RAYMER), "--salida", str(tmp_path), "--solo", "polar_avion", "desglose_resistencia",
                  "--resultados", str(res)])
    assert rc == 0
    assert (tmp_path / "polar_avion.svg").exists() and (tmp_path / "desglose_resistencia.svg").exists()
    datos = json.loads(res.read_text(encoding="utf-8"))
    assert datos["cifras"]["desglose_resistencia.CD_total_diseno"] == pytest.approx(0.0274, abs=2e-4)
    assert "hallazgos_aeroelasticos" in datos


def test_condiciones_de_las_colas_derivadas_de_alas() -> None:
    # Cl del horizontal: 0.225 de AVL en el plano normal a una flecha de 37.3°.
    assert cc.cl_normal(0.225, 37.3) == pytest.approx(0.36)
    assert cc.HTP.cl_objetivo == pytest.approx(0.36)
    assert cc.VTP.cl_objetivo == 0.0
    # Cl máximo a V_REF = 75.04 m/s a nivel del mar.
    assert cc.M_BAJA == pytest.approx(0.22)


def test_candidatos_de_las_colas_llegan_al_15_por_ciento() -> None:
    cat = cc.M.leer_catalogo()
    tc = [cc.M.espesor(cat[p][1]) for p in cc.CANDIDATOS]
    assert len(set(cc.CANDIDATOS)) == len(cc.CANDIDATOS) == 32
    assert min(tc) == pytest.approx(0.08, abs=0.005)
    assert max(tc) == pytest.approx(0.15, abs=0.005)
