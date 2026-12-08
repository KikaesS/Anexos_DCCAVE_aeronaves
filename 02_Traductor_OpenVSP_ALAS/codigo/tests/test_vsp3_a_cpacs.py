"""Pruebas del traductor de .vsp3 a CPACS 3.5 para ALAS (02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas).

Comprueban la escritura de estaciones y perfiles frente a las condiciones del
lector de ALAS y el documento generado para el 747-8I.

Ejecución desde la raíz del proyecto:
    python -m pytest 02_Traductor_OpenVSP_ALAS/codigo/tests/test_vsp3_a_cpacs.py -v
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "vsp3_a_alas"))

import vsp3_a_cpacs as vc  # noqa: E402

DOCUMENTO = RAIZ / "07_CAD" / "ModelosOpenVSP" / "ALAS" / "B-747-8i_sin_tren_ligero.cpacs.xml"

_TRANSFORMACION = """<transformation>
  <scaling><x>1</x><y>1</y><z>1</z></scaling>
  <rotation><x>0</x><y>0</y><z>0</z></rotation>
  <translation><x>0</x><y>0</y><z>0</z></translation>
</transformation>"""

_PLANTILLA = f"""<cpacs><vehicles><profiles><wingAirfoils>
<wingAirfoil uID="ala-airfoil-0"><name>morphed</name><description>d</description>
  <pointList><x>1;0;1</x><y>0;0;0</y><z>0;0;0</z></pointList></wingAirfoil>
</wingAirfoils></profiles>
<wing uID="ala"><name>Ala</name>{_TRANSFORMACION}
 <sections><section uID="ala-section-0"><name>Ala section 0</name>{_TRANSFORMACION}
  <elements><element uID="ala-element-0"><airfoilUID>ala-airfoil-0</airfoilUID>{_TRANSFORMACION}</element></elements>
 </section></sections>
 <segments><segment uID="ala-segment-0"><name>s</name><fromElementUID>a</fromElementUID>
  <toElementUID>b</toElementUID></segment></segments>
</wing></vehicles></cpacs>"""

PERFIL = np.array([[1.0, 0.01], [0.5, 0.06], [0.0, 0.0], [0.5, -0.04], [1.0, -0.02]])


def _filas() -> list[vc.FilaSuperficie]:
    return [vc.FilaSuperficie(20.0 + i, 5.0 * i, 1.0 + 0.5 * i, 10.0 - i, 2.0 - i, PERFIL) for i in range(4)]


def test_puntos_cpacs_invierten_el_orden_selig():
    p = vc.puntos_cpacs(PERFIL)
    assert p["z"].split(";")[0] == "-0.02"
    assert p["x"].split(";")[0] == "1.0"
    assert set(p["y"].split(";")) == {"0"}


def test_leer_perfil_es_inverso_de_puntos_cpacs():
    p = vc.puntos_cpacs(PERFIL)
    nodo = ET.fromstring(f"<a><pointList><x>{p['x']}</x><y>{p['y']}</y><z>{p['z']}</z></pointList></a>")
    assert vc.leer_perfil(nodo) == pytest.approx(PERFIL)


def test_escribir_superficie_cumple_el_lector_de_alas():
    raiz = ET.fromstring(_PLANTILLA)
    ala = raiz.find(".//wing")
    vc.escribir_superficie(raiz, ala, _filas())
    secciones = ala.findall("sections/section")
    assert len(secciones) == 4
    assert [float(ala.find("transformation/translation").findtext(e)) for e in "xyz"] == [20.0, 0.0, 1.0]
    t = secciones[2].find("transformation/translation")
    assert [float(t.findtext(e)) for e in "xyz"] == [2.0, 10.0, 1.0]
    # Cuerda en [c, 1, c], torsión solo en y y perfil propio de cada sección.
    e = secciones[2].find("elements/element")
    esc = e.find("transformation/scaling")
    assert [float(esc.findtext(k)) for k in "xyz"] == [8.0, 1.0, 8.0]
    rot = e.find("transformation/rotation")
    assert [float(rot.findtext(k)) for k in "xyz"] == [0.0, 0.0, 0.0]
    assert e.findtext("airfoilUID") == "ala-airfoil-2"
    assert len(raiz.findall(".//wingAirfoil")) == 4


def test_segmentos_encadenan_las_secciones():
    raiz = ET.fromstring(_PLANTILLA)
    ala = raiz.find(".//wing")
    vc.escribir_superficie(raiz, ala, _filas())
    seg = ala.findall("segments/segment")
    assert len(seg) == 3
    uids = {e.get("uID") for e in ala.iter("element")}
    for s in seg:
        assert s.findtext("fromElementUID") in uids and s.findtext("toElementUID") in uids


def test_diedro_por_diferencias_centradas():
    d = vc._diedro(_filas())
    assert d == pytest.approx(np.full(4, np.degrees(np.arctan2(0.5, 5.0))))


@pytest.fixture(scope="module")
def documento() -> ET.Element:
    if not DOCUMENTO.exists():
        pytest.skip("Falta el CPACS: ejecutar vsp3_a_cpacs.py")
    return ET.parse(DOCUMENTO).getroot()


def test_documento_conserva_estaciones_del_vsp3(documento):
    alas = documento.findall(".//wings/wing")
    secciones = alas[0].findall("sections/section")
    assert len(secciones) == 18
    y = [float(s.findtext("transformation/translation/y")) for s in secciones]
    assert y[-1] == pytest.approx(34.2, abs=1e-6)
    c = float(secciones[-1].findtext("elements/element/transformation/scaling/x"))
    assert c == pytest.approx(0.874, abs=0.001)


def test_documento_coloca_cada_gondola_en_su_posicion(documento):
    primeras = [f.find("sections/section/transformation/translation")
                for f in documento.findall(".//fuselages/fuselage")[1:]]
    x = [float(t.findtext("x")) for t in primeras]
    y = [float(t.findtext("y")) for t in primeras]
    assert y == pytest.approx([12.029, -12.029, 21.155, -21.155], abs=0.002)
    assert x[0] == pytest.approx(27.138, abs=0.002) and x[0] == pytest.approx(x[1])
    assert x[2] == pytest.approx(35.834, abs=0.002) and x[2] == pytest.approx(x[3])


def test_documento_sin_resultados_de_la_plantilla(documento):
    assert documento.find(".//aircraft/model/analyses") is None
    # Sin bloques de motor: nombrarlo sustituye el ciclo del YAML y rompe la misión.
    assert documento.find(".//aircraft/model/engines") is None
    assert documento.find(".//vehicles/engines") is None
    area = float(documento.findtext(".//aircraft/model/reference/area"))
    assert area == pytest.approx(573.27, abs=0.05)
