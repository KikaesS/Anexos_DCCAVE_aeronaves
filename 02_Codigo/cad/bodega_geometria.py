"""Geometría auxiliar de los equipos de bodega y descanso (contenedores AKE, cargador, literas),
independiente de Blender."""

from __future__ import annotations

import numpy as np

# Contenedor AKE (LD-3), contorno IATA E. Sección (u, v) = (distancia al eje hacia fuera, altura), m.
# Base 1.562 m, anchura total 2.007 m, altura 1.626 m y fondo 1.534 m [1], [2]. Las fuentes no acotan
# la altura del chaflán: se toma 0.66 m (hipótesis de modelado, la misma del contorno LD-1 anterior).
# [1] DSV, «LD3 - AKE - AVE container». [2] Dokasch, «AKE (LD3)».
BASE_AKE, ANCHO_AKE, ALTO_AKE, FONDO_AKE = 1.562, 2.007, 1.626, 1.534
ALTO_CHAFLAN_AKE = 0.66
U0_AKE = 0.02                       # holgura respecto al plano de simetría
PERFIL_AKE = ((U0_AKE, 0.0), (U0_AKE + BASE_AKE, 0.0), (U0_AKE + ANCHO_AKE, ALTO_CHAFLAN_AKE),
              (U0_AKE + ANCHO_AKE, ALTO_AKE), (U0_AKE, ALTO_AKE))


def desplazar_poligono(poligono, d: float) -> np.ndarray:
    """Polígono convexo desplazado d hacia dentro (d > 0), por intersección de las rectas de sus lados."""
    P = np.asarray(poligono, float)
    if np.cross(P[1] - P[0], P[2] - P[1]) < 0:        # se trabaja en sentido antihorario
        return desplazar_poligono(P[::-1], d)[::-1]
    n = len(P)
    lados = []
    for i in range(n):
        t = P[(i + 1) % n] - P[i]
        t = t / np.linalg.norm(t)
        normal_in = np.array((-t[1], t[0]))
        lados.append((P[i] + d * normal_in, t))
    out = []
    for i in range(n):
        (a, ta), (b, tb) = lados[i - 1], lados[i]
        s = np.linalg.solve(np.column_stack([ta, -tb]), b - a)
        out.append(a + s[0] * ta)
    return np.array(out)


def posiciones_rodillos(largo: float, paso: float, margen: float) -> np.ndarray:
    """Posiciones equiespaciadas de los rodillos de una cinta, con paso no mayor que el dado."""
    n = int(np.ceil((largo - 2 * margen) / paso)) + 1
    return np.linspace(margen, largo - margen, max(n, 2))
