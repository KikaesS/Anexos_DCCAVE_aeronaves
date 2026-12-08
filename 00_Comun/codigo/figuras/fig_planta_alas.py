"""Figuras de geometría de ALAS para el capítulo 10 de la memoria.

1. Comparación de plantas, con el fuselaje en horizontal: semiplanta superior del 747-8I
   e inferior del avión de Raymer con el tren ajustado, con el contorno del 747-8I superpuesto en trazo
   discontinuo y la huella de las ruedas. Se dibuja con los datos de la figura
   ``landing_gear_planform`` que exporta ALAS (``--plot-data``).
2. Copia de las tres vistas que dibuja ALAS de cada avión (``threeview.svg``), pasada
   a la paleta clara de ALAS y con los rótulos en español.

Salida en 01_Memoria/figuras/10_optimizacion_alas/ y copia editable en 04_Editables/.
Uso:
    python 00_Comun/codigo/figuras/fig_planta_alas.py
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

from estilo import (ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, PROJECT_ROOT, VERDE,
                    VERDE_CLARO, VERDE_OSCURO, aplicar_estilo, ruta_salida)

CAPITULO = "10_optimizacion_alas"
RESULTADOS = PROJECT_ROOT / "03_Resultados"
CORRIDA_747 = RESULTADOS / "ALAS_747_8i" / "2026-11-21_MD1_analisis"
CORRIDA_RAYMER = (RESULTADOS / "21112026_ALAS_v1.5_v2" / "Raymer" / "ajuste"
                  / "Raymer_MD1_tren_mas060cm")
EDITABLES = PROJECT_ROOT / "04_Editables"

# Colores de ALAS en landing_gear_planform: superficies, fuselaje y ruedas.
COLOR_SUPERFICIE = "#1f77b4"
COLOR_FUSELAJE = "#7f7f7f"


def poligonos(corrida: Path) -> list[dict]:
    """Polígonos de la planta de ALAS, con x longitudinal (m, desde el morro) e y lateral (m)."""
    datos = json.loads((corrida / "plots" / "landing_gear_planform.json").read_text(encoding="utf-8"))
    salida = []
    for s in datos["panels"][0]["series"]:
        if s["kind"] != "Polygon":
            continue
        # ALAS dibuja la envergadura en abscisas y la estación longitudinal cambiada de signo.
        salida.append({"y": list(s["x"]), "x": [-v for v in s["y"]], "color": s["color"]})
    return salida


def tipo(p: dict) -> str:
    if p["color"] == COLOR_FUSELAJE:
        return "fuselaje"
    if p["color"] == COLOR_SUPERFICIE and max(p["x"]) - min(p["x"]) > 2.0:
        return "superficie"
    return "rueda"


def lado(p: dict) -> int:
    """+1 a la derecha (y > 0), −1 a la izquierda, 0 en el plano de simetría."""
    ym = sum(p["y"]) / len(p["y"])
    return 0 if abs(ym) < 1e-6 else (1 if ym > 0 else -1)


def dibujar(ax, corrida_izq: Path, corrida_der: Path) -> None:
    """Planta horizontal: estación en abscisas (morro a la izquierda), 747-8I arriba y
    avión de Raymer abajo, con el contorno del 747-8I reflejado sobre este."""
    izq, der = poligonos(corrida_izq), poligonos(corrida_der)

    def puntos(p: dict, reflejar: bool = False) -> list[tuple[float, float]]:
        return [(x, y if reflejar else -y) for y, x in zip(p["y"], p["x"])]

    for p in der:
        if tipo(p) == "fuselaje":
            ax.add_patch(Polygon(puntos(p), closed=True, fc=GRIS_CLARO, ec=GRIS, lw=0.6, zorder=2))
    for polys, signo, fc, ec in ((izq, -1, "#d6dde4", GRIS_OSCURO), (der, 1, VERDE_CLARO, VERDE)):
        for p in polys:
            if lado(p) != signo:
                continue
            if tipo(p) == "superficie":
                ax.add_patch(Polygon(puntos(p), closed=True, fc=fc, ec=ec, lw=0.8, zorder=1))
            elif tipo(p) == "rueda":
                ax.add_patch(Polygon(puntos(p), closed=True, fc=GRIS_OSCURO, ec="none", zorder=4))
    for p in izq:
        if tipo(p) == "superficie" and lado(p) == -1:
            ax.add_patch(Polygon(puntos(p, reflejar=True), closed=True, fill=False,
                                 ec=GRIS_OSCURO, lw=0.7, ls=(0, (4, 2)), zorder=1.5))
    ax.axhline(0.0, color=GRIS, lw=0.5, ls=(0, (6, 3)), zorder=0)
    ax.set_aspect("equal")
    ax.set_xlim(-3, 80)
    ax.set_ylim(-36, 36)
    ax.set_xlabel("Estación desde el morro, x (m)")
    ax.set_ylabel("Coordenada lateral, y (m)")
    ax.text(8, 22, "747-8I", ha="center", va="center")
    ax.text(8, -22, "Avión de Raymer", ha="center", va="center", color=VERDE_OSCURO)
    ax.plot([], [], color=GRIS_OSCURO, lw=0.7, ls=(0, (4, 2)), label="Contorno del 747-8I reflejado")
    ax.legend(loc="lower left")
    for borde in ("top", "right"):
        ax.spines[borde].set_visible(False)


def figura_planta() -> Path:
    aplicar_estilo()
    fig, ax = plt.subplots(figsize=(ANCHO_TEXTO_IN * 0.75, ANCHO_TEXTO_IN * 0.68))
    dibujar(ax, CORRIDA_747, CORRIDA_RAYMER)
    salida = ruta_salida(CAPITULO, "planta_747_raymer_alas.svg")
    fig.savefig(salida)
    fig.savefig(salida.with_suffix(".pdf"))
    plt.close(fig)
    return salida


# La exportación de ALAS por línea de órdenes usa siempre la paleta oscura. Se pasa a la
# paleta clara del propio ALAS (PALETTE_LIGHT en alas-report/src/theme.rs): fondo, títulos,
# rótulos y ejes. El fuselaje (#b8bec8, fijo en todas las paletas) se oscurece porque sobre
# fondo blanco apenas contrasta; el resto de componentes conserva su color.
PALETA_CLARA = {
    "#1e1e1e": "#ffffff",  # fondo
    "#ffffff": "#000000",  # títulos
    "#cccccc": "#333333",  # rótulos de los ejes
    "#555555": "#333333",  # ejes y rejilla
    "#b8bec8": "#5b6270",  # fuselaje
}


def a_paleta_clara(svg: str) -> str:
    """Sustituye en un solo paso los colores de la paleta oscura de ALAS por los de la clara."""
    patron = re.compile("|".join(re.escape(c) for c in PALETA_CLARA), re.IGNORECASE)
    return patron.sub(lambda m: PALETA_CLARA[m.group(0).lower()], svg)


# Rótulos de threeview.svg en español, con la unidad entre paréntesis como en el resto de la
# memoria. Solo se sustituye el texto completo de un nodo, nunca fragmentos.
ROTULOS = {
    "Three-View Drawing": "Tres vistas e isométrica",
    "Top view (X-Y)": "Vista superior (X-Y)",
    "Front view (Y-Z)": "Vista frontal (Y-Z)",
    "Side view (X-Z)": "Vista lateral (X-Z)",
    "Isometric": "Vista isométrica",
    "View horizontal [m]": "Horizontal de la vista (m)",
    "View vertical [m]": "Vertical de la vista (m)",
    "X [m]": "X (m)",
    "Y [m]": "Y (m)",
    "Z [m]": "Z (m)",
    "Main wing": "Ala",
    "Horizontal stabilizer": "Estabilizador horizontal",
    "Vertical stabilizer": "Deriva",
    "Fuselage": "Fuselaje",
}


def traducir(svg: str) -> str:
    """Traduce los rótulos de las tres vistas de ALAS, nodo de texto a nodo de texto."""
    return re.sub(r">([^<>]+)<", lambda m: f">{ROTULOS.get(m.group(1), m.group(1))}<", svg)


# Leyenda de threeview.svg: cada entrada es un trazo de 18 px seguido de su rótulo. ALAS
# reparte las entradas según la longitud del texto en inglés, de modo que los rótulos
# traducidos se solapan. Se recolocan centradas, con una anchura de carácter conservadora.
_ENTRADA = re.compile(
    r'(<line x1=")([\d.]+)(" y1="([\d.]+)" x2=")([\d.]+)(" y2="\4"[^>]*/>\s*'
    r'<text[^>]*><tspan x=")([\d.]+)(" y="\4">)([^<]+)(</tspan></text>)')
ANCHO_CARACTER_PX = 7.2
SEPARACION_PX = 28.0


def entradas_leyenda(svg: str) -> list[re.Match]:
    """Pares trazo-rótulo de la leyenda (las marcas de los ejes tienen otra longitud)."""
    return [m for m in _ENTRADA.finditer(svg)
            if abs(float(m.group(5)) - float(m.group(2)) - 18.0) < 0.01]


def recolocar_leyenda(svg: str, centro_px: float = 400.0) -> str:
    entradas = entradas_leyenda(svg)
    if not entradas:
        return svg
    anchos = [24.0 + ANCHO_CARACTER_PX * len(m.group(9)) for m in entradas]
    x = centro_px - (sum(anchos) + SEPARACION_PX * (len(anchos) - 1)) / 2
    partes, ultimo = [], 0
    for m, ancho in zip(entradas, anchos):
        partes += [svg[ultimo:m.start()], m.group(1), f"{x:.2f}", m.group(3), f"{x + 18:.2f}",
                   m.group(6), f"{x + 24:.2f}", m.group(8), m.group(9), m.group(10)]
        ultimo = m.end()
        x += ancho + SEPARACION_PX
    return "".join(partes) + svg[ultimo:]


COLOR_GONDOLAS = "#ff9900"


def anadir_gondolas(svg: str) -> str:
    """Añade a la leyenda la entrada de las góndolas, que ALAS dibuja pero no rotula."""
    entradas = entradas_leyenda(svg)
    if not entradas or any(m.group(9) == "Góndolas" for m in entradas):
        return svg
    ultima = entradas[-1]
    nueva = re.sub(r'stroke="#[0-9a-fA-F]{6}"', f'stroke="{COLOR_GONDOLAS}"', ultima.group(0), count=1)
    nueva = nueva.replace(f">{ultima.group(9)}<", ">Góndolas<")
    return svg[:ultima.end()] + "\n  " + nueva + svg[ultima.end():]


def copiar_tres_vistas() -> list[Path]:
    destinos = []
    for corrida, nombre in ((CORRIDA_747, "alas_tres_vistas_747_8i.svg"),
                            (CORRIDA_RAYMER, "alas_tres_vistas_raymer.svg")):
        destino = ruta_salida(CAPITULO, nombre)
        origen = (corrida / "plots" / "threeview.svg").read_text(encoding="utf-8")
        destino.write_text(recolocar_leyenda(anadir_gondolas(traducir(a_paleta_clara(origen)))),
                           encoding="utf-8")
        destinos.append(destino)
    return destinos


def main() -> None:
    salidas = [figura_planta(), *copiar_tres_vistas()]
    EDITABLES.mkdir(exist_ok=True)
    for s in salidas:
        shutil.copy2(s, EDITABLES / s.name)
        print(s)


if __name__ == "__main__":
    main()
