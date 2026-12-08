"""Pruebas de accesos_svg: accesos añadidos sobre la versión editada a mano de las plantas."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

a = pytest.importorskip("accesos_svg")
from lxml import etree  # noqa: E402

pytestmark = pytest.mark.skipif(not a.ENTRADA.exists(), reason="falta la versión editada del SVG")


@pytest.fixture(scope="module")
def resultado(tmp_path_factory):
    salida = tmp_path_factory.mktemp("svg") / "accesos.svg"
    info = a.anadir_accesos(a.ENTRADA, salida)
    raiz = etree.parse(str(salida), etree.XMLParser(huge_tree=True)).getroot()
    return info, raiz


def _textos(raiz) -> list[str]:
    return ["".join(t.itertext()) for t in raiz.iter(f"{{{a.SVG}}}text")]


def test_matriz_compone_traslacion_y_escala():
    m = a.matriz("matrix(2,0,0,3,10,20)")
    assert np.allclose(m @ (1.0, 1.0, 1.0), (12.0, 23.0, 1.0))
    assert np.allclose(a.matriz(None), np.eye(3))


def test_escala_de_la_planta_principal_es_la_del_render():
    raiz = etree.parse(str(a.ENTRADA), etree.XMLParser(huge_tree=True)).getroot()
    pl = a.planta_principal(raiz)
    assert pl.px_m == pytest.approx(72.44, abs=0.05)
    # La puerta 1 cae sobre los círculos de salida del usuario
    s1 = a.pr.salidas("principal")[0]
    assert pl.y(s1) == pytest.approx(973.7, abs=3.0)


def test_leyenda_del_usuario_se_conserva_y_cabe(resultado):
    info, raiz = resultado
    original = etree.parse(str(a.ENTRADA), etree.XMLParser(huge_tree=True)).getroot()
    assert set(_textos(original)) <= set(_textos(raiz))
    assert 0.6 < info["k"] <= 1.0
    assert info["y_fin"] <= info["alto"] - a.MARGEN_INFERIOR + 1e-6


def test_muestras_siguen_a_su_texto(resultado):
    """Tras mover la leyenda, cada muestra queda a la altura de su entrada."""
    _, raiz = resultado
    ley = a.leyenda_usuario(raiz)
    filas = [(a.matriz_global(t) @ (0.0, 0.0, 1.0))[1]
             for g in raiz.find(".//s:g[@id='etiquetas']", a.NS) for t in g.iter(f"{{{a.SVG}}}text")
             if t.get("y") in (None, "0px", "0")]
    centros = [0.5 * (c[1] + c[3]) for c in (a.caja_global(e) for e in ley.elementos[1:]) if c]
    for y in filas:
        assert min(abs(y - ley.base_sobre_centro - c) for c in centros) < 0.35 * ley.paso


def test_capas_de_accesos_en_la_planta(resultado):
    _, raiz = resultado
    capas = {g.get("id") for g in raiz.iter(f"{{{a.SVG}}}g")}
    assert {"Recorridos", "Controles", "Puertas", "Cotas", "Leyenda_accesos"} <= capas
    rec = raiz.find(".//s:g[@id='Recorridos']", a.NS)
    assert len(rec) == len(a.lp.recorridos_tipo())
    ctl = raiz.find(".//s:g[@id='Controles']", a.NS)
    assert len(ctl) == len(a.lp.PUNTOS_CONTROL)
    puertas = ["".join(t.itertext()) for t in raiz.find(".//s:g[@id='Puertas']", a.NS)]
    assert puertas == [f"P{i}" for i in range(1, 6)]


def test_niveles_con_guion_y_sin_punto_medio(resultado):
    _, raiz = resultado
    textos = _textos(raiz.find(".//s:g[@id='Leyenda_accesos']", a.NS))
    assert "NIVELES DE ACCESO:" in textos and "ACCESOS:" in textos
    niveles = [t for t in textos if t.startswith("Nivel")]
    assert niveles == list(a.NIVELES_TEXTO)
    assert all(" - " in t and "·" not in t for t in niveles)
