"""Pruebas de las comprobaciones normativas y de masas de la cabina."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import math
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

import comprobaciones as c  # noqa: E402
import distribucion as d  # noqa: E402

GEOMETRIA = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "render" / "geometria.npz"
requiere_cad = pytest.mark.skipif(not GEOMETRIA.exists(), reason="falta geometria.npz")


def test_valores_normativos_en_metros():
    assert c.SEPARACION_MAX_SALIDAS_M == pytest.approx(18.288)
    assert c.PASO_TIPO_A_M == pytest.approx(0.9144)
    assert c.PASILLO_BAJO_M == pytest.approx(0.381)
    assert c.PASILLO_ALTO_M == pytest.approx(0.508)
    assert c.AIRE_FRESCO_KG_MIN == pytest.approx(0.2495, abs=1e-4)


def test_plazas_pasaje_excluyen_vuelo_y_tcp():
    pax = c.plazas_pasaje()
    tcp = sum(z.total_plazas for z in d.ZONAS if z.area is d.Area.PUERTA)
    vuelo = sum(z.total_plazas for z in d.ZONAS if z.area is d.Area.VUELO)
    assert pax["superior"] + pax["principal"] + tcp + vuelo == d.OCUPACION_TOTAL


def test_salidas_principal_cumplen_capacidad_y_separacion():
    r = {x.clave: x for x in c.comprobar_salidas()}
    assert r["25.807(g) principal"].cumple
    assert r["25.807(f)(4)"].cumple
    assert r["25.813(a) paso"].cumple
    # Entre bordes de P4 y P5 del ACAP: 60.8 - 46.3 - 1.07 = 13.43 m
    assert r["25.807(f)(4)"].valor == "máx. 13.4 m"


def test_puertas_interiores_enclavadas_en_cad():
    r = {x.clave: x for x in c.comprobar_salidas()}
    assert len(c.puertas_enclavadas()) == 11
    assert r["25.813(e)"].cumple is True


def test_ocupacion_superior_dentro_del_limite_mas_restrictivo():
    r = {x.clave: x for x in c.comprobar_salidas()}
    assert c.OCUPACION_SUPERIOR_SC == {"A": 110, "C": 55, "I": 45}
    assert r["SC 25-446-SC 1(a)"].cumple is (c.plazas_pasaje()["superior"] <= 45)


@requiere_cad
def test_salida_superior_libre_tras_mover_consolas():
    centro, ancho = c.salida_superior()
    assert 14.9 < centro < 15.5 and 1.0 < ancho < 1.3
    assert c.obstaculos_salida_superior() == []


@requiere_cad
def test_obstaculos_salida_superior_detecta_consolas():
    # Un hueco ficticio sobre el puesto 3 (16.26-17.66 m) debe detectar sus piezas
    obst = c.obstaculos_salida_superior(salida=(16.9, 1.18))
    assert "UD_Comms_Desk_3L" in obst and "UD_Comms_Desk_3R" in obst


def test_puertas_no_enclavadas_se_detectan(monkeypatch):
    monkeypatch.setattr(c, "puertas_enclavadas", lambda: [])
    r = {x.clave: x for x in c.comprobar_salidas()}
    assert r["25.813(e)"].cumple is False
    assert r["25.813(e)"].valor.startswith("31 de 31")


def test_literas_de_dos_niveles():
    assert c.niveles_litera("UD_Bunk_L") == 2
    assert c.niveles_litera("MD_Bunk_Mattress_UL1") == 1


def test_miles():
    assert c.miles(2500) == "2500"
    assert c.miles(11600) == "11 600"


def test_centrado_es_media_ponderada():
    cargas = [c.Carga("a", "RF-01", 100.0, 10.0, 0.0, ""),
              c.Carga("b", "RF-08", 300.0, 20.0, 0.0, "")]
    r = c.resumen_centrado(cargas, mac_le=15.0, mac=10.0)
    assert r["total"]["masa_kg"] == 400.0
    assert r["total"]["s_cg_m"] == pytest.approx(17.5)
    assert r["total"]["pct_mac"] == pytest.approx(25.0)
    assert r["carga_de_pago"]["s_cg_m"] == pytest.approx(10.0)
    assert r["equipos_mision"]["s_cg_m"] == pytest.approx(20.0)


def test_centrado_por_defecto_en_la_cma_de_alas():
    # Misma referencia que la memoria: CMA de 9.81 m desde 33.02 m
    cargas = [c.Carga("a", "RF-01", 100.0, c.CMA_BORDE_ATAQUE_M + c.CMA_M, 0.0, "")]
    assert c.resumen_centrado(cargas)["total"]["pct_mac"] == pytest.approx(100.0)
    assert (c.CMA_BORDE_ATAQUE_M, c.CMA_M) == (33.02, 9.81)


@requiere_cad
def test_oxigeno_minimo():
    _, datos = c.comprobar_oxigeno()
    esperado = (math.ceil(datos["plazas_cabina"] * 1.1) + datos["literas"]
                + 2 * datos["aseos_cad"])
    assert datos["unidades_minimas"] == esperado
    assert datos["literas_cad"] == datos["literas"]


@requiere_cad
def test_pasillo_lateral_cumple_25_815():
    res, perfiles = c.comprobar_pasillos()
    assert all(r.cumple for r in res)
    for p in perfiles.values():
        ancho = p["ancho"][~np.isnan(p["ancho"])]
        assert ancho.max() <= d.ANCHO_PASILLO_M + 0.01


@requiere_cad
def test_cargas_conservan_masas_de_requisitos():
    cargas = c.cargas_cabina()
    personas = sum(x.masa_kg for x in cargas if x.grupo not in ("RF-07", "RF-08"))
    esperado = sum(n * c.MASA_GRUPO[g] for z in d.ZONAS for g, n in z.plazas.items())
    assert personas == pytest.approx(esperado)
    assert all(0.0 < x.s_m < 70.0 for x in cargas)
