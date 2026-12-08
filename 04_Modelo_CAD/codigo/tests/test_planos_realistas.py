"""Pruebas de las plantas realistas: franjas de transición, salidas, leyenda y formato."""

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

VISTAS = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "render" / "vistas.json"
REALISTA = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "realista" / "vistas_realistas.json"
pytestmark = pytest.mark.skipif(not VISTAS.exists(), reason="faltan las vistas del CAD")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

pr = pytest.importorskip("planos_realistas")
import distribucion as d  # noqa: E402


def test_franjas_de_transicion_frente_a_las_puertas():
    franjas = pr.franjas_transicion()
    assert franjas["superior"] == [] and franjas["inferior"] == []
    principal = franjas["principal"]
    assert len(principal) == len(d.PUERTAS_PRINCIPAL_M)
    for (a, b), p in zip(principal, d.PUERTAS_PRINCIPAL_M):
        assert a < p < b
        assert b - a == pytest.approx(d.ZONA_LIBRE_PUERTA_M, abs=0.05)


def test_llaves_alternan_zonas_y_transiciones_sin_solape():
    tramos = pr.tramos_zona("principal")
    assert sum(t.numero is None for t in tramos) == len(d.PUERTAS_PRINCIPAL_M)
    for t0, t1 in zip(tramos, tramos[1:]):
        assert t0.s1 <= t1.s0 + 1e-6


def test_salidas_marcadas():
    assert len(pr.salidas("principal")) == 5
    assert len(pr.salidas("superior")) == 1
    assert pr.salidas("inferior") == []


def test_leyenda_de_suelos_cubre_todas_las_zonas_con_uso():
    areas = {area for area, _ in pr.LEYENDA_SUELOS}
    usadas = {z.area for z in d.ZONAS} - {d.Area.PUERTA, d.Area.NO_UTIL}
    assert usadas <= areas


def test_sin_cortes_une_cifra_y_unidad():
    assert pr.sin_cortes("equipaje y 72 h") == "equipaje y 72" + pr.lp.ESPACIO_FIJO + "h"
    assert pr.sin_cortes("Cabina de vuelo") == "Cabina de vuelo"


@pytest.mark.skipif(not REALISTA.exists(), reason="faltan los renders realistas")
def test_figura_cabe_en_el_bloque_de_texto():
    fig = pr.figura()
    try:
        w, h = fig.get_size_inches() * 25.4
        assert w <= pr.lp.FIG_VERTICAL[0] + 1e-6
        assert h <= pr.lp.FIG_VERTICAL[1] + 1e-6
        textos = [t for t in fig.axes[0].texts if t.get_text().strip()]
        assert min(t.get_fontsize() for t in textos) >= pr.lp.FS_MIN
        assert not any(pr.lp.SIGLAS_ASIGNATURA in t.get_text() for t in textos)
    finally:
        plt.close(fig)


@pytest.mark.skipif(not REALISTA.exists(), reason="faltan los renders realistas")
def test_composicion_usa_el_exterior_fuera_del_tramo_con_suelo():
    m = pr.meta()["planta_principal"]
    img, (ui, ud, sf, si) = pr.componer("principal", m)
    ext = plt.imread(pr.REALISTA / m["exterior"])
    filas = img.shape[0]
    fila_morro = int((0.5 - si) / (sf - si) * filas)     # s = 0.5 m, antes del suelo
    assert np.array_equal(img[fila_morro], ext[fila_morro])


def _perfil_disponible() -> bool:
    return REALISTA.exists() and "perfil" in pr.meta()


@pytest.mark.skipif(not _perfil_disponible(), reason="falta el render del perfil")
def test_perfil_cabe_en_la_pagina_apaisada():
    fig = pr.figura_perfil()
    try:
        w, h = fig.get_size_inches() * 25.4
        assert w <= pr.lp.FIG_SECCIONES[0] + 1e-6
        assert h <= pr.lp.FIG_SECCIONES[1] + 1e-6
        textos = [t for t in fig.axes[0].texts if t.get_text().strip()]
        assert min(t.get_fontsize() for t in textos) >= pr.lp.FS_MIN
        # Sin números de zona: solo los de la escala de estaciones
        numeros = {t.get_text() for t in textos if t.get_text().isdigit()}
        assert numeros <= {str(k) for k in range(0, 80, 10)}
        # Salidas: cinco puertas tipo A, el par superior y el símbolo de la clave
        verdes = [p for p in fig.axes[0].patches if isinstance(p, matplotlib.patches.Circle)]
        assert len(verdes) == len(pr.salidas("principal")) + len(pr.salidas("superior")) + 1
    finally:
        plt.close(fig)


@pytest.mark.skipif(not _perfil_disponible(), reason="falta el render del perfil")
def test_perfil_usa_el_exterior_en_morro_y_cola():
    info = pr.meta()["perfil"]
    img, (si, sf, z0, z1) = pr.componer_perfil(info)
    ext = plt.imread(pr.REALISTA / info["exterior"])
    cols = img.shape[1]
    for s in (0.5, sf - 2.0):                       # radomo y cono de cola
        c = int((s - si) / (sf - si) * cols)
        assert np.array_equal(img[:, c], ext[:, c])


