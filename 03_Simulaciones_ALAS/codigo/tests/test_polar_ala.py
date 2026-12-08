"""Pruebas de la polar del ala aislada y de la reclasificación de perfiles."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(_RP("02_Codigo")))

from aerodinamica_13 import polar_ala as pa  # noqa: E402
from aerodinamica_13 import reclasificar_ala as ra  # noqa: E402


def test_solo_ala_conserva_primera_superficie_e_impone_mach() -> None:
    avl = "\n".join(["avion", "0.0", "0 0 0", "SURFACE", "Main Wing", "SURFACE", "Cola"])
    r = pa.solo_ala(avl).splitlines()
    assert float(r[1]) == pytest.approx(0.85)
    assert "Main Wing" in r and "Cola" not in r


def test_leer_ft() -> None:
    texto = "  Alpha =   2.00000  pb/2V = 0\n  CLtot =   0.42000\n  CDff  = 0.0069 | Trefftz\n  CYff = 0 e = 1.0033\n"
    r = pa.leer_ft(texto)
    assert r["CLtot"] == pytest.approx(0.42)
    assert r["CDff"] == pytest.approx(0.0069)
    assert r["e"] == pytest.approx(1.0033)


def _fila(perfil: str, cd: float, cdw: float, tc: float = 0.12, estado: str = "interpolated") -> dict:
    return {"profile": perfil, "section": "root",
            "eligibility": {"evidence": {"thickness_ratio": tc}},
            "metrics": {"target_status": estado, "cd_at_target": cd, "cdw_at_target": cdw,
                        "cm_abs_at_target": 0.1, "cl_max_sampled": 1.2, "valid_points": 11,
                        "alpha_at_target_deg": 2.0}}


def test_clasificar_trunca_onda_negativa_y_descarta_no_validos() -> None:
    filas = [_fila("a", 0.005, -1e-5), _fila("b", 0.006, 0.0), _fila("grueso", 0.004, 0.0, tc=0.2),
             _fila("parcial", 0.004, 0.0, estado="out_of_range")]
    r = ra.clasificar(filas, "root")
    assert [d["perfil"] for d in r] == ["a", "b"]
    assert r[0]["cdw_at_target"] == 0.0
    assert r[0]["nota"] == pytest.approx(100.0)
    assert r[1]["nota"] == pytest.approx(60.0)


@pytest.mark.skipif(not pa.CASO.exists(), reason="sin el caso de ALAS")
def test_reparto_integra_la_superficie_de_referencia() -> None:
    y, c, cl = pa.planta()
    g = pa.base_datos(pa.CASO)["geometry"]
    assert 2 * pa.np.trapezoid(cl * c, y) / g["reference_area_m2"] == pytest.approx(1.0, rel=1e-6)
