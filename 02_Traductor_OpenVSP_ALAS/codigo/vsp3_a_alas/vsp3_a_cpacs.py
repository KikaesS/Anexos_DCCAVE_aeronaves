"""Traduce un modelo OpenVSP (.vsp3) a un documento CPACS 3.5 para ALAS v1.5.

La configuración YAML obliga a pasar la geometría por las leyes de planta de
ALAS (vsp3_a_alas.py). La entrada ``--cpacs-input`` conserva en cambio las
secciones recibidas, por lo que aquí se copian las estaciones del .vsp3.

La plantilla es el CPACS que ALAS exporta a partir del YAML traducido, cuya
estructura ya acepta su lector. Se sustituyen las secciones de ala,
estabilizador, deriva, fuselaje y góndolas; el resto se conserva.

Límites del lector de ALAS (cpacs/aircraft/convert.rs de la v1.4.0, contrastados
con el ejecutable v1.5.0):
    - Secciones de fuselaje: solo elipses de anchura y altura dadas. Se pierde el
      exponente de superelipse del .vsp3.
    - Perfiles de ala: lista de puntos libre en el plano XZ, de borde de salida
      a borde de salida por el extradós al final.
    - Transformaciones: posición por sección y torsión alrededor de y.
    - Motor: si el documento lo nombra, ALAS sustituye los datos del YAML por los
      de su base de motores y la misión falla (empuje de crucero mayor que el de
      subida máximo). Se eliminan los bloques de motor: las góndolas siguen como
      cuerpos del documento y el ciclo se toma del YAML.

La torsión se calibra en bucle cerrado, como en vsp3_a_alas.py: se ejecuta ALAS,
se mide su .vsp3 exportado y se corrige la entrada.

Uso (desde Trabajo_DCCAVE):
    python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_cpacs.py \\
        02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/B-747-8i_sin_tren_ligero.vsp3 \\
        --config 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/B-747-8i_sin_tren_ligero.yaml \\
        --salida 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/B-747-8i_sin_tren_ligero.cpacs.xml \\
        --calibrar 3

Ejecución de ALAS con el resultado:
    alas_v1.5.0.exe --config <yaml> --cpacs-input <xml> --no-optimize --no-baseline --output <carpeta>
"""
from __future__ import annotations

import argparse
import copy
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import muestreo_vsp as mv  # noqa: E402
import vsp3_a_alas as va  # noqa: E402

RADIO_MIN_FUSELAJE = 0.01  # el de los extremos en la exportación de ALAS (m)


@dataclass(frozen=True)
class FilaSuperficie:
    """Estación de ala, estabilizador o deriva en ejes de ALAS (m, grados)."""

    x: float
    y: float
    z: float
    cuerda: float
    torsion: float
    perfil: np.ndarray  # (x/c, z/c), orden Selig


@dataclass(frozen=True)
class FilaCuerpo:
    """Estación de fuselaje o góndola en ejes de ALAS (m)."""

    x: float
    y: float
    z: float
    semi_y: float
    semi_z: float


# ---------------------------------------------------------------------------
# Escritura de XML
# ---------------------------------------------------------------------------

def _xyz(nodo: ET.Element, x: float, y: float, z: float) -> None:
    for eje, valor in zip("xyz", (x, y, z)):
        nodo.find(eje).text = repr(float(valor))


def _renombrar(nodo: ET.Element, viejo: str, nuevo: str) -> None:
    """Cambia un identificador en los atributos y textos de un subárbol."""
    for e in nodo.iter():
        for clave, valor in e.attrib.items():
            if viejo in valor:
                e.attrib[clave] = valor.replace(viejo, nuevo)
        if e.text and viejo in e.text:
            e.text = e.text.replace(viejo, nuevo)


def _segmentos(comp: ET.Element, n: int) -> None:
    """Rehace la lista de segmentos para ``n`` secciones consecutivas."""
    uid = comp.get("uID")
    contenedor = comp.find("segments")
    molde = copy.deepcopy(contenedor[0])
    for e in list(contenedor):
        contenedor.remove(e)
    for i in range(n - 1):
        s = copy.deepcopy(molde)
        s.set("uID", f"{uid}-segment-{i}")
        s.find("name").text = f"{comp.findtext('name')} segment {i}"
        s.find("fromElementUID").text = f"{uid}-element-{i}"
        s.find("toElementUID").text = f"{uid}-element-{i + 1}"
        contenedor.append(s)


