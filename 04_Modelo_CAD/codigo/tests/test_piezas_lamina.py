"""Pruebas del criterio de piezas de lámina y de las siluetas simplificadas."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Polygon, box

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))

import piezas_lamina as pl  # noqa: E402
import vectorial as vz  # noqa: E402


def test_omite_piezas_sin_informacion_de_distribucion():
    for n in ("MD_Staff_Keyboard_1La", "UD_Comms_Monitor_2Rb", "MD_Window_Bezels_L",
              "MD_Facade_Seguridad_L_Doors", "MD_Bunk_Mattress_UL1"):
        assert pl.omitir(n), n


def test_conserva_piezas_de_distribucion():
    # Las puertas de la piel (noseDoorL, cargo2) se conservan: vectorial.unir_piel las funde
    # con el fuselaje para que la sección no quede abierta.
    for n in ("MD_Staff_Chair_1La", "MD_Conference_Table", "MD_Door_Panels_L", "MD_Bunk_LL1",
              "MD_Sidewall_L", "MD_Galley_Aft", "fuselage", "LD_C3_Rack_01L", "noseDoorL",
              "cargo2"):
        assert not pl.omitir(n), n


def test_silueta_une_partes_y_quita_huecos():
    # Asiento y respaldo separados 2 cm, con un hueco interior
    asiento = Polygon(box(0, 0, 0.5, 0.5).exterior, [box(0.2, 0.2, 0.3, 0.3).exterior.coords])
    respaldo = box(0.52, 0, 0.6, 0.5)
    s = vz.silueta(MultiPolygon([asiento, respaldo]))
    assert isinstance(s, Polygon)
    assert len(s.interiors) == 0
    assert s.area > 0.29


def test_sin_huecos():
    muro = Polygon(box(0, 0, 4, 1).exterior, [box(1, 0.2, 1.5, 0.8).exterior.coords])
    assert vz.sin_huecos(muro).area == 4.0


def test_cierre_une_tramos_de_muro_entre_ventanas():
    # Dos tramos de panel de 4 cm de espesor separados 0.3 m (hueco de ventana)
    def contorno(x0, x1, e=0.04):
        p = [(x0, 0), (x1, 0), (x1, e), (x0, e)]
        return [[p[i], p[(i + 1) % 4]] for i in range(4)]

    seg = np.array(contorno(0.0, 1.0) + contorno(1.3, 2.3))
    sin = vz.poligonos_corte(seg, cierre=0.0)
    con = vz.poligonos_corte(seg, cierre=0.2)
    assert len(shapely.get_parts(sin)) == 2
    assert len(shapely.get_parts(con)) == 1
    # Los extremos abiertos se conservan
    assert con.bounds[0] <= 0.0 and con.bounds[2] >= 2.3
