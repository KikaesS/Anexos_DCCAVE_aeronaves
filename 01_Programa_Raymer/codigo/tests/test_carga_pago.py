"""Pruebas de los diagramas de carga de pago y de las comprobaciones del capítulo 8."""
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(_RP("02_Codigo") / "dimensionado_inicial"))
import carga_pago as cp  # noqa: E402

A = cp.leer()


def test_la_md1_reproduce_el_alcance_de_rp01():
    assert cp.alcance_nmi(A, A.pago_md1) == pytest.approx(5980, rel=2e-3)


def test_autonomia_coincide_con_la_tabla_de_sensibilidad():
    assert cp.autonomia_h(A, A.pago_md1) == pytest.approx(20.2, abs=0.06)
    # Con la potencia de misión coincide con la integración numérica del capítulo 8
    md2 = cp.json.loads(cp.RESULTADOS_MD2.read_text(encoding="utf-8"))["md2"]
    assert cp.autonomia_h(A, A.pago_md1, cp.gasto_mision_kg_h()) == pytest.approx(
        md2["autonomia_max_potencia_h"], abs=0.1)


def test_menos_carga_da_mas_alcance_y_no_llena_los_depositos():
    assert cp.alcance_nmi(A, 0) > cp.alcance_nmi(A, A.pago_md1) > cp.alcance_nmi(A, A.pago_max)
    assert cp.combustible(A, 0) < A.capacidad


def test_resistencia_nominal_recupera_la_ruta_de_alas():
    assert cp.despegue_con_resistencia(1.0) == pytest.approx(322_012, abs=1)
    assert cp.despegue_con_resistencia(cp.factor_admisible()) == pytest.approx(337_300, abs=1)


def test_densidad_y_campo():
    assert cp.densidad_relativa(0.0) == pytest.approx(0.9505, abs=1e-4)
    assert cp.densidad_relativa(0.0, 0.0) == pytest.approx(1.0)
    assert cp.campo_aterrizaje(595, 0.9505, 2.66) == pytest.approx(2200, rel=2e-3)
