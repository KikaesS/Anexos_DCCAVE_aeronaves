"""Pruebas de las imágenes de las pantallas de la cabina de vuelo (pantallas_cabina.py)."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(_RP("02_Codigo") / "cabina"))

pc = pytest.importorskip("pantallas_cabina")
Image = pytest.importorskip("PIL.Image")


def test_genera_las_cuatro_pantallas_en_proporcion_3_2(tmp_path):
    rutas = pc.generar(tmp_path)
    assert set(rutas) == {"pfd", "nd", "eicas", "mfd", "panel_superior"}
    for nombre in pc.PANTALLAS:
        with Image.open(rutas[nombre]) as im:
            assert im.size == (pc.PIXELES * 3 // 2, pc.PIXELES)


def test_panel_superior_alargado_de_proa_a_popa(tmp_path):
    with Image.open(pc.panel_superior(tmp_path / "p.png")) as im:
        ancho, alto = im.size
    assert ancho > 2 * alto                 # 2 m de largo por 0.9 m de ancho


def test_el_pfd_muestra_cielo_y_tierra(tmp_path):
    with Image.open(pc.generar(tmp_path)["pfd"]) as im:
        a = np.asarray(im.convert("RGB"), dtype=float)
    centro = a.shape[1] // 2
    arriba, abajo = a[a.shape[0] // 4, centro], a[3 * a.shape[0] // 4, centro]
    assert arriba[2] > arriba[0]          # azul arriba
    assert abajo[0] > abajo[2]            # marrón abajo


def test_pantallas_oscuras_salvo_el_pfd(tmp_path):
    """ND, EICAS y MFD tienen fondo negro, como las pantallas reales en crucero."""
    rutas = pc.generar(tmp_path)
    for nombre in ("nd", "eicas", "mfd"):
        with Image.open(rutas[nombre]) as im:
            assert np.asarray(im.convert("L")).mean() < 60
