"""Textura de la bandera de Estados Unidos con las proporciones oficiales, independiente de Blender.

Proporciones de la Orden Ejecutiva 10834 (1959), que desarrolla 4 U.S.C. §1-2 [1]: alto A = 1,
largo B = 1.9, cantón C = 7/13 de alto y D = 0.76 de largo, 13 franjas de alto L = 1/13 (siete rojas,
la primera y la última rojas), 50 estrellas de cinco puntas de diámetro K = 0.0616 en nueve filas
alternas de 6 y 5, con separaciones E = F = 0.054 (vertical) y G = H = 0.063 (horizontal).
Colores habituales «Old Glory Red» #B22234 y «Old Glory Blue» #3C3B6E.

[1] Executive Order 10834, «Proportions and sizes of flags and position of stars», 21-08-1959,
    24 FR 6865; 4 U.S.C. §1-2.
"""

from __future__ import annotations

import numpy as np

ROJO = np.array((0xB2, 0x22, 0x34)) / 255.0
AZUL = np.array((0x3C, 0x3B, 0x6E)) / 255.0
BLANCO = np.ones(3)
B, C, D, E, G, K = 1.9, 7 / 13, 0.76, 0.054, 0.063, 0.0616


def centros_estrellas() -> np.ndarray:
    """Centros (u, v) de las 50 estrellas en unidades del alto, con v medida desde arriba."""
    out = []
    for fila in range(9):
        v = E + fila * E
        cols = range(6) if fila % 2 == 0 else range(5)
        for c in cols:
            u = G + (2 * c + (fila % 2)) * G
            out.append((u, v))
    return np.array(out)


def _dentro_estrella(du: np.ndarray, dv: np.ndarray, r: float) -> np.ndarray:
    """Puntos dentro de una estrella de cinco puntas de radio exterior r con una punta hacia arriba
    (dv hacia abajo)."""
    ri = r * np.sin(np.radians(18)) / np.sin(np.radians(126))      # radio interior de la estrella regular
    t = np.arctan2(du, -dv)                                          # ángulo desde la punta superior
    rho = np.hypot(du, dv)
    a = np.mod(t + np.pi / 5, 2 * np.pi / 5) - np.pi / 5             # ángulo respecto a la punta más próxima
    # Límite del sector: recta entre la punta (r, 0) y el vértice interior (ri, ±36°) en polares
    p1 = np.array((r, 0.0))
    p2 = np.array((ri * np.cos(np.pi / 5), ri * np.sin(np.pi / 5)))
    n = np.array((p2[1] - p1[1], -(p2[0] - p1[0])))
    n /= np.linalg.norm(n)
    x, y = rho * np.cos(np.abs(a)), rho * np.sin(np.abs(a))
    return (x - p1[0]) * n[0] + (y - p1[1]) * n[1] <= 0             # mismo lado de la arista que el centro


def bandera(alto_px: int = 600, sobre: int = 2) -> np.ndarray:
    """Imagen RGB en [0, 1] de alto × round(1.9 · alto) px, fila 0 arriba."""
    h, w = alto_px * sobre, round(B * alto_px) * sobre
    v = (np.arange(h) + 0.5) / h                                     # 0 arriba, 1 abajo (unidades del alto)
    u = (np.arange(w) + 0.5) / h
    U, V = np.meshgrid(u, v)
    img = np.empty((h, w, 3))
    franja = np.floor(V * 13).astype(int)
    img[:] = np.where((franja % 2 == 0)[..., None], ROJO, BLANCO)
    canton = (U < D) & (V < C)
    img[canton] = AZUL
    estrella = np.zeros_like(canton)
    for uc, vc in centros_estrellas():
        cerca = canton & (np.abs(U - uc) < K) & (np.abs(V - vc) < K)
        estrella[cerca] |= _dentro_estrella(U[cerca] - uc, V[cerca] - vc, K / 2)
    img[estrella] = BLANCO
    return img.reshape(alto_px, sobre, w // sobre, sobre, 3).mean((1, 3))
