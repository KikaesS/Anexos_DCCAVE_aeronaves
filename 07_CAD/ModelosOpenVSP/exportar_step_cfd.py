"""Exporta la superficie exterior simplificada del 747-8I a STEP para CFD.

Reconstruye la configuración limpia de B-747-8i_sin_tren_ligero.vsp3 (sin
tren) a partir de datos/geometria_747_8i.json con las funciones de
generar_modelo_openvsp.py, pero con muy pocos puntos de control:

    - Fuselaje, carenado ala-fuselaje y pilones: se conservan solo las
      secciones necesarias para que la interpolación lineal entre ellas no se
      aparte de las secciones originales más de TOL_SECCION. Los contornos se
      remuestrean por longitud de arco a N_SEMICONTORNO puntos.
    - Ala: estaciones seleccionadas con el mismo criterio (TOL_ALA) y perfiles
      SC(2) de N_PERFIL puntos en distribución coseno.
    - Góndolas: el capó de flujo pasante y el cuerpo central (que atraviesa la
      pared del capó, véase LEEME.md) se sustituyen por un cuerpo de revolución
      cerrado. Sigue el radio exterior del capó; la toma se cierra con un
      casquete elíptico y la tobera con un cono de cola elíptico que termina en
      la punta del cono del núcleo.
    - Pilones: la sección superelíptica se sustituye por un rectángulo
      redondeado de igual anchura y altura (radio de esquina RADIO_PILON por el
      lado menor), exacto con pocos puntos de control.
    - Carenados de flap: se eliminan (cortan el borde de salida y generan caras
      de muy pequeño tamaño).

La intersección de superficies de OpenVSP recorta las partes interiores y
escribe un único sólido B-rep (MANIFOLD_SOLID_BREP con un CLOSED_SHELL).

Entrada: datos/geometria_747_8i.json y perfiles/.
Salida: CFD/B-747-8i_cfd_simple.stp y el .vsp3 de control.
Sistema de referencia y unidades: los del modelo (LEEME.md), en metros.

Uso:
    python exportar_step_cfd.py
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np

import generar_modelo_openvsp as gm
import perfiles

vsp = gm.vsp

RUTA = Path(__file__).resolve().parent
GEOMETRIA = RUTA / "datos" / "geometria_747_8i.json"
CARPETA_SALIDA = RUTA / "CFD"
CARPETA_PERFILES = CARPETA_SALIDA / "perfiles"
SALIDA_VSP3 = CARPETA_SALIDA / "B-747-8i_cfd_simple.vsp3"
SALIDA_STEP = CARPETA_SALIDA / "B-747-8i_cfd_simple.stp"

N_SEMICONTORNO = 21      # puntos del semicontorno de fuselaje y carenado
N_PERFIL = 25            # puntos por cara de los perfiles del ala
TOL_SECCION = 0.05       # desviación admitida entre secciones (m)
TOL_ALA = 0.03           # desviación admitida en la planta del ala (m)
TOL_PILON = 0.03         # desviación admitida en las secciones del pilón (m)
RADIO_PILON = 0.3        # radio de esquina del pilón / lado menor
LONGITUD_CASQUETE = 0.35  # casquete de la toma, por delante del labio (m)


# ---------------------------------------------------------------------------
# Selección de secciones y remuestreo
# ---------------------------------------------------------------------------

def seleccionar(x: np.ndarray, f: np.ndarray, tol: float) -> list[int]:
    """Índices mínimos tales que la interpolación lineal en x de f entre ellos
    reproduce todas las filas de f con error (norma infinito por punto) < tol.

    f: (n, m, d) o (n, m); la distancia se mide sobre el último eje.
    """
    f = f.reshape(len(x), -1, f.shape[-1]) if f.ndim > 2 else f[:, :, None]
    kept = [0, len(x) - 1]
    while True:
        peor, i_peor = 0.0, -1
        kept.sort()
        for a, b in zip(kept[:-1], kept[1:]):
            for i in range(a + 1, b):
                t = (x[i] - x[a]) / (x[b] - x[a])
                err = np.linalg.norm((1 - t) * f[a] + t * f[b] - f[i], axis=-1).max()
                if err > peor:
                    peor, i_peor = err, i
        if peor < tol:
            return kept
        kept.append(i_peor)


def remuestrear(c: np.ndarray, n: int) -> np.ndarray:
    """Remuestrea una polilínea a n puntos equiespaciados en longitud de arco."""
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    u = np.linspace(0.0, s[-1], n)
    return np.c_[np.interp(u, s, c[:, 0]), np.interp(u, s, c[:, 1])]


def simplificar_cuerpo(secciones: list[dict], tol: float) -> tuple[list[dict], float]:
    """Remuestrea semicontornos y elimina secciones redundantes.

    Devuelve las secciones simplificadas y el error máximo de remuestreo (m).
    """
    err_rem = 0.0
    nuevas = []
    for s in secciones:
        semi = np.asarray(s["semicontorno"], dtype=float)
        r = remuestrear(semi, N_SEMICONTORNO)
        # distancia de cada punto original a la polilínea remuestreada
        d = min_dist_polilinea(semi, r)
        err_rem = max(err_rem, float(d.max()))
        nuevas.append(dict(s, semicontorno=r.tolist()))
    x = np.array([s["x"] for s in nuevas])
    f = np.array([s["semicontorno"] for s in nuevas])
    idx = seleccionar(x, f, tol)
    return [nuevas[i] for i in idx], err_rem


def min_dist_polilinea(p: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Distancia de cada punto de p a la polilínea c."""
    a, b = c[:-1], c[1:]
    ab = b - a
    t = np.clip(np.einsum("ijk,jk->ij", p[:, None] - a[None], ab)
                / np.maximum((ab * ab).sum(1), 1e-12), 0.0, 1.0)
    q = a[None] + t[..., None] * ab[None]
    return np.linalg.norm(p[:, None] - q, axis=-1).min(axis=1)


