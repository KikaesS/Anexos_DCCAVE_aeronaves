"""Pruebas de la extracción del perfil del morro del CAD."""

import numpy as np

from verificacion_md2 import perfil_morro_cad as p


def test_densificar_reparte_puntos_en_el_segmento():
    puntos = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    lineas = np.array([2, 0, 1])
    d = p.densificar(puntos, lineas, paso=0.1)
    assert d[:, 0].min() == 0.0 and d[:, 0].max() == 1.0
    assert len(d) >= 12


def test_contorno_envolvente_de_un_circulo():
    t = np.linspace(0, 2 * np.pi, 2000)
    pts = np.column_stack([5 + np.cos(t), np.zeros_like(t), np.sin(t)])
    dd, sup, inf = p.contorno(pts, 6.0, 1.0)
    i = np.argmin(np.abs(dd - 1.0))
    assert sup[i] > 0.99 and inf[i] < -0.99


def test_perfil_guardado():
    if not p.CSV.exists():
        return
    d, sup, inf = p.leer()
    assert np.all(sup >= inf) and inf.min() == 0.0