def _secciones(comp: ET.Element, n: int) -> list[ET.Element]:
    """Sustituye las secciones por ``n`` copias de la primera, numeradas."""
    uid = comp.get("uID")
    contenedor = comp.find("sections")
    molde = copy.deepcopy(contenedor[0])
    for e in list(contenedor):
        contenedor.remove(e)
    nuevas = []
    for i in range(n):
        s = copy.deepcopy(molde)
        _renombrar(s, f"{uid}-section-0", f"{uid}-section-{i}")
        _renombrar(s, f"{uid}-element-0", f"{uid}-element-{i}")
        s.find("name").text = s.findtext("name").replace("section 0", f"section {i}")
        contenedor.append(s)
        nuevas.append(s)
    _segmentos(comp, n)
    return nuevas


def puntos_cpacs(selig: np.ndarray) -> dict[str, str]:
    """Listas x, y, z de un perfil: CPACS recorre el contorno al revés que Selig."""
    p = selig[::-1]
    return {"x": ";".join(repr(float(v)) for v in p[:, 0]),
            "y": ";".join("0" for _ in p),
            "z": ";".join(repr(float(v)) for v in p[:, 1])}


def leer_perfil(perfil: ET.Element) -> np.ndarray:
    """Coordenadas Selig de un wingAirfoil."""
    x = [float(v) for v in perfil.findtext("pointList/x").split(";")]
    z = [float(v) for v in perfil.findtext("pointList/z").split(";")]
    return np.column_stack([x, z])[::-1]


def _diedro(filas: list[FilaSuperficie]) -> np.ndarray:
    """Ángulo local en el plano yz por diferencias centradas (grados)."""
    y, z = np.array([f.y for f in filas]), np.array([f.z for f in filas])
    i0, i1 = np.r_[0, 0:len(y) - 2, len(y) - 2], np.r_[1, 2:len(y), len(y) - 1]
    return np.degrees(np.arctan2(z[i1] - z[i0], y[i1] - y[i0]))


def escribir_superficie(raiz: ET.Element, comp: ET.Element, filas: list[FilaSuperficie]) -> None:
    """Sustituye estaciones y perfiles de un ala; la primera fila fija su origen."""
    uid = comp.get("uID")
    perfiles = raiz.find(".//profiles/wingAirfoils")
    existentes = [p for p in perfiles if p.get("uID").startswith(f"{uid}-airfoil-")]
    molde = copy.deepcopy(existentes[0])
    posicion = list(perfiles).index(existentes[0])
    for p in existentes:
        perfiles.remove(p)

    f0 = filas[0]
    _xyz(comp.find("transformation/translation"), f0.x, f0.y, f0.z)
    diedro = _diedro(filas)
    for i, (s, f) in enumerate(zip(_secciones(comp, len(filas)), filas)):
        _xyz(s.find("transformation/translation"), f.x - f0.x, f.y - f0.y, f.z - f0.z)
        s.find("transformation/rotation/x").text = repr(float(diedro[i]))
        e = s.find("elements/element")
        e.find("airfoilUID").text = f"{uid}-airfoil-{i}"
        _xyz(e.find("transformation/scaling"), f.cuerda, 1.0, f.cuerda)
        _xyz(e.find("transformation/rotation"), 0.0, f.torsion, 0.0)

        p = copy.deepcopy(molde)
        p.set("uID", f"{uid}-airfoil-{i}")
        p.find("description").text = f"{comp.findtext('name')} section {i}; contour from the .vsp3."
        for eje, texto in puntos_cpacs(f.perfil).items():
            p.find(f"pointList/{eje}").text = texto
        perfiles.insert(posicion + i, p)


def escribir_cuerpo(comp: ET.Element, filas: list[FilaCuerpo]) -> None:
    """Sustituye las estaciones de un fuselaje o góndola, en coordenadas absolutas."""
    _xyz(comp.find("transformation/translation"), 0.0, 0.0, 0.0)
    for s, f in zip(_secciones(comp, len(filas)), filas):
        _xyz(s.find("transformation/translation"), f.x, f.y, f.z)
        _xyz(s.find("elements/element/transformation/scaling"), 1.0, f.semi_y, f.semi_z)


