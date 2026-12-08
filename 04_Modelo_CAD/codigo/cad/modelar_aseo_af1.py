"""Modelo aislado del aseo del avión presidencial (747-8I) en Blender 5.2, a partir de una vista isométrica de referencia.

Ejecución (desde cualquier carpeta):
    blender -b --python 04_Modelo_CAD/codigo/cad/modelar_aseo_af1.py

Salidas:
    04_Modelo_CAD/modelos/interior/modelos_propios/AF1_aseo.blend   (texturas empaquetadas)
    04_Modelo_CAD/modelos/interior/modelos_propios/informe_aseo_af1.json
    04_Modelo_CAD/modelos/interior/validacion/aseo_*.png

Contenido: inodoro suspendido del panel lateral con carenado, asiento y tapa levantada;
mueble de lavabo con encimera de mármol, seno de acero, grifo de dos maneras y dos huecos,
contra el mamparo trasero; espejo sobre el lavabo; suelo, mamparo trasero, tabique interior
y panel lateral curvo. El techo, el frente y la puerta quedan en la colección
AF1_Aseo_Cierre, oculta, para conservar la vista en corte. La construcción está en
aseo_blender.py, compartida con el ensamblado del interior.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aseo_blender as ab  # noqa: E402
import aseo_geometria as g  # noqa: E402

RAIZ = _RP("")
SALIDA = RAIZ / "04_Modelo_CAD/modelos/interior/modelos_propios/AF1_aseo.blend"
VALIDACION = RAIZ / "04_Modelo_CAD/modelos/interior/validacion"
C = g.Cotas()

bpy.ops.wm.read_factory_settings(use_empty=True)
escena = bpy.context.scene
escena.unit_settings.system = "METRIC"


def coleccion(nombre: str, padre: bpy.types.Collection | None = None) -> bpy.types.Collection:
    col = bpy.data.collections.new(nombre)
    (padre or escena.collection).children.link(col)
    return col


RAIZ_COL = coleccion("AF1_Aseo")
COL_CIERRE = coleccion("AF1_Aseo_Cierre", RAIZ_COL)
COLS = {"envolvente": coleccion("AF1_Aseo_Envolvente", RAIZ_COL), "cierre": COL_CIERRE,
        "inodoro": coleccion("AF1_Aseo_Inodoro", RAIZ_COL), "lavabo": coleccion("AF1_Aseo_Lavabo", RAIZ_COL)}
ab.construir(C, "LAV_", COLS)

# Cierre oculto en la vista y en el render; se activa desde el árbol de colecciones
COL_CIERRE.hide_render = True
bpy.context.view_layer.layer_collection.children["AF1_Aseo"].children["AF1_Aseo_Cierre"].hide_viewport = True

# 5. Comprobaciones
informe: dict = {"objetos": {}, "avisos": []}
for ob in RAIZ_COL.all_objects:
    P = np.array([v.co[:] for v in ob.data.vertices])
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    abiertas = sum(not e.is_manifold for e in bm.edges)
    bm.free()
    informe["objetos"][ob.name] = {"min": P.min(0).round(4).tolist(), "max": P.max(0).round(4).tolist(),
                                   "caras": len(ob.data.polygons), "aristas_no_variedad": abiertas}
    if abiertas:
        informe["avisos"].append(f"{ob.name}: {abiertas} aristas abiertas")
informe["angulo_tapa_deg"] = round(math.degrees(g.angulo_tapa(C)), 2)

# 6. Vistas de validación (EEVEE con luz ambiente blanca y un panel de techo)
escena.render.engine = "BLENDER_EEVEE"
escena.eevee.taa_render_samples = 64
escena.view_settings.view_transform = "AgX"
try:
    escena.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
escena.world = bpy.data.worlds.new("Fondo")
escena.world.use_nodes = True
fondo = escena.world.node_tree.nodes["Background"]
fondo.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
fondo.inputs["Strength"].default_value = 0.30
luz = bpy.data.objects.new("LAV_Ceiling_Light", bpy.data.lights.new("LAV_Ceiling_Light", "AREA"))
luz.data.shape, luz.data.size, luz.data.size_y, luz.data.energy = "RECTANGLE", 0.8, 0.6, 30.0
luz.location = (0.55, 0.0, C.alto - 0.05)
escena.collection.objects.link(luz)
escena.render.film_transparent = False
escena.render.image_settings.file_format = "PNG"

cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
escena.collection.objects.link(cam)
escena.camera = cam
VALIDACION.mkdir(parents=True, exist_ok=True)


def vista(nombre: str, pos, objetivo, lente: float, res=(1400, 1600)) -> None:
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(objetivo) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens, cam.data.clip_start = lente, 0.01
    escena.render.resolution_x, escena.render.resolution_y = res
    escena.render.filepath = str(VALIDACION / f"aseo_{nombre}.png")
    bpy.ops.render.render(write_still=True)


ISO = ((2.45, 0.80, 2.40), (0.40, -0.06, 0.72))
vista("iso", *ISO, 30)
vista("frente", (2.8, 0.02, 1.25), (0.0, 0.02, 0.85), 30, (1400, 1400))
vista("inodoro", (1.35, 0.45, 0.95), (0.75, -0.25, 0.45), 35, (1400, 1200))
vista("lavabo", (1.25, -0.05, 1.55), (0.20, 0.18, 0.88), 30, (1400, 1200))

# Estado final del archivo: cámara en la vista isométrica
cam.location = Vector(ISO[0])
cam.rotation_euler = (Vector(ISO[1]) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 30
escena.render.resolution_x, escena.render.resolution_y = 1400, 1600
escena.render.filepath = "//aseo_render.png"

SALIDA.parent.mkdir(parents=True, exist_ok=True)
for img in bpy.data.images:
    if img.filepath and not img.packed_file:
        img.pack()
bpy.ops.wm.save_as_mainfile(filepath=str(SALIDA), compress=True)
(SALIDA.with_name("informe_aseo_af1.json")).write_text(json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")
print("AVISOS:", informe["avisos"])
print("OK", SALIDA)
