"""Perfil lateral del fuselaje del CAD (747-8I de Blender) en el plano de simetría.

Exporta las mallas visibles de 04_Modelo_CAD/modelos/boeing-747-8i/source/747_8i_sin_tren.blend con
Blender en segundo plano, corta la superficie por el plano y = 0 y guarda el contorno
exterior superior e inferior de los primeros metros en
07_Comprobaciones/resultados/verificacion_md2/perfil_morro_cad.csv. La distancia se mide desde el morro
y la altura, desde el vientre de la sección constante. Uso desde 02_Codigo:

    python -m verificacion_md2.perfil_morro_cad
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import csv
import subprocess
import tempfile
from pathlib import Path

import numpy as np

RAIZ = _RP("")
BLEND = RAIZ / "07_CAD" / "boeing-747-8i" / "source" / "747_8i_sin_tren.blend"
BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
CSV = RAIZ / "03_Resultados" / "verificacion_md2" / "perfil_morro_cad.csv"
LONGITUD_M = 40.0
PASO_M = 0.05

_EXPORTAR = '''
import bpy, sys
bpy.ops.object.select_all(action="DESELECT")
for o in bpy.data.objects:
    if o.type == "MESH" and o.visible_get() and o.name == "fuselage":
        o.select_set(True)
bpy.ops.wm.stl_export(filepath=sys.argv[-1], export_selected_objects=True,
                      apply_modifiers=True)
'''


def densificar(puntos: np.ndarray, lineas: np.ndarray, paso: float = 0.02) -> np.ndarray:
    """Puntos repartidos cada `paso` metros a lo largo de las polilíneas del corte."""
    salida, i = [puntos], 0
    while i < len(lineas):
        n = int(lineas[i])
        idx = lineas[i + 1:i + 1 + n]
        for a, b in zip(idx[:-1], idx[1:]):
            pa, pb = puntos[a], puntos[b]
            k = max(2, int(np.linalg.norm(pb - pa) / paso) + 1)
            salida.append(pa + np.linspace(0.0, 1.0, k)[:, None] * (pb - pa))
        i += n + 1
    return np.vstack(salida)


def contorno(puntos: np.ndarray, x_morro: float, sentido: float) -> tuple[np.ndarray, ...]:
    """Envolvente superior e inferior del corte, en función de la distancia al morro."""
    d = sentido * (x_morro - puntos[:, 0])
    z = puntos[:, 2]
    dd = np.arange(0.0, LONGITUD_M + PASO_M / 2, PASO_M)
    sup, inf = np.full(dd.size, np.nan), np.full(dd.size, np.nan)
    for i, di in enumerate(dd):
        sel = np.abs(d - di) < PASO_M
        if sel.any():
            sup[i], inf[i] = z[sel].max(), z[sel].min()
    return dd, sup, inf


def extraer() -> Path:
    import pyvista as pv

    with tempfile.TemporaryDirectory() as tmp:
        guion, stl = Path(tmp) / "exp.py", Path(tmp) / "fus.stl"
        guion.write_text(_EXPORTAR, encoding="utf-8")
        subprocess.run([str(BLENDER), "-b", str(BLEND), "--python", str(guion), "--", str(stl)],
                       capture_output=True, timeout=600, check=True)
        corte = pv.read(stl).slice(normal="y", origin=(0, 0, 0))
    p = densificar(np.asarray(corte.points), np.asarray(corte.lines))
    # El morro del modelo apunta hacia +x.
    dd, sup, inf = contorno(p, float(p[:, 0].max()), 1.0)
    # El pozo del tren de morro abre el casco: donde el corte queda por encima del
    # contorno ya recorrido, se interpola entre los tramos de piel exterior.
    hueco = inf > np.fmin.accumulate(inf) + 0.05
    inf[hueco] = np.interp(dd[hueco], dd[~hueco], inf[~hueco])
    vientre = float(np.nanmin(inf))
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["distancia_morro_m", "z_superior_m", "z_inferior_m"])
        for a, b, c in zip(dd, sup - vientre, inf - vientre):
            if np.isfinite(b):
                w.writerow([f"{a:.3f}", f"{b:.4f}", f"{c:.4f}"])
    return CSV


def leer() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Distancia al morro, z superior y z inferior (m), con z = 0 en el vientre."""
    datos = np.loadtxt(CSV if CSV.exists() else extraer(), delimiter=",", skiprows=1)
    return datos[:, 0], datos[:, 1], datos[:, 2]


if __name__ == "__main__":
    print(extraer())
