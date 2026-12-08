"""Construcción en Blender del aseo del avión presidencial a partir de aseo_geometria.

Lo usan modelar_aseo_af1.py (archivo aislado, con panel exterior curvo) y
ensamblar_interior_af1.py (módulos de paredes planas colocados en las cajas de los aseos).

Todas las piezas se crean en el sistema local del módulo (véase aseo_geometria) con la
transformación del objeto en identidad; colocar() las lleva al mundo y unir() las funde en
un único objeto cuando el ensamblado lo requiere.

Texturas CC0 de ambientCG en 04_Modelo_CAD/modelos/interior/modelos_externos/acg_*: proyección en caja
sobre las coordenadas de objeto, sin mapas UV.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import aseo_geometria as g

TEXTURAS = _RP("") / "04_Modelo_CAD/modelos/interior/modelos_externos"

# nombre: (color, metálico, rugosidad, textura ambientCG o None, escala de la textura en 1/m, intensidad del relieve
#          [, usar el mapa de color de la textura; si es False solo se toman rugosidad y relieve])
# Otros módulos (cocina_blender) añaden sus materiales a esta tabla.
TABLA_MAT = {
    "AF1_Lav_Panel": ((0.86, 0.86, 0.85), 0.0, 0.45, "Plastic010", 1.5, 0.25),
    "AF1_Lav_Floor": ((0.30, 0.31, 0.33), 0.0, 0.80, "Rubber004", 1.2, 0.50),
    "AF1_Lav_Ceramic": ((0.93, 0.93, 0.92), 0.0, 0.08, None, 1.0, 0.0),
    "AF1_Lav_Seat": ((0.95, 0.95, 0.94), 0.0, 0.25, None, 1.0, 0.0),
    "AF1_Lav_Counter": ((0.88, 0.85, 0.80), 0.0, 0.15, "Marble014", 0.9, 0.10),
    "AF1_Lav_Steel": ((0.72, 0.73, 0.74), 1.0, 0.25, "Metal009", 2.5, 0.15),
    "AF1_Lav_Chrome": ((0.90, 0.90, 0.92), 1.0, 0.06, None, 1.0, 0.0),
    "AF1_Lav_Mirror": ((0.92, 0.93, 0.94), 1.0, 0.0, None, 1.0, 0.0),
    "AF1_Lav_Placard": ((0.18, 0.19, 0.21), 0.0, 0.40, None, 1.0, 0.0),
}


def _imagen(ruta: Path, color: bool) -> bpy.types.Image:
    img = bpy.data.images.load(str(ruta), check_existing=True)
    img.colorspace_settings.name = "sRGB" if color else "Non-Color"
    return img


def material(nombre: str) -> bpy.types.Material:
    mt = bpy.data.materials.get(nombre)
    if mt:
        return mt
    rgb, metal, rug, tex, escala, relieve = TABLA_MAT[nombre][:6]
    con_color = TABLA_MAT[nombre][6] if len(TABLA_MAT[nombre]) > 6 else True
    mt = bpy.data.materials.new(nombre)
    mt.diffuse_color = (*rgb, 1.0)
    mt.metallic, mt.roughness = min(metal, 0.4), rug
    mt.use_nodes = True
    nt = mt.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rug
    if tex is None:
        return mt
    d = TEXTURAS / f"acg_{tex}"
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapeo = nt.nodes.new("ShaderNodeMapping")
    mapeo.inputs["Scale"].default_value = (escala, escala, escala)
    nt.links.new(coord.outputs["Object"], mapeo.inputs["Vector"])

    def textura(sufijo: str, color: bool):
        ruta = d / f"{tex}_1K-JPG_{sufijo}.jpg"
        if not ruta.is_file():
            return None
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = _imagen(ruta, color)
        n.projection, n.projection_blend = "BOX", 0.25
        nt.links.new(mapeo.outputs["Vector"], n.inputs["Vector"])
        return n

    if con_color and (n := textura("Color", True)) is not None:
        nt.links.new(n.outputs["Color"], b.inputs["Base Color"])
    if (n := textura("Roughness", False)) is not None:
        nt.links.new(n.outputs["Color"], b.inputs["Roughness"])
    if (n := textura("Metalness", False)) is not None:
        nt.links.new(n.outputs["Color"], b.inputs["Metallic"])
    if (n := textura("NormalGL", False)) is not None:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = relieve
        nt.links.new(n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return mt


def suavizar(me: bpy.types.Mesh, angulo_deg: float = 35.0) -> None:
    """Sombreado suave con aristas vivas por encima del ángulo dado."""
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(angulo_deg)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = not (e.is_boundary or (e.is_manifold and e.calc_face_angle(0.0) > lim))
    bm.to_mesh(me)
    bm.free()


class Constructor:
    """Crea las piezas del aseo en las colecciones indicadas por grupo."""

    def __init__(self, c: g.Cotas, prefijo: str, colecciones: dict[str, bpy.types.Collection]):
        self.c, self.p, self.cols = c, prefijo, colecciones
        self.piezas: dict[str, list[bpy.types.Object]] = {k: [] for k in colecciones}

    # Primitivas
    def objeto(self, nombre, malla: g.Malla, mat, grupo, suave=False):
        v, f = malla
        me = bpy.data.meshes.new(self.p + nombre)
        me.from_pydata(np.asarray(v).tolist(), [], [list(x) for x in f])
        me.validate()
        me.update()
        me.materials.append(material(mat))
        if suave:
            suavizar(me)
        ob = bpy.data.objects.new(self.p + nombre, me)
        self.cols[grupo].objects.link(ob)
        self.piezas[grupo].append(ob)
        return ob

    def caja(self, nombre, x0, x1, y0, y1, z0, z1, mat, grupo, bisel=0.004):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co = Vector((x0 + (v.co.x + 0.5) * (x1 - x0), y0 + (v.co.y + 0.5) * (y1 - y0),
                           z0 + (v.co.z + 0.5) * (z1 - z0)))
        if bisel > 0:
            bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=bisel, offset_type="OFFSET",
                            segments=2, profile=0.5, affect="EDGES", clamp_overlap=True)
        me = bpy.data.meshes.new(self.p + nombre)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material(mat))
        suavizar(me, 40.0)
        ob = bpy.data.objects.new(self.p + nombre, me)
        self.cols[grupo].objects.link(ob)
        self.piezas[grupo].append(ob)
        return ob

    def restar(self, ob, *malla_cortadores: g.Malla) -> None:
        """Diferencia booleana exacta con mallas auxiliares, aplicada a la malla."""
        cortes = []
        for k, m in enumerate(malla_cortadores):
            v, f = m
            me = bpy.data.meshes.new("tmp_corte")
            me.from_pydata(np.asarray(v).tolist(), [], [list(x) for x in f])
            cut = bpy.data.objects.new("tmp_corte", me)
            bpy.context.scene.collection.objects.link(cut)
            mod = ob.modifiers.new(f"Corte_{k}", "BOOLEAN")
            mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cut
            cortes.append(cut)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        ob.modifiers.clear()
        viejo, ob.data = ob.data, me
        me.name = ob.name
        bpy.data.meshes.remove(viejo)
        suavizar(me, 40.0)
        for cut in cortes:
            m_ = cut.data
            bpy.data.objects.remove(cut)
            bpy.data.meshes.remove(m_)

    # Conjuntos
    def envolvente(self, techo: bool) -> None:
        c, e = self.c, self.c.espesor
        L, H = c.largo, c.alto
        y_suelo = float(g.y_pared(0.0, c))
        self.caja("Floor", 0.0, L, y_suelo, c.y_int, -c.espesor_suelo, 0.0, "AF1_Lav_Floor", "envolvente", bisel=0.0)
        self.objeto("Wall_Back", g.prisma(g.seccion_mamparo(c), -e, 0.0, "x"), "AF1_Lav_Panel", "envolvente")
        self.caja("Wall_Inboard", -e, L, c.y_int, c.y_int + e, 0.0, H, "AF1_Lav_Panel", "envolvente", bisel=0.0)
        if c.curva:
            self.objeto("Wall_Outboard", g.prisma(g.seccion_revestimiento(c), 0.0, L, "x"), "AF1_Lav_Panel",
                        "envolvente", suave=True)
        else:
            self.caja("Wall_Outboard", 0.0, L, c.y_pared - e, c.y_pared, 0.0, H, "AF1_Lav_Panel", "envolvente",
                      bisel=0.0)
        y0p, y1p = c.puerta_y
        hp = c.alto_puerta
        if techo:
            self.caja("Ceiling", -e, L + e, float(g.y_pared(H, c)) - e, c.y_int + e, H, H + e, "AF1_Lav_Panel",
                      "cierre", bisel=0.0)
        self.objeto("Wall_Front", g.prisma(g.seccion_mamparo(c, hueco=(y0p, y1p, hp)), L, L + e, "x"),
                    "AF1_Lav_Panel", "cierre")
        self.caja("Door", L, L + e, y0p + 0.004, y1p - 0.004, 0.01, hp - 0.004, "AF1_Lav_Panel", "cierre")
        self.caja("Door_Latch", L + e, L + e + 0.012, y1p - 0.09, y1p - 0.03, 1.00, 1.04, "AF1_Lav_Chrome", "cierre",
                  bisel=0.002)
        self.caja("Door_Sign", L + e, L + e + 0.004, y1p - 0.11, y1p - 0.01, 1.55, 1.63, "AF1_Lav_Placard", "cierre",
                  bisel=0.001)

    def inodoro(self) -> None:
        c = self.c

        def pieza(nombre, malla: g.Malla, mat):
            v, f = malla
            return self.objeto(nombre, (g.colocar_inodoro(v, c), f), mat, "inodoro", suave=True)

        def caja_wc(nombre, x0, x1, y0, y1, z0, z1, mat, bisel=0.004):
            q = g.colocar_inodoro(np.array(((x0, y0, z0), (x1, y1, z1))), c)
            lo, hi = q.min(0), q.max(0)
            return self.caja(nombre, lo[0], hi[0], lo[1], hi[1], lo[2], hi[2], mat, "inodoro", bisel)

        y0c, y1c = c.y_carenado
        caja_wc("Toilet_Shroud", -0.03, c.x_carenado, y0c, y1c, 0.0, c.z_carenado, "AF1_Lav_Panel", bisel=0.012)
        pieza("Toilet_Bowl", g.taza(c), "AF1_Lav_Ceramic")
        pieza("Toilet_Seat", g.asiento(c), "AF1_Lav_Seat")
        pieza("Toilet_Lid", g.tapa(c), "AF1_Lav_Seat")
        z_bis = c.z_borde + 0.002 + c.alto_asiento
        for tag, s_ in (("L", 1), ("R", -1)):
            yb = c.y_taza + s_ * 0.09
            pieza(f"Toilet_Hinge_{tag}", g.cilindro((c.x_bisagra, yb - 0.02, z_bis), (c.x_bisagra, yb + 0.02, z_bis),
                                                    0.011), "AF1_Lav_Chrome")
            caja_wc(f"Toilet_Hinge_Arm_{tag}", c.x_carenado - 0.005, c.x_bisagra, yb - 0.008, yb + 0.008,
                    z_bis - 0.012, z_bis - 0.002, "AF1_Lav_Chrome", bisel=0.002)
        # Placa de descarga sobre el carenado, detrás de la tapa levantada
        caja_wc("Flush_Panel", 0.01, 0.13, c.y_taza - 0.06, c.y_taza + 0.06, c.z_carenado, c.z_carenado + 0.006,
                "AF1_Lav_Placard", bisel=0.002)
        pieza("Flush_Button", g.cilindro((0.07, c.y_taza, c.z_carenado + 0.006), (0.07, c.y_taza, c.z_carenado + 0.014),
                                         0.022), "AF1_Lav_Chrome")

    def lavabo(self) -> None:
        c = self.c
        zc_ = c.z_encimera - c.espesor_encimera
        yw = float(g.y_pared(c.z_encimera, c)) + 0.003
        mueble = self.caja("Vanity_Cabinet", 0.0, c.x_mueble, c.y_mueble, c.y_int, 0.0, zc_, "AF1_Lav_Panel", "lavabo")
        encimera = self.caja("Countertop", 0.0, c.x_mueble + 0.02, yw, c.y_int, zc_, c.z_encimera, "AF1_Lav_Counter",
                             "lavabo")
        hy0, hy1 = c.huecos_y
        huecos = [g.prisma(np.array(((hy0, z0), (hy1, z0), (hy1, z0 + 0.14), (hy0, z0 + 0.14))),
                           c.x_mueble - 0.14, c.x_mueble + 0.01, "x") for z0 in (0.42, 0.58)]
        self.restar(mueble, g.cortador_lavabo(c), *huecos)
        self.restar(encimera, g.cortador_lavabo(c))
        self.caja("Backsplash_Aft", 0.0, 0.012, yw, c.y_int, c.z_encimera, c.z_encimera + 0.06, "AF1_Lav_Counter",
                  "lavabo", bisel=0.003)
        self.caja("Backsplash_Inboard", 0.012, c.x_mueble + 0.02, c.y_int - 0.012, c.y_int, c.z_encimera,
                  c.z_encimera + 0.06, "AF1_Lav_Counter", "lavabo", bisel=0.003)
        self.objeto("Sink_Basin", g.lavabo(c), "AF1_Lav_Steel", "lavabo", suave=True)
        z_f = c.z_encimera - c.fondo_lavabo * math.sqrt(1 - 0.25 ** 2)
        self.objeto("Sink_Drain", g.cilindro((c.x_lavabo, c.y_lavabo, z_f - 0.002), (c.x_lavabo, c.y_lavabo, z_f + 0.003),
                                             0.02), "AF1_Lav_Chrome", "lavabo", suave=True)
        xf, yf, zt = 0.05, c.y_lavabo, c.z_encimera
        grifo = [g.cilindro((xf, yf, zt), (xf, yf, zt + 0.015), 0.024),
                 g.cilindro((xf, yf, zt + 0.015), (xf, yf, zt + 0.14), 0.012),
                 g.cilindro((xf - 0.004, yf, zt + 0.13), (xf + 0.10, yf, zt + 0.13), 0.011),
                 g.cilindro((xf + 0.10, yf, zt + 0.135), (xf + 0.10, yf, zt + 0.105), 0.009)]
        self.objeto("Faucet", g.unir(*grifo), "AF1_Lav_Chrome", "lavabo", suave=True)
        for tag, s_ in (("L", -1), ("R", 1)):
            ym = yf + s_ * 0.08
            self.objeto(f"Faucet_Handle_{tag}",
                        g.unir(g.cilindro((xf, ym, zt), (xf, ym, zt + 0.035), 0.016),
                               g.cilindro((xf, ym, zt + 0.03), (xf + 0.055, ym, zt + 0.042), 0.006)),
                        "AF1_Lav_Chrome", "lavabo", suave=True)
        # Espejo con marco de acero sobre el lavabo
        (ey0, ey1), (ez0, ez1) = c.espejo_y, c.espejo_z
        fr = 0.025
        for nombre, b in (("Bottom", (ey0, ey1, ez0, ez0 + fr)), ("Top", (ey0, ey1, ez1 - fr, ez1)),
                          ("Outboard", (ey0, ey0 + fr, ez0, ez1)), ("Inboard", (ey1 - fr, ey1, ez0, ez1))):
            self.caja(f"Mirror_Frame_{nombre}", 0.0, 0.02, b[0], b[1], b[2], b[3], "AF1_Lav_Steel", "lavabo",
                      bisel=0.003)
        self.caja("Mirror_Glass", 0.010, 0.014, ey0 + fr, ey1 - fr, ez0 + fr, ez1 - fr, "AF1_Lav_Mirror", "lavabo",
                  bisel=0.0)


def construir(c: g.Cotas, prefijo: str, colecciones: dict[str, bpy.types.Collection],
              techo: bool = True) -> dict[str, list[bpy.types.Object]]:
    """Construye el aseo completo; colecciones debe tener las claves envolvente, cierre, inodoro y lavabo."""
    k = Constructor(c, prefijo, colecciones)
    k.envolvente(techo)
    k.inodoro()
    k.lavabo()
    return k.piezas


def colocar(obs, M: np.ndarray) -> None:
    """Aplica a la malla de cada objeto la matriz 4 x 4 del sistema local al mundo (admite simetrías)."""
    Mm = Matrix([list(r) for r in np.asarray(M, float)])
    espejo = np.linalg.det(np.asarray(M, float)[:3, :3]) < 0.0
    for ob in obs:
        ob.data.transform(Mm)
        if espejo:
            ob.data.flip_normals()
        ob.data.update()


def unir(obs, nombre: str, col: bpy.types.Collection) -> bpy.types.Object:
    """Funde los objetos en uno solo conservando materiales y aristas vivas; borra los originales."""
    bm = bmesh.new()
    mats: list[bpy.types.Material] = []
    for ob in obs:
        me = ob.data.copy()
        idx = []
        for m in me.materials:
            if m not in mats:
                mats.append(m)
            idx.append(mats.index(m))
        for p in me.polygons:
            p.material_index = idx[p.material_index] if idx else 0
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    nuevo = bpy.data.objects.new(nombre, me)
    col.objects.link(nuevo)
    for ob in obs:
        m_ = ob.data
        bpy.data.objects.remove(ob)
        if m_.users == 0:
            bpy.data.meshes.remove(m_)
    return nuevo
