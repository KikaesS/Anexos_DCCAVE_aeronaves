"""Lectura de los datos exportados por ALAS (alas.plot-data/1 y design_database)."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import csv
import json
from collections import OrderedDict
from pathlib import Path

RAIZ = _RP("")
CASO_747 = RAIZ / "03_Simulaciones_ALAS/resultados/ALAS_747_8i/2026-11-21_MD1_analisis"
CASO_RAYMER = (
    RAIZ / "03_Simulaciones_ALAS/resultados/21112026_ALAS_v1.5_v2/Raymer/ajuste/Raymer_MD1_tren_mas060cm"
)
CFD = RAIZ / "06_OpenFOAM/aircraft_cfd_drag_simple"


def leer_series(ruta: Path) -> "OrderedDict[tuple[int, str], dict[str, list[float]]]":
    """Agrupa un CSV de ALAS por (panel, serie); conserva las columnas x e y."""
    with ruta.open(encoding="utf-8") as f:
        filas = csv.DictReader(linea for linea in f if not linea.startswith("#"))
        series: OrderedDict[tuple[int, str], dict[str, list[float]]] = OrderedDict()
        for fila in filas:
            if not fila["x"] or not fila["y"]:
                continue
            try:
                x, y = float(fila["x"]), float(fila["y"])
            except ValueError:
                continue
            s = series.setdefault((int(fila["panel"]), fila["series"]), {"x": [], "y": []})
            s["x"].append(x)
            s["y"].append(y)
    return series


def base_datos(caso: Path) -> dict:
    """Devuelve design_database.json de una pasada de ALAS."""
    return json.loads((caso / "design_database.json").read_text(encoding="utf-8"))


def leer_csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def leer_grafico(caso: Path, nombre: str) -> dict:
    """Devuelve el JSON alas.plot-data/1 de plots/<nombre>.json."""
    return json.loads((caso / "plots" / f"{nombre}.json").read_text(encoding="utf-8"))


def series_panel(grafico: dict, panel: int) -> list[dict]:
    """Series de un panel (base 1) con x, y, x2, y2 como arreglos de NumPy."""
    import numpy as np

    salida = []
    for s in grafico["panels"][panel - 1]["series"]:
        salida.append({
            "nombre": s["name"],
            "tipo": s["kind"],
            "color": s.get("color"),
            **{k: np.asarray(s.get(k) or [], dtype=float) for k in ("x", "y", "x2", "y2")},
        })
    return salida


def serie(grafico: dict, panel: int, clave: str | int) -> dict:
    """Serie por nombre o por posición (base 0) dentro de un panel (base 1)."""
    lista = series_panel(grafico, panel)
    if isinstance(clave, int):
        return lista[clave]
    for s in lista:
        if s["nombre"] == clave:
            return s
    raise KeyError(f"serie {clave!r} no encontrada en el panel {panel}")


def buscar_clave(obj, clave: str):
    """Primer valor asociado a `clave` en un JSON anidado (None si no existe)."""
    if isinstance(obj, dict):
        if clave in obj:
            return obj[clave]
        for v in obj.values():
            r = buscar_clave(v, clave)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = buscar_clave(v, clave)
            if r is not None:
                return r
    return None