def _secciones_disponibles() -> bool:
    return REALISTA.exists() and all(f"seccion_{c}" in pr.meta() for c, _ in pr.SECCIONES)


@pytest.mark.skipif(not _secciones_disponibles(), reason="faltan los renders de las secciones")
def test_secciones_caben_y_dibujan_el_corte():
    fig = pr.figura_secciones()
    try:
        w, h = fig.get_size_inches() * 25.4
        assert w <= pr.lp.FIG_VERTICAL[0] + 1e-6
        assert h <= pr.lp.FIG_VERTICAL[1] + 1e-6
        ax = fig.axes[0]
        assert min(t.get_fontsize() for t in ax.texts) >= pr.lp.FS_MIN
        cortes = [c for c in ax.patches if (c.get_gid() or "").startswith("Corte/")]
        # Revestimiento exterior trazado y suelos macizos en las tres secciones
        assert sum(c.get_gid() == "Corte/piel" for c in cortes) == len(pr.SECCIONES)
        assert sum(c.get_gid() == "Corte/suelo_relleno" for c in cortes) == len(pr.SECCIONES)
        # Tabiques macizos en otro color que el revestimiento exterior
        piel = next(c for c in cortes if c.get_gid() == "Corte/piel")
        tabique = next(c for c in cortes if c.get_gid() == "Corte/tabique_relleno")
        assert tuple(tabique.get_facecolor()) != tuple(piel.get_edgecolor())
    finally:
        plt.close(fig)


def test_tipos_de_corte_tienen_estilo_y_rotulo():
    assert set(pr.ESTILO_CORTE) == {"piel", "suelo", "tabique", "revestimiento"}
    assert len({v[0] for v in pr.ESTILO_CORTE.values()}) >= 3
    assert all(v[3] for v in pr.ESTILO_CORTE.values())


@pytest.mark.skipif(not REALISTA.exists(), reason="faltan los renders realistas")
def test_contenedores_ake_en_trazo_sobre_la_bodega_trasera():
    huellas = pr.meta()["planta_inferior"].get("en_trazo", [])
    assert len(huellas) == 6
    fig = pr.figura()
    try:
        rect = [p for p in fig.axes[0].patches if p.get_gid() == "Contenedores/huella"]
        assert len(rect) == 6
    finally:
        plt.close(fig)
    # El suelo de la bodega se ve y su color difiere del granel de la cubierta inferior
    carga = np.array(pr.color_suelo(d.Area.CARGA))
    granel = np.array(pr.color_suelo((d.Area.SERVICIO, "inferior")))
    assert np.abs(carga - granel).max() > 0.03


@pytest.mark.skipif(not REALISTA.exists(), reason="faltan los renders realistas")
def test_plantas_incluyen_accesos_de_la_cubierta_principal():
    fig = pr.figura()
    try:
        ax = fig.axes[0]
        gids = [a.get_gid() for a in ax.get_children()]
        assert gids.count("Recorridos/ruta") == len(pr.lp.recorridos_tipo())
        controles = [p for p in ax.patches if p.get_gid() == "Accesos/control"]
        assert len(controles) == len(pr.lp.PUNTOS_CONTROL) + 1          # + clave
        puertas = [t.get_text() for t in ax.texts if t.get_gid() == "Accesos/puerta"]
        assert puertas == [f"P{i}" for i in range(1, 6)]
        cotas = [t.get_text() for t in ax.texts
                 if t.get_gid() == "Accesos/cota" and t.get_text()]
        assert len(cotas) == 4 and all(float(c.split()[0]) <= 18.3 for c in cotas)
        # La leyenda cabe en la figura
        r = fig.canvas.get_renderer()
        assert min(t.get_window_extent(r).y0 for t in ax.texts) >= 0
    finally:
        plt.close(fig)


def test_grupos_de_la_leyenda_siguen_los_niveles_de_acceso():
    grupos = pr.grupos_leyenda()
    assert [g for g, _ in grupos[:4]] == [n.nombre for n in pr.lp.NIVELES]
    assert sum(len(e) for _, e in grupos) == len(pr.LEYENDA_SUELOS)
    assert all(e for _, e in grupos)


@pytest.mark.skipif(not (pr.lp.FIGURAS_MEMORIA / "fig_2_perfil_realista.png").exists()
                    or not (pr.lp.EDITABLES / "fig_3_secciones_realistas.svg").exists(),
                    reason="faltan el perfil y las secciones generados")
