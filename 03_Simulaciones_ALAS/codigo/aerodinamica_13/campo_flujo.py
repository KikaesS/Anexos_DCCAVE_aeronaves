"""Contornos y líneas de flujo del capítulo 13.

    python -m aerodinamica_13.campo_flujo perfiles ala avion cfd

- perfiles: campo de Mach y de Cp de MSES en el Cl objetivo; los bloques de MSES siguen
  las líneas de corriente.
- ala: Cp del ala por franjas con MSES, Cp = Cp_n cos²Λ.
- avion: Cp por franjas en el ala y líneas de corriente con las velocidades de VSPAERO.
- cfd: Cp del 747-8I en OpenFOAM.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import TwoSlopeNorm
from scipy.interpolate import RegularGridInterpolator as RGI
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
sys.path.insert(0, str(_RP("02_Codigo")))

from estilo import ANCHO_TEXTO_IN, GRIS_OSCURO, aplicar_estilo, ruta_salida  # noqa: E402

from aerodinamica_13 import mses_directo as M  # noqa: E402
from aerodinamica_13 import polar_ala as PA  # noqa: E402
from aerodinamica_13.lectura import RAIZ  # noqa: E402

CAP = "13_aerodinamica"
DATOS = RAIZ / "03_Simulaciones_ALAS/resultados/aerodinamica_13/campo_flujo"
VSP = RAIZ / "Herramientas_externas/OpenVSP-3.55.0"
CFD = (
    RAIZ / "06_OpenFOAM/aircraft_cfd_drag_simple"
    / "results/crucero_media_a2/fields/pared_avion_completo.vtp"
)
SECCIONES = (("root", "Raíz", 0.60), ("kink", "Quiebro", 0.79), ("tip", "Punta", 0.75))
MACH_N, GAMMA = 0.6606, 1.4
CL_CRUCERO = 0.424
X_CORTE = 110.0  # plano transversal de la estela (m)
ALFA_VSPAERO = 1.894737  # CL = 0.424 en VSPAERO
COLUMNAS = ("x", "y", "rho", "p", "u", "v", "q", "M", "Cp")


def leer_campo(texto: str) -> dict[str, np.ndarray]:
    """Matrices (línea de corriente, punto) del volcado de campo de mplot."""
    bloques = [b for b in re.split(r"\n\s*\n", texto) if b.strip()]
    bloques = [
        np.array([[float(c) for c in fila.split()] for fila in b.strip().splitlines()
                  if not fila.lstrip().startswith("#")])
        for b in bloques
    ]
    a = np.array([b for b in bloques if b.size])
    return {k: a[:, :, i] for i, k in enumerate(COLUMNAS)}


def cp_critico(mach: float) -> float:
    """Cp sónico isentrópico."""
    f = (1 + 0.5 * (GAMMA - 1) * mach**2) / (0.5 * (GAMMA + 1))
    return 2 / (GAMMA * mach**2) * (f ** (GAMMA / (GAMMA - 1)) - 1)


def resolver(perfil: str, mach: float, re_: float, alfa: float) -> tuple[dict, tuple] | None:
    """Campo y Cp de superficie de un punto convergido; None si no converge."""
    xy = M.leer_catalogo()[perfil][1]
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        M._preparar(d, perfil, xy)
        if not M._arranque(d, mach, alfa, re_, 9.0):
            return None
        M._ejecutar("mplot.exe", "11\ncampo.txt\n0\n0\n", d, 30)
        M._ejecutar("mplot.exe", "12\nbl.txt\n0\n0\n", d, 30)
        return (
            leer_campo((d / "campo.txt").read_text(errors="replace")),
            M.leer_cp((d / "bl.txt").read_text(errors="replace")),
        )


def condiciones(seccion: str, cl: float) -> tuple[float, float]:
    """Ángulo de la polar de la campaña y Reynolds para un Cl normal."""
    for f in json.loads(PA.CAMPANA.read_text(encoding="utf-8"))["results"]:
        if f["profile"] == "rae2822" and f["section"] == seccion:
            p = sorted((q for q in f["polar"]["points"] if q.get("converged")),
                       key=lambda q: q["alpha_deg"])
            p = p[: int(np.argmax([q["cl"] for q in p])) + 1]
            alfa = np.interp(cl, [q["cl"] for q in p], [q["alpha_deg"] for q in p])
            return round(float(alfa), 3), float(f["condition"]["reynolds"])
    raise KeyError(seccion)


def _campo(eje, c: dict, clave: str, niveles, cmap, norm=None):
    """Contorno de los bloques por encima y por debajo del perfil."""
    n = len(c["x"])
    corte = int(np.argmax(np.hypot(np.diff(c["x"], axis=0), np.diff(c["y"], axis=0))
                          [:, c["x"].shape[1] // 2 - 20: c["x"].shape[1] // 2 + 20].max(axis=1)
                          * (np.abs(np.arange(n - 1) - n / 2) < n / 4))) + 1
    cs = None
    for tramo in (slice(0, corte), slice(corte, n)):
        cs = eje.contourf(c["x"][tramo], c["y"][tramo], c[clave][tramo], niveles, cmap=cmap,
                          norm=norm, extend="both")
        if clave == "M":
            eje.contour(c["x"][tramo], c["y"][tramo], c["M"][tramo], [1.0], colors="black",
                        linewidths=1.0)
    return cs, corte


def lineas_corriente(c: dict, corte: int, salto: float = 0.06) -> list[int]:
    """Bloques separados `salto` en y aguas arriba, a cada lado del perfil."""
    y0 = c["y"][:, 0]
    elegidas: list[int] = []
    for orden in (range(corte - 1, -1, -1), range(corte, len(y0))):
        ultimo = None
        for i in orden:
            if ultimo is None or abs(y0[i] - y0[ultimo]) >= salto:
                elegidas.append(i)
                ultimo = i
    return elegidas


def figura_perfiles() -> None:
    perfil = M.leer_catalogo()["rae2822"][1]
    fig, ejes = plt.subplots(3, 2, figsize=(ANCHO_TEXTO_IN, 6.6), layout="constrained",
                             sharex=True, sharey=True)
    nm, nc = np.arange(0.2, 1.4001, 0.05), np.arange(-1.4, 1.0001, 0.1)
    norma = TwoSlopeNorm(0, -1.4, 1.0)
    resumen = {}
    for fila, (s, nombre, cl) in zip(ejes, SECCIONES):
        alfa, re_ = condiciones(s, cl)
        r = resolver("rae2822", MACH_N, re_, alfa)
        if r is None:
            raise RuntimeError(f"MSES no converge en {s}")
        c, (_, cps) = r
        a, b = fila
        cm, corte = _campo(a, c, "M", nm, "turbo")
        cc, _ = _campo(b, c, "Cp", nc, "RdBu_r", norma)
        for i in lineas_corriente(c, corte):
            b.plot(c["x"][i], c["y"][i], color=GRIS_OSCURO, lw=0.45)
        for e in fila:
            e.fill(*perfil.T, color="white", ec="black", lw=0.6, zorder=5)
            e.set(xlim=(-0.3, 1.35), ylim=(-0.42, 0.6), aspect="equal")
            e.set_rasterization_zorder(2)
            for col in e.collections:
                col.set_zorder(1)
        mmax = float(np.nanmax(np.where(np.abs(c["y"]) < 0.5, c["M"], np.nan)))
        zona = (c["M"] > 1) & (c["x"] > 0) & (c["x"] < 1) & (c["y"] > 0)
        resumen[s] = {"alfa_deg": alfa, "reynolds": re_, "mach_max": mmax,
                      "cp_min": float(min(v.min() for v in cps)),
                      "supersonico_x": [float(c["x"][zona].min()), float(c["x"][zona].max())]
                      if zona.any() else None,
                      "supersonico_y_max": float(c["y"][zona].max()) if zona.any() else None}
        a.set_ylabel("$y/c$")
    for j, (s, nombre, cl) in enumerate(SECCIONES):
        ejes[j, 0].set_title(f"({'ace'[j]}) {nombre}, $C_l$ = {cl:.2f}: Mach", loc="left", fontsize=9)
        ejes[j, 1].set_title(f"({'bdf'[j]}) {nombre}: $C_p$ y líneas de corriente", loc="left", fontsize=9)
    for e in ejes[-1]:
        e.set_xlabel("$x/c$")
    fig.colorbar(cm, ax=ejes[:, 0], orientation="horizontal", shrink=0.9, aspect=30,
                 ticks=np.arange(0.2, 1.41, 0.2), label="Número de Mach local")
    fig.colorbar(cc, ax=ejes[:, 1], orientation="horizontal", shrink=0.9, aspect=30,
                 ticks=[-1.4, -0.8, -0.4, 0, 0.5, 1.0], label="Coeficiente de presión, $C_p$")
    _guardar(fig, "flujo_perfiles")
    _volcar("perfiles.json", {"mach_normal": MACH_N, "cp_critico": cp_critico(MACH_N), **resumen})


def _guardar(fig: plt.Figure, n: str) -> None:
    fig.savefig(ruta_salida(CAP, f"{n}.svg"), dpi=400)
    plt.close(fig)


def _volcar(nombre: str, datos: dict) -> None:
    DATOS.mkdir(parents=True, exist_ok=True)
    (DATOS / nombre).write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")


# Ala por franjas -----------------------------------------------------------------------


def planta_avl() -> np.ndarray:
    """Filas (x del borde de ataque, y, z, cuerda) del ala en el archivo de AVL."""
    t = PA.solo_ala((PA.CASO / "avl/optimized_aircraft.avl").read_text(encoding="utf-8")).splitlines()
    filas = []
    for i, linea in enumerate(t):
        if linea.strip() == "SECTION":
            j = i + 1
            while t[j].lstrip().startswith(("#", "!")):
                j += 1
            filas.append([float(v) for v in t[j].split()[:4]])
    f = np.array(filas)
    return f[np.argsort(f[:, 1])]


def cp_franjas(n: int = 22) -> dict[str, np.ndarray]:
    """Cp de extradós e intradós en (franja, x/c); se guarda para no repetir MSES."""
    ruta = DATOS / "cp_franjas.npz"
    if ruta.exists():
        return dict(np.load(ruta))
    y_al, _, cl1 = PA.planta()
    b2 = float(planta_avl()[-1, 1])
    y = b2 * (0.06 + 0.91 * np.linspace(0, 1, n))
    cln = CL_CRUCERO * np.interp(y, y_al, cl1) / math.cos(PA.FLECHA) ** 2
    alfas = {s: condiciones(s, 0.5)[1] for s, *_ in SECCIONES}
    g = PA.base_datos(PA.CASO)["geometry"]
    ys = [0.0, g["break_span_m"], b2]
    x = 0.5 * (1 - np.cos(np.linspace(0, np.pi, 121)))

    def una(i: int):
        ang = [condiciones(s, cln[i])[0] for s, *_ in SECCIONES]
        re_ = float(np.interp(y[i], ys, [alfas["root"], alfas["kink"], alfas["tip"]]))
        a0 = float(np.interp(y[i], ys, ang))
        for da in (0.0, 0.05, -0.05, 0.1):
            r = resolver("rae2822", MACH_N, re_, round(a0 + da, 3))
            if r is not None:
                break
        else:
            return None
        lados = []
        for xs, cp in zip(*r[1]):
            o = np.argsort(xs)
            lados.append(np.interp(x, xs[o], cp[o]))
        lados.sort(key=lambda c: np.trapezoid(c, x))
        return lados

    with ThreadPoolExecutor(8) as p:
        res = list(p.map(una, range(n)))
    ok = np.array([r is not None for r in res])
    k = math.cos(PA.FLECHA) ** 2
    out = {"y": y[ok], "x": x, "cln": cln[ok],
           "ext": k * np.array([r[0] for r in res if r]), "int": k * np.array([r[1] for r in res if r])}
    DATOS.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(ruta, **out)
    print("franjas convergidas:", int(ok.sum()), "de", n)
    return out


def figura_ala() -> None:
    f, pl = cp_franjas(), planta_avl()
    fig, ejes = plt.subplots(1, 2, figsize=(ANCHO_TEXTO_IN, 3.7), layout="constrained", sharey=True)
    yy = np.linspace(f["y"][0], f["y"][-1], 160)
    xba, cu = np.interp(yy, pl[:, 1], pl[:, 0]), np.interp(yy, pl[:, 1], pl[:, 3])
    niv = np.arange(-0.9, 0.6001, 0.05)
    norma = TwoSlopeNorm(0, -0.9, 0.6)
    cs = None
    for e, k, letra in zip(ejes, ("ext", "int"), ("(a) Extradós", "(b) Intradós")):
        C = np.array([np.interp(yy, f["y"], col) for col in f[k].T]).T
        X, Y = xba[:, None] + cu[:, None] * f["x"][None, :], np.broadcast_to(yy[:, None], C.shape)
        cs = e.contourf(Y, X, C, niv, cmap="RdBu_r", norm=norma, extend="both")
        e.contour(Y, X, C, niv[::2], colors=GRIS_OSCURO, linewidths=0.35)
        ba, bs = pl[:, 0], pl[:, 0] + pl[:, 3]
        e.plot(np.r_[pl[:, 1], pl[::-1, 1]], np.r_[ba, bs[::-1]], color="black", lw=0.8)
        e.set(xlabel="$y$ (m)", aspect="equal")
        e.set_title(letra, loc="left", fontsize=9)
        e.spines[["top", "right"]].set_visible(False)
    ejes[0].invert_yaxis()
    ejes[0].set_ylabel("$x$ (m)")
    fig.colorbar(cs, ax=ejes, orientation="horizontal", shrink=0.6, aspect=35,
                 ticks=[-0.9, -0.6, -0.3, 0, 0.3, 0.6], label="Coeficiente de presión, $C_p$")
    _guardar(fig, "isobaras_ala")


# Avión ---------------------------------------------------------------------------------

GUION = """void main()
{
    ReadVSPFile( "a.vsp3" );
    Update();
    array<string> @g = FindGeoms();
    for( uint i = 0; i < g.size(); i++ )
    {
        string n = GetGeomName(g[i]);
        bool util = ( n == "Fuselage" || n == "Nacelle R" || n == "Nacelle L" || n == "Main Wing"
            || n == "Horizontal Stabilizer" || n == "Vertical Stabilizer" );
        SetSetFlag( g[i], 5, util );
        if ( n == "Fuselage" || n == "Nacelle R" || n == "Nacelle L" )
            SetParmVal( g[i], "Tess_W", "Shape", 65 );
        SetParmVal( g[i], "Tess_U", "Shape", 40 );
    }
    Update();
    array<string> @e = ExportFileWrapper();
}
"""


def superficie():
    """Malla del avión sin tren (STL de OpenVSP), guardada en DATOS."""
    import pyvista as pv

    ruta = DATOS / "avion.stl"
    if not ruta.exists():
        DATOS.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            shutil.copy(PA.CASO / "openvsp/optimized_aircraft.vsp3", d / "a.vsp3")
            (d / "g.vspscript").write_text(GUION.replace(
                "array<string> @e = ExportFileWrapper();",
                'ExportFile( "a.stl", 5, EXPORT_STL );'))
            subprocess.run([str(VSP / "vspscript.exe"), "-script", "g.vspscript"], cwd=d,
                           capture_output=True, timeout=300)
            shutil.copy(d / "a.stl", ruta)
    return pv.read(ruta)


def velocidades() -> dict[str, np.ndarray]:
    """Velocidad de VSPAERO en una malla 3D, con simetría en y."""
    ruta = DATOS / "velocidades.npz"
    if ruta.exists():
        return dict(np.load(ruta))
    x, y, z = np.arange(14, 140.1, 1.5), np.arange(0, 46.1, 0.75), np.arange(-9, 12.1, 0.75)
    P = np.stack(np.meshgrid(x, y, z, indexing="ij"), -1).reshape(-1, 3)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        o = PA.CASO / "openvsp"
        for ext in ("vspgeom", "csf", "vkey", "vspaero"):
            shutil.copy(o / f"optimized_aircraft.{ext}", d / f"a.{ext}")
        t = (d / "a.vspaero").read_text()
        t = re.sub(r"^AoA = .*$", f"AoA = {ALFA_VSPAERO}", t, flags=re.M)
        t = re.sub(r"NumberOfQuadTrees = 1\n1 2 0\n?", "NumberOfQuadTrees = 0\n", t)
        puntos = "".join(f"{i + 1} {a:.3f} {b:.3f} {c:.3f}\n" for i, (a, b, c) in enumerate(P))
        t = t.replace("NumberofSurveyPoints = 0\n", f"NumberofSurveyPoints = {len(P)}\n{puntos}")
        (d / "a.vspaero").write_text(t)
        subprocess.run([str(VSP / "vspaero.exe"), "-omp", "14", "a"], cwd=d, capture_output=True,
                       timeout=900)
        s = np.array([[float(v) for v in f.split()] for f in (d / "a.svy").read_text().splitlines()[2:]
                      if len(f.split()) == 6])
    assert len(s) == len(P) and np.allclose(s[:, :3], P, atol=1e-2)
    U = s[:, 3:].reshape(len(x), len(y), len(z), 3)
    esp = U[:, :0:-1].copy()
    esp[..., 1] *= -1
    out = {"x": x, "y": np.r_[-y[:0:-1], y], "z": z, "U": np.concatenate([esp, U], axis=1)}
    DATOS.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(ruta, **out)
    return out


def cp_ala_3d(malla) -> np.ndarray:
    """Cp por franjas en los puntos del ala; nan en el resto."""
    f, pl = cp_franjas(), planta_avl()
    p = np.asarray(malla.points)
    y = np.abs(p[:, 1])
    xba, cu = np.interp(y, pl[:, 1], pl[:, 0]), np.interp(y, pl[:, 1], pl[:, 3])
    zba = np.interp(y, pl[:, 1], pl[:, 2])
    xc = (p[:, 0] - xba) / cu
    ala = (y > 3.1) & (xc > -0.02) & (xc < 1.02) & (np.abs(p[:, 2] - zba) < 0.12 * cu + 0.25)
    nz = np.asarray(malla.point_normals)[:, 2]
    cp = np.full(len(p), np.nan)
    pts = np.c_[np.clip(y, f["y"][0], f["y"][-1]), np.clip(xc, 0, 1)]
    for k, m in (("ext", nz >= 0), ("int", nz < 0)):
        s = ala & m
        cp[s] = RGI((f["y"], f["x"]), f[k])(pts[s])
    return cp


def figura_avion() -> None:
    import pyvista as pv

    pv.OFF_SCREEN = True
    v = velocidades()
    m = v["x"] <= X_CORTE + 0.1
    v = {**v, "x": v["x"][m], "U": v["U"][m]}
    # La lámina de torbellinos es discreta: se suaviza con una gaussiana de 1.1 m.
    v["U"] = gaussian_filter(v["U"], sigma=(0, 1.5, 1.5, 0))
    g = pv.RectilinearGrid(v["x"], v["y"], v["z"])
    V0 = 252.0551
    for nombre, datos in (("U", v["U"]), ("w", (v["U"][..., 2] / V0
                                                - math.sin(math.radians(ALFA_VSPAERO))) * 100)):
        g[nombre] = datos.reshape(-1, 3, order="F") if datos.ndim == 4 else datos.ravel(order="F")
    pl = planta_avl()
    y = np.r_[np.linspace(4.5, 29, 22), np.linspace(29.6, 32.4, 9)]
    xs = np.interp(y, pl[:, 1], pl[:, 0] + pl[:, 3]) + 0.6
    zs = np.interp(y, pl[:, 1], pl[:, 2])
    sem = np.r_[np.c_[xs, y, zs], np.c_[xs, -y, zs]]
    lin = g.streamlines_from_source(pv.PolyData(sem), vectors="U", integration_direction="forward",
                                    max_length=95.0, initial_step_length=0.3)
    avion = superficie().clean(tolerance=1e-6).compute_normals(
        split_vertices=True, feature_angle=40, auto_orient_normals=True, consistent_normals=True)
    cp = cp_ala_3d(avion)
    ala = np.isfinite(cp)
    avion["Cp"] = np.where(ala, cp, 0)
    celdas = ala[avion.faces.reshape(-1, 4)[:, 1:]].all(axis=1)
    p = pv.Plotter(off_screen=True, window_size=(2600, 1500))
    p.set_background("white")
    p.add_mesh(avion.extract_cells(~celdas), color="#e4e6e8", smooth_shading=False, specular=0.15)
    p.add_mesh(avion.extract_cells(celdas), scalars="Cp", cmap="RdBu_r", clim=(-0.9, 0.9),
               show_scalar_bar=False)
    p.add_mesh(lin.tube(radius=0.1), scalars="w", cmap="coolwarm", clim=(-6, 6),
               show_scalar_bar=False)
    corte = g.slice(normal="x", origin=(float(v["x"][-1]) - 0.01, 0, 0))
    p.add_mesh(corte, scalars="w", cmap="coolwarm", clim=(-6, 6), opacity=0.85, lighting=False,
               show_scalar_bar=False)
    p.enable_anti_aliasing("ssaa")
    p.camera_position = [(-42, -66, 66), (56, 0, -1), (0, 0, 1)]
    p.camera.zoom(1.05)
    img = p.screenshot(return_img=True)
    p.close()
    _lamina(img, "flujo_avion", [("RdBu_r", -0.9, 0.9, "Coeficiente de presión del ala, $C_p$"),
                                 ("coolwarm", -6, 6, "Velocidad vertical inducida, $w/V_∞$ (%)")])
    iz = len(v["x"]) - 1
    w = np.asarray(g["w"]).reshape(g.dimensions, order="F")[iz]
    _volcar("avion.json", {"alfa_vspaero_deg": ALFA_VSPAERO, "CL": CL_CRUCERO, "x_corte_m": float(v["x"][iz]),
                           "w_min_pct": float(w.min()), "w_max_pct": float(w.max()),
                           "puntos_ala": int(ala.sum())})


def _recortar(img: np.ndarray, margen: int = 12) -> np.ndarray:
    m = (img[..., :3] < 250).any(axis=2)
    f, c = np.where(m.any(axis=1))[0], np.where(m.any(axis=0))[0]
    return img[max(f[0] - margen, 0): f[-1] + margen, max(c[0] - margen, 0): c[-1] + margen]


def _lamina(img: np.ndarray, nombre: str, barras: list[tuple[str, float, float, str]]) -> None:
    img = _recortar(img)
    an = ANCHO_TEXTO_IN
    al = an * img.shape[0] / img.shape[1]
    fig = plt.figure(figsize=(an, al + 0.62))
    e = fig.add_axes([0, 0.62 / (al + 0.62), 1, al / (al + 0.62)])
    e.imshow(img, interpolation="lanczos")
    e.axis("off")
    n = len(barras)
    for i, (cmap, a, b, et) in enumerate(barras):
        eje = fig.add_axes([(i + 0.1) / n, 0.42 / (al + 0.62), 0.8 / n, 0.1 / (al + 0.62)])
        fig.colorbar(plt.cm.ScalarMappable(plt.Normalize(a, b), cmap), cax=eje,
                     orientation="horizontal", label=et)
    _guardar(fig, nombre)


def figura_cfd() -> None:
    import pyvista as pv

    pv.OFF_SCREEN = True
    m = pv.read(CFD)
    q = m.cell_data_to_point_data()
    imgs = []
    for pos in ([(-32, -58, 60), (38, 0, 5), (0, 0, 1)], [(-32, -58, -48), (38, 0, 5), (0, 0, 1)]):
        p = pv.Plotter(off_screen=True, window_size=(2400, 1800))
        p.set_background("white")
        p.add_mesh(q, scalars="Cp", cmap="RdBu_r", clim=(-1, 1), smooth_shading=True,
                   show_scalar_bar=False)
        p.enable_anti_aliasing("ssaa")
        p.camera_position = pos
        p.camera.zoom(0.95)
        imgs.append(_recortar(p.screenshot(return_img=True))[..., :3])
        p.close()
    alto = max(i.shape[0] for i in imgs)
    marcos = []
    for i in imgs:
        d = (alto - i.shape[0]) // 2
        marcos.append(np.pad(i, ((d, alto - i.shape[0] - d), (25, 25), (0, 0)), constant_values=255))
    _lamina(np.concatenate(marcos, axis=1), "cfd_747_cp",
            [("RdBu_r", -1, 1, "Coeficiente de presión, $C_p$")])


TAREAS = {"perfiles": figura_perfiles, "ala": figura_ala, "avion": figura_avion, "cfd": figura_cfd}

if __name__ == "__main__":
    aplicar_estilo()
    for nombre in sys.argv[1:] or TAREAS:
        TAREAS[nombre]()
