"""Versión simplificada del interior para planos: cada mueble pasa a cajas de color plano.

Ejecución (desde cualquier carpeta), después de ensamblar_interior_af1.py:
    blender -b --python 04_Modelo_CAD/codigo/cad/simplificar_interior_af1.py

Entrada:  04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend (sin modificar)
Salidas:  04_Modelo_CAD/modelos/interior/AF1_747-8i_interior_simplificado.blend
          04_Modelo_CAD/modelos/interior/informe_simplificado_af1.json

La estructura (suelos, techos, revestimientos, tabiques y puertas) y el fuselaje no cambian; los
objetos de mobiliario conservan nombre, colección y posición. Cada mueble se sustituye por su prisma
envolvente orientado (maqueta_cajas.caja_orientada). Si ese prisma cortaría la estructura u otro
mueble, la pieza se descompone en cajas por tramos de altura (rejilla de 3 cm y, si hace falta, de
1.5 cm); las cajas sueltas que aún se cruzan se eliminan.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maqueta_cajas as mc  # noqa: E402

RAIZ = _RP("")
ENTRADA = RAIZ / "04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend"
SALIDA = RAIZ / "04_Modelo_CAD/modelos/interior/AF1_747-8i_interior_simplificado.blend"
INFORME = RAIZ / "04_Modelo_CAD/modelos/interior/informe_simplificado_af1.json"
TONOS = {"monumento": (0.55, 0.57, 0.62), "asiento": (0.36, 0.45, 0.62), "mueble": (0.78, 0.74, 0.66)}
ENCOGER = 0.003                     # holgura de la comprobación de cruces (m), como en el montaje

bpy.ops.wm.open_mainfile(filepath=str(ENTRADA))


def coords(me) -> np.ndarray:
    a = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def material(cat: str) -> bpy.types.Material:
    nombre = f"AF1_Simple_{cat.capitalize()}"
    mt = bpy.data.materials.get(nombre) or bpy.data.materials.new(nombre)
    mt.diffuse_color = (*TONOS[cat], 1.0)
    if mt.node_tree is None:
        mt.use_nodes = True
    b = mt.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*TONOS[cat], 1.0)
    b.inputs["Roughness"].default_value = 0.7
    return mt


def malla(nombre, verts, caras, mt):
    me = bpy.data.meshes.new(nombre)
    me.from_pydata(np.asarray(verts).tolist(), [], [list(f) for f in caras])
    me.materials.append(mt)
    me.update()
    return me


def arbol(me, loc, encoger=0.0):
    """Árbol BVH de la malla en mundo y su caja; encoger: retracción hacia el centro de la caja (m)."""
    P = coords(me)
    if encoger:
        c = 0.5 * (P.min(0) + P.max(0))
        d = P - c
        P = c + d * np.clip(1 - encoger / np.maximum(np.abs(d), 1e-9), 0, 1)
    P = P + np.array(loc)
    return BVHTree.FromPolygons([Vector(q) for q in P], [tuple(p.vertices) for p in me.polygons]), P.min(0), P.max(0)


def choca(a, b) -> bool:
    return bool(np.all(a[1] <= b[2]) and np.all(b[1] <= a[2]) and a[0].overlap(b[0]))


muebles = [o for o in bpy.data.collections["AF1_Furniture"].all_objects if o.type == "MESH"]
muros = [o for o in bpy.data.collections["AF1_Interior_Walls"].all_objects if o.type == "MESH"]
assert all(o.matrix_world.to_3x3().is_identity for o in muebles + muros), "transformaciones no aplicadas"
mats = {k: material(k) for k in TONOS}
originales = {}
for o in muebles:
    originales[o.name] = o.data
    o.data = malla(o.name, *mc.caja_orientada(coords(o.data)), mats[mc.categoria(o.name)])

arbol_muros = [arbol(o.data, o.location) for o in muros]
arboles = {o.name: arbol(o.data, o.location, ENCOGER) for o in muebles}
por_nombre = {o.name: o for o in muebles}


def conflictos(candidatas) -> set[str]:
    out = {n for n in candidatas if any(choca(arboles[n], t) for t in arbol_muros)}
    for a in candidatas:
        out |= {a for b in arboles if b != a and choca(arboles[a], arboles[b])}
    return out


descompuestas = conflictos(list(arboles))
pendientes, celda = set(descompuestas), 0.03
for _ in range(2):                  # rejilla de 3 cm y, si persiste el cruce, de 1.5 cm
    for n in pendientes:
        o, me0 = por_nombre[n], originales[n]
        me0.calc_loop_triangles()
        T = np.array([tuple(t.vertices) for t in me0.loop_triangles])
        viejo = o.data
        o.data = malla(n, *mc.descomponer_en_cajas(coords(me0), T, celda=celda), mats[mc.categoria(n)])
        bpy.data.meshes.remove(viejo)
        arboles[n] = arbol(o.data, o.location, ENCOGER)
    pendientes = conflictos(pendientes) & descompuestas
    if not pendientes:
        break
    celda /= 2
# Último recurso: se quitan las cajas sueltas de las piezas descompuestas que aún cortan algo
quitadas = {}
for n in sorted(pendientes):
    o = por_nombre[n]
    P, F = coords(o.data), [tuple(p.vertices) for p in o.data.polygons]
    resto = {k: arboles[k] for k in arboles if k != n}
    conservar = []
    for i in range(len(F) // 6):
        caras_i = F[6 * i:6 * i + 6]
        idx = sorted({v for f in caras_i for v in f})
        sub = bpy.data.meshes.new("tmp_caja")
        sub.from_pydata(P[idx].tolist(), [], [[idx.index(v) for v in f] for f in caras_i])
        t = arbol(sub, o.location, ENCOGER)
        bpy.data.meshes.remove(sub)
        if not (any(choca(t, m) for m in arbol_muros) or any(choca(t, r) for r in resto.values())):
            conservar.append(i)
    quitadas[n] = len(F) // 6 - len(conservar)
    verts, caras = [], []
    for i in conservar:
        idx = sorted({v for f in F[6 * i:6 * i + 6] for v in f})
        base = len(verts)
        verts += P[idx].tolist()
        caras += [tuple(base + idx.index(v) for v in f) for f in F[6 * i:6 * i + 6]]
    viejo = o.data
    o.data = malla(n, verts, caras, mats[mc.categoria(n)])
    bpy.data.meshes.remove(viejo)
    arboles[n] = arbol(o.data, o.location, ENCOGER)
pendientes = set()                  # cada caja conservada se ha comprobado una a una
for me0 in originales.values():
    if me0.users == 0:
        bpy.data.meshes.remove(me0)
bpy.ops.outliner.orphans_purge(do_recursive=True)

informe = {"entrada": ENTRADA.name, "muebles": len(muebles), "prisma_unico": len(muebles) - len(descompuestas),
           "descompuestos_en_cajas": sorted(descompuestas), "cajas_quitadas_por_cruce": quitadas,
           "cruces_restantes": sorted(pendientes),
           "caras_mobiliario": sum(len(o.data.polygons) for o in muebles)}
print("SIMPLIFICADO", {k: (len(v) if isinstance(v, list) else v) for k, v in informe.items()})
bpy.ops.wm.save_as_mainfile(filepath=str(SALIDA))
INFORME.write_text(json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")