def test_perfil_y_secciones_caben_en_la_pagina_apaisada(tmp_path):
    from PIL import Image
    from lxml import etree

    png, svg = pr.figura_perfil_secciones(tmp_path / "f.png", tmp_path / "f.svg")
    w, h = (v / pr.PPP_MEMORIA * 25.4 for v in Image.open(png).size)
    assert w == pytest.approx(pr.lp.FIG_SECCIONES[0], abs=0.1)
    assert h <= 145.0                                  # 160 mm útiles menos el pie
    raiz = etree.parse(str(svg), etree.XMLParser(huge_tree=True)).getroot()
    # Grupos planos, sin <svg> anidados ni ids repetidos (Affinity no los lleva bien)
    assert [e.get("id") for e in raiz] == ["Perfil", "Secciones"]
    assert not raiz.findall(".//{http://www.w3.org/2000/svg}svg")
    ids = [e.get("id") for e in raiz.iter() if isinstance(e.tag, str) and e.get("id")]
    assert len(ids) == len(set(ids))
    import re
    refs = {r for e in raiz.iter() if isinstance(e.tag, str) for v in e.attrib.values()
            for r in re.findall(r"url\(#([^)]+)\)", v)}
    assert refs <= set(ids)
    texto = "".join(raiz.itertext())
    assert "CRITERIOS DE" not in texto.upper()


@pytest.mark.skipif(not REALISTA.exists(), reason="faltan los renders realistas")
def test_radomo_en_discontinua_sobre_la_cubierta_superior():
    huellas = pr.meta()["planta_superior"].get("por_encima", {})
    if not huellas:
        pytest.skip("el render de la planta superior no trae lo que queda por encima")
    pts = np.asarray(huellas["Radomo SATCOM"])
    # Sobre el centro de comunicaciones y centrado en el plano de simetría
    assert pts[:, 1].min() > 10.0 and pts[:, 1].max() < 21.5
    assert abs(pts[:, 0].max() + pts[:, 0].min()) < 0.05
    fig = pr.figura()
    try:
        ax = fig.axes[0]
        contornos = [p for p in ax.patches if p.get_gid() == "Por_encima/contorno"]
        assert len(contornos) == 1 and contornos[0].get_linestyle() != "-"
    finally:
        plt.close(fig)


def test_poligonos_de_corte_cierran_un_tabique():
    # Rectángulo de 0.1 x 2 m dado como cuatro segmentos sueltos
    r = np.array([[[0, 0], [0.1, 0]], [[0.1, 0], [0.1, 2]], [[0.1, 2], [0, 2]], [[0, 2], [0, 0]]],
                 dtype=float)
    polis = pr.poligonos_corte(r)
    assert len(polis) == 1
    x, y = polis[0][:, 0], polis[0][:, 1]
    assert 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) == pytest.approx(0.2)
    # Una curva abierta (revestimiento sin espesor) no da relleno
    assert pr.poligonos_corte(r[:3]) == []


def test_contorno_une_segmentos_sueltos():
    # Arco de 200 segmentos (piel sin espesor) y tabique troceado en 40 segmentos por lado
    t = np.linspace(0.0, np.pi, 201)
    arco = np.stack([np.c_[np.cos(t[:-1]), np.sin(t[:-1])], np.c_[np.cos(t[1:]), np.sin(t[1:])]],
                    axis=1)
    c = pr.contorno_corte(arco, rellenar=False)
    assert len(c.trazos) == 1 and not c.areas
    assert c.vertices < 60                       # simplificado bajo la tolerancia
    y = np.linspace(0.0, 2.0, 41)
    lados = [np.c_[np.zeros(40), y[:-1], np.zeros(40), y[1:]],
             np.c_[np.full(40, 0.1), y[:-1], np.full(40, 0.1), y[1:]],
             np.array([[0, 0, 0.1, 0], [0, 2, 0.1, 2]])]
    tabique = np.concatenate(lados).reshape(-1, 2, 2)
    c = pr.contorno_corte(tabique, rellenar=True)
    assert len(c.areas) == 1 and not c.trazos
    assert len(c.areas[0][0]) == 5               # rectángulo cerrado: 4 vértices más el cierre


@pytest.mark.skipif(not _secciones_disponibles(), reason="faltan los renders de las secciones")
def test_secciones_rellenan_tabiques_y_suelos():
    fig = pr.figura_secciones()
    try:
        gids = [c.get_gid() for c in fig.axes[0].patches]
        assert gids.count("Corte/suelo_relleno") == len(pr.SECCIONES)
        assert "Corte/tabique_relleno" in gids
        # Un objeto por tipo y sección, no uno por segmento de la malla
        assert sum(g.startswith("Corte/") for g in gids if g) <= 4 * 2 * len(pr.SECCIONES)
    finally:
        plt.close(fig)


def test_opaco_dentro_rellena_huecos_sin_tocar_el_exterior():
    img = np.zeros((4, 4, 4))
    img[1:3, 1:3] = (0.0, 0.0, 0.0, 0.5)         # ventana semitransparente
    dentro = np.zeros((4, 4), dtype=bool)
    dentro[1:3, 1:3] = True
    out = pr.opaco_dentro(img, dentro)
    assert np.all(out[1:3, 1:3, 3] == 1.0)
    assert np.allclose(out[1, 1, :3], 0.5)       # mezcla con el fondo blanco
    assert np.all(out[0, :, 3] == 0.0)           # fuera de la silueta sigue transparente