# ---------------------------------------------------------------------------
# Del .vsp3 a estaciones
# ---------------------------------------------------------------------------

def filas_ala(o: va.Origen, torsion: np.ndarray) -> list[FilaSuperficie]:
    Z = o.z_eje
    return [FilaSuperficie(s.x_ba, s.y, s.z_ba - Z, s.cuerda, float(t), p)
            for s, t, p in zip(o.ala, torsion, o.perfiles_ala)]


def filas_estabilizador(o: va.Origen, perfil: np.ndarray) -> list[FilaSuperficie]:
    """Tramo expuesto, prolongado hasta el plano de simetría con su misma ley.

    Las estaciones interiores del .vsp3 están dentro del fuselaje y no forman
    una planta continua; ALAS espera una raíz en y = 0.
    """
    Z = o.z_eje
    est = o.estabilizador[va.indice_raiz_estabilizador(o.estabilizador):]
    a, b = est[0], est[1]
    k = -a.y / (b.y - a.y)
    def lineal(u: float, v: float) -> float:
        return u + k * (v - u)
    raiz = FilaSuperficie(lineal(a.x_ba, b.x_ba), 0.0, lineal(a.z_ba, b.z_ba) - Z,
                          lineal(a.cuerda, b.cuerda), a.torsion_deg, perfil)
    return [raiz] + [FilaSuperficie(s.x_ba, s.y, s.z_ba - Z, s.cuerda, s.torsion_deg, perfil) for s in est]


def filas_deriva(o: va.Origen, perfil: np.ndarray) -> list[FilaSuperficie]:
    """Todas las estaciones, con la aleta dorsal que el YAML no puede exportar."""
    Z = o.z_eje
    return [FilaSuperficie(s.x_ba, 0.0, s.z_ba - Z, s.cuerda, 0.0, perfil) for s in o.deriva]


def filas_fuselaje(o: va.Origen) -> list[FilaCuerpo]:
    Z = o.z_eje
    return [FilaCuerpo(s.x, 0.0, s.z_centro - Z,
                       max(0.5 * s.anchura, RADIO_MIN_FUSELAJE),
                       max(0.5 * s.altura, RADIO_MIN_FUSELAJE)) for s in o.fuselaje]


def filas_gondola(g: va.Gondola, y: float, Z: float) -> list[FilaCuerpo]:
    return [FilaCuerpo(g.x_labio + x, y, g.z - Z, r * g.radio_max, r * g.radio_max) for x, r in g.perfil]


def referencia_ala(o: va.Origen) -> tuple[float, float]:
    """Superficie y cuerda media aerodinámica de la planta (m², m)."""
    y = np.linspace(0.0, o.ala[-1].y, 20001)
    c = np.interp(y, [s.y for s in o.ala], [s.cuerda for s in o.ala])
    area = 2.0 * np.trapezoid(c, y)
    return float(area), float(2.0 * np.trapezoid(c * c, y) / area)


def componer(plantilla: Path, o: va.Origen, torsion: np.ndarray, modelo: str) -> ET.ElementTree:
    """Documento CPACS con la geometría del .vsp3 sobre la plantilla de ALAS."""
    arbol = ET.parse(plantilla)
    raiz = arbol.getroot()
    avion = raiz.find(".//aircraft/model")
    avion.find("description").text = f"Geometry translated from {modelo} by vsp3_a_cpacs.py."
    # Los resultados de la plantilla corresponden a la geometría del YAML.
    analisis = avion.find("analyses")
    if analisis is not None:
        avion.remove(analisis)
    area, cma = referencia_ala(o)
    avion.find("reference/area").text = repr(area)
    avion.find("reference/length").text = repr(cma)

    alas = avion.findall("wings/wing")
    perfil_cola = leer_perfil(raiz.find(f".//wingAirfoils/wingAirfoil[@uID='{alas[1].get('uID')}-airfoil-0']"))
    escribir_superficie(raiz, alas[0], filas_ala(o, torsion))
    escribir_superficie(raiz, alas[1], filas_estabilizador(o, perfil_cola))
    escribir_superficie(raiz, alas[2], filas_deriva(o, perfil_cola))

    cuerpos = avion.findall("fuselages/fuselage")
    escribir_cuerpo(cuerpos[0], filas_fuselaje(o))
    if len(cuerpos) - 1 != 2 * len(o.gondolas):
        raise ValueError("La plantilla no tiene dos góndolas simétricas por cada una del .vsp3.")
    Z = o.z_eje
    for k, g in enumerate(o.gondolas):
        for lado, signo in enumerate((1.0, -1.0)):
            escribir_cuerpo(cuerpos[1 + 2 * k + lado], filas_gondola(g, signo * g.y, Z))
    avion.remove(avion.find("engines"))
    vehiculos = raiz.find("vehicles")
    vehiculos.remove(vehiculos.find("engines"))
    return arbol


