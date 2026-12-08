"""Máscara de la silueta lateral del fuselaje y el empenaje (Blender), para esquemas.

Uso:
    blender -b 04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend --python \
        04_Modelo_CAD/codigo/cabina/render_silueta.py

Escribe 04_Modelo_CAD/resultados/cabina/propuesta/vistas/silueta_perfil.png (alfa = silueta) y
silueta_perfil.json con el encuadre en estaciones del documento y z de mundo. Sin alas,
góndolas ni radomo: el esquema los dibuja aparte. No guarda el .blend.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vistas_cabina as vc  # noqa: E402

PX_M = 40.0
PIEZAS = ("fuselage", "vstab", "rudder", "hstab", "elevatorL", "elevatorR", "APU", "cargo",
          "noseDoor")
ENCUADRE_Z = (-4.5, 14.5)


def main() -> None:
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    for o in sc.objects:
        if o.type in {"CAMERA", "LIGHT"}:
            continue
        o.hide_render = not (o.name.startswith(PIEZAS) and o.name != "fuselage.001")
    s0, s1 = -1.0, 78.0
    x0 = vc.a_mundo(s0, 0, 0, "principal")[0]
    x1 = vc.a_mundo(s1, 0, 0, "principal")[0]
    z0, z1 = ENCUADRE_Z
    sc.render.resolution_x = round((s1 - s0) * PX_M)
    sc.render.resolution_y = round((z1 - z0) * PX_M)
    sc.render.resolution_percentage = 100
    cam_d = bpy.data.cameras.new("Cam_silueta")
    cam_d.type = "ORTHO"
    cam_d.ortho_scale = s1 - s0
    cam_d.clip_start, cam_d.clip_end = 1.0, 200.0
    cam = bpy.data.objects.new("Cam_silueta", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    # Desde babor (y > 0 de mundo): proa a la izquierda
    cam.location = Vector((0.5 * (x0 + x1), 60.0, 0.5 * (z0 + z1)))
    cam.rotation_euler = (Vector((0, -1, 0))).to_track_quat("-Z", "Y").to_euler()
    salida = vc.SALIDA / "silueta_perfil.png"
    vc.SALIDA.mkdir(parents=True, exist_ok=True)
    sc.render.filepath = str(salida)
    bpy.ops.render.render(write_still=True)
    (vc.SALIDA / "silueta_perfil.json").write_text(json.dumps(
        {"archivo": salida.name, "extent": [s0, s1, z0, z1], "px_m": PX_M}, indent=1),
        encoding="utf-8")
    print("Silueta", salida)


if __name__ == "__main__":
    main()
