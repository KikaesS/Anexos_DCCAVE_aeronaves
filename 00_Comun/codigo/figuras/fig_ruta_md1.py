"""Mapa de la ruta de la misión MD-1: Joint Base Andrews - Tokio Haneda, con el alternativo.

La ortodrómica KADW-RJTT cruza Chukotka, Kamchatka y el mar de Ojotsk. La ruta de la
misión pasa por la vertical de Elmendorf (Alaska) y sigue por el Pacífico norte a más de
150 nm del territorio ruso. Cada tramo entre puntos de paso es una geodésica sobre el
elipsoide WGS84 (pyproj), dibujada en una proyección
acimutal equidistante centrada en el Pacífico norte. Las costas proceden de Natural
Earth (escala 1:110 millones), que cartopy
descarga la primera vez que se ejecuta el script.

Uso:
    python 00_Comun/codigo/figuras/fig_ruta_md1.py
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from pyproj import Geod

from estilo import (ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, VERDE, VERDE_OSCURO,
                    aplicar_estilo, ruta_salida)

NM_EN_M = 1852.0
GEOD = Geod(ellps="WGS84")


@dataclass(frozen=True)
class Aerodromo:
    oaci: str
    nombre: str
    lat: float
    lon: float


KADW = Aerodromo("KADW", "Joint Base Andrews", 38.8108, -76.8670)
RJTT = Aerodromo("RJTT", "Tokio Haneda", 35.5523, 139.7798)
# Narita: coordenadas del catálogo de aeropuertos de ALAS 1.3.1 (alas-config/data/airports.json)
RJAA = Aerodromo("RJAA", "Tokio Narita (alternativo)", 35.7720, 140.3929)
PAED = Aerodromo("PAED", "Elmendorf", 61.2513, -149.8065)

# Puntos de paso de la ruta: vertical de Elmendorf y dos puntos oceánicos del Pacífico
# norte que mantienen la ruta lejos de las islas del Comandante, Kamchatka y las Kuriles
RUTA_MD1 = (
    KADW,
    PAED,
    Aerodromo("P1", "52° N 170° E", 52.0, 170.0),
    Aerodromo("P2", "45° N 155° E", 45.0, 155.0),
    RJTT,
)

# Etiquetas del mapa; Narita está a unas 33 nm de Haneda y su etiqueta va por encima
ETIQUETAS = {
    "KADW": "KADW, Joint Base Andrews",
    "RJTT": "RJTT, Tokio Haneda",
    "RJAA": "RJAA, Narita\n(alternativo)",
}


def distancia_nm(a: Aerodromo, b: Aerodromo) -> float:
    """Distancia geodésica sobre el elipsoide WGS84, en millas náuticas."""
    _, _, d = GEOD.inv(a.lon, a.lat, b.lon, b.lat)
    return d / NM_EN_M


def geodesica(a: Aerodromo, b: Aerodromo, n: int = 200) -> tuple[np.ndarray, np.ndarray]:
    """Puntos intermedios (lon, lat) de la geodésica entre a y b, extremos incluidos."""
    pts = GEOD.npts(a.lon, a.lat, b.lon, b.lat, n)
    lon = np.array([a.lon] + [p[0] for p in pts] + [b.lon])
    lat = np.array([a.lat] + [p[1] for p in pts] + [b.lat])
    return lon, lat


def distancia_ruta_nm(ruta: tuple[Aerodromo, ...] = RUTA_MD1) -> float:
    """Longitud de la ruta como suma de geodésicas entre puntos de paso, en nm."""
    return sum(distancia_nm(a, b) for a, b in zip(ruta, ruta[1:]))


def trazado_ruta(ruta: tuple[Aerodromo, ...] = RUTA_MD1,
                 n: int = 120) -> tuple[np.ndarray, np.ndarray]:
    """Puntos (lon, lat) de la ruta completa, tramo a tramo."""
    tramos = [geodesica(a, b, n) for a, b in zip(ruta, ruta[1:])]
    lon = np.concatenate([t[0] if i == 0 else t[0][1:] for i, t in enumerate(tramos)])
    lat = np.concatenate([t[1] if i == 0 else t[1][1:] for i, t in enumerate(tramos)])
    return lon, lat


def redondeo_10(x: float) -> int:
    return int(round(x / 10.0) * 10)


def generar(salida: Path | None = None) -> Path:
    aplicar_estilo()
    salida = salida or ruta_salida("4_mision_conops", "ruta_md1.svg")
    proj = ccrs.AzimuthalEquidistant(central_longitude=-160, central_latitude=52)
    fig = plt.figure(figsize=(ANCHO_TEXTO_IN, ANCHO_TEXTO_IN * 0.55))
    ax = fig.add_subplot(1, 1, 1, projection=proj)
    ax.add_feature(cfeature.LAND.with_scale("110m"), facecolor="#eeeeee", edgecolor="none")
    ax.add_feature(cfeature.COASTLINE.with_scale("110m"), edgecolor=GRIS, linewidth=0.4)
    ax.gridlines(color=GRIS_CLARO, linewidth=0.4, linestyle=":")
    ax.spines["geo"].set_edgecolor(GRIS)
    ax.spines["geo"].set_linewidth(0.6)

    pc = ccrs.PlateCarree()
    lon, lat = trazado_ruta()
    xy = proj.transform_points(pc, lon, lat)
    ax.plot(xy[:, 0], xy[:, 1], color=VERDE_OSCURO, lw=1.6,
            label=f"MD-1: KADW–RJTT (≈ {redondeo_10(distancia_ruta_nm())} nmi)")
    lon_a, lat_a = geodesica(RJTT, RJAA, 20)
    xy_a = proj.transform_points(pc, lon_a, lat_a)
    ax.plot(xy_a[:, 0], xy_a[:, 1], color=VERDE, lw=1.1, ls=(0, (3, 2)),
            label=f"Alternativo, solo reserva (≈ {round(distancia_nm(RJTT, RJAA))} nmi)")
    margen_x, margen_y = 9.0e5, 9.0e5
    ax.set_extent([xy[:, 0].min() - 2.4 * margen_x, xy[:, 0].max() + margen_x,
                   xy[:, 1].min() - 1.6 * margen_y, xy[:, 1].max() + 1.5 * margen_y], crs=proj)
    for a, dx, dy, ha in ((KADW, -6, 11, "right"), (RJTT, 6, -10, "left"), (RJAA, -6, 14, "right")):
        x, y = proj.transform_point(a.lon, a.lat, pc)
        ax.plot(x, y, "o", ms=4, color=GRIS_OSCURO, zorder=5)
        ax.annotate(ETIQUETAS[a.oaci], xy=(x, y), xytext=(dx, dy),
                    textcoords="offset points", ha=ha, va="center", fontsize=7,
                    color=GRIS_OSCURO,
                    bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.8})
    ax.legend(loc="lower right", fontsize=7, frameon=True, framealpha=0.9,
              edgecolor=GRIS_CLARO)

    fig.savefig(salida)
    fig.savefig(salida.with_suffix(".png"), dpi=300)
    plt.close(fig)
    return salida


if __name__ == "__main__":
    print(f"Figura generada: {generar()}")
