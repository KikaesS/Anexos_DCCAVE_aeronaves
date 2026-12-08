"""Criterios de recorte del modelo de cabina A350 (preparar_cabina_a350.py), independientes de Blender.

Coordenadas del modelo original (metros, morro hacia -x, eje de simetría en y = Y_EJE, suelo
en z = Z_SUELO). La región de mandos abarca desde la visera hasta detrás del pedestal.
"""

from __future__ import annotations

import numpy as np

Y_EJE = 309.30
Z_SUELO = -0.28
REGION_X = (200.40, 202.70)
SEMIANCHO_REGION = 1.40
REGION_Z = (-0.40, 1.25)
LADO_MAX = 1.60
SEMIANCHO_CENTRO = 0.85      # centro de pieza más alejado del eje (deja fuera los montantes de ventana)

# Objeto del .glb -> papel: conservar entero, recortar por piezas, pantalla (cambio de material) o None (descartar)
PAPELES = {"ControlPanels": "conservar", "Button Set": "recortar", "CockpitShell": "recortar",
           "UpperNavScreen": "pantalla", "Chair": None, "RoofUnwrap": None, "Windows": None}


def papel_objeto(nombre: str):
    for clave, papel in PAPELES.items():
        if nombre.startswith(clave):
            return papel
    return None


def conservar(P: np.ndarray) -> bool:
    """Una pieza se conserva si cae entera en la región de mandos, su centro está a menos de
    SEMIANCHO_CENTRO del eje y ninguna de sus cotas supera LADO_MAX."""
    lo, hi = P.min(0), P.max(0)
    return bool(abs(0.5 * (lo[1] + hi[1]) - Y_EJE) <= SEMIANCHO_CENTRO
                and lo[0] >= REGION_X[0] and hi[0] <= REGION_X[1]
                and np.all(np.abs(P[:, 1] - Y_EJE) <= SEMIANCHO_REGION)
                and lo[2] >= REGION_Z[0] and hi[2] <= REGION_Z[1]
                and np.ptp(P, axis=0).max() <= LADO_MAX)


def rellenar_huecos(mascara: np.ndarray, hueco_max: int) -> np.ndarray:
    """Cierra en filas y columnas los huecos de hasta hueco_max píxeles entre píxeles marcados."""
    m = mascara.copy()
    for eje in (1, 0):
        mm = m if eje == 1 else m.T
        for fila in mm:
            idx = np.flatnonzero(fila)
            if len(idx) > 1:
                for a, b in zip(idx[:-1], idx[1:]):
                    if 1 < b - a <= hueco_max:
                        fila[a:b] = True
    return m


def mascara_pantalla(rgb: np.ndarray, hueco_max: int = 60) -> np.ndarray:
    """Píxeles de las zonas azules de la textura de pantallas (imagen de arranque con logotipo y textos),
    con los huecos de las letras cerrados. rgb: (alto, ancho, 3) en [0, 1]."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return rellenar_huecos((b > 0.45) & (b > r + 0.25) & (b > g + 0.25), hueco_max)


def pantalla_neutra(rgb: np.ndarray, emision: bool, mascara: np.ndarray) -> np.ndarray:
    """Sustituye la zona de pantalla por una pantalla encendida uniforme; el resto (marcos) no cambia."""
    out = rgb.copy()
    out[mascara] = (0.06, 0.15, 0.30) if emision else (0.015, 0.025, 0.05)
    return out


def mapa_neutro(rgb: np.ndarray, mascara: np.ndarray, normal: bool) -> np.ndarray:
    """Borra el relieve o el brillo del logotipo en los mapas de datos de la pantalla: normal plana
    (0.5, 0.5, 1) o, en rugosidad y metalicidad, la mediana de la zona de pantalla."""
    out = rgb.copy()
    if mascara.any():
        out[mascara] = (0.5, 0.5, 1.0) if normal else np.median(rgb[mascara], axis=0)
    return out


def piezas_sueltas(caras, n_vertices: int) -> list[set[int]]:
    """Componentes conexas por caras compartidas (unión y búsqueda); los vértices sueltos forman su propia pieza."""
    padre = list(range(n_vertices))

    def raiz(i: int) -> int:
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    for f in caras:
        r0 = raiz(f[0])
        for v in f[1:]:
            r = raiz(v)
            if r != r0:
                padre[r] = r0
    grupos: dict[int, set[int]] = {}
    for i in range(n_vertices):
        grupos.setdefault(raiz(i), set()).add(i)
    return list(grupos.values())
