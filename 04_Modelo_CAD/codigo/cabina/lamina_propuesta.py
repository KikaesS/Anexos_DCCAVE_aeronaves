"""Láminas A4 de la propuesta de distribución interior (borrador, fuera de la memoria).

Compone tres láminas A4 a página completa a partir de las vistas renderizadas del
modelo ensamblado (render_propuesta_blender.py) y de la distribución de
distribucion.py:

- Lámina 1 (vertical): plantas de las tres cubiertas, proa arriba, con leyenda.
- Lámina 2 (apaisada): sección longitudinal, secciones transversales y axonometrías.
- Lámina 3 (vertical): diagramas de niveles de acceso y de circulación y evacuación.

Con --figuras (o FIGURA = True) se generan además versiones sin marco ni banda,
dimensionadas al bloque de texto de la memoria para insertarlas como figura a escala 1:1:
01_Memoria/figuras/11_fuselaje/fig_<n>_<nombre>.{png,svg}.

Los usos en MD-1 y MD-2 y las superficies por zona se recogen en una tabla de la
memoria (08_Notas_relevantes/propuesta_fuselaje_cabina.typ).

Salida: 04_Modelo_CAD/resultados/cabina/propuesta/lamina_<n>_<nombre>.{pdf,svg,png}.

Uso:
    python 04_Modelo_CAD/codigo/cabina/lamina_propuesta.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
from functools import lru_cache
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.patches import (Circle, FancyArrowPatch, Polygon,  # noqa: E402
                                Rectangle)

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

import af1_montaje as am  # noqa: E402
import shapely  # noqa: E402
import vectorial as vz  # noqa: E402
import distribucion as d  # noqa: E402

RENDER = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "render"
SALIDA = RAIZ / "03_Resultados" / "cabina" / "propuesta"
EDITABLES = RAIZ / "04_Editables" / "propuesta_cabina"
INFORME_CAD = RAIZ / "07_CAD" / "interior" / "informe_montaje_af1.json"

A4 = (297.0, 210.0)               # mm, apaisado; se inserta a página completa (escala 1:1)
A4_VERTICAL = (210.0, 297.0)      # mm

# Versión figura: sin marco ni banda, al tamaño del bloque de texto de la memoria
# (A4 con márgenes 35/20/25/25 mm: 155 x 247 mm; se reserva sitio para el pie).
FIGURA = False
FIG_VERTICAL = (155.0, 230.0)
FIG_SECCIONES = (242.0, 118.0)    # página apaisada: 297 - 55 mm de anchura
FIG_AXONOMETRIAS = (242.0, 60.0)
FIGURAS_MEMORIA = RAIZ / "01_Memoria" / "figuras" / "11_fuselaje"
MARGEN = 10.0
BANDA = 26.0                      # banda vertical de identificación a la derecha
MEMORIA = RAIZ / "01_Memoria"
LOGO_UNIV = MEMORIA / "Logotipo_Universidade_de_Vigo.png"
LOGO_ESCUELA = MEMORIA / "logo_eae.jpeg"

# Identificación de la memoria (main_informe_*.typ)
SIGLAS_TITULACION = "MUIA"
SIGLAS_ASIGNATURA = "DCCAVE"
ASIGNATURA = "Diseño, cálculo y certificación de aeronaves y vehículos espaciales"
TITULO_PROYECTO = "Diseño conceptual de un avión presidencial superviviente"

# Cuerpos de letra en pt a tamaño de impresión (memoria: texto 11 pt, tablas 10 pt)
FUENTE = "Times New Roman"
FS_MIN = 7.0                      # cotas, escalas y notas
FS_TXT = 8.0                      # leyendas y tablas
FS_ETQ = 8.0                      # rótulos dentro del dibujo
FS_TIT = 9.5                      # títulos de bloque

# ---------------------------------------------------------------------------
# Identidad gráfica
# ---------------------------------------------------------------------------
TINTA = "#262626"
GRIS_TX = "#5a5a5a"
GRIS_LN = "#9a9a9a"
GRIS_FONDO = "#f3f2ef"
ACENTO = "#5fbe1c"                # verde de la memoria

COLOR_AREA = {
    d.Area.EJECUTIVA: "#c9a66b",
    d.Area.CONFERENCIAS: "#e2cf9f",
    d.Area.ESTADO_MAYOR: "#7f9db5",
    d.Area.COMUNICACIONES: "#a8bfd1",
    d.Area.MEDICA: "#d8a39e",
    d.Area.SEGURIDAD: "#b8b585",
    d.Area.PRENSA: "#b7a6c8",
    d.Area.DESCANSO: "#9fc0a6",
    d.Area.VUELO: "#a3a3a3",
    d.Area.SERVICIO: "#d9d6d0",
    d.Area.PUERTA: "#ffffff",
    d.Area.EQUIPOS: "#6f9088",
    d.Area.CARGA: "#c6c1b6",
    d.Area.NO_UTIL: "#ebe9e5",
}

COLOR_GRUPO = {
    "RF-01": "#c9a66b", "RF-02": "#8c8c8c", "RF-03": "#7f9db5",
    "RF-04": "#b8b585", "RF-05": "#b7a6c8",
}
NOMBRE_GRUPO = {
    "RF-01": "Autoridad presidencial y delegación",
    "RF-02": "Tripulación de vuelo y de cabina",
    "RF-03": "Estado mayor y operadores C3",
    "RF-04": "Seguridad y personal sanitario",
    "RF-05": "Prensa y acompañantes",
}


def estilo() -> None:
    plt.rcParams.update({
        "font.family": [FUENTE, "DejaVu Serif"],
        "font.size": FS_TXT,
        "mathtext.fontset": "stix",
        "text.color": TINTA,
        "axes.edgecolor": TINTA,
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
        "savefig.dpi": 300,
        "lines.solid_capstyle": "butt",
    })


# ---------------------------------------------------------------------------
# Utilidades de maquetación en milímetros
# ---------------------------------------------------------------------------
def pagina(fig) -> tuple[float, float]:
    """Anchura y altura de la página en mm."""
    w, h = fig.get_size_inches() * 25.4
    return float(w), float(h)


def ax_mm(fig, x: float, y: float, w: float, h: float, **kw) -> plt.Axes:
    """Ejes con origen inferior izquierdo en (x, y) mm desde la esquina inferior izquierda."""
    pw, ph = pagina(fig)
    ax = fig.add_axes((x / pw, y / ph, w / pw, h / ph), **kw)
    ax.set_axis_off()
    return ax


def caja(fig) -> tuple[float, float, float, float]:
    """Área de dibujo (x0, x1, y0, y1) en mm.

    En la lámina queda dentro del marco y a la izquierda de la banda. En la figura ocupa
    toda la página; y1 sobresale 2.5 mm para que el primer rótulo quede enrasado arriba.
    """
    pw, ph = pagina(fig)
    if FIGURA:
        return 0.5, pw - 0.5, 0.5, ph + 2.5
    return MARGEN + 2, pw - MARGEN / 2 - BANDA - 4, MARGEN, ph - MARGEN


def lamina(numero: int, total: int, titulo: str, subtitulo: str, vertical: bool = False,
           figura: tuple[float, float] | None = None) -> tuple[plt.Figure, plt.Axes]:
    if FIGURA:
        pw, ph = figura or (FIG_VERTICAL if vertical else FIG_SECCIONES)
    else:
        pw, ph = A4_VERTICAL if vertical else A4
    fig = plt.figure(figsize=(pw / 25.4, ph / 25.4))
    papel = ax_mm(fig, 0, 0, pw, ph)
    papel.set_gid("Marco_y_rotulos")
    papel.set_xlim(0, pw)
    papel.set_ylim(0, ph)
    if FIGURA:
        return fig, papel
    # Marco fino
    y_inf, y_sup = MARGEN / 2, ph - MARGEN / 2
    papel.add_patch(Rectangle((MARGEN / 2, y_inf), pw - MARGEN, y_sup - y_inf,
                              fc="none", ec=TINTA, lw=0.4))
    banda_identificacion(fig, papel, numero, total, titulo, subtitulo)
    return fig, papel


def banda_identificacion(fig, papel, numero: int, total: int, titulo: str,
                         subtitulo: str) -> None:
    """Banda lateral con la identificación de la asignatura, como la cabecera de la memoria.

    Texto girado 90°, legible desde el borde derecho de la página: titulación y asignatura
    sobre un filete, título del proyecto, título de la lámina y número; logotipos arriba.
    """
    pw, ph = pagina(fig)
    y_inf, y_sup = MARGEN / 2, ph - MARGEN / 2
    xb = pw - MARGEN / 2 - BANDA
    gid = "Banda/"
    papel.plot([xb, xb], [y_inf, y_sup], color=TINTA, lw=0.4, gid=gid + "borde")
    papel.add_patch(Rectangle((xb, y_inf), 1.2, y_sup - y_inf, fc=ACENTO, ec="none",
                              gid=gid + "acento"))

    # Logotipos de la universidad y de la escuela
    esc = plt.imread(LOGO_ESCUELA)
    w_esc = 14.0
    h_esc = w_esc * esc.shape[0] / esc.shape[1]
    xc = xb + 1.2 + (BANDA - 1.2) / 2
    ax = ax_mm(fig, xc - w_esc / 2, y_sup - 4 - h_esc, w_esc, h_esc)
    ax.imshow(esc, interpolation="lanczos").set_gid(gid + "logo_escuela")
    uni = plt.imread(LOGO_UNIV)
    if uni.shape[2] == 4:                       # composición sobre blanco: sin halos al reducir
        uni = uni[..., :3] * uni[..., 3:] + (1.0 - uni[..., 3:])
    uni = np.rot90(uni)
    l_uni = 28.0
    t_uni = l_uni * uni.shape[1] / uni.shape[0]
    ax = ax_mm(fig, xc - t_uni / 2, y_sup - 10 - h_esc - l_uni, t_uni, l_uni)
    ax.imshow(uni, interpolation="lanczos").set_gid(gid + "logo_universidad")
    y_logos = y_sup - 10 - h_esc - l_uni

    # Número de lámina
    papel.text(xc, y_inf + 9, f"{numero}/{total}", ha="center", va="center", fontsize=15,
               gid=gid + "numero")
    papel.text(xc, y_inf + 17, "LÁMINA", ha="center", va="center", fontsize=FS_MIN,
               color=GRIS_TX, gid=gid + "lamina")
    papel.plot([xb + 3, xb + BANDA - 2], [y_inf + 21, y_inf + 21], color=TINTA, lw=0.4)

    # Cabecera girada: «MUIA | DCCAVE», filete y título del proyecto (estilo de la memoria)
    y0 = y_inf + 26
    t1 = papel.text(xb + 6.0, y0, f"{SIGLAS_TITULACION} | {ASIGNATURA} ({SIGLAS_ASIGNATURA})",
                    rotation=90, ha="center", va="bottom", fontsize=FS_TXT, gid=gid + "asignatura")
    t2 = papel.text(xb + 10.6, y0, TITULO_PROYECTO, rotation=90, ha="center", va="bottom",
                    fontsize=FS_TXT, gid=gid + "proyecto")
    rend = fig.canvas.get_renderer()
    largo = max(t.get_window_extent(rend).height for t in (t1, t2)) * 25.4 / fig.dpi
    papel.plot([xb + 8.0, xb + 8.0], [y0, y0 + largo], color=TINTA, lw=0.4)
    # Título y descripción de la lámina
    papel.text(xb + 16.6, y0, titulo.upper(), rotation=90, ha="center", va="bottom",
               fontsize=FS_TIT + 0.5, gid=gid + "titulo")
    papel.text(xb + 21.4, y0, subtitulo, rotation=90, ha="center", va="bottom",
               fontsize=FS_TXT, style="italic", color="#555555", gid=gid + "subtitulo")
    for t in (t1, t2):
        h = t.get_window_extent(rend).height * 25.4 / fig.dpi
        if y0 + h > y_logos - 3:
            raise ValueError(f"La banda no admite el texto «{t.get_text()}»")


def rotulo(papel, x: float, y: float, texto: str, sub: str | None = None,
           ancho: float | None = None) -> None:
    """Título de bloque en versalitas con filete inferior."""
    papel.text(x, y, texto.upper(), ha="left", va="bottom", fontsize=FS_TIT, color=TINTA)
    if ancho:
        papel.plot([x, x + ancho], [y - 1.0, y - 1.0], color=TINTA, lw=0.4)
    if sub:
        papel.text(x, y - 4.6, sub, ha="left", va="bottom", fontsize=FS_TXT, color=GRIS_TX)


def escala_grafica(papel, x: float, y: float, mm_m: float, largo_m: int = 10,
                   paso: int = 2) -> float:
    """Escala gráfica; devuelve la abscisa final del rótulo «m»."""
    for i in range(0, largo_m, paso):
        c = TINTA if (i // paso) % 2 == 0 else "white"
        papel.add_patch(Rectangle((x + i * mm_m, y), paso * mm_m, 1.3, fc=c, ec=TINTA, lw=0.3))
    for i in range(0, largo_m + 1, paso):
        papel.text(x + i * mm_m, y + 2.0, f"{i}", ha="center", va="bottom", fontsize=FS_MIN)
    papel.text(x + largo_m * mm_m + 2, y + 0.65, "m", ha="left", va="center", fontsize=FS_MIN)
    return x + largo_m * mm_m + 5


def flecha_proa(papel, x: float, y: float) -> None:
    papel.add_patch(FancyArrowPatch((x + 12, y), (x, y), arrowstyle="-|>", mutation_scale=8,
                                    lw=0.6, color=TINTA))
    papel.text(x + 14, y, "PROA", ha="left", va="center", fontsize=FS_TXT)


# ---------------------------------------------------------------------------
# Datos de vistas y zonas
# ---------------------------------------------------------------------------
META = json.loads((RENDER / "vistas.json").read_text(encoding="utf-8"))
INFORME = json.loads(INFORME_CAD.read_text(encoding="utf-8")) if INFORME_CAD.exists() else {}
COTAS = INFORME.get("cotas", {})
Z_SUELO = {"superior": COTAS.get("z_suelo_superior", 2.85),
           "principal": COTAS.get("z_suelo_principal", 0.275),
           "inferior": COTAS.get("z_suelo_inferior", -1.80)}
Z_TECHO_PRINCIPAL = COTAS.get("z_techo_principal", 2.806)
R_FACHADA = COTAS.get("fachada_salas", d.SEMIANCHO_CABINA_M - d.ANCHO_PASILLO_M)


def sb(s_doc) -> float | np.ndarray:
    """Estación del documento -> estación del modelo (la de las vistas)."""
    return am.doc_a_base(s_doc) if np.ndim(s_doc) else float(am.doc_a_base(s_doc))


def vista(clave: str) -> tuple[np.ndarray, list[float], dict[str, np.ndarray]]:
    m = META[clave]
    img = plt.imread(RENDER / m["archivo"])
    ruta = RENDER / f"{clave}_corte.npz"
    cortes = dict(np.load(ruta)) if ruta.exists() else {}
    return img, m["extent"], cortes


def numeracion() -> dict[str, int]:
    """Número de cada zona en las láminas: principal, superior e inferior."""
    orden = ([z for z in d.zonas_de(d.Cubierta.PRINCIPAL) if z.area is not d.Area.PUERTA]
             + d.zonas_de(d.Cubierta.SUPERIOR) + d.zonas_de(d.Cubierta.INFERIOR))
    return {z.nombre: i + 1 for i, z in enumerate(orden)}


NUM = numeracion()
CUB = {"superior": d.Cubierta.SUPERIOR, "principal": d.Cubierta.PRINCIPAL,
       "inferior": d.Cubierta.INFERIOR}


def limites_cad(cub: str) -> list[tuple[float, float]]:
    lim = INFORME.get("limites_cubierta_s_doc", {})
    if cub == "inferior":
        return [tuple(lim.get(k, (0, 0))) for k in ("inferior_proa", "inferior_popa")] or []
    return [tuple(lim.get(cub, d.LIMITES_CUBIERTA[CUB[cub]]))]


# ---------------------------------------------------------------------------
# Dibujo vectorial de vistas
# ---------------------------------------------------------------------------
RELLENO = {
    "planta": {"suelo": "#f1eee8", "mueble": "#ffffff", "muro": "#e4e3e0", "piel": "#f2f2f3",
               "vidrio": "#cfdbe1", "puerta": "#dcdcdc", "escalera": "#ffffff",
               "techo": "#f4f4f4"},
    "seccion": {"suelo": "#dedad3", "mueble": "#ffffff", "muro": "#ebeae7", "piel": "#e2e3e5",
                "vidrio": "#cfdbe1", "puerta": "#dcdcdc", "escalera": "#ffffff",
                "techo": "#f2f2f2"},
}
LINEA_CONTORNO = "#3c3c3c"
LINEA_ARISTA = "#6e6e6e"
CIERRE_VENTANAS = 0.2        # m; los cortes de muro y piel se cierran sobre las ventanas
DIBUJAR_ARISTAS = False      # solo contornos: dibujo más limpio y archivos más ligeros


def _parche(geom, **kw):
    from shapely.plotting import patch_from_polygon

    return patch_from_polygon(geom, **kw)


def _vista_vectorial(clave: str):
    if clave.startswith("planta_"):
        return vz.vista_planta(clave.removeprefix("planta_"))
    if clave == "seccion_longitudinal":
        return vz.vista_longitudinal()
    x = vz.geometria()[2] - META[clave]["s_base"]
    return vz.vista_transversal(clave, x)


def objetos_vista(clave: str):
    return vz.proyectar_cache(_vista_vectorial(clave))


def dibujar_modelo(ax, clave: str, tipo: str, apagada: bool = False, zonas=None,
                   filtro=None, capa: str = "Modelo") -> None:
    """Dibuja la vista vectorial: rellenos por orden de pintor, aristas y poché de corte.

    zonas: lista de (nombre, polígono shapely, color, alfa) que se pinta sobre los suelos
    y bajo el resto de objetos.
    """
    obs = objetos_vista(clave)
    if filtro is not None:
        obs = [o for o in obs if filtro(o)]
    if tipo == "planta":
        # La escala del descanso es una lámina vista de canto: se representa en sección
        obs = [o for o in obs if "Ladder" not in o.nombre]
    rell = RELLENO[tipo]
    lc = "#b9b9b9" if apagada else LINEA_CONTORNO
    la = "#d0d0d0" if apagada else LINEA_ARISTA
    lw_c, lw_a = (0.15, 0.08) if apagada else (0.22, 0.1)
    n = len(obs)
    for i, o in enumerate(obs):
        # La piel es el fondo de toda vista (se ve desde dentro); después, suelos y resto
        base = {"piel": 1.0, "suelo": 2.0}.get(o.cat, 4.0)
        zo = base + i / max(n, 1)
        nombre = o.nombre.replace(" ", "_")
        if o.contorno is not None:
            fc = rell.get(o.cat, "#eeeeee")
            if apagada:
                fc = "#ffffff" if o.cat != "piel" else "#f3f3f3"
            geom = o.contorno
            if tipo == "planta" and o.cat == "suelo":
                geom = suelo_hasta_corte(geom, clave)
            if tipo == "planta" and o.cat in ("suelo", "muro", "puerta", "escalera", "mueble"):
                geom = recortar_interior(geom, clave, holgura=0.0 if o.cat == "suelo"
                                         else HOLGURA_CORTE)
                if geom is None:
                    continue
            if tipo == "planta" and o.cat == "piel":
                # Ventanas y huecos del tren vistos desde arriba: silueta llena
                # Con la sección por el plano de corte: los pozos del tren dejan la piel
                # abierta por debajo del corte
                seccion = vz.contorno_cerrado(o.corte)
                if seccion is not None:
                    geom = geom.union(seccion)
                geom = vz.envolvente_longitudinal(geom) or geom
            elif tipo == "seccion" and o.cat == "mueble":
                geom = forma_simple(geom)
            elif tipo == "seccion" and o.cat == "piel":
                # En sección, la piel se rellena hasta su corte: sin contornos de fondo
                geom = vz.contorno_cerrado(o.corte) or geom
            pa = _parche(geom, fc=fc, ec=lc, lw=lw_c if o.cat != "piel" else lw_c * 1.6,
                         zorder=zo)
            pa.set_gid(f"{'Suelo' if o.cat == 'suelo' else capa}/{nombre}")
            ax.add_patch(pa)
        if DIBUJAR_ARISTAS and len(o.aristas) and o.cat != "suelo":
            col = LineCollection(o.aristas, colors=la, linewidths=lw_a, zorder=zo + 1e-6)
            col.set_gid(f"{capa}/{nombre}_aristas")
            ax.add_collection(col)
    for nombre, geom, color, alfa in zonas or []:
        if geom is None or geom.is_empty:
            continue
        pa = _parche(geom, fc=color, ec="none", alpha=alfa, zorder=3.0)
        pa.set_gid(f"Zonas/{nombre.replace(' ', '_')}")
        ax.add_patch(pa)
    # Poché de los elementos cortados por el plano de la vista
    color = "#9a9a9a" if apagada else TINTA
    if tipo == "planta":
        perimetro = perimetro_planta(clave)
        if perimetro is not None:
            pa = _parche(perimetro, fc=color, ec=color, lw=0.15, zorder=8)
            pa.set_gid("Corte/panel_lateral")
            ax.add_patch(pa)
    for o in obs:
        if len(o.corte) == 0:
            continue
        nombre = o.nombre.replace(" ", "_")
        if tipo == "planta" and o.cat in ("mueble", "escalera") and "Bulkhead" not in o.nombre:
            continue    # en planta, el mueble cortado ya se lee por su silueta
        if tipo == "planta" and o.cat == "muro" and "Sidewall" in o.nombre:
            continue    # el panel lateral se dibuja como perímetro continuo
        if limite_popa(clave) is not None and o.cat == "piel":
            continue    # cubierta superior: el perímetro de la cabina ya la delimita
        poche = vz.poche_piel(o.corte) if o.cat == "piel" else None
        if poche is not None and tipo == "planta":
            # En planta se conservan los huecos de las puertas: banda solo donde hay corte
            tramos = shapely.union_all(shapely.linestrings(o.corte)).buffer(0.1)
            poche = poche.intersection(tramos)
        if poche is None:
            poche = vz.poligonos_corte(o.corte, cierre=CIERRE_VENTANAS
                                       if o.cat in ("muro", "piel") else 0.0)
        if poche is not None and tipo == "planta" and o.cat != "piel":
            poche = recortar_interior(poche, clave, holgura=HOLGURA_CORTE)
        if poche is not None and o.cat in ("mueble", "escalera") and "Bulkhead" not in o.nombre:
            # Mueble cortado: contorno simple de la pieza, sin macizar en negro
            pieza = forma_simple(vz.sin_huecos(poche))
            pa = _parche(pieza, fc="#ffffff", ec=color, lw=0.35, zorder=7.5)
            pa.set_gid(f"Corte/{nombre}")
            ax.add_patch(pa)
        elif poche is not None:
            pa = _parche(poche, fc=color, ec=color, lw=0.15, zorder=8)
            pa.set_gid(f"Corte/{nombre}")
            ax.add_patch(pa)
        else:
            lw = 0.9 if o.cat in ("piel", "muro", "suelo") else 0.35
            col = LineCollection(o.corte, colors=color, linewidths=lw * (0.6 if apagada else 1),
                                 zorder=8, capstyle="round")
            col.set_gid(f"Corte/{nombre}")
            ax.add_collection(col)


@lru_cache(maxsize=None)
def interior_planta(clave: str):
    """Interior de la cabina en planta: lo que encierran los cortes de piel y paneles."""
    segs = segmentos_perimetro(clave, con_mamparo_popa=True)
    return vz.interior_corte(segs) if len(segs) else None


def segmentos_perimetro(clave: str, con_mamparo_popa: bool = False) -> np.ndarray:
    """Cortes de piel y paneles laterales que delimitan la cubierta en planta.

    En la cubierta superior se descarta la piel a popa de su mamparo (el plano de corte
    atraviesa allí el techo de la cubierta principal) y se añade ese mamparo para
    cerrar el recinto.
    """
    popa = limite_popa(clave)
    segs = []
    for o in objetos_vista(clave):
        if not len(o.corte):
            continue
        c = o.corte
        if o.cat == "piel":
            if popa is not None:
                c = c[c[:, :, 0].max(axis=1) <= popa + 1e-3]
        elif not (o.cat == "muro" and ("Sidewall" in o.nombre or (
                con_mamparo_popa and popa is not None and "Bulkhead_Aft" in o.nombre))):
            continue
        if len(c):
            segs.append(c)
    return np.concatenate(segs) if segs else np.zeros((0, 2, 2))


HOLGURA_CORTE = 0.0         # m; los muros cortados terminan en la línea del panel
GROSOR_PANEL = 0.05         # m; grosor de la línea del panel lateral en planta
ALCANCE_PANEL = 0.15        # m; distancia al corte real dentro de la que se dibuja el panel


def perimetro_planta(clave: str):
    """Panel lateral en planta: borde del interior, continuo hasta el mamparo de popa.

    Sustituye a los cortes de los paneles del CAD, que terminan antes que la cubierta o
    se superponen al corte de la piel. Solo se dibuja donde hay corte real cerca, de
    modo que los huecos de las puertas de salida quedan abiertos.
    """
    interior = interior_planta(clave)
    if interior is None:
        return None
    segs = [o.corte for o in objetos_vista(clave) if len(o.corte)
            and o.cat == "muro" and ("Sidewall" in o.nombre or (
                limite_popa(clave) is not None and "Bulkhead_Aft" in o.nombre))]
    if not segs:
        return None
    cerca = shapely.union_all(shapely.linestrings(np.concatenate(segs))).buffer(ALCANCE_PANEL)
    banda = interior.boundary.buffer(0.5 * GROSOR_PANEL, cap_style="flat",
                                     join_style="mitre").intersection(cerca)
    popa = limite_popa(clave)
    if popa is not None:
        banda = banda.intersection(shapely.box(-100, -10, popa, 10))
    return None if banda.is_empty else banda


def recortar_interior(geom, clave: str, holgura: float = 0.0):
    """Recorta suelos, zonas y muros al interior del corte: nada asoma fuera del panel."""
    interior = interior_planta(clave) if clave.startswith("planta_") else None
    if geom is None or interior is None:
        return geom
    if holgura:
        interior = interior.buffer(holgura, join_style="mitre")
    popa = limite_popa(clave)
    u0, _, u1, _ = geom.bounds
    if u1 - u0 < 0.5:
        # Mamparo transversal: se recorta a la anchura interior en su estación, sin
        # perder su espesor aunque coincida con el extremo del recinto
        corte = interior.intersection(shapely.LineString([(0.5 * (u0 + u1), -10),
                                                          (0.5 * (u0 + u1), 10)]))
        if corte.is_empty:
            return None
        _, v0, _, v1 = corte.bounds
        r = geom.intersection(shapely.box(u0 - 1, v0, u1 + 1, v1))
        return None if r.is_empty else r
    if popa is not None:
        interior = interior.intersection(shapely.box(-100, -10, popa, 10))
    r = geom.intersection(interior)
    return None if r.is_empty else r


TAMANO_PIEZA_UNICA = 2.5   # m; piezas menores se dibujan con una sola envolvente


def forma_simple(geom):
    """Envolvente convexa de cada parte de un mueble en sección.

    Los asientos del modelo simplificado son pilas de prismas: su perfil escalonado no
    aporta información y la envolvente conserva el tamaño y la orientación.
    """
    if geom is None or geom.is_empty:
        return None
    u0, v0, u1, v1 = geom.bounds
    if max(u1 - u0, v1 - v0) <= TAMANO_PIEZA_UNICA:
        return geom.convex_hull      # asiento o mueble pequeño: una sola forma
    partes = [p.convex_hull for p in shapely.get_parts(geom) if not p.is_empty]
    return shapely.union_all(partes) if partes else None


def suelo_hasta_corte(geom, clave: str):
    """Suelo en planta hasta la línea de corte del panel lateral.

    Donde el fuselaje se estrecha, el suelo real queda por dentro del corte y dejaría
    una franja y una línea curva sin significado entre ambos.
    """
    interior = interior_planta(clave)
    if geom is None or interior is None:
        return geom
    # Por partes: entre dos suelos separados (pozos del tren, caja del ala) no hay suelo
    partes = []
    for p in shapely.get_parts(geom):
        u0, _, u1, _ = p.bounds
        partes += [p, interior.intersection(shapely.box(u0, -10, u1, 10))]
    return shapely.union_all(partes)


def limite_popa(clave: str) -> float | None:
    """Estación del mamparo de popa de la cubierta superior (fin de su planta)."""
    if clave != "planta_superior":
        return None
    for o in objetos_vista(clave):
        if o.nombre == "UD_Bulkhead_Aft" and len(o.corte):
            return float(o.corte[..., 0].max())
    return None


def suelo_planta(cub: str):
    clave = f"planta_{cub}"
    obs = objetos_vista(clave)
    partes = [o.contorno for o in obs if o.cat == "suelo" and o.cubierta == cub
              and o.contorno is not None]
    if not partes:
        return None
    return recortar_interior(suelo_hasta_corte(shapely.union_all(partes), clave), clave)


# m; distancia máxima para llevar un límite de zona al mamparo del CAD. En la cubierta
# inferior absorbe el redondeo a 0.1 m de las estaciones de distribucion.py.
AJUSTE_MAMPARO_M = {"superior": 0.0, "principal": 0.0, "inferior": 0.3}


@lru_cache(maxsize=None)
def mamparos(cub: str) -> tuple[float, ...]:
    """Estaciones (m, modelo) de los mamparos transversales de la cubierta en el CAD."""
    res = []
    for o in objetos_vista(f"planta_{cub}"):
        if not re.search(r"Bulkhead|Partition", o.nombre) or o.nombre.endswith("_Doors"):
            continue
        geom = o.contorno if o.contorno is not None else None
        if geom is None and len(o.corte):
            geom = shapely.MultiPoint(o.corte.reshape(-1, 2))
        if geom is None:
            continue
        u0, v0, u1, v1 = geom.bounds
        if u1 - u0 < 0.3 and v1 - v0 > 1.0:        # placa transversal
            res.append(0.5 * (u0 + u1))
    return tuple(sorted(res))


def limites_zona(cub: str, z) -> tuple[float, float]:
    """Límites de la zona en el modelo, ajustados al mamparo del CAD más próximo."""
    def ajustar(u: float) -> float:
        cerca = [m for m in mamparos(cub) if abs(m - u) <= AJUSTE_MAMPARO_M[cub]]
        return min(cerca, key=lambda m: abs(m - u)) if cerca else u
    return ajustar(sb(z.x0)), ajustar(sb(z.x1))


def zonas_planta(cub: str, color_de=None, mostrar_pasillos: bool = True):
    """Polígonos de zona: suelo de la cubierta recortado por la zona y sin pasillos."""
    suelo = suelo_planta(cub)
    if suelo is None:
        return []
    resultado = []
    for z in d.zonas_de(CUB[cub]):
        if z.area is d.Area.PUERTA:
            continue
        if color_de is None:
            col = COLOR_AREA[z.area]
            a = 0.70 if z.area not in (d.Area.SERVICIO, d.Area.NO_UTIL) else 0.5
        else:
            r = color_de(z)
            if r is None:
                continue
            col, a = r
        u0, u1 = limites_zona(cub, z)
        g = suelo.intersection(shapely.box(u0, -5, u1, 5))
        if cub == "principal" and mostrar_pasillos:
            x0, x1 = sb(d.X_PASILLOS[0]), sb(d.X_PASILLOS[1])
            g = g.difference(shapely.box(x0, R_FACHADA, x1, 5))
            g = g.difference(shapely.box(x0, -5, x1, -R_FACHADA))
        resultado.append((z.nombre, g, col, a))
    return resultado


def numero(ax, x: float, y: float, n: int, r: float = 0.62, fs: float = FS_MIN) -> None:
    c = Circle((x, y), r, fc="white", ec=TINTA, lw=0.45, zorder=9)
    c.set_gid(f"Anotaciones/zona_{n}")
    ax.add_patch(c)
    ax.text(x, y, f"{n}", ha="center", va="center", fontsize=fs, zorder=10)


def dibujar_planta(ax, cub: str, s_lim=(0.0, 68.0), numerar: bool = True,
                   tinte: bool = True, apagada: bool = False, zonas=None) -> None:
    clave = f"planta_{cub}"
    ext = META[clave]["extent"]
    if zonas is None and tinte and not apagada:
        zonas = zonas_planta(cub)
    dibujar_modelo(ax, clave, "planta", apagada=apagada, zonas=zonas)
    if cub == "inferior" and not apagada:
        for z in d.zonas_de(CUB[cub]):
            if z.area is d.Area.NO_UTIL:
                u0, u1 = limites_zona(cub, z)
                h = Rectangle((u0, -2.3), u1 - u0, 4.6, fc="none",
                              ec=GRIS_LN, lw=0.0, hatch="//////", zorder=3.5)
                h.set_gid(f"Zonas/rayado_{NUM[z.nombre]}")
                ax.add_patch(h)
    if numerar:
        yv = {"superior": 1.15, "principal": 1.65, "inferior": 1.55}[cub]
        for z in d.zonas_de(CUB[cub]):
            if z.area is d.Area.PUERTA:
                continue
            numero(ax, 0.5 * sum(limites_zona(cub, z)), yv, NUM[z.nombre])
    ax.set_xlim(*s_lim)
    ax.set_ylim(ext[2], ext[3])
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_gid(f"Planta_{cub}")


def puerta_superior() -> dict | None:
    """Cotas de la salida de la cubierta superior del informe de montaje del CAD."""
    return INFORME.get("puerta_superior")


def marcas_salida_superior(ax, v: float = 2.05) -> None:
    """Hueco de la salida superior a ambas bandas y rótulo PS a estribor (planta girada)."""
    p = puerta_superior()
    if not p:
        return
    s0, s1 = p["s_borde_delantero_interior"], p["s_borde_trasero_interior"]
    for sgn in (1, -1):
        ax.add_patch(Rectangle((s0, sgn * v - 0.12), s1 - s0, 0.24, fc=ACENTO, ec="none",
                               zorder=9, gid="Anotaciones/salida_superior"))
    ax.text(p["s_centro"], v + 0.4, "PS", ha="left", va="center", fontsize=FS_MIN, zorder=9)


def marcas_puertas(ax, v: float = -3.6, girada: bool = False) -> None:
    """Marca y rótulo de las puertas P1 a P5 a babor de la planta.

    Con la planta girada (proa arriba) el rótulo queda a la izquierda de la marca.
    """
    for i, s_mod in enumerate(am.estaciones_puertas_base()):
        ax.plot([s_mod, s_mod], [v + 0.25, v + 0.6], color=TINTA, lw=0.4, zorder=8)
        if girada:
            ax.text(s_mod, v + 0.1, f"P{i + 1}", ha="right", va="center", fontsize=FS_MIN,
                    zorder=8)
        else:
            ax.text(s_mod, v, f"P{i + 1}", ha="center", va="top", fontsize=FS_MIN, zorder=8)


def marca_seccion(ax, s: float, letra: str, v_ext: float = 4.0,
                  girada: bool = False) -> None:
    ax.plot([s, s], [-v_ext + 0.2, v_ext - 0.2], color=TINTA, lw=0.35, ls=(0, (6, 2, 1, 2)),
            zorder=8)
    for v in (-v_ext + 0.25, v_ext - 0.25):
        ax.add_patch(FancyArrowPatch((s, v), (s + 1.0, v), arrowstyle="-|>",
                                     mutation_scale=5, lw=0.45, color=TINTA, zorder=9))
        if girada:
            ax.text(s - 0.3, v, letra, ha="center", va="bottom", fontsize=FS_ETQ, zorder=9)
        else:
            ax.text(s - 0.35, v, letra, ha="right", va="center", fontsize=FS_ETQ, zorder=9)


def girar_planta(ax, s_lim, v_lim) -> None:
    """Gira la planta 90° en sentido horario: proa arriba y estribor a la derecha.

    Se aplica después de dibujar: (s, v) -> (v, -s). Los textos conservan la
    orientación horizontal; solo se desplaza su punto de anclaje.
    """
    from matplotlib.text import Annotation
    from matplotlib.transforms import Affine2D

    giro = Affine2D(np.array([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]))
    t = giro + ax.transData
    for a in [*ax.patches, *ax.lines, *ax.collections, *ax.images]:
        a.set_transform(t)
    for a in ax.texts:
        if isinstance(a, Annotation):
            a.xy = tuple(giro.transform(a.xy))
            a.xyann = tuple(giro.transform(a.xyann))
        else:
            a.set_transform(t)
    ax.set_xlim(*v_lim)
    ax.set_ylim(-s_lim[1], -s_lim[0])
    ax.set_aspect("equal")


def persona(ax, x: float, z: float, h: float = 1.75, color: str = "#8e8e8e",
            z_orden: int = 8) -> None:
    """Silueta humana esquemática de altura h apoyada en (x, z)."""
    k = h / 1.75
    cabeza = Circle((x, z + 1.62 * k), 0.11 * k, fc=color, ec="none", zorder=z_orden)
    cuerpo = Polygon([[x - 0.19 * k, z + 1.46 * k], [x + 0.19 * k, z + 1.46 * k],
                      [x + 0.15 * k, z + 0.86 * k], [x + 0.12 * k, z],
                      [x + 0.02 * k, z], [x, z + 0.8 * k], [x - 0.02 * k, z],
                      [x - 0.12 * k, z], [x - 0.15 * k, z + 0.86 * k]],
                     closed=True, fc=color, ec="none", zorder=z_orden)
    ax.add_patch(cabeza)
    ax.add_patch(cuerpo)


def cota(ax, p0, p1, texto: str, desplazamiento=(0.0, 0.0), fs: float = FS_MIN,
         vertical: bool = False) -> None:
    ax.annotate("", p1, p0, arrowprops=dict(arrowstyle="<|-|>", lw=0.35, color=TINTA,
                                            mutation_scale=3.5, shrinkA=0, shrinkB=0),
                zorder=11)
    xm = 0.5 * (p0[0] + p1[0]) + desplazamiento[0]
    ym = 0.5 * (p0[1] + p1[1]) + desplazamiento[1]
    ax.text(xm, ym, texto, ha="center", va="center", fontsize=fs, rotation=90 if vertical else 0,
            zorder=11, bbox=dict(fc="white", ec="none", pad=0.4))


def nivel(ax, x: float, z: float, texto: str, lado: str = "derecha") -> None:
    """Marca de nivel arquitectónica: triángulo y cota."""
    dx = 0.45
    tri = Polygon([[x, z], [x - 0.22, z + 0.3], [x + 0.22, z + 0.3]], closed=True,
                  fc="white", ec=TINTA, lw=0.4, zorder=12)
    ax.add_patch(tri)
    ax.plot([x - 0.7, x + 2.6] if lado == "derecha" else [x - 2.6, x + 0.7], [z, z],
            color=TINTA, lw=0.35, zorder=12)
    ax.text(x + dx if lado == "derecha" else x - dx, z + 0.12, texto, fontsize=FS_MIN,
            ha="left" if lado == "derecha" else "right", va="bottom", zorder=12)


# ---------------------------------------------------------------------------
# Lámina 1: plantas
# ---------------------------------------------------------------------------
S_LIM_PLANTAS = (-1.8, 66.5)


def ancho_util(fig) -> tuple[float, float]:
    """Abscisa inicial y anchura del área de dibujo, a la izquierda de la banda."""
    x0, x1, _, _ = caja(fig)
    return x0, x1 - x0


ESPACIO_FIJO = " "                 # impide el corte entre valor y unidad


def texto_ajustado(texto: str, ancho_mm: float, fs: float) -> str:
    """Parte el texto en líneas que caben en ancho_mm con Times a fs pt (estimación)."""
    import textwrap

    mm_caracter = 0.48 * fs * 25.4 / 72          # anchura media de carácter de Times
    lineas = textwrap.wrap(texto, max(int(ancho_mm / mm_caracter), 10), break_on_hyphens=False)
    return "\n".join(lineas).replace(ESPACIO_FIJO, " ")


def escala_vertical(papel, x: float, y: float, mm_m: float, largo_m: int = 10,
                    paso: int = 2) -> None:
    """Escala gráfica vertical con origen arriba en (x, y)."""
    for i in range(0, largo_m, paso):
        c = TINTA if (i // paso) % 2 == 0 else "white"
        papel.add_patch(Rectangle((x, y - (i + paso) * mm_m), 1.3, paso * mm_m, fc=c, ec=TINTA,
                                  lw=0.3))
    for i in range(0, largo_m + 1, paso):
        papel.text(x + 2.4, y - i * mm_m, f"{i}", ha="left", va="center", fontsize=FS_MIN)
    papel.text(x + 0.65, y - largo_m * mm_m - 2.0, "m", ha="center", va="top", fontsize=FS_MIN)


def flecha_proa_vertical(papel, x: float, y: float) -> None:
    """Flecha hacia arriba con el rótulo PROA debajo; (x, y) es la punta."""
    papel.add_patch(FancyArrowPatch((x, y - 12), (x, y), arrowstyle="-|>", mutation_scale=8,
                                    lw=0.6, color=TINTA))
    papel.text(x, y - 13.5, "PROA", ha="center", va="top", fontsize=FS_TXT)


# Límites laterales (m) de cada planta girada: la principal deja sitio a P1-P5 a babor
V_LIM_PLANTA = {"superior": (-3.7, 3.7), "principal": (-5.0, 4.4), "inferior": (-3.7, 3.7)}
S_FIN_SUPERIOR = 25.0               # m; la cubierta superior termina hacia 23 m


def lamina_plantas() -> plt.Figure:
    fig, papel = lamina(1, 3, "Propuesta de distribución interior",
                        "Plantas de las cubiertas superior, principal e inferior", vertical=True,
                        figura=FIG_VERTICAL)
    x0, ancho = ancho_util(fig)
    _, _, y0, y1 = caja(fig)
    y_top = y1 - 22                              # borde superior de las plantas
    y_bot = y0 + 4
    mm_m = (y_top - y_bot) / (S_LIM_PLANTAS[1] - S_LIM_PLANTAS[0])

    rotulo(papel, x0, y1 - 6, "Plantas de las cubiertas", ancho=ancho)
    cortes = {"superior": 1.35, "principal": 1.48, "inferior": None}
    xc = x0
    pos = {}
    for cub, gap in (("superior", 5.0), ("principal", 4.0), ("inferior", 6.0)):
        v0, v1 = V_LIM_PLANTA[cub]
        w = (v1 - v0) * mm_m
        s_lim = (S_LIM_PLANTAS[0], S_FIN_SUPERIOR) if cub == "superior" else S_LIM_PLANTAS
        h = (s_lim[1] - s_lim[0]) * mm_m
        ax = ax_mm(fig, xc, y_top - h, w, h)
        dibujar_planta(ax, cub, s_lim)
        if cub == "superior":
            marcas_salida_superior(ax)
        if cub == "principal":
            marcas_puertas(ax, girada=True)
            for letra, clave in (("B", "conferencias"), ("C", "estado_mayor"),
                                 ("D", "descanso")):
                marca_seccion(ax, META[f"seccion_{clave}"]["s_base"], letra, girada=True)
            # Sección A: plano de simetría, mirando a estribor
            for s in (S_LIM_PLANTAS[0] + 0.6, S_LIM_PLANTAS[1] - 0.6):
                ax.add_patch(FancyArrowPatch((s, 0.0), (s, 0.9), arrowstyle="-|>",
                                             mutation_scale=6, lw=0.5, color=TINTA, zorder=9))
                ax.text(s, -0.25, "A", ha="right", va="center", fontsize=FS_ETQ, zorder=9)
        girar_planta(ax, s_lim, (v0, v1))
        # Rótulo de columna centrado sobre el eje de la planta
        xe = xc + (0.0 - v0) * mm_m
        sub = f"suelo {Z_SUELO[cub]:+.2f} m"
        if cortes[cub]:
            sub += f"\ncorte a {cortes[cub]:.2f} m"
        papel.text(xe, y_top + 9.5, cub.upper(), ha="center", va="bottom", fontsize=FS_TIT)
        papel.text(xe, y_top + 8.7, sub, ha="center", va="top", fontsize=FS_MIN,
                   color=GRIS_TX, linespacing=1.15)
        pos[cub] = (xc, w, h)
        xc += w + gap

    # Bajo la cubierta superior: proa y escala gráfica
    xs, ws, hs = pos["superior"]
    y_libre = y_top - hs - 10
    flecha_proa_vertical(papel, xs + 6, y_libre)
    escala_vertical(papel, xs + 16, y_libre, mm_m, 10, 2)

    # Leyenda numerada
    xl = xc
    wl = x0 + ancho - xl
    paso = 4.1
    yy = y_top + 2.0

    def cabecera(texto: str, y: float) -> float:
        papel.text(xl, y, texto.upper(), fontsize=FS_TIT, va="bottom")
        papel.plot([xl, xl + wl], [y - 0.8, y - 0.8], color=TINTA, lw=0.4)
        return y - 4.6

    for cub, tit in ((d.Cubierta.SUPERIOR, "Cubierta superior"),
                     (d.Cubierta.PRINCIPAL, "Cubierta principal"),
                     (d.Cubierta.INFERIOR, "Cubierta inferior")):
        yy = cabecera(tit, yy)
        for z in d.zonas_de(cub):
            if z.area is d.Area.PUERTA:
                continue
            nombre = texto_ajustado(z.nombre, wl - 8.0, FS_TXT)
            papel.add_patch(Rectangle((xl, yy - 1.25), 2.5, 2.5, fc=COLOR_AREA[z.area],
                                      ec=GRIS_LN, lw=0.25))
            papel.text(xl + 3.6, yy, f"{NUM[z.nombre]}", fontsize=FS_TXT, va="center")
            papel.text(xl + 8.0, yy + 1.4, nombre, fontsize=FS_TXT, va="top",
                       linespacing=1.1)
            yy -= paso + 3.4 * nombre.count("\n")
        yy -= 4.0

    # Resumen de ocupación
    yy = cabecera("Ocupación certificada", yy)
    pg = d.plazas_por_grupo()
    for g, n in pg.items():
        nombre = texto_ajustado(NOMBRE_GRUPO[g], wl - 16.0, FS_TXT)
        papel.add_patch(Rectangle((xl, yy - 1.25), 2.5, 2.5, fc=COLOR_GRUPO[g], ec="none"))
        papel.text(xl + 3.6, yy + 1.4, nombre, fontsize=FS_TXT, va="top", linespacing=1.1)
        papel.text(xl + wl, yy, f"{n}/{d.OCUPACION_REQUERIDA[g]}", fontsize=FS_TXT,
                   va="center", ha="right")
        yy -= paso + 3.4 * nombre.count("\n")
    papel.plot([xl, xl + wl], [yy + 1.8, yy + 1.8], color=TINTA, lw=0.4)
    papel.text(xl, yy - 0.4, "Total (RF-06)", fontsize=FS_TXT, va="center")
    papel.text(xl + wl, yy - 0.4, f"{sum(pg.values())}/{d.OCUPACION_TOTAL}", fontsize=FS_TXT,
               va="center", ha="right")

    total_lit = sum(z.literas for z in d.ZONAS)
    notas = (
        ("Secciones A a D en la figura de secciones." if FIGURA
         else "Secciones A a D en la lámina 2.") + " P1 a P5: puertas tipo" + ESPACIO_FIJO + "A.",
        "PS: par de salidas de la cubierta superior.",
        f"Literas: {total_lit}, en el descanso de vuelo y sobre el techo del descanso de relevo.",
        f"Anchura útil de la cubierta principal: {2 * d.SEMIANCHO_CABINA_M:.2f} m "
        + "(RF-09: ≥ 5.5 m).".replace(" ", ESPACIO_FIJO),
        f"Doble pasillo lateral de {d.ANCHO_PASILLO_M:.2f} m entre P1 y P5 "
        + "(CS 25.815: ≥ 0.51 m).".replace(" ", ESPACIO_FIJO),
    )
    yy -= 6.0
    for n in notas:
        t = texto_ajustado(n, wl, FS_MIN)
        papel.text(xl, yy, t, fontsize=FS_MIN, color=GRIS_TX, va="top", linespacing=1.2)
        yy -= 3.1 * len(t.splitlines()) + 0.8
    if yy < y0:
        raise ValueError("La leyenda de la lámina 1 no cabe en la página")
    return fig


# ---------------------------------------------------------------------------
# Lámina 2: secciones y axonometrías
# ---------------------------------------------------------------------------
def dibujar_seccion_long(ax, s_lim=(0.0, 70.0)) -> None:
    ext = META["seccion_longitudinal"]["extent"]
    dibujar_modelo(ax, "seccion_longitudinal", "seccion")
    ax.set_gid("Seccion_A")
    zp = Z_SUELO["principal"]
    for z in d.zonas_de(d.Cubierta.PRINCIPAL):
        if z.area is d.Area.PUERTA:
            continue
        numero(ax, 0.5 * (sb(z.x0) + sb(z.x1)), zp + 2.0, NUM[z.nombre], r=0.68)
    ps = puerta_superior()
    for z in d.zonas_de(d.Cubierta.SUPERIOR):
        xm = 0.5 * (sb(z.x0) + sb(z.x1))
        if ps and ps["s_borde_delantero"] - 0.7 < xm < ps["s_borde_trasero"] + 0.7:
            xm = ps["s_borde_trasero"] + 1.0          # el número no tapa la salida PS
        numero(ax, xm, Z_SUELO["superior"] + 1.45, NUM[z.nombre], r=0.68)
    for z in d.zonas_de(d.Cubierta.INFERIOR):
        xm = 0.5 * (sb(z.x0) + sb(z.x1))
        numero(ax, xm, Z_SUELO["inferior"] + 1.0, NUM[z.nombre], r=0.68)
    for s in (12.5, 27.0, 31.0, 43.5, 57.5):
        persona(ax, s, zp)
    persona(ax, 16.5, Z_SUELO["superior"])
    # Salida superior de estribor, vista en alzado al fondo de la sección
    p = puerta_superior()
    if p:
        zs = Z_SUELO["superior"]
        s0, s1 = p["s_borde_delantero_interior"], p["s_borde_trasero_interior"]
        ax.add_patch(Rectangle((s0, zs), s1 - s0, max(p["dintel_sobre_suelo_superior"]),
                               fc="none", ec=ACENTO, lw=0.8, zorder=8.5,
                               gid="Anotaciones/salida_superior"))
        ax.text(0.5 * (s0 + s1), zs + 0.5 * max(p["dintel_sobre_suelo_superior"]), "PS",
                ha="center", va="center", fontsize=FS_MIN, zorder=9)
    xn = 75.0                                   # niveles a popa del cono de cola
    for cub, tx in (("superior", "Cubierta superior"), ("principal", "Cubierta principal"),
                    ("inferior", "Cubierta inferior")):
        zv = Z_SUELO[cub]
        nivel(ax, xn, zv, f"{zv:+.2f}  {tx}")
    ax.set_xlim(*s_lim)
    ax.set_ylim(ext[2], ext[3])
    ax.set_aspect("equal")
    ax.set_axis_off()


ROTULOS_SECCION = {
    "conferencias": ("B", "Conferencias y comunicaciones",
                     ["Centro de comunicaciones", "Sala de conferencias", "Equipos C3 (HEMP)"]),
    "estado_mayor": ("C", "Estado mayor", ["", "Estado mayor", "Caja central del ala"]),
    "descanso": ("D", "Descanso de relevo", ["Literas sobre el techo", "Descanso de relevo",
                                             "Granel y cargador"]),
}


def dibujar_seccion_t(ax, clave: str) -> None:
    ext = META[f"seccion_{clave}"]["extent"]
    dibujar_modelo(ax, f"seccion_{clave}", "seccion")
    ax.set_gid(f"Seccion_{ROTULOS_SECCION[clave][0]}")
    zp = Z_SUELO["principal"]
    w = d.SEMIANCHO_CABINA_M
    # Pasillos
    for sgn in (1, -1):
        y0 = sgn * (w - d.ANCHO_PASILLO_M / 2)
        persona(ax, y0, zp, h=1.75)
    cota(ax, (-w, zp - 0.45), (w, zp - 0.45), f"{2 * w:.2f}")
    cota(ax, (w - d.ANCHO_PASILLO_M, zp + 2.15), (w, zp + 2.15), f"{d.ANCHO_PASILLO_M:.2f}",
         desplazamiento=(0, 0.45))
    alto = Z_TECHO_PRINCIPAL - zp
    cota(ax, (-1.2, zp), (-1.2, Z_TECHO_PRINCIPAL), f"{alto:.2f}", vertical=True,
         desplazamiento=(-0.0, 0.0))
    letra, _, textos = ROTULOS_SECCION[clave]
    for texto, zt in zip(textos, (Z_SUELO["superior"] + 1.3, zp + 2.35, Z_SUELO["inferior"] + 0.6)):
        if texto:
            ax.text(0.0, zt, texto, ha="center", va="center", fontsize=FS_MIN, zorder=12,
                    bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.85))
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_aspect("equal")
    ax.set_axis_off()


def rellenar_huecos(img: np.ndarray, gris: float = 0.93) -> np.ndarray:
    """Rellena los huecos interiores de la silueta (zonas sin geometría, p. ej. el carenado)."""
    from scipy.ndimage import binary_fill_holes

    a = img[..., 3] > 0.5
    huecos = binary_fill_holes(a) & ~a
    out = img.copy()
    out[huecos] = (gris, gris, gris, 1.0)
    return out


def aclarar(img: np.ndarray, gamma: float = 0.55) -> np.ndarray:
    """Aclara una vista de maqueta conservando el canal alfa."""
    out = img.copy()
    out[..., :3] = np.clip(img[..., :3], 0, 1) ** gamma
    return out


def reducir(img: np.ndarray, ancho_px: int) -> np.ndarray:
    """Reduce una imagen RGBA al ancho indicado (filtro Lanczos) si es mayor."""
    from PIL import Image

    if img.shape[1] <= ancho_px:
        return img
    alto_px = round(img.shape[0] * ancho_px / img.shape[1])
    pil = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), "RGBA")
    return np.asarray(pil.resize((ancho_px, alto_px), Image.LANCZOS)) / 255.0


def recortar_alfa(img: np.ndarray, margen: int = 12) -> np.ndarray:
    a = img[..., 3] > 0.02
    filas, cols = np.where(a.any(axis=1))[0], np.where(a.any(axis=0))[0]
    return img[max(filas[0] - margen, 0):filas[-1] + margen,
               max(cols[0] - margen, 0):cols[-1] + margen]


def lamina_secciones() -> plt.Figure:
    fig, papel = lamina(2, 3, "Propuesta de distribución interior",
                        "Sección longitudinal, secciones transversales y axonometrías")
    x0, ancho = ancho_util(fig)
    s_lim = (0.0, 85.0)                            # deja sitio a las marcas de nivel a popa
    mm_m = ancho / (s_lim[1] - s_lim[0])
    ext = META["seccion_longitudinal"]["extent"]
    alto = (ext[3] - ext[2]) * mm_m
    _, _, y0, y1 = caja(fig)
    y_long = y1 - 9 - alto
    rotulo(papel, x0, y_long + alto + 1.5, "Sección A · plano de simetría, vista hacia estribor",
           ancho=ancho)
    ax = ax_mm(fig, x0, y_long, ancho, alto)
    dibujar_seccion_long(ax, s_lim)
    escala_grafica(papel, x0 + ancho - 42, y_long - 2.0, mm_m, 10, 2)
    papel.text(x0, y_long + 0.5, "Numeración de zonas según la " + ("figura de plantas" if FIGURA else "lámina 1"), fontsize=FS_TXT,
               color=GRIS_TX, va="bottom")

    # Secciones transversales a escala común
    esc_t = 5.5                                    # mm por metro
    ex = META["seccion_estado_mayor"]["extent"]
    w_t, h_t = (ex[1] - ex[0]) * esc_t, (ex[3] - ex[2]) * esc_t
    y_t = y_long - 15 - h_t
    for i, clave in enumerate(("conferencias", "estado_mayor", "descanso")):
        xs = x0 + i * (w_t + 7)
        letra, titulo, _ = ROTULOS_SECCION[clave]
        papel.text(xs, y_t + h_t + 4.2, f"SECCIÓN {letra}", fontsize=FS_TIT, va="bottom")
        papel.text(xs, y_t + h_t + 0.6, texto_ajustado(titulo, w_t + 4, FS_TXT),
                   fontsize=FS_TXT, color=GRIS_TX, va="bottom", linespacing=1.1)
        ax = ax_mm(fig, xs, y_t, w_t, h_t)
        dibujar_seccion_t(ax, clave)
    escala_grafica(papel, x0, y_t - 4.5, esc_t, 4, 1)
    papel.text(x0 + 4 * esc_t + 8, y_t - 3.85, "Vista hacia popa · cotas en m",
               fontsize=FS_TXT, color=GRIS_TX, va="center")

    # Criterios de sección en dos columnas
    xc = x0 + 3 * (w_t + 7) + 2
    w_c = ancho - (xc - x0)
    rotulo(papel, xc, y_t + h_t + 4.2, "Criterios de sección", ancho=w_c)
    criterios = (
        ("Doble pasillo lateral", f"{d.ANCHO_PASILLO_M:.2f} m a cada banda, continuo de P1 a P5. "
                                  "Salas cerradas en el centro, con puertas a ambos pasillos."),
        ("Anchura útil", f"{2 * d.SEMIANCHO_CABINA_M:.2f} m a la cara del revestimiento "
                         "(RF-09 exige al menos 5.5 m)."),
        ("Altura libre", f"{Z_TECHO_PRINCIPAL - Z_SUELO['principal']:.2f} m en la cubierta "
                         "principal; falso techo reducido bajo la cubierta superior."),
        ("Cubierta superior", "Cabina de vuelo, literas de vuelo y centro de comunicaciones "
                              "junto a la escalera."),
        ("Cubierta inferior", "Equipos C3 protegidos frente a HEMP en la bodega delantera; "
                              "equipaje y suministros de 72 h a popa."),
        ("Literas", "Módulo de 12 literas sobre el techo del descanso de relevo, con escala "
                    "de acceso."),
    )
    w_col = (w_c - 6) / 2
    for i, (tit, txt) in enumerate(criterios):
        col, fila = divmod(i, 3)
        xx = xc + col * (w_col + 6)
        yy = y_t + h_t - 5.0 - fila * 19.0
        papel.add_patch(Rectangle((xx, yy - 0.75), 1.5, 1.5, fc=ACENTO, ec="none"))
        papel.text(xx + 3.0, yy, tit.upper(), fontsize=FS_TXT, va="center")
        papel.text(xx + 3.0, yy - 2.6, texto_ajustado(txt, w_col - 3, FS_TXT), fontsize=FS_TXT,
                   color=GRIS_TX, va="top", linespacing=1.15)

    if not FIGURA:
        dibujar_axonometrias(fig, papel, x0, ancho, y0 + 1, y_t - 13 - (y0 + 1))
    return fig


def figura_axonometrias() -> plt.Figure:
    """Axonometrías de las zonas ejecutiva y de operaciones (solo versión figura)."""
    fig, papel = lamina(2, 3, "", "", figura=FIG_AXONOMETRIAS)
    x0, ancho = ancho_util(fig)
    _, _, y0, y1 = caja(fig)
    dibujar_axonometrias(fig, papel, x0, ancho, y0, y1 - 7.5 - y0)
    return fig


def dibujar_axonometrias(fig, papel, x0: float, ancho: float, y_axo: float,
                         h_axo: float) -> None:
    w_axo = (ancho - 6) / 2
    for i, (clave, tit) in enumerate((("axo_ejecutiva", "Axonometría · zona ejecutiva"),
                                      ("axo_operaciones", "Axonometría · zona de operaciones"))):
        xa = x0 + i * (w_axo + 6)
        img = aclarar(recortar_alfa(plt.imread(RENDER / META[clave]["archivo"])))
        img = reducir(img, ancho_px=round(w_axo / 25.4 * 600))   # 600 ppp en la lámina
        papel.text(xa, y_axo + h_axo + 0.6, tit.upper(), fontsize=FS_TIT, va="bottom")
        ax = ax_mm(fig, xa, y_axo, w_axo, h_axo - 1.5)
        im = ax.imshow(img, interpolation="none")
        im.set_gid(f"Axonometria/{clave}")
        ax.set_aspect("equal")
        ax.set_anchor("W")


# ---------------------------------------------------------------------------
# Lámina 3: diagramas funcionales
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Nivel:
    nombre: str
    color: str
    zonas: tuple[str, ...]


NIVELES = (
    Nivel("Nivel 1 · presidencial", "#c9a66b",
          ("Suite presidencial", "Despacho presidencial", "Sala de conferencias")),
    Nivel("Nivel 2 · mando y apoyo vital", "#7f9db5", ("Estado mayor", "Suite médica")),
    Nivel("Nivel 3 · control de seguridad", "#b8b585", ("Seguridad",)),
    Nivel("Nivel 4 · general", "#c4c4c4",
          ("Descanso de relevo", "Prensa y acompañantes", "Cocina central y aseos",
           "Cocina trasera y almacén", "Escalera y cocina delantera")),
)


PUNTOS_CONTROL = ((40.3, "Control USSS"), (23.5, "Acceso al estado mayor"),
                  (15.4, "Acceso presidencial"))


def diagrama_accesos(ax) -> None:
    """Planta principal teñida por nivel de acceso, con los puntos de control.

    Pensada para la planta girada: los rótulos quedan a estribor, fuera del fuselaje.
    """
    nivel_de = {zn: n.color for n in NIVELES for zn in n.zonas}
    zonas = zonas_planta("principal", color_de=lambda z: (nivel_de[z.nombre], 0.8)
                         if z.nombre in nivel_de else None)
    dibujar_planta(ax, "principal", S_LIM_PLANTAS, numerar=False, apagada=True, zonas=zonas)
    for s_doc, txt in PUNTOS_CONTROL:
        s = sb(s_doc)
        ax.add_patch(Rectangle((s - 0.35, -0.35), 0.7, 0.7, fc="white", ec=TINTA, lw=0.5,
                               zorder=10))
        ax.plot([s - 0.2, s + 0.2], [0, 0], color=TINTA, lw=0.5, zorder=11)
        ax.plot([s, s], [0.4, 4.0], color=TINTA, lw=0.3, zorder=10)
        ax.text(s, 4.2, texto_ajustado(txt, 26.0, FS_MIN), fontsize=FS_MIN, ha="left",
                va="center", zorder=11, linespacing=1.1)
    marcas_puertas(ax, girada=True)


def _ruta(ax, pts, color, lw=1.1, flecha=True, z=12) -> None:
    pts = np.asarray(pts, dtype=float)
    ax.plot(pts[:, 0], pts[:, 1], color=color, lw=lw, zorder=z, solid_capstyle="round",
            solid_joinstyle="round")
    if flecha:
        ax.add_patch(FancyArrowPatch(tuple(pts[-2]), tuple(pts[-1]), arrowstyle="-|>",
                                     mutation_scale=6, lw=lw, color=color, zorder=z))


RUTAS = (("#a5823f", "Autoridad presidencial (P1, escalera integrada)"),
         ("#5f86a6", "Estado mayor (P3)"),
         ("#5a5a5a", "Tripulación (P2, escalera)"),
         ("#8a73a8", "Prensa (P5, escalera trasera)"))


def diagrama_circulacion(ax, v_cota: float = -5.0) -> None:
    """Doble pasillo, salidas tipo A con su separación y recorridos tipo."""
    dibujar_planta(ax, "principal", S_LIM_PLANTAS, numerar=False, apagada=True)
    y_p = d.SEMIANCHO_CABINA_M - d.ANCHO_PASILLO_M / 2
    xa, xb = sb(d.X_PASILLOS[0]), sb(d.X_PASILLOS[1])
    for sgn in (1, -1):
        ax.add_patch(Rectangle((xa, sgn * y_p - 0.3), xb - xa, 0.6, fc="#e8f5dd", ec="none",
                               zorder=3))
        _ruta(ax, [(xa + 1, sgn * y_p), (xb - 1, sgn * y_p)], ACENTO, lw=0.6, flecha=False)
    puertas = am.estaciones_puertas_base()
    # Salidas de emergencia: flechas hacia fuera en ambas bandas
    for s in puertas:
        for sgn in (1, -1):
            ax.add_patch(FancyArrowPatch((s, sgn * 2.4), (s, sgn * 3.75), arrowstyle="-|>",
                                         mutation_scale=6, lw=0.8, color=ACENTO, zorder=12))
    # Distancias entre salidas (estaciones del documento)
    for i in range(len(puertas) - 1):
        dist = d.PUERTAS_PRINCIPAL_M[i + 1] - d.PUERTAS_PRINCIPAL_M[i]
        cota(ax, (puertas[i], v_cota), (puertas[i + 1], v_cota), f"{dist:.1f} m")
    for color, pts in recorridos_tipo():
        _ruta(ax, pts, color)


def recorridos_tipo() -> list[tuple[str, list[tuple[float, float]]]]:
    """Recorridos de embarque de cada colectivo en la cubierta principal.

    Puntos (s del modelo, y) con y < 0 a babor, desde la puerta hasta el destino. Los
    comparten esta lámina y las plantas realistas.
    """
    y_p = d.SEMIANCHO_CABINA_M - d.ANCHO_PASILLO_M / 2
    puertas = am.estaciones_puertas_base()
    c_pres, c_em, c_tri, c_pre = (c for c, _ in RUTAS)
    p1, p2, p3, p5 = puertas[0], puertas[1], puertas[2], puertas[4]
    return [
        (c_pres, [(p1, -3.1), (p1, -y_p), (sb(4.5), -y_p + 0.4), (sb(4.5), -0.2)]),
        (c_pres, [(p1 + 0.25, -3.1), (p1 + 0.25, -y_p), (sb(12.7), -y_p), (sb(12.7), -1.2)]),
        (c_pre, [(p5, 3.1), (p5, y_p), (sb(57.3), y_p), (sb(57.3), 1.0)]),
        (c_tri, [(p2, 3.1), (p2, y_p), (sb(21.4), y_p), (sb(21.4), 1.2)]),
        (c_em, [(p3, -3.1), (p3, -y_p), (sb(29.0), -y_p), (sb(29.0), -1.2)]),
    ]


def lamina_diagramas() -> plt.Figure:
    fig, papel = lamina(3, 3, "Propuesta de distribución interior",
                        "Diagramas de niveles de acceso y de circulación y evacuación",
                        vertical=True, figura=FIG_VERTICAL)
    x0, ancho = ancho_util(fig)
    _, _, y0, y1 = caja(fig)
    y_top = y1 - 22
    y_bot = y0 + 4
    mm_m = (y_top - y_bot) / (S_LIM_PLANTAS[1] - S_LIM_PLANTAS[0])
    h = (S_LIM_PLANTAS[1] - S_LIM_PLANTAS[0]) * mm_m

    rotulo(papel, x0, y1 - 6, "Diagramas de funcionamiento · cubierta principal",
           ancho=ancho)

    # Niveles de acceso: rótulos de los controles a estribor
    v_acc = (-4.4, 3.7)
    w_acc = (v_acc[1] - v_acc[0]) * mm_m
    ax = ax_mm(fig, x0, y_top - h, w_acc, h)
    diagrama_accesos(ax)
    girar_planta(ax, S_LIM_PLANTAS, v_acc)
    papel.text(x0 + (0 - v_acc[0]) * mm_m, y_top + 5.0, "NIVELES DE\nACCESO", ha="center",
               va="bottom", fontsize=FS_TIT, linespacing=1.1)

    # Circulación y evacuación: cotas entre salidas a babor
    v_cir = (-7.2, 4.1)
    w_cir = (v_cir[1] - v_cir[0]) * mm_m
    xc = x0 + w_acc + 30.0
    ax = ax_mm(fig, xc, y_top - h, w_cir, h)
    diagrama_circulacion(ax, v_cota=-6.0)
    marcas_puertas(ax, v=-4.4, girada=True)        # fuera de las flechas de salida
    girar_planta(ax, S_LIM_PLANTAS, v_cir)
    papel.text(xc + (0 - v_cir[0]) * mm_m, y_top + 5.0, "CIRCULACIÓN Y\nEVACUACIÓN",
               ha="center", va="bottom", fontsize=FS_TIT, linespacing=1.1)

    # Leyendas
    xl = xc + w_cir + 6.0
    wl = x0 + ancho - xl
    yy = y_top + 2.0

    def cabecera(texto: str, y: float) -> float:
        papel.text(xl, y, texto.upper(), fontsize=FS_TIT, va="bottom")
        papel.plot([xl, xl + wl], [y - 0.8, y - 0.8], color=TINTA, lw=0.4)
        return y - 4.6

    def fila(y: float, texto: str, muestra) -> float:
        t = texto_ajustado(texto, wl - 6.0, FS_TXT)
        muestra(y)
        papel.text(xl + 6.0, y + 1.4, t, fontsize=FS_TXT, va="top", linespacing=1.1)
        return y - 4.1 - 3.4 * t.count("\n")

    yy = cabecera("Niveles de acceso", yy)
    for n in NIVELES:
        yy = fila(yy, n.nombre, lambda y, c=n.color: papel.add_patch(
            Rectangle((xl, y - 1.0), 4.0, 2.0, fc=c, alpha=0.75, ec="none")))
    yy = fila(yy, "Punto de control", lambda y: papel.add_patch(
        Rectangle((xl + 1.1, y - 0.9), 1.8, 1.8, fc="white", ec=TINTA, lw=0.5)))

    yy = cabecera("Circulación", yy - 4.0)
    yy = fila(yy, "Doble pasillo lateral y salidas tipo" + ESPACIO_FIJO + "A", lambda y: papel.plot(
        [xl, xl + 4], [y, y], color=ACENTO, lw=1.2))
    for col, txt in RUTAS:
        yy = fila(yy, txt, lambda y, c=col: papel.plot([xl, xl + 4], [y, y], color=c, lw=1.2))

    nota = ("Cotas: separación entre salidas consecutivas, en m "
            + "(CS 25.807(f)(4): ≤ 18.3 m).".replace(" ", ESPACIO_FIJO))
    t = texto_ajustado(nota, wl, FS_MIN)
    papel.text(xl, yy - 4.0, t, fontsize=FS_MIN, color=GRIS_TX, va="top", linespacing=1.2)

    flecha_proa_vertical(papel, xl + 6, y0 + 20)
    return fig


FUENTE_SVG = FUENTE
_ESTILO_TEXTO = re.compile(r'<text([^>]*?) style="([^"]*)"')


def _texto_editable(m: re.Match[str]) -> str:
    """Convierte el estilo CSS del texto en atributos con una sola fuente (Affinity)."""
    props = dict((k.strip(), v.strip()) for k, v in
                 (p.split(":", 1) for p in m.group(2).split(";") if ":" in p))
    props.pop("font-family", None)
    fuente = props.pop("font", None)
    if fuente:                                   # "6px 'Century Gothic', ..."
        props["font-size"] = fuente.split()[0]
    props["font-family"] = FUENTE_SVG
    return f"<text{m.group(1)} " + " ".join(f'{k}="{v}"' for k, v in props.items())


def agrupar_capas(ruta: Path) -> None:
    """Agrupa en capas con nombre los elementos cuyo id es 'Capa/elemento'.

    Matplotlib escribe un grupo por artista con su gid; aquí los consecutivos de una
    misma capa se envuelven en <g id="Capa">, que Affinity abre como capa o grupo.
    """
    import xml.etree.ElementTree as ET

    ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", ns)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    arbol = ET.parse(ruta)
    for padre in list(arbol.iter()):
        hijos = list(padre)
        if not any("/" in (h.get("id") or "") for h in hijos):
            continue
        nuevos, actual, grupo = [], None, None
        for h in hijos:
            ident = h.get("id") or ""
            if "/" not in ident and re.match(r"(text|line2d|patch|LineCollection|"
                                             r"PathCollection|PolyCollection)_\d+$", ident):
                # Elementos sin nombre de una vista: textos y anotaciones gráficas
                ident = ("Textos/" if ident.startswith("text_") else "Anotaciones/") + ident
            if "/" in ident:
                capa, nombre = ident.split("/", 1)
                h.set("id", nombre)
                if capa != actual:
                    grupo = ET.Element(f"{{{ns}}}g", {"id": capa})
                    nuevos.append(grupo)
                    actual = capa
                grupo.append(h)
            else:
                nuevos.append(h)
                actual = None
        for h in hijos:
            padre.remove(h)
        padre.extend(nuevos)
    arbol.write(ruta, encoding="utf-8", xml_declaration=True)
    svg = ruta.read_text(encoding="utf-8")
    ruta.write_text(_ESTILO_TEXTO.sub(_texto_editable, svg), encoding="utf-8")


def guardar(fig: plt.Figure, nombre: str, destino: Path = SALIDA,
            formatos: tuple[str, ...] = ("pdf", "svg", "png"), ppp: int = 300) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    for ext in formatos:
        fig.savefig(destino / f"{nombre}.{ext}", dpi=ppp)
    agrupar_capas(destino / f"{nombre}.svg")
    # Copia editable (capas con nombre y texto como texto) para Affinity
    import shutil

    EDITABLES.mkdir(parents=True, exist_ok=True)
    shutil.copy2(destino / f"{nombre}.svg", EDITABLES / f"{nombre}.svg")
    plt.close(fig)


def generar_figuras() -> None:
    """Versiones sin marco ni banda para insertar como figura en la memoria."""
    global FIGURA
    FIGURA = True
    try:
        for funcion, nombre in ((lamina_plantas, "fig_1_plantas"),
                                (lamina_secciones, "fig_2_secciones"),
                                (figura_axonometrias, "fig_2b_axonometrias"),
                                (lamina_diagramas, "fig_3_diagramas")):
            guardar(funcion(), nombre, FIGURAS_MEMORIA, ("svg", "png"), ppp=600)
    finally:
        FIGURA = False


def main() -> None:
    estilo()
    guardar(lamina_plantas(), "lamina_1_plantas")
    guardar(lamina_secciones(), "lamina_2_secciones")
    guardar(lamina_diagramas(), "lamina_3_diagramas")
    print("Láminas escritas en", SALIDA)
    generar_figuras()
    print("Figuras escritas en", FIGURAS_MEMORIA)


if __name__ == "__main__":
    main()
