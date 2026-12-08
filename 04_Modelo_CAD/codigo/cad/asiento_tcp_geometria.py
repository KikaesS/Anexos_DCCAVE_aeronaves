"""Geometría paramétrica del asiento plegable de tripulante de cabina (TCP), independiente de Blender.

Sistema local: x desde la cara del mamparo hacia donde mira el ocupante, y lateral centrado,
z desde el suelo. Unidades en metros. Asiento desplegado, con respaldo y reposacabezas
acolchados sobre dos raíles, bandeja con cojín, escuadras laterales, arnés de cuatro puntos
con hebilla giratoria y caja de estiba bajo el asiento. Las cotas se estiman a partir de
asientos de tripulante habituales; no proceden de un plano.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import aseo_geometria as ag


# Atlas de color de los asientos de pasajero ("Seat", maximmus, CC BY 4.0), de 1024 x 1024 píxeles.
# Regiones (x0, y0, x1, y1) en píxeles, con y hacia abajo, y pieza del asiento que las usa.
LADO_ATLAS = 1024
REGIONES = {"respaldo": (50, 60, 240, 265), "cojin": (250, 395, 430, 540), "cabezal": (500, 412, 650, 470),
            "metal": (250, 703, 380, 720)}
PIEZA_REGION = {"Back_Cushion": "respaldo", "Seat_Cushion": "cojin", "Headrest": "cabezal", "Rail_L": "metal",
                "Rail_R": "metal", "Bracket_L": "metal", "Bracket_R": "metal", "Seat_Pan": "metal",
                "Stowage_Box": "metal"}


@dataclass(frozen=True)
class Cotas:
    ancho: float = 0.46
    y_rail: float = 0.215                    # eje de cada raíl
    seccion_rail: float = 0.03
    z_rail: tuple[float, float] = (0.05, 1.40)
    respaldo_x: tuple[float, float] = (0.03, 0.11)
    respaldo_z: tuple[float, float] = (0.52, 1.12)
    semiancho_respaldo: float = 0.195
    cabezal_x: tuple[float, float] = (0.03, 0.12)
    cabezal_z: tuple[float, float] = (1.16, 1.38)
    semiancho_cabezal: float = 0.13
    bandeja_x: tuple[float, float] = (0.04, 0.44)
    z_bandeja: tuple[float, float] = (0.42, 0.44)
    z_cojin: float = 0.50
    semiancho_asiento: float = 0.205
    y_escuadra: tuple[float, float] = (0.212, 0.222)
    caja_x: tuple[float, float] = (0.005, 0.11)
    caja_z: tuple[float, float] = (0.08, 0.36)
    ancho_cinta: float = 0.045
    espesor_cinta: float = 0.003
    x_hebilla: float = 0.24
    r_hebilla: float = 0.04

    @property
    def fondo(self) -> float:
        return self.bandeja_x[1]


def escuadra(c: Cotas = Cotas()) -> np.ndarray:
    """Contorno (x, z) de la escuadra lateral que une el raíl con la bandeja desplegada."""
    x1 = 0.30
    return np.array(((0.0, 0.36), (0.03, 0.36), (x1, c.z_bandeja[0]), (x1, c.z_bandeja[1]), (0.03, 0.60), (0.0, 0.60)))


def cinta(p0, p1, normal, ancho: float, espesor: float) -> ag.Malla:
    """Tramo recto de cincha: prisma de sección ancho x espesor entre p0 y p1, apoyado sobre la cara de normal dada."""
    p0, p1, n = (np.asarray(v, float) for v in (p0, p1, normal))
    d = p1 - p0
    n = n - d * (n @ d) / (d @ d)                 # normal perpendicular al tramo
    n /= np.linalg.norm(n)
    w = np.cross(n, d)
    w /= np.linalg.norm(w)
    sec = np.array((-w * ancho / 2, w * ancho / 2, w * ancho / 2 + n * espesor, -w * ancho / 2 + n * espesor))
    return ag.malla_anillos([p0 + sec, p1 + sec])


def arnes(c: Cotas = Cotas()) -> ag.Malla:
    """Arnés de cuatro puntos: tirantes por el respaldo y el cojín, y cinturón ventral hasta la hebilla."""
    a, t = c.ancho_cinta, c.espesor_cinta
    xr = c.respaldo_x[1] + 0.001
    zc = c.z_cojin + 0.001
    tramos = []
    for s in (-1, 1):
        p_alto = (xr, s * 0.07, c.respaldo_z[1] - 0.02)
        p_bajo = (xr, s * 0.05, c.respaldo_z[0] + 0.04)
        p_cojin = (xr + 0.02, s * 0.05, zc)
        p_hebilla = (c.x_hebilla - c.r_hebilla * 0.6, s * 0.03, zc)
        tramos += [cinta(p_alto, p_bajo, (1, 0, 0), a, t),
                   cinta(p_bajo, p_cojin, (1, 0, 1), a, t),
                   cinta(p_cojin, p_hebilla, (0, 0, 1), a, t),
                   cinta((c.bandeja_x[0] + 0.03, s * (c.semiancho_asiento - 0.01), zc),
                         (c.x_hebilla - 0.01, s * c.r_hebilla * 0.8, zc), (0, 0, 1), a, t)]
    return ag.unir(*tramos)


def hebilla(c: Cotas = Cotas(), n: int = 32) -> ag.Malla:
    """Hebilla giratoria: disco sobre el cojín con mando central."""
    z = c.z_cojin + 0.001 + c.espesor_cinta
    return ag.unir(ag.cilindro((c.x_hebilla, 0.0, z), (c.x_hebilla, 0.0, z + 0.012), c.r_hebilla, n),
                   ag.cilindro((c.x_hebilla, 0.0, z + 0.012), (c.x_hebilla, 0.0, z + 0.02), 0.015, n))
