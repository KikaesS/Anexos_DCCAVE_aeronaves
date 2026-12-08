"""Pruebas de la lectura de la planta de ALAS para la figura del capítulo 10."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
import fig_planta_alas as fp  # noqa: E402

faltan_resultados = pytest.mark.skipif(
    not (fp.CORRIDA_RAYMER / "plots" / "landing_gear_planform.json").exists(),
    reason="faltan los resultados de ALAS")


def test_paleta_clara_sin_intercambio_de_colores():
    # El blanco de los títulos pasa a negro y el fondo oscuro a blanco, sin que el
    # segundo reemplazo deshaga el primero.
    svg = '<rect fill="#1e1e1e"/><text fill="#FFFFFF">T</text><line stroke="#2563eb"/>'
    assert fp.a_paleta_clara(svg) == ('<rect fill="#ffffff"/><text fill="#000000">T</text>'
                                      '<line stroke="#2563eb"/>')


@faltan_resultados
def test_tres_vistas_sin_colores_oscuros():
    svg = fp.a_paleta_clara((fp.CORRIDA_747 / "plots" / "threeview.svg").read_text(encoding="utf-8"))
    assert "#1e1e1e" not in svg and "#cccccc" not in svg
    assert svg.count('fill="#ffffff"') == 1


@faltan_resultados
def test_tres_vistas_sin_rotulos_en_ingles():
    svg = fp.traducir((fp.CORRIDA_747 / "plots" / "threeview.svg").read_text(encoding="utf-8"))
    textos = set(fp.re.findall(r">([^<>]*[A-Za-z][^<>]*)<", svg))
    assert textos <= set(fp.ROTULOS.values())
    assert "<title>Tres vistas e isométrica</title>" in svg


@faltan_resultados
def test_leyenda_sin_solapes():
    svg = fp.recolocar_leyenda(fp.traducir(
        (fp.CORRIDA_747 / "plots" / "threeview.svg").read_text(encoding="utf-8")))
    entradas = fp.entradas_leyenda(svg)
    assert [m.group(9) for m in entradas] == ["Ala", "Estabilizador horizontal", "Deriva", "Fuselaje"]
    for a, b in zip(entradas, entradas[1:]):
        fin_texto = float(a.group(7)) + fp.ANCHO_CARACTER_PX * len(a.group(9))
        assert float(b.group(2)) > fin_texto
    assert 0 < float(entradas[0].group(2)) and fin_texto < 800


@faltan_resultados
def test_planta_de_raymer_en_ejes_de_la_memoria():
    polys = fp.poligonos(fp.CORRIDA_RAYMER)
    fus = [p for p in polys if fp.tipo(p) == "fuselaje"]
    assert len(fus) == 1
    assert min(fus[0]["x"]) == pytest.approx(0.0, abs=0.05)
    assert max(fus[0]["x"]) == pytest.approx(74.22, abs=0.05)
    alas = [p for p in polys if fp.tipo(p) == "superficie" and max(p["x"]) < 60]
    assert sorted(fp.lado(p) for p in alas) == [-1, 1]
    assert max(max(abs(v) for v in p["y"]) for p in alas) == pytest.approx(32.5, abs=0.05)


@faltan_resultados
def test_ruedas_del_tren_ajustado():
    ruedas = [p for p in fp.poligonos(fp.CORRIDA_RAYMER) if fp.tipo(p) == "rueda"]
    principales = [p for p in ruedas if sum(p["x"]) / len(p["x"]) > 20]
    # 4 patas de 4 ruedas, y las de ala centradas en ±5.5 m, a 36.31 m.
    assert len(principales) == 16
    ala = [p for p in principales if abs(sum(p["y"]) / len(p["y"])) > 4]
    xm = sum(sum(p["x"]) / len(p["x"]) for p in ala) / len(ala)
    assert xm == pytest.approx(36.31, abs=0.1)