def informe(d: dict, historia: list[dict]) -> str:
    claves = ("ala_ba", "ala_bs", "ala_z", "ala_tw", "ala_tc", "fus_w", "fus_h", "fus_z",
              "est_x", "est_z", "est_c", "der_x", "der_c", "gon_x", "gon_yz", "gon_sil")
    lin = ["# Desviaciones de ALAS v1.5.0 (entrada CPACS) frente al .vsp3", "",
           "Generado por `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_cpacs.py`. Desviación = geometría que",
           "reconstruye ALAS (su .vsp3 exportado) menos la del modelo de origen, ambas",
           "muestreadas con `muestreo_vsp.py`. Máximos absolutos: posiciones en m, torsión",
           "en grados, espesor relativo en fracción de cuerda.", "",
           "| Iteración | " + " | ".join(claves) + " |", "|---|" + "---|" * len(claves)]
    lin += [f"| {k} | " + " | ".join(f"{r[c]:.3f}" for c in claves) + " |" for k, r in enumerate(historia)]
    der = d["deriva"]
    lin += ["", f"Deriva con aleta dorsal incluida: Δx máx. {np.abs(der['x']).max():.3f} m, "
            f"Δcuerda máx. {np.abs(der['c']).max():.3f} m.", "",
            "Limitación: las secciones de fuselaje son elipses; el lector de ALAS no admite",
            "el exponente de superelipse del .vsp3. Componentes sin traducir: carenados y pilones.", ""]
    return "\n".join(lin)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vsp3", type=Path)
    ap.add_argument("--config", type=Path, required=True, help="YAML de ALAS con el resto de datos")
    ap.add_argument("--salida", type=Path, required=True)
    ap.add_argument("--calibrar", type=int, default=3, help="iteraciones de calibración de la torsión")
    args = ap.parse_args(argv)

    o = va.extraer(args.vsp3, va.Componentes())
    p = va.parametros(o, va.Correcciones())
    torsion = np.array([s.torsion_deg for s in o.ala])
    historia: list[dict] = []
    mejor = None
    with tempfile.TemporaryDirectory(prefix="vsp3_a_cpacs_") as tmp:
        base = Path(tmp)
        va.ejecutar_alas(args.config, base / "plantilla")
        plantilla = base / "plantilla" / "cpacs" / "optimized_aircraft.cpacs.xml"
        for k in range(args.calibrar + 1):
            arbol = componer(plantilla, o, torsion, args.vsp3.name)
            doc = base / f"iter{k}.cpacs.xml"
            arbol.write(doc, encoding="utf-8", xml_declaration=True)
            d = va.comparar(o, p, va.ejecutar_alas(args.config, base / f"out{k}", cpacs=doc))
            r = va.resumen(d)
            historia.append(r)
            print(f"iteración {k}: " + ", ".join(f"{c}={v:.3f}" for c, v in r.items()), flush=True)
            if mejor is None or sum(r.values()) < mejor[0]:
                mejor = (sum(r.values()), arbol, d)
            torsion = torsion - va.en_estaciones(d, o)["tw"]

    _, arbol, d = mejor
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    arbol.write(args.salida, encoding="utf-8", xml_declaration=True)
    ruta = args.salida.with_name(args.salida.name.removesuffix(".xml") + ".desviaciones.md")
    ruta.write_text(informe(d, historia), encoding="utf-8")
    print(f"Escrito {args.salida} y {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
