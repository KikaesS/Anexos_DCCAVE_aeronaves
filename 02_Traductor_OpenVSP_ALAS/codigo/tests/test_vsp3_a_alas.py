"""Pruebas del traductor .vsp3 → YAML de ALAS v1.5 (02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas).

Cubren las piezas sin dependencias externas (edición del YAML conservando
comentarios, ajuste de perfiles, reducción de contornos, ley de planta de ALAS
y su ajuste minimax, abscisas paramétricas del fuselaje) y, si existen,
la traducción del modelo del 747-8I y su lectura por ALAS.

Ejecución desde la raíz del proyecto:
    python -m pytest 02_Traductor_OpenVSP_ALAS/codigo/tests/test_vsp3_a_alas.py -v
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import math
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(_RP("02_Codigo") / "vsp3_a_alas"))

import muestreo_vsp as mv  # noqa: E402
import vsp3_a_alas as va  # noqa: E402

TRADUCIDO = va.RAIZ / "07_CAD" / "ModelosOpenVSP" / "ALAS" / "B-747-8i_sin_tren_ligero.yaml"


# ---------------------------------------------------------------------------
# Edición del YAML
# ---------------------------------------------------------------------------

BASE = """\
# cabecera
geometry:
  # comentario del ala
  wing:
    root_z_m: -1.0  # en línea
    n_subdivisions: 8
  engine:
    # fuente del empuje
    thrust_kn: 296.0
    z_m: -2.0
optimizer:
  enabled: true
