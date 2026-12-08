"""Comprobaciones normativas y de masas de la cabina propuesta.

Contrasta la distribución (distribucion.py) y el interior ensamblado en CAD
(geometria.npz, exportada por render_propuesta_blender.py) con los requisitos de
cabina de la CS-25 que trata el Tema 6 de DCCAVE. Los valores normativos se toman
de 14 CFR Part 25, cuyo texto en estas secciones coincide con la CS-25:

- § 25.807: tipos de salida, plazas por salida y separación máxima entre salidas;
- § 25.813: pasos hacia las salidas, pasillos transversales y puertas interiores;
- § 25.815: anchura mínima de pasillo a dos alturas;
- § 25.1447(c): unidades de oxígeno por encima de 25 000 ft;
- § 25.831(a): caudal de aire fresco por ocupante.

Además estima la masa y la estación del centro de gravedad de las cargas de cabina
para el diagrama de centrado (RD-05).

Uso:
    python 04_Modelo_CAD/codigo/cabina/comprobaciones.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import csv
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

import af1_montaje as am  # noqa: E402
import distribucion as d  # noqa: E402
import vectorial as vz  # noqa: E402

SALIDA = RAIZ / "03_Resultados" / "cabina" / "comprobaciones"
IN = 0.0254
LB = 0.45359237

# ---------------------------------------------------------------------------
# Valores normativos (14 CFR Part 25 = CS-25 en estas secciones)
# ---------------------------------------------------------------------------
PLAZAS_POR_SALIDA = {"A": 110, "B": 75, "C": 55, "I": 45, "II": 40, "III": 35, "IV": 9}  # 25.807(g)
SEPARACION_MAX_SALIDAS_M = 60 * 0.3048            # 25.807(f)(4), entre bordes
PASO_TIPO_A_M = 36 * IN                            # 25.813(a)
PASILLO_TRANSVERSAL_M = 20 * IN                    # 25.813(a)
PASILLO_BAJO_M, PASILLO_ALTO_M = 15 * IN, 20 * IN  # 25.815, 20 o más plazas
ALTURA_CAMBIO_PASILLO_M = 25 * IN                  # 25.815
EXCESO_OXIGENO = 0.10                              # 25.1447(c)(1)
UNIDADES_O2_POR_ASEO = 2                           # 25.1447(c)(1)
AIRE_FRESCO_KG_MIN = 0.55 * LB                     # 25.831(a)

ANCHO_PUERTA_M = 1.07          # hueco libre de las puertas del 747-8I (ACAP, apartado 2.7)
TIPO_PUERTA_PRINCIPAL = "A"    # 42 x 72 in mínimo; el 747-8I ofrece 42 x 76 in (ACAP)
# Cubierta superior del 747-8: un par de salidas en la estación de fuselaje 690 in.
# FAA, Special Conditions No. 25-446-SC (76 FR 62603, 2011), apartado 1(a).
OCUPACION_SUPERIOR_SC = {"A": 110, "C": 55, "I": 45}
# Valores de respaldo si el informe del CAD no trae "puerta_superior" (contorno pintado en
# la textura de la piel). Coinciden con la figura 2.7.1 del ACAP (D6-58326-3 rev. E),
# donde la puerta aparece hacia 15.2 m del morro medida a escala.
ESTACION_SALIDA_SUPERIOR_M = 15.17
ANCHO_SALIDA_SUPERIOR_M = 1.18
MASA_GRUPO = {"RF-01": 105, "RF-02": 100, "RF-03": 100, "RF-04": 105, "RF-05": 100}


@dataclass
class Resultado:
    clave: str
    requisito: str
    valor: str
    limite: str
    cumple: bool | None        # None: no se puede decidir con los datos disponibles
    nota: str = ""


# ---------------------------------------------------------------------------
# Datos del CAD
# ---------------------------------------------------------------------------
def objetos_cad() -> tuple[list[dict], dict[str, np.ndarray]]:
    g, objetos, xp = vz.geometria()
    tri_obj = g["tri_obj"]
    orden = np.argsort(tri_obj, kind="stable")
    cortes = np.searchsorted(tri_obj[orden], np.arange(len(objetos) + 1))
    tris = {ob["nombre"]: g["tri"][orden[cortes[i]:cortes[i + 1]]].astype(float)
            for i, ob in enumerate(objetos)}
    return objetos, tris


def estacion(x_mundo: float | np.ndarray) -> np.ndarray:
    return vz.geometria()[2] - np.asarray(x_mundo)


PATRON_ASIENTO = re.compile(r"Seat|Chair|Armchair|Sofa|Bed|Bunk_Mattress|Stretcher", re.I)
PATRON_LITERA = re.compile(r"Bunk_Mattress|^UD_Bunk", re.I)
PATRON_ASEO = re.compile(r"Lav|Toilet|WC|Aseo", re.I)
PATRON_COCINA = re.compile(r"Galley", re.I)


INFORME_CAD = RAIZ / "07_CAD" / "interior" / "informe_montaje_af1.json"


def informe_cad() -> dict:
    return json.loads(INFORME_CAD.read_text(encoding="utf-8"))


def puertas_enclavadas() -> list[dict]:
    """Puertas interiores que el CAD deja abiertas y enclavadas (25.813(e) y (f))."""
    return informe_cad().get("puertas_abiertas_enclavadas_despegue_aterrizaje",
                             {}).get("puertas", [])


def niveles_litera(nombre: str) -> int:
    """Plazas de una litera del CAD: los objetos UD_Bunk_* tienen varios niveles."""
    for zona in informe_cad().get("zonas_completadas", {}).values():
        if isinstance(zona, dict) and nombre in zona.get("objetos_litera", []):
            return int(zona.get("niveles_por_litera", 1))
    return 1


def inventario() -> dict[str, list[str]]:
    objetos, _ = objetos_cad()
    nombres = [o["nombre"] for o in objetos if o["cat"] == "mueble"]
    return {
        "asientos": [n for n in nombres if PATRON_ASIENTO.search(n)
                     and not PATRON_LITERA.search(n)],
        "literas": [n for n in nombres if PATRON_LITERA.search(n)],
        "aseos": [n for n in nombres if PATRON_ASEO.search(n)],
        "cocinas": [n for n in nombres if PATRON_COCINA.search(n)],
    }


# ---------------------------------------------------------------------------
# 1. Salidas de emergencia (25.807 y 25.813)
# ---------------------------------------------------------------------------
def plazas_pasaje() -> dict[str, int]:
    """Plazas que cuentan como pasaje por cubierta (25.807(g)).

    Se excluyen los puestos de la cabina de vuelo y los asientos de TCP junto a las
    puertas. La tripulación de relevo y el personal de misión se cuentan como pasaje,
    que es la hipótesis conservadora.
    """
    sup = sum(z.total_plazas for z in d.zonas_de(d.Cubierta.SUPERIOR)
              if z.area is not d.Area.VUELO)
    pri = sum(z.total_plazas for z in d.zonas_de(d.Cubierta.PRINCIPAL)
              if z.area is not d.Area.PUERTA)
    return {"superior": sup, "principal": pri}


def comprobar_salidas() -> list[Resultado]:
    res = []
    pax = plazas_pasaje()
    n = len(d.PUERTAS_PRINCIPAL_M)
    capacidad = n * PLAZAS_POR_SALIDA[TIPO_PUERTA_PRINCIPAL]
    res.append(Resultado(
        "25.807(g) principal", "Plazas de pasaje frente a capacidad de las salidas por lado",
        f"{pax['principal']} plazas; {n} salidas tipo A por lado", f"≤ {capacidad}",
        pax["principal"] <= capacidad))
    res.append(Resultado(
        "25.807(g)(8)", "Con salidas tipo A, al menos dos de tipo C o mayor por lado",
        f"{n} tipo A por lado", "≥ 2", n >= 2))
    # Estaciones del ACAP: son las que se certifican (el CAD las aproxima con ±0.23 m)
    s = np.array(d.PUERTAS_PRINCIPAL_M)
    huecos = np.diff(s) - ANCHO_PUERTA_M
    res.append(Resultado(
        "25.807(f)(4)", "Separación entre salidas contiguas del mismo lado, entre bordes",
        f"máx. {huecos.max():.1f} m", f"≤ {SEPARACION_MAX_SALIDAS_M:.2f} m",
        bool(huecos.max() <= SEPARACION_MAX_SALIDAS_M)))
    res.append(Resultado(
        "25.813(a) paso", "Paso libre desde el pasillo hasta cada salida tipo A",
        f"{d.ZONA_LIBRE_PUERTA_M:.2f} m", f"≥ {PASO_TIPO_A_M:.3f} m",
        d.ZONA_LIBRE_PUERTA_M >= PASO_TIPO_A_M,
        "Sin descontar los espacios de asistencia ni los asientos de TCP, que no pueden "
        "reducirlo (25.813(b)(1))."))
    res.append(Resultado(
        "25.813(a) transversal", "Pasillo transversal entre los dos pasillos principales",
        f"{d.ZONA_LIBRE_PUERTA_M:.2f} m en cada puerta", f"≥ {PASILLO_TRANSVERSAL_M:.3f} m",
        d.ZONA_LIBRE_PUERTA_M >= PASILLO_TRANSVERSAL_M))
    # 25.813(e): puertas entre asientos ocupados en despegue y aterrizaje y las salidas
    cerradas = [z for z in d.ZONAS if z.nombre in
                ("Suite presidencial", "Despacho presidencial", "Sala de conferencias",
                 "Suite médica", "Seguridad")]
    enclavadas = puertas_enclavadas()
    salas_ok = {s.strip() for p in enclavadas for s in p["sala"].split("/")}
    sin_resolver = [z for z in cerradas if z.nombre not in salas_ok]
    afectadas = sum(z.total_plazas for z in sin_resolver)
    total = sum(z.total_plazas for z in cerradas)
    res.append(Resultado(
        "25.813(e)", "Ninguna puerta entre una plaza ocupada en despegue y aterrizaje y una "
        "salida", f"{afectadas} de {total} plazas tras puerta no enclavada",
        "0 plazas", afectadas == 0,
        f"{len(enclavadas)} puertas correderas de {len(cerradas)} salas quedan abiertas y "
        "enclavadas en despegue y aterrizaje, con la hoja alojada en el tabique "
        "(informe_montaje_af1.json)."))
    limite_sup = min(OCUPACION_SUPERIOR_SC.values())
    centro_sup, ancho_sup = salida_superior()
    res.append(Resultado(
        "SC 25-446-SC 1(a)", "Ocupación de la cubierta superior frente a su par de salidas",
        f"{pax['superior']} plazas de pasaje; 1 par de salidas a {centro_sup:.2f} m",
        f"≤ {limite_sup} (tipo I); ≤ {OCUPACION_SUPERIOR_SC['A']} (tipo A)",
        pax["superior"] <= limite_sup,
        "Límite de la condición especial de la FAA para el 747-8: 110 con salidas tipo A, "
        "55 si se clasifican como tipo C y 45 como tipo I. Se toma el caso más restrictivo."))
    obst = obstaculos_salida_superior()
    res.append(Resultado(
        "25.813 superior", "Hueco de la salida superior libre de mobiliario",
        f"{len(obst)} piezas en el hueco" + (f": {', '.join(obst)}" if obst else ""),
        "0 piezas", not obst,
        f"Hueco de {ancho_sup:.2f} m centrado en {centro_sup:.2f} m "
        "(contorno de la textura de la piel del CAD), en la franja junto al revestimiento."))
    return res


def salida_superior() -> tuple[float, float]:
    """Centro y anchura libre (m) de la salida superior, del informe de montaje del CAD."""
    p = informe_cad().get("puerta_superior")
    if not p:
        return ESTACION_SALIDA_SUPERIOR_M, ANCHO_SALIDA_SUPERIOR_M
    return float(p["s_centro"]), float(p["anchura_interior"])


def obstaculos_salida_superior(franja_y: float = 1.0,
                               salida: tuple[float, float] | None = None) -> list[str]:
    """Muebles de la cubierta superior que invaden el hueco de su par de salidas.

    Cuenta las piezas que solapan en estación con el hueco y quedan a más de franja_y
    del plano de simetría, es decir, en la franja lateral por la que se accede a la puerta.
    """
    objetos, tris = objetos_cad()
    centro, ancho = salida or salida_superior()
    s0, s1 = centro - ancho / 2, centro + ancho / 2
    z_suelo = informe_cad()["cotas"]["z_suelo_superior"]
    res = []
    for o in objetos:
        t = tris[o["nombre"]]
        if o["cat"] != "mueble" or not len(t):
            continue
        s = estacion(t[..., 0])
        if (s.max() > s0 and s.min() < s1 and t[..., 2].min() >= z_suelo - 0.05
                and np.abs(t[..., 1]).max() > franja_y):
            res.append(o["nombre"])
    return sorted(res)


# ---------------------------------------------------------------------------
# 2. Anchura y altura de los pasillos laterales (25.815)
# ---------------------------------------------------------------------------
ESTACIONES_PASILLO = {
    "Despacho presidencial": 12.75, "Sala de conferencias": 18.2,
    "Suite médica": 37.8, "Seguridad": 43.0,
}
OBJ_PARED = ("MD_Sidewall_L", "MD_Sidewall_R", "MD_Window_Bezels_L", "MD_Window_Bezels_R")


def cara_interior(x_mundo: float, z: np.ndarray, tris: dict) -> tuple[np.ndarray, np.ndarray]:
    """Semianchura libre a babor y estribor (m) a las alturas z, en la estación x."""
    resultado = []
    for lado in ("L", "R"):
        segs = [vz._interseccion_plano(tris[n], tris[n][..., 0], x_mundo)
                for n in OBJ_PARED if n.endswith(lado) and n in tris]
        segs = np.concatenate([s for s in segs if len(s)]) if segs else np.zeros((0, 2, 3))
        y = np.full(z.shape, np.nan)
        for k, zk in enumerate(z):
            z0, z1 = segs[:, 0, 2], segs[:, 1, 2]
            m = (np.minimum(z0, z1) <= zk) & (np.maximum(z0, z1) >= zk) & (z0 != z1)
            if not m.any():
                continue
            t = (zk - z0[m]) / (z1[m] - z0[m])
            yy = segs[m, 0, 1] + t * (segs[m, 1, 1] - segs[m, 0, 1])
            y[k] = np.abs(yy).min()
        resultado.append(y)
    return resultado[0], resultado[1]


def perfil_pasillo(s_doc: float, z_rel: np.ndarray | None = None) -> dict:
    """Anchura del pasillo lateral (pared a fachada de sala) en función de la altura."""
    _, tris = objetos_cad()
    z_suelo = 0.275
    z_rel = np.arange(0.0, 2.21, 0.05) if z_rel is None else z_rel
    x = vz.geometria()[2] - float(am.doc_a_base(s_doc))
    yl, yr = cara_interior(x, z_suelo + z_rel, tris)
    r = am.semiancho_salas(d.SEMIANCHO_CABINA_M) if hasattr(am, "semiancho_salas") else None
    fachada = d.SEMIANCHO_CABINA_M - d.ANCHO_PASILLO_M if r is None else r
    ancho = np.fmin(yl, yr) - fachada
    return {"z": z_rel, "ancho": ancho, "fachada": fachada, "yl": yl, "yr": yr}


def comprobar_pasillos() -> tuple[list[Resultado], dict]:
    res, perfiles = [], {}
    for zona, s in ESTACIONES_PASILLO.items():
        p = perfil_pasillo(s)
        perfiles[zona] = p
        bajo = p["z"] < ALTURA_CAMBIO_PASILLO_M
        a_bajo = np.nanmin(p["ancho"][bajo])
        alto = (p["z"] >= ALTURA_CAMBIO_PASILLO_M) & (p["z"] <= 1.80)
        a_alto = np.nanmin(p["ancho"][alto])
        # Altura hasta la que el pasillo conserva 20 in
        libre = p["z"][(p["ancho"] >= PASILLO_ALTO_M)]
        h_libre = libre.max() if len(libre) else 0.0
        res.append(Resultado(
            f"25.815 {zona}", "Anchura del pasillo lateral: bajo 25 in / de 25 in a 1.80 m",
            f"{a_bajo:.2f} / {a_alto:.2f} m",
            f"≥ {PASILLO_BAJO_M:.3f} / {PASILLO_ALTO_M:.3f} m",
            bool(a_bajo >= PASILLO_BAJO_M and a_alto >= PASILLO_ALTO_M),
            f"Conserva 20 in hasta {h_libre:.2f} m sobre el suelo."))
    return res, perfiles


# ---------------------------------------------------------------------------
# 3. Oxígeno (25.1447(c)) y ventilación (25.831(a))
# ---------------------------------------------------------------------------
def comprobar_oxigeno() -> tuple[list[Resultado], dict]:
    inv = inventario()
    plazas_cabina = d.OCUPACION_TOTAL - 4               # sin la cabina de vuelo
    literas = sum(z.literas for z in d.ZONAS)
    literas_cad = sum(niveles_litera(n) for n in inv["literas"])
    aseos = len(inv["aseos"])
    minimo = math.ceil(plazas_cabina * (1 + EXCESO_OXIGENO)) + literas \
        + UNIDADES_O2_POR_ASEO * aseos
    datos = {"plazas_cabina": plazas_cabina, "literas": literas, "literas_cad": literas_cad,
             "aseos_cad": aseos, "unidades_minimas": minimo, "tcp_portatiles": 10,
             "cabina_vuelo_rapidas": 4}
    res = [
        Resultado("25.1447(c)(1)", "Unidades de oxígeno en cabina",
                  "sin sistema definido", f"≥ {minimo} (más 2 por aseo)", None,
                  f"{plazas_cabina} plazas + 10 % y {literas} literas. Además, máscaras de "
                  "colocación rápida en los 4 puestos de vuelo (c)(2) y equipo portátil "
                  "para los 10 TCP (c)(4)."),
        Resultado("Inventario aseos", "Aseos modelados en el interior",
                  f"{aseos}", "≥ 1", aseos > 0,
                  "Suite y dos centrales. Sin aseos en la cubierta superior ni a popa."),
        Resultado("Inventario literas", "Literas: distribución frente a CAD",
                  f"{literas_cad} en CAD", f"{literas} en distribucion.py",
                  literas_cad == literas,
                  "UD_Bunk_L y UD_Bunk_R son literas de dos niveles."),
    ]
    aire = d.OCUPACION_TOTAL * AIRE_FRESCO_KG_MIN
    res.append(Resultado("25.831(a)", "Aire fresco mínimo para la ocupación total",
                         f"{aire:.1f} kg/min", "dimensiona el sistema de climatización",
                         None, f"{d.OCUPACION_TOTAL} ocupantes por 0.55 lb/min."))
    return res, datos


# ---------------------------------------------------------------------------
# 4. Masas y estaciones para el centrado (RD-05)
# ---------------------------------------------------------------------------
def centroide_objeto(t: np.ndarray) -> np.ndarray:
    a = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    c = t.mean(axis=1)
    return (c * a[:, None]).sum(axis=0) / max(a.sum(), 1e-12)


@dataclass
class Carga:
    elemento: str
    grupo: str
    masa_kg: float
    s_m: float           # estación del modelo, m desde el morro
    z_m: float
    origen: str


def cargas_cabina() -> list[Carga]:
    objetos, tris = objetos_cad()
    cub = {o["nombre"]: o["cubierta"] for o in objetos}
    asientos = inventario()["asientos"] + inventario()["literas"]
    pos = {n: centroide_objeto(tris[n]) for n in asientos}
    cargas: list[Carga] = []
    for z in d.ZONAS:
        if not z.plazas:
            continue
        s0, s1 = float(am.doc_a_base(z.x0)), float(am.doc_a_base(z.x1))
        cubierta = {"superior": "superior", "principal": "principal"}[z.cubierta.value]
        dentro = [p for n, p in pos.items() if cub[n] == cubierta
                  and s0 <= float(estacion(p[0])) <= s1]
        if dentro:
            c = np.mean(dentro, axis=0)
            s, zc, origen = float(estacion(c[0])), float(c[2]), "asientos del CAD"
        else:
            s, zc, origen = 0.5 * (s0 + s1), 0.275 + 0.6, "centro de la zona"
        for grupo, n in z.plazas.items():
            cargas.append(Carga(z.nombre, grupo, n * MASA_GRUPO[grupo], s, zc, origen))

    def centro_coleccion(patron: str) -> tuple[float, float]:
        ps = [centroide_objeto(tris[o["nombre"]]) for o in objetos
              if re.search(patron, o["nombre"])]
        c = np.mean(ps, axis=0)
        return float(estacion(c[0])), float(c[2])

    s_eq, z_eq = centro_coleccion(r"^LD_Baggage|^LD_Container")
    cargas.append(Carga("Equipaje facturado", "RF-07", 3030.0, s_eq, z_eq,
                        "contenedores del CAD"))
    cargas.append(Carga("Suministros y material para 72 h", "RF-07", 2500.0, s_eq, z_eq,
                        "hipótesis: bodega trasera"))
    s_c3, z_c3 = centro_coleccion(r"^LD_C3")
    cargas.append(Carga("Equipos de mando, HEMP y UARRSI", "RF-08", 11_600.0, s_c3, z_c3,
                        "hipótesis: bastidores C3 de la bodega delantera"))
    s_md = float(np.mean([float(am.doc_a_base(0.5 * (z.x0 + z.x1)))
                          for z in d.zonas_de(d.Cubierta.PRINCIPAL)
                          if z.area is not d.Area.PUERTA]))
    cargas.append(Carga("Configuración presidencial", "RF-08", 6400.0, s_md, 1.2,
                        "hipótesis: repartida a lo largo de la cubierta principal"))
    return cargas


# CMA del ala quebrada de la MD-1 medida por ALAS (capítulos 9, 10 y 13 de la memoria)
CMA_BORDE_ATAQUE_M = 33.02
CMA_M = 9.81


def resumen_centrado(cargas: list[Carga], mac_le: float = CMA_BORDE_ATAQUE_M,
                     mac: float = CMA_M) -> dict:
    m = np.array([c.masa_kg for c in cargas])
    s = np.array([c.s_m for c in cargas])
    def cg(mask):
        return float((m[mask] * s[mask]).sum() / m[mask].sum())
    pago = np.array([c.grupo.startswith("RF-0") and c.grupo not in ("RF-08",)
                     for c in cargas])
    total = np.ones(len(cargas), bool)
    out = {}
    for clave, mask in (("carga_de_pago", pago), ("equipos_mision", ~pago), ("total", total)):
        x = cg(mask)
        out[clave] = {"masa_kg": float(m[mask].sum()), "s_cg_m": x,
                      "pct_mac": 100 * (x - mac_le) / mac}
    return out


# ---------------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------------
def miles(x: float) -> str:
    """Entero con espacio de miles desde cinco cifras."""
    return f"{x:,.0f}".replace(",", " ") if abs(x) >= 10_000 else f"{x:.0f}"


ETIQUETAS_CONJUNTO = {"carga_de_pago": "Carga de pago", "equipos_mision": "Equipos de misión",
                      "total": "Total"}


def escribir_informe(resultados, perfiles, datos_o2, cargas, centrado) -> None:
    estado = {True: "cumple", False: "no cumple", None: "pendiente"}
    l = ["# Comprobaciones de la cabina propuesta", "",
         "Generado por `04_Modelo_CAD/codigo/cabina/comprobaciones.py`. Valores normativos de "
         "14 CFR Part 25, idénticos a la CS-25 en estas secciones. Documento de trabajo, "
         "fuera de la memoria.", "", "## Requisitos", "",
         "| Clave | Requisito | Valor | Límite | Estado |", "|---|---|---|---|---|"]
    l += [f"| {r.clave} | {r.requisito} | {r.valor} | {r.limite} | {estado[r.cumple]} |"
          for r in resultados]
    l += ["", "Notas:", ""]
    l += [f"- {r.clave}: {r.nota}" for r in resultados if r.nota]
    l += ["", "## Pasillo lateral de la cubierta principal", "",
          "Anchura entre la cara interior del revestimiento lateral y la fachada de las "
          "salas (m). Las alturas sin valor corresponden al hueco de las ventanas, donde "
          "el paso es mayor.", "",
          "| Altura sobre el suelo (m) | " + " | ".join(perfiles) + " |",
          "|---|" + "---|" * len(perfiles)]
    z = next(iter(perfiles.values()))["z"]
    for k in range(0, len(z), 4):
        celdas = ["—" if np.isnan(p["ancho"][k]) else f"{p['ancho'][k]:.2f}"
                  for p in perfiles.values()]
        l.append(f"| {z[k]:.2f} | " + " | ".join(celdas) + " |")
    l += ["", "## Cargas de cabina para el centrado", "",
          "| Elemento | Grupo | Masa (kg) | Estación (m) | Origen |", "|---|---|---|---|---|"]
    l += [f"| {c.elemento} | {c.grupo} | {miles(c.masa_kg)} | {c.s_m:.2f} | {c.origen} |"
          for c in cargas]
    l += ["", "| Conjunto | Masa (kg) | Estación del CG (m) | Posición (% CMA) |",
          "|---|---|---|---|"]
    l += [f"| {ETIQUETAS_CONJUNTO[k]} | {miles(v['masa_kg'])} | {v['s_cg_m']:.2f} | "
          f"{v['pct_mac']:.1f} |" for k, v in centrado.items()]
    l += ["", f"CMA del ala de la MD-1 en ALAS: borde de ataque en {CMA_BORDE_ATAQUE_M:.2f} m "
          f"y longitud {CMA_M:.2f} m. El porcentaje sitúa el centroide de estas cargas, "
          "no el CG del avión.", ""]
    (SALIDA / "informe.md").write_text("\n".join(l), encoding="utf-8")


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    resultados = comprobar_salidas()
    r_pas, perfiles = comprobar_pasillos()
    resultados += r_pas
    r_o2, datos_o2 = comprobar_oxigeno()
    resultados += r_o2
    cargas = cargas_cabina()
    centrado = resumen_centrado(cargas)

    with (SALIDA / "comprobaciones.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Clave", "Requisito", "Valor", "Límite", "Cumple", "Nota"])
        for r in resultados:
            estado = {True: "sí", False: "no", None: "pendiente"}[r.cumple]
            w.writerow([r.clave, r.requisito, r.valor, r.limite, estado, r.nota])
    with (SALIDA / "cargas_centrado.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Elemento", "Grupo", "Masa (kg)", "Estación (m)", "Altura (m)", "Origen"])
        for c in cargas:
            w.writerow([c.elemento, c.grupo, f"{c.masa_kg:.0f}", f"{c.s_m:.2f}",
                        f"{c.z_m:.2f}", c.origen])
    perf = {k: {kk: [None if np.isnan(v) else round(float(v), 4) for v in vv]
                for kk, vv in p.items() if kk in ("z", "ancho")}
            for k, p in perfiles.items()}
    (SALIDA / "resumen.json").write_text(json.dumps(
        {"resultados": [asdict(r) for r in resultados], "oxigeno": datos_o2,
         "centrado": centrado, "perfiles_pasillo": perf}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    escribir_informe(resultados, perfiles, datos_o2, cargas, centrado)
    for r in resultados:
        estado = {True: "CUMPLE", False: "NO CUMPLE", None: "PENDIENTE"}[r.cumple]
        print(f"[{estado:9}] {r.clave}: {r.valor} (límite {r.limite})")
    for k, v in centrado.items():
        print(f"{k}: {v['masa_kg']:.0f} kg en s = {v['s_cg_m']:.2f} m ({v['pct_mac']:.1f} % CMA)")


if __name__ == "__main__":
    main()
