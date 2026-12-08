"""Pruebas del modelo OpenVSP del 747-8I (02_Traductor_OpenVSP_ALAS/ModelosOpenVSP).

Comprueban la geometría de referencia frente a las cotas del ACAP
[boeing_acap_7478_2026], los perfiles SC(2) y el archivo .vsp3 generado.

Ejecución desde la raíz del proyecto:
    python -m pytest 02_Traductor_OpenVSP_ALAS/codigo/tests/test_modelo_openvsp_747.py -v
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

CARPETA = _RP("") / "07_CAD" / "ModelosOpenVSP"
sys.path.insert(0, str(CARPETA))

import perfiles  # noqa: E402

GEOMETRIA = CARPETA / "datos" / "geometria_747_8i.json"
MODELO = CARPETA / "B-747-8i_tren_desplegado.vsp3"


@pytest.fixture(scope="module")
def geo() -> dict:
    if not GEOMETRIA.exists():
        pytest.skip("Falta datos/geometria_747_8i.json: ejecutar geometria_referencia.py")
    return json.loads(GEOMETRIA.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def vsp():
    if not MODELO.exists():
        pytest.skip("Falta el .vsp3: ejecutar generar_modelo_openvsp.py")
    import generar_modelo_openvsp as gen
    gen.vsp.VSPRenew()
    gen.vsp.ReadVSPFile(str(MODELO))
    gen.vsp.Update()
    return gen.vsp


def _geom(vsp, nombre: str) -> str:
    ids = vsp.FindGeomsWithName(nombre)
    assert ids, f"No existe el componente {nombre}"
    return ids[0]


# ---------------------------------------------------------------------------
# Geometría de referencia
# ---------------------------------------------------------------------------

def test_cotas_acap_dentro_de_tolerancia(geo):
    """Desviación frente al ACAP menor que la resolución del plano (0.35 m)."""
    for fila in geo["validacion"]:
        assert fila["desviacion"] <= 0.35, fila


def test_seccion_constante_con_anchura_acap(geo):
    s = next(s for s in geo["fuselaje"]["secciones"] if 40 <= s["x"] <= 46)
    anchura = 2 * max(y for y, _ in s["semicontorno"])
    assert anchura == pytest.approx(6.50, abs=0.01)


def test_punta_del_ala_en_holgura_m(geo):
    punta = geo["ala"]["secciones"][-1]
    assert punta["estacion"] == pytest.approx(34.20, abs=0.01)
    assert 6.51 <= 0.5 * (punta["z_ba"] + punta["z_bs"]) <= 6.80


def test_cuerda_de_raiz_coincide_con_plano(geo):
    raiz = geo["ala"]["secciones"][0]
    assert raiz["x_ba"] == pytest.approx(21.43, abs=0.3)
    assert raiz["cuerda"] == pytest.approx(16.70, abs=0.3)


def test_tren_desplazado_a_cotas_acap(geo):
    d = geo["tren"]["desplazamiento_blender_a_acap"]
    for pata, (dx, dy) in d.items():
        assert abs(dx) < 0.25 and abs(dy) < 0.25, pata


# ---------------------------------------------------------------------------
# Perfiles
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("y, t", [(0.0, 0.12), (perfiles.Y_QUIEBRO, 0.10), (34.2, 0.08)])
def test_espesor_relativo_por_estacion(y, t):
    p = perfiles.mezclar(perfiles.pesos_estacion(y, 34.2))
    assert perfiles.espesor_relativo(p) == pytest.approx(t, abs=0.002)


def test_pesos_suman_uno():
    for y in np.linspace(0, 34.2, 15):
        assert sum(perfiles.pesos_estacion(y, 34.2).values()) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Modelo OpenVSP
# ---------------------------------------------------------------------------

def test_angulos_xyz_reconstruyen_la_rotacion():
    import generar_modelo_openvsp as gen
    a, b, c = 20.0, -35.0, 70.0

    def rot(eje: int, t: float) -> np.ndarray:
        t = math.radians(t)
        r = np.eye(3)
        i, j = [k for k in range(3) if k != eje]
        r[i, i] = r[j, j] = math.cos(t)
        r[i, j], r[j, i] = -math.sin(t), math.sin(t)
        if eje == 1:
            r = r.T
        return r

    r = rot(0, a) @ rot(1, b) @ rot(2, c)
    assert gen.angulos_xyz(r) == pytest.approx((a, b, c))


def test_envergadura_y_altura(vsp):
    ala = _geom(vsp, "Ala")
    punta = vsp.CompPnt01(ala, 0, 1.0, 0.5)
    assert 2 * punta.y() == pytest.approx(68.40, abs=0.05)
    assert 6.4 <= punta.z() <= 6.9
    deriva = _geom(vsp, "Deriva")
    assert vsp.GetGeomBBoxMax(deriva, 0, True).z() == pytest.approx(19.21, abs=0.15)


def test_secciones_del_ala_tras_releer(vsp, geo):
    """El .vsp3 releído conserva envergaduras y cuerdas de cada sección."""
    ala = _geom(vsp, "Ala")
    xs = vsp.GetXSecSurf(ala, 0)
    ref = geo["ala"]["secciones"]
    for i in range(1, vsp.GetNumXSec(xs)):
        x = vsp.GetXSec(xs, i)
        assert vsp.GetParmVal(vsp.GetXSecParm(x, "Root_Chord")) == pytest.approx(
            ref[i - 1]["cuerda"], abs=1e-3)
        assert vsp.GetParmVal(vsp.GetXSecParm(x, "Tip_Chord")) == pytest.approx(
            ref[i]["cuerda"], abs=1e-3)


def test_incidencia_del_ala_del_blender(vsp, geo):
    """Raíz girada con la incidencia del Blender y torsiones relativas a ella."""
    import generar_modelo_openvsp as gen
    inc = gen.incidencias_ala(geo["ala"]["secciones"])
    ala = _geom(vsp, "Ala")
    assert vsp.GetParmVal(ala, "Y_Rel_Rotation", "XForm") == pytest.approx(inc[0], abs=1e-6)
    assert 1.5 < inc[0] < 2.2 and 0.0 < inc[-1] < 1.0
    xs = vsp.GetXSecSurf(ala, 0)
    for i in range(1, vsp.GetNumXSec(xs)):
        torsion = vsp.GetParmVal(vsp.GetXSecParm(vsp.GetXSec(xs, i), "Twist"))
        assert torsion == pytest.approx(inc[i] - inc[0], abs=1e-6)


def test_fuselaje_sin_sobrepasar_la_seccion(vsp):
    f = _geom(vsp, "Fuselaje")
    semi = max(abs(vsp.CompPnt01(f, 0, u, w).y())
               for u in np.linspace(0.05, 0.95, 60) for w in np.linspace(0, 1, 25))
    assert semi <= 3.25 + 0.03
    assert vsp.GetGeomBBoxMax(f, 0, True).x() == pytest.approx(74.22, abs=0.1)


def test_neumaticos_y_bogies_del_acap(vsp):
    tren = _geom(vsp, "Tren_ruedas")
    bogies = vsp.GetAllBogies(tren)
    assert len(bogies) == 3
    x = sorted(vsp.GetParmVal(vsp.FindParm(b, "XContactPt", "Bogie")) for b in bogies)
    assert x == pytest.approx([7.74, 35.86, 38.93], abs=0.01)
    d = sorted(vsp.GetParmVal(vsp.FindParm(b, "DiameterIn", "Tire")) for b in bogies)
    assert d == pytest.approx([50.0, 52.0, 52.0])


def test_version_ligera_misma_geometria(vsp, geo):
    """La versión ligera solo cambia la teselación."""
    import generar_modelo_openvsp as gen
    if not gen.SALIDA_LIGERO.exists():
        pytest.skip("Falta la versión ligera: ejecutar generar_modelo_openvsp.py")
    vsp.VSPRenew()
    vsp.ReadVSPFile(str(gen.SALIDA_LIGERO))
    vsp.Update()
    try:
        ala = _geom(vsp, "Ala")
        assert 2 * vsp.CompPnt01(ala, 0, 1.0, 0.5).y() == pytest.approx(68.40, abs=0.05)
        assert vsp.GetParmVal(ala, "Tess_W", "Shape") < 33
        xs = vsp.GetXSecSurf(ala, 0)
        x1 = vsp.GetXSec(xs, 1)
        assert vsp.GetParmVal(vsp.GetXSecParm(x1, "Root_Chord")) == pytest.approx(
            geo["ala"]["secciones"][0]["cuerda"], abs=1e-3)
    finally:
        vsp.VSPRenew()
        vsp.ReadVSPFile(str(MODELO))
        vsp.Update()


def test_componentes_requeridos(vsp):
    nombres = {vsp.GetGeomName(g) for g in vsp.FindGeoms()}
    for n in ("Fuselaje", "Carenado_ala_fuselaje", "Ala", "Estabilizador_horizontal",
              "Deriva", "Gondola_interior_capo", "Gondola_exterior_capo",
              "Pilon_interior", "Pilon_exterior", "Tren_ruedas"):
        assert n in nombres
    assert sum(n.startswith("Carenado_flap_") for n in nombres) == 4
    assert sum(n.startswith("Tren_") for n in nombres) > 20


def test_version_sin_tren(vsp):
    """La versión limpia conserva la geometría ligera y no contiene piezas de tren."""
    import generar_modelo_openvsp as gen
    if not gen.SALIDA_SIN_TREN.exists():
        pytest.skip("Falta la versión sin tren: ejecutar generar_modelo_openvsp.py")
    vsp.VSPRenew()
    vsp.ReadVSPFile(str(gen.SALIDA_SIN_TREN))
    vsp.Update()
    try:
        geoms = vsp.FindGeoms()
        nombres = {vsp.GetGeomName(g) for g in geoms}
        assert not any(vsp.GetGeomTypeName(g) == "Gear" for g in geoms)
        assert not any(n.startswith("Tren_") for n in nombres)
        for n in ("Fuselaje", "Carenado_ala_fuselaje", "Ala", "Deriva",
                  "Gondola_interior_capo", "Pilon_exterior"):
            assert n in nombres
        ala = _geom(vsp, "Ala")
        assert 2 * vsp.CompPnt01(ala, 0, 1.0, 0.5).y() == pytest.approx(68.40, abs=0.05)
        assert vsp.GetParmVal(ala, "Tess_W", "Shape") < 33
    finally:
        vsp.VSPRenew()
        vsp.ReadVSPFile(str(MODELO))
        vsp.Update()


def test_diedro_del_ala_constante(geo):
    """La línea media de las cuerdas es una recta entre la raíz y la cota M."""
    secc = geo["ala"]["secciones"]
    y = np.array([s["estacion"] for s in secc])
    z = np.array([0.5 * (s["z_ba"] + s["z_bs"]) for s in secc])
    local = np.degrees(np.arctan(np.diff(z) / np.diff(y)))
    assert local == pytest.approx(geo["ala"]["diedro_deg"], abs=1e-6)
    assert geo["ala"]["diedro_deg"] == pytest.approx(5.73, abs=0.01)


def test_gondolas_en_holguras_n_y_p(geo):
    assert geo["gondolas"]["exterior"]["z_inferior"] == pytest.approx(1.90, abs=1e-9)
    assert geo["gondolas"]["interior"]["z_inferior"] == pytest.approx(0.96, abs=1e-9)


def test_pilones_siguen_al_ala(geo):
    """Cada sección del pilón conserva altura positiva y acaba junto al ala."""
    secc = geo["ala"]["secciones"]
    y = [s["estacion"] for s in secc]
    z_ba = [s["z_ba"] for s in secc]
    for pilon in geo["pilones"].values():
        for s in pilon["secciones"]:
            assert s["z_sup"] > s["z_inf"]
            assert abs(s["z_sup"] - np.interp(s["y"], y, z_ba)) < 1.0


def test_morro_sin_quiebros(geo):
    """La pendiente de techo y quilla no remonta en el morro (margen de 0.02)."""
    secc = [s for s in geo["fuselaje"]["secciones"] if s["x"] <= 15.0]
    x = np.array([s["x"] for s in secc])
    contornos = [np.array(s["semicontorno"]) for s in secc]
    techo = np.array([c[:, 1].max() for c in contornos])
    quilla = np.array([c[:, 1].min() for c in contornos])
    assert np.all(np.diff(np.diff(techo) / np.diff(x)) <= 0.02)
    assert np.all(np.diff(np.diff(quilla) / np.diff(x)) >= -0.02)
