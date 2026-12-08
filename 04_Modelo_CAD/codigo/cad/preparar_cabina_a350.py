"""Recorte del modelo "Airbus Cockpit Interior" (davidolaleye1, CC BY 4.0) para la cabina de vuelo del 747-8I.

Ejecución (desde cualquier carpeta):
    blender -b --python 04_Modelo_CAD/codigo/cad/preparar_cabina_a350.py

Entrada:  04_Modelo_CAD/modelos/interior/modelos_externos/ojv_cabina_a350/ojv_cabina_a350.glb  (original de Objaverse)
Salida:   04_Modelo_CAD/modelos/interior/modelos_externos/ojv_cabina_a350/ojv_cabina_a350_recorte.glb

Se conservan el panel de instrumentos con su visera, el pedestal, los paneles de mando,
los pulsadores y las pantallas; se descartan marcos de ventana, paredes, techo, suelo,
asientos y puerta, que no encajan en la sección del 747 o llevan la marca del fabricante.
El criterio es geométrico: cada pieza suelta se conserva si cae dentro de la región de
mandos (delante de los asientos, cerca del eje y por debajo de la visera) y no es mayor
que LADO_MAX (cabina_recorte). En las texturas de las pantallas, la imagen de arranque con el
logotipo se sustituye por una pantalla encendida uniforme, y en los mapas de normales y de
rugosidad se borra el relieve del logotipo; los marcos no cambian.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cabina_recorte as cr  # noqa: E402

RAIZ = _RP("")
DIR = RAIZ / "04_Modelo_CAD/modelos/interior/modelos_externos/ojv_cabina_a350"
ENTRADA, SALIDA = DIR / "ojv_cabina_a350.glb", DIR / "ojv_cabina_a350_recorte.glb"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(ENTRADA))
bpy.context.view_layer.update()


# Pantallas: las zonas azules de la textura de color (arranque con logotipo) pasan a pantalla encendida
# sin marca; la misma máscara anula el relieve y el brillo del logotipo en los mapas de datos
def pixeles(img: bpy.types.Image) -> np.ndarray:
    w, h = img.size
    return np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)


def escribir(img: bpy.types.Image, px: np.ndarray) -> None:
    img.pixels[:] = px.ravel()
    img.update()


def neutralizar(mat: bpy.types.Material) -> None:
    texturas = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and n.outputs[0].links]
    destino = {n: n.outputs[0].links[0] for n in texturas}
    color = next(n for n in texturas if destino[n].to_socket.name == "Base Color")
    mascara = cr.mascara_pantalla(pixeles(color.image)[..., :3])
    for n in texturas:
        px = pixeles(n.image)
        if destino[n].to_socket.name in ("Base Color", "Emission Color"):
            px[..., :3] = cr.pantalla_neutra(px[..., :3], destino[n].to_socket.name == "Emission Color", mascara)
        else:
            px[..., :3] = cr.mapa_neutro(px[..., :3], mascara, destino[n].to_node.type == "NORMAL_MAP")
        escribir(n.image, px)


informe = {}
for o in list(bpy.data.objects):
    if o.type != "MESH":
        continue
    papel = cr.papel_objeto(o.name)
    if papel is None:
        bpy.data.objects.remove(o, do_unlink=True)
        continue
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.transform(o.matrix_world)
    o.matrix_world.identity()
    if papel == "recortar":
        grupos = cr.piezas_sueltas([[v.index for v in f.verts] for f in bm.faces], len(bm.verts))
        P = np.array([v.co[:] for v in bm.verts])
        quitar = set()
        for g in grupos:
            if not cr.conservar(P[sorted(g)]):
                quitar |= g
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[i] for i in quitar], context="VERTS")
        informe[o.name] = (len(grupos), len(quitar))
    bm.to_mesh(o.data)
    bm.free()
    if papel == "pantalla":
        for m in o.data.materials:
            neutralizar(m)

print("RECORTE", informe)
for o in bpy.data.objects:
    o.select_set(o.type == "MESH")
bpy.ops.export_scene.gltf(filepath=str(SALIDA), export_format="GLB", use_selection=True)
print("OK", SALIDA)
