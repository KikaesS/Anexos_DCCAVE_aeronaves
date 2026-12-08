"""Pruebas de las figuras y del umbral de frenado del capítulo 15 (07_Comprobaciones/verificacion_md1/calculos_comprobacion)."""
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402
import json
import sys
from pathlib import Path

import pytest

CALCULOS = _RP("") / "01_Memoria" / "calculos_comprobacion"
sys.path.insert(0, str(CALCULOS))
pytest.importorskip("matplotlib")
from campo_md1 import landing  # noqa: E402
from comun_md1 import atmosphere  # noqa: E402
from graficas_md1 import make_plots  # noqa: E402

DATOS = CALCULOS / "resultados_md1" / "comprobacion_md1.json"


@pytest.fixture(scope="module")
def datos():
    return json.loads(DATOS.read_text(encoding="utf-8"))


def test_figuras_generadas(datos, tmp_path):
    make_plots(datos, tmp_path)
    for nombre in ("campo_aterrizaje.svg", "masa_mision.svg"):
        assert (tmp_path / nombre).stat().st_size > 1000
    assert not (tmp_path / "campo_y_polar.svg").exists()


def test_umbral_de_frenado_en_aterrizaje(datos):
    """Con el C_L,max nominal, ISA + 15 y MLW, 2200 m se superan por debajo de 0.304 g."""
    ref = datos["reference"]
    rho, _, _ = atmosphere(0, 15)

    def campo(g):
        return landing(ref["mlw_kg"], ref["area_m2"], rho, 2.13, g, 5.0, 2.0)["field_m"]

    assert campo(0.31) < 2200 < campo(0.30)
    assert campo(0.3044) == pytest.approx(2200, abs=1.0)
