"""Pruebas del campo de flujo del capítulo 13."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(_RP("02_Codigo")))

from aerodinamica_13 import campo_flujo as cf  # noqa: E402
from aerodinamica_13 import polar_ala as pa  # noqa: E402


def test_leer_campo_separa_lineas_de_corriente() -> None:
    fila = "{} {} 1.0 1.0 1.0 0.0 1.0 0.66 {}"
    bloque = lambda y: "\n".join(fila.format(x, y, 0.1 * x) for x in (0, 1, 2))  # noqa: E731
    c = cf.leer_campo("#  x  y\n\n" + bloque(0.5) + "\n\n" + bloque(-0.5) + "\n\n")
    assert c["x"].shape == (2, 3)
    assert c["y"][:, 0].tolist() == [0.5, -0.5]
    assert c["Cp"][0, 2] == pytest.approx(0.2)


def test_cp_critico() -> None:
    assert cf.cp_critico(1.0) == pytest.approx(0.0, abs=1e-12)
    assert cf.cp_critico(0.6) == pytest.approx(-1.294, abs=1e-3)


def test_lineas_corriente_respetan_el_salto() -> None:
    y = np.linspace(-1, 1, 41)
    c = {"y": np.tile(y[:, None], (1, 3))}
    for lado in (lambda i: i < 20, lambda i: i >= 20):
        s = sorted(y[i] for i in cf.lineas_corriente(c, 20, 0.1) if lado(i))
        assert len(s) > 5 and np.diff(s).min() >= 0.1 - 1e-9


@pytest.mark.skipif(not (cf.DATOS / "cp_franjas.npz").exists(), reason="sin franjas calculadas")
def test_cp_de_las_franjas_integra_el_cl_normal() -> None:
    f = cf.cp_franjas()
    k = np.cos(pa.FLECHA) ** 2
    cl = np.trapezoid(f["int"] - f["ext"], f["x"], axis=1) / k
    assert np.allclose(cl, f["cln"], atol=0.04)
