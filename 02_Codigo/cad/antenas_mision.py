"""Antenas de misión del AF1 (747-8I), independiente de Blender: terminales SATCOM dentro del
radomo dorsal, palas VHF/UHF del modelo exterior y sonda HF en el estabilizador vertical.

Todas las cotas son hipótesis de diseño conceptual (las del VC-25 no son públicas):

- SATCOM_AEHF: terminal protegido AEHF, reflector de 0.80 m de diámetro inclinado 20° sobre un
  pedestal de 0.12 m, centrado en la estación del documento 13.5 m;
- SATCOM_KuKa: terminal de banda ancha Ku/Ka de antena plana de 0.70 × 0.35 m inclinada 20°
  sobre un pedestal de 0.08 m, centrado en 18.0 m; del orden de la apertura de un terminal
  comercial híbrido (radomo de 2.35 × 1.07 × 0.32 m [1]);
- Antena_HF: sonda de 1.50 m y 0.05 m de radio hacia proa en el borde de ataque del
  estabilizador vertical, a 1.0 m bajo su extremo.

Las palas VHF/UHF se toman del objeto «rakes» del modelo exterior, separadas por islas; la de
s ≈ 17.3-17.8 m (modelo) queda bajo el radomo y se elimina.

[1] Viasat, «Global Aero Terminal 5530», hoja de datos 815557-005.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

import radomo_dorsal as rd

HOLGURA_M = 0.03          # separación mínima entre terminal e interior del radomo


@dataclass(frozen=True)
class Terminal:
    nombre: str
    tipo: str             # 'plato' (reflector circular) o 'panel' (antena plana rectangular)
    s_doc: float          # estación del centro (documento, m)
    largo: float          # diámetro del plato o lado mayor del panel (m)
    ancho: float          # = largo en el plato; lado menor del panel (m)
    inclinacion_deg: float
    pedestal_alto: float
    pedestal_radio: float
    espesor: float = 0.06


TERMINALES = (
    Terminal("SATCOM_AEHF", "plato", 13.5, 0.80, 0.80, 20.0, 0.12, 0.12),
    Terminal("SATCOM_KuKa", "panel", 18.0, 0.70, 0.35, 20.0, 0.06, 0.10, espesor=0.05),
)

HF = {"nombre": "Antena_HF", "largo_m": 1.50, "radio_m": 0.05, "bajo_extremo_m": 1.0}

# Palas del objeto «rakes» (estación de proa en el modelo, m) → nombre; None = se elimina
PALAS = {
    17.26: None,                          # bajo el radomo SATCOM
    19.18: "Antena_VHF_Ventral_1",
    43.95: "Antena_UHF_Dorsal_1",
    48.27: "Antena_VHF_Dorsal_1",
    49.56: "Antena_VHF_Ventral_2",
    57.50: "Antena_UHF_Dorsal_2",
    74.12: None,                          # cara suelta de 4 vértices en el cono de cola
}


def pala_de(s_proa_modelo: float, tol: float = 0.15) -> tuple[bool, str | None]:
    """(reconocida, nombre) de la isla de «rakes» cuyo extremo de proa está en s_proa_modelo."""
    for s, n in PALAS.items():
        if abs(s - s_proa_modelo) < tol:
            return True, n
    return False, None


def u_radomo(s_doc: float) -> float:
    """Posición relativa (0 proa, 1 popa) de una estación del documento en el radomo."""
    return (s_doc - rd.S_DOC[0]) / (rd.S_DOC[1] - rd.S_DOC[0])


def envolvente(s_doc: float, y: float) -> float:
    """Altura interior del radomo sobre la piel (piel plana) en (s_doc, y); 0 fuera."""
    f = float(rd.perfil(u_radomo(s_doc)))
    b, h = 0.5 * rd.ANCHO_M * f, rd.ALTO_M * f
    if b <= 0 or abs(y) >= b:
        return 0.0
    return h * math.sqrt(1.0 - (y / b) ** 2)


def puntos(t: Terminal, n: int = 24) -> np.ndarray:
    """Puntos (s_doc, y, h sobre la piel) del contorno del terminal: pedestal y antena inclinada
    (cara frontal hacia proa y arriba). Sirven para comprobar que cabe en el radomo."""
    a = math.radians(t.inclinacion_deg)
    pts = []
    for th in np.linspace(0, 2 * math.pi, n, endpoint=False):     # pedestal
        for h in (0.0, t.pedestal_alto):
            pts.append((t.s_doc + t.pedestal_radio * math.cos(th), t.pedestal_radio * math.sin(th), h))
    # Antena: rectángulo o círculo en su plano local (u a lo largo, v transversal)
    if t.tipo == "plato":
        loc = [(0.5 * t.largo * math.cos(th), 0.5 * t.ancho * math.sin(th)) for th in np.linspace(0, 2 * math.pi, n)]
    else:
        loc = [(su * 0.5 * t.largo, sv * 0.5 * t.ancho) for su in (-1, 1) for sv in (-1, 1)]
    # El eje u se inclina en el plano longitudinal: borde de proa más alto que el de popa
    c_h = t.pedestal_alto + 0.5 * t.largo * math.sin(a) + t.espesor
    for u, v in loc:
        for e in (0.0, t.espesor):
            pts.append((t.s_doc - u * math.cos(a) + e * math.sin(a), v, c_h + u * math.sin(a) - e * math.cos(a)))
    return np.array(pts)


def holgura_min(t: Terminal) -> float:
    """Menor distancia vertical entre el terminal y el radomo (piel plana); negativa si lo atraviesa."""
    P = puntos(t)
    return float(min(envolvente(s, y) - h for s, y, h in P))