# ---------------------------------------------------------------------------
# Componentes
# ---------------------------------------------------------------------------

def perfil_estacion(y: float, y_punta: float) -> Path:
    """Perfil SC(2) de la estación con N_PERFIL puntos por cara."""
    CARPETA_PERFILES.mkdir(parents=True, exist_ok=True)
    p = perfiles.mezclar(perfiles.pesos_estacion(y, y_punta), n=N_PERFIL)
    ruta = CARPETA_PERFILES / f"ala_y{y:06.3f}.dat"
    ruta.write_text(f"747-8I CFD y = {y:.3f} m\n"
                    + "\n".join(f"{a:.6f} {b:.6f}" for a, b in p) + "\n")
    return ruta


def construir_ala(geo: dict) -> tuple[str, int]:
    secc = geo["ala"]["secciones"]
    y_punta = secc[-1]["estacion"]
    inc = gm.incidencias_ala(secc)
    y = np.array([s["estacion"] for s in secc])
    # planta y torsión: bordes de ataque y salida en (x, z)
    f = np.array([[[s["x_ba"], s["z_ba"]], [s["x_bs"], s["z_bs"]]] for s in secc])
    idx = seleccionar(y, f, TOL_ALA)
    est = [{"x_ba": secc[i]["x_ba"], "s": secc[i]["estacion"], "h": secc[i]["z_ba"],
            "cuerda": secc[i]["cuerda"], "torsion": inc[i],
            "perfil": perfil_estacion(secc[i]["estacion"], y_punta)} for i in idx]
    return gm.ala("Ala", est, tess_u=5), len(idx)


def construir_pilon(nombre: str, p: dict) -> tuple[str, int]:
    """Pilón de sección superelíptica (m = n = 4) con secciones reducidas."""
    s = p["secciones"]
    x = np.array([q["x"] for q in s])
    f = np.array([[[q["anchura"], 0.0], [q["z_sup"], q["z_inf"]], [q["y"], 0.0]] for q in s])
    idx = seleccionar(x, f, TOL_PILON)
    reducido = {"secciones": [s[i] for i in idx]}
    g = gm.construir_pilon(nombre, reducido)
    # La superelipse se aproxima con cientos de puntos de control; el
    # rectángulo redondeado es exacto con muy pocos.
    xs = vsp.GetXSecSurf(g, 0)
    for i in range(vsp.GetNumXSec(xs)):
        sec = vsp.GetXSec(xs, i)
        if vsp.GetXSecShape(sec) != vsp.XS_SUPER_ELLIPSE:
            continue
        w = vsp.GetParmVal(vsp.GetXSecParm(sec, "Super_Width"))
        h = vsp.GetParmVal(vsp.GetXSecParm(sec, "Super_Height"))
        vsp.ChangeXSecShape(xs, i, vsp.XS_ROUNDED_RECTANGLE)
        sec = vsp.GetXSec(xs, i)
        gm._parm_xsec(sec, "RoundedRect_Width", w)
        gm._parm_xsec(sec, "RoundedRect_Height", h)
        gm._parm_xsec(sec, "RoundRectXSec_Radius", RADIO_PILON * min(w, h))
    vsp.Update()
    return g, len(idx)


