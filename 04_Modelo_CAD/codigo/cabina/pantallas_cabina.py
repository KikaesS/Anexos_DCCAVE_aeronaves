"""Imágenes de las pantallas de la cabina de vuelo para los renders interiores.

Dibuja con matplotlib una simbología genérica de aviónica (no copia la de ningún
fabricante): indicador primario de vuelo (PFD), pantalla de navegación (ND), indicación
de motores (EICAS) y una pantalla multifunción (MFD) con el sinóptico de combustible.
Representa crucero a FL350 y M 0.85, como en la misión de diseño. Las imágenes se
guardan en 04_Modelo_CAD/resultados/cabina/propuesta/vistas/pantallas y las aplica
render_vistas_cabina.py sobre cada pantalla del panel.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

from pathlib import Path

import numpy as np

RAIZ = _RP("")
CARPETA = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "vistas" / "pantallas"
PIXELES = 512                       # alto de cada imagen; ancho, 3:2 como las pantallas

CIELO, TIERRA = "#1f6fd1", "#8a5a2b"
VERDE, MAGENTA, AMBAR, CIAN = "#38e05a", "#e040e0", "#ffbf2e", "#3fd8f0"
FONDO = "#05070a"


def _lienzo(fondo: str = FONDO):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(6, 4), dpi=PIXELES / 4)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(-1.5, 1.5)
    ax.set_ylim(-1, 1)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.patch.set_facecolor(fondo)
    return fig, ax


def _texto(ax, x, y, s, color="white", tam=11, **kw):
    ax.text(x, y, s, color=color, fontsize=tam, family="monospace", ha="center",
            va="center", **kw)


def pfd(ax, cabeceo_deg: float = 2.5, alabeo_deg: float = 0.0) -> None:
    """Horizonte artificial con escala de cabeceo, cintas de velocidad y altitud y rumbo."""
    from matplotlib.patches import Polygon, Rectangle

    px_por_grado = 0.045
    y0 = -cabeceo_deg * px_por_grado
    ax.add_patch(Rectangle((-0.62, y0), 1.24, 1.6, color=CIELO, zorder=0))
    ax.add_patch(Rectangle((-0.62, y0 - 1.6), 1.24, 1.6, color=TIERRA, zorder=0))
    ax.plot([-0.62, 0.62], [y0, y0], color="white", lw=2)
    for g in (-10, -5, 5, 10, 15):
        y = y0 + g * px_por_grado
        if -0.6 < y < 0.6:
            a = 0.18 if g % 10 == 0 else 0.09
            ax.plot([-a, a], [y, y], color="white", lw=1.5)
            if g % 10 == 0:
                _texto(ax, -a - 0.09, y, f"{abs(g)}", tam=8)
    # Símbolo del avión
    for s in (-1, 1):
        ax.plot([s * 0.12, s * 0.32], [0, 0], color=AMBAR, lw=4, solid_capstyle="butt")
    ax.add_patch(Rectangle((-0.02, -0.02), 0.04, 0.04, color=AMBAR))
    # Cintas de velocidad (izquierda) y altitud (derecha)
    for x0, valor, paso, unidad in ((-0.98, 268, 10, "KT"), (0.66, 35000, 100, "FT")):
        ax.add_patch(Rectangle((x0, -0.62), 0.32, 1.24, color="#2a2f36"))
        for k in range(-5, 6):
            y = k * 0.11
            ax.plot([x0 + (0.28 if x0 < 0 else 0), x0 + (0.32 if x0 < 0 else 0.04)],
                    [y, y], color="white", lw=1)
            if k % 2 == 0 and k != 0:
                _texto(ax, x0 + 0.15, y, f"{valor + k * paso}", tam=7)
        ax.add_patch(Rectangle((x0, -0.07), 0.32, 0.14, facecolor="black",
                               edgecolor="white", lw=1.2))
        _texto(ax, x0 + 0.16, 0, f"{valor}", tam=9)
        _texto(ax, x0 + 0.16, 0.72, unidad, color=CIAN, tam=8)
    _texto(ax, -0.82, -0.75, "M.850", color=VERDE, tam=9)
    _texto(ax, 0.82, -0.75, "STD", color=CIAN, tam=9)
    # Rumbo
    ax.add_patch(Rectangle((-0.5, -0.98), 1.0, 0.2, color="#2a2f36"))
    for k, rumbo in enumerate(range(80, 105, 5)):
        x = -0.4 + k * 0.2
        ax.plot([x, x], [-0.8, -0.85], color="white", lw=1)
        _texto(ax, x, -0.9, f"{rumbo // 10:02d}" if rumbo % 10 == 0 else "", tam=7)
    ax.add_patch(Polygon([(-0.03, -0.76), (0.03, -0.76), (0, -0.81)], color=AMBAR))
    _texto(ax, 0, 0.86, "LNAV   VNAV PTH   A/P", color=VERDE, tam=8)


def nd(ax) -> None:
    """Arco de rumbo con ruta activa, puntos de paso y datos de viento."""
    th = np.linspace(np.radians(40), np.radians(140), 200)
    for r in (1.45, 0.95):
        ax.plot(r * np.cos(th), -0.85 + r * np.sin(th), color="white", lw=1.4 if r > 1 else 0.8,
                ls="-" if r > 1 else (0, (4, 4)))
    for a in range(40, 141, 5):
        t = np.radians(a)
        l = 0.07 if a % 10 == 0 else 0.035
        ax.plot([1.45 * np.cos(t), (1.45 - l) * np.cos(t)],
                [-0.85 + 1.45 * np.sin(t), -0.85 + (1.45 - l) * np.sin(t)], color="white", lw=1)
    ruta = np.array([(0, -0.85), (0.05, -0.2), (-0.18, 0.25), (-0.12, 0.62)])
    ax.plot(ruta[:, 0], ruta[:, 1], color=MAGENTA, lw=2)
    for (x, y), nombre in zip(ruta[1:], ("WPT01", "WPT02", "WPT03")):
        ax.plot(x, y, marker="D", ms=6, mfc="none", mec="white" if nombre != "WPT01" else MAGENTA)
        _texto(ax, x + 0.2, y, nombre, color="white" if nombre != "WPT01" else MAGENTA, tam=8)
    ax.plot([-0.06, 0.06, 0, -0.06], [-0.92, -0.92, -0.8, -0.92], color="white", lw=1.8)
    _texto(ax, -0.72, 0.88, "GS 492  TAS 489", tam=8)
    _texto(ax, -0.78, 0.76, "270°/45", tam=8)
    _texto(ax, 0.72, 0.88, "WPT01", color=MAGENTA, tam=8)
    _texto(ax, 0.72, 0.76, "41 NM", tam=8)
    _texto(ax, 0, 0.88, "HDG 092", color=VERDE, tam=9)


def eicas(ax) -> None:
    """Indicación de motores: cuatro relojes de N1 y EGT y avisos sin alertas."""
    from matplotlib.patches import Wedge

    for k in range(4):
        x = -0.72 + k * 0.48
        for y, valor, maximo, nombre in ((0.5, 88.4, 110.0, "N1"), (-0.05, 612, 1000, "EGT")):
            ax.add_patch(Wedge((x, y), 0.2, -30, 210, width=0.02, color="white"))
            ang = 210 - 240 * valor / maximo
            t = np.radians(ang)
            ax.plot([x, x + 0.18 * np.cos(t)], [y, y + 0.18 * np.sin(t)], color="white", lw=2)
            ax.add_patch(Wedge((x, y), 0.2, ang, 210, width=0.06, color="#5a5f66"))
            _texto(ax, x, y - 0.22, f"{valor:.1f}" if nombre == "N1" else f"{valor}", tam=8)
        if k == 0:
            _texto(ax, -0.95, 0.5, "N1", color=CIAN, tam=8)
            _texto(ax, -0.95, -0.05, "EGT", color=CIAN, tam=8)
    _texto(ax, 0, -0.55, "TAT -31C      FF 2.48 T/H", tam=8)
    _texto(ax, 0, -0.75, "FUEL  118.6 T", tam=9)
    _texto(ax, 0, 0.88, "CRZ   88.4  N1", color=VERDE, tam=9)


def mfd(ax) -> None:
    """Sinóptico de combustible: depósitos, conducciones y bombas."""
    from matplotlib.patches import Rectangle

    depositos = {"MAIN 1": (-0.85, 0.1), "MAIN 2": (-0.42, 0.1), "CTR": (0.0, 0.1),
                 "MAIN 3": (0.42, 0.1), "MAIN 4": (0.85, 0.1)}
    for nombre, (x, y) in depositos.items():
        ancho = 0.34 if nombre != "CTR" else 0.38
        ax.add_patch(Rectangle((x - ancho / 2, y - 0.22), ancho, 0.44, fill=False,
                               edgecolor="white", lw=1.4))
        _texto(ax, x, y + 0.1, nombre, color=CIAN, tam=7)
        _texto(ax, x, y - 0.08, "18.2" if nombre != "CTR" else "36.4", color=VERDE, tam=8)
    ax.plot([-0.85, 0.85], [-0.35, -0.35], color=VERDE, lw=2)
    for x in (-0.85, -0.42, 0.0, 0.42, 0.85):
        ax.plot([x, x], [-0.12, -0.35], color=VERDE, lw=2)
        ax.plot(x, -0.24, marker="o", ms=7, mfc=FONDO, mec=VERDE, mew=1.5)
    _texto(ax, 0, 0.8, "FUEL", tam=11)
    _texto(ax, 0, -0.6, "TOTAL 118.6 T     TEMP -28C", tam=8)


MARRON, MARRON_OSCURO, MARRON_CLARO = "#6f5b45", "#3e3226", "#8a735a"


def panel_superior(destino: Path, largo_px: int = 1600, ancho_px: int = 700) -> Path:
    """Panel de techo con la gama marrón de las cabinas de Boeing.

    Disposición genérica de proa a popa (izquierda a derecha de la imagen): módulos de
    interruptores y selectores de sistemas, la fila de mandos de extinción de los cuatro
    motores y del APU en rojo, y al fondo los paneles de disyuntores separados por una
    canaleta central oscura. Dibujo propio, sin reproducir ningún panel concreto.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle

    rng = np.random.default_rng(747)
    fig = plt.figure(figsize=(largo_px / 100, ancho_px / 100), dpi=100)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, largo_px)
    ax.set_ylim(0, ancho_px)
    ax.axis("off")
    fig.patch.set_facecolor(MARRON_OSCURO)
    ax.add_patch(Rectangle((0, 0), largo_px, ancho_px, color=MARRON))

    def modulo(x0, y0, w, h):
        ax.add_patch(Rectangle((x0, y0), w, h, facecolor=MARRON_CLARO, edgecolor=MARRON_OSCURO,
                               lw=2))
        for cx, cy in ((x0 + 6, y0 + 6), (x0 + w - 6, y0 + 6), (x0 + 6, y0 + h - 6),
                       (x0 + w - 6, y0 + h - 6)):
            ax.add_patch(Circle((cx, cy), 2.5, color=MARRON_OSCURO))      # tornillos

    # Tramo delantero: tres columnas de módulos de sistemas (0 a 55 % del largo)
    x_sis = 0.55 * largo_px
    for i in range(6):
        for j in range(3):
            w, h = x_sis / 6, ancho_px / 3
            x0, y0 = i * w + 4, j * h + 4
            modulo(x0, y0, w - 8, h - 8)
            for k in range(int(rng.integers(2, 5))):
                cx = x0 + (k + 0.8) * (w - 8) / 4.6
                cy = y0 + 0.55 * h
                tipo = rng.integers(0, 3)
                if tipo == 0:                    # pulsador con indicador
                    ax.add_patch(Rectangle((cx - 13, cy - 11), 26, 22, facecolor="#1b1b1b",
                                           edgecolor="#b9ad9a"))
                    if rng.random() < 0.35:
                        ax.add_patch(Rectangle((cx - 9, cy - 8), 18, 6,
                                               color=AMBAR if rng.random() < 0.5 else "white"))
                elif tipo == 1:                  # selector rotativo
                    ax.add_patch(Circle((cx, cy), 12, color="#1f1f1f"))
                    ax.plot([cx, cx + 8], [cy, cy + 7], color="white", lw=2)
                else:                            # interruptor de palanca
                    ax.add_patch(Circle((cx, cy), 7, color="#d9d4ca"))
                    ax.plot([cx, cx], [cy, cy + 16], color="#efebe4", lw=3)
                ax.add_patch(Rectangle((cx - 15, y0 + 0.2 * h), 30, 4, color="#e9e4da"))
    # Fila de mandos de extinción: cuatro motores y APU
    xf = x_sis + 10
    ax.add_patch(Rectangle((xf, 0), 0.1 * largo_px, ancho_px, color=MARRON))
    for k in range(5):
        cy = ancho_px * (0.12 + 0.18 * k)
        ax.add_patch(Rectangle((xf + 25, cy - 22), 0.1 * largo_px - 50, 44,
                               facecolor="#c0261d" if k < 4 else "#a31f18",
                               edgecolor="#2a0a08", lw=2))
    # Disyuntores en dos bloques con canaleta central
    x_dis = xf + 0.1 * largo_px + 10
    w_dis = largo_px - x_dis - 6
    ax.add_patch(Rectangle((x_dis, 0.46 * ancho_px), w_dis, 0.08 * ancho_px, color="#151515"))
    for y0, y1 in ((10, 0.44 * ancho_px), (0.56 * ancho_px, ancho_px - 10)):
        ax.add_patch(Rectangle((x_dis, y0), w_dis, y1 - y0, facecolor="#4a3d30",
                               edgecolor=MARRON_OSCURO))
        for x in np.arange(x_dis + 12, x_dis + w_dis - 6, 16):
            for y in np.arange(y0 + 12, y1 - 6, 18):
                ax.add_patch(Circle((x, y), 4.5, color="#0e0e0e"))
                ax.add_patch(Circle((x, y), 2.0, color="#cfc8bb"))
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino, dpi=100, facecolor=fig.get_facecolor())
    plt.close(fig)
    return destino


PANTALLAS = {"pfd": pfd, "nd": nd, "eicas": eicas, "mfd": mfd}


def generar(carpeta: Path = CARPETA) -> dict[str, Path]:
    import matplotlib.pyplot as plt

    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = {}
    for nombre, dibujo in PANTALLAS.items():
        fig, ax = _lienzo()
        dibujo(ax)
        rutas[nombre] = carpeta / f"{nombre}.png"
        fig.savefig(rutas[nombre], dpi=PIXELES / 4, facecolor=fig.get_facecolor())
        plt.close(fig)
    rutas["panel_superior"] = panel_superior(carpeta / "panel_superior.png")
    return rutas


if __name__ == "__main__":
    print(*generar().values(), sep="\n")
