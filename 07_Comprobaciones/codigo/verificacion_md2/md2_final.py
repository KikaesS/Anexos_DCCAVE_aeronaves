"""Comprobación de la MD-2 con la configuración final y estimación del reabastecimiento.

Repite el modelo de Breguet con potencia de misión del capítulo 8 (@eq:md2-breguet y
@eq:md2-extraccion) con la masa sin combustible de ALAS y con un factor sobre la
resistencia, y estima el combustible por contacto, la duración del contacto con la
pértiga del KC-46A, el número de cisternas y el exceso sobre la MLW al final de las 72 h.
Dibuja además el esquema del receptáculo en el morro.

Uso desde la raíz del proyecto:

    python 07_Comprobaciones/codigo/verificacion_md2/md2_final.py [--sin-figura]
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import json
import math
import sys
from pathlib import Path

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo"))

CASO = RAIZ / "03_Resultados" / "aerodinamica_13" / "casos" / "MD1_ih30_m053"
SALIDA = RAIZ / "03_Resultados" / "verificacion_md2"

# Modelo del capítulo 8 (comprobación MD-2)
C_H = 0.4              # consumo específico en la órbita, 1/h
LD = 17.95             # eficiencia máxima
EXT_T_H = 0.455        # gasto añadido por la potencia de misión, t/h
MTOW_T = 337.3
MLW_T = 236.1
INICIO_TRAMO1_T = 322.3
ORBITA_TRAMO1_H = 11.5
TRAMO_H = 12.0
ESPERA_H = 0.5
N_TRAMOS = 6
ZFW_CAP8_T = 203.1

# Reabastecimiento
GAL_L = 3.785411784
DENSIDAD_KG_L = 0.80           # combustible JP-8 o Jet A, valor medio
CAUDAL_PERTIGA_GPM = 1200      # pértiga del KC-46A (Boeing)
KC46_COMBUSTIBLE_T = 96.297    # capacidad total del KC-46A (USAF)
KC135_TRANSFERIBLE_T = 90.719  # carga máxima de transferencia del KC-135 (USAF)

# Receptáculo: joroba del morro, como en el E-4B y el VC-25A
X_RECEPTACULO_M = 3.5  # por delante del parabrisas, que en el CAD ocupa de 4.5 a 5.7 m


def masa_final(m0: float, t_h: float, f: float = 1.0, ext: float = EXT_T_H) -> float:
    """Integra dm/dt = -c f m / (L/D) - ext durante t_h horas."""
    a = C_H * f / LD
    return (m0 + ext / a) * math.exp(-a * t_h) - ext / a


def tiempo_hasta(m0: float, m1: float, f: float = 1.0, ext: float = EXT_T_H) -> float:
    """Horas de órbita para pasar de m0 a m1."""
    a = C_H * f / LD
    return math.log((m0 + ext / a) / (m1 + ext / a)) / a


def masa_reserva(zfw: float, f: float = 1.0) -> float:
    """Masa que, tras 30 min de espera, deja el avión en la masa sin combustible."""
    w = zfw + 2.0
    for _ in range(50):
        w = zfw + (w - masa_final(w, ESPERA_H, f))
    return w


def caso(zfw: float, f: float) -> dict:
    fin1 = masa_final(INICIO_TRAMO1_T, ORBITA_TRAMO1_H, f)
    fin = masa_final(MTOW_T, TRAMO_H, f)
    tras_espera1 = masa_final(fin1, ESPERA_H, f)
    tras_espera = masa_final(fin, ESPERA_H, f)
    contacto1 = MTOW_T - fin1
    contacto = MTOW_T - fin
    t_contacto = contacto * 1e3 / (CAUDAL_PERTIGA_GPM * GAL_L * DENSIDAD_KG_L)
    return {
        "zfw_t": zfw, "factor_resistencia": f,
        "margen_tramo1_t": tras_espera1 - zfw, "margen_tramos_2_6_t": tras_espera - zfw,
        "contacto_1_t": contacto1, "contactos_2_5_t": contacto,
        "combustible_72h_t": contacto1 + 4 * contacto,
        "duracion_contacto_min": t_contacto,
        "aterrizaje_t": tras_espera, "exceso_mlw_t": tras_espera - MLW_T,
        "prolongacion_orbita_h": tiempo_hasta(tras_espera, MLW_T, f),
        "autonomia_sin_reabastecer_h": tiempo_hasta(INICIO_TRAMO1_T, masa_reserva(zfw, f), f),
    }


def calcular() -> dict:
    zfw_alas = json.loads((CASO / "design_database.json").read_text(encoding="utf-8"))[
        "feasibility"]["mass_balance"]["states"][1]["mass_kg"] / 1e3
    casos = [caso(ZFW_CAP8_T, 1.0)] + [caso(zfw_alas, f) for f in (1.0, 1.05, 1.10)]
    return {"zfw_alas_t": zfw_alas, "casos": casos,
            "caudal_t_min": CAUDAL_PERTIGA_GPM * GAL_L * DENSIDAD_KG_L / 1e3}


def _planta_combustible(bx, db: dict, rotulo, x_rec: float) -> None:
    """Semiplanta con los depósitos de ALAS y los conductos desde el receptáculo."""
    import numpy as np
    from matplotlib.patches import Polygon

    from figuras.estilo import VERDE_OSCURO

    negro = "black"
    md = json.loads((CASO / "plots" / "mass_distribution.json").read_text(encoding="utf-8"))
    sp = {s["name"]: s for s in md["panels"][0]["series"]}
    tanques = {t["id"]: t for t in db["feasibility"]["mass_balance"]["tanks"]}

    def contorno(nombre: str) -> np.ndarray:
        """Contorno en ejes de dibujo: estación desde el morro y envergadura."""
        s = sp[nombre]
        return np.column_stack([s["y"], s["x"]])

    def bordes(nombre: str):
        """Bordes de ataque y de salida de una superficie en función de la envergadura."""
        c = contorno(nombre)
        c = np.vstack([c, c[:1]])
        pts = np.vstack([a + np.linspace(0, 1, 40)[:, None] * (b - a) for a, b in zip(c[:-1], c[1:])])

        def f(y: float) -> tuple[float, float]:
            sel = np.abs(pts[:, 1] - y) < 0.08
            return float(pts[sel, 0].min()), float(pts[sel, 0].max())
        return f

    for nombre in ("polygon_1", "polygon_2", "polygon_3", "polygon_6", "polygon_8"):
        bx.add_patch(Polygon(contorno(nombre), closed=True, fc="white", ec=negro,
                             lw=0.9 if nombre in ("polygon_1", "polygon_2") else 0.6, zorder=2))
    bx.plot([-1.0, 78.0], [0.0, 0.0], color=negro, lw=0.5, ls=(0, (8, 2, 1, 2)), zorder=3)

    def deposito(f, y0: float, y1: float, delante: float = 0.15, detras: float = 0.60) -> np.ndarray:
        ys = np.linspace(y0, y1, 30)
        ba = np.array([f(y) for y in ys])
        frente = ba[:, 0] + delante * (ba[:, 1] - ba[:, 0])
        trasero = ba[:, 0] + detras * (ba[:, 1] - ba[:, 0])
        return np.r_[np.column_stack([frente, ys]), np.column_stack([trasero[::-1], ys[::-1]])]

    ala, cola = bordes("polygon_2"), bordes("polygon_3")
    y_fus = 3.3
    zonas = {"center": (ala, 0.0, y_fus), "wing_inner_right": (ala, y_fus, 15.3),
             "wing_outer_right": (ala, 15.3, 31.0), "trim": (cola, 0.0, 7.0)}
    poligonos = {}
    for clave, (f, y0, y1) in zonas.items():
        poligonos[clave] = deposito(f, y0, y1)
        bx.add_patch(Polygon(poligonos[clave], closed=True, fc="#e4e4e4", ec=negro, lw=0.6, zorder=3))

    # Conductos: receptáculo, depósito central, alas y depósito de compensación
    def linea(xs, ys, flechas=()):
        bx.plot(xs, ys, color=VERDE_OSCURO, lw=1.8, solid_joinstyle="round", zorder=5)
        for i in flechas:
            xa, xb, ya, yb = xs[i], xs[i + 1], ys[i], ys[i + 1]
            xm, ym = 0.5 * (xa + xb), 0.5 * (ya + yb)
            bx.annotate("", (xm + 0.05 * (xb - xa), ym + 0.05 * (yb - ya)), (xm, ym),
                        arrowprops=dict(arrowstyle="-|>,head_length=0.6,head_width=0.3",
                                        color=VERDE_OSCURO, lw=0), zorder=6)

    y_c = 0.8
    x_cen = float(poligonos["center"][:, 0].min())
    linea([x_rec, x_rec, x_cen], [0.0, y_c, y_c], flechas=(1,))
    medio = [ala(y)[0] + 0.375 * (ala(y)[1] - ala(y)[0]) for y in (y_fus, 23.0)]
    linea([medio[0], medio[1]], [y_fus * 0.5, 23.0], flechas=(0,))
    x_tr = float(poligonos["trim"][:, 0].min())
    x_tr0 = float(poligonos["center"][:, 0].max())
    linea([x_tr0, x_tr], [y_c, y_c], flechas=(0,))
    bx.plot([x_rec], [0.0], "o", color=VERDE_OSCURO, ms=4, zorder=6)

    def masa(clave: str) -> float:
        return tanques[clave]["usable_capacity_kg"] / 1e3

    def centro(clave: str) -> tuple[float, float]:
        return tuple(poligonos[clave].mean(axis=0))

    rotulo("Receptáculo", (x_rec, 0.0), (2.0, 5.0), eje=bx)
    rotulo(f"Depósito central, {masa('center'):.1f} t", centro("center"), (21.0, 9.0), eje=bx, ha="right")
    rotulo(f"Interiores, 2 × {masa('wing_inner_right'):.1f} t", centro("wing_inner_right"),
           (31.0, 18.0), eje=bx, ha="right")
    rotulo(f"Exteriores, 2 × {masa('wing_outer_right'):.1f} t", centro("wing_outer_right"),
           (39.0, 27.0), eje=bx, ha="right")
    rotulo(f"Compensación, {masa('trim'):.1f} t", centro("trim"), (62.0, 17.0), eje=bx)
    bx.set_xlim(-1.0, 78.0)
    bx.set_ylim(-0.5, 34.0)
    bx.set_aspect("equal")
    bx.axis("off")
    bx.text(-1.0, 32.5, "(b)", fontsize=9)


def figura(destino: Path) -> None:
    """Esquema lateral del morro con el receptáculo, la pértiga y el conducto al depósito central.

    El contorno es el corte por el plano de simetría del CAD del 747-8I
    (perfil_morro_cad.py), con alturas medidas desde el vientre.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle

    from figuras.estilo import ANCHO_TEXTO_IN, GRIS, VERDE_OSCURO, aplicar_estilo
    from verificacion_md2.perfil_morro_cad import leer

    aplicar_estilo()
    lado = json.loads((CASO / "plots" / "stability_side_view.json").read_text(encoding="utf-8"))
    db = json.loads((CASO / "design_database.json").read_text(encoding="utf-8"))
    centro = next(t for t in db["feasibility"]["mass_balance"]["tanks"] if t["id"] == "center")
    sl = {s["name"]: s for s in lado["panels"][0]["series"]}
    x_fin = 36.0
    negro = "black"
    dz_alas = 3.38  # paso de las alturas de ALAS (eje del fuselaje) al vientre

    d, z_sup, z_inf = leer()
    k = d <= x_fin
    d, z_sup, z_inf = d[k], z_sup[k], z_inf[k]

    def z_en(x: float) -> float:
        return float(np.interp(x, d, z_sup))

    fig, (ax, bx) = plt.subplots(2, 1, figsize=(ANCHO_TEXTO_IN, 5.4), layout="constrained",
                                 height_ratios=(1.0, 1.35))
    ax.plot(np.r_[d[::-1], d], np.r_[z_sup[::-1], z_inf], color=negro, lw=1.0, zorder=4)
    ax.plot([x_fin, x_fin], [z_inf[-1], z_sup[-1]], color=negro, lw=0.6,
            ls=(0, (6, 2, 1, 2)), zorder=4)

    # Suelos de las cubiertas principal y superior
    z_ps, z_ss = -0.9 + dz_alas, 1.75 + dz_alas
    ax.plot([2.0, x_fin], [z_ps, z_ps], color=GRIS, lw=0.5, zorder=2)
    ax.plot([5.5, 23.1], [z_ss, z_ss], color=GRIS, lw=0.5, zorder=2)

    # Puertas y ventanillas
    puertas = [x for x in (9.5, 22.9, 34.7) if x < x_fin - 1]
    for xp in puertas:
        ax.add_patch(FancyBboxPatch((xp - 0.53, z_ps + 0.1), 1.07, 1.85,
                                    boxstyle="round,pad=0,rounding_size=0.2",
                                    fc="none", ec=negro, lw=0.6, zorder=3))
    for x in np.arange(11.0, x_fin - 0.5, 0.508):
        if all(abs(x - xp) > 0.9 for xp in puertas):
            ax.add_patch(FancyBboxPatch((x - 0.11, z_ps + 1.05), 0.22, 0.36,
                                        boxstyle="round,pad=0,rounding_size=0.08",
                                        fc="none", ec=negro, lw=0.4, zorder=3))
    for x in np.arange(9.3, 22.5, 0.508):
        ax.add_patch(FancyBboxPatch((x - 0.11, z_ss + 0.75), 0.22, 0.34,
                                    boxstyle="round,pad=0,rounding_size=0.08",
                                    fc="none", ec=negro, lw=0.4, zorder=3))

    # Parabrisas de la cabina de vuelo (zona acristalada del CAD, 4.5 a 5.7 m)
    xv = np.linspace(4.55, 5.7, 12)
    zv = np.array([z_en(x) for x in xv]) - 0.08
    ax.add_patch(Polygon(np.r_[np.column_stack([xv, zv]), [(5.75, zv[-1] - 0.42), (4.75, zv[0] - 0.42)]],
                         closed=True, fc="none", ec=negro, lw=0.6, zorder=3))
    for xm in (4.95, 5.35):
        zm = z_en(xm) - 0.08
        ax.plot([xm, xm + 0.05], [zm, zm - 0.42], color=negro, lw=0.5, zorder=3)

    # Radomo dorsal SATCOM (10.6 a 21.0 m)
    xr = np.linspace(10.6, 21.0, 80)
    zb = np.array([z_en(x) for x in xr])
    zr = zb + 0.55 * np.sin(np.pi * (xr - 10.6) / 10.4) ** 0.6
    ax.fill_between(xr, zb, zr, fc="white", ec="none", zorder=3)
    ax.plot(xr, zr, color=negro, lw=0.7, zorder=4)

    # Receptáculo con las puertas abiertas y deflector, por delante del parabrisas
    xrc = X_RECEPTACULO_M
    z_rec = z_en(xrc)
    ax.plot([xrc - 0.4, xrc - 0.6], [z_en(xrc - 0.4), z_rec + 0.3], color=negro, lw=0.8, zorder=5)
    ax.plot([xrc + 0.4, xrc + 0.5], [z_en(xrc + 0.4), z_rec + 0.55], color=negro, lw=0.8, zorder=5)
    # Deflector: placa articulada en su borde delantero, desplegada hacia arriba
    xd = xrc + 0.7
    zd = z_en(xd)
    ax.add_patch(Polygon([(xd, zd), (xd + 0.45, z_en(xd + 0.45)), (xd + 0.4, zd + 0.85)],
                         closed=True, fc=negro, ec=negro, lw=0.5, zorder=6))

    # Pértiga de la cisterna: tubo exterior y tramo telescópico
    ang = math.radians(30)
    ux, uz = -math.cos(ang), math.sin(ang)
    x0, z0 = xrc - 0.15, z_rec + 0.12
    for (a, b), ancho in (((0.0, 3.0), 2.0), ((3.0, 8.0), 3.4)):
        xs_, zs_ = [x0 + a * ux, x0 + b * ux], [z0 + a * uz, z0 + b * uz]
        ax.plot(xs_, zs_, color=negro, lw=ancho, solid_capstyle="butt", zorder=6)
        ax.plot(xs_, zs_, color="white", lw=ancho - 1.3, solid_capstyle="butt", zorder=6)

    # Depósito central (en el cajón del ala) y conducto bajo el suelo principal
    xc = centro["centroid_m"][0]
    ala = np.column_stack([sl["polygon_2"]["x"], np.array(sl["polygon_2"]["y"]) + dz_alas])
    ala = ala[ala[:, 0] <= x_fin]
    ax.add_patch(Polygon(ala, closed=True, fc="none", ec=negro, lw=0.6, zorder=3))
    ax.add_patch(Rectangle((xc - 3.0, 0.13), 6.0, 2.05, fc="#e4e4e4", ec=negro, lw=0.7, zorder=3))
    z_con = z_ps - 0.25
    ruta = np.array([(xrc + 0.15, z_rec - 0.15), (xrc + 1.6, z_con), (xc - 3.6, z_con),
                     (xc - 2.6, 2.18)])
    ax.plot(ruta[:, 0], ruta[:, 1], color=VERDE_OSCURO, lw=1.8, solid_joinstyle="round", zorder=5)
    # Flechas con el sentido del combustible
    for (xa, za), (xb, zb) in ((ruta[0], ruta[1]), (ruta[1], ruta[2])):
        xm, zm = 0.5 * (xa + xb), 0.5 * (za + zb)
        ax.annotate("", (xm + 0.05 * (xb - xa), zm + 0.05 * (zb - za)), (xm, zm),
                    arrowprops=dict(arrowstyle="-|>,head_length=0.6,head_width=0.3",
                                    color=VERDE_OSCURO, lw=0), zorder=6)

    # Rótulos con líneas de referencia
    def rotulo(texto, punto, pos, ha="left", eje=None):
        eje = eje or ax
        eje.annotate(texto, punto, xytext=pos, ha=ha, va="center", fontsize=8, color=negro, zorder=8,
                    arrowprops=dict(arrowstyle="-", color=negro, lw=0.4, shrinkA=2, shrinkB=0))
        eje.plot(*punto, "o", color=negro, ms=1.8, zorder=8)

    rotulo("Pértiga de\nla cisterna", (x0 + 6.5 * ux, z0 + 6.5 * uz), (-3.5, 10.6), ha="right")
    rotulo("Receptáculo UARRSI", (xrc, z_rec + 0.1), (1.8, 10.9), ha="center")
    rotulo("Radomo SATCOM", (17.0, z_en(17.0) + 0.5), (19.0, 9.8))
    rotulo("Cabina de vuelo", (5.15, z_en(5.15) - 0.35), (7.0, -0.9))
    rotulo("Conducto de combustible", (12.0, z_con), (15.5, -0.9))
    rotulo("Depósito central", (xc + 1.5, 0.7), (27.5, -0.9))

    # Cota del receptáculo desde el morro
    zc_ = -0.5
    ax.annotate("", (0.0, zc_), (xrc, zc_),
                arrowprops=dict(arrowstyle="<->", color=negro, lw=0.5, shrinkA=0, shrinkB=0))
    ax.plot([0.0, 0.0], [z_inf[0], zc_ - 0.3], color=negro, lw=0.3, ls=(0, (2, 2)))
    ax.plot([xrc] * 2, [z_rec - 0.2, zc_ - 0.3], color=negro, lw=0.3, ls=(0, (2, 2)))
    ax.text(xrc / 2, zc_ - 0.2, f"{xrc:.1f} m", ha="center", va="top", fontsize=8, color=negro)

    ax.set_xlim(-12.0, x_fin + 0.5)
    ax.set_ylim(-1.6, 12.4)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.text(-12.0, 12.0, "(a)", fontsize=9)

    # Detalle del receptáculo y del deflector
    x_a, x_b = xrc - 1.4, xrc + 2.8
    z_a = z_en(x_a) - 0.6
    z_b = z_a + (x_b - x_a) * 7.0 / 9.6
    det = ax.inset_axes([-11.8, -1.5, 9.6, 7.0], transform=ax.transData)
    xs_d = np.linspace(0.0, x_b + 0.5, 200)
    det.plot(xs_d, [z_en(x) for x in xs_d], color=negro, lw=1.2)
    xv_d = np.linspace(4.55, 5.7, 12)
    zv_d = np.array([z_en(x) for x in xv_d]) - 0.08
    det.add_patch(Polygon(np.r_[np.column_stack([xv_d, zv_d]),
                                [(5.75, zv_d[-1] - 0.42), (4.75, zv_d[0] - 0.42)]],
                          closed=True, fc="none", ec=negro, lw=0.7))
    # Alojamiento y puertas del receptáculo
    det.plot([xrc - 0.3, xrc - 0.25, xrc + 0.25, xrc + 0.3],
             [z_rec + 0.0, z_rec - 0.25, z_rec - 0.25, z_rec + 0.02], color=negro, lw=0.8)
    det.plot([xrc - 0.4, xrc - 0.6], [z_en(xrc - 0.4), z_rec + 0.3], color=negro, lw=1.0)
    det.plot([xrc + 0.4, xrc + 0.5], [z_en(xrc + 0.4), z_rec + 0.55], color=negro, lw=1.0)
    det.add_patch(Polygon([(xd, zd), (xd + 0.45, z_en(xd + 0.45)), (xd + 0.4, zd + 0.85)],
                          closed=True, fc=negro, ec=negro, lw=0.5))
    # Boquilla de la pértiga
    for (a, b), ancho in (((0.05, 2.0), 3.6),):
        det.plot([x0 + a * ux, x0 + b * ux], [z0 + a * uz, z0 + b * uz], color=negro, lw=ancho,
                 solid_capstyle="butt")
        det.plot([x0 + a * ux, x0 + b * ux], [z0 + a * uz, z0 + b * uz], color="white",
                 lw=ancho - 1.4, solid_capstyle="butt")
    for texto, punto, pos in (("Receptáculo", (xrc, z_rec - 0.2), (x_a + 0.1, z_a + 0.3)),
                              ("Deflector", (xd + 0.3, zd + 0.6), (x_a + 0.1, z_b - 0.3)),
                              ("Parabrisas", (5.2, z_en(5.2) - 0.3), (x_b - 1.5, z_a + 0.3))):
        det.annotate(texto, punto, xytext=pos, ha="left", va="center", fontsize=7.5, color=negro,
                     arrowprops=dict(arrowstyle="-", color=negro, lw=0.4, shrinkA=1, shrinkB=0))
    det.set_xlim(x_a, x_b)
    det.set_ylim(z_a, z_b)
    det.set_aspect("equal")
    det.set_xticks([])
    det.set_yticks([])
    for lado in det.spines.values():
        lado.set_linewidth(0.6)
    ax.add_patch(plt.Circle((xrc + 0.6, z_rec + 0.2), 1.2, fc="none", ec=negro, lw=0.5, zorder=7))
    ax.plot([xrc + 0.6 - 1.2, -2.2], [z_rec + 0.2, 4.0], color=negro, lw=0.4, zorder=7)
    ax.text(-11.8, 5.65, "Detalle", fontsize=7.5, va="bottom")

    _planta_combustible(bx, db, rotulo, X_RECEPTACULO_M)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sin-figura", action="store_true")
    a = ap.parse_args(argv)
    r = calcular()
    SALIDA.mkdir(parents=True, exist_ok=True)
    (SALIDA / "md2_final.json").write_text(json.dumps(r, indent=1, ensure_ascii=False),
                                           encoding="utf-8")
    if not a.sin_figura:
        figura(RAIZ / "01_Memoria" / "figuras" / "16_verificacion_md2" / "reabastecimiento.svg")
    print(f"ZFW de ALAS: {r['zfw_alas_t']:.2f} t; caudal {r['caudal_t_min']:.2f} t/min")
    for c in r["casos"]:
        print({k: round(v, 2) for k, v in c.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
