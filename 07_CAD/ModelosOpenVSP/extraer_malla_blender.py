"""Exporta la malla del modelo Blender del 747-8I a un archivo .npz.

Cada objeto de malla se guarda triangulado y en coordenadas globales de Blender
(sin escalar): '<nombre>/v' (vértices, N×3) y '<nombre>/t' (triángulos, M×3).
El cambio al sistema del ACAP se realiza después en geometria_referencia.py.

Uso (modo headless):
    blender -b ../boeing-747-8i/source/748.blend --python extraer_malla_blender.py -- malla_blender.npz
"""

import sys

import bmesh
import bpy
import numpy as np


def malla_global(obj: bpy.types.Object) -> tuple[np.ndarray, np.ndarray]:
    """Vértices y triángulos del objeto, con modificadores y matrix_world aplicados."""
    deps = bpy.context.evaluated_depsgraph_get()
    obj_eval = obj.evaluated_get(deps)
    malla = obj_eval.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(malla)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.transform(obj.matrix_world)
    v = np.array([vert.co[:] for vert in bm.verts], dtype=float)
    t = np.array([[vert.index for vert in f.verts] for f in bm.faces], dtype=np.int32)
    bm.free()
    obj_eval.to_mesh_clear()
    return v, t.reshape(-1, 3)


def main() -> None:
    salida = sys.argv[sys.argv.index("--") + 1]
    datos: dict[str, np.ndarray] = {}
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        v, t = malla_global(obj)
        datos[f"{obj.name}/v"] = v
        datos[f"{obj.name}/t"] = t
    np.savez_compressed(salida, **datos)


main()
