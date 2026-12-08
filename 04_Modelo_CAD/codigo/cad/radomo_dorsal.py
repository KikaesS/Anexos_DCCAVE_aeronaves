"""Geometría del radomo dorsal SATCOM del AF1 (747-8I), independiente de Blender.

Carenado bajo de perfil de lágrima apoyado en la línea superior de la chepa, en el plano de
simetría, entre las estaciones del documento 10.6 y 21.0 m (capítulo 11, «Antenas y radomo
dorsal»). Las cotas del VC-25 no son públicas y se fijan como hipótesis de diseño conceptual:

- longitud 10.4 m: el tramo del centro de comunicaciones que cita la memoria, para alojar en
  tándem el terminal protegido AEHF y un terminal comercial Ku/Ka;
- anchura máxima 1.40 m y altura máxima sobre la piel 0.55 m: algo mayores que el radomo de un
  terminal comercial híbrido Ku/Ka (Viasat GAT-5530: 2.35 × 1.07 × 0.32 m [1]) por la mayor
  apertura del terminal AEHF; la altura coincide con la del perfil de la figura de verificación
  de MD-2 (07_Comprobaciones/codigo/verificacion_md2/md2_final.py).

[1] Viasat, «Global Aero Terminal 5530», hoja de datos 815557-005.
"""

from __future__ import annotations

import math

import numpy as np

S_DOC = (10.6, 21.0)          # estaciones del documento (m)
ANCHO_M = 1.40
ALTO_M = 0.55
U_MAX = 0.35                  # posición relativa del espesor máximo (lágrima: morro romo, cola larga)
EMPOTRADO_M = 0.03            # el apoyo baja bajo la piel para que no quede rendija


def perfil(u: np.ndarray | float) -> np.ndarray:
    """Factor de tamaño en [0, 1] a lo largo del radomo (u = 0 proa, 1 popa), máximo 1 en U_MAX."""
    u = np.clip(np.asarray(u, dtype=float), 0.0, 1.0)
    p = math.log(0.5) / math.log(U_MAX)                 # u^p = 0.5 en U_MAX
    return np.sin(np.pi * u ** p) ** 0.6


def seccion(f: float, z_piel, n_arco: int = 24, n_base: int = 8) -> np.ndarray:
    """Contorno cerrado (y, z) de la sección con factor f: semielipse sobre la piel y base empotrada.

    z_piel(y) devuelve la cota de la piel en el plano de la sección.
    """
    b, h = 0.5 * ANCHO_M * f, ALTO_M * f
    th = np.linspace(0.0, np.pi, n_arco + 1)
    ys = b * np.cos(th)
    arco = [(y, z_piel(y) + h * math.sin(t)) for y, t in zip(ys, th)]
    yb = np.linspace(-b, b, n_base + 1)[1:-1]
    base = [(y, z_piel(y) - EMPOTRADO_M) for y in yb]
    return np.array(arco + base)
