"""Reparto de pósteres a lo largo de los mamparos, independiente de Blender.

Cada cara de mamparo se describe por muestras transversales y (m) marcadas como libres u ocupadas
(puertas, muebles, estructura). Las muestras libres consecutivas forman intervalos; los pósteres se
asignan por turno rotatorio a los intervalos en que caben y cada grupo se centra en su intervalo.
"""

from __future__ import annotations

from collections.abc import Sequence


def intervalos_desde_muestras(ys: Sequence[float], libres: Sequence[bool], paso: float) -> list[tuple[float, float]]:
    """Intervalos [a, b] cubiertos por muestras libres consecutivas; cada muestra representa una
    franja de anchura `paso` centrada en ella."""
    out: list[tuple[float, float]] = []
    inicio = previo = None
    for y, ok in zip(ys, libres):
        if ok:
            if inicio is None:
                inicio = y
            previo = y
        elif inicio is not None:
            out.append((inicio - paso / 2, previo + paso / 2))
            inicio = None
    if inicio is not None:
        out.append((inicio - paso / 2, previo + paso / 2))
    return out


def _longitud(anchos: Sequence[float], sep: float) -> float:
    return sum(anchos) + sep * max(len(anchos) - 1, 0)


def repartir(intervalos: Sequence[tuple[float, float]], anchos: Sequence[float],
             sep: float = 0.15, borde: float = 0.05) -> tuple[list[tuple[int, int, float]], list[int]]:
    """Asigna los pósteres (en orden) a los intervalos por turno rotatorio.

    Devuelve (colocados, sobrantes): colocados es una lista (intervalo, póster, y_centro) y
    sobrantes los índices de pósteres que no caben en ningún intervalo."""
    grupos: list[list[int]] = [[] for _ in intervalos]
    sobrantes: list[int] = []
    turno = 0
    n = len(intervalos)
    for k, w in enumerate(anchos):
        for d in range(n):
            i = (turno + d) % n
            a, b = intervalos[i]
            if _longitud([anchos[j] for j in grupos[i]] + [w], sep) <= (b - a) - 2 * borde + 1e-9:
                grupos[i].append(k)
                turno = i + 1
                break
        else:
            sobrantes.append(k)
    colocados: list[tuple[int, int, float]] = []
    for i, g in enumerate(grupos):
        if not g:
            continue
        a, b = intervalos[i]
        y = 0.5 * (a + b) - 0.5 * _longitud([anchos[j] for j in g], sep)
        for k in g:
            colocados.append((i, k, y + anchos[k] / 2))
            y += anchos[k] + sep
    return colocados, sobrantes
