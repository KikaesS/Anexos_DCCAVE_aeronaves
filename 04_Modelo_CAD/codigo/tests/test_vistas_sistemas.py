"""Pruebas de las vistas en perspectiva, del esquema de sistemas y de la carga en ALAS (cap. 11)."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import re
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

vc = pytest.importorskip("vistas_cabina")
es = pytest.importorskip("esquema_sistemas")
fa = pytest.importorskip("figura_alas_cabina")
import distribucion as d  # noqa: E402
from lxml import etree  # noqa: E402

ZONAS = {z.nombre: z for z in d.ZONAS}
SALA = {"cabina_vuelo": "Cabina de vuelo",
        "descanso_tripulacion": "Descanso de tripulación de vuelo",
        "comunicaciones": "Centro de comunicaciones",
        "suite": "Suite presidencial", "aseo_suite": "Suite presidencial",
        "despacho": "Despacho presidencial", "conferencias": "Sala de conferencias",
        "estado_mayor": "Estado mayor", "medica": "Suite médica", "seguridad": "Seguridad",
        "descanso_relevo": "Descanso de relevo", "literas_relevo": "Descanso de relevo",
        "prensa": "Prensa y acompañantes", "bodega_c3": "Bodega delantera: equipos C3"}
SVG = "{http://www.w3.org/2000/svg}"


def test_paso_a_mundo_respeta_el_sentido_de_los_ejes():
    a = vc.a_mundo(10.0, 0.0, 0.0, "principal")
    b = vc.a_mundo(20.0, 1.0, 1.0, "principal")
    assert b[0] < a[0]                    # a popa, x de mundo decrece
    assert b[1] == pytest.approx(-1.0)    # estribor (u > 0) es y de mundo negativa
    assert b[2] - a[2] == pytest.approx(1.0)
    assert a[2] == pytest.approx(vc.Z_SUELO["principal"])


@pytest.mark.parametrize("v", vc.VISTAS, ids=lambda v: v.clave)
def test_camaras_dentro_de_su_sala_y_bajo_el_techo(v):
    s, u, h = v.camara
    s0, s1 = v.sala
    assert s0 <= s <= s1 and s0 - 0.5 <= v.objetivo[0] <= s1 + 0.5
    assert abs(u) < d.SEMIANCHO_CABINA_M
    assert 0.5 < h < 2.3
    if v.clave in SALA:
        z = ZONAS[SALA[v.clave]]
        assert z.x0 <= s <= z.x1
    pos, obj = vc.camara_mundo(v)
    assert np.linalg.norm(obj - pos) > 1.5            # el aseo mide 1.5 m de fondo


def test_vistas_cubren_las_salas_principales():
    claves = [v.clave for v in vc.VISTAS]
    assert len(claves) == len(set(claves))
    assert {"cabina_vuelo", "aseo_suite", "bodega_c3"} <= set(claves)
    assert {v.cubierta for v in vc.VISTAS} == {"superior", "principal", "inferior"}
    # Focal moderada: sin gran angular extremo salvo en recintos de menos de 2 m
    assert all(16.0 <= v.focal_mm <= 28.0 for v in vc.VISTAS)
    assert len(vc.VISTAS) % 3 == 0          # cuadrícula de tres columnas completa


def test_figura_de_vistas(tmp_path):
    if not all((vc.SALIDA / f"{v.clave}.png").exists() for v in vc.VISTAS):
        pytest.skip("faltan los renders de las vistas")
    png, svg = vc.figura_vistas(tmp_path / "v.png", tmp_path / "v.svg")
    texto = svg.read_text(encoding="utf-8")
    assert all(v.titulo in texto for v in vc.VISTAS)
    assert png.stat().st_size > 0
    copias = vc.copiar_vistas((tmp_path / "salas",))
    assert [c.name for c in copias][0] == f"01_{vc.VISTAS[0].clave}.png"
    assert len(copias) == len(vc.VISTAS)


def test_zonas_del_esquema_salen_de_la_distribucion():
    com = ZONAS["Centro de comunicaciones"]
    c3 = ZONAS["Bodega delantera: equipos C3"]
    assert es.COMUNICACIONES == (com.x0, com.x1)
    assert es.BODEGA_C3 == (c3.x0, c3.x1)
    assert es.RADOMO[0] >= com.x0 and es.RADOMO[1] <= com.x1


def test_antenas_cubren_los_tres_enlaces():
    ants = es.antenas()
    tipos = {a.tipo for a in ants}
    assert {"satcom_aehf", "satcom_banda_ancha", "vhf_uhf", "hf"} <= tipos
    for a in ants:
        if a.tipo.startswith("satcom"):
            # Los terminales SATCOM van dentro del radomo
            assert es.RADOMO[0] <= a.s[0] < a.s[1] <= es.RADOMO[1]
    assert any(a.z[0] > 0 for a in ants if a.tipo == "vhf_uhf")
    assert any(a.z[0] < 0 for a in ants if a.tipo == "vhf_uhf")


def test_flecha_es_linea_mas_punta():
    L = es.Lienzo()
    es.flecha(L, "F", [(0, 0), (0, 50)], doble=True)
    xml = "\n".join(L.partes)
    assert xml.count("<path") == 3      # línea y dos puntas, como en Affinity
    assert 'id="F"' in xml


def _comprobar_svg(ruta: Path):
    raiz = etree.parse(str(ruta)).getroot()
    ids = [e.get("id") for e in raiz.iter() if e.get("id")]
    assert len(ids) == len(set(ids))
    assert not [e for e in raiz.iter(f"{SVG}svg") if e is not raiz]
    alto = float(raiz.get("viewBox").split()[3])
    assert all(float(r.get("height")) == pytest.approx(alto)
               for r in raiz.iter(f"{SVG}rect") if r.get("id") == "Fondo")
    return raiz


@pytest.mark.skipif(not (es.VISTAS / "silueta_perfil.json").exists(),
                    reason="falta la silueta del CAD")
def test_esquema_de_sistemas_editable(tmp_path):
    ruta = es.figura(tmp_path / "s.svg", tmp_path / "e.svg")
    raiz = _comprobar_svg(ruta)
    grupos = {g.get("id") for g in raiz.iter(f"{SVG}g")}
    assert {"Avion", "Radomo", "Antenas", "Rotulos", "Centro_comunicaciones", "Bodega_C3",
            "Red_mando", "Red_Casa_Blanca", "Red_prensa", "Control_vuelo"} <= grupos
    textos = " ".join("".join(t.itertext()) for t in raiz.iter(f"{SVG}text"))
    for t in ("Antena HF", "Antenas VHF/UHF", "Terminal SATCOM AEHF", "Radomo dorsal"):
        assert t in textos
    # Estilo de la memoria: Times New Roman y los grises y verdes de sus esquemas
    texto = ruta.read_text(encoding="utf-8")
    assert "Times New Roman" in texto and es.VERDE in texto and es.TINTA in texto
    assert (tmp_path / "e.svg").read_text(encoding="utf-8") == texto


def test_figura_de_alas_con_rotulos_separados(tmp_path):
    if not (fa.CASO / "payload_layout.json").exists():
        pytest.skip("falta el caso de ALAS")
    ruta = fa.figura(tmp_path / "a.svg", tmp_path / "b.svg")
    raiz = _comprobar_svg(ruta)
    # Un rótulo por grupo de masas, sin textos repetidos uno encima de otro
    textos = [(float(t.get("x")), float(t.get("y")))
              for t in raiz.iter(f"{SVG}text") if "".join(t.itertext()).strip()]
    assert len(textos) == len(set(textos))
    assert len(re.findall(r'id="Masa_', ruta.read_text(encoding="utf-8"))) >= 6
