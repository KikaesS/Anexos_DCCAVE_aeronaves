"""Pruebas del modelo económico (08_Economia/codigo/economia)."""
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(_RP("02_Codigo") / "economia"))
import datos  # noqa: E402
import modelo_excel as me  # noqa: E402

HOJAS = ["Resumen", "Entradas", "Interior", "Adquisición", "Operación", "Misiones", "Ciclo de vida",
         "Sensibilidad", "Fuentes"]


@pytest.fixture(scope="module")
def libro(tmp_path_factory):
    return me.construir(tmp_path_factory.mktemp("eco") / "modelo.xlsx")


def test_parametros_ordenados_y_unicos():
    nombres = [p.nombre for s in datos.SECCIONES for p in s.parametros]
    assert len(nombres) == len(set(nombres))
    for s in datos.SECCIONES:
        for p in s.parametros:
            assert p.bajo <= p.nominal <= p.alto or p.bajo >= p.nominal >= p.alto, p.nombre
            assert p.anio is None or p.anio in datos.IPC, p.nombre


def test_fuentes_de_los_parametros_existen():
    ids = {f[0] for f in datos.FUENTES}
    assert all(p.fuente in ids for s in datos.SECCIONES for p in s.parametros)


def test_reparto_del_interior_suma_uno():
    assert sum(p for _, p in datos.PARTIDAS_INTERIOR) == pytest.approx(1.0)


def test_estructura_del_libro(libro):
    wb = load_workbook(libro)
    assert wb.sheetnames == HOJAS
    for n in ("prog_total", "os_anual", "lcc_va", "md1_total", "md2_total", "cpfh_total", "escenario"):
        assert n in wb.defined_names
    # Sin cifras derivadas escritas a mano: los totales son fórmulas
    dest = list(wb.defined_names["prog_total"].destinations)[0]
    assert str(wb[dest[0]][dest[1].replace("$", "")].value).startswith("=")


def _nominal(nombre):
    p = next(p for s in datos.SECCIONES for p in s.parametros if p.nombre == nombre)
    f = datos.IPC[2026] / datos.IPC[p.anio] if p.anio else 1.0
    return p.nominal * f


@pytest.mark.skipif(sys.platform != "win32", reason="Requiere Excel")
def test_recalculo_con_excel_sin_errores_y_coherente(libro):
    pytest.importorskip("win32com.client")
    import excel_com as ec
    ec.recalcular(libro)
    assert ec.errores(libro) == []
    v = ec.valores(libro, ["os_anual", "cpfh_total", "md2_total", "p_comb_t"])
    p_t = _nominal("p_comb") / (3.785411784 * 0.80) * 1000
    assert v["p_comb_t"] == pytest.approx(p_t)
    cpfh = _nominal("comb_md1") / _nominal("t_md1") * p_t + _nominal("cpfh_sost")
    assert v["cpfh_total"] == pytest.approx(cpfh)
    md2 = ((132.6 + 445.0 - 42.1) * p_t + 72 * _nominal("cpfh_sost") + 10 * 5 * 15096)
    assert v["md2_total"] == pytest.approx(md2)


def test_figuras_del_capitulo_18(tmp_path):
    """Las figuras se dibujan desde resultados.json; el ciclo de vida es de un solo panel."""
    import json

    import resultados as res

    r = json.loads(res.RES.read_text(encoding="utf-8"))
    assert not hasattr(res, "fig_adquisicion")
    for nombre, fig in (("ciclo_vida.svg", res.fig_lcc), ("tornado.svg", res.fig_tornado)):
        fig(r, tmp_path / nombre)
        assert (tmp_path / nombre).stat().st_size > 1000
    # El coste de tripulación sale de 180 000 USD de 2025 escalados a 2026 (IPC)
    esc = datos.IPC[2026] / datos.IPC[2025]
    assert r["Nominal"]["os_trip"] == pytest.approx(180000 * 120 * esc / 1e6, rel=2e-3)
    assert r["Nominal"]["os_mec"] == pytest.approx(130000 * 100 * esc / 1e6, rel=2e-3)