"""


def test_localizar_incluye_comentarios_previos():
    lineas = BASE.split("\n")
    inicio, fin, sangria = va.localizar(lineas, ["geometry", "wing"])
    assert lineas[inicio].strip() == "# comentario del ala"
    assert lineas[fin - 1].strip() == "n_subdivisions: 8"
    assert sangria == 2
    assert va.localizar(lineas, ["geometry", "fuselage"]) is None


def test_reemplazar_conserva_el_resto():
    lineas = va.reemplazar(BASE.split("\n"), ["geometry", "engine", "z_m"], -1.5, "vsp3")
    texto = "\n".join(lineas)
    datos = yaml.safe_load(texto)
    assert datos["geometry"]["engine"] == {"thrust_kn": 296.0, "z_m": -1.5}
    assert "# fuente del empuje" in texto and "# vsp3" in texto


def test_reemplazar_inserta_tras_clave():
    lineas = va.reemplazar(BASE.split("\n"), ["geometry", "engine", "z_per_engine_m"],
                           [-1.0, -1.0], despues_de="z_m")
    datos = yaml.safe_load("\n".join(lineas))
    assert list(datos["geometry"]["engine"]) == ["thrust_kn", "z_m", "z_per_engine_m"]


def test_sustituir_bloque_con_listas_de_diccionarios():
    valores = {"root_z_m": -2.0, "dihedral_stations": [{"span_fraction": 0.5, "z_m": 0.1}]}
    lineas = va.sustituir_bloque(BASE.split("\n"), ["geometry", "wing"], valores,
                                 {"dihedral_stations": "nota"})
    datos = yaml.safe_load("\n".join(lineas))
    assert datos["geometry"]["wing"] == valores
    assert datos["geometry"]["engine"]["thrust_kn"] == 296.0
    assert datos["optimizer"] == {"enabled": True}


# ---------------------------------------------------------------------------
# Perfiles y secciones
# ---------------------------------------------------------------------------

def naca4(m: float, p: float, t: float, n: int = 121) -> np.ndarray:
    """Contorno Selig de un NACA de cuatro cifras [1, ec. 6.2-6.6].

    [1] I. H. Abbott y A. E. von Doenhoff, Theory of Wing Sections, Dover, 1959.
    """
    x = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, n)))
    yt = 5.0 * t * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2
                    + 0.2843 * x**3 - 0.1036 * x**4)
    yc = np.where(x < p, m / p**2 * (2 * p * x - x**2),
                  m / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x**2)) if m else 0 * x
    sup = np.c_[x, yc + yt][::-1]
    inf = np.c_[x, yc - yt][1:]
    return np.vstack([sup, inf])


def test_ajustar_perfil_reconoce_el_candidato_y_el_escalado():
    cand = {"a": naca4(0.02, 0.4, 0.12), "b": naca4(0.0, 0.4, 0.10)}
    exacto = va.ajustar_perfil(naca4(0.02, 0.4, 0.12), cand)
    assert exacto.nombre == "a" and exacto.error < 1e-3
    # Con escalado, el simétrico al 8 % se reproduce con «b» reducido.
    escalado = va.ajustar_perfil(naca4(0.0, 0.4, 0.08), cand, escalar=True)
    assert escalado.nombre == "b"
    assert escalado.tc_objetivo / escalado.tc_base == pytest.approx(0.8, rel=0.02)


def test_seccion_ala_recupera_cuerda_torsion_y_espesor():
    perfil = naca4(0.0, 0.4, 0.12, 201)
    c, tw = 4.0, math.radians(3.0)
    # Giro con el borde de ataque hacia arriba (torsión positiva) sobre él.
    x = c * (perfil[:, 0] * math.cos(tw) + perfil[:, 1] * math.sin(tw))
    z = c * (-perfil[:, 0] * math.sin(tw) + perfil[:, 1] * math.cos(tw))
    contorno = np.c_[10.0 + x, np.full_like(x, 5.0), 1.0 + z]
    s = mv.seccion_ala(contorno)
    assert s.y == pytest.approx(5.0)
    assert s.x_ba == pytest.approx(10.0, abs=1e-3)
    assert s.cuerda == pytest.approx(c, rel=1e-3)
    assert s.torsion_deg == pytest.approx(3.0, abs=0.02)
    assert s.espesor_rel == pytest.approx(0.12, abs=2e-3)


def test_seccion_fuselaje_superelipse():
    th = np.linspace(0.0, 2.0 * np.pi, 721)
    n, a, b = 3.0, 3.0, 4.0
    y = a * np.sign(np.cos(th)) * np.abs(np.cos(th)) ** (2.0 / n)
    z = 1.0 + b * np.sign(np.sin(th)) * np.abs(np.sin(th)) ** (2.0 / n)
    s = mv.seccion_fuselaje(np.c_[np.full_like(y, 7.0), y, z])
    assert (s.anchura, s.altura, s.z_centro) == pytest.approx((6.0, 8.0, 1.0), abs=1e-6)
    assert s.exponente == pytest.approx(n, rel=0.03)


# ---------------------------------------------------------------------------
# Planta del ala
# ---------------------------------------------------------------------------

def ala_sintetica(planta: va.PlantaAla, y: np.ndarray) -> list[mv.SeccionAla]:
    ba, bs = planta.bordes(y)
    return [mv.SeccionAla(float(yi), float(a), 0.0, float(b - a), 0.0, 0.1)
            for yi, a, b in zip(y, ba, bs)]


PLANTA = va.PlantaAla(
    x_raiz=20.0, cuerda_raiz=15.0, y_quiebro=12.0, cuerda_quiebro=9.0,
    semienvergadura=34.0, tan_interior=0.95, tan_exterior=0.88,
    cuerda_punta_recta=2.5, y_inclinacion=32.0, cuerda_final=1.0,
    quiebros_bs=((20.0, -0.2),), error=0.0)


def test_bordes_siguen_la_ley_de_alas():
    ba, bs = PLANTA.bordes(np.array([0.0, 12.0, 32.0, 34.0]))
    x_k = 20.0 + 12.0 * 0.95
    assert ba[:2] == pytest.approx([20.0, x_k])
    assert bs[:2] == pytest.approx([35.0, x_k + 9.0])
    # Punta: borde de ataque retrasado lo que pierde la cuerda; salida en su recta.
    recta_punta = x_k + 22.0 * 0.88
    assert ba[3] == pytest.approx(recta_punta + 2.5 - 1.0)
    assert bs[3] - ba[3] == pytest.approx(1.0)
    # Inicio de la inclinación: sin incremento de cuerda.
    assert bs[2] - ba[2] == pytest.approx(9.0 + 20.0 / 22.0 * (2.5 - 9.0))


def test_ajustar_planta_recupera_una_planta_de_alas():
    y = np.array([0.0, 6.0, 12.0, 16.0, 20.0, 26.0, 32.0, 33.0, 34.0])
    ajuste = va.ajustar_planta(ala_sintetica(PLANTA, y), kb=2, max_quiebros=1, eta_inclinacion=0.9)
    assert ajuste.error < 1e-6
    assert ajuste.tan_interior == pytest.approx(0.95)
    assert ajuste.tan_exterior == pytest.approx(0.88, abs=1e-6)
    assert ajuste.y_inclinacion == pytest.approx(32.0)
    assert ajuste.cuerda_final == pytest.approx(1.0, abs=1e-6)
    assert ajuste.quiebros_bs[0] == pytest.approx((20.0, -0.2), abs=1e-6)


def test_torsion_lineal_ajusta_la_punta():
    y = np.array([0.0, 10.0, 20.0, 30.0])
    tw = np.array([3.0, 2.0, 1.5, 1.0])
    ala = [mv.SeccionAla(float(a), 0.0, 0.0, 1.0, float(b), 0.1) for a, b in zip(y, tw)]
    assert va.torsion_lineal(ala, 1) == pytest.approx((3.0, 2.0, 1.0))


def test_estaciones_generadas_coinciden_con_alas():
    # Abscisas leídas de una exportación de ALAS v1.5.0 (cabina en 15 m,
    # cono de cola de 26.171 m, fuselaje de 74.171 m).
    x = va.estaciones_generadas(15.0, 26.171, 74.171)
    assert len(x) == 20
    assert x[[0, 1, 2, 9, 10, 11, 19]] == pytest.approx(
        [0.0, 0.228, 0.905, 15.0, 48.0, 50.908, 74.171], abs=1e-3)


# ---------------------------------------------------------------------------
# Traducción del 747-8I
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def traducido() -> dict:
    if not TRADUCIDO.exists():
        pytest.skip("Falta la traducción: ejecutar vsp3_a_alas.py")
    return yaml.safe_load(TRADUCIDO.read_text(encoding="utf-8"))


def test_traduccion_respeta_limites_de_alas(traducido):
    w = traducido["geometry"]["wing"]
    assert "custom_sections" not in w
    eta_k = w["kink_span_fraction"]
    for s in w["dihedral_stations"]:
        assert 0.0 < s["span_fraction"] < 1.0 and abs(s["span_fraction"] - eta_k) > 0.03
    for s in w["thickness_stations"]:
        assert 0.0 <= s["span_fraction"] < 1.0 and 0.3 < s["thickness_scale"] < 2.0
    assert eta_k < w["tip_rake_start_span_fraction"] < 1.0
    assert len(traducido["geometry"]["fuselage"]["generated_sections"]) == 20


def test_alas_carga_la_traduccion(traducido, tmp_path):
    if not va.ALAS_EXE.exists():
        pytest.skip("Falta alas_v1.5.0.exe")
    salida = tmp_path / "efectiva.yaml"
    r = subprocess.run([str(va.ALAS_EXE), "-c", str(TRADUCIDO), "--save-config", str(salida)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    efectiva = yaml.safe_load(salida.read_text(encoding="utf-8"))
    assert efectiva["geometry"]["wing"]["root_airfoil"] == traducido["geometry"]["wing"]["root_airfoil"]


def test_ajustar_planta_conserva_la_cuerda_de_punta():
    """La cuerda final es la del origen aunque la planta no sea de la ley de ALAS."""
    y = np.array([0.0, 6.0, 12.6, 20.0, 31.0, 32.8, 34.0, 34.2])
    ala = ala_sintetica(PLANTA, y)
    ala[-1] = replace(ala[-1], x_ba=ala[-1].x_ba + 0.2, cuerda=0.874)
    ajuste = va.ajustar_planta(ala, kb=2, max_quiebros=0, eta_inclinacion=0.9)
    assert ajuste.cuerda_final == pytest.approx(0.874)
    ba, bs = ajuste.bordes(np.array([y[-1]]))
    assert float(bs[0] - ba[0]) == pytest.approx(0.874, abs=1e-9)


def test_envolvente_radial_ignora_la_cara_interior():
    """Con pocos puntos exteriores se recupera el radio exterior, sin ondulaciones."""
    t = np.linspace(0.0, 2.0 * np.pi, 9)
    # Pared de doble cara: exterior de r = 2 con dos anillos e interior de r = 1 con diez.
    anillos = [(x, 2.0) for x in (0.0, 4.0)] + [(x, 1.0) for x in np.linspace(4.0, 0.0, 10)]
    malla = np.array([[[x, r * np.cos(a), r * np.sin(a)] for a in t] for x, r in anillos])
    x = np.linspace(0.0, 4.0, 41)
    assert va.envolvente_radial([malla], 0.0, 0.0, x) == pytest.approx(np.full(41, 2.0))


def test_reducir_silueta_conserva_el_escalon():
    x = np.linspace(0.0, 7.5, 600)
    r = np.where(x < 5.36, 1.0, 0.55 - 0.05 * (x - 5.36))
    idx = va.reducir_silueta(x, r, 6)
    assert len(idx) == 6 and idx == sorted(idx) and idx[0] == 0 and idx[-1] == 599
    assert np.abs(np.interp(x, x[idx], r[idx]) - r).max() < 0.05


def test_traduccion_conserva_punta_y_silueta(traducido):
    """Punta de 0.874 m y silueta con radio máximo y escalón capó-núcleo."""
    assert traducido["geometry"]["wing"]["tip_rake_tip_chord_m"] == pytest.approx(0.874, abs=0.002)
    perfil = np.array(traducido["geometry"]["engine"]["nacelle_profile"])
    assert perfil[:, 1].max() == pytest.approx(1.0, abs=1e-3)
    assert np.all(np.diff(perfil[:, 0]) > 0.0)
    # El radio cae de 0.90 a 0.54 en la tobera del capó (x = 5.36 m).
    assert np.interp(5.30, perfil[:, 0], perfil[:, 1]) > 0.85
    assert np.interp(5.45, perfil[:, 0], perfil[:, 1]) < 0.60


def test_traduccion_deja_suelo_de_cabina_para_todas_las_plazas(traducido):
    """Cabina de 51 m y levantamiento de quilla acotado por el cono de cola."""
    f = traducido["geometry"]["fuselage"]
    assert f["cabin_start_x_m"] == va.CABINA_INICIO_M
    assert f["tailcone_length_m"] == va.CONO_COLA_M
    assert f["belly_upsweep_length_m"] <= f["tailcone_length_m"]


def test_sobre_de_trabajo_repite_el_diseno_inicial(traducido):
    """La ventana de ALAS lee el vector de diseño del sobre, no initial_design."""
    inicial = traducido["optimizer"]["design_space"]["initial_design"]
    sobre = traducido["alas_workspace"]
    assert sobre["version"] == 1
    assert sobre["mode"] == "sandbox"
    assert len(sobre["design_vector"]) == 16
    assert {k: sobre["design_vector"][k] for k in inicial} == inicial
    assert all(sobre["design_vector"][k] == 0.0 for k in va.ABULTAMIENTOS_PERFIL)
    assert sobre["design_vector"]["sweep_deg"] > 40.0


def test_sobre_de_trabajo_es_yaml_valido():
    texto = va.sobre_de_trabajo({"span_m": 68.4, "sweep_deg": 41.5921})
    vector = yaml.safe_load(texto)["alas_workspace"]["design_vector"]
    assert vector["span_m"] == 68.4 and vector["bump_lower_rear"] == 0.0


def test_cubierta_superior_con_secciones_en_estaciones_de_joroba(traducido):
    """Toda estación de joroba tiene sección propia, para que ALAS no use su ley."""
    f = traducido["geometry"]["fuselage"]
    assert f["upper_deck_floor_height_m"] == va.JOROBA["upper_deck_floor_height_m"]
    longitud = traducido["optimizer"]["design_space"]["initial_design"]["fuselage_length_m"]
    x = np.array([s["x_fraction"] for s in f["custom_sections"]]) * longitud
    assert np.all(np.diff(x) > 0.0)
    for estacion in va.estaciones_joroba(va.JOROBA):
        if estacion == f["cabin_start_x_m"]:
            continue  # coincide con una sección paramétrica
        assert np.abs(x - estacion).min() < 1.0e-4 * longitud


def test_cabina_de_dos_cubiertas_sienta_las_467_plazas():
    """Cabina comercial (--carga-acap): primera clase como business y sin plazas en bodega."""
    base = (va.RAIZ / "07_CAD" / "ModelosOpenVSP" / "ALAS" / "base" / "b747_8i_base.yaml").read_text(encoding="utf-8")
    pax = yaml.safe_load(va.cabina_dos_cubiertas(base))["cabin"]["passenger"]
    assert pax["first"]["count"] == 0
    assert pax["business"]["count"] == 115
    assert pax["economy"]["count"] == 352
    assert pax["belly_cargo_kg"] == 26979.0


def test_cabina_de_dos_cubiertas_exige_el_bloque_de_origen():
    with pytest.raises(ValueError):
        va.cabina_dos_cubiertas("mission: {}")


def test_clmax_de_despegue_calibrado(traducido):
    assert traducido["performance"]["cl_max_to"] == va.CLMAX_DESPEGUE
    assert traducido["performance"]["cl_max_to_source"].startswith("CALIBRATED")


def test_calibrar_despegue_exige_el_valor_de_origen():
    with pytest.raises(ValueError):
        va.calibrar_despegue("performance: {}")


def test_salida_desde_andrews(traducido):
    assert traducido["departure_airport"] == va.SALIDA
    assert "KADW" in va.SALIDA


def test_salida_desde_andrews_exige_la_salida_de_origen():
    with pytest.raises(ValueError):
        va.salida_desde_andrews("departure_airport: Otro (XXXX)")


def test_tren_principal_en_las_estaciones_del_acap(traducido):
    """ACAP 2-5 y 7-5: tren de ala a 7.74 + 28.12 m del morro y de fuselaje 3.07 m detrás."""
    tren = traducido["landing_gear"]
    longitud = tren["reference_station_fuselage_length_m"]
    x = [f * longitud for f in tren["reference_mlg_x_fractions"]]
    assert x[0] == pytest.approx(35.86, abs=0.01) and x[1] == pytest.approx(35.86, abs=0.01)
    assert x[2] == pytest.approx(38.93, abs=0.01) and x[3] == pytest.approx(38.93, abs=0.01)
    assert tren["reference_wheelbase_m"] == pytest.approx(28.12)
    assert tren["reference_body_wheelbase_m"] == pytest.approx(28.12 + 3.07)


def test_mmo_certificado(traducido):
    """EASA TCDS IM.A.196, sección 7: MMO de 0.90 para el 747-8."""
    assert traducido["mass_model"]["flops_transport"]["maximum_mach"] == pytest.approx(0.90)


# ---------------------------------------------------------------------------
# Cotas del ACAP (fig. 2.2.2)
# ---------------------------------------------------------------------------

def origen_sintetico() -> va.Origen:
    """Origen mínimo: fuselaje de 74 m y 6.6 m, cola y dos góndolas."""
    fus = [mv.SeccionFuselaje(x, w, 7.0, 5.0, 2.0) for x, w in ((0.0, 0.0), (37.0, 6.6), (74.0, 0.5))]
    cola = [mv.SeccionAla(0.0, 64.0, 7.0, 10.0, 0.0, 0.1), mv.SeccionAla(11.0, 72.0, 8.0, 2.4, 0.0, 0.1)]
    gond = [va.Gondola(y, 3.0, x, 7.5, 1.7, [], np.zeros(2), np.zeros(2)) for x, y in ((27.1, 12.0), (35.8, 21.2))]
    return va.Origen(ala=[], perfiles_ala=[], ajustes_ala=[], ajustes_escalados=[], estabilizador=cola,
                     perfil_cola="0012", deriva=list(cola), fuselaje=fus, fuselaje_denso=list(fus),
                     gondolas=gond, no_traducidos=[])


def test_ajustar_a_acap_escala_fuselaje_y_mueve_cola_y_gondolas():
    c = va.COTAS_ACAP
    o = va.ajustar_a_acap(origen_sintetico(), c)
    assert o.cotas_acap and o.x_bs_punta is None
    assert o.longitud == pytest.approx(c.longitud_fuselaje_m)
    assert (o.fuselaje[1].anchura, o.fuselaje[1].altura) == pytest.approx((6.6, 7.0))
    assert o.fuselaje[1].x == pytest.approx(37.0 * c.longitud_fuselaje_m / 74.0)
    dx = c.longitud_fuselaje_m - 74.0
    assert [s.x_ba for s in o.estabilizador] == pytest.approx([64.0 + dx, 72.0 + dx])
    assert [s.x_ba for s in o.deriva] == pytest.approx([64.0 + dx, 72.0 + dx])
    assert [g.x_labio for g in o.gondolas] == pytest.approx(list(c.x_tomas_m))
    assert [g.y for g in o.gondolas] == pytest.approx(list(c.y_gondolas_m))
    assert [g.z for g in o.gondolas] == pytest.approx([3.0, 3.0])
    assert va.ajustar_a_acap(origen_sintetico(), c, imponer_punta=True).x_bs_punta == c.x_bs_punta_m


def test_ajustar_a_acap_exige_las_mismas_gondolas():
    o = origen_sintetico()
    with pytest.raises(ValueError):
        va.ajustar_a_acap(replace(o, gondolas=o.gondolas[:1]), va.COTAS_ACAP)


def test_ajustar_planta_impone_el_borde_de_salida_de_la_punta():
    y = np.array([0.0, 6.0, 12.0, 16.0, 20.0, 26.0, 32.0, 33.0, 34.0])
    ala = ala_sintetica(PLANTA, y)
    libre = va.ajustar_planta(ala, kb=2, max_quiebros=1, eta_inclinacion=0.9)
    _, bs_libre = libre.bordes(np.array([34.0]))
    objetivo = float(bs_libre[0]) + 0.3
    impuesta = va.ajustar_planta(ala, kb=2, max_quiebros=1, eta_inclinacion=0.9, x_bs_punta=objetivo)
    _, bs = impuesta.bordes(np.array([34.0]))
    assert float(bs[0]) == pytest.approx(objetivo, abs=1e-6)
    assert impuesta.error > libre.error


def test_traduccion_con_cotas_del_acap(traducido):
    """Longitud, anchura (21 ft 4 in) y ejes de góndola de la fig. 2.2.2 del ACAP."""
    c = va.COTAS_ACAP
    assert traducido["optimizer"]["design_space"]["initial_design"]["fuselage_length_m"] == pytest.approx(
        c.longitud_fuselaje_m, abs=1e-4)
    assert traducido["geometry"]["fuselage"]["diameter_m"] == pytest.approx(6.50, abs=1e-3)
    y = traducido["geometry"]["engine"]["spanwise_positions_m"]
    assert y == pytest.approx([11.93, -11.93, 21.18, -21.18])


# ---------------------------------------------------------------------------
# Misión MD-1 de la memoria
# ---------------------------------------------------------------------------

def test_mision_md1(traducido):
    """Ocupación, carga de pago, OEW, crucero y reservas de la MD-1."""
    r = traducido["requirements"]
    assert r["num_passengers"] == 101
    assert r["cruise_mach"] == pytest.approx(0.85)
    pax = traducido["cabin"]["passenger"]
    assert pax["business"]["count"] + pax["economy"]["count"] + pax["first"]["count"] == 101
    # Carga de pago de RF-06 y RF-07 tal como la suma ALAS (tara de contenedores incluida).
    carga = 101 * r["passenger_mass_kg"] + pax["belly_cargo_kg"] + va.TARA_ULD_MD1_KG
    assert carga == pytest.approx(10255 + 3030 + 2500, abs=0.1)
    margen = traducido["mass_model"]["flops_structure"]["empty_mass_margin_fraction"]
    assert margen * va.BASE_MARGEN_FLOPS_KG == pytest.approx(18000.0, abs=1.0)
    assert traducido["fuel_policy"]["alternate_distance_nmi"] == pytest.approx(33.0)
    assert traducido["optimizer"]["objective"]["mtow_sizing"] == "payload_adjusted"
    perfil = traducido["mission"]["profile"]
    assert perfil["cruise_altitude_policy"] == "optimum_step"
    # TCDS IM.A.196, issue 19, sección 7 (747-8), p. 61: VMO/MMO 365/0.9 KCAS.
    assert perfil["max_operating_mach"] == pytest.approx(0.90)
    assert perfil["max_operating_cas_m_s"] == pytest.approx(365.0 * 0.514444, abs=1e-3)
    assert perfil["max_operating_mach"] > va.MACH_MD1
    fracciones = [perfil[f"cruise_{i}_distance_fraction"] for i in (1, 2, 3)]
    assert sum(fracciones) == pytest.approx(1.0, abs=1e-4) and all(f > 0 for f in fracciones)
    # Niveles FL310, FL330 y FL350 sobre la altitud de diseño de FL350.
    assert perfil["initial_climb_altitude_fraction"] == pytest.approx(31 / 35, abs=1e-6)
    assert perfil["step_climb_1_altitude_fraction"] == pytest.approx(33 / 35, abs=1e-6)
    assert perfil["cruise_3_air_speed_m_s"] == pytest.approx(0.85 * 296.54, abs=0.05)
    assert perfil["cruise_1_air_speed_m_s"] > perfil["cruise_2_air_speed_m_s"] > perfil["cruise_3_air_speed_m_s"]
    assert traducido["optimizer"]["design_space"]["initial_design"]  # sin cambios de geometría
    assert traducido["optimizer"]["objective"]["design_range_nmi"] == va.ALCANCE_RP01_NMI == 5980.0
    assert traducido["mass_model"]["flops_transport"]["design_range_nmi"] == 5980.0


def test_mision_md1_exige_las_claves_de_la_base():
    with pytest.raises(KeyError):
        va.mision_md1("requirements:\n  cruise_mach: 0.855\n")


def test_ruta_md1_kml(tmp_path):
    import ruta_md1_kml as rk
    assert rk.main(["--carpeta", str(tmp_path), "--puntos", "60"]) == 0
    texto = (tmp_path / "KADW_RJTT.kml").read_text(encoding="utf-8")
    pares = texto.split("<coordinates>")[1].split("</coordinates>")[0].split()
    lon, lat = np.array([[float(v) for v in p.split(",")[:2]] for p in pares]).T
    assert (lon[0], lat[0]) == pytest.approx((-76.867, 38.8108))
    assert (lon[-1], lat[-1]) == pytest.approx((139.7798, 35.5523))
    # Distancia medida como ALAS (esfera de 6371 km) frente a la ruta de la memoria.
    assert rk.distancia_alas_nmi(lon, lat) == pytest.approx(va.RUTA_MD1_NMI, abs=2.0)


# ---------------------------------------------------------------------------
# Cabina del avión presidencial como carga personalizada (carga_af1.py)
# ---------------------------------------------------------------------------
import carga_af1  # noqa: E402

MASA_OCUPANTE_KG = va.MASA_PERSONA_MD1_KG - 30.0


def test_carga_af1_sienta_a_las_101_personas_con_la_carga_de_la_md1():
    zonas = carga_af1.zonas()
    assert sum(z.occupants for z in zonas) == 101
    assert {z.deck for z in zonas} == {"main", "upper"}
    assert carga_af1.carga_total_kg(MASA_OCUPANTE_KG) == pytest.approx(15785.0, abs=0.1)
    masas = carga_af1.masas_bodega()
    assert sum(m.mass_kg for m in masas) == pytest.approx(3030.0 + 2500.0)
    # Cada contenedor, con su 1.6 m de largo, dentro de la bodega de distribucion.py.
    bodega = carga_af1.bodega_trasera()
    medio = carga_af1.PASO_CONTENEDOR_M / 2
    assert all(bodega.x0 + medio - 1e-6 <= m.x_m <= bodega.x1 - medio + 1e-6 for m in masas)
    # Dos por fila: tres estaciones para cinco contenedores, suministros a popa.
    assert len({m.x_m for m in masas}) == 3
    assert max(m.x_m for m in masas if m.id.startswith('equipaje')) <= min(
        m.x_m for m in masas if m.id.startswith('suministros'))


def test_carga_af1_zonas_validas_y_sin_solapes():
    for cubierta in ("main", "upper"):
        zs = sorted((z for z in carga_af1.zonas() if z.deck == cubierta), key=lambda z: z.x_start_m)
        assert all(z.x_end_m > z.x_start_m and 0.0 < z.width_m <= 5.66 for z in zs)
        assert all(b.x_start_m >= a.x_end_m - 1e-9 for a, b in zip(zs, zs[1:]))
        assert {z.kind for z in zs} <= {"seats", "office", "bedroom", "ops", "galley", "lav",
                                         "cargo", "custom"}


def test_carga_af1_insertar_es_idempotente_y_conserva_la_cabina():
    texto = TRADUCIDO.read_text(encoding="utf-8")
    una = carga_af1.insertar(texto)
    assert carga_af1.insertar(una) == una
    cfg = yaml.safe_load(una)
    items = cfg["cabin"]["payload_items"]
    assert items["custom_only"] is True
    assert len(items["zones"]) == len(carga_af1.zonas())
    assert cfg["cabin"]["passenger"]["checked_bag_mass_kg"] == 30.0
    assert "mission" in cfg


EXE_ALAS = va.RAIZ / "Herramientas_externas" / "ALAS" / "alas_v1.5.0.exe"


@pytest.mark.skipif(not EXE_ALAS.exists(), reason="ALAS v1.5.0 no disponible")
def test_carga_af1_la_acepta_alas(tmp_path):
    cfg = tmp_path / "caso.yaml"
    cfg.write_text(carga_af1.insertar(TRADUCIDO.read_text(encoding="utf-8")), encoding="utf-8")
    r = subprocess.run([str(EXE_ALAS), "-c", str(cfg), "--save-config", str(tmp_path / "e.yaml")],
                       capture_output=True, text=True, timeout=120)
    assert "Effective configuration written" in r.stdout + r.stderr
    efectiva = yaml.safe_load((tmp_path / "e.yaml").read_text(encoding="utf-8"))
    assert len(efectiva["cabin"]["payload_items"]["point_masses"]) == 5


def test_carga_af1_situa_los_18_t_de_rf08_y_restablece_el_margen():
    assert carga_af1.equipos_total_kg() == pytest.approx(18000.0, abs=0.5)
    assert {m.category for m in carga_af1.equipos_rf08()} == {"equipment"}
    base = TRADUCIDO.read_text(encoding="utf-8")
    situado = yaml.safe_load(carga_af1.insertar(base, situar_rf08=True))
    assert situado["mass_model"]["flops_structure"]["empty_mass_margin_fraction"] == 0.0
    items = situado["cabin"]["payload_items"]
    assert len(items["point_masses"]) == 8
    assert sum(z["total_mass_kg"] for z in items["zones"]) == pytest.approx(6400.0, abs=0.5)
    vuelta = carga_af1.insertar(carga_af1.insertar(base, situar_rf08=True))
    assert vuelta == carga_af1.insertar(base)
    cfg = yaml.safe_load(vuelta)
    assert cfg["mass_model"]["flops_structure"]["empty_mass_margin_fraction"] == va.MARGEN_RF08
    assert all("total_mass_kg" not in z for z in cfg["cabin"]["payload_items"]["zones"])


def test_motor_memoria_toma_los_datos_del_capitulo_8():
    texto = va.motor_memoria(TRADUCIDO.read_text(encoding="utf-8"))
    assert va.motor_memoria(texto) == texto
    m = yaml.safe_load(texto)["geometry"]["engine"]
    tf = m["turbofan"]
    assert (tf["bypass_ratio"], tf["takeoff_bypass_ratio"]) == (7.4, 8.0)
    assert tf["overall_pressure_ratio"] == m["overall_pressure_ratio"] == 44.7
    assert tf["cruise_tsfc_kg_kgf_hr"] == m["cruise_tsfc_kg_kgf_hr"] == 0.5
    assert tf["rated_thrust_kn"] == 299.8
    assert tf["off_design"]["cruise_reference_thrust_n"] == pytest.approx(0.20 * 299_800.0)
    assert "8.0 (crucero)" not in texto
    # Consumo por modo del banco de datos de emisiones de OACI (fila 11GE139, GEnx-2B67).
    assert tf["takeoff_fuel_flow_kg_s"] == 2.451
    esperado = [0.216 / 2.451, 0.701 / 2.451, 2.012 / 2.451, 1.0]
    assert tf["part_power_fuel_flow_ratios"] == m["part_power_fuel_flow_ratios"]
    assert tf["part_power_fuel_flow_ratios"] == pytest.approx(esperado, abs=1e-8)
    assert "11GE139" in tf["part_power_source"] and "ESTIMATE" not in tf["part_power_source"]
    assert "consumo de despegue del GEnx-1B" not in texto


# ---------------------------------------------------------------------------
# Reparto de carga entre trenes (ACAP 7.3) y variante para la v2
# ---------------------------------------------------------------------------

def test_tren_acap_reparte_la_carga_del_acap(traducido):
    mm = traducido["mass_model"]
    # ACAP 7.3: 4 x 234 348 lb de 990 000 lb con el centrado más retrasado.
    assert mm["pct_load_mlg_max"] == pytest.approx(4 * 234348.0 / 990000.0, abs=1e-4)
    assert mm["pct_load_nlg_min"] == pytest.approx(1.0 - 4 * 234348.0 / 990000.0, abs=1e-4)
    assert mm["pct_load_nlg_min"] + mm["pct_load_mlg_max"] == pytest.approx(1.0, abs=1e-4)
    # La carga estática del tren de morro con el centrado más adelantado (70 112 lb) cabe en el máximo.
    assert 70112.0 / 990000.0 <= mm["pct_load_nlg_max"]


def test_tren_acap_exige_el_bloque_de_origen():
    with pytest.raises(KeyError):
        va.tren_acap("requirements:\n  cruise_mach: 0.85\n")


def test_requisitos_v2_inserta_el_mmo_y_conserva_el_resto():
    texto = "requirements:\n  dive_speed_m_s: 210.0\n  limit_load_factor_neg: -1.0\n"
    r = yaml.safe_load(va.requisitos_v2(texto))["requirements"]
    assert r["max_operating_mach"] == pytest.approx(0.90)
    assert r["dive_speed_m_s"] == 210.0 and r["limit_load_factor_neg"] == -1.0


def test_requisitos_v2_es_idempotente():
    texto = "requirements:\n  dive_speed_m_s: 210.0\n"
    una = va.requisitos_v2(texto)
    assert va.requisitos_v2(una) == una