def perfil_gondola_cerrada(g: dict) -> np.ndarray:
    """Radio frente a x del cuerpo cerrado que sustituye a una góndola.

    Devuelve un array (N, 2) con (x, r); los extremos tienen r = 0.
    """
    x = np.asarray(g["x"], dtype=float)
    r_ext = np.asarray(g["r_ext"], dtype=float)
    x_punta = float(g["cuerpo_x"][-1])
    # Casquete de la toma: cuarto de elipse hasta el máximo del labio exterior
    k_m = int(np.argmax(r_ext[: len(r_ext) // 2]))
    x_m, r_m = x[k_m], r_ext[k_m]
    x0 = g["x_labio"] - LONGITUD_CASQUETE
    a = x_m - x0
    tita = np.radians([25.0, 50.0, 72.0])
    nariz = np.c_[x_m - a * np.cos(tita), r_m * np.sin(tita)]
    # Capó: radio exterior, muestreado cada cuatro puntos desde el máximo
    capo = np.c_[x, r_ext][k_m::4]
    if capo[-1, 0] != x[-1]:
        capo = np.r_[capo, [[x[-1], r_ext[-1]]]]
    # Cola: cuarto de elipse desde la salida del capó hasta la punta del núcleo
    x_e, r_e = x[-1], r_ext[-1]
    b = x_punta - x_e
    fi = np.radians([30.0, 55.0, 75.0])
    cola = np.c_[x_e + b * np.sin(fi), r_e * np.cos(fi)]
    return np.r_[[[x0, 0.0]], nariz, capo, cola, [[x_punta, 0.0]]]


def construir_gondola(nombre: str, g: dict) -> str:
    perfil = perfil_gondola_cerrada(g)
    secc = [{"x": float(xi - perfil[0, 0]),
             "forma": "punto" if ri <= 0 else "circulo", "d": 2 * float(ri)}
            for xi, ri in perfil]
    return gm.fuselaje(nombre, secc, (perfil[0, 0], g["eje_y"], g["eje_z"]), simetria=True)


def construir(geo: dict) -> dict[str, str]:
    """Modelo simplificado completo; devuelve un resumen por componente."""
    geo = copy.deepcopy(geo)
    resumen = {}
    vsp.VSPRenew()
    vsp.SetVSP3FileName(str(SALIDA_VSP3))

    n0 = len(geo["fuselaje"]["secciones"])
    geo["fuselaje"]["secciones"], e = simplificar_cuerpo(geo["fuselaje"]["secciones"], TOL_SECCION)
    gm.construir_fuselaje(geo)
    resumen["Fuselaje"] = f"{n0} -> {len(geo['fuselaje']['secciones'])} secciones, remuestreo {e * 100:.1f} cm"

    c = geo["carenado_ala_fuselaje"]
    n0 = len(c["secciones"])
    c["secciones"], e = simplificar_cuerpo(c["secciones"], TOL_SECCION)
    gm.construir_carenado_ventral(geo)
    resumen["Carenado_ala_fuselaje"] = f"{n0} -> {len(c['secciones'])} secciones, remuestreo {e * 100:.1f} cm"

    _, n = construir_ala(geo)
    resumen["Ala"] = f"{len(geo['ala']['secciones'])} -> {n} estaciones, perfiles de {2 * N_PERFIL - 1} puntos"
    gm.construir_estabilizador(geo)
    gm.construir_deriva(geo)
    for k, g in geo["gondolas"].items():
        construir_gondola(f"Gondola_{k}", g)
        _, n = construir_pilon(f"Pilon_{k}", geo["pilones"][k])
        resumen[f"Pilon_{k}"] = f"{len(geo['pilones'][k]['secciones'])} -> {n} secciones"
    gm.aplicar_teselado_ligero()
    vsp.Update()
    return resumen


def exportar_step(ruta: Path) -> None:
    """Intersección de superficies de OpenVSP con salida STEP B-rep."""
    analisis = "SurfaceIntersection"
    vsp.SetAnalysisInputDefaults(analisis)
    vsp.SetIntAnalysisInput(analisis, "SelectedSetIndex", [vsp.SET_ALL])
    vsp.SetIntAnalysisInput(analisis, "STEPFileFlag", [1])
    vsp.SetIntAnalysisInput(analisis, "IGESFileFlag", [0])
    vsp.SetIntAnalysisInput(analisis, "STEPRepresentation", [vsp.STEP_BREP])
    vsp.SetIntAnalysisInput(analisis, "CADLenUnit", [vsp.LEN_M])
    vsp.SetStringAnalysisInput(analisis, "STEPFileName", [str(ruta)])
    vsp.ExecAnalysis(analisis)


def main() -> None:
    geo = json.loads(GEOMETRIA.read_text(encoding="utf-8"))
    CARPETA_SALIDA.mkdir(exist_ok=True)
    resumen = construir(geo)
    vsp.WriteVSPFile(str(SALIDA_VSP3), vsp.SET_ALL)
    for nombre, texto in resumen.items():
        print(f"  {nombre:22s} {texto}")
    print("Componentes:", ", ".join(vsp.GetGeomName(g) for g in vsp.FindGeoms()))
    exportar_step(SALIDA_STEP)
    print(f"STEP escrito en {SALIDA_STEP}")


if __name__ == "__main__":
    main()
