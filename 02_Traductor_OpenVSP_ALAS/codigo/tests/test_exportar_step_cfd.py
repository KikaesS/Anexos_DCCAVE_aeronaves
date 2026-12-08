"""Pruebas de la exportación STEP simplificada del 747-8I para CFD.

Comprueban las utilidades de simplificación de exportar_step_cfd.py y la
topología del STEP generado: un único sólido B-rep con una capa cerrada.

Ejecución desde la raíz del proyecto:
    python -m pytest 02_Traductor_OpenVSP_ALAS/codigo/tests/test_exportar_step_cfd.py -v
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

CARPETA = _RP("") / "07_CAD" / "ModelosOpenVSP"
sys.path.insert(0, str(CARPETA))

import exportar_step_cfd as ex  # noqa: E402


def test_seleccionar_conserva_extremos_y_respeta_tolerancia():
    x = np.linspace(0.0, 10.0, 41)
    f = np.stack([np.c_[x, np.sin(x)]], axis=1)
    idx = ex.seleccionar(x, f, 0.01)
    assert idx[0] == 0 and idx[-1] == len(x) - 1
    xi = x[idx]
    err = np.abs(np.interp(x, xi, np.sin(xi)) - np.sin(x)).max()
    assert err < 0.01
    assert len(idx) < len(x)


def test_seleccionar_recta_solo_extremos():
    x = np.linspace(0.0, 1.0, 11)
    f = np.c_[x, 2 * x][:, None, :]
    assert ex.seleccionar(x, f, 1e-9) == [0, 10]


def test_remuestrear_conserva_extremos_y_longitud():
    t = np.linspace(0.0, np.pi, 200)
    c = np.c_[np.cos(t), np.sin(t)]
    r = ex.remuestrear(c, 21)
    assert np.allclose(r[0], c[0]) and np.allclose(r[-1], c[-1])
    assert ex.min_dist_polilinea(c, r).max() < 0.02


def test_perfil_gondola_cerrado_y_monotono_en_x():
    geo = json.loads(ex.GEOMETRIA.read_text(encoding="utf-8"))
    for g in geo["gondolas"].values():
        p = ex.perfil_gondola_cerrada(g)
        assert p[0, 1] == 0.0 and p[-1, 1] == 0.0
        assert np.all(np.diff(p[:, 0]) > 0)
        assert np.all(p[1:-1, 1] > 0)
        assert p[1:-1, 1].max() == pytest.approx(max(g["r_ext"]), rel=0.05)


@pytest.mark.skipif(not ex.SALIDA_STEP.exists(), reason="Falta el STEP: ejecutar exportar_step_cfd.py")
def test_step_un_solido_cerrado():
    txt = ex.SALIDA_STEP.read_text(errors="ignore")
    assert len(re.findall(r"=\s*MANIFOLD_SOLID_BREP\(", txt)) == 1
    assert len(re.findall(r"=\s*CLOSED_SHELL\(", txt)) == 1
    assert "OPEN_SHELL" not in txt
    assert "Carenado_flap" not in txt


@pytest.mark.skipif(not ex.SALIDA_STEP.exists(), reason="Falta el STEP: ejecutar exportar_step_cfd.py")
def test_step_estanco_gmsh():
    gmsh = pytest.importorskip("gmsh")
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "M")
        gmsh.model.occ.importShapes(str(ex.SALIDA_STEP))
        gmsh.model.occ.synchronize()
        vol = gmsh.model.getEntities(3)
        assert len(vol) == 1
        assert gmsh.model.occ.getMass(*vol[0]) > 0
        gmsh.option.setNumber("Mesh.MeshSizeMax", 1.0)
        gmsh.model.mesh.generate(2)
        tris = []
        for _, tag in gmsh.model.getEntities(2):
            tipos, _, nodos = gmsh.model.mesh.getElements(2, tag)
            tris += [np.asarray(n).reshape(-1, 3) for t, n in zip(tipos, nodos) if t == 2]
        t = np.vstack(tris)
        aristas = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
        _, usos = np.unique(aristas, axis=0, return_counts=True)
        assert np.all(usos == 2), "malla de superficie no estanca"
    finally:
        gmsh.finalize()
