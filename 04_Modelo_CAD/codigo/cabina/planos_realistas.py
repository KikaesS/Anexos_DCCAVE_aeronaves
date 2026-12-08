"""Plantas realistas de las cubiertas, al estilo de los mapas de asientos de las aerolíneas.

Compone las vistas de render_planos_realistas.py (modelo completo, EEVEE) en una figura
de página de la memoria: proa arriba, las tres cubiertas a la misma escala y alineadas en
estación, salidas marcadas con flechas verdes y llaves de zona a estribor. Las franjas de
transición entre zonas (frente a las puertas y rellanos) se marcan con llave discontinua
y se describen en el texto, no en el plano.

La versión vectorial anterior se conserva en lamina_propuesta.py.

Uso:
    python 04_Modelo_CAD/codigo/cabina/planos_realistas.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
from functools import lru_cache
import re
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.collections  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle, FancyArrow, Rectangle  # noqa: E402

import distribucion as d  # noqa: E402
import lamina_propuesta as lp  # noqa: E402

RAIZ = _RP("")
REALISTA = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "realista"
META = REALISTA / "vistas_realistas.json"

CUBIERTAS = ("superior", "principal", "inferior")
TITULO = {"superior": "Cubierta superior", "principal": "Cubierta principal",
          "inferior": "Cubierta inferior"}
S_VISTA = (-1.0, 71.0)            # m; encuadre longitudinal común (estación del modelo)
U_VISTA = 4.9                     # m; semianchura mostrada (fuselaje y arranque del ala)
R_CORTE = 3.30                    # m; semianchura dentro de la que se muestra el corte
U_SALIDA = 3.95                   # m; centro de las flechas de salida
R_SALIDA = 0.48                   # m; radio del círculo de salida
VERDE_SALIDA = "#2e9e3e"
GRIS_TRANSICION = "#8c8c8c"
UMBRAL_HUECO = 0.15               # m; huecos menores entre zonas no se marcan
SEP_COL = 4.2                     # m; separación entre columnas (en metros de dibujo)


@dataclass(frozen=True)
class Tramo:
    """Llave de zona en planta (estaciones del modelo)."""
    s0: float
    s1: float
    numero: int | None              # None: franja de transición
    color: str


# Clave de suelos: cada tipo de zona tiene en el CAD un suelo del color de la clave con
# un motivo tono sobre tono (04_Modelo_CAD/codigo/cad/suelos_zonas.py)
LEYENDA_SUELOS = (
    (d.Area.EJECUTIVA, "Suite y despacho presidenciales"),
    (d.Area.CONFERENCIAS, "Sala de conferencias"),
    (d.Area.ESTADO_MAYOR, "Estado mayor"),
    (d.Area.MEDICA, "Unidad médica"),
    (d.Area.SEGURIDAD, "Seguridad"),
    (d.Area.DESCANSO, "Descanso de relevo y de la tripulación de vuelo"),
    (d.Area.PRENSA, "Prensa y acompañantes"),
    (d.Area.VUELO, "Cabina de vuelo"),
    (d.Area.COMUNICACIONES, "Centro de comunicaciones"),
    (d.Area.SERVICIO, "Escaleras, cocinas y aseos"),
    (d.Area.EQUIPOS, "Bodega de equipos C3"),
    (d.Area.CARGA, "Bodega de equipaje y suministros para 72 h"),
    ((d.Area.SERVICIO, "inferior"), "Escalera delantera y granel de la bodega"),
)


# Puntos libres de muebles donde se mide el color del suelo de cada tipo de zona en el render
# (cubierta, estación del documento en m, coordenada transversal en m). La iluminación aclara
# los tonos de la clave; la leyenda usa el color que se ve en la figura.
BASE_AKE_M = 1.562    # anchura de la base del AKE (LD-3), igual que en el informe del CAD

MUESTRAS_SUELO = {
    d.Area.EJECUTIVA: ("principal", 6.5, 0.0),
    d.Area.CONFERENCIAS: ("principal", 20.3, 1.5),
    d.Area.ESTADO_MAYOR: ("principal", 30.5, 1.5),
    d.Area.MEDICA: ("principal", 36.5, 0.0),
    d.Area.SEGURIDAD: ("principal", 43.0, 0.0),
    d.Area.DESCANSO: ("principal", 51.4, 0.0),
    d.Area.PRENSA: ("principal", 57.0, 0.0),
    d.Area.SERVICIO: ("principal", 64.0, 0.0),
    d.Area.VUELO: ("superior", 7.6, 0.0),
    d.Area.COMUNICACIONES: ("superior", 16.0, 0.0),
    d.Area.EQUIPOS: ("inferior", 18.0, 0.0),
    # Cubierta inferior: el servicio tiene un gris más oscuro que en las otras cubiertas.
    # Los contenedores AKE se dibujan en trazo y dejan ver el suelo de la bodega trasera
    (d.Area.SERVICIO, "inferior"): ("inferior", 12.0, 1.2),
    d.Area.CARGA: ("inferior", 44.0, 1.0),
}


@lru_cache(maxsize=None)
def _planta(cub: str):
    return componer(cub, meta()[f"planta_{cub}"])


def color_en_planta(cub: str, s_mod: float, u: float, ds: float = 0.3,
                    du: float = 0.15) -> tuple[float, float, float]:
    """Mediana del color del render en un rectángulo de la planta (estación del modelo)."""
    img, (ui, ud, sf, si) = _planta(cub)
    filas, cols = img.shape[:2]
    f0, f1 = (int((s_mod + k - si) / (sf - si) * filas) for k in (-ds, ds))
    c0, c1 = (int((x - ui) / (ud - ui) * cols) for x in (u - du, u + du))
    return tuple(float(v) for v in np.median(img[f0:f1, c0:c1, :3].reshape(-1, 3), axis=0))


@lru_cache(maxsize=None)
def color_suelo(clave):
    """Color del suelo tal como sale en el render (el de la clave si no se ve).

    clave es un tipo de zona o un par (tipo, cubierta) cuando el suelo cambia por cubierta.
    """
    area = clave[0] if isinstance(clave, tuple) else clave
    if clave in MUESTRAS_SUELO and META.exists():
        cub, s_doc, u, *ventana = MUESTRAS_SUELO[clave]
        return color_en_planta(cub, float(lp.sb(s_doc)), u, *ventana)
    return lp.COLOR_AREA[area]


def clave_suelo(z, cub: str):
    """Clave de MUESTRAS_SUELO para una zona: por cubierta si su suelo cambia en ella."""
    return (z.area, cub) if (z.area, cub) in MUESTRAS_SUELO else z.area


@lru_cache(maxsize=1)
def color_moqueta() -> tuple[float, float, float]:
    """Color de la moqueta neutra de franjas y pasillos, medido en la planta renderizada.

    Se mide en el pasillo lateral de estribor del estado mayor, que no tiene muebles.
    """
    u_m = 0.5 * (lp.R_FACHADA + d.SEMIANCHO_CABINA_M)
    return color_en_planta("principal", float(lp.sb(29.0)), u_m, ds=1.0, du=0.1)


def sin_cortes(texto: str) -> str:
    """Impide partir una cifra de su unidad («72 h»)."""
    return re.sub(r"(\d) (?=\w)", r"\1" + lp.ESPACIO_FIJO, texto)


def meta() -> dict:
    return json.loads(META.read_text(encoding="utf-8"))


def tramo_corte(cub: str, info: dict) -> tuple[float, float]:
    """Estaciones entre las que se muestra la planta cortada (resto: avión por fuera).

    Es el tramo con suelo en el CAD: más allá, el corte solo mostraría la cara interior
    del revestimiento con la librea.
    """
    lim0, lim1 = d.LIMITES_CUBIERTA[lp.CUB[cub]]
    t0, t1 = info.get("tramo_suelo", (lp.sb(lim0), lp.sb(lim1)))
    return t0 - 0.05, t1 + 0.05


def componer(cub: str, info: dict) -> tuple[np.ndarray, list[float]]:
    """Planta cortada dentro del fuselaje y del tramo de cabina; exterior en el resto."""
    corte = plt.imread(REALISTA / info["archivo"])
    ext = plt.imread(REALISTA / info["exterior"])
    u_izq, u_der, s_fin, s_ini = info["extent"]
    filas, cols = corte.shape[:2]
    s = s_ini + (np.arange(filas) + 0.5) / filas * (s_fin - s_ini)
    u = u_izq + (np.arange(cols) + 0.5) / cols * (u_der - u_izq)
    s0, s1 = tramo_corte(cub, info)
    dentro = ((s >= s0) & (s <= s1))[:, None] & (np.abs(u) <= R_CORTE)[None, :]
    dentro &= corte[..., 3] > 0.5
    img = np.where(dentro[..., None], corte, ext)
    return img, [u_izq, u_der, s_fin, s_ini]


LINEA_CONTORNO = 0.55             # pt; contorno exterior del avión
SUAVIZADO_CONTORNO = 2.5          # px; filtro gaussiano de la máscara antes de trazar
VENTANA_SILUETA = 21              # vértices; media móvil del trazado del contorno


def opaco_dentro(img: np.ndarray, dentro: np.ndarray, fondo=(1.0, 1.0, 1.0)) -> np.ndarray:
    """Imagen opaca dentro de la silueta: ventanas y bordes semitransparentes sobre fondo.

    Sin esto, en un editor vectorial esos píxeles muestran la cuadrícula de transparencia.
    """
    if img.shape[-1] < 4:
        return img
    out = img.copy()
    a = img[..., 3:4]
    out[..., :3] = np.where(dentro[..., None], img[..., :3] * a + np.asarray(fondo) * (1 - a),
                            img[..., :3])
    out[..., 3] = np.where(dentro, 1.0, img[..., 3])
    return out


def render_con_contorno(ax, img: np.ndarray, extent) -> None:
    """Imagen del render recortada por su silueta suavizada y contorno nítido encima.

    La silueta sale de la máscara de opacidad, con los huecos interiores (ventanas, vidrios)
    rellenos, filtrada y con el trazado suavizado para quitar los escalones de píxel. La
    imagen se recorta con esa misma curva: así imagen y línea comparten borde y no asoman
    dientes de sierra a ningún lado de la línea.
    """
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as Trayecto
    from scipy import ndimage

    lleno = ndimage.binary_fill_holes(img[..., 3] > 0.5)
    img = opaco_dentro(img, lleno)
    mascara = ndimage.gaussian_filter(lleno.astype(float), SUAVIZADO_CONTORNO)
    cerradas, visibles = silueta(mascara, extent)
    imagen = ax.imshow(img, extent=extent, interpolation="lanczos", zorder=1,
                       gid="Render/imagen")
    if cerradas:
        recorte = PathPatch(Trayecto.make_compound_path(
            *[Trayecto(c, closed=True) for c in cerradas]), transform=ax.transData)
        imagen.set_clip_path(recorte)
    ax.add_collection(matplotlib.collections.LineCollection(
        visibles, colors=lp.TINTA, linewidths=LINEA_CONTORNO, zorder=3,
        capstyle="round", joinstyle="round", gid="Contorno/silueta"))


def silueta(mascara: np.ndarray, extent) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """Curvas de nivel 0.5 de la máscara, suavizadas a lo largo del trazado.

    En los bordes casi horizontales o verticales los peldaños de un píxel son muy largos y
    el filtro de la máscara no los elimina; la media móvil sobre los vértices sí. Devuelve
    las curvas cerradas (para recortar la imagen) y los tramos que no siguen el borde del
    encuadre (para dibujar la línea; donde el encuadre corta el ala no hay contorno).
    """
    from contourpy import contour_generator
    from scipy import ndimage

    izq, der, abajo, arriba = extent
    filas, cols = mascara.shape
    cerradas, visibles = [], []
    # Con un marco de ceros todas las curvas se cierran
    for c in contour_generator(z=np.pad(mascara, 1)).lines(0.5):
        if len(c) < 4:
            continue
        ventana = min(VENTANA_SILUETA, len(c) - (len(c) + 1) % 2)
        c = ndimage.uniform_filter1d(c, ventana, axis=0, mode="wrap") - 1.0
        xy = np.c_[izq + (c[:, 0] + 0.5) / cols * (der - izq),
                   arriba - (c[:, 1] + 0.5) / filas * (arriba - abajo)]
        cerradas.append(xy)
        dentro = ((c[:, 0] > 0.5) & (c[:, 0] < cols - 1.5)
                  & (c[:, 1] > 0.5) & (c[:, 1] < filas - 1.5))
        cortes = np.flatnonzero(np.diff(dentro.astype(int))) + 1
        for tramo, ok in zip(np.split(xy, cortes), np.split(dentro, cortes)):
            if ok[0] and len(tramo) > 1:
                visibles.append(tramo)
    return cerradas, visibles


def tramos_zona(cub: str) -> list[Tramo]:
    """Llaves de las zonas con uso y de las franjas de transición que quedan entre ellas."""
    zonas = sorted((z for z in d.zonas_de(lp.CUB[cub]) if z.area is not d.Area.PUERTA),
                   key=lambda z: z.x0)
    tramos: list[Tramo] = []
    previo = None
    for z in zonas:
        s0, s1 = lp.limites_zona(cub, z)
        if previo is not None and s0 - previo > UMBRAL_HUECO:
            tramos.append(Tramo(previo, s0, None, GRIS_TRANSICION))
        tramos.append(Tramo(s0, s1, lp.NUM[z.nombre], color_suelo(clave_suelo(z, cub))))
        previo = s1 if previo is None else max(previo, s1)
    return tramos


def franjas_transicion() -> dict[str, list[tuple[float, float]]]:
    """Franjas de transición por cubierta, en estaciones del documento (para el texto)."""
    out = {}
    for cub in CUBIERTAS:
        zonas = sorted((z for z in d.zonas_de(lp.CUB[cub]) if z.area is not d.Area.PUERTA),
                       key=lambda z: z.x0)
        huecos = [(a.x1, b.x0) for a, b in zip(zonas, zonas[1:]) if b.x0 - a.x1 > UMBRAL_HUECO]
        out[cub] = huecos
    return out


def salidas(cub: str) -> list[float]:
    """Estaciones (modelo) de las salidas que se marcan en cada cubierta."""
    if cub == "principal":
        return [float(s) for s in lp.am.estaciones_puertas_base()]
    if cub == "superior":
        p = lp.puerta_superior()
        return [float(p["s_centro"])] if p else []
    return []


def flecha_salida(ax, u: float, s: float, hacia_fuera: int) -> None:
    ax.add_patch(Circle((u, s), R_SALIDA, fc=VERDE_SALIDA, ec="white", lw=0.4, zorder=6,
                        gid="Salidas/circulo"))
    largo = 1.25 * R_SALIDA
    ax.add_patch(FancyArrow(u - hacia_fuera * 0.5 * largo, s, hacia_fuera * largo, 0.0,
                            width=0.09, head_width=0.42, head_length=0.28,
                            length_includes_head=True, fc="white", ec="none", zorder=7,
                            gid="Salidas/flecha"))


def huellas_en_trazo(ax, cub: str, uc: float) -> None:
    """Contenedores AKE en trazo sobre el suelo de la bodega trasera.

    El render los omite porque el plano de corte los atraviesa y tapan el suelo. La línea
    discontinua es la arista de la base: el chaflán del AKE queda hacia el costado.
    """
    from matplotlib.lines import Line2D

    base = BASE_AKE_M
    for h in meta()[f"planta_{cub}"].get("en_trazo", []):
        (s0, s1), (u0, u1) = h["s"], h["u"]
        ax.add_patch(Rectangle((uc + u0, s0), u1 - u0, s1 - s0, fc="none", ec=lp.TINTA,
                               lw=0.45, zorder=4, gid="Contenedores/huella"))
        interior, costado = (u0, u1) if abs(u0) < abs(u1) else (u1, u0)
        u_base = interior + np.sign(costado - interior) * base
        ax.add_line(Line2D([uc + u_base] * 2, [s0, s1], color=lp.TINTA, lw=0.35,
                           ls=(0, (2.0, 1.5)), zorder=4, gid="Contenedores/base"))


# Rótulo de lo que queda por encima del corte: (u, s) del texto, fuera del fuselaje
ROTULO_POR_ENCIMA = {"Radomo SATCOM": (3.55, 11.2)}
DISCONTINUA = (0, (3.0, 2.0))


def por_encima(ax, cub: str, uc: float) -> None:
    """Contorno en discontinua de lo que queda por encima del plano de corte (radomo)."""
    from matplotlib.patches import Polygon

    for rotulo, pts in meta()[f"planta_{cub}"].get("por_encima", {}).items():
        pts = np.asarray(pts)
        ax.add_patch(Polygon(np.c_[uc + pts[:, 0], pts[:, 1]], closed=True, fc="none",
                             ec=lp.TINTA, lw=0.6, ls=DISCONTINUA, zorder=5,
                             gid="Por_encima/contorno"))
        if rotulo in ROTULO_POR_ENCIMA:
            ut, st = ROTULO_POR_ENCIMA[rotulo]
            s_c = float(np.clip(st, pts[:, 1].min(), pts[:, 1].max()))
            u_c = float(pts[:, 0].max())
            ax.plot([uc + u_c, uc + ut - 0.15], [s_c, st], color=lp.TINTA, lw=0.35, zorder=5,
                    gid="Por_encima/guia")
            ax.text(uc + ut, st, rotulo.replace(" ", chr(10)), ha="left", va="center",
                    fontsize=lp.FS_MIN, linespacing=1.0, zorder=5, gid="Por_encima/rotulo")


def zonas_no_utiles(ax, cub: str, uc: float) -> None:
    """Trama gris sobre las zonas sin uso (caja del ala, pozos del tren).

    Esas zonas no tienen suelo en el CAD: se cubren con un rectángulo de la anchura de
    las bodegas contiguas.
    """
    suelo = lp.suelo_planta(cub)
    if suelo is None:
        return
    semiancho = max(abs(suelo.bounds[1]), abs(suelo.bounds[3]))
    for z in d.zonas_de(lp.CUB[cub]):
        if z.area is not d.Area.NO_UTIL:
            continue
        s0, s1 = lp.limites_zona(cub, z)
        ax.add_patch(Rectangle((uc - semiancho, s0), 2 * semiancho, s1 - s0, fc=lp.GRIS_FONDO,
                               ec=lp.GRIS_LN, lw=0.4, hatch="////", zorder=2,
                               gid="Sin_uso/trama"))


def escala_estaciones(ax, u: float, s_max: float) -> None:
    """Estaciones desde la proa, como la numeración de filas de un mapa de asientos."""
    for s in range(0, int(s_max) + 1, 5):
        largo = 0.6 if s % 10 == 0 else 0.35
        ax.plot([u - largo, u], [s, s], color=lp.GRIS_TX, lw=0.4)
        if s % 10 == 0:
            ax.text(u - 0.9, s, f"{s}", ha="right", va="center", fontsize=lp.FS_MIN,
                    color=lp.GRIS_TX)
    ax.plot([u, u], [0, s_max], color=lp.GRIS_TX, lw=0.4)
    ax.text(u - 0.9, -0.2 - 1.4, "s (m)", ha="right", va="center", fontsize=lp.FS_MIN,
            color=lp.GRIS_TX)


def muestra(ax, u: float, sc: float, **kw) -> None:
    ax.add_patch(Rectangle((u - 0.15, sc - 0.45), 1.3, 0.9, ec=lp.GRIS_LN, lw=0.35,
                           gid="Leyenda/muestra", **kw))


def muestra_contenedor(ax, u: float, sc: float) -> None:
    """Huella de un AKE en la clave: contorno y arista de la base en discontinua."""
    from matplotlib.lines import Line2D

    ax.add_patch(Rectangle((u - 0.15, sc - 0.45), 1.3, 0.9, fc=color_suelo(d.Area.CARGA),
                           ec=lp.TINTA, lw=0.45, gid="Leyenda/muestra"))
    ax.add_line(Line2D([u + 0.85] * 2, [sc - 0.45, sc + 0.45], color=lp.TINTA, lw=0.35,
                       ls=(0, (2.0, 1.5)), gid="Leyenda/muestra"))


def grupos_leyenda() -> list[tuple[str, list[tuple]]]:
    """Entradas de LEYENDA_SUELOS agrupadas por nivel de acceso de la cubierta principal.

    Los niveles y sus zonas son los de lamina_propuesta.NIVELES; las zonas que no están en
    ninguno (cubiertas superior e inferior) forman un último grupo.
    """
    area_de = {z.nombre: z.area for z in d.ZONAS}
    usadas: set = set()
    grupos = []
    for n in lp.NIVELES:
        areas = {area_de[nombre] for nombre in n.zonas if nombre in area_de}
        entradas = [(a, tx) for a, tx in LEYENDA_SUELOS if a in areas and a not in usadas]
        usadas |= {a for a, _ in entradas}
        grupos.append((n.nombre, entradas))
    resto = [(a, tx) for a, tx in LEYENDA_SUELOS if a not in usadas]
    grupos.append(("Cubiertas superior e inferior", resto))
    return grupos


def muestra_ruta(ax, u: float, sc: float, color: str) -> None:
    ax.plot([u - 0.15, u + 1.15], [sc, sc], color=color, lw=LINEA_RUTA,
            solid_capstyle="round", path_effects=HALO_RUTA, gid="Leyenda/ruta")


def leyenda_suelos(ax, u0: float, s0: float, ancho_m: float) -> float:
    """Clave de zonas por nivel de acceso, recorridos y símbolos, bajo la cubierta superior."""
    renglon = 1.0                                   # m de dibujo por renglón
    x_txt = u0 + 1.75
    ancho_txt = (ancho_m - (x_txt - u0)) * MM_M - 1.0
    s = s0

    def entrada(marca, texto: str) -> None:
        nonlocal s
        lineas = lp.texto_ajustado(sin_cortes(texto), ancho_txt, lp.FS_MIN)
        n = len(lineas.splitlines())
        sc = s + 0.5 * (n - 1) * renglon
        marca(sc)
        ax.text(x_txt, sc, lineas, ha="left", va="center", fontsize=lp.FS_MIN,
                linespacing=1.0, gid="Leyenda/texto")
        s += n * renglon + 0.12

    def cabecera(texto: str, fs: float = lp.FS_MIN, aire: float = 0.2) -> None:
        nonlocal s
        s += aire
        ax.text(u0 - 0.15, s, texto, ha="left", va="center", fontsize=fs,
                color=lp.TINTA if fs > lp.FS_MIN else lp.GRIS_TX, gid="Leyenda/cabecera")
        s += renglon

    cabecera("Etiqueta de cada zona", lp.FS_TXT, aire=0.0)
    for titulo, entradas in grupos_leyenda():
        cabecera(titulo)
        for area, texto in entradas:
            entrada(lambda sc, c=color_suelo(area): muestra(ax, u0, sc, fc=c), texto)
    cabecera("Accesos y salidas", lp.FS_TXT, aire=0.5)
    for color, texto in RUTAS_CORTAS:
        entrada(lambda sc, c=color: muestra_ruta(ax, u0, sc, c), texto)
    entrada(lambda sc: punto_control(ax, u0 + 0.5, sc), "Punto de control")
    entrada(lambda sc: flecha_salida(ax, u0 + 0.5, sc, 1),
            "Salida tipo A y separación entre salidas (≤ 18.3 m)")
    entrada(lambda sc: muestra(ax, u0, sc, fc=color_moqueta()),
            "Franja de transición y pasillo")
    entrada(lambda sc: muestra_contenedor(ax, u0, sc), "Contenedor AKE (LD-3)")
    entrada(lambda sc: muestra(ax, u0, sc, fc=lp.GRIS_FONDO, hatch="////"),
            "Sin uso: caja del ala y pozos del tren")
    return s


# ---------------------------------------------------------------------------
# Accesos de la cubierta principal: controles, puertas, separación de salidas, recorridos
# ---------------------------------------------------------------------------
LINEA_RUTA = 1.1                  # pt
# Recorridos con el nombre corto: la escalera de cada uno se describe en el texto
RUTAS_CORTAS = tuple((color, texto) for (color, _), texto in zip(lp.RUTAS, (
    "Embarque presidencial (P1)", "Embarque del estado mayor (P3)",
    "Embarque de la tripulación (P2)", "Embarque de la prensa (P5)")))
LADO_CONTROL = 0.75               # m de dibujo
U_ROTULO_PUERTA = U_SALIDA + R_SALIDA + 0.2
U_COTA = U_VISTA + 1.9            # m desde el eje de la columna principal


def _halo():
    from matplotlib import patheffects

    return [patheffects.withStroke(linewidth=LINEA_RUTA + 1.4, foreground="white"),
            patheffects.Normal()]


HALO_RUTA = _halo()


def punto_control(ax, u: float, s: float) -> None:
    """Cuadrado de control de acceso (mismo símbolo que la lámina de diagramas)."""
    h = 0.5 * LADO_CONTROL
    ax.add_patch(Rectangle((u - h, s - h), LADO_CONTROL, LADO_CONTROL, fc="white",
                           ec=lp.TINTA, lw=0.5, zorder=9, gid="Accesos/control"))
    ax.plot([u - 0.25 * LADO_CONTROL, u + 0.25 * LADO_CONTROL], [s, s], color=lp.TINTA,
            lw=0.5, zorder=10, gid="Accesos/control")


def accesos_principal(ax, uc: float) -> None:
    """Controles, rótulos de puertas, cotas entre salidas y recorridos de embarque."""
    from matplotlib.patches import FancyArrowPatch

    for color, pts in lp.recorridos_tipo():
        pts = np.asarray(pts, dtype=float)
        u, s = uc + pts[:, 1], pts[:, 0]
        ax.plot(u, s, color=color, lw=LINEA_RUTA, zorder=8, solid_capstyle="round",
                solid_joinstyle="round", path_effects=HALO_RUTA, gid="Recorridos/ruta")
        ax.add_patch(FancyArrowPatch((u[-2], s[-2]), (u[-1], s[-1]), arrowstyle="-|>",
                                     mutation_scale=6, lw=LINEA_RUTA, color=color, zorder=8,
                                     gid="Recorridos/flecha"))
    for s_doc, _ in lp.PUNTOS_CONTROL:
        punto_control(ax, uc, float(lp.sb(s_doc)))
    puertas = salidas("principal")
    for i, s in enumerate(puertas):
        ax.text(uc + U_ROTULO_PUERTA, s, f"P{i + 1}", ha="left", va="center",
                fontsize=lp.FS_MIN, gid="Accesos/puerta")
    for i in range(len(puertas) - 1):
        dist = d.PUERTAS_PRINCIPAL_M[i + 1] - d.PUERTAS_PRINCIPAL_M[i]
        ax.annotate("", (uc + U_COTA, puertas[i + 1]), (uc + U_COTA, puertas[i]),
                    arrowprops=dict(arrowstyle="<|-|>", lw=0.35, color=lp.TINTA,
                                    mutation_scale=3.5, shrinkA=0, shrinkB=0),
                    zorder=9, gid="Accesos/cota")
        ax.text(uc + U_COTA, 0.5 * (puertas[i] + puertas[i + 1]), f"{dist:.1f} m",
                ha="center", va="center", fontsize=lp.FS_MIN, zorder=9,
                bbox=dict(fc="white", ec="none", pad=0.4), gid="Accesos/cota")
    for s in puertas:                                # líneas de referencia hasta la cota
        ax.plot([uc + U_ROTULO_PUERTA + 1.0, uc + U_COTA + 0.3], [s, s], color=lp.GRIS_LN,
                lw=0.3, zorder=7, gid="Accesos/cota")


MM_M = 1.0   # mm de papel por metro de modelo; se fija en figura()


def figura() -> plt.Figure:
    global MM_M
    lp.estilo()
    m = meta()
    ancho_col = 2 * U_VISTA + SEP_COL                   # m de dibujo por columna
    margen_izq = 3.2                                    # m; escala de estaciones
    total_u = margen_izq + 3 * ancho_col
    total_s = S_VISTA[1] - S_VISTA[0] + 3.0             # m; con títulos
    w_mm, h_mm = lp.FIG_VERTICAL
    MM_M = min(w_mm / total_u, h_mm / total_s)
    fig = plt.figure(figsize=(total_u * MM_M / 25.4, total_s * MM_M / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, total_u)
    ax.set_ylim(S_VISTA[1], S_VISTA[0] - 3.0)
    ax.set_aspect("equal")
    ax.axis("off")

    escala_estaciones(ax, margen_izq - 0.2, S_VISTA[1] - 1.0)
    for k, cub in enumerate(CUBIERTAS):
        uc = margen_izq + k * ancho_col + U_VISTA       # eje de la columna
        info = m[f"planta_{cub}"]
        img, (ui, ud, sf, si) = componer(cub, info)
        s_fin = min(sf, S_VISTA[1])
        filas = img.shape[0]
        n = int(round((s_fin - si) / (sf - si) * filas))
        cols = img.shape[1]
        c0 = int(round((-U_VISTA - ui) / (ud - ui) * cols))
        c1 = int(round((U_VISTA - ui) / (ud - ui) * cols))
        render_con_contorno(ax, img[:n, c0:c1], (uc - U_VISTA, uc + U_VISTA, s_fin, si))
        ax.text(uc, S_VISTA[0] - 1.6, TITULO[cub], ha="center", va="center",
                fontsize=lp.FS_TIT)
        for s in salidas(cub):
            for lado in (-1, 1):
                flecha_salida(ax, uc + lado * U_SALIDA, s, lado)
        zonas_no_utiles(ax, cub, uc)
        huellas_en_trazo(ax, cub, uc)
        por_encima(ax, cub, uc)
        if cub == "principal":
            accesos_principal(ax, uc)
        if cub == "superior":
            leyenda_suelos(ax, uc - U_VISTA + 0.3, s_fin + 2.0, 2 * U_VISTA + SEP_COL - 0.8)
    return fig


# ---------------------------------------------------------------------------
# Líneas de corte por tipo de elemento (colección del CAD)
# ---------------------------------------------------------------------------
# Jerarquía de trazos: revestimiento exterior negro y grueso; suelos negros medios; tabiques
# y mamparos en gris ancho, como un macizo; paneles laterales en gris fino.
GRIS_TABIQUE = "#8a8a8a"
ESTILO_CORTE = {                  # tipo: (color, grosor en pt, orden de dibujo, rótulo)
    "revestimiento": ("#b4b4b4", 0.4, 3, "Panel lateral"),
    "tabique": (GRIS_TABIQUE, 1.6, 4, "Tabique o mamparo"),
    "suelo": (lp.TINTA, 0.75, 5, "Suelo"),
    "piel": (lp.TINTA, 1.1, 6, "Revestimiento exterior"),
}


COLOR_PARED = "#b9c3cf"           # caras interiores del fuselaje (render_planos_realistas)
# Tipos cuyo corte forma contornos cerrados y se rellena (el revestimiento exterior y los
# paneles son superficies sin espesor: solo línea)
RELLENO_CORTE = {"tabique": GRIS_TABIQUE, "suelo": lp.TINTA}


def cortes(ruta: Path) -> dict[str, np.ndarray]:
    """Segmentos de corte por tipo; un .npy antiguo se toma entero como revestimiento."""
    if ruta.suffix == ".npy":
        return {"piel": np.load(ruta)}
    with np.load(ruta) as z:
        return {k: z[k].copy() for k in z.files}


TOL_CONTORNO = 0.004              # m; simplificación de los contornos (bajo el grosor del trazo)


@dataclass
class Contorno:
    """Corte de un tipo reducido a su contorno: macizos cerrados y trazos abiertos."""
    areas: list[tuple[np.ndarray, list[np.ndarray]]]   # (exterior, huecos) por macizo
    trazos: list[np.ndarray]                           # polilíneas abiertas o sin espesor

    @property
    def vertices(self) -> int:
        return (sum(len(e) + sum(map(len, h)) for e, h in self.areas)
                + sum(map(len, self.trazos)))


def _lineas(geom) -> list:
    if geom.is_empty:
        return []
    return list(getattr(geom, "geoms", [geom]))


def contorno_corte(segs: np.ndarray, rellenar: bool, tol: float = TOL_CONTORNO) -> Contorno:
    """Une los segmentos sueltos del corte (uno por triángulo de la malla) en contornos.

    Los recintos cerrados se funden en macizos y solo se conserva su borde; lo que no
    encierra área (revestimiento sin espesor, aristas sueltas) se encadena en polilíneas.
    Ambos se simplifican con una tolerancia inferior al grosor del trazo.
    """
    from shapely.geometry import MultiLineString
    from shapely.geometry.polygon import orient
    from shapely.ops import linemerge, polygonize, unary_union

    if not len(segs):
        return Contorno([], [])
    red = unary_union(MultiLineString([tuple(map(tuple, s)) for s in np.round(segs, 4)]))
    areas = []
    if rellenar:
        macizo = unary_union([p for p in polygonize(red) if p.area > 1e-5])
        if not macizo.is_empty:
            red = red.difference(macizo.buffer(2e-4))
            for p in getattr(macizo, "geoms", [macizo]):
                p = orient(p.simplify(tol), 1.0)
                if p.area > 1e-5:
                    areas.append((np.asarray(p.exterior.coords),
                                  [np.asarray(h.coords) for h in p.interiors]))
    trazos = [np.asarray(ln.simplify(tol).coords) for ln in _lineas(linemerge(_lineas(red)))
              if ln.length > 2 * tol]
    return Contorno(areas, trazos)


def poligonos_corte(segs: np.ndarray) -> list[np.ndarray]:
    """Exteriores de los macizos que forman los segmentos de corte de un tipo."""
    return [e for e, _ in contorno_corte(segs, True, tol=0.0).areas]


def _trayecto(anillos: list[np.ndarray], cerrar: bool):
    """Un solo trayecto compuesto (un objeto en el editable) con todos los anillos."""
    from matplotlib.path import Path as Trayecto

    vert, cod = [], []
    for a in anillos:
        vert.append(a)
        c = np.full(len(a), Trayecto.LINETO, dtype=np.uint8)
        c[0] = Trayecto.MOVETO
        if cerrar:
            c[-1] = Trayecto.CLOSEPOLY
        cod.append(c)
    return Trayecto(np.concatenate(vert), np.concatenate(cod))


def dibujar_cortes(ax, ruta: Path, du: float = 0.0, filtro=None,
                   sin: tuple[str, ...] = ()) -> dict[str, Contorno]:
    """Corte de cada tipo como contorno: un trayecto para los macizos y otro para los trazos.

    filtro(segmentos) -> máscara opcional sobre los segmentos de partida.
    """
    from matplotlib.patches import PathPatch

    hechos = {}
    for tipo, segs in cortes(ruta).items():
        if not len(segs) or tipo not in ESTILO_CORTE or tipo in sin:
            continue
        segs[..., 0] += du
        if filtro is not None:
            segs = segs[filtro(segs)]
        color, lw, z, _ = ESTILO_CORTE[tipo]
        c = contorno_corte(segs, tipo in RELLENO_CORTE)
        if c.areas:
            anillos = [a for e, h in c.areas for a in (e, *h)]
            ax.add_patch(PathPatch(_trayecto(anillos, True), fc=RELLENO_CORTE[tipo], ec=color,
                                   lw=0.3, joinstyle="miter", zorder=z,
                                   gid=f"Corte/{tipo}_relleno"))
        if c.trazos:
            ax.add_patch(PathPatch(_trayecto(c.trazos, False), fill=False, ec=color, lw=lw,
                                   capstyle="butt", joinstyle="round", zorder=z,
                                   gid=f"Corte/{tipo}"))
        hechos[tipo] = c
    return hechos


def muestra_corte(ax, x: float, z: float, tipo: str, largo: float = 1.2) -> None:
    color, lw, _, _ = ESTILO_CORTE[tipo]
    ax.plot([x - 0.5 * largo, x + 0.5 * largo], [z, z], color=color, lw=lw,
            solid_capstyle="butt", gid="Leyenda/corte")


# ---------------------------------------------------------------------------
# Perfil: sección por el plano de simetría
# ---------------------------------------------------------------------------
ALTURA_MARCA_SALIDA = 1.0         # m sobre el suelo de la cubierta
FILA_LLAVES = 1.4                 # m de dibujo entre filas de zonas
Z_TECHO_INFERIOR = -0.12          # m; techo de la bodega (informe del CAD)


def componer_perfil(info: dict) -> tuple[np.ndarray, list[float]]:
    """Sección dentro del tramo de cabina presurizada; avión por fuera en morro y cola."""
    corte = plt.imread(REALISTA / info["archivo"])
    ext = plt.imread(REALISTA / info["exterior"])
    s_ini, s_fin, z0, z1 = info["extent"]
    cols = corte.shape[1]
    s = s_ini + (np.arange(cols) + 0.5) / cols * (s_fin - s_ini)
    a, b = info["tramo_suelo"]["principal"]
    # En el tramo de cabina solo cuenta la sección (sin alas ni motores, que en la pasada
    # exterior taparían la cabina o asomarían bajo el fuselaje)
    dentro = ((s >= a - 0.05) & (s <= b + 0.05))[None, :]
    return np.where(dentro[..., None], corte, ext), [s_ini, s_fin, z0, z1]


def marca_salida_perfil(ax, s: float, z: float) -> None:
    """Salida vista de frente: círculo verde con la hoja de la puerta en blanco."""
    ax.add_patch(Circle((s, z), R_SALIDA, fc=VERDE_SALIDA, ec="white", lw=0.4, zorder=6,
                        gid="Salidas/circulo"))
    ax.add_patch(Rectangle((s - 0.15, z - 0.26), 0.30, 0.52, fc="white", ec="none", zorder=7))


def figura_perfil() -> plt.Figure:
    global MM_M
    lp.estilo()
    info = meta()["perfil"]
    img, (s_ini, s_fin, z0, z1) = componer_perfil(info)
    margen_izq = 7.0                                     # m; rótulos de las filas
    filas_z = [z0 - 0.6 - k * FILA_LLAVES for k in range(3)]
    z_escala = filas_z[-1] - 1.4
    z_min = z_escala - 2.6
    total_u = margen_izq + (s_fin - s_ini)
    total_z = z1 - z_min
    w_mm, h_mm = lp.FIG_SECCIONES
    MM_M = min(w_mm / total_u, h_mm / total_z)
    fig = plt.figure(figsize=(total_u * MM_M / 25.4, total_z * MM_M / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(s_ini - margen_izq, s_fin)
    ax.set_ylim(z_min, z1)
    ax.set_aspect("equal")
    ax.axis("off")
    render_con_contorno(ax, img, (s_ini, s_fin, z0, z1))

    # Zonas sin uso de la bodega (caja del ala y pozos del tren)
    for z in d.zonas_de(d.Cubierta.INFERIOR):
        if z.area is d.Area.NO_UTIL:
            a, b = lp.limites_zona("inferior", z)
            ax.add_patch(Rectangle((a, lp.Z_SUELO["inferior"]), b - a,
                                   Z_TECHO_INFERIOR - lp.Z_SUELO["inferior"], fc=lp.GRIS_FONDO,
                                   ec=lp.GRIS_LN, lw=0.4, hatch="////", zorder=2,
                                   gid="Sin_uso/trama"))
    # Líneas de corte por el plano de simetría, solo en el tramo cortado (cabina)
    ruta = REALISTA / info.get("corte", "")
    if ruta.is_file():
        a, b = info["tramo_suelo"]["principal"]
        # El revestimiento exterior lo da ya la silueta: su corte, con la malla gruesa del
        # fuselaje, la duplicaría con un trazo poligonal
        dibujar_cortes(ax, ruta, filtro=lambda sg: (sg[..., 0].min(axis=1) >= a - 0.05)
                       & (sg[..., 0].max(axis=1) <= b + 0.05), sin=("piel",))
    # Salidas sobre la pared de estribor, vista desde dentro
    for cub in ("principal", "superior"):
        for s in salidas(cub):
            marca_salida_perfil(ax, s, lp.Z_SUELO[cub] + ALTURA_MARCA_SALIDA)

    # Llaves de zona: una fila por cubierta, de arriba abajo
    for cub, zf in zip(CUBIERTAS, filas_z):
        ax.text(s_ini - 0.6, zf, TITULO[cub].split()[-1].capitalize(), ha="right",
                va="center", fontsize=lp.FS_MIN, color=lp.GRIS_TX)
        for t in tramos_zona(cub):
            fc = color_moqueta() if t.numero is None else t.color
            sin_uso = t.numero is not None and t.color == color_suelo(d.Area.NO_UTIL)
            ax.add_patch(Rectangle((t.s0, zf - 0.35), t.s1 - t.s0, 0.7,
                                   fc=lp.GRIS_FONDO if sin_uso else fc, ec=lp.GRIS_LN, lw=0.3,
                                   hatch="////" if sin_uso else None, zorder=5,
                                   gid="Llaves/zona"))

    # Escala de estaciones
    s_max = int(s_fin)
    ax.plot([0, s_max], [z_escala, z_escala], color=lp.GRIS_TX, lw=0.4)
    for s in range(0, s_max + 1, 5):
        largo = 0.6 if s % 10 == 0 else 0.35
        ax.plot([s, s], [z_escala, z_escala - largo], color=lp.GRIS_TX, lw=0.4)
        if s % 10 == 0:
            ax.text(s, z_escala - 0.9, f"{s}", ha="center", va="top", fontsize=lp.FS_MIN,
                    color=lp.GRIS_TX)
    ax.text(s_ini - 0.6, z_escala - 0.9, "s (m)", ha="right", va="top", fontsize=lp.FS_MIN,
            color=lp.GRIS_TX)

    # Clave de símbolos, arriba a la izquierda (sobre el morro queda espacio libre)
    u, z_clave = s_ini + 2.0, z1 - 1.5
    for marca, texto in (
            (lambda x, z: ax.add_patch(Rectangle((x - 0.6, z - 0.4), 1.2, 0.8, fc=color_moqueta(),
                                                 ec=lp.GRIS_LN, lw=0.4)),
             "Franja de transición"),
            (lambda x, z: ax.add_patch(Rectangle((x - 0.6, z - 0.4), 1.2, 0.8, fc=lp.GRIS_FONDO,
                                                 ec=lp.GRIS_LN, lw=0.4, hatch="////")),
             "Sin uso"),
            (lambda x, z: marca_salida_perfil(ax, x, z), "Salida"),
            (lambda x, z: ax.add_patch(Rectangle((x - 0.6, z - 0.4), 1.2, 0.8, fc=COLOR_PARED,
                                                 ec=lp.GRIS_LN, lw=0.4, gid="Leyenda/pared")),
             "Pared del fuselaje"),
            *((lambda x, z, k=k: muestra_corte(ax, x, z, k), ESTILO_CORTE[k][3])
              for k in ("piel", "suelo", "tabique", "revestimiento"))):
        marca(u, z_clave)
        ax.text(u + 1.0, z_clave, texto, ha="left", va="center", fontsize=lp.FS_MIN)
        u += 1.0 + 0.42 * len(texto) + 1.8
    return fig


# ---------------------------------------------------------------------------
# Secciones transversales vistas hacia popa
# ---------------------------------------------------------------------------
SECCIONES = (("conferencias", "Sala de conferencias"), ("estado_mayor", "Estado mayor"),
             ("descanso", "Descanso de relevo"))
SEP_SECCION = 1.6                 # m de dibujo entre secciones


def figura_secciones() -> plt.Figure:
    global MM_M
    lp.estilo()
    m = meta()
    y0, y1, z0, z1 = m[f"seccion_{SECCIONES[0][0]}"]["extent"]
    ancho = y1 - y0
    # Altura ocupada por el fuselaje en las tres imágenes (el resto del encuadre es vacío)
    filas = np.zeros(0, dtype=bool)
    for clave, _ in SECCIONES:
        a = plt.imread(REALISTA / m[f"seccion_{clave}"]["archivo"])[..., 3].max(axis=1) > 0.05
        filas = a if filas.size == 0 else filas | a
    llenas = np.nonzero(filas)[0]
    z_alto = z1 - llenas.min() / filas.size * (z1 - z0)
    z_bajo = z1 - (llenas.max() + 1) / filas.size * (z1 - z0)
    z_titulo, z_escala = z_alto + 1.3, z_bajo - 0.6
    total_u = 3 * ancho + 2 * SEP_SECCION
    total_z = z_titulo + 0.9 - (z_escala - 1.4)
    w_mm, h_mm = lp.FIG_VERTICAL
    MM_M = min(w_mm / total_u, h_mm / total_z)
    fig = plt.figure(figsize=(total_u * MM_M / 25.4, total_z * MM_M / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, total_u)
    ax.set_ylim(z_escala - 1.4, z_titulo + 0.9)
    ax.set_aspect("equal")
    ax.axis("off")
    for k, (clave, titulo) in enumerate(SECCIONES):
        info = m[f"seccion_{clave}"]
        u0 = k * (ancho + SEP_SECCION)
        ext = (u0, u0 + ancho, z0, z1)
        img = plt.imread(REALISTA / info["archivo"])
        render_con_contorno(ax, img, ext)
        ruta = REALISTA / info.get("corte", "")
        if ruta.is_file():
            dibujar_cortes(ax, ruta, du=u0 - y0)
        uc = u0 + 0.5 * ancho
        ax.text(uc, z_titulo, titulo, ha="center", va="bottom", fontsize=lp.FS_TIT)
        ax.text(uc, z_titulo - 0.15, f"s = {info['s_doc']:.1f} m", ha="center", va="top",
                fontsize=lp.FS_MIN, color=lp.GRIS_TX)
    # Escala gráfica de 2 m bajo la sección central, mirando a popa (babor a la derecha)
    u = 1.0 * (ancho + SEP_SECCION) + 0.5 * ancho - 1.0
    for i in range(4):
        ax.add_patch(Rectangle((u + 0.5 * i, z_escala - 0.12), 0.5, 0.24,
                               fc=lp.TINTA if i % 2 == 0 else "white", ec=lp.TINTA, lw=0.4))
    for v in (0, 1, 2):
        ax.text(u + v, z_escala - 0.35, str(v), ha="center", va="top", fontsize=lp.FS_MIN)
    ax.text(u + 2.25, z_escala - 0.35, "m", ha="left", va="top", fontsize=lp.FS_MIN)
    return fig


def guardar_figura(fig, nombre_resultado: str, nombre_memoria: str) -> None:
    REALISTA.mkdir(parents=True, exist_ok=True)
    fig.savefig(REALISTA / f"{nombre_resultado}.png", dpi=300)
    fig.savefig(REALISTA / f"{nombre_resultado}.pdf", dpi=600)
    fig.savefig(lp.FIGURAS_MEMORIA / f"{nombre_memoria}.png", dpi=600)
    # Copia editable: anotaciones vectoriales sobre las imágenes del render
    lp.EDITABLES.mkdir(parents=True, exist_ok=True)
    fig.savefig(lp.EDITABLES / f"{nombre_memoria}.pdf", dpi=600)
    # SVG con capas con nombre (Render, Contorno, Salidas, Leyenda, Textos...) y el texto
    # como texto, como el resto de editables de la propuesta
    fig.savefig(lp.EDITABLES / f"{nombre_memoria}.svg", dpi=600)
    lp.agrupar_capas(lp.EDITABLES / f"{nombre_memoria}.svg")
    plt.close(fig)


HUECO_PERFIL_SECCIONES_MM = 4.0
PPP_MEMORIA = 600


def _recorte(img) -> tuple[int, int, int, int]:
    """Caja (x0, y0, x1, y1) en píxeles del contenido no blanco de la imagen."""
    from PIL import ImageOps

    return ImageOps.invert(img.convert("RGB")).getbbox()


def sin_ids_repetidos(raiz, prefijo: str) -> None:
    """Antepone el prefijo a todos los id y actualiza url(#...) y href="#..."."""
    import re

    xlink = "{http://www.w3.org/1999/xlink}href"
    viejos = {e.get("id") for e in raiz.iter() if isinstance(e.tag, str) and e.get("id")}
    nuevo = {i: f"{prefijo}_{i}" for i in viejos}
    patron = re.compile(r"url\(#([^)]+)\)")
    usados: dict[str, int] = {}
    for e in raiz.iter():
        if not isinstance(e.tag, str):
            continue
        if e.get("id") in nuevo:
            # Los grupos de capa pueden repetirse dentro de una figura: el primero conserva
            # el nombre (es al que apuntan las referencias) y los demás llevan sufijo
            base = nuevo[e.get("id")]
            usados[base] = usados.get(base, 0) + 1
            e.set("id", base if usados[base] == 1 else f"{base}_{usados[base]}")
        for clave, valor in list(e.attrib.items()):
            if "url(#" in valor:
                e.set(clave, patron.sub(lambda m: f"url(#{nuevo.get(m.group(1), m.group(1))})",
                                        valor))
            elif clave in (xlink, "href") and valor.startswith("#") and valor[1:] in nuevo:
                e.set(clave, "#" + nuevo[valor[1:]])
        if etree_localname(e) == "style" and e.text and "#" in e.text:
            for i, n in nuevo.items():
                e.text = e.text.replace(f"#{i} ", f"#{n} ").replace(f"#{i}{{", f"#{n}{{")


def etree_localname(e) -> str:
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def figura_perfil_secciones(destino_png: Path | None = None,
                            destino_svg: Path | None = None) -> tuple[Path, Path]:
    """Perfil por el plano de simetría y, debajo, las tres secciones transversales.

    Une las figuras ya generadas (PNG de la memoria y SVG editables) sin reescalarlas: el
    perfil ocupa el ancho de la página apaisada y las secciones van centradas debajo. El
    SVG anida los dos editables, cada uno recortado a su contenido, y conserva sus capas.
    """
    from PIL import Image

    destino_png = destino_png or lp.FIGURAS_MEMORIA / "fig_2_perfil_secciones_realista.png"
    destino_svg = destino_svg or lp.EDITABLES / "fig_2_perfil_secciones_realista.svg"
    nombres = ("fig_2_perfil_realista", "fig_3_secciones_realistas")
    imgs = [Image.open(lp.FIGURAS_MEMORIA / f"{n}.png").convert("RGB") for n in nombres]
    cajas = [_recorte(im) for im in imgs]
    px_mm = PPP_MEMORIA / 25.4
    ancho = round(lp.FIG_SECCIONES[0] * px_mm)
    hueco = round(HUECO_PERFIL_SECCIONES_MM * px_mm)
    altos = [c[3] - c[1] for c in cajas]
    lienzo = Image.new("RGB", (ancho, altos[0] + hueco + altos[1]), "white")
    posiciones = []
    y = 0
    for im, c in zip(imgs, cajas):
        x = (ancho - (c[2] - c[0])) // 2
        lienzo.paste(im.crop(c), (x, y))
        posiciones.append((x, y))
        y += (c[3] - c[1]) + hueco
    lienzo.save(destino_png, dpi=(PPP_MEMORIA, PPP_MEMORIA))

    # SVG plano (Affinity no lleva bien los <svg> anidados): cada editable pasa a un grupo
    # con su transformación, sus ids llevan un prefijo para no repetirse entre las dos
    # figuras y se quita el fondo blanco de la figura, que taparía a la otra.
    from lxml import etree

    svg_ns = "http://www.w3.org/2000/svg"
    xlink = "http://www.w3.org/1999/xlink"
    mm = lambda px: px / px_mm                                    # noqa: E731
    pt = lambda px: px / PPP_MEMORIA * 72.0                       # noqa: E731
    raiz = etree.Element(f"{{{svg_ns}}}svg", nsmap={None: svg_ns, "xlink": xlink})
    raiz.set("width", f"{mm(lienzo.width):.2f}mm")
    raiz.set("height", f"{mm(lienzo.height):.2f}mm")
    raiz.set("viewBox", f"0 0 {mm(lienzo.width):.3f} {mm(lienzo.height):.3f}")
    for nombre, prefijo, c, (x, y) in zip(nombres, ("Perfil", "Secciones"), cajas, posiciones):
        hijo = etree.parse(str(lp.EDITABLES / f"{nombre}.svg"),
                           etree.XMLParser(huge_tree=True)).getroot()
        sin_ids_repetidos(hijo, prefijo)
        k = mm(c[2] - c[0]) / pt(c[2] - c[0])                    # mm por pt
        grupo = etree.SubElement(raiz, f"{{{svg_ns}}}g", id=prefijo, transform=(
            f"matrix({k:.6f},0,0,{k:.6f},{mm(x) - pt(c[0]) * k:.4f},{mm(y) - pt(c[1]) * k:.4f})"))
        for el in list(hijo):
            if etree.QName(el).localname == "metadata":
                continue
            grupo.append(el)
        for fondo in grupo.xpath(".//*[@id=$i]/*[@id=$f]", i=f"{prefijo}_figure_1",
                                 f=f"{prefijo}_patch_1"):
            fondo.getparent().remove(fondo)
    etree.ElementTree(raiz).write(str(destino_svg), xml_declaration=True, encoding="UTF-8")
    return destino_png, destino_svg


def main() -> None:
    import sys

    if sys.argv[1:] in (["perfil_secciones"], ["cortes"]):
        # No toca las plantas de la memoria, que pueden venir de Affinity. Con "cortes" se
        # rehacen antes el perfil y las secciones.
        if sys.argv[1] == "cortes":
            guardar_figura(figura_perfil(), "perfil_realista", "fig_2_perfil_realista")
            guardar_figura(figura_secciones(), "secciones_realistas", "fig_3_secciones_realistas")
        print("Figura compuesta:", *figura_perfil_secciones())
        return
    guardar_figura(figura(), "planos_realistas", "fig_1_plantas_realista")
    if "perfil" in meta():
        guardar_figura(figura_perfil(), "perfil_realista", "fig_2_perfil_realista")
    if all(f"seccion_{c}" in meta() for c, _ in SECCIONES):
        guardar_figura(figura_secciones(), "secciones_realistas", "fig_3_secciones_realistas")
    print("Plantas y perfil realistas compuestos en", REALISTA, "y", lp.FIGURAS_MEMORIA)


if __name__ == "__main__":
    main()
