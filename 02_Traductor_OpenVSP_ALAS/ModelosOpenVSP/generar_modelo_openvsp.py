"""Construye B-747-8i_tren_desplegado.vsp3 con la API de OpenVSP 3.55.0.

Escribe además la versión de teselado reducido y, a partir de ella, la versión
limpia sin tren (B-747-8i_sin_tren_ligero.vsp3). El fuselaje y el carenado
ala-fuselaje son superficies cerradas, sin pozos de tren, por lo que la
configuración limpia se obtiene eliminando ruedas, patas y compuertas.

Entrada: datos/geometria_747_8i.json (geometria_referencia.py) y perfiles/.
Sistema de referencia: x atrás desde el morro, y a la derecha, z arriba desde el
suelo (actitud estática del ACAP, figura 2.3.2). Unidades SI.

Datos que no proceden de la geometría de referencia (véase LEEME.md):
    Tren: neumáticos, vías, batalla, paso y separación de ruedas del ACAP 7-5 y
        2-5 [boeing_acap_7478_2026]; neumáticos sin deflexión estática (el ACAP
        no la da).
    Incidencia y torsión del ala: incidencia geométrica de los cortes del
        modelo Blender (+1.86° en la raíz, +0.47° en la punta).
    Perfiles: SC(2) de NASA TP-2969 [harris1990_tp2969] en el ala (HIPÓTESIS
        H6) y NACA 0010 en la cola (HIPÓTESIS H8). Incidencia del estabilizador
        -2.0° (valor inicial de geometria_747.py, H7).

Uso:
    python generar_modelo_openvsp.py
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

import perfiles

RUTA = Path(__file__).resolve().parent
RAIZ = _RP("")
PYTHON_VSP = RAIZ / "Herramientas_externas" / "OpenVSP-3.55.0" / "python"
for paquete in ("openvsp", "degen_geom", "openvsp_config", "utilities"):
    sys.path.insert(0, str(PYTHON_VSP / paquete))
import openvsp as vsp  # noqa: E402

GEOMETRIA = RUTA / "datos" / "geometria_747_8i.json"
SALIDA = RUTA / "B-747-8i_tren_desplegado.vsp3"
SALIDA_LIGERO = RUTA / "B-747-8i_tren_desplegado_ligero.vsp3"
SALIDA_SIN_TREN = RUTA / "B-747-8i_sin_tren_ligero.vsp3"

# Cola: geometria_747.DatosCola (H7, H8)
INCIDENCIA_ESTABILIZADOR_DEG = -2.0
ESPESOR_COLA = 0.10


# ---------------------------------------------------------------------------
# Utilidades de la API
# ---------------------------------------------------------------------------

def _parm(geom: str, nombre: str, grupo: str, valor: float) -> None:
    pid = vsp.GetParm(geom, nombre, grupo)
    if not pid:
        raise KeyError(f"{nombre}/{grupo} no existe en {vsp.GetGeomName(geom)}")
    vsp.SetParmVal(pid, float(valor))


def _parm_xsec(xsec: str, nombre: str, valor: float) -> None:
    pid = vsp.GetXSecParm(xsec, nombre)
    if not pid:
        raise KeyError(f"{nombre} no existe en la sección")
    vsp.SetParmVal(pid, float(valor))


def _colocar(geom: str, origen, angulos=(0.0, 0.0, 0.0), simetria: bool = False) -> None:
    for eje, v in zip("XYZ", origen):
        _parm(geom, f"{eje}_Rel_Location", "XForm", v)
    for eje, a in zip("XYZ", angulos):
        _parm(geom, f"{eje}_Rel_Rotation", "XForm", a)
    _parm(geom, "Sym_Planar_Flag", "Sym", vsp.SYM_XZ if simetria else 0)


def angulos_xyz(r: np.ndarray) -> tuple[float, float, float]:
    """Ángulos (°) tales que r = Rx(a)·Ry(b)·Rz(c), convención de OpenVSP."""
    b = math.asin(max(-1.0, min(1.0, r[0, 2])))
    c = math.atan2(-r[0, 1], r[0, 0])
    a = math.atan2(-r[1, 2], r[2, 2])
    return math.degrees(a), math.degrees(b), math.degrees(c)


def _secciones(geom: str, n: int) -> str:
    """Deja n secciones en un fuselaje y devuelve su superficie de secciones."""
    xs = vsp.GetXSecSurf(geom, 0)
    while vsp.GetNumXSec(xs) > 2:
        vsp.CutXSec(geom, 1)
    while vsp.GetNumXSec(xs) < n:
        vsp.InsertXSec(geom, 0, vsp.XS_CIRCLE)
    return xs


def contorno_cerrado(semi: np.ndarray) -> np.ndarray:
    """Contorno completo desde el punto derecho, bajando por la quilla.

    semi: semicontorno (y >= 0) ordenado de la quilla al techo.
    """
    k = int(np.argmax(semi[:, 0]))
    derecha_baja = semi[k::-1]
    izquierda = semi[1:-1] * [-1, 1]
    derecha_alta = semi[:k - 1:-1] if k > 0 else semi[::-1]
    return np.r_[derecha_baja, izquierda, derecha_alta]


def fuselaje(nombre: str, secciones: list[dict], origen=(0.0, 0.0, 0.0),
             angulos=(0.0, 0.0, 0.0), simetria: bool = False,
             tapas: bool = False) -> str:
    """Fuselaje genérico por secciones.

    Cada sección: {"x", "forma": "punto" | "puntos" | "circulo" | "caja",
    "zc", "yc", y según la forma "contorno" (N×2, absoluto), "d", "ancho", "alto"}.
    Las coordenadas son locales respecto a origen.
    """
    g = vsp.AddGeom("FUSELAGE")
    vsp.SetGeomName(g, nombre)
    xs = _secciones(g, len(secciones))
    x0, x1 = secciones[0]["x"], secciones[-1]["x"]
    largo = x1 - x0
    _parm(g, "Length", "Design", largo)
    for i, s in enumerate(secciones):
        forma = {"punto": vsp.XS_POINT, "puntos": vsp.XS_FILE_FUSE,
                 "circulo": vsp.XS_CIRCLE, "caja": vsp.XS_SUPER_ELLIPSE}[s["forma"]]
        vsp.ChangeXSecShape(xs, i, forma)
        x = vsp.GetXSec(xs, i)
        # las secciones extremas heredan las tangencias de las puntas por defecto
        vsp.ResetXSecSkinParms(x)
        zc = s.get("zc", 0.0)
        if s["forma"] == "puntos":
            c = np.asarray(s["contorno"], dtype=float)
            zc = 0.5 * (c[:, 1].max() + c[:, 1].min())
            vsp.SetXSecPnts(x, [vsp.vec3d(float(a), float(b - zc), 0.0) for a, b in c])
            _parm_xsec(x, "Width", float(np.ptp(c[:, 0])))
            _parm_xsec(x, "Height", float(np.ptp(c[:, 1])))
        elif s["forma"] == "circulo":
            _parm_xsec(x, "Circle_Diameter", max(s["d"], 1e-3))
        elif s["forma"] == "caja":
            _parm_xsec(x, "Super_Width", s["ancho"])
            _parm_xsec(x, "Super_Height", s["alto"])
            _parm_xsec(x, "Super_M", 4.0)
            _parm_xsec(x, "Super_N", 4.0)
        if 0 < i < len(secciones) - 1:
            _parm_xsec(x, "XLocPercent", (s["x"] - x0) / largo)
        _parm_xsec(x, "ZLocPercent", zc / largo)
        _parm_xsec(x, "YLocPercent", s.get("yc", 0.0) / largo)
    if tapas:
        _parm(g, "CapUMinOption", "EndCap", vsp.FLAT_END_CAP)
        _parm(g, "CapUMaxOption", "EndCap", vsp.FLAT_END_CAP)
    _colocar(g, (origen[0] + x0, origen[1], origen[2]), angulos, simetria)
    vsp.Update()
    return g


def ala(nombre: str, estaciones: list[dict], simetria: bool = True,
        rot_x: float = 0.0, tess_u: int = 6) -> str:
    """Superficie sustentadora por estaciones.

    Cada estación: {"x_ba", "s" (coordenada en envergadura), "h" (desplazamiento
    normal: z en el ala, -y en la deriva), "cuerda", "torsion", "perfil"}, donde
    perfil es una ruta .dat o un espesor relativo (NACA 4 cifras simétrico).

    XSec_0 no admite torsión: la de la raíz se aplica como giro del componente
    alrededor del borde de ataque de la raíz (Y_Rel_Rotation) y las estaciones se
    expresan en ese sistema girado, con torsiones relativas a la raíz. Todas las
    secciones giran alrededor de su borde de ataque, que conserva su posición.
    """
    g = vsp.AddGeom("WING")
    vsp.SetGeomName(g, nombre)
    # La simetría se fija antes que las secciones: cambiarla después reescala
    # todas las envergaduras para conservar TotalSpan.
    _parm(g, "Sym_Planar_Flag", "Sym", vsp.SYM_XZ if simetria else 0)
    vsp.Update()
    xs = vsp.GetXSecSurf(g, 0)
    while vsp.GetNumXSec(xs) < len(estaciones):
        vsp.InsertXSec(g, vsp.GetNumXSec(xs) - 1, vsp.XS_FOUR_SERIES)
    vsp.Update()  # renombra los grupos XSec_i
    e0 = estaciones[0]
    theta0 = e0["torsion"]
    c, s = math.cos(math.radians(theta0)), math.sin(math.radians(theta0))
    locales = []
    for e in estaciones:
        dx, dh = e["x_ba"] - e0["x_ba"], e["h"] - e0["h"]
        # p_local = Ry(theta0)^T · (p - p0), con h en el papel de z
        locales.append(dict(e, x_ba=c * dx - s * dh, h=s * dx + c * dh,
                            torsion=e["torsion"] - theta0))
    estaciones = locales
    for i, e in enumerate(estaciones):
        if isinstance(e["perfil"], Path):
            vsp.ChangeXSecShape(xs, i, vsp.XS_FILE_AIRFOIL)
            vsp.ReadFileAirfoil(vsp.GetXSec(xs, i), str(e["perfil"]))
        else:
            vsp.ChangeXSecShape(xs, i, vsp.XS_FOUR_SERIES)
            _parm_xsec(vsp.GetXSec(xs, i), "ThickChord", e["perfil"])
            _parm_xsec(vsp.GetXSec(xs, i), "Camber", 0.0)
        if i > 0:
            x = vsp.GetXSec(xs, i)
            a = estaciones[i - 1]
            vsp.SetDriverGroup(g, i, vsp.SPAN_WSECT_DRIVER, vsp.ROOTC_WSECT_DRIVER,
                               vsp.TIPC_WSECT_DRIVER)
            ds, dh, dx = e["s"] - a["s"], e["h"] - a["h"], e["x_ba"] - a["x_ba"]
            envergadura = math.hypot(ds, dh)
            _parm_xsec(x, "Span", envergadura)
            _parm_xsec(x, "Root_Chord", a["cuerda"])
            _parm_xsec(x, "Tip_Chord", e["cuerda"])
            _parm_xsec(x, "Sweep_Location", 0.0)
            _parm_xsec(x, "Sweep", math.degrees(math.atan2(dx, envergadura)))
            _parm_xsec(x, "Dihedral", math.degrees(math.atan2(dh, ds)))
            _parm_xsec(x, "SectTess_U", tess_u)
            _parm_xsec(x, "Twist", e["torsion"])
            _parm_xsec(x, "Twist_Location", 0.0)
    vsp.Update()
    if rot_x:
        origen = (e0["x_ba"], 0.0, e0["s"])
    else:
        origen = (e0["x_ba"], e0["s"], e0["h"])
    _colocar(g, origen, (rot_x, theta0, 0.0), simetria)
    vsp.Update()
    _fijar_totales(g, 2 if simetria else 1)
    return g


def _fijar_totales(g: str, n_lados: int) -> None:
    """Escribe magnitudes derivadas coherentes en las secciones y en el total.

    Con el grupo conductor (envergadura, cuerdas) la API no recalcula Area,
    Aspect, Taper ni Avg_Chord de cada sección, ni TotalArea. Al releer el
    .vsp3, OpenVSP resuelve con esos valores obsoletos y deforma el ala; por
    eso se asignan aquí sus valores exactos.
    """
    xs = vsp.GetXSecSurf(g, 0)
    area_total = envergadura_total = 0.0
    for i in range(1, vsp.GetNumXSec(xs)):
        x = vsp.GetXSec(xs, i)
        b, cr, ct = (vsp.GetParmVal(vsp.GetXSecParm(x, n))
                     for n in ("Span", "Root_Chord", "Tip_Chord"))
        area = b * (cr + ct) / 2
        for nombre, valor in (("Area", area), ("Aspect", b * b / area),
                              ("Taper", ct / cr), ("Avg_Chord", (cr + ct) / 2)):
            _parm_xsec(x, nombre, valor)
        area_total += area
        envergadura_total += b
    _parm(g, "TotalSpan", "WingGeom", n_lados * envergadura_total)
    _parm(g, "TotalArea", "WingGeom", n_lados * area_total)
    vsp.Update()


# ---------------------------------------------------------------------------
# Componentes
# ---------------------------------------------------------------------------

def construir_fuselaje(geo: dict) -> str:
    f = geo["fuselaje"]
    secc = [{"x": 0.0, "forma": "punto", "zc": f["punta_morro"][1]}]
    for s in f["secciones"]:
        secc.append({"x": s["x"], "forma": "puntos",
                     "contorno": contorno_cerrado(np.array(s["semicontorno"]))})
    secc.append({"x": f["punta_cola"][0], "forma": "punto", "zc": f["punta_cola"][1]})
    g = fuselaje("Fuselaje", secc)
    _parm(g, "Tess_W", "Shape", 41)
    return g


def construir_carenado_ventral(geo: dict) -> str:
    c = geo["carenado_ala_fuselaje"]
    secc = [{"x": s["x"], "forma": "puntos",
             "contorno": contorno_cerrado(np.array(s["semicontorno"]))} for s in c["secciones"]]
    z0 = 0.5 * (secc[0]["contorno"][:, 1].max() + secc[0]["contorno"][:, 1].min())
    z1 = 0.5 * (secc[-1]["contorno"][:, 1].max() + secc[-1]["contorno"][:, 1].min())
    secc = ([{"x": c["x_ini"], "forma": "punto", "zc": z0}] + secc
            + [{"x": c["x_fin"], "forma": "punto", "zc": z1}])
    return fuselaje("Carenado_ala_fuselaje", secc)


def incidencias_ala(secc: list[dict]) -> list[float]:
    """Incidencia geométrica del Blender en cada estación (°).

    Es el ángulo de la recta borde de ataque-borde de salida respecto al eje x,
    medido en los cortes del modelo. El corte de la punta atraviesa el
    redondeo del extremo (t/c ≈ 5 %) y no define la cuerda: se toma la
    incidencia de la estación anterior.
    """
    inc = [s["incidencia_deg"] for s in secc]
    inc[-1] = inc[-2]
    return inc


def construir_ala(geo: dict) -> str:
    secc = geo["ala"]["secciones"]
    y_punta = secc[-1]["estacion"]
    est = []
    for s, inc in zip(secc, incidencias_ala(secc)):
        y = s["estacion"]
        est.append({"x_ba": s["x_ba"], "s": y, "h": s["z_ba"], "cuerda": s["cuerda"],
                    "torsion": inc, "perfil": perfiles.escribir_estacion(y, y_punta)})
    return ala("Ala", est, tess_u=5)


def construir_estabilizador(geo: dict) -> str:
    est = [{"x_ba": s["x_ba"], "s": s["estacion"], "h": s["z_ba"], "cuerda": s["cuerda"],
            "torsion": INCIDENCIA_ESTABILIZADOR_DEG, "perfil": ESPESOR_COLA}
           for s in geo["estabilizador"]["secciones"]]
    return ala("Estabilizador_horizontal", est)


def construir_deriva(geo: dict) -> str:
    est = [{"x_ba": s["x_ba"], "s": s["estacion"], "h": 0.0, "cuerda": s["cuerda"],
            "torsion": 0.0, "perfil": ESPESOR_COLA}
           for s in geo["deriva"]["secciones"]]
    return ala("Deriva", est, simetria=False, rot_x=90.0)


def construir_gondola(nombre: str, g: dict) -> list[str]:
    """Capó de fan (BOR de flujo pasante) y cuerpo central (núcleo y conos)."""
    x = np.array(g["x"])
    largo = x[-1] - g["x_labio"]
    r_ref = g["r_labio"]
    u = (x - g["x_labio"]) / largo
    ext = np.r_[[[0.0, 0.0]], np.c_[u, (np.array(g["r_ext"]) - r_ref) / largo]]
    intr = np.r_[[[0.0, 0.0]], np.c_[u, (np.array(g["r_int"]) - r_ref) / largo]]
    b = vsp.AddGeom("BODYOFREVOLUTION")
    vsp.SetGeomName(b, f"{nombre}_capo")
    vsp.ChangeBORXSecShape(b, vsp.XS_FILE_AIRFOIL)
    vsp.SetBORAirfoilUpperPnts(b, [vsp.vec3d(float(a), float(c), 0.0) for a, c in ext])
    vsp.SetBORAirfoilLowerPnts(b, [vsp.vec3d(float(a), float(c), 0.0) for a, c in intr])
    _parm(b, "Mode", "Design", vsp.BOR_FLOWTHROUGH)
    _parm(b, "Diameter", "Design", 2 * r_ref)
    _parm(b, "Chord", "XSecCurve", largo)
    _parm(b, "ThickChord", "XSecCurve", vsp.GetParmVal(b, "BaseThickChord", "XSecCurve"))
    _colocar(b, (g["x_labio"], g["eje_y"], g["eje_z"]), simetria=True)
    vsp.Update()

    cx, cr = np.array(g["cuerpo_x"]), np.array(g["cuerpo_r"])
    secc = [{"x": float(a - cx[0]), "forma": "punto" if r <= 1e-6 else "circulo",
             "d": 2 * float(r)} for a, r in zip(cx, cr)]
    c = fuselaje(f"{nombre}_nucleo", secc, (cx[0], g["eje_y"], g["eje_z"]), simetria=True)
    return [b, c]


def construir_pilon(nombre: str, p: dict) -> str:
    secc = [{"x": s["x"], "forma": "caja", "ancho": s["anchura"],
             "alto": s["z_sup"] - s["z_inf"], "zc": 0.5 * (s["z_sup"] + s["z_inf"]),
             "yc": 0.0} for s in p["secciones"]]
    y = float(np.mean([s["y"] for s in p["secciones"]]))
    return fuselaje(nombre, secc, (0.0, y, 0.0), simetria=True, tapas=True)


def construir_carenados_flap(geo: dict) -> list[str]:
    ids = []
    for k, c in enumerate(geo["carenados_flap"], start=1):
        y = float(np.mean([s["y"] for s in c["secciones"]]))
        secc = []
        for s in c["secciones"]:
            cont = contorno_cerrado(np.array(s["semicontorno"]))
            secc.append({"x": s["x"], "forma": "puntos", "contorno": cont,
                         "yc": s["y"] - y})
        z0 = 0.5 * (secc[0]["contorno"][:, 1].max() + secc[0]["contorno"][:, 1].min())
        z1 = 0.5 * (secc[-1]["contorno"][:, 1].max() + secc[-1]["contorno"][:, 1].min())
        secc = ([{"x": c["x_ini"], "forma": "punto", "zc": z0, "yc": secc[0]["yc"]}] + secc
                + [{"x": c["x_fin"], "forma": "punto", "zc": z1, "yc": secc[-1]["yc"]}])
        ids.append(fuselaje(f"Carenado_flap_{k}", secc, (0.0, y, 0.0), simetria=True))
    return ids


def construir_ruedas(acap: dict) -> str:
    """Componente Gear con los tres trenes y los neumáticos del ACAP 7-5."""
    g = vsp.AddGeom("GEAR")
    vsp.SetGeomName(g, "Tren_ruedas")
    _parm(g, "m_ModelLenUnits", "Gear", vsp.LEN_M)
    # sin plano de suelo: entraría en la teselación y en los análisis
    _parm(g, "ShowNominalGroundPlane", "GroundPlane", 0)
    x_ala = acap["x_tren_morro"] + acap["dx_morro_tren_ala"]
    trenes = [
        ("morro", acap["x_tren_morro"], 0.0, False, 1, acap["separacion_ruedas_morro"],
         acap["neumatico_morro_in"]),
        ("ala", x_ala, acap["via_tren_ala"] / 2, True, 2, acap["separacion_ruedas_principal"],
         acap["neumatico_principal_in"]),
        ("fuselaje", x_ala + acap["dx_tren_ala_fuselaje"], acap["via_tren_fuselaje"] / 2, True, 2,
         acap["separacion_ruedas_principal"], acap["neumatico_principal_in"]),
    ]
    for nombre, x, y, sim, tandem, separacion, (d, w, llanta) in trenes:
        b = vsp.CreateAndAddBogie(g)
        valores = {
            ("Symmetrical", "Bogie"): 1.0 if sim else 0.0,
            ("NumAcross", "Bogie"): 2,
            ("NumTandem", "Bogie"): tandem,
            ("SpacingType", "Bogie"): vsp.BOGIE_CENTER_DIST,
            ("Spacing", "Bogie"): separacion,
            ("PitchType", "Bogie"): vsp.BOGIE_CENTER_DIST,
            ("Pitch", "Bogie"): acap["paso_ejes_principal"],
            ("XContactPt", "Bogie"): x,
            ("YContactPt", "Bogie"): y,
            ("ZAboveGround", "Bogie"): 0.0,
            ("DiameterMode", "Tire"): vsp.TIRE_DIM_IN,
            ("DiameterIn", "Tire"): d,
            ("WidthMode", "Tire"): vsp.TIRE_DIM_IN,
            ("WidthIn", "Tire"): w,
            ("DrimMode", "Tire"): vsp.TIRE_DIM_IN,
            ("DrimIn", "Tire"): llanta,
            ("SLRMode", "Tire"): vsp.TIRE_DIM_FRAC,
            ("DeflectionPct", "Tire"): 0.0,
        }
        for (parm, grupo), v in valores.items():
            pid = vsp.FindParm(b, parm, grupo)
            if not pid:
                raise KeyError(f"{parm}/{grupo} no existe en el bogie")
            vsp.SetParmVal(pid, float(v))
    vsp.Update()
    return g


def construir_patas(geo: dict) -> list[str]:
    """Patas, tirantes, bogies y compuertas como prismas orientados."""
    ids = []
    for k, p in enumerate(geo["tren"]["piezas"], start=1):
        ejes = np.array(p["ejes"])  # filas: e1, e2, e3
        largo, ancho, alto = p["dims"]
        centro = np.array(p["centro"])
        origen = centro - 0.5 * largo * ejes[0]
        if p["cilindro"]:
            s = {"forma": "circulo", "d": 0.5 * (ancho + alto)}
        else:
            s = {"forma": "caja", "ancho": ancho, "alto": alto}
        secc = [dict(s, x=0.0), dict(s, x=0.5 * largo), dict(s, x=largo)]
        nombre = f"Tren_{p['pata']}_{p['nombre']}_{k}"
        ids.append(fuselaje(nombre, secc, tuple(origen), angulos_xyz(ejes.T),
                            simetria=p["simetrica"], tapas=True))
    return ids


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------

def construir(geo: dict) -> dict[str, list[str]]:
    vsp.VSPRenew()
    vsp.SetVSP3FileName(str(SALIDA))
    grupos: dict[str, list[str]] = {
        "fuselaje": [construir_fuselaje(geo), construir_carenado_ventral(geo)],
        "ala": [construir_ala(geo)],
        "cola": [construir_estabilizador(geo), construir_deriva(geo)],
        "gondolas": [], "pilones": [],
        "carenados_flap": construir_carenados_flap(geo),
        "tren": [construir_ruedas(geo["acap"])] + construir_patas(geo),
    }
    for k, g in geo["gondolas"].items():
        grupos["gondolas"] += construir_gondola(f"Gondola_{k}", g)
        grupos["pilones"].append(construir_pilon(f"Pilon_{k}", geo["pilones"][k]))
    vsp.Update()
    return grupos


def comprobar(grupos: dict[str, list[str]]) -> dict[str, list[float]]:
    """Extensión de cada grupo por muestreo de su superficie principal.

    Se muestrea la superficie en lugar de usar la caja de OpenVSP, que en los
    componentes girados y en el tren (plano de suelo) no es representativa.
    """
    cajas = {}
    malla = np.linspace(0.0, 1.0, 25)
    for nombre, ids in grupos.items():
        puntos = []
        for g in ids:
            if vsp.GetGeomTypeName(g) == "Gear":
                continue
            p = np.array([[q.x(), q.y(), q.z()] for q in
                          (vsp.CompPnt01(g, 0, u, w) for u in malla for w in malla)])
            puntos.append(p)
            if vsp.GetParmVal(g, "Sym_Planar_Flag", "Sym") == vsp.SYM_XZ:
                puntos.append(p * [1, -1, 1])
        p = np.vstack(puntos)
        cajas[nombre] = [round(float(v), 3) for v in (*p.min(0), *p.max(0))]
    return cajas


def aplicar_teselado_ligero() -> None:
    """Reduce la teselación de todos los componentes sin cambiar su geometría.

    Divisiones por tramo entre secciones (SectTess_U) y en el contorno de la
    sección (Tess_W). El modelo completo queda en torno a 156 000 triángulos y
    el ligero en torno a 42 000.
    """
    for g in vsp.FindGeoms():
        tipo, nombre = vsp.GetGeomTypeName(g), vsp.GetGeomName(g)
        pieza_tren = tipo == "Fuselage" and nombre.startswith("Tren_")
        if tipo == "Gear":
            forma, tramo = {"Tess_U": 6, "Tess_W": 7}, None
        elif tipo == "BodyOfRevolution":
            forma, tramo = {"Tess_U": 4}, None
        elif tipo == "Wing":
            forma, tramo = {"Tess_W": 21}, 2
        elif nombre == "Fuselaje":
            forma, tramo = {"Tess_W": 25}, 2
        else:
            forma, tramo = {"Tess_W": 9 if pieza_tren else 13}, 1 if pieza_tren else 2
        for parm, valor in forma.items():
            _parm(g, parm, "Shape", valor)
        if tramo:
            xs = vsp.GetXSecSurf(g, 0)
            for i in range(vsp.GetNumXSec(xs)):
                pid = vsp.GetXSecParm(vsp.GetXSec(xs, i), "SectTess_U")
                if pid:
                    vsp.SetParmVal(pid, tramo)
    vsp.Update()


def eliminar_tren() -> int:
    """Elimina el componente Gear y las piezas Tren_*; devuelve cuántas se eliminan."""
    tren = [g for g in vsp.FindGeoms()
            if vsp.GetGeomTypeName(g) == "Gear" or vsp.GetGeomName(g).startswith("Tren_")]
    vsp.DeleteGeomVec(tren)
    vsp.Update()
    return len(tren)


def main() -> None:
    geo = json.loads(GEOMETRIA.read_text(encoding="utf-8"))
    grupos = construir(geo)
    vsp.WriteVSPFile(str(SALIDA), vsp.SET_ALL)
    print(f"Modelo escrito en {SALIDA.name}: {sum(map(len, grupos.values()))} componentes")
    for nombre, caja in comprobar(grupos).items():
        print(f"  {nombre:15s} min {caja[:3]}  max {caja[3:]}")
    aplicar_teselado_ligero()
    vsp.WriteVSPFile(str(SALIDA_LIGERO), vsp.SET_ALL)
    print(f"Versión de teselado reducido escrita en {SALIDA_LIGERO.name}")
    n = eliminar_tren()
    vsp.SetVSP3FileName(str(SALIDA_SIN_TREN))
    vsp.WriteVSPFile(str(SALIDA_SIN_TREN), vsp.SET_ALL)
    print(f"Versión sin tren escrita en {SALIDA_SIN_TREN.name}: {n} componentes eliminados")


if __name__ == "__main__":
    main()
