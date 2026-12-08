"""Construcción en Blender del asiento plegable de tripulante (TCP) a partir de asiento_tcp_geometria.

Reutiliza las primitivas de aseo_blender. Tapizado y estructura con las texturas de los asientos
de pasajero del ensamblado ("Seat", maximmus, CC BY 4.0): el atlas de color y su mapa normal,
extraídos del .glb en modelos_externos/ojv_asiento_business, se aplican por coordenadas UV
que proyectan cada pieza sobre la región del atlas que le corresponde (respaldo, cojín,
reposacabezas o metal). El arnés usa la textura CC0 Fabric030 de ambientCG.
"""

from __future__ import annotations

import bpy
import numpy as np

import aseo_blender as ab
import aseo_geometria as ag
import asiento_tcp_geometria as tg

ab.TABLA_MAT.update({
    "AF1_Jump_Strap": ((0.11, 0.11, 0.12), 0.0, 0.70, "Fabric030", 8.0, 0.30, False),
    "AF1_Jump_Placard": ((0.94, 0.94, 0.92), 0.0, 0.30, None, 1.0, 0.0),
})

GRUPOS = ("estructura", "tapizado", "arnes")

ATLAS = ab.TEXTURAS / "ojv_asiento_business"
LADO_ATLAS, REGIONES, PIEZA_REGION = tg.LADO_ATLAS, tg.REGIONES, tg.PIEZA_REGION


def material_atlas(nombre: str, metal: float, rug: float) -> bpy.types.Material:
    """Material con el atlas de los asientos de pasajero, leído por coordenadas UV."""
    mt = bpy.data.materials.get(nombre)
    if mt:
        return mt
    mt = bpy.data.materials.new(nombre)
    mt.diffuse_color = (0.22, 0.25, 0.36, 1.0) if metal == 0.0 else (0.6, 0.6, 0.62, 1.0)
    mt.use_nodes = True
    nt = mt.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rug
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    col = nt.nodes.new("ShaderNodeTexImage")
    col.image = ab._imagen(ATLAS / "atlas_color.png", True)
    nor = nt.nodes.new("ShaderNodeTexImage")
    nor.image = ab._imagen(ATLAS / "atlas_normal.png", False)
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.uv_map = "UVMap"
    for n in (col, nor):
        nt.links.new(uv.outputs["UV"], n.inputs["Vector"])
    nt.links.new(col.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return mt


def mapear_region(ob: bpy.types.Object, region) -> None:
    """Coordenadas UV por proyección de cada cara sobre su plano dominante, escaladas a la región del atlas."""
    me = ob.data
    P = np.array([v.co[:] for v in me.vertices])
    lo, ext = P.min(0), np.maximum(np.ptp(P, axis=0), 1e-9)
    x0, y0, x1, y1 = (q / LADO_ATLAS for q in region)
    capa = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        eje = int(np.argmax(np.abs(poly.normal)))
        a_, b_ = [i for i in range(3) if i != eje]
        if eje == 0:                       # cara frontal: horizontal = y, vertical = z
            a_, b_ = 1, 2
        for li in poly.loop_indices:
            q = (P[me.loops[li].vertex_index] - lo) / ext
            capa.data[li].uv = (x0 + q[a_] * (x1 - x0), 1.0 - (y1 - q[b_] * (y1 - y0)))


def construir(c: tg.Cotas, prefijo: str, colecciones: dict[str, bpy.types.Collection]) -> dict[str, list]:
    tela = material_atlas("AF1_Jump_Seat_Atlas", 0.0, 0.85)
    metal = material_atlas("AF1_Jump_Seat_Atlas_Metal", 0.7, 0.35)
    k = ab.Constructor(c, prefijo, colecciones)
    r = c.seccion_rail / 2
    for tag, s in (("L", 1), ("R", -1)):
        y = s * c.y_rail
        k.caja(f"Rail_{tag}", 0.0, c.seccion_rail, y - r, y + r, *c.z_rail, "AF1_Jump_Seat_Atlas_Metal", "estructura", bisel=0.005)
        y0, y1 = sorted((s * c.y_escuadra[0], s * c.y_escuadra[1]))
        k.objeto(f"Bracket_{tag}", ag.prisma(tg.escuadra(c), y0, y1, "y"), "AF1_Jump_Seat_Atlas_Metal", "estructura")
    sa = c.semiancho_asiento
    k.caja("Seat_Pan", *c.bandeja_x, -sa, sa, *c.z_bandeja, "AF1_Jump_Seat_Atlas_Metal", "estructura", bisel=0.004)
    k.caja("Stowage_Box", *c.caja_x, -0.19, 0.19, *c.caja_z, "AF1_Jump_Seat_Atlas_Metal", "estructura", bisel=0.006)
    k.caja("Stowage_Placard", c.caja_x[1], c.caja_x[1] + 0.002, -0.08, 0.08, c.caja_z[1] - 0.08, c.caja_z[1] - 0.03,
           "AF1_Jump_Placard", "estructura", bisel=0.001)
    # Cojines con aristas muy redondeadas
    k.caja("Seat_Cushion", c.bandeja_x[0] + 0.005, c.bandeja_x[1] - 0.005, -sa + 0.005, sa - 0.005,
           c.z_bandeja[1], c.z_cojin, "AF1_Jump_Seat_Atlas", "tapizado", bisel=0.025)
    sr = c.semiancho_respaldo
    k.caja("Back_Cushion", *c.respaldo_x, -sr, sr, *c.respaldo_z, "AF1_Jump_Seat_Atlas", "tapizado", bisel=0.03)
    sc = c.semiancho_cabezal
    k.caja("Headrest", *c.cabezal_x, -sc, sc, *c.cabezal_z, "AF1_Jump_Seat_Atlas", "tapizado", bisel=0.035)
    k.objeto("Harness", tg.arnes(c), "AF1_Jump_Strap", "arnes")
    k.objeto("Buckle", tg.hebilla(c), "AF1_Lav_Chrome", "arnes", suave=True)
    # Texturas de los asientos de pasajero sobre tapizado y estructura
    for lista in k.piezas.values():
        for ob in lista:
            sufijo = ob.name[len(prefijo):]
            if sufijo in PIEZA_REGION:
                region = PIEZA_REGION[sufijo]
                mapear_region(ob, REGIONES[region])
                ob.data.materials[0] = metal if region == "metal" else tela
    return k.piezas
