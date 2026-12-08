"""Ensamblado del interior del avión presidencial en el fuselaje del 747-8I (Blender 5.2).

Ejecución (desde cualquier carpeta):
    blender -b --python 04_Modelo_CAD/codigo/cad/ensamblar_interior_af1.py

Entradas (sin modificar):
    04_Modelo_CAD/modelos/boeing-747-8i/source/747_8i_sin_tren.blend    fuselaje base
    04_Modelo_CAD/modelos/interior/interior_airforceone.blend           mobiliario del VC-25A (OpenSKP)
    04_Modelo_CAD/modelos/boeing-747-8i/scripts/ventanas_747_8i.json    ventanas medidas en la textura
Salidas:
    04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend
    04_Modelo_CAD/modelos/interior/informe_montaje_af1.json

Orden de construcción:
1. base a escala real y jerarquía de colecciones;
2. estructura procedimental ceñida a la piel: suelos, techos, revestimientos con ventanas
   alineadas con las del 748, mamparos, fachadas, puertas y escaleras (af1_estructura);
3. monumentos (cocinas, aseos, armarios) y mobiliario de diseño;
4. mobiliario del VC-25A, agrupado por piezas en contacto y encajado en cada sala sin
   invadir paredes, pasillos, accesos ni otros muebles;
5. verificación (contención en la piel, caras coplanarias, intersecciones) e informe.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import math
import re
import sys
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(_RP("02_Codigo") / "cabina")]
import af1_estructura as e  # noqa: E402
import aseo_blender  # noqa: E402
import aseo_geometria  # noqa: E402
import asiento_tcp_blender  # noqa: E402
import asiento_tcp_geometria  # noqa: E402
import cocina_blender  # noqa: E402
import cocina_geometria  # noqa: E402
import af1_montaje as m  # noqa: E402
import bodega_geometria as bg  # noqa: E402
import librea_aberturas as la  # noqa: E402
import patrones_tapiceria as pt  # noqa: E402
import pose_figuras as pf  # noqa: E402
import pmx_lector  # noqa: E402
import bandera_eeuu  # noqa: E402
import reparto_posteres as rp  # noqa: E402
import suelos_zonas as sz  # noqa: E402
import radomo_dorsal as rd  # noqa: E402
import antenas_mision as am  # noqa: E402
import distribucion as dist  # noqa: E402

RAIZ = _RP("")
BASE = RAIZ / "04_Modelo_CAD/modelos/boeing-747-8i/source/747_8i_sin_tren.blend"
ASSETS = RAIZ / "04_Modelo_CAD/modelos/interior/interior_airforceone.blend"
TEXTURAS = RAIZ / "04_Modelo_CAD/modelos/boeing-747-8i/textures"
LIBREA = TEXTURAS / "texture_made_in_heaven.png"              # diseño de la usuaria (sin aberturas)
LIBREA_ABERTURAS = TEXTURAS / "texture_made_in_heaven_aberturas.png"
CAPA_ABERTURAS = RAIZ / "04_Editables/librea_747/aberturas_librea_4096.png"
VENTANAS = RAIZ / "04_Modelo_CAD/modelos/boeing-747-8i/scripts/ventanas_747_8i.json"
SALIDA = RAIZ / "04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend"
INFORME = RAIZ / "04_Modelo_CAD/modelos/interior/informe_montaje_af1.json"
EXTERNOS = RAIZ / "04_Modelo_CAD/modelos/interior/modelos_externos"

S, K, KX = m.S_ASSET, m.K_BASE, m.K_X     # KX: escala longitudinal (x) de la base
SUP, PRIN, INF = dist.Cubierta.SUPERIOR, dist.Cubierta.PRINCIPAL, dist.Cubierta.INFERIOR
T = e.ESPESOR_TABIQUE
H = e.HUELGO
T_LIN = {SUP: 0.10, PRIN: 0.12, INF: 0.08}     # revestimiento: distancia mínima a la piel
ANCHO_MIN_TECHO = {SUP: 0.55, PRIN: 0.45, INF: 0.50}
VENT_A, VENT_B = 0.30, 0.42                     # hueco de ventana en el revestimiento
PROF_CRISTAL = 0.05                             # cristal interior a 5 cm de la piel
PROF_PUERTA = 0.16                              # cara interior de la puerta de pasajeros
DX = 0.127                                      # paso de la rejilla longitudinal (1/4 de ventana)
ESP_SUELO, ESP_TECHO, ESP_FORJADO_SUP = 0.05, 0.015, 0.12

informe: dict = {"avisos": []}
t_ini = time.time()


def log(*a):
    print(f"[{time.time() - t_ini:7.1f} s]", *a, flush=True)


def nombre_def(c: str) -> str:
    return re.sub(r"\.\d+$", "", c)


def X(s: float) -> float:
    """Estación del documento -> x de mundo (la proa está en +x)."""
    return float(m.x_mundo(m.doc_a_base(s)))


# ===========================================================================
# 1. Base a escala real y jerarquía de colecciones
# ===========================================================================
bpy.ops.wm.open_mainfile(filepath=str(BASE))
sc = bpy.context.scene
us = sc.unit_settings
informe["unidades_base"] = {"sistema": us.system, "escala": us.scale_length, "longitud": us.length_unit}
us.system, us.scale_length, us.length_unit = "METRIC", 1.0, "METERS"
# Texturas del exterior: rutas reconstruidas por nombre de fichero (una ruta rota se ve rosa en el visor)
for img in bpy.data.images:
    if img.source != "FILE" or img.packed_file:
        continue
    for cand in (Path(img.filepath.replace("\\", "/")).name, img.name):
        p = TEXTURAS / cand if cand else None
        if p is not None and p.is_file():
            img.filepath = str(p)
            img.reload()
            break
    else:
        informe["avisos"].append(f"textura sin fichero: {img.name} ({img.filepath})")

base_objs = list(sc.objects)
padres = {o.name: o.parent.name for o in base_objs if o.parent}
for o in base_objs:
    if o.parent:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
for o in base_objs:
    o.matrix_world = Matrix.Diagonal((KX, K, K, 1.0)) @ o.matrix_world
bpy.context.view_layer.update()
for o in base_objs:
    loc, rot, sca = o.matrix_world.decompose()
    if o.type == "MESH":
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(Matrix.Diagonal(sca).to_4x4())
    o.matrix_world = Matrix.LocRotScale(loc, rot, None)
bpy.context.view_layer.update()
for hijo, padre in padres.items():
    h, p = bpy.data.objects[hijo], bpy.data.objects[padre]
    mw = h.matrix_world.copy()
    h.parent = p
    h.matrix_parent_inverse = p.matrix_world.inverted()
    h.matrix_world = mw
bpy.data.collections["Collection"].name = "B747_8i_Exterior"
cube = bpy.data.objects.get("Cube")
if cube:
    bpy.data.objects.remove(cube)
informe["escala_base_aplicada"] = {"x": KX, "y": K, "z": K}
fus = bpy.data.objects["fuselage"]
liner = bpy.data.objects.get("fuselage.001")


def coleccion(nombre: str, padre) -> bpy.types.Collection:
    c = bpy.data.collections.new(nombre)
    padre.children.link(c)
    return c


CUB_EN = {SUP: "Upper", PRIN: "Main", INF: "Lower"}
TIPOS = {"suelo": "Floor_Ceiling", "lateral": "Sidewalls_Windows", "tabique": "Bulkheads_Partitions",
         "puerta": "Doors", "escalera": "Stairs"}
col_walls = coleccion("AF1_Interior_Walls", sc.collection)
col_furn = coleccion("AF1_Furniture", sc.collection)
CW: dict = {}
CF_DECK: dict = {}
for cub in (SUP, PRIN, INF):
    cd = coleccion(f"Walls_{CUB_EN[cub]}_deck", col_walls)
    for k, v in TIPOS.items():
        CW[(cub, k)] = coleccion(f"{CUB_EN[cub]}_{v if not (cub is INF and k == 'lateral') else 'Sidewalls'}", cd)
    CF_DECK[cub] = coleccion(f"Furniture_{CUB_EN[cub]}_deck", col_furn)
CF: dict = {}


def col_sala(cub, sala: str):
    if (cub, sala) not in CF:
        CF[(cub, sala)] = coleccion(sala, CF_DECK[cub])
    return CF[(cub, sala)]


# Salas en el orden del documento (las vacías se eliminan al final)
for cub in (SUP, PRIN, INF):
    for z in dist.zonas_de(cub):
        if z.area is not dist.Area.PUERTA and z.area is not dist.Area.NO_UTIL:
            col_sala(cub, z.nombre)

# ===========================================================================
# Materiales
# ===========================================================================
MAT: dict[str, bpy.types.Material] = {}


def material(nombre, rgb, rug=0.5, metal=0.0, emision=0.0, transmision=0.0):
    mt = bpy.data.materials.new(f"AF1_{nombre}")
    rgba = (*rgb, 1.0)
    mt.diffuse_color = rgba
    mt.roughness = rug
    mt.metallic = metal
    try:
        mt.use_nodes = True
    except AttributeError:
        pass
    b = mt.node_tree.nodes.get("Principled BSDF") if mt.node_tree else None
    if b:
        b.inputs["Base Color"].default_value = rgba
        b.inputs["Roughness"].default_value = rug
        b.inputs["Metallic"].default_value = metal
        if emision:
            b.inputs["Emission Color"].default_value = rgba
            b.inputs["Emission Strength"].default_value = emision
        if transmision:
            b.inputs["Transmission Weight"].default_value = transmision
    MAT[nombre] = mt


for n, rgb, kw in (
        ("Carpet", (0.16, 0.20, 0.30), {"rug": 0.9}), ("Lining", (0.86, 0.84, 0.79), {}),
        ("Dado", (0.34, 0.22, 0.13), {"rug": 0.35}), ("Kickstrip", (0.17, 0.17, 0.18), {}),
        ("Ceiling", (0.94, 0.93, 0.90), {}), ("Partition", (0.80, 0.76, 0.69), {}),
        ("Door_Leaf", (0.40, 0.26, 0.15), {"rug": 0.35}), ("Door_Exterior", (0.78, 0.78, 0.77), {}),
        ("Window_Glass", (0.10, 0.15, 0.22), {"rug": 0.05, "transmision": 0.6}),
        ("Window_Bezel", (0.93, 0.93, 0.92), {"rug": 0.3}), ("Metal", (0.62, 0.63, 0.65), {"metal": 0.8, "rug": 0.3}),
        ("Handrail", (0.72, 0.62, 0.42), {"metal": 0.9, "rug": 0.25}), ("Stair_Tread", (0.22, 0.22, 0.24), {"rug": 0.8}),
        ("Galley", (0.71, 0.72, 0.74), {"metal": 0.6, "rug": 0.35}), ("Galley_Cart", (0.55, 0.57, 0.60), {"metal": 0.5}),
        ("Lavatory", (0.90, 0.91, 0.92), {}), ("Cabinet", (0.45, 0.31, 0.19), {"rug": 0.35}),
        ("Console", (0.13, 0.14, 0.16), {}), ("Screen", (0.05, 0.12, 0.25), {"emision": 1.5}),
        ("Exit_Sign", (0.05, 0.75, 0.25), {"emision": 4.0}), ("Seat_Fabric", (0.24, 0.27, 0.36), {"rug": 0.9}),
        ("Mattress", (0.36, 0.42, 0.58), {"rug": 0.9}), ("Medical", (0.60, 0.78, 0.76), {}),
        ("Hold_Lining", (0.66, 0.66, 0.63), {}), ("Hold_Floor", (0.33, 0.33, 0.34), {"rug": 0.8}),
        ("Container", (0.64, 0.65, 0.67), {"metal": 0.6, "rug": 0.4}), ("Rack", (0.21, 0.23, 0.26), {"metal": 0.3}),
        ("Upholstery", (0.52, 0.42, 0.33), {"rug": 0.8}), ("Bedding", (0.92, 0.91, 0.88), {"rug": 0.95}),
        ("Duvet", (0.20, 0.26, 0.42), {"rug": 0.95}), ("Table_Wood", (0.30, 0.18, 0.10), {"rug": 0.25}),
        ("Container_Door", (0.16, 0.17, 0.19), {"rug": 0.85}), ("Strap", (0.80, 0.55, 0.10), {"rug": 0.7}),
        ("Belt", (0.05, 0.05, 0.05), {"rug": 0.9}), ("Loader", (0.85, 0.66, 0.10), {"rug": 0.5})):
    material(n, rgb, **kw)

# ===========================================================================
# Cotas y piel del fuselaje
# ===========================================================================
vent = json.loads(VENTANAS.read_text(encoding="utf-8"))["filas"]
Z_VENT = vent["principal_izquierdo"]["z"] * K
Z_SUELO = Z_VENT - m.ASSET_Z_VENTANA * S
Z_VENT_SUP = 0.5 * (vent["superior_izquierdo"]["z"] + vent["superior_derecho"]["z"]) * K
Z_SUP = Z_VENT_SUP - m.ASSET_Z_VENTANA * S
Z_TECHO_NOM = Z_SUELO + (7.96 - m.ASSET_Z_SUELO) * S
Z_TECHO_MAX = Z_SUP - ESP_FORJADO_SUP - 0.02
Z_INF = -1.80
Z_TECHO_INF = Z_SUELO - 0.40
Z0 = {SUP: Z_SUP, PRIN: Z_SUELO, INF: Z_INF}

PIEL = ["fuselage", "cargo1", "cargo2", "cargo3", "noseDoorL1", "noseDoorL2", "noseDoorR1", "noseDoorR2"]
_V, _F, _off = [], [], 0
for _n in PIEL:
    _o = bpy.data.objects.get(_n)
    if _o is None:
        continue
    _V += [_o.matrix_world @ v.co for v in _o.data.vertices]
    _F += [[i + _off for i in p.vertices] for p in _o.data.polygons]
    _off += len(_o.data.vertices)
bvh = BVHTree.FromPolygons(_V, _F)
informe["piel"] = PIEL


@lru_cache(maxsize=None)
def _hw(xr: float, zr: float, lado: int) -> float:
    h = bvh.ray_cast(Vector((xr, 0.0, zr)), Vector((0.0, float(lado), 0.0)), 8.0)
    if h[0] is None:
        h = bvh.ray_cast(Vector((xr, 0.0, zr)), Vector((0.0, -float(lado), 0.0)), 8.0)
    return h[3] if h[0] is not None else 0.0


def cerrado(x: float, z: float) -> bool:
    """La sección es cerrada en (x, z): la piel corta a ambos lados."""
    return all(bvh.ray_cast(Vector((x, 0.0, z)), Vector((0.0, l_, 0.0)), 8.0)[0] is not None for l_ in (1, -1))


def hw(x: float, z: float, lado: int) -> float:
    """Semianchura de la piel en (x, z) hacia +y (lado 1) o -y (lado -1)."""
    return _hw(round(x, 3), round(z, 3), lado)


def y_lin(cub, x: float, z: float, lado: int) -> float:
    """Cara interior del revestimiento (con signo)."""
    h = hw(x, z, lado) - T_LIN[cub]
    if cub is PRIN:
        h = min(h, e.CARA_LATERAL)
    return lado * max(h, 0.0)


def y_puerta(cub, x: float, z: float, lado: int) -> float:
    """Cara interior de la hoja de puerta: 16 cm dentro de la piel y nunca por dentro del revestimiento."""
    return lado * max(hw(x, z, lado) - PROF_PUERTA, abs(y_lin(cub, x, z, lado)) + 0.03)


def ancho_lin(cub, x: float, z: float) -> float:
    return min(abs(y_lin(cub, x, z, 1)), abs(y_lin(cub, x, z, -1)))


def techo_nominal(cub, x: float) -> float:
    if cub is PRIN:
        return Z_TECHO_MAX if x > X_HUMP + 0.01 else Z_TECHO_NOM
    if cub is SUP:
        return Z_SUP + 2.10
    return Z_TECHO_INF


@lru_cache(maxsize=None)
def _techo(cub, xr: float) -> float:
    z = techo_nominal(cub, xr)
    while z > Z0[cub] + 1.0 and ancho_lin(cub, xr, z) < ANCHO_MIN_TECHO[cub]:
        z -= 0.01
    return z


def techo(cub, x: float) -> float:
    return _techo(cub, round(x, 4))


def ylim_caja(cub, x0: float, x1: float, z0: float, z1: float) -> float:
    """Semianchura libre del revestimiento en un volumen (mínimo de ambos lados)."""
    xs = np.linspace(x0, x1, 4)
    zs = np.linspace(z0, z1, 5)
    return min(ancho_lin(cub, x, z) for x in xs for z in zs)


# Límites físicos de cubierta: donde la piel deja suelo y altura útiles
def ultimo_valido(s_ini, s_fin, ok, paso=0.05):
    s = s_ini
    while (s < s_fin if s_fin > s_ini else s > s_fin) and not ok(s):
        s += paso if s_fin > s_ini else -paso
    return round(s, 2)


X_HUMP = X(22.6)
ok_principal = lambda s: (ancho_lin(PRIN, X(s), Z_SUELO + 0.01) >= 0.9  # noqa: E731
                          and techo(PRIN, X(s)) - Z_SUELO >= 1.9
                          and all(cerrado(X(s) + dx, z) for dx in (0.0, 0.1)
                                  for z in np.linspace(Z_SUELO, techo(PRIN, X(s)), 6))
                          and bvh.ray_cast(Vector((X(s) + 0.1, 0, techo(PRIN, X(s)))), Vector((0, 0, 1)), 5.0)[0]
                          is not None)
ok_inferior = lambda s: (ancho_lin(INF, X(s), Z_INF + 0.01) >= 0.9  # noqa: E731
                         and all(cerrado(X(s), z) for z in np.linspace(Z_INF + 0.02, Z_TECHO_INF - 0.02, 6))
                         and bvh.ray_cast(Vector((X(s), 0, Z_INF + 0.05)), Vector((0, 0, -1)), 3.0)[0] is not None
                         and bvh.ray_cast(Vector((X(s), 0, Z_INF + 0.05)), Vector((0, 0, 1)), 9.0)[0].z > Z_SUELO)
lim = e.Limites(
    principal=(ultimo_valido(2.0, 6.0, ok_principal), ultimo_valido(65.5, 58.0, ok_principal)),
    superior=(4.5, 22.6),
    inferior_proa=(ultimo_valido(6.5, 9.2, ok_inferior), 23.5),
    inferior_popa=(ultimo_valido(38.5, 45.0, ok_inferior), ultimo_valido(57.0, 50.0, ok_inferior)))
informe["limites_cubierta_s_doc"] = {"principal": lim.principal, "superior": lim.superior,
                                     "inferior_proa": lim.inferior_proa, "inferior_popa": lim.inferior_popa}
for nom, (a, b), (a0, b0) in (("principal", lim.principal, (2.0, 65.5)), ("inferior_proa", lim.inferior_proa, (6.5, 23.5)),
                              ("inferior_popa", lim.inferior_popa, (38.5, 57.0))):
    if abs(a - a0) > 1e-6 or abs(b - b0) > 1e-6:
        informe["avisos"].append(f"Cubierta {nom}: la piel limita el tramo útil a s = {a:.2f}-{b:.2f} m "
                                 f"(documento: {a0}-{b0} m).")
log("Límites de cubierta", informe["limites_cubierta_s_doc"])
informe["cotas"] = {"z_suelo_principal": Z_SUELO, "z_ventana_principal": Z_VENT, "z_techo_principal": Z_TECHO_NOM,
                    "z_techo_bajo_superior": Z_TECHO_MAX, "z_suelo_superior": Z_SUP, "z_suelo_inferior": Z_INF,
                    "z_techo_inferior": Z_TECHO_INF, "cara_revestimiento_principal": e.CARA_LATERAL,
                    "fachada_salas": e.R_SALAS}
informe["puerta_superior"] = m.puerta_superior()


# ===========================================================================
# Constructor de mallas
# ===========================================================================
class Malla:
    """Acumula geometría en un bmesh y la convierte en objeto con origen en el centro."""

    def __init__(self, nombre: str):
        self.nombre = nombre
        self.bm = bmesh.new()
        self.mats: list = []

    def mi(self, mat: str) -> int:
        mt = MAT[mat]
        if mt not in self.mats:
            self.mats.append(mt)
        return self.mats.index(mt)

    def v(self, p) -> bmesh.types.BMVert:
        return self.bm.verts.new(p)

    def cara(self, vs, mat: str):
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = self.mi(mat)
        return f

    def solido(self, caras):
        bmesh.ops.recalc_face_normals(self.bm, faces=[f for f in caras if f])

    def caja(self, x0, x1, y0, y1, z0, z1, mat: str):
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        z0, z1 = sorted((z0, z1))
        p = [self.v((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        idx = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
        self.solido([self.cara([p[i] for i in q], mat) for q in idx])

    def prisma(self, contorno, eje: str, a0: float, a1: float, mat: str, contorno_fin=None):
        """Contorno 2D extruido de a0 a a1 a lo largo de eje ('x': (y, z); 'y': (x, z); 'z': (x, y)).

        Con contorno_fin (mismo número de puntos), sólido de transición entre ambos contornos.
        """
        def p3(u, v, a):
            return {"x": (a, u, v), "y": (u, a, v), "z": (u, v, a)}[eje]
        c0 = [self.v(p3(u, v, a0)) for u, v in contorno]
        c1 = [self.v(p3(u, v, a1)) for u, v in (contorno if contorno_fin is None else contorno_fin)]
        n = len(contorno)
        caras = [self.cara(c0, mat), self.cara(c1[::-1], mat)]
        caras += [self.cara([c0[i], c0[(i + 1) % n], c1[(i + 1) % n], c1[i]], mat) for i in range(n)]
        self.solido(caras)

    def tubo(self, puntos, r: float, mat: str, lados: int = 6):
        """Tubo de sección poligonal a lo largo de una polilínea."""
        P = [Vector(p) for p in puntos]
        anillos = []
        for i, p in enumerate(P):
            t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
            a = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            u = t.cross(a).normalized()
            w = t.cross(u)
            anillos.append([self.v(p + r * (math.cos(k * 2 * math.pi / lados) * u + math.sin(k * 2 * math.pi / lados) * w))
                            for k in range(lados)])
        caras = [self.cara(anillos[0][::-1], mat), self.cara(anillos[-1], mat)]
        for a, b in zip(anillos[:-1], anillos[1:]):
            for k in range(lados):
                caras.append(self.cara([a[k], a[(k + 1) % lados], b[(k + 1) % lados], b[k]], mat))
        self.solido(caras)

    def objeto(self, col, limpiar=True):
        bm = self.bm
        if limpiar:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
            bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
        if not bm.faces:
            bm.free()
            return None
        P = np.array([v.co[:] for v in bm.verts])
        c = 0.5 * (P.min(0) + P.max(0))
        bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(-c))
        me = bpy.data.meshes.new(self.nombre)
        bm.to_mesh(me)
        bm.free()
        for mt in self.mats:
            me.materials.append(mt)
        me.update()
        ob = bpy.data.objects.new(self.nombre, me)
        ob.location = Vector(c)
        col.objects.link(ob)
        return ob


def solidificar(bm, caras, espesor: float, hacia: Vector):
    """Da espesor a una superficie hacia el sentido indicado (solidify extruye contra la normal)."""
    bm.normal_update()
    n = sum((f.normal * f.calc_area() for f in caras), Vector())
    bmesh.ops.solidify(bm, geom=caras, thickness=espesor if n.dot(hacia) < 0 else -espesor)


def placa_conformada(mm: Malla, ux, uz, y_frente, y_fondo, mat: str):
    """Sólido cuya cara delantera sigue y_frente(x, z) y la trasera y_fondo(x, z)."""
    g0 = [[mm.v((x, y_frente(x, z), z)) for z in uz] for x in ux]
    g1 = [[mm.v((x, y_fondo(x, z), z)) for z in uz] for x in ux]
    nx, nz = len(ux), len(uz)
    caras = []
    for a in range(nx - 1):
        for b in range(nz - 1):
            caras.append(mm.cara([g0[a][b], g0[a + 1][b], g0[a + 1][b + 1], g0[a][b + 1]], mat))
            caras.append(mm.cara([g1[a][b + 1], g1[a + 1][b + 1], g1[a + 1][b], g1[a][b]], mat))
    borde = [(a, 0) for a in range(nx)] + [(nx - 1, b) for b in range(1, nz)] + \
            [(a, nz - 1) for a in range(nx - 2, -1, -1)] + [(0, b) for b in range(nz - 2, 0, -1)]
    for k in range(len(borde)):
        (a, b), (c, d) = borde[k], borde[(k + 1) % len(borde)]
        caras.append(mm.cara([g0[a][b], g1[a][b], g1[c][d], g0[c][d]], mat))
    mm.solido(caras)


# ===========================================================================
# 2. Estructura: suelos, techos y revestimientos
# ===========================================================================
TABIQUES = e.tabiques(lim)
CAJAS = e.cajas(lim)
ESTRUCTURA: list = []          # objetos de estructura (para la verificación)


def huecos_en(cub, tipo: str) -> list[tuple[float, float, float, float]]:
    """Huecos rectangulares (x0, x1, y0, y1) en suelos y techos."""
    out = []
    sc_, yc_, r_ = e.escalera_caracol()
    pozo = (X(sc_ + r_) - 0.02, X(sc_ - r_) + 0.02, yc_ - r_ - 0.02, yc_ + r_ + 0.02)
    if cub is PRIN and tipo == "techo":
        out.append(pozo)
        out.append((X(48.95), X(48.35), -0.35, 0.35))          # escotilla del módulo de literas
    if cub is SUP and tipo == "suelo":
        out.append(pozo)
    if cub is PRIN and tipo == "suelo":
        for _, s0, s1 in e.trampillas():
            out.append((X(s1), X(s0), -0.45, 0.45))
    if cub is INF and tipo == "techo":
        for sb, st in (e.escalera_inferior_proa(lim), e.escalera_inferior_popa()):
            out.append((X(st + 0.62), X(st), -0.47, 0.47))
    return out


def columnas(xa: float, xb: float, extra=()) -> list[float]:
    xs = set(np.round(np.arange(xa, xb, DX), 5)) | {round(xa, 5), round(xb, 5)}
    xs |= {round(v, 5) for v in extra if xa < v < xb}
    xs = sorted(xs)
    out = [xs[0]]
    for v in xs[1:]:
        if v - out[-1] > 1e-3:
            out.append(v)
    return out


def placa(nombre, cub, xs, zfun, wfun, huecos, espesor, arriba: bool, mat, col):
    """Suelo (arriba=True: espesor hacia abajo) o techo, con huecos rectangulares."""
    xmin, xmax = min(xs), max(xs)
    huecos = [h for h in huecos if h[0] < xmax and h[1] > xmin]
    wmax = max(max(wfun(x)) for x in xs)
    ys = set(np.round(np.arange(-wmax, wmax + 1e-6, 0.25), 5)) | {0.0, round(-wmax, 5), round(wmax, 5)}
    xs = sorted(set(xs) | {round(h[k], 5) for h in huecos for k in (0, 1) if xmin < h[k] < xmax})
    for h in huecos:
        ys |= {round(h[2], 5), round(h[3], 5)}
    ys = sorted(ys)
    mm = Malla(nombre)
    vv = {}

    def V(i, k):
        if (i, k) not in vv:
            wl, wr = wfun(xs[i])
            vv[(i, k)] = mm.v((xs[i], float(np.clip(ys[k], -wr, wl)), zfun(xs[i])))
        return vv[(i, k)]

    caras = []
    for i in range(len(xs) - 1):
        xm = 0.5 * (xs[i] + xs[i + 1])
        for k in range(len(ys) - 1):
            ym = 0.5 * (ys[k] + ys[k + 1])
            if any(h[0] < xm < h[1] and h[2] < ym < h[3] for h in huecos):
                continue
            q = [V(i, k), V(i + 1, k), V(i + 1, k + 1), V(i, k + 1)]
            if not arriba:
                q = q[::-1]
            u = []
            for vtx in q:
                if not u or (vtx.co - u[-1].co).length > 1e-6:
                    u.append(vtx)
            if len(u) > 2 and (u[0].co - u[-1].co).length < 1e-6:
                u.pop()
            if len(u) < 3:
                continue
            f = mm.cara(u, mat)
            if f is not None and f.calc_area() > 1e-7:
                caras.append(f)
            elif f is not None:
                mm.bm.faces.remove(f)
    bmesh.ops.remove_doubles(mm.bm, verts=mm.bm.verts, dist=1e-6)
    solidificar(mm.bm, mm.bm.faces[:], espesor, Vector((0, 0, -1 if arriba else 1)))
    for v_ in mm.bm.verts:
        zr = zfun(v_.co.x)
        if abs(v_.co.z - zr) > espesor / 2:
            lado = 1 if v_.co.y >= 0 else -1
            lim_y = abs(y_lin(cub, v_.co.x, v_.co.z, lado))
            if abs(v_.co.y) > lim_y:
                v_.co.y = lado * lim_y
    ob = mm.objeto(col, limpiar=False)
    ESTRUCTURA.append(ob)
    return ob


def segmentos(cub) -> list[tuple[float, float]]:
    """Tramos de cubierta (s0, s1) de mamparo extremo a mamparo extremo."""
    if cub is PRIN:
        return [lim.principal]
    if cub is SUP:
        return [lim.superior]
    return [lim.inferior_proa, lim.inferior_popa]


X_PUERTAS = [float(x) for x in m.x_mundo(m.estaciones_puertas_base())]
informe["ventanas"] = {}
VENT_INT = defaultdict(set)          # (cubierta, lado) -> x de las ventanas con hueco en el revestimiento


def ventanas_de(cub, lado, xa, xb, cortes) -> list[float]:
    fila = {(PRIN, 1): "principal_izquierdo", (PRIN, -1): "principal_derecho",
            (SUP, 1): "superior_izquierdo", (SUP, -1): "superior_derecho"}.get((cub, lado))
    if fila is None:
        return []
    out = []
    omit = informe.setdefault("ventanas_omitidas", {}).setdefault(f"{fila}_{xa:.2f}", [])
    for xw in np.array(vent[fila]["x"]) * KX:
        if not (xa + VENT_A / 2 + 0.05 < xw < xb - VENT_A / 2 - 0.05):
            omit.append((round(float(xw), 3), "fuera del tramo"))
            continue
        if any(abs(xw - xc) < w / 2 for xc, w in cortes):         # centro dentro del mamparo
            omit.append((round(float(xw), 3), "mamparo"))
            continue
        if cub is PRIN and any(abs(xw - xd) < VENT_A / 2 + e.ANCHO_PUERTA_EXT / 2 + 0.06 for xd in X_PUERTAS):
            omit.append((round(float(xw), 3), "puerta"))
            continue
        out.append(float(xw))
        VENT_INT[(cub, lado)].add(round(float(xw), 4))
    return out


def cortes_ventanas(cub) -> list[tuple[float, float]]:
    """Mamparos de lado a lado: no se abre la ventana cuyo centro cae en el espesor del mamparo; si solo
    lo roza, se abre partida a ambos lados, como la ventana exterior."""
    return [(X(t.s0), T) for t in TABIQUES if t.cubierta is cub and t.completo]


def aberturas(cub, lado, s0, s1) -> list[tuple]:
    """Huecos (x0, x1, z0, z1, tipo) del revestimiento: ventanas ('v') y puertas ('p')."""
    xa, xb = X(s1) + T, X(s0) - T
    z0 = Z0[cub]
    zv = {PRIN: Z_VENT, SUP: Z_VENT_SUP}.get(cub)
    out = [(xw - VENT_A / 2, xw + VENT_A / 2, zv - VENT_B / 2, zv + VENT_B / 2, "v")
           for xw in ventanas_de(cub, lado, xa, xb, cortes_ventanas(cub))]
    if cub is PRIN:
        out += [(xd - e.ANCHO_PUERTA_EXT / 2 - 0.005, xd + e.ANCHO_PUERTA_EXT / 2 + 0.005, z0,
                 z0 + e.ALTO_PUERTA_EXT + 0.01, "p") for xd in X_PUERTAS if xa < xd < xb]
    return out


def columnas_extra(cub, s0, s1) -> list[float]:
    """Columnas comunes a suelo, techo y revestimientos (huecos, escalón del techo y mamparos)."""
    ex = [a[k] for lado in (1, -1) for a in aberturas(cub, lado, s0, s1) for k in (0, 1)]
    if cub is PRIN:
        ex += [X_HUMP, X_HUMP + 0.02]
    for t in TABIQUES:
        if t.cubierta is cub and t.completo:
            ex += [X(t.s0) - T / 2, X(t.s0) + T / 2]
    return ex


for cub in (SUP, PRIN, INF):
    for k_seg, (s0, s1) in enumerate(segmentos(cub)):
        xa, xb = X(s1), X(s0)                                # aft, proa (caras exteriores de mamparo)
        suf = f"_{k_seg + 1}" if cub is INF else ""
        extra = columnas_extra(cub, s0, s1)
        xs_suelo = columnas(xa, xb, extra)
        z0 = Z0[cub]
        mat_s = "Hold_Floor" if cub is INF else "Carpet"
        placa(f"{CUB_EN[cub][:1]}D_Floor{suf}", cub, xs_suelo, lambda x, z0=z0: z0,
              lambda x, c=cub, z0=z0: (abs(y_lin(c, x, z0 + 0.001, 1)), abs(y_lin(c, x, z0 + 0.001, -1))),
              huecos_en(cub, "suelo"), ESP_FORJADO_SUP if cub is SUP else ESP_SUELO, True, mat_s, CW[(cub, "suelo")])
        xs_t = columnas(xa + T, xb - T, extra)
        placa(f"{CUB_EN[cub][:1]}D_Ceiling{suf}", cub, xs_t, lambda x, c=cub: techo(c, x),
              lambda x, c=cub: (abs(y_lin(c, x, techo(c, x), 1)), abs(y_lin(c, x, techo(c, x), -1))),
              huecos_en(cub, "techo"), ESP_TECHO, False, "Hold_Lining" if cub is INF else "Ceiling", CW[(cub, "suelo")])
log("Suelos y techos")


# --- Revestimientos laterales con ventanas y puertas ------------------------
def anillo(mm: Malla, cub, lado, xc, zc, a_in, b_in, r_in, a_out, b_out, r_out, off0, off1, mat):
    """Marco de esquinas redondeadas sobre el revestimiento (entre off0 y off1 hacia dentro)."""
    ci = e.rect_redondeado(a_in, b_in, r_in)
    co = e.rect_redondeado(a_out, b_out, r_out)

    def p(u, v, off):
        x, z = xc + u, zc + v
        return (x, y_lin(cub, x, z, lado) - lado * off, z)

    li0 = [mm.v(p(u, v, off0)) for u, v in ci]
    lo0 = [mm.v(p(u, v, off0)) for u, v in co]
    li1 = [mm.v(p(u, v, off1)) for u, v in ci]
    lo1 = [mm.v(p(u, v, off1)) for u, v in co]
    n = len(ci)
    caras = []
    for i in range(n):
        j = (i + 1) % n
        caras += [mm.cara([li1[i], lo1[i], lo1[j], li1[j]], mat), mm.cara([li0[j], lo0[j], lo0[i], li0[i]], mat),
                  mm.cara([lo0[i], lo0[j], lo1[j], lo1[i]], mat), mm.cara([li0[j], li0[i], li1[i], li1[j]], mat)]
    mm.solido(caras)


def revestimiento(cub, lado, s0, s1, suf=""):
    """Revestimiento lateral entre mamparos extremos, con huecos de ventana y de puerta."""
    xa, xb = X(s1) + T, X(s0) - T
    tag = "L" if lado > 0 else "R"
    pre = f"{CUB_EN[cub][:1]}D"
    z0 = Z0[cub]
    zv = {PRIN: Z_VENT, SUP: Z_VENT_SUP}.get(cub)
    abert = aberturas(cub, lado, s0, s1)
    informe["ventanas"][f"{pre}_{tag}{suf}"] = sum(a[4] == "v" for a in abert)
    xs = columnas(xa, xb, columnas_extra(cub, s0, s1))
    tops = [techo(cub, x) for x in xs]
    niveles = {z0, z0 + 0.12, z0 + 0.62, *[a[k] for a in abert for k in (2, 3)], *tops}
    niveles |= set(np.arange(z0, max(tops), 0.10))
    niveles = sorted({round(z, 5) for z in niveles})
    mm = Malla(f"{pre}_Sidewall_{tag}{suf}")
    vv = {}

    def V(i, j):
        z = min(niveles[j], tops[i])
        key = (i, round(z, 5))
        if key not in vv:
            vv[key] = mm.v((xs[i], y_lin(cub, xs[i], z, lado), z))
        return vv[key]

    for i in range(len(xs) - 1):
        xm = 0.5 * (xs[i] + xs[i + 1])
        for j in range(len(niveles) - 1):
            zm = 0.5 * (niveles[j] + niveles[j + 1])
            if any(a[0] < xm < a[1] and a[2] < zm < a[3] for a in abert):
                continue
            q = [V(i, j), V(i + 1, j), V(i + 1, j + 1), V(i, j + 1)]
            if lado < 0:
                q = q[::-1]
            u = []
            for vtx in q:
                if vtx not in u:
                    u.append(vtx)
            if len(u) < 3:
                continue
            mat = ("Hold_Lining" if cub is INF else "Kickstrip" if zm < z0 + 0.12 else "Dado" if zm < z0 + 0.62
                   else "Lining")
            mm.cara(u, mat)

    # Derrames de huecos: del borde del revestimiento al cristal o a la puerta
    vid = Malla(f"{pre}_Window_Glass_{tag}{suf}")
    mar = Malla(f"{pre}_Window_Bezels_{tag}{suf}")
    pue = Malla(f"{pre}_Door_Panels_{tag}{suf}")
    for x0, x1, za, zb, tipo in abert:
        i0, i1 = xs.index(min(xs, key=lambda v: abs(v - x0))), xs.index(min(xs, key=lambda v: abs(v - x1)))
        j0, j1 = niveles.index(round(za, 5)), niveles.index(round(zb, 5))
        borde = ([V(i, j0) for i in range(i0, i1 + 1)] + [V(i1, j) for j in range(j0 + 1, j1 + 1)]
                 + [V(i, j1) for i in range(i1 - 1, i0 - 1, -1)] + [V(i0, j) for j in range(j1 - 1, j0, -1)])
        if tipo == "v":
            fondo = [mm.v((b.co.x, lado * (hw(b.co.x, b.co.z, lado) - PROF_CRISTAL), b.co.z)) for b in borde]
        else:
            fondo = [mm.v((b.co.x, y_puerta(cub, b.co.x, b.co.z, lado), b.co.z)) for b in borde]
        n = len(borde)
        for k in range(n):
            q = [borde[k], borde[(k + 1) % n], fondo[(k + 1) % n], fondo[k]]
            if lado > 0:
                q = q[::-1]
            mat = "Window_Bezel" if tipo == "v" else "Door_Exterior"
            mm.cara(q, mat)
        if tipo == "v":
            xc, zc = 0.5 * (x0 + x1), 0.5 * (za + zb)
            cr = [vid.v(f.co[:]) for f in fondo]
            cv = vid.v((xc, lado * (hw(xc, zc, lado) - PROF_CRISTAL), zc))
            for k in range(n):
                tri = [cr[k], cr[(k + 1) % n], cv]
                vid.cara(tri if lado > 0 else tri[::-1], "Window_Glass")
            anillo(mar, cub, lado, xc, zc, VENT_A - 0.03, VENT_B - 0.03, 0.10, VENT_A + 0.12, VENT_B + 0.12, 0.13,
                   0.008, 0.020, "Window_Bezel")
        else:
            # Hoja de la puerta de pasajeros ceñida a la piel (5 cm de espesor), 2.5 mm de holgura
            xc = 0.5 * (x0 + x1)
            ux = np.linspace(x0 + 0.0025, x1 - 0.0025, 9)
            uz = np.linspace(za + 0.0025, zb - 0.0025, 14)
            placa_conformada(pue, ux, uz, lambda x, z: y_puerta(cub, x, z, lado),
                             lambda x, z: y_puerta(cub, x, z, lado) + lado * 0.05, "Door_Exterior")
            # Ventanillas de la hoja en las mismas estaciones que las pintadas en el exterior
            fila_ = {1: "principal_izquierdo", -1: "principal_derecho"}[lado]
            xs_v = [float(x_) for x_ in np.array(vent[fila_]["x"]) * KX if abs(x_ - xc) < e.ANCHO_PUERTA_EXT / 2]
            for xw_ in xs_v:
                a_, b_ = (VENT_A - 0.06) / 2, (VENT_B - 0.06) / 2
                # Apoyo en el punto más interior de la hoja (cara curva) para no salir de la piel
                yv_ = lado * min(lado * y_puerta(cub, xw_ + du, zv + dv, lado)
                                 for du in (-a_ - 0.03, 0.0, a_ + 0.03) for dv in (-b_ - 0.03, 0.0, b_ + 0.03))
                pue.caja(xw_ - a_, xw_ + a_, yv_ - lado * 0.001, yv_ - lado * 0.004, zv - b_, zv + b_, "Window_Glass")
                for (u0, u1, w0, w1) in ((-a_ - 0.03, a_ + 0.03, -b_ - 0.03, -b_), (-a_ - 0.03, a_ + 0.03, b_, b_ + 0.03),
                                         (-a_ - 0.03, -a_, -b_, b_), (a_, a_ + 0.03, -b_, b_)):
                    pue.caja(xw_ + u0, xw_ + u1, yv_ - lado * 0.001, yv_ - lado * 0.012, zv + w0, zv + w1, "Window_Bezel")
            informe.setdefault("ventanillas_de_puerta", {})[f"{tag}_{xc:.2f}"] = len(xs_v)
            # Tirador, fuera de las ventanillas
            yh = y_puerta(cub, xc, za + 1.05, lado)
            x_t = max([xc + 0.30] + [xw_ + VENT_A / 2 + 0.02 for xw_ in xs_v])
            pue.caja(x_t, x_t + 0.10, yh, yh - lado * 0.05, za + 0.98, za + 1.12, "Metal")
    ob = mm.objeto(CW[(cub, "lateral")])
    ESTRUCTURA.append(ob)
    for mx in (vid, mar):
        o = mx.objeto(CW[(cub, "lateral")])
        if o:
            ESTRUCTURA.append(o)
    o = pue.objeto(CW[(cub, "puerta")])
    if o:
        ESTRUCTURA.append(o)


for cub in (SUP, PRIN, INF):
    for k_seg, (s0, s1) in enumerate(segmentos(cub)):
        for lado in (1, -1):
            revestimiento(cub, lado, s0, s1, f"_{k_seg + 1}" if cub is INF else "")
log("Revestimientos", informe["ventanas"])


# ===========================================================================
# Tabiques (mamparos y fachadas) con puertas correderas
# ===========================================================================
def contorno_mamparo(t: e.Tabique, x_cara: float):
    """Contorno (y, z) del mamparo en una de sus caras, con muescas de puerta en la base.

    Los mamparos de lado a lado se ciñen al revestimiento en cada cara (sólido de transición).
    """
    cub = t.cubierta
    z0 = Z0[cub]
    zt = techo(cub, x_cara)
    if t.alto_max is not None:
        zt = min(zt, z0 + t.alto_max)
    if t.completo:
        zz = np.linspace(z0, zt, 28)
        wl = [abs(y_lin(cub, x_cara, z, 1)) - 0.002 for z in zz]
        wr = [abs(y_lin(cub, x_cara, z, -1)) - 0.002 for z in zz]
    else:
        zz = np.array([z0, zt])
        wl, wr = [t.y1, t.y1], [-t.y0, -t.y0]
    base = [(-wr[0], z0)]
    for p in sorted(t.puertas, key=lambda q: q.centro):
        base += [(p.centro - p.ancho / 2, z0), (p.centro - p.ancho / 2, z0 + p.alto),
                 (p.centro + p.ancho / 2, z0 + p.alto), (p.centro + p.ancho / 2, z0)]
    base.append((wl[0], z0))
    dcha = [(w, z) for w, z in zip(wl[1:], zz[1:])]
    izda = [(-w, z) for w, z in zip(wr[1:], zz[1:])][::-1]
    return base + dcha + izda, zt


def hoja_corredera(mm: Malla, eje: str, plano: float, centro: float, ancho: float, alto: float, z0: float,
                   desplazamiento: float = 0.0):
    """Hoja de puerta corredera centrada en el espesor del tabique, con tiradores.

    desplazamiento: recorrido de la hoja a lo largo del tabique (0: cerrada); abierta, queda alojada
    en el espesor del tabique con el canto del tirador a la vista.
    """
    a, b = centro - ancho / 2 + 0.005 + desplazamiento, centro + ancho / 2 - 0.005 + desplazamiento
    # Tirador en el canto que queda a la vista (abierta) o junto al canto de cierre (cerrada)
    t0, t1 = {1: (a + 0.04, a + 0.08), -1: (b - 0.08, b - 0.04), 0: (b - 0.12, b - 0.08)}[int(np.sign(desplazamiento))]
    if eje == "x":
        mm.caja(plano - 0.02, plano + 0.02, a, b, z0 + 0.005, z0 + alto - 0.005, "Door_Leaf")
        for s_ in (-1, 1):
            mm.caja(plano + s_ * 0.02, plano + s_ * 0.045, t0, t1, z0 + 0.95, z0 + 1.15, "Metal")
    else:
        mm.caja(a, b, plano - 0.02, plano + 0.02, z0 + 0.005, z0 + alto - 0.005, "Door_Leaf")
        for s_ in (-1, 1):
            mm.caja(t0, t1, plano + s_ * 0.02, plano + s_ * 0.045, z0 + 0.95, z0 + 1.15, "Metal")


# Puertas de las salas con plazas ocupadas en despegue y aterrizaje: abiertas y enclavadas (CS 25.813(e) y (f)),
# con la hoja alojada en el tabique y 10 cm de canto a la vista; no invaden el pasillo lateral
SALAS_PUERTA_ABIERTA = ("Suite presidencial", "Despacho presidencial", "Sala de conferencias", "Suite médica",
                        "Seguridad")
TABIQUES_PUERTA_ABIERTA = {"MD_Bulkhead_Suite": "Suite presidencial",
                           "MD_Bulkhead_15.4": "Despacho presidencial / Sala de conferencias",
                           "MD_Partition_Medical": "Suite médica"}
NOMBRES_TABIQUE = {t.nombre for t in TABIQUES if t.puertas}
for sala_ in SALAS_PUERTA_ABIERTA:
    for lado_ in "LR":
        if f"MD_Facade_{sala_}_{lado_}" in NOMBRES_TABIQUE:      # la suite no tiene fachadas
            TABIQUES_PUERTA_ABIERTA[f"MD_Facade_{sala_}_{lado_}"] = sala_
assert set(TABIQUES_PUERTA_ABIERTA) <= NOMBRES_TABIQUE
VISTA_PUERTA = 0.10
puertas_abiertas = []


def recorrido_fachada(t, p) -> float:
    """Recorrido en x de mundo hacia el extremo de la fachada con más tabique libre."""
    d = p.ancho - VISTA_PUERTA
    libre_pos, libre_neg = t.s1 - (p.centro + p.ancho / 2), (p.centro - p.ancho / 2) - t.s0
    assert max(libre_pos, libre_neg) >= d + 0.05, f"la hoja de {t.nombre} no cabe en el tabique"
    s_ = p.centro + (d if libre_pos >= libre_neg else -d)
    return X(s_) - X(p.centro)


n_puertas_sala = 0
for t in TABIQUES:
    cub = t.cubierta
    z0 = Z0[cub]
    mm = Malla(t.nombre)
    hojas = Malla(f"{t.nombre}_Doors")
    if t.tipo == "mamparo":
        segs = segmentos(cub)
        es_proa = any(abs(t.s0 - a) < 1e-6 for a, _ in segs)
        es_popa = any(abs(t.s0 - b) < 1e-6 for _, b in segs)
        xb_ = X(t.s0)
        if es_proa:
            x0, x1 = xb_ - T, xb_
        elif es_popa:
            x0, x1 = xb_, xb_ + T
        else:
            x0, x1 = xb_ - T / 2, xb_ + T / 2
        c0, _ = contorno_mamparo(t, x0)
        c1, _ = contorno_mamparo(t, x1)
        mm.prisma(c0, "x", x0, x1, "Partition", contorno_fin=c1)
        for p in t.puertas:
            d_ = (p.ancho - VISTA_PUERTA) if t.nombre in TABIQUES_PUERTA_ABIERTA else 0.0
            hoja_corredera(hojas, "x", 0.5 * (x0 + x1), p.centro, p.ancho, p.alto, z0, d_)
            n_puertas_sala += 1
            if d_:
                puertas_abiertas.append({"tabique": t.nombre, "sala": TABIQUES_PUERTA_ABIERTA[t.nombre],
                                         "tipo": "corredera", "centro_y_m": p.centro, "recorrido_m": round(d_, 3)})
    else:
        xa_, xb_ = X(t.s1) + T / 2, X(t.s0) - T / 2
        xs_ = np.r_[np.arange(xa_, xb_, 0.25), xb_]
        zt = min(techo(cub, x) for x in xs_)
        cont = [(xa_, z0)]
        for p in t.puertas:
            xc = X(p.centro)
            cont += [(xc - p.ancho / 2, z0), (xc - p.ancho / 2, z0 + p.alto), (xc + p.ancho / 2, z0 + p.alto),
                     (xc + p.ancho / 2, z0)]
        cont += [(xb_, z0), (xb_, zt), (xa_, zt)]
        mm.prisma(cont, "y", t.y0 - T / 2, t.y0 + T / 2, "Partition")
        for p in t.puertas:
            d_ = recorrido_fachada(t, p) if t.nombre in TABIQUES_PUERTA_ABIERTA else 0.0
            hoja_corredera(hojas, "y", t.y0, X(p.centro), p.ancho, p.alto, z0, d_)
            n_puertas_sala += 1
            if d_:
                puertas_abiertas.append({"tabique": t.nombre, "sala": TABIQUES_PUERTA_ABIERTA[t.nombre],
                                         "tipo": "corredera", "centro_s_doc_m": p.centro, "recorrido_x_m": round(d_, 3)})
    ESTRUCTURA.append(mm.objeto(CW[(cub, "tabique")]))
    o = hojas.objeto(CW[(cub, "puerta")])
    if o:
        ESTRUCTURA.append(o)
informe["puertas_interiores"] = n_puertas_sala
assert len(puertas_abiertas) == len(TABIQUES_PUERTA_ABIERTA), sorted(set(TABIQUES_PUERTA_ABIERTA) - {q["tabique"] for q in puertas_abiertas})
informe["puertas_abiertas_enclavadas_despegue_aterrizaje"] = {
    "criterio": "CS 25.813(e) y (f): puertas de salas con plazas ocupadas en despegue y aterrizaje, abiertas y "
                "enclavadas; hoja corredera alojada en el tabique, sin invadir el pasillo lateral",
    "puertas": puertas_abiertas}
log("Tabiques", len(TABIQUES), "| puertas interiores", n_puertas_sala)

# ===========================================================================
# Escaleras, trampillas y señales de salida
# ===========================================================================
# Escalera de caracol entre las cubiertas principal y superior
sc_, yc_, r_ = e.escalera_caracol()
xc_ = X(sc_)
n_contra = 15
pel = e.peldanos_caracol(Z_SUP - Z_SUELO, n_contra, -math.pi / 2)
mm = Malla("MD_Spiral_Stair")
r_col = 0.065
for pd in pel:
    zt = Z_SUELO + pd.z_top
    angs = np.linspace(pd.theta0, pd.theta1, 6)
    cont = [(xc_ + r_col * math.cos(a), yc_ + r_col * math.sin(a)) for a in angs[::-1]]
    cont += [(xc_ + (r_ - 0.01) * math.cos(a), yc_ + (r_ - 0.01) * math.sin(a)) for a in angs]
    mm.prisma(cont, "z", zt - 0.04, zt, "Stair_Tread")
circ = [(xc_ + r_col * math.cos(a), yc_ + r_col * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 17)[:-1]]
mm.prisma(circ, "z", Z_SUELO, Z_SUP + 0.95, "Metal")
# Pasamanos helicoidal y balaustres
h_c = (Z_SUP - Z_SUELO) / n_contra
paso_ang = 2 * math.pi / n_contra
angs = np.linspace(-math.pi / 2, -math.pi / 2 + 2 * math.pi - paso_ang, 60)
rr = r_ - 0.04
hel = [(xc_ + rr * math.cos(a), yc_ + rr * math.sin(a),
        Z_SUELO + h_c * (1 + (a + math.pi / 2) / paso_ang) + 0.90) for a in angs]
mm.tubo(hel, 0.02, "Handrail")
for pd in pel:
    a = 0.5 * (pd.theta0 + pd.theta1)
    zt = Z_SUELO + pd.z_top
    zh = Z_SUELO + h_c * (1 + (a + math.pi / 2) / paso_ang) + 0.90
    mm.tubo([(xc_ + rr * math.cos(a), yc_ + rr * math.sin(a), zt),
             (xc_ + rr * math.cos(a), yc_ + rr * math.sin(a), zh - 0.02)], 0.008, "Metal", 4)
ESTRUCTURA.append(mm.objeto(CW[(PRIN, "escalera")], limpiar=False))

# Barandilla del hueco en la cubierta superior (abierta en la salida: proa, mitad de estribor)
mm = Malla("UD_Stair_Balustrade")
a = r_ + 0.02
xa_, xb_, ya_, yb_ = xc_ - a, xc_ + a, yc_ - a, yc_ + a
# Salida radial desde la última huella (sector de popa-estribor): abierta la mitad de popa de estribor
tramos = [((xa_, ya_), (xa_, yb_)), ((xa_, yb_), (xb_, yb_)), ((xb_, yb_), (xb_, ya_)), ((xc_, ya_), (xb_, ya_))]
for (p0, p1) in tramos:
    for zr in (Z_SUP + 0.45, Z_SUP + 1.0):
        mm.tubo([(p0[0], p0[1], zr), (p1[0], p1[1], zr)], 0.018 if zr > Z_SUP + 0.5 else 0.010, "Handrail")
    for f in np.linspace(0, 1, 4):
        px, py = p0[0] + f * (p1[0] - p0[0]), p0[1] + f * (p1[1] - p0[1])
        mm.tubo([(px, py, Z_SUP + 0.001), (px, py, Z_SUP + 1.0)], 0.015, "Handrail")
ESTRUCTURA.append(mm.objeto(CW[(SUP, "escalera")], limpiar=False))


def escalera_recta(nombre, s_bot, s_top, y0, y1, z_bot, z_top, col):
    mm = Malla(nombre)
    n = int(math.ceil((z_top - z_bot) / 0.20))
    h = (z_top - z_bot) / n
    xb, xt = X(s_bot), X(s_top)
    g = (xt - xb) / n
    for k in range(n):
        xa, xc = xb + k * g, xb + (k + 1) * g
        mm.caja(xa, xc, y0, y1, z_bot, z_bot + (k + 1) * h, "Stair_Tread")
    for yy in (y0 + 0.04, y1 - 0.04):
        mm.tubo([(xb, yy, z_bot + 0.9), (xt, yy, z_top + 0.9)], 0.018, "Handrail")
        for xx, zz in ((xb, z_bot), (xt - 0.6 * g, z_top - 0.6 * h)):
            mm.tubo([(xx, yy, zz + 0.001), (xx, yy, zz + 0.9 + (0.0 if xx == xb else 0.6 * h))], 0.015, "Handrail")
    o = mm.objeto(col, limpiar=False)
    ESTRUCTURA.append(o)
    return o


for nom, (sb, st) in (("LD_Stair_Forward", e.escalera_inferior_proa(lim)), ("LD_Stair_Aft", e.escalera_inferior_popa())):
    escalera_recta(nom, sb, st, -e.ANCHO_ESCALERA_INF / 2 + 0.005, e.ANCHO_ESCALERA_INF / 2 - 0.005,
                   Z_INF, Z_SUELO - 0.06, CW[(INF, "escalera")])

# Trampillas enrasadas sobre las escaleras inferiores
for nom, s0, s1 in e.trampillas():
    mm = Malla(nom)
    mm.caja(X(s1) + 0.005, X(s0) - 0.005, -0.445, 0.445, Z_SUELO - 0.03, Z_SUELO, "Metal")
    ESTRUCTURA.append(mm.objeto(CW[(PRIN, "puerta")]))

# Escala de acceso al módulo de literas (escotilla en el techo del descanso)
mm = Malla("MD_Crew_Rest_Ladder")
xl0, xl1 = X(48.75), X(48.40)
zt = Z_TECHO_NOM + 0.045 + 0.90
for yy in (-0.22, 0.22):
    mm.tubo([(0.5 * (xl0 + xl1), yy, Z_SUELO + 0.001), (0.5 * (xl0 + xl1), yy, zt)], 0.02, "Metal")
for zz in np.arange(Z_SUELO + 0.30, Z_TECHO_NOM + 0.05, 0.28):
    mm.tubo([(0.5 * (xl0 + xl1), -0.22, zz), (0.5 * (xl0 + xl1), 0.22, zz)], 0.015, "Metal")
ESTRUCTURA.append(mm.objeto(CW[(PRIN, "escalera")], limpiar=False))

# Señales de salida sobre cada puerta de pasajeros
mm = Malla("MD_Exit_Signs")
for xd in X_PUERTAS:
    zt = techo(PRIN, xd)
    for lado in (1, -1):
        y = lado * (ancho_lin(PRIN, xd, zt) - 0.30)
        mm.caja(xd - 0.15, xd + 0.15, y - 0.02, y + 0.02, zt - 0.13, zt, "Exit_Sign")
ESTRUCTURA.append(mm.objeto(CW[(PRIN, "puerta")]))
log("Escaleras, trampillas y señales")

# ===========================================================================
# 3. Monumentos y mobiliario de diseño
# ===========================================================================
MUEBLES: list = []            # (objeto, cubierta, sala)
OCUPADO = defaultdict(list)   # (cubierta, sala) -> cajas en planta (x0, x1, y0, y1)


def caja_mundo(c: e.Caja, cub=None, z0=None, z1=None):
    """Caja del documento en mundo, recortada por el revestimiento."""
    cub = cub or c.cubierta
    x0, x1 = X(c.s1), X(c.s0)
    z0 = Z0[cub] if z0 is None else z0
    z1 = (min(techo(cub, x0), techo(cub, x1)) if c.alto is None else Z0[cub] + c.alto) if z1 is None else z1
    yl = ylim_caja(cub, x0, x1, z0, z1) - H
    return x0, x1, max(c.y0, -yl), min(c.y1, yl), z0, z1


def registrar(ob, cub, sala, x0, x1, y0, y1):
    if ob is None:
        return
    MUEBLES.append((ob, cub, sala))
    OCUPADO[(cub, sala)].append((x0, x1, y0, y1))


def modulo_en_caja(c: e.Caja, ux, uy, constructor, cotas, grupos, x_tras: float, **kw):
    """Construye un módulo en su sistema local, lo lleva a la caja y lo funde en un objeto registrado.

    ux: dirección del frente en planta; uy: dirección del eje y local; x_tras: distancia del
    plano trasero de la caja al origen local, medida hacia el frente.
    """
    x0, x1, y0, y1, z0, z1 = caja_mundo(c)
    ux, uy = np.asarray(ux, float), np.asarray(uy, float)
    fondo = (x1 - x0) if ux[0] else (y1 - y0)
    origen = np.array((0.5 * (x0 + x1), 0.5 * (y0 + y1))) - ux * (fondo / 2 - x_tras)
    return fundir(c.nombre, c.cubierta, c.sala, ux, uy, (*origen, z0 + cotas.espesor_suelo), constructor, cotas, grupos,
                  (x0, x1, y0, y1), **kw)


def fundir(nombre, cub, sala, ux, uy, origen, constructor, cotas, grupos, planta, **kw):
    """Construye un conjunto en su sistema local, lo lleva al mundo, lo funde en un objeto y lo registra."""
    M = np.eye(4)
    M[:2, 0], M[:2, 1], M[:3, 3] = ux, uy, origen
    cols = {k: bpy.data.collections.new(f"tmp_modulo_{k}") for k in grupos}
    for col_ in cols.values():
        bpy.context.scene.collection.children.link(col_)
    piezas = constructor(cotas, f"{nombre}_", cols, **kw)
    obs = [ob for lista in piezas.values() for ob in lista]
    aseo_blender.colocar(obs, M)
    ob = aseo_blender.unir(obs, nombre, col_sala(cub, sala))
    for col_ in cols.values():
        bpy.data.collections.remove(col_)
    registrar(ob, cub, sala, *planta)
    return ob


def cocina(c: e.Caja, frente: int):
    """Cocina detallada (cocina_blender) ajustada a la caja; frente: +1 proa, -1 popa."""
    x0, x1, y0, y1, z0, z1 = caja_mundo(c)
    cot = cocina_geometria.Cotas.para_caja(x1 - x0, y1 - y0, z1 - z0 - 0.004)
    ux = (float(frente), 0.0)
    modulo_en_caja(c, ux, (-ux[1], ux[0]), cocina_blender.construir, cot, cocina_blender.GRUPOS, 0.0,
                   envolvente=False)


DIRECCION = {"+x": (1.0, 0.0), "-x": (-1.0, 0.0), "+y": (0.0, 1.0), "-y": (0.0, -1.0)}


def aseo(c: e.Caja, frente: str, inodoro: str):
    """Aseo detallado (aseo_blender) ajustado a la caja: puerta en la cara frente, inodoro contra la cara inodoro."""
    x0, x1, y0, y1, z0, z1 = caja_mundo(c)
    ux, uy = np.array(DIRECCION[frente]), -np.array(DIRECCION[inodoro])
    assert abs(float(ux @ uy)) < 1e-9, (frente, inodoro)
    fondo, ancho = (x1 - x0, y1 - y0) if ux[0] else (y1 - y0, x1 - x0)
    cot = aseo_geometria.Cotas.para_caja(fondo, ancho, z1 - z0 - 0.004)
    modulo_en_caja(c, ux, uy, aseo_blender.construir, cot, ("envolvente", "cierre", "inodoro", "lavabo"),
                   cot.espesor, techo=False)


CJ = {c.nombre: c for c in CAJAS}
cocina(CJ["MD_Galley_Forward"], -1)
cocina(CJ["MD_Galley_Central"], +1)
cocina(CJ["MD_Galley_Aft"], +1)
aseo(CJ["MD_Lavatory_Central_L"], "+x", "+y")   # inodoro contra la fachada del pasillo
aseo(CJ["MD_Lavatory_Central_R"], "+x", "-y")
aseo(CJ["MD_Lavatory_Suite"], "-y", "-x")
# La escalera y las reservas de paso cuentan como ocupadas para el mobiliario
for c in CAJAS:
    if c.tipo in ("escalera", "trampilla") and c.cubierta is PRIN:
        OCUPADO[(PRIN, c.sala)].append((X(c.s1) - 0.3, X(c.s0) + 0.3, c.y0 - 0.1, c.y1 + 0.1))
for c in e.reservas_de_paso(lim):
    for z in dist.zonas_de(PRIN):
        if z.x0 < 0.5 * (c.s0 + c.s1) < z.x1 or (z.x0 < c.s1 and c.s0 < z.x1):
            OCUPADO[(PRIN, z.nombre)].append((X(c.s1), X(c.s0), c.y0, c.y1))
log("Monumentos")

# ---------------------------------------------------------------------------
# Mobiliario del VC-25A: append, expansión de instancias y agrupación
# ---------------------------------------------------------------------------
with bpy.data.libraries.load(str(ASSETS), link=False) as (src, dst):
    dst.objects = list(src.objects)
    dst.materials = list(src.materials)
app_objs = [o for o in dst.objects if o]
app_mats = [mt for mt in dst.materials if mt]
col_fuente = bpy.data.collections.new("AF1_Fuente_VC25A")
sc.collection.children.link(col_fuente)
for o in app_objs:
    if not o.users_collection:
        col_fuente.objects.link(o)
informe["append"] = {"objetos": len(app_objs), "materiales": len(app_mats)}
tabla = m.bloques()
YC, ZS = m.ASSET_Y_CENTRO, m.ASSET_Z_SUELO


def coords(me) -> np.ndarray:
    a = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def transformar(P: np.ndarray, M: Matrix) -> np.ndarray:
    A = np.array(M)
    return P @ A[:3, :3].T + A[:3, 3]


def mundo(o) -> Matrix:
    """Matriz de mundo a partir de matrix_basis (matrix_world no se guarda en el archivo)."""
    if o.parent is None:
        return o.matrix_basis.copy()
    return mundo(o.parent) @ o.matrix_parent_inverse @ o.matrix_basis


def es_instanciador(o) -> bool:
    return o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None


definiciones = set()
pila = [o.instance_collection for o in app_objs if es_instanciador(o)]
while pila:
    c = pila.pop()
    if c in definiciones:
        continue
    definiciones.add(c)
    pila.extend(c.children)
nivel_sup = [o for o in app_objs if es_instanciador(o) and not any(c in definiciones for c in o.users_collection)]
instancias = []


def expandir(emp, M_padre, prof=0):
    col = emp.instance_collection
    M_e = M_padre @ mundo(emp) @ Matrix.Translation(-Vector(col.instance_offset))
    for o in col.all_objects:
        if es_instanciador(o) and prof < 8:
            expandir(o, M_e, prof + 1)
            continue
        if o.type != "MESH" or not len(o.data.polygons):
            continue
        Mi = M_e @ mundo(o)
        P = transformar(coords(o.data), Mi)
        lo, hi = P.min(0), P.max(0)
        instancias.append({"def": nombre_def(col.name), "obj": o, "M": Mi, "P": P, "lo": lo, "hi": hi,
                           "c": 0.5 * (lo + hi)})


for o in nivel_sup:
    expandir(o, Matrix.Identity(4))

R_LOC = np.diag([-1.0, -1.0, 1.0])     # giro de 180° en z: proa de los assets -> proa de la base
DESCARTE_DEF = ("ROOT_MODEL", "Air Force One window set", "Group#63", "Group#192", "Group#60", "Group#62",
                "Group#14", "Group#11", "Group#12", "Group#88", "Group#89", "Group#78", "Group#191",
                "Air Force Door", "Doorknob round", "F6004CAB")
ASIENTO_DEF = {"Group#36", "Group#37", "Group#40", "Group#41"}
descartes = defaultdict(int)
validas = []
for it in instancias:
    d = (it["hi"] - it["lo"]) * S
    zlo = (it["lo"][2] - ZS) * S
    if it["def"].startswith(DESCARTE_DEF):
        descartes["estructura del VC-25A (sustituida)"] += 1
    elif abs(it["c"][1] - YC) > 3.7 or not (4.9 < it["c"][2] < 8.3):
        descartes["fuera de la cabina en el asset"] += 1
    elif min(d[0], d[1]) < 0.06 and d[2] > 0.8:
        descartes["paneles y puertas delgados"] += 1
    elif zlo > 1.8:
        descartes["elementos de techo"] += 1
    elif max(d[0], d[1]) > 3.0 and d[2] > 1.2:
        descartes["divisiones altas"] += 1
    else:
        validas.append(it)

# Plantilla de asiento: piezas del asiento de prensa más adelantado
ref = min((it for it in validas if it["def"] == "Group#36"), key=lambda t: t["c"][0])
partes_asiento = [it for it in instancias if it["def"] in ASIENTO_DEF
                  and np.linalg.norm(it["c"][:2] - ref["c"][:2]) < 0.45]


def malla_combinada(nombre: str, partes, origen: np.ndarray, giro: float = 0.0, desp=(0.0, 0.0, 0.0)):
    """Une piezas del asset (a escala, giradas a la base) en una malla con origen dado."""
    V, F, MI, UV = [], [], [], []
    mats: list = []
    off = 0
    Rz = np.array(Matrix.Rotation(giro, 3, "Z"))
    for it in partes:
        me = it["obj"].data
        Q = ((it["P"] - origen) * S) @ R_LOC.T @ Rz.T + np.asarray(desp)
        flip = np.linalg.det(np.array(it["M"].to_3x3())) < 0
        lt = np.empty(len(me.polygons), int)
        ls = np.empty(len(me.polygons), int)
        mi = np.empty(len(me.polygons), int)
        me.polygons.foreach_get("loop_total", lt)
        me.polygons.foreach_get("loop_start", ls)
        me.polygons.foreach_get("material_index", mi)
        lv = np.empty(len(me.loops), int)
        me.loops.foreach_get("vertex_index", lv)
        uv = np.zeros(len(me.loops) * 2)
        if me.uv_layers.active:
            me.uv_layers.active.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
        mapa = []
        for mt in me.materials:
            if mt not in mats:
                mats.append(mt)
            mapa.append(mats.index(mt))
        for k in range(len(lt)):
            idx = np.arange(ls[k], ls[k] + lt[k])
            if flip:
                idx = idx[::-1]
            F.append((lv[idx] + off).tolist())
            UV.extend(uv[idx].tolist())
            MI.append(mapa[mi[k]] if mapa else 0)
        V.append(Q)
        off += len(Q)
    me_n = bpy.data.meshes.new(nombre)
    me_n.from_pydata(np.vstack(V).tolist(), [], F)
    for mt in mats:
        me_n.materials.append(mt)
    me_n.polygons.foreach_set("material_index", MI)
    uvl = me_n.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", np.asarray(UV).ravel())
    me_n.validate()
    me_n.update()
    return me_n


_c_as = np.array([0.5 * (min(it["lo"][0] for it in partes_asiento) + max(it["hi"][0] for it in partes_asiento)),
                  0.5 * (min(it["lo"][1] for it in partes_asiento) + max(it["hi"][1] for it in partes_asiento)),
                  ZS])
ASIENTO_MALLA = malla_combinada("Seat_Template", partes_asiento, _c_as)
_pa = coords(ASIENTO_MALLA)
ASIENTO_LARGO, ASIENTO_ANCHO = float(np.ptp(_pa[:, 0])), float(np.ptp(_pa[:, 1]))
ASIENTO_ALTO = float(_pa[:, 2].max())
informe["plantilla_asiento_m"] = [round(ASIENTO_LARGO, 3), round(ASIENTO_ANCHO, 3), round(ASIENTO_ALTO, 3)]
log("Plantilla de asiento", informe["plantilla_asiento_m"], len(partes_asiento), "piezas")


# Suite, despacho, sala de conferencias y puestos de comunicaciones: modelos externos de licencia libre
# (04_Modelo_CAD/modelos/interior/modelos_externos/LICENCIAS.md) y piezas de diseño propio donde no hay modelo adecuado.
# Clave: (ruta relativa, giro que lleva el frente del modelo a +x)
MODELOS = {
    "butaca_clasica": ("ArmChair_01/ArmChair_01.gltf", math.pi / 2),
    "sillon_presidencial": ("mid_century_lounge_chair/mid_century_lounge_chair.gltf", math.pi / 2),
    "sofa_clasico": ("Sofa_01/Sofa_01.gltf", math.pi / 2),
    "sofa_capitone": ("sofa_02/sofa_02.gltf", math.pi / 2),
    "escritorio": ("metal_office_desk/metal_office_desk.gltf", math.pi / 2),
    "mesa_baja": ("modern_coffee_table_01/modern_coffee_table_01.gltf", 0.0),
    "mesilla": ("ojv_mesilla_clasica/ojv_mesilla_clasica.glb", math.pi / 2, ("z", 0.66), None),
    # Puesto de trabajo: mesa ajustada al hueco de la consola, monitor de 23" y teclado con ratón
    "mesa_trabajo": ("ojv_mesa_ascend/ojv_mesa_ascend.glb", 0.0, ("xyz", 1.40, 0.62, 0.74), None),
    "monitor": ("ojv_monitor_dell/ojv_monitor_dell.glb", math.pi, ("escala", 0.0254), None),
    "teclado": ("ojv_teclado_raton/ojv_teclado_raton.glb", math.pi / 2, ("xy", 0.62), None, 0.08),
    # Piezas que se ajustan a su hueco en cada instancia (ajustar_a)
    "mesa_reuniones": ("ojv_mesa_reuniones/ojv_mesa_reuniones.glb", 0.0, None, None),
    "velador": ("ojv_mesa_velador/ojv_mesa_velador.glb", 0.0, None, None),
    "television": ("ojv_television/ojv_television.glb", math.pi / 2, ("xy", 1.60), None),
    "armario_ropero": ("ojv_armario_ropero/ojv_armario_ropero.glb", math.pi / 2, None, None),
    "armario_metalico": ("ojv_armario_metalico/ojv_armario_metalico.glb", math.pi / 2, None, "!Icosphere"),
    "colchon": ("ojv_colchon/ojv_colchon.glb", 0.0, None, None),
    # Cama tapizada reducida a 2.05 m de largo (colchón de 1.50 m): el modelo original es king
    "cama": ("ojv_cama_chelsea/ojv_cama_chelsea.glb", -math.pi / 2, ("xy", 2.05), None),  # giro 0: cabecero a proa
    "puf": ("Ottoman_01/Ottoman_01.gltf", 0.0),
    "silla_oficina": ("oga_office_chair/Office_Chair/Office_Chair.fbx", -math.pi / 2),
    "armario_cajones": ("drawer_cabinet/drawer_cabinet.gltf", math.pi / 2),
    # Objaverse (Sketchfab, CC-BY 4.0): unidades de origen dispares, se ajustan a una cota real
    "asiento_business": ("ojv_asiento_business/ojv_asiento_business.glb", math.pi / 2, ("z", 1.12), None),
    "asiento_piloto": ("ojv_asiento_piloto_v2/modelo.glb", math.pi / 2, ("z", 1.25), None, 0.15),
    # Panel, visera, pedestal y pantallas de una cabina A350, recortados por preparar_cabina_a350.py
    "cabina_mandos": ("ojv_cabina_a350/ojv_cabina_a350_recorte.glb", math.pi),
    "litera": ("ojv_litera/ojv_litera.glb", 0.0, None, None),
    "bastidor": ("ojv_bastidor/ojv_bastidor.glb", 0.0, ("z", 1.50), None),
    "camilla": ("ojv_camilla/ojv_camilla.glb", 0.0, ("xy", 2.0), "!Lencol"),   # sin la sábana drapeada
    "mesa_quirofano": ("ojv_mesa_exploracion/ojv_mesa_exploracion.glb", 0.0, ("xy", 1.95), None),
    "monitor_medico": ("ojv_monitor_medico/ojv_monitor_medico.glb", 0.0, ("z", 1.30), None),
    "bombona_oxigeno": ("ojv_bombona_oxigeno/ojv_bombona_oxigeno.glb", 0.0, ("z", 0.90), None),
    # Decoración (Sketchfab, CC BY 4.0): figuras de mesa y peluche; frente a −y en origen
    "deco_made_in_heaven": ("mmd_deco_made_in_heaven/modelo.pmx", math.pi / 2, ("z", 0.28), None),
    "deco_pucci": ("ojv_deco_pucci_p6/modelo.glb", math.pi / 2, ("z", 0.22), "!Icosphere"),
    "deco_gyro": ("ojv_deco_gyro/modelo.glb", math.pi / 2, ("z", 0.22), "!Icosphere"),
    "deco_dio": ("ojv_deco_dio/modelo.glb", math.pi / 2, ("z", 0.22), "!Icosphere"),
    "deco_jonathan": ("ojv_deco_jonathan/modelo.glb", math.pi / 2, ("z", 0.23), "!Icosphere"),
    "deco_abbacchio": ("ojv_deco_abbacchio/modelo.glb", math.pi / 2, ("z", 0.22), "!Icosphere"),
    "deco_echoes_act3": ("ojv_deco_echoes_act3/modelo.glb", math.pi / 2, ("z", 0.15), "!Icosphere"),
    "deco_iggy": ("ojv_deco_iggy/modelo.glb", math.pi / 2, ("z", 0.12), None, 0.1),
    # Figura exterior gigante, sentada (pose de la animación del modelo): 10 m de la cabeza a los pies,
    # unas siete veces el tamaño real
    "deco_trump_sentado": ("ojv_deco_trump_sentado/modelo.glb", math.pi / 2, ("z", 10.0), "!Icosphere"),
    "deco_jolyne": ("ojv_deco_jolyne/modelo.glb", math.pi / 2, ("z", 0.22), "!Icosphere"),
    "deco_fumo_jotaro": ("ojv_deco_fumo_jotaro/modelo.glb", math.pi / 2, ("z", 0.30), None),
}
PLANTILLAS: dict = {}
informe["modelos_externos"] = {}


# Ropa de cama de la suite: el modelo de la cama trae almohadas, edredón y sábana sin textura.
# Se sustituyen por tejidos CC0 de ambientCG con proyección en caja (aseo_blender.material).
aseo_blender.TABLA_MAT.update({
    "AF1_Bed_Sheet": ((0.95, 0.95, 0.93), 0.0, 0.80, "Fabric060", 1.5, 0.30, False),
    "AF1_Bed_Pillow": ((0.93, 0.90, 0.83), 0.0, 0.85, "Fabric036", 3.0, 0.40, False),
    "AF1_Bed_Duvet": ((0.11, 0.16, 0.33), 0.0, 0.80, "Fabric048", 0.9, 0.80, False),
})
MATERIALES_MODELO = {"Chelsea_P_180_006": "AF1_Bed_Pillow", "Chelsea_P_180_007": "AF1_Bed_Duvet",
                     "Chelsea_P_180_008": "AF1_Bed_Sheet"}


# Figuras con esqueleto en pose en T: se bajan los brazos antes de evaluar la malla deformada
BRAZOS_ABAJO: set[str] = set()
# Figuras en pose en T o en A (con esqueleto o sin él): pose de la serie aplicada por segmentos de malla
# (hombro, codo, cuello y cintura; pose_figuras.POSES)
POSE_FIGURA = {"deco_dio": "mano_en_la_cara", "deco_jonathan": "senala", "deco_abbacchio": "brazos_cruzados",
               "deco_pucci": "brazo_en_alto", "deco_gyro": "sombrero"}


# Figuras con esqueleto de Mixamo: pose por huesos (pose_figuras.SENTADO_BORDE)
POSE_ESQUELETO: dict = {}


def posar_mixamo(armaduras, pose) -> dict:
    """Quita la animación, deja el esqueleto en reposo y orienta cada hueso de la pose en el mundo.
    Devuelve el frente horizontal estimado de la figura (de los talones a las puntas de los pies)."""
    import re as re_
    patron = re_.compile(r"(?:mixamorig:)?(Left|Right)(UpLeg|Leg|Foot|Arm|ForeArm|Hand)(?:_\d+)?$")
    info = {"huesos": []}
    for arm in armaduras:
        if arm.animation_data:
            arm.animation_data.action = None
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix()
        bpy.context.view_layer.update()
        M = arm.matrix_world
        Mr = np.array(M.to_3x3().normalized())
        huesos = {}
        for pb in arm.pose.bones:
            m_ = patron.search(pb.name)
            if m_:
                huesos[(m_.group(1), m_.group(2))] = pb
        if ("Left", "Foot") not in huesos or ("Left", "UpLeg") not in huesos:
            continue
        pie = lambda l_: np.array(M @ huesos[(l_, "Foot")].tail) - np.array(M @ huesos[(l_, "Foot")].head)  # noqa: E731
        delante = pie("Left") + pie("Right")
        delante[2] = 0.0
        delante /= np.linalg.norm(delante)
        izq = np.array(M @ huesos[("Left", "UpLeg")].head) - np.array(M @ huesos[("Right", "UpLeg")].head)
        izq[2] = 0.0
        izq /= np.linalg.norm(izq)
        info["delante"] = delante
        for parte, v in pose:
            for lado, fuera in (("Left", izq), ("Right", -izq)):
                pb = huesos.get((lado, parte))
                if pb is None:
                    continue
                d_actual = Mr @ np.array(pb.tail - pb.head)
                R_w = pf.rotacion_entre(d_actual, pf.direccion_mundo(v, fuera, delante))
                R_a = Matrix((Mr.T @ R_w @ Mr).tolist()).to_4x4()
                h = Matrix.Translation(pb.head)
                pb.matrix = h @ R_a @ h.inverted() @ pb.matrix
                bpy.context.view_layer.update()
                info["huesos"].append(pb.name)
    return info


def importar_pmx(f: Path) -> list:
    """Objeto de malla de un PMX (MMD), con la pose pose.vpd si la hay; se omiten los materiales con
    opacidad nula, que en estos modelos son variantes ocultas (ojos, riendas y plumas alternativos)."""
    mod = pmx_lector.leer_pmx(f)
    if (f.parent / "pose.vpd").exists():                       # pose que acompaña al modelo
        mod.vertices = pmx_lector.posar(mod, pmx_lector.leer_vpd(f.parent / "pose.vpd"))
    visibles = [i for i, mt in enumerate(mod.materiales) if mt.difuso[3] > 0.0]
    i_mat = mod.caras_de_material()
    sel = np.isin(i_mat, visibles)
    me = bpy.data.meshes.new(f"PMX_{f.parent.name}")
    me.from_pydata(mod.vertices.tolist(), [], mod.caras[sel].tolist())
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", mod.uv[mod.caras[sel].ravel()].ravel())
    remap = {i: k for k, i in enumerate(visibles)}
    me.polygons.foreach_set("material_index", [remap[i] for i in i_mat[sel]])
    for i in visibles:
        mt_pmx = mod.materiales[i]
        mt = bpy.data.materials.new(f"PMX_{mt_pmx.nombre}")
        mt.use_nodes = True
        bsdf = mt.node_tree.nodes.get("Principled BSDF")
        if mt_pmx.textura is not None and mt_pmx.textura.exists():
            tx = mt.node_tree.nodes.new("ShaderNodeTexImage")
            tx.image = bpy.data.images.load(str(mt_pmx.textura), check_existing=True)
            tx.image.pack()
            mt.node_tree.links.new(tx.outputs["Color"], bsdf.inputs["Base Color"])
        me.materials.append(mt)
    me.validate()
    ob = bpy.data.objects.new(me.name, me)
    bpy.context.scene.collection.objects.link(ob)
    return [ob]


def bajar_brazos(armaduras) -> list[str]:
    """Gira la raíz de cada cadena «upper_arm.L/R» para dejar el brazo caído junto al cuerpo."""
    girados = []
    for arm in armaduras:
        M3 = np.array(arm.matrix_world.to_3x3().normalized())
        for lado in ("L", "R"):
            cand = [b for b in arm.data.bones if f"upper_arm.{lado}" in b.name]
            raices = [b for b in cand if not any(p_ in cand for p_ in b.parent_recursive)]
            for b in raices:
                pb = arm.pose.bones[b.name]
                d_mundo = M3 @ np.array(pb.tail - pb.head)
                R_mundo = pf.rotacion_entre(d_mundo, pf.direccion_brazo(d_mundo))
                R_arm = Matrix((M3.T @ R_mundo @ M3).tolist()).to_4x4()
                h = Matrix.Translation(pb.head)
                pb.matrix = h @ R_arm @ h.inverted() @ pb.matrix
                bpy.context.view_layer.update()
                girados.append(b.name)
    return girados


def plantilla(clave: str):
    """Malla única del modelo, con transformaciones aplicadas, frente a +x, centrada en planta y apoyada en z = 0."""
    if clave in PLANTILLAS:
        return PLANTILLAS[clave]
    ruta, frente, ajuste, filtro, decimar = (*MODELOS[clave], None, None, None)[:5]
    f = EXTERNOS / ruta
    antes = set(bpy.data.objects)
    if f.suffix == ".fbx":
        imgs0 = set(bpy.data.images)
        bpy.ops.import_scene.fbx(filepath=str(f))
        # El FBX referencia texturas .tif que no se distribuyen: se enlazan los PNG del paquete
        for im in set(bpy.data.images) - imgs0:
            if not Path(bpy.path.abspath(im.filepath)).exists():
                for sufijo, nombre_png in (("Color", "Base_Color"), ("Normal", "Normal"), ("Rough", "Roughness"),
                                           ("Metal", "Metallic")):
                    png = f.parent / f"{f.stem}_{nombre_png}.png"
                    if sufijo.lower() in im.name.lower() and png.exists():
                        im.filepath = str(png)
                        im.reload()
                        break
                else:
                    png = f.parent / f"{f.stem}_Base_Color.png"
                    im.filepath = str(png)
                    im.reload()
    elif f.suffix == ".pmx":
        importar_pmx(f)
    else:
        bpy.ops.import_scene.gltf(filepath=str(f))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    bpy.context.view_layer.update()
    if clave in BRAZOS_ABAJO:
        informe.setdefault("poses_figuras", {})[clave] = bajar_brazos([o for o in nuevos if o.type == "ARMATURE"])
    giro_frente = None
    if clave in POSE_ESQUELETO:
        info_ = posar_mixamo([o for o in nuevos if o.type == "ARMATURE"], POSE_ESQUELETO[clave])
        if "delante" in info_:                  # frente medido → se lleva a −y, convenio del resto de modelos
            giro_frente = math.atan2(-1.0, 0.0) - math.atan2(info_["delante"][1], info_["delante"][0])
        informe.setdefault("poses_figuras", {})[clave] = {"pose": "sentado en un borde (por huesos)",
                                                         "huesos": len(info_["huesos"])}
    dg_ = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    # filtro: subcadena del nombre de los objetos que se conservan ("!texto": los que se descartan)
    usar = [o for o in nuevos if o.type == "MESH" and (filtro is None or (
        filtro[1:] not in o.name if filtro.startswith("!") else filtro in o.name))]
    mats: list = []
    for o in usar:
        if any(md_.type == "ARMATURE" for md_ in o.modifiers):   # malla deformada por el esqueleto (pose)
            ev_ = o.evaluated_get(dg_)
            tmp = bpy.data.meshes.new_from_object(ev_, preserve_all_data_layers=True, depsgraph=dg_)
            tmp.transform(ev_.matrix_world)
        else:
            tmp = o.data.copy()
            tmp.transform(o.matrix_world)
        if o.matrix_world.determinant() < 0:
            tmp.flip_normals()
        for i_, mt in enumerate(tmp.materials):
            sust = MATERIALES_MODELO.get(mt.name.split(".")[0]) if mt else None
            if sust:
                tmp.materials[i_] = aseo_blender.material(sust)
        mapa = []
        for mt in tmp.materials:
            if mt not in mats:
                mats.append(mt)
            mapa.append(mats.index(mt))
        for pg in tmp.polygons:
            pg.material_index = mapa[pg.material_index] if mapa else 0
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    for o in nuevos:
        me_ = o.data if o.type == "MESH" else None
        bpy.data.objects.remove(o, do_unlink=True)
        if me_ is not None and me_.users == 0:
            bpy.data.meshes.remove(me_)
    if clave in POSE_FIGURA:                    # pose en T o en A → pose de la serie (frente −y, brazos según x)
        bm.verts.ensure_lookup_table()
        P0 = np.array([v.co[:] for v in bm.verts])
        P1 = pf.posar_malla(P0, pf.POSES[POSE_FIGURA[clave]])
        for v, q in zip(bm.verts, P1):
            v.co = q
        informe.setdefault("poses_figuras", {})[clave] = {
            "pose": POSE_FIGURA[clave], "metodo": "giro de malla por segmentos (hombro, codo, cuello, cintura)",
            "brazo_inicial_bajo_horizontal_deg": round(math.degrees(pf.hombros(P0)[2]), 1)}
    if giro_frente is not None:
        frente = frente + giro_frente
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector(), matrix=Matrix.Rotation(frente, 3, "Z"))
    P = np.array([v.co[:] for v in bm.verts])
    c = 0.5 * (P.min(0) + P.max(0))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((-c[0], -c[1], -P[:, 2].min())))
    if ajuste is not None:
        d_ = np.ptp(P, axis=0)
        if ajuste[0] == "xyz":                  # cotas finales (x, y, z): escala no uniforme
            k3 = Vector(tuple(t_ / max(d_i, 1e-9) for t_, d_i in zip(ajuste[1:], d_)))
        else:
            k_ = {"escala": lambda v: v, "z": lambda v: v / d_[2], "xy": lambda v: v / max(d_[0], d_[1])}[ajuste[0]](ajuste[1])
            k3 = Vector((k_, k_, k_))
        bmesh.ops.scale(bm, vec=k3, verts=bm.verts)
    me = bpy.data.meshes.new(f"TPL_{clave}")
    bm.to_mesh(me)
    bm.free()
    for mt in mats:
        me.materials.append(mt)
    me.update()
    if decimar:                                 # simplificación de modelos muy densos (colapso de aristas)
        tmp_o = bpy.data.objects.new("tmp_decimar", me)
        bpy.context.scene.collection.objects.link(tmp_o)
        md = tmp_o.modifiers.new("dec", "DECIMATE")
        md.ratio = decimar
        md.delimit = {"UV"}                     # sin romper las costuras UV (texturas de escaneo)
        dg = bpy.context.evaluated_depsgraph_get()
        me_d = bpy.data.meshes.new_from_object(tmp_o.evaluated_get(dg))
        bpy.data.objects.remove(tmp_o, do_unlink=True)
        bpy.data.meshes.remove(me)
        me = me_d
        me.name = f"TPL_{clave}"
        bm_l = bmesh.new()                      # vértices sueltos que deja el colapso de aristas
        bm_l.from_mesh(me)
        bmesh.ops.delete(bm_l, geom=[v for v in bm_l.verts if not v.link_faces], context="VERTS")
        bm_l.to_mesh(me)
        bm_l.free()
    dims = np.ptp(coords(me), axis=0)
    PLANTILLAS[clave] = me
    informe["modelos_externos"][clave] = {"fichero": ruta, "dimensiones_m": [round(float(d_), 3) for d_ in dims],
                                          "caras": len(me.polygons)}
    return me


def dim_modelo(clave: str, giro: float = 0.0) -> tuple[float, float, float]:
    """Dimensiones (x, y, z) en planta del modelo girado (giros múltiplos de 90°)."""
    dx, dy, dz = np.ptp(coords(plantilla(clave)), axis=0)
    return (dy, dx, dz) if abs(math.sin(giro)) > 0.5 else (dx, dy, dz)


def modelo(clave, nombre, cub, sala, x, y, giro=0.0, z=None, ajustar_a=None):
    """Instancia (malla propia, transformaciones aplicadas) del modelo externo; giro 0: frente a proa.

    ajustar_a: cotas (x, y, z) de la plantilla antes del giro, para encajar la pieza en su hueco.
    """
    me = plantilla(clave).copy()
    me.name = nombre
    if ajustar_a is not None:
        d0 = np.ptp(coords(me), axis=0)
        me.transform(Matrix.Diagonal(Vector((*(a_ / d_ for a_, d_ in zip(ajustar_a, d0)), 1.0))))
    me.transform(Matrix.Rotation(giro, 4, "Z"))
    ob = bpy.data.objects.new(nombre, me)
    ob.location = (x, y, Z0[cub] if z is None else z)
    col_sala(cub, sala).objects.link(ob)
    P = coords(me) + np.array(ob.location)
    registrar(ob, cub, sala, P[:, 0].min(), P[:, 0].max(), P[:, 1].min(), P[:, 1].max())
    return ob


# Asiento de pasajero: modelo business (CC-BY 4.0) en lugar de la pieza del VC-25A
bpy.data.meshes.remove(ASIENTO_MALLA)
ASIENTO_MALLA = plantilla("asiento_business").copy()
_pa = coords(ASIENTO_MALLA)
ASIENTO_LARGO, ASIENTO_ANCHO = float(np.ptp(_pa[:, 0])), float(np.ptp(_pa[:, 1]))
ASIENTO_ALTO = float(_pa[:, 2].max())
informe["plantilla_asiento_m"] = [round(ASIENTO_LARGO, 3), round(ASIENTO_ANCHO, 3), round(ASIENTO_ALTO, 3)]
log("Asiento de pasajero (modelo business)", informe["plantilla_asiento_m"])




def asiento(nombre, cub, sala, x, y, giro, z=None):
    """Asiento de la plantilla del VC-25A (giro 0: mirando a proa)."""
    me = ASIENTO_MALLA.copy()
    me.name = nombre
    me.transform(Matrix.Rotation(giro, 4, "Z"))
    ob = bpy.data.objects.new(nombre, me)
    ob.location = (x, y, Z0[cub] if z is None else z)
    col_sala(cub, sala).objects.link(ob)
    P = coords(me) + np.array(ob.location)
    registrar(ob, cub, sala, P[:, 0].min(), P[:, 0].max(), P[:, 1].min(), P[:, 1].max())
    return ob


# Agrupación por contacto (unión de cajas que se tocan o se solapan)
n = len(validas)
lo = np.array([it["lo"] for it in validas]) - 0.005 / S
hi = np.array([it["hi"] for it in validas]) + 0.005 / S
padre = list(range(n))


def raiz(i):
    while padre[i] != i:
        padre[i] = padre[padre[i]]
        i = padre[i]
    return i


for i in range(n):
    toca = np.where(np.all(lo[i] <= hi, axis=1) & np.all(hi[i] >= lo, axis=1))[0]
    for j in toca[toca > i]:
        a, b = raiz(i), raiz(int(j))
        if a != b:
            padre[b] = a
grupos = defaultdict(list)
for i in range(n):
    grupos[raiz(i)].append(validas[i])
log("Mobiliario VC-25A:", len(validas), "piezas en", len(grupos), "grupos")


def zona_principal(s_doc: float):
    return next((z for z in dist.zonas_de(PRIN) if z.x0 <= s_doc < z.x1), None)


def recinto(z: dist.Zona) -> tuple[float, float, float]:
    """(x_popa, x_proa, y_max) libres de una sala de la cubierta principal."""
    def borde(s):
        hay = any(t.cubierta is PRIN and t.tipo == "mamparo" and abs(t.s0 - s) < 1e-6 for t in TABIQUES)
        return T / 2 + H if hay else H
    xa, xb = X(z.x1) + borde(z.x1), X(z.x0) - borde(z.x0)
    if z.nombre in e.SALAS_CERRADAS:
        ymax = e.Y_INT_SALAS - H
    elif e.doble_pasillo(z.x0) and e.doble_pasillo(z.x1):
        ymax = e.R_SALAS - H
    else:
        ymax = 99.0
    return xa, xb, ymax


colocados, retirados = 0, defaultdict(int)
orden = sorted(grupos.values(), key=lambda g: -np.prod([np.ptp(np.r_[[it["lo"][k] for it in g], [it["hi"][k] for it in g]])
                                                       for k in (0, 1)]))
for g in orden:
    glo = np.min([it["lo"] for it in g], 0)
    ghi = np.max([it["hi"] for it in g], 0)
    c = 0.5 * (glo + ghi)
    dims = (ghi - glo) * S
    if dims.max() < 0.10:
        retirados["piezas sueltas menores de 10 cm"] += 1
        continue
    b = m.bloque_de(float(c[0]), tabla)
    if b is None:
        retirados["fuera de los bloques"] += 1
        continue
    s_base = float(b.estacion(c[0]))
    z = zona_principal(float(m.base_a_doc(s_base)))
    if z is None or z.nombre not in e.SALAS_CON_MOBILIARIO_VC25A:
        retirados[f"zona rehecha: {z.nombre if z else 'fuera'}"] += 1
        continue
    xw = float(m.x_mundo(s_base))
    yw = -(c[1] - YC) * S
    w = float(m.peso_doble_pasillo(s_base))
    yw += w * (float(m.mapa_doble_pasillo(yw, e.R_SALAS)) - yw)
    zlo_w = Z_SUELO + (glo[2] - ZS) * S
    zhi_w = Z_SUELO + (ghi[2] - ZS) * S
    lo2 = np.array([xw - dims[0] / 2, yw - dims[1] / 2])
    hi2 = np.array([xw + dims[0] / 2, yw + dims[1] / 2])
    xa, xb, ymax = recinto(z)
    if zhi_w > min(techo(PRIN, xa), techo(PRIN, xb)) - H:
        retirados["más alto que el techo"] += 1
        continue
    ymax = min(ymax, ylim_caja(PRIN, max(lo2[0] - 1.2, xa), min(hi2[0] + 1.2, xb), zlo_w, zhi_w) - H)
    obst = np.array(OCUPADO[(PRIN, z.nombre)]) if OCUPADO[(PRIN, z.nombre)] else np.zeros((0, 4))
    if len(obst):
        obst = obst + np.array([-H, H, -H, H])
    d = e.encajar(lo2, hi2, np.array([xa, -ymax]), np.array([xb, ymax]), obst)
    if d is None:
        retirados[f"sin hueco en {z.nombre}"] += 1
        continue
    nombre = f"MD_{z.nombre.split()[0]}_{g[0]['def'].replace('#', '')}_{colocados:03d}"
    me = malla_combinada(nombre, g, np.array([c[0], c[1], ZS]))
    ob = bpy.data.objects.new(nombre, me)
    ob.location = (xw + d[0], yw + d[1], Z_SUELO + max(0.0, float(ZS - glo[2]) * S))
    col_sala(PRIN, z.nombre).objects.link(ob)
    registrar(ob, PRIN, z.nombre, lo2[0] + d[0], hi2[0] + d[0], lo2[1] + d[1], hi2[1] + d[1])
    colocados += 1
informe["mobiliario_vc25a"] = {"piezas": len(validas), "grupos": len(grupos), "colocados": colocados,
                               "descartes_de_pieza": dict(descartes), "grupos_retirados": dict(retirados)}
log("Mobiliario VC-25A colocado:", colocados, dict(retirados))

# ---------------------------------------------------------------------------
# Mobiliario de diseño: rejillas de asientos, suite médica, literas y tripulación
# ---------------------------------------------------------------------------
completado: dict = {}


def rejilla(zn: str, filas: int, por_fila: int, margen=0.5, pasillo=0.6, paso=None, s_ini=None):
    z = e.zona(zn)
    s0 = (s_ini if s_ini is not None else z.x0 + margen) + ASIENTO_LARGO / 2
    s1 = z.x1 - margen - ASIENTO_LARGO / 2
    if paso is not None:
        sm = 0.5 * (s0 + s1)
        s0, s1 = sm - paso * (filas - 1) / 2, sm + paso * (filas - 1) / 2
    ys = []
    for i in range(por_fila // 2):
        y = pasillo / 2 + ASIENTO_ANCHO * (i + 0.5) + 0.01 * i
        ys += [y, -y]
    assert max(ys) + ASIENTO_ANCHO / 2 <= e.R_SALAS - H, "las filas no caben entre pasillos"
    for i, sd in enumerate(np.linspace(s0, s1, filas)):
        for j, y in enumerate(sorted(ys)):
            asiento(f"MD_Seat_{zn.split()[0]}_{i + 1}{'ABCDEF'[j]}", PRIN, zn, X(sd), y, 0.0)
    return filas * por_fila, abs(X(s1) - X(s0)) / max(filas - 1, 1)


n_, p_ = rejilla("Descanso de relevo", 4, 4, s_ini=48.95)
completado["Descanso de relevo"] = {"asientos": n_, "paso_m": round(p_, 3)}
n_, p_ = rejilla("Prensa y acompañantes", 3, 4, paso=0.95)
completado["Prensa y acompañantes"] = {"asientos": n_, "paso_m": round(p_, 3)}

# Módulo de literas sobre el techo del descanso (2 niveles x 2 bandas x 3)
z = e.zona("Descanso de relevo")
col = col_sala(PRIN, z.nombre)
zp = Z_TECHO_NOM + ESP_TECHO
xa, xb = X(54.45), X(48.98)
mm = Malla("MD_Crew_Rest_Platform")
wpl = min(ancho_lin(PRIN, x, zp + 0.05) for x in np.linspace(xa, xb, 8)) - 0.05
mm.caja(xa, xb, -min(wpl, 1.45), min(wpl, 1.45), zp, zp + 0.03, "Hold_Floor")
registrar(mm.objeto(col), PRIN, "Descanso (módulo superior)", xa, xb, -1.45, 1.45)
L_lit = (xb - xa - 0.10) / 3
n_lit = 0
for nivel, zb in enumerate((zp + 0.03, zp + 0.58)):
    for lado in (1, -1):
        for i in range(3):
            x0 = xa + 0.05 + i * L_lit + 0.02
            x1 = x0 + L_lit - 0.04
            ztop = zb + 0.40
            yo = min(1.40, min(hw(x, ztop, lado) for x in (x0, x1)) - 0.12)
            if yo < 0.95:
                informe["avisos"].append(f"Litera {nivel}-{lado}-{i}: la piel deja {yo:.2f} m; se omite.")
                continue
            mm = Malla(f"MD_Bunk_{'UL'[nivel]}{'LR'[lado < 0]}{i + 1}")
            y0, y1 = sorted((lado * max(0.30, yo - 0.80), lado * yo))
            # Bandeja, largueros, testeros y travesaños de apoyo del colchón
            mm.caja(x0 + 0.03, x1 - 0.03, y0 + 0.03, y1 - 0.03, zb, zb + 0.02, "Metal")
            for ya_, yb_ in ((y0, y0 + 0.03), (y1 - 0.03, y1)):
                mm.caja(x0, x1, ya_, yb_, zb, zb + 0.10, "Rack")
            for xa_, xb_ in ((x0, x0 + 0.03), (x1 - 0.03, x1)):
                mm.caja(xa_, xb_, y0 + 0.03, y1 - 0.03, zb, zb + 0.10, "Rack")
            for xt_ in np.linspace(x0 + 0.25, x1 - 0.25, 4):
                mm.caja(xt_ - 0.02, xt_ + 0.02, y0 + 0.03, y1 - 0.03, zb + 0.02, zb + 0.06, "Metal")
            registrar(mm.objeto(col), PRIN, "Descanso (módulo superior)", x0, x1, y0, y1)
            modelo("colchon", f"MD_Bunk_Mattress_{'UL'[nivel]}{'LR'[lado < 0]}{i + 1}", PRIN, z.nombre,
                   0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.0, z=zb + 0.102,
                   ajustar_a=(x1 - x0 - 0.04, y1 - y0 - 0.04, 0.15))
            n_lit += 1
# Montantes del nivel superior, en las juntas de 4 cm entre literas y a 5 cm de los bordes del nivel superior
for lado in (1, -1):
    zt_ = zp + 0.58 + 0.10
    yo_ = min(1.40, min(hw(x, zt_, lado) for x in np.linspace(xa, xb, 8)) - 0.12)
    ys_ = (lado * (max(0.30, yo_ - 0.80) + 0.05), lado * (yo_ - 0.05))
    mm = Malla(f"MD_Bunk_Posts_{'LR'[lado < 0]}")
    for i in range(4):
        xj_ = xa + 0.05 + i * L_lit
        for y_ in ys_:
            mm.caja(xj_ - 0.015, xj_ + 0.015, y_ - 0.015, y_ + 0.015, zp + 0.03, zt_, "Rack")
    y0_, y1_ = sorted(ys_)
    registrar(mm.objeto(col), PRIN, "Descanso (módulo superior)", xa, xb, y0_ - 0.015, y1_ + 0.015)
completado["Descanso de relevo"]["literas_sobre_techo"] = n_lit

# Suite médica: antesala con 4 plazas y quirófano con mesa y 2 camillas
z = e.zona("Suite médica")
col = col_sala(PRIN, z.nombre)
x_ante = X(z.x0) - T / 2 - H - ASIENTO_LARGO / 2
for k, y in enumerate((-1.5 * ASIENTO_ANCHO - 0.02, -0.5 * ASIENTO_ANCHO - 0.01,
                       0.5 * ASIENTO_ANCHO + 0.01, 1.5 * ASIENTO_ANCHO + 0.02)):
    asiento(f"MD_Seat_Medical_{k + 1}", PRIN, z.nombre, x_ante, y, math.pi)
xq0, xq1 = X(z.x1) + T / 2 + H, X(z.x0 + e.ANTESALA_MEDICA) - T / 2 - 0.60
xm_ = 0.5 * (xq0 + xq1)
d_mq = dim_modelo("mesa_quirofano")
g_mq = 0.0 if d_mq[0] >= d_mq[1] else math.pi / 2       # eje largo de la mesa a lo largo de x
d_mq = dim_modelo("mesa_quirofano", g_mq)
assert d_mq[0] <= xq1 - xq0, "la mesa de quirófano no cabe"
modelo("mesa_quirofano", "MD_Operating_Table", PRIN, z.nombre, xm_, 0.0, g_mq)
d_ca = dim_modelo("camilla")
g_ca = 0.0 if d_ca[0] >= d_ca[1] else math.pi / 2
d_ca = dim_modelo("camilla", g_ca)
assert d_ca[0] <= xq1 - xq0 and d_ca[1] <= 0.95, "las camillas no caben"
y_ca = e.Y_INT_SALAS - H - d_ca[1] / 2
for lado in (1, -1):
    modelo("camilla", f"MD_Stretcher_{'L' if lado > 0 else 'R'}", PRIN, z.nombre, xm_, lado * y_ca, g_ca)
y_hueco = 0.5 * (d_mq[1] / 2 + (y_ca - d_ca[1] / 2))       # pasillo entre mesa y camillas
d_mon = dim_modelo("monitor_medico")
modelo("monitor_medico", "MD_Vital_Signs_Monitor", PRIN, z.nombre, xm_ + d_mq[0] / 2 - d_mon[0] / 2, y_hueco, math.pi)
d_o2 = dim_modelo("bombona_oxigeno")
modelo("bombona_oxigeno", "MD_Oxygen_Cylinder", PRIN, z.nombre, xm_ - d_mq[0] / 2 + d_o2[0] / 2, y_hueco, 0.0)
completado["Suite médica"] = {"plazas": 4, "camillas": 2, "mesa_quirofano": 1, "monitor": 1,
                               "oxigeno": 1, "antesala_m": e.ANTESALA_MEDICA}


def mueble(nombre, sala, cajas, cub=PRIN, bisel=0.0):
    """Mueble de diseño propio a base de cajas (x0, x1, y0, y1, z0, z1, material); bisel opcional en las aristas."""
    mm = Malla(nombre)
    for (x0, x1, y0, y1, z0, z1, mt) in cajas:
        b = mm.bm
        n0 = len(b.edges)
        mm.caja(x0, x1, y0, y1, Z0[cub] + z0, Z0[cub] + z1, mt)
        if bisel:
            b.edges.ensure_lookup_table()
            r = min(bisel, 0.45 * min(x1 - x0, y1 - y0, z1 - z0))
            bmesh.ops.bevel(b, geom=list(b.edges[n0:]), offset=r, offset_type="OFFSET", segments=3,
                            profile=0.5, affect="EDGES", clamp_overlap=True)
    ob = mm.objeto(col_sala(cub, sala))
    P = coords(ob.data) + np.array(ob.location)
    registrar(ob, cub, sala, P[:, 0].min(), P[:, 0].max(), P[:, 1].min(), P[:, 1].max())
    return ob


# Sala de conferencias: mesa de 3.0 x 1.1 m y 10 sillas de oficina (4 + 4 laterales, 1 en cada cabecera)
z = e.zona("Sala de conferencias")
xa, xb = X(z.x1) + T / 2 + H, X(z.x0) - T / 2 - H
xm_ = 0.5 * (xa + xb) - 0.15                   # desplazada a popa: paso libre ante la puerta del despacho
modelo("mesa_reuniones", "MD_Conference_Table", PRIN, z.nombre, xm_, 0.0, 0.0, ajustar_a=(3.0, 1.1, 0.75))
fx = dim_modelo("silla_oficina")[0]
for k, dx in enumerate((-1.05, -0.35, 0.35, 1.05)):
    for lado in (1, -1):
        modelo("silla_oficina", f"MD_Chair_Conference_{k + 1}{'LR'[lado < 0]}", PRIN, z.nombre, xm_ + dx,
               lado * (0.55 + 0.05 + fx / 2), -lado * math.pi / 2)
modelo("silla_oficina", "MD_Chair_Conference_Head_Fwd", PRIN, z.nombre, xm_ + 1.5 + 0.05 + fx / 2, 0.0, math.pi)
modelo("silla_oficina", "MD_Chair_Conference_Head_Aft", PRIN, z.nombre, xm_ - 1.5 - 0.05 - fx / 2, 0.0, 0.0)
d_tv = dim_modelo("television")
modelo("television", "MD_Conference_Screen", PRIN, z.nombre, X(z.x1) + T / 2 + 0.005 + d_tv[0] / 2, 0.0, 0.0,
       z=Z_SUELO + 1.05)

# Despacho: escritorio con sillón de dirección a proa, dos butacas de visita, sofá y mesa baja a popa (estribor)
z = e.zona("Despacho presidencial")
xa, xb = X(z.x1) + T / 2 + H, X(z.x0) - T / 2 - H
d_sil = dim_modelo("sillon_presidencial", math.pi)
d_esc = dim_modelo("escritorio")
x_sil = xb - 0.05 - d_sil[0] / 2
x_desk = x_sil - d_sil[0] / 2 - 0.05 - d_esc[0] / 2
modelo("escritorio", "MD_Office_Desk", PRIN, z.nombre, x_desk, 0.0, 0.0)
modelo("sillon_presidencial", "MD_Office_Desk_Chair", PRIN, z.nombre, x_sil, 0.0, math.pi)
d_but = dim_modelo("butaca_clasica")
x_vis = x_desk - d_esc[0] / 2 - 0.15 - d_but[0] / 2
for y in (-0.52, 0.52):
    modelo("butaca_clasica", f"MD_Office_Armchair_{'L' if y > 0 else 'R'}", PRIN, z.nombre, x_vis, y, 0.0)
d_sof = dim_modelo("sofa_clasico", math.pi / 2)
y_sofa = -(e.Y_INT_SALAS - H - d_sof[1] / 2)
modelo("sofa_clasico", "MD_Office_Sofa", PRIN, z.nombre, xa + 0.05 + d_sof[0] / 2, y_sofa, math.pi / 2)
d_mb = dim_modelo("mesa_baja", math.pi / 2)
y_mb = y_sofa + d_sof[1] / 2 + 0.12 + d_mb[1] / 2
modelo("mesa_baja", "MD_Office_Coffee_Table", PRIN, z.nombre, xa + 0.05 + d_sof[0] / 2, y_mb, math.pi / 2)
assert xa + 0.05 + d_sof[0] < X(0.5 * (z.x0 + z.x1)) - 0.55, "el sofá del despacho invade la puerta"
assert x_vis - d_but[0] / 2 > xa + 0.05 + d_sof[0] / 2 + d_mb[0] / 2, "butacas y mesa baja se solapan"

# Armarios: ropero antiguo en la suite y armarios metálicos en el almacén de popa, ajustados a su hueco
for nombre_c, clave_c, frente_c in (("MD_Wardrobe_Suite", "armario_ropero", +1),
                                    ("MD_Storage_Aft_L", "armario_metalico", -1),
                                    ("MD_Storage_Aft_R", "armario_metalico", +1)):
    c_ = CJ[nombre_c]
    x0_, x1_, y0_, y1_, z0_, z1_ = caja_mundo(c_)
    modelo(clave_c, nombre_c, c_.cubierta, c_.sala, 0.5 * (x0_ + x1_), 0.5 * (y0_ + y1_), frente_c * math.pi / 2,
           ajustar_a=(y1_ - y0_, x1_ - x0_, min(z1_ - z0_, 2.0)))

# Suite: cama de matrimonio tapizada con cabecero a proa, mesillas, puf a los pies y sofá a estribor
z = e.zona("Suite presidencial")
d_cama = dim_modelo("cama")                     # (largo, ancho, alto)
d_mes = dim_modelo("mesilla", math.pi)          # mirando a popa
y_mes = d_cama[1] / 2 + 0.04 + d_mes[1] / 2
xf = X(z.x0) - T - H                            # cara de popa del mamparo delantero
x_cab = xf
# Retroceso desde el morro hasta que cabecero y mesillas caben en la sección
while ylim_caja(PRIN, x_cab - max(d_mes[0], 0.30) - 0.02, x_cab, Z_SUELO, Z_SUELO + d_cama[2]) - H < y_mes + d_mes[1] / 2:
    x_cab -= 0.05
x_pie = x_cab - d_cama[0]
assert ylim_caja(PRIN, x_pie, x_cab, Z_SUELO, Z_SUELO + 0.6) - H >= d_cama[1] / 2, "la cama no cabe"
modelo("cama", "MD_Suite_Bed", PRIN, z.nombre, x_cab - d_cama[0] / 2, 0.0, 0.0)
for lado in (1, -1):
    modelo("mesilla", f"MD_Suite_Nightstand_{'L' if lado > 0 else 'R'}", PRIN, z.nombre,
           x_cab - 0.02 - d_mes[0] / 2, lado * y_mes, math.pi)
d_puf = dim_modelo("puf", math.pi / 2)
modelo("puf", "MD_Suite_Ottoman", PRIN, z.nombre, x_pie - 0.10 - d_puf[0] / 2, 0.0, math.pi / 2)
x_arm = X(z.x1) + T / 2 + 1.05 + H             # frente del vestidor (estribor)
d_sc = dim_modelo("sofa_capitone", math.pi / 2)
xc_sofa = min(x_pie - 0.10 - d_sc[0] / 2, x_arm + 0.60 + d_sc[0] / 2)
assert xc_sofa - d_sc[0] / 2 >= x_arm + 0.60 - 1e-6, "el sofá de la suite no cabe"
w_sofa = ylim_caja(PRIN, xc_sofa - d_sc[0] / 2, xc_sofa + d_sc[0] / 2, Z_SUELO, Z_SUELO + d_sc[2]) - H
modelo("sofa_capitone", "MD_Suite_Sofa", PRIN, z.nombre, xc_sofa, -(w_sofa - d_sc[1] / 2), math.pi / 2)


# Estado mayor (20 plazas): 6 escritorios enfrentados con 2 monitores por puesto (12) y mesa de reuniones (8)
z = e.zona("Estado mayor")
col = col_sala(PRIN, z.nombre)
x_fwd = X(z.x0) - T / 2 - 0.65                 # libre ante la puerta del tabique del estado mayor
x_aft = X(z.x1) + 0.10
d_esc = dim_modelo("escritorio", math.pi / 2)  # largo en x, fondo en y
fs = dim_modelo("silla_oficina")[0]
n_puestos = 0
x_bloque1 = x_fwd - 3 * d_esc[0] - 0.04
for k in range(3):
    xc = x_fwd - d_esc[0] / 2 - k * (d_esc[0] + 0.02)
    for lado in (1, -1):
        yc = lado * (0.01 + d_esc[1] / 2)
        tag = f"{k + 1}{'LR'[lado < 0]}"
        modelo("escritorio", f"MD_Staff_Desk_{tag}", PRIN, z.nombre, xc, yc, lado * math.pi / 2)
        z_tab = Z_SUELO + d_esc[2] + 0.002
        for dx in (-d_esc[0] / 4, d_esc[0] / 4):
            ab = 'ab'[int(dx > 0)]
            modelo("monitor", f"MD_Staff_Monitor_{tag}{ab}", PRIN, z.nombre, xc + dx, lado * 0.17,
                   lado * math.pi / 2, z=z_tab)
            modelo("teclado", f"MD_Staff_Keyboard_{tag}{ab}", PRIN, z.nombre, xc + dx, lado * 0.50,
                   lado * math.pi / 2, z=z_tab)
        for dx in (-d_esc[0] / 4, d_esc[0] / 4):
            modelo("silla_oficina", f"MD_Staff_Chair_{tag}{'ab'[int(dx > 0)]}", PRIN, z.nombre, xc + dx,
                   lado * (0.01 + d_esc[1] + 0.02 + fs / 2), -lado * math.pi / 2)
            n_puestos += 1
l_mesa = 2.6
xc_mesa = 0.5 * (x_bloque1 - 0.40 + x_aft)
assert xc_mesa + l_mesa / 2 + 0.05 <= x_bloque1 - 0.40 and xc_mesa - l_mesa / 2 >= x_aft, "no cabe la mesa del estado mayor"
modelo("mesa_reuniones", "MD_Staff_Meeting_Table", PRIN, z.nombre, xc_mesa, 0.0, 0.0,
       ajustar_a=(l_mesa, 1.0, 0.75))
for k, dx in enumerate((-0.975, -0.325, 0.325, 0.975)):
    for lado in (1, -1):
        modelo("silla_oficina", f"MD_Staff_Meeting_Chair_{k + 1}{'LR'[lado < 0]}", PRIN, z.nombre, xc_mesa + dx,
               lado * (0.50 + 0.05 + fs / 2), -lado * math.pi / 2)
        n_puestos += 1
assert n_puestos == 20, n_puestos

# Seguridad (12 plazas): 3 grupos club de 4 asientos con mesa y armarios en la esquina de estribor a proa
z = e.zona("Seguridad")
xb, xa = X(z.x0) - T / 2 - H, X(z.x1) + T / 2 + H
x_pu = X(0.5 * (z.x0 + z.x1))                  # puertas de fachada, centradas
L_club = 0.50 + 2 * ASIENTO_LARGO + 0.04


def club(nombre, xc, yc):
    """Cuatro asientos enfrentados dos a dos con mesa central."""
    for sx in (1, -1):
        for sy in (1, -1):
            asiento(f"{nombre}_{'FA'[sx < 0]}{'LR'[sy < 0]}", PRIN, z.nombre,
                    xc + sx * (0.27 + ASIENTO_LARGO / 2), yc + sy * (ASIENTO_ANCHO / 2 + 0.01),
                    math.pi if sx > 0 else 0.0)
    for sy in (1, -1):
        modelo("velador", f"{nombre}_Table_{'LR'[sy < 0]}", PRIN, z.nombre, xc, yc + sy * (ASIENTO_ANCHO / 2 + 0.01),
               0.0, ajustar_a=(0.46, 0.46, 0.62))


y_club = e.Y_INT_SALAS - H - 0.02 - ASIENTO_ANCHO - 0.01
x_f = xb - 0.02 - L_club / 2
x_a = xa + 0.02 + L_club / 2
assert x_f - L_club / 2 >= x_pu + 0.60 and x_a + L_club / 2 <= x_pu - 0.60, "los grupos club invaden las puertas"
club("MD_Security_Seat_Fwd", x_f, y_club)
club("MD_Security_Seat_AftL", x_a, y_club)
club("MD_Security_Seat_AftR", x_a, -y_club)
d_ar = dim_modelo("armario_cajones", math.pi)       # contra el mamparo de proa, mirando a popa
modelo("armario_cajones", "MD_Security_Cabinet_1", PRIN, z.nombre, xb - d_ar[0] / 2,
       -(e.Y_INT_SALAS - H - d_ar[1] / 2), math.pi)
d_ar2 = dim_modelo("armario_cajones", math.pi / 2)  # contra la fachada de estribor, mirando a babor
x_ar2 = xb - d_ar[0] - 0.05 - d_ar2[0] / 2
assert x_ar2 - d_ar2[0] / 2 >= x_pu + 0.60, "el armario invade la puerta de seguridad"
modelo("armario_cajones", "MD_Security_Cabinet_2", PRIN, z.nombre, x_ar2,
       -(e.Y_INT_SALAS - H - d_ar2[1] / 2), math.pi / 2)

completado["mobiliario_de_diseño"] = {
    "Sala de conferencias": "mesa de juntas 3.0 x 1.1 m y 10 sillas de oficina",
    "Despacho presidencial": "escritorio, sillón de dirección, 2 butacas, sofá y mesa baja",
    "Suite presidencial": "cama de matrimonio tapizada, 2 mesillas, puf y sofá capitoné",
    "Centro de comunicaciones": "8 puestos con mesa, 2 monitores de 23 pulgadas, teclado, ratón y silla de oficina",
    "Estado mayor": "6 escritorios enfrentados (12 puestos con monitor, teclado y ratón) y mesa de reuniones con 8 sillas",
    "Seguridad": "3 grupos club de 4 asientos con 2 veladores y 2 armarios"}


def asiento_tcp(nombre, sala, x_pared, y, mira: int):
    """Asiento plegable de tripulante de cabina (asiento_tcp_blender) contra un mamparo (mira: +1 proa, -1 popa)."""
    cot = asiento_tcp_geometria.Cotas()
    xp = x_pared + mira * 0.005
    x0, x1 = sorted((xp, xp + mira * cot.fondo))
    fundir(nombre, PRIN, sala, (float(mira), 0.0), (0.0, float(mira)), (xp, y, Z_SUELO), asiento_tcp_blender.construir,
           cot, asiento_tcp_blender.GRUPOS, (x0, x1, y - cot.ancho / 2, y + cot.ancho / 2))


# Pared de apoyo de cada pareja de TCP (cara del mamparo o monumento hacia la zona de puerta)
tcp = [("Puerta 1", X(8.9) - T / 2, -1, (-0.80, 0.80)),
       ("Puerta 2", X(e.zona("Estado mayor").x0) + T / 2, +1, (-0.80, 0.80)),
       ("Puerta 3", X(35.3) + T / 2, +1, (-0.80, 0.80)),
       ("Puerta 4", X(45.7) - T / 2, -1, (-0.80, 0.80)),
       ("Puerta 5", X(CJ["MD_Storage_Aft_L"].s0), +1, (-1.10, 1.10))]
n_tcp = 0
for sala, xp, mira, ys in tcp:
    for y in ys:
        asiento_tcp(f"MD_Jump_Seat_{sala[-1]}_{'L' if y > 0 else 'R'}{abs(int(y * 100))}", sala, xp, y, mira)
        n_tcp += 1
completado["asientos_TCP"] = n_tcp


# Cubierta superior
def asiento_tripulacion(nombre, cub, sala, x, y, giro):
    mm = Malla(nombre)
    z0 = Z0[cub]
    R = Matrix.Rotation(giro, 3, "Z")
    partes = [((-0.25, 0.25, -0.25, 0.25, 0.0, 0.38), "Metal"), ((-0.27, 0.27, -0.26, 0.26, 0.38, 0.50), "Seat_Fabric"),
              ((-0.33, -0.23, -0.26, 0.26, 0.50, 1.15), "Seat_Fabric"), ((-0.33, -0.25, -0.16, 0.16, 1.15, 1.32), "Seat_Fabric")]
    for (a0, a1, b0, b1, c0, c1), mt in partes:
        cs = [R @ Vector((u, v, 0)) for u in (a0, a1) for v in (b0, b1)]
        cont = [(x + p.x, y + p.y) for p in (cs[0], cs[2], cs[3], cs[1])]
        mm.prisma(cont, "z", z0 + c0, z0 + c1, mt)
    ob = mm.objeto(col_sala(cub, sala))
    P = coords(ob.data) + np.array(ob.location)
    registrar(ob, cub, sala, P[:, 0].min(), P[:, 0].max(), P[:, 1].min(), P[:, 1].max())


zc = e.zona("Cabina de vuelo", SUP)
col = col_sala(SUP, zc.nombre)
x_gl = X(lim.superior[0]) - T
# Panel de instrumentos, visera y pedestal (modelo externo): escala máxima 1 y la necesaria para que la
# visera quepa en la sección; se apoya en el mamparo de proa
d_cm = dim_modelo("cabina_mandos")
P_cm = coords(plantilla("cabina_mandos"))
semi_ped0 = np.abs(P_cm[P_cm[:, 2] < 0.60, 1]).max()       # pedestal y bancada bajo las pantallas


def cabe_mandos(x_fr_, k_):
    """Comprueba, por rodajas de 0.10 m de altura, que el contorno del modelo escalado cabe en la sección."""
    for z0_ in np.arange(0.0, d_cm[2], 0.10):
        sel = (P_cm[:, 2] >= z0_) & (P_cm[:, 2] < z0_ + 0.10)
        if not sel.any():
            continue
        xs = x_fr_ - d_cm[0] * k_ / 2 + P_cm[sel, 0] * k_
        if ylim_caja(SUP, xs.min(), xs.max(), Z_SUP + z0_ * k_, Z_SUP + (z0_ + 0.10) * k_) - H < np.abs(P_cm[sel, 1]).max() * k_:
            return False
    return True


# Primero se retrasa el conjunto (hasta 0.80 m) y, si no basta, se reduce la escala
encaje = next(((x_gl - 0.005 - r_, k_) for k_ in np.arange(1.0, 0.69, -0.01) for r_ in np.arange(0.0, 0.81, 0.05)
               if cabe_mandos(x_gl - 0.005 - r_, k_)), None)
assert encaje is not None, "el panel de instrumentos no cabe en la cabina de vuelo"
x_fr, k_cm = encaje
x_gl = x_fr + 0.005                                        # referencia de los asientos: frente del panel
modelo("cabina_mandos", "UD_Instrument_Panel", SUP, zc.nombre, x_fr - d_cm[0] * k_cm / 2, 0.0, 0.0,
       ajustar_a=tuple(d_ * k_cm for d_ in d_cm))
semi_ped = semi_ped0 * k_cm
# Bancada del panel bajo las pantallas (en el modelo original forma parte de los marcos de ventana)
P_ab = P_cm[(np.abs(P_cm[:, 1]) > semi_ped0 + 0.05) & (P_cm[:, 2] > 0.30)] * k_cm   # pantallas y visera laterales
z_pant = Z_SUP + P_ab[:, 2].min() - 0.01
x_pant_tras = x_fr - d_cm[0] * k_cm / 2 + P_ab[:, 0].min()
semi_pant = np.abs(P_ab[:, 1]).max() * 0.92
wl = ylim_caja(SUP, x_pant_tras, x_fr, Z_SUP, z_pant) - H
semi_banc = min(semi_pant, wl)
for tag, y0_, y1_ in (("L", semi_ped + 0.005, semi_banc), ("R", -semi_banc, -semi_ped - 0.005)):
    ob = mueble(f"UD_Instrument_Panel_Base_{tag}", zc.nombre, [(x_pant_tras, x_fr, y0_, y1_, 0.0, z_pant - Z_SUP, "Console")],
                cub=SUP, bisel=0.01)
completado["cabina_de_vuelo"] = f"panel A350 recortado a escala {k_cm:.2f} y bancada de {2 * semi_banc:.2f} m"
d_ps = dim_modelo("asiento_piloto")
y_pil = max(0.20, semi_ped) + 0.03 + d_ps[1] / 2
for k, (x_, y_) in enumerate(((x_gl - 0.90, y_pil), (x_gl - 0.90, -y_pil),
                              (x_gl - 2.10, max(0.62, y_pil)), (x_gl - 2.10, -max(0.62, y_pil)))):
    # Retroceso mínimo hasta que cojín y reposabrazos (1.0 m) caben en la sección; el respaldo, más
    # estrecho, lo comprueba la verificación de contención en la piel
    while ylim_caja(SUP, x_ - d_ps[0] / 2, x_ + d_ps[0] / 2, Z_SUP, Z_SUP + 1.0) - H < abs(y_) + d_ps[1] / 2:
        x_ -= 0.05
        assert x_ > x_gl - 3.0, f"el asiento de cabina {k} no cabe"
    modelo("asiento_piloto", f"UD_Crew_Seat_{('Captain', 'First_Officer', 'Observer_L', 'Observer_R')[k]}",
           SUP, zc.nombre, x_, y_, 0.0)

zr = e.zona("Descanso de tripulación de vuelo", SUP)
col = col_sala(SUP, zr.nombre)
x0, x1 = X(zr.x1) + T / 2 + H + 0.62, X(zr.x0) - T / 2 - H
d_li = dim_modelo("litera", math.pi / 2 if dim_modelo("litera")[1] > dim_modelo("litera")[0] else 0.0)
g_li = 0.0 if dim_modelo("litera")[0] >= dim_modelo("litera")[1] else math.pi / 2
k_li = min(1.0, (x1 - x0) / d_li[0])                   # el módulo de descanso es más corto que la litera
for lado in (1, -1):
    me_li = plantilla("litera").copy()
    me_li.transform(Matrix.Rotation(g_li, 4, "Z") @ Matrix.Scale(k_li, 4))
    P_ = coords(me_li)
    dy_ = float(np.ptp(P_[:, 1]))
    yo = ylim_caja(SUP, x0, x1, Z_SUP, Z_SUP + float(P_[:, 2].max())) - H
    nombre_ = f"UD_Bunk_{'LR'[lado < 0]}"
    me_li.name = nombre_
    ob = bpy.data.objects.new(nombre_, me_li)
    ob.location = (0.5 * (x0 + x1), lado * (yo - dy_ / 2), Z_SUP)
    col.objects.link(ob)
    P_ = P_ + np.array(ob.location)
    registrar(ob, SUP, zr.nombre, P_[:, 0].min(), P_[:, 0].max(), P_[:, 1].min(), P_[:, 1].max())
informe["modelos_externos"]["litera"]["escala_en_descanso"] = round(k_li, 3)
# Cada UD_Bunk_* es una litera de dos niveles: 2 objetos y 4 plazas de descanso
completado["Descanso de tripulación de vuelo"] = {"objetos_litera": ["UD_Bunk_L", "UD_Bunk_R"], "niveles_por_litera": 2,
                                                   "plazas": 4, "altura_litera_m": round(float(P_[:, 2].max() - Z_SUP), 3)}

zm = e.zona("Centro de comunicaciones", SUP)
col = col_sala(SUP, zm.nombre)
# Puestos 1 y 2 adelantados (m hacia proa) para despejar la salida de la cubierta superior
ADELANTO_PUESTO = (0.25, 0.79, 0.0, 0.0)
for i, sd in enumerate(np.linspace(zm.x0 + 1.2, zm.x1 - 1.3, 4)):
    x = X(sd) + ADELANTO_PUESTO[i]
    for lado in (1, -1):
        d_mt = dim_modelo("mesa_trabajo")
        d_mo = dim_modelo("monitor", math.pi / 2)
        yo = ylim_caja(SUP, x - d_mt[0] / 2, x + d_mt[0] / 2, Z_SUP, Z_SUP + d_mt[2] + d_mo[2]) - H
        tag = f"{i + 1}{'LR'[lado < 0]}"
        modelo("mesa_trabajo", f"UD_Comms_Desk_{tag}", SUP, zm.nombre, x, lado * (yo - d_mt[1] / 2), 0.0)
        z_tab = Z_SUP + d_mt[2] + 0.002
        for k_m, dx in enumerate((-(d_mo[0] / 2 + 0.02), d_mo[0] / 2 + 0.02)):
            modelo("monitor", f"UD_Comms_Monitor_{tag}{'ab'[k_m]}", SUP, zm.nombre, x + dx,
                   lado * (yo - 0.04 - d_mo[1] / 2), -lado * math.pi / 2, z=z_tab)
        modelo("teclado", f"UD_Comms_Keyboard_{tag}", SUP, zm.nombre, x, lado * (yo - d_mt[1] + 0.17),
               -lado * math.pi / 2, z=z_tab)
        modelo("silla_oficina", f"UD_Comms_Chair_{tag}", SUP, zm.nombre, x,
               lado * (yo - d_mt[1] - 0.05 - dim_modelo("silla_oficina")[0] / 2), lado * math.pi / 2)

# Cubierta inferior: bastidores C3, contenedores AKE y cargador
zc3 = e.zona("Bodega delantera: equipos C3", INF)
col = col_sala(INF, zc3.nombre)
s_c3 = next(t.s0 for t in TABIQUES if t.nombre == "LD_Bulkhead_Stair_C3")
for k, sd in enumerate(np.arange(s_c3 + 1.30, zc3.x1 - 0.5, 0.70)):
    x = X(sd)
    for lado in (1, -1):
        d_ra = dim_modelo("bastidor")
        yo = ylim_caja(INF, x - d_ra[0] / 2, x + d_ra[0] / 2, Z_INF, Z_INF + d_ra[2]) - H
        modelo("bastidor", f"LD_C3_Rack_{k + 1:02d}{'LR'[lado < 0]}", INF, zc3.nombre, x,
               lado * (yo - d_ra[1] / 2), -lado * math.pi / 2)

zh = e.zona("Bodega trasera: equipaje y 72 h", INF)
col = col_sala(INF, zh.nombre)
# Seis contenedores AKE (LD-3), tres filas de dos: 3 de equipaje y 3 de suministros
N_AKE = 6
perfil = bg.PERFIL_AKE
u_max = max(u for u, _ in perfil)
n_ld = 0
x_fin_bodega = X(zh.x1) + T / 2 + H
for k in range(N_AKE // 2):
    x1 = X(lim.inferior_popa[0]) - T - H - k * (bg.FONDO_AKE + 0.015)
    x0 = x1 - bg.FONDO_AKE
    if x0 < x_fin_bodega:
        informe["avisos"].append(f"Bodega trasera: caben {n_ld} contenedores AKE (documento: {N_AKE}).")
        break
    for lado in (1, -1):

        def sec(pf):
            c_ = [(lado * u, Z_INF + v) for u, v in pf]
            return c_ if lado > 0 else c_[::-1]
        yo = ylim_caja(INF, x0, x1, Z_INF + bg.ALTO_CHAFLAN_AKE, Z_INF + bg.ALTO_AKE)
        if yo < u_max + H:
            informe["avisos"].append(f"AKE {k}-{lado}: el revestimiento deja {yo:.2f} m (< {u_max + H:.2f} m).")
        mm = Malla(f"LD_Container_AKE_{n_ld + 1}")
        # Palé de base, envolvente de aluminio retranqueada, bastidor tubular en aristas, cortina de la
        # puerta (cara de proa) con tres cinchas
        mm.caja(x0, x1, lado * perfil[0][0], lado * perfil[1][0], Z_INF, Z_INF + 0.04, "Metal")
        envol = bg.desplazar_poligono([(u, max(v, 0.04)) for u, v in perfil], 0.012)
        mm.prisma(sec(envol), "x", x0 + 0.03, x1 - 0.03, "Container")
        r_ = 0.018
        aristas = bg.desplazar_poligono([(u, max(v, 0.04)) for u, v in perfil], r_ + 0.002)
        for xa_ in (x0 + r_ + 0.002, x1 - r_ - 0.002):
            mm.tubo([(xa_, *q) for q in sec(aristas)] + [(xa_, *sec(aristas)[0])], r_, "Metal")
        for q in sec(aristas):
            mm.tubo([(x0 + 0.002, *q), (x1 - 0.002, *q)], r_, "Metal")
        u0_, u1_ = sorted((lado * 0.12, lado * (perfil[1][0] - 0.08)))
        mm.caja(x1 - 0.03, x1 - 0.02, u0_, u1_, Z_INF + 0.10, Z_INF + bg.ALTO_AKE - 0.11, "Container_Door")
        for zc_ in (0.45, 0.85, 1.25):
            mm.caja(x1 - 0.02, x1 - 0.012, u0_ - 0.03, u1_ + 0.03, Z_INF + zc_, Z_INF + zc_ + 0.05, "Strap")
        y0, y1 = sorted((lado * perfil[0][0], lado * u_max))
        registrar(mm.objeto(col), INF, zh.nombre, x0, x1, y0, y1)
        n_ld += 1
informe["contenedores_bodega_trasera"] = {"tipo": "AKE (LD-3)", "numero": n_ld, "base_m": bg.BASE_AKE,
                                          "anchura_m": bg.ANCHO_AKE, "altura_m": bg.ALTO_AKE,
                                          "fondo_m": bg.FONDO_AKE, "altura_chaflan_m_hipotesis": bg.ALTO_CHAFLAN_AKE}
zg = e.zona("Granel: cargador y escalera trasera", INF)
col = col_sala(INF, zg.nombre)
mm = Malla("LD_Baggage_Loader")
xl1 = X(e.escalera_inferior_popa()[0]) - 0.30
# Cinta transportadora: chasis con cuatro patas, largueros, rodillos, banda y barandillas laterales
for xp_ in (xl1 - 1.90, xl1 - 0.10):
    for yp_ in (-1.30, -0.70):
        mm.caja(xp_ - 0.03, xp_ + 0.03, yp_ - 0.03, yp_ + 0.03, Z_INF, Z_INF + 0.66, "Loader")
        mm.caja(xp_ - 0.08, xp_ + 0.08, yp_ - 0.06, yp_ + 0.06, Z_INF, Z_INF + 0.02, "Metal")
for y0_, y1_ in ((-1.40, -1.34), (-0.66, -0.60)):
    mm.caja(xl1 - 2.0, xl1, y0_, y1_, Z_INF + 0.66, Z_INF + 0.80, "Loader")
for xr_ in bg.posiciones_rodillos(2.0, 0.25, 0.08):
    mm.tubo([(xl1 - 2.0 + xr_, -1.335, Z_INF + 0.76), (xl1 - 2.0 + xr_, -0.665, Z_INF + 0.76)], 0.03, "Metal", lados=8)
mm.caja(xl1 - 1.98, xl1 - 0.02, -1.32, -0.68, Z_INF + 0.795, Z_INF + 0.805, "Belt")
for y_ in (-1.37, -0.63):
    mm.tubo([(xl1 - 1.95, y_, Z_INF + 0.80), (xl1 - 1.95, y_, Z_INF + 0.98), (xl1 - 0.05, y_, Z_INF + 0.98),
             (xl1 - 0.05, y_, Z_INF + 0.80)], 0.02, "Metal")
mm.caja(xl1 - 0.30, xl1 - 0.10, -1.40, -1.34, Z_INF + 0.45, Z_INF + 0.60, "Console")   # caja de mando
registrar(mm.objeto(col), INF, zg.nombre, xl1 - 2.0, xl1, -1.4, -0.6)
informe["zonas_completadas"] = completado
log("Mobiliario de diseño")

# ===========================================================================
# 4. Limpieza
# ===========================================================================
for o in app_objs:
    bpy.data.objects.remove(o, do_unlink=True)
for c in list(bpy.data.collections):
    if c.users == 0 or c.name.startswith(("Group#", "Component", "Gruppe", "ROOT_MODEL", "Layer0", "left", "right")):
        try:
            bpy.data.collections.remove(c)
        except ReferenceError:
            pass
bpy.data.collections.remove(col_fuente)
bpy.data.meshes.remove(ASIENTO_MALLA)
for me_ in PLANTILLAS.values():
    bpy.data.meshes.remove(me_)
for (cub, sala), cc in list(CF.items()):
    if not cc.all_objects:
        bpy.data.collections.remove(cc)
for cc in list(CW.values()):
    if not cc.objects:
        bpy.data.collections.remove(cc)
usados = {mt for me in bpy.data.meshes for mt in me.materials if mt}
for mt in list(bpy.data.materials):
    if mt not in usados and mt.users == 0:
        bpy.data.materials.remove(mt)
if liner:
    liner.hide_render = True
    liner.hide_set(True)
    informe["avisos"].append("'fuselage.001' (revestimiento de bodega del modelo base) atraviesa el suelo principal: "
                             "se oculta, sin borrar.")

# ===========================================================================
# 5. Verificación
# ===========================================================================
bpy.context.view_layer.update()
interior = [o for c in (col_walls, col_furn) for o in c.all_objects if o.type == "MESH"]


def verts_mundo(o) -> np.ndarray:
    return coords(o.data) + np.array(o.location)


# 5.1 Contención en la piel (rayos exactos, sin caché)
fuera = defaultdict(int)
muestras: dict = {}
for o in interior:
    P = verts_mundo(o)
    for p in P[:: max(1, len(P) // 4000)]:
        lado = 1.0 if p[1] >= 0 else -1.0
        h1 = bvh.ray_cast(Vector(p), Vector((0, lado, 0)), 9.0)
        h2 = bvh.ray_cast(Vector(p), Vector((0, 0, 1)), 9.0)
        h3 = bvh.ray_cast(Vector(p), Vector((0, 0, -1)), 9.0) if o.name.startswith("LD_") and abs(p[1]) < 1.5 \
            else (True,)
        if h1[0] is None or h2[0] is None or h3[0] is None or h1[3] < 0.003:
            fuera[o.name] += 1
            muestras.setdefault(o.name, [tuple(round(float(c), 3) for c in p), h1[0] is None, h2[0] is None,
                                         h3[0] is None])
informe["verificacion"] = {"vertices_fuera_de_la_piel": dict(fuera), "muestras_fuera": muestras}

# 5.2 Caras coplanarias del mismo sentido que se solapan (parpadeo en el visor)
bloques_f = []
for k, o in enumerate(interior):
    me = o.data
    nP = len(me.polygons)
    if not nP:
        continue
    N = np.empty(nP * 3)
    A = np.empty(nP)
    ls = np.empty(nP, int)
    me.polygons.foreach_get("normal", N)
    me.polygons.foreach_get("area", A)
    me.polygons.foreach_get("loop_start", ls)
    lv = np.empty(len(me.loops), int)
    me.loops.foreach_get("vertex_index", lv)
    P = verts_mundo(o)[lv]
    lo_f = np.minimum.reduceat(P, ls, axis=0)
    hi_f = np.maximum.reduceat(P, ls, axis=0)
    N = N.reshape(-1, 3)
    Cc = np.empty(nP * 3)
    me.polygons.foreach_get("center", Cc)
    d = np.einsum("ij,ij->i", N, Cc.reshape(-1, 3) + np.array(o.location))
    sel = A > 1e-5
    bloques_f.append(np.column_stack([np.full(sel.sum(), k), np.round(N[sel], 2), np.floor(d[sel] / 0.003),
                                      0.5 * (lo_f[sel] + hi_f[sel]), np.linalg.norm(hi_f[sel] - lo_f[sel], axis=1),
                                      lo_f[sel], hi_f[sel], d[sel]]))
F = np.vstack(bloques_f) if bloques_f else np.zeros((0, 16))
z_fight = defaultdict(int)
z_muestra: dict = {}
if len(F):
    clave = F[:, 1:5]
    _, inv = np.unique(clave, axis=0, return_inverse=True)
    from mathutils.kdtree import KDTree
    inv = np.asarray(inv).ravel()
    orden_g = np.argsort(inv, kind="stable")
    cortes_g = np.flatnonzero(np.diff(inv[orden_g])) + 1
    for idx in np.split(orden_g, cortes_g):
        if len(idx) < 2 or len(np.unique(F[idx, 0])) < 2:
            continue
        sub = F[idx]
        kd = KDTree(len(sub))
        for i, row in enumerate(sub):
            kd.insert(row[5:8], i)
        kd.balance()
        smax = sub[:, 8].max()
        for i, row in enumerate(sub):
            for _, j, dd in kd.find_range(row[5:8], 0.5 * (row[8] + smax)):
                if j <= i or sub[j, 0] == row[0]:
                    continue
                if abs(row[15] - sub[j, 15]) > 0.0015:
                    continue
                ov = np.minimum(row[12:15], sub[j, 12:15]) - np.maximum(row[9:12], sub[j, 9:12])
                eje_n = int(np.argmax(np.abs(row[1:4])))
                if all(ov[a_] > 0.002 for a_ in range(3) if a_ != eje_n):
                    a, b = interior[int(row[0])].name, interior[int(sub[j, 0])].name
                    z_fight[f"{a} / {b}"] += 1
                    z_muestra.setdefault(f"{a} / {b}", [np.round(row[1:4], 2).tolist(), np.round(row[5:8], 3).tolist(),
                                                        np.round(sub[j, 5:8], 3).tolist()])
por_nombre = {o.name: o for o in interior}


def bvh_obj(o):
    P = verts_mundo(o)
    return BVHTree.FromPolygons(P.tolist(), [p_.vertices[:] for p_ in o.data.polygons])


confirmados = {}
for par, nn in z_fight.items():
    a_, b_ = (por_nombre[x_] for x_ in par.split(" / "))
    na, nb = np.empty(len(a_.data.polygons) * 3), np.empty(len(b_.data.polygons) * 3)
    a_.data.polygons.foreach_get("normal", na)
    b_.data.polygons.foreach_get("normal", nb)
    na, nb = na.reshape(-1, 3), nb.reshape(-1, 3)
    k_ = sum(1 for i_, j_ in bvh_obj(a_).overlap(bvh_obj(b_)) if float(na[i_] @ nb[j_]) > 0.999)
    if k_:
        confirmados[par] = k_
informe["verificacion"]["candidatas_coplanarias_descartadas"] = {k_: v_ for k_, v_ in z_fight.items()
                                                                 if k_ not in confirmados}
informe["verificacion"]["caras_coplanarias_solapadas"] = confirmados


# 5.3 Intersecciones mueble-estructura y mueble-mueble (mallas encogidas 3 mm)
def bvh_de(objs, encoger=0.0, rangos=None):
    V, Fc, off = [], [], 0
    for o in objs:
        if rangos is not None:
            rangos.append((len(Fc), o.name))
        P = verts_mundo(o)
        if encoger:
            c = 0.5 * (P.min(0) + P.max(0))
            ext = np.maximum(0.5 * (P.max(0) - P.min(0)), 1e-6)
            P = c + (P - c) * np.maximum(1 - encoger / ext, 0.0)
        V.append(P)
        for p in o.data.polygons:
            Fc.append([i + off for i in p.vertices])
        off += len(P)
    return BVHTree.FromPolygons(np.vstack(V).tolist(), Fc) if V else None


estructura_por_cub = defaultdict(list)
for o in col_walls.all_objects:
    if o.type == "MESH":
        for cub in (SUP, PRIN, INF):
            if o.name.startswith(f"{CUB_EN[cub][:1]}D_"):
                estructura_por_cub[cub].append(o)
rangos_est = {cub: [] for cub in estructura_por_cub}
bvh_est = {cub: bvh_de(v, rangos=rangos_est[cub]) for cub, v in estructura_por_cub.items()}


def objeto_de_cara(cub, i):
    nom = None
    for ini, n_ in rangos_est[cub]:
        if ini > i:
            break
        nom = n_
    return nom


choques_est = defaultdict(set)
cajas_m = []
for ob, cub, sala in MUEBLES:
    b = bvh_de([ob], encoger=0.003)
    if b and bvh_est.get(cub):
        for _, j in b.overlap(bvh_est[cub]):
            choques_est[f"{sala}: {ob.name}"].add(objeto_de_cara(cub, j))
    P = verts_mundo(ob)
    cajas_m.append((ob, P.min(0) + 0.003, P.max(0) - 0.003))
choques_mm = []
for i in range(len(cajas_m)):
    for j in range(i + 1, len(cajas_m)):
        a, b = cajas_m[i], cajas_m[j]
        if np.all(a[1] < b[2]) and np.all(b[1] < a[2]):
            ba, bb = bvh_de([a[0]], 0.003), bvh_de([b[0]], 0.003)
            if ba.overlap(bb):
                choques_mm.append(f"{a[0].name} / {b[0].name}")
informe["verificacion"]["muebles_que_cortan_estructura"] = {k: sorted(v) for k, v in choques_est.items()}
informe["verificacion"]["muebles_que_se_cortan"] = choques_mm

# 5.4 Pasillos laterales libres
invaden = []
for ob, cub, sala in MUEBLES:
    if cub is not PRIN:
        continue
    P = verts_mundo(ob)
    s = m.base_a_doc(m.X_PROA_MUNDO - P[:, 0])
    dentro = ((s >= dist.X_PASILLOS[0] + dist.ZONA_LIBRE_PUERTA_M) & (s <= dist.X_PASILLOS[1] - dist.ZONA_LIBRE_PUERTA_M)
              & (np.abs(P[:, 1]) > e.R_SALAS + 0.002) & (P[:, 2] < Z_TECHO_MAX - 0.01) & (P[:, 2] > Z_SUELO + 0.01))
    if dentro.any():
        invaden.append(ob.name)
informe["verificacion"]["muebles_en_pasillos"] = invaden

# 5.5 Salida de la cubierta superior despejada (hueco más 0.28 m a cada lado, en planta)
ps_ = informe["puerta_superior"]
en_salida = []
for ob, cub, sala in MUEBLES:
    if cub is not SUP:
        continue
    s = m.X_PROA_MUNDO - verts_mundo(ob)[:, 0]
    if s.max() > ps_["s_borde_delantero"] - 0.28 and s.min() < ps_["s_borde_trasero"] + 0.28:
        en_salida.append(ob.name)
informe["verificacion"]["muebles_en_salida_superior"] = en_salida
no_aplicadas = [o.name for o in interior if any(abs(v) > 1e-6 for v in o.rotation_euler)
                or any(abs(v - 1) > 1e-6 for v in o.scale)]
informe["verificacion"]["transformaciones_no_aplicadas"] = no_aplicadas
informe["objetos"] = {"estructura": len([o for o in col_walls.all_objects]), "mobiliario": len(MUEBLES),
                      "caras_totales": sum(len(o.data.polygons) for o in interior)}
informe["colecciones"] = {c.name: [h.name for h in c.children] for c in (col_walls, col_furn)}
log("Verificación", {k: (len(v) if hasattr(v, "__len__") else v) for k, v in informe["verificacion"].items()})

# ===========================================================================
# 5b. Decoración «Made in Heaven»: suelos y paredes con patrón propio
# ===========================================================================
TEX_DECO = RAIZ / "04_Modelo_CAD/modelos/interior/texturas_decoracion"
TEX_DECO.mkdir(parents=True, exist_ok=True)
col_deco = coleccion("AF1_Decoration", sc.collection)
deco_inf = {"objetos": [], "tapizados": {}, "descartes": []}


def imagen_deco(nombre: str, arr: np.ndarray) -> bpy.types.Image:
    """Imagen sRGB (fila 0 abajo) guardada en TEX_DECO y empaquetada en el .blend."""
    h_, w_ = arr.shape[:2]
    im_ = bpy.data.images.new(nombre, w_, h_)
    im_.pixels.foreach_set(np.concatenate([arr, np.ones((h_, w_, 1))], 2).astype(np.float32).ravel())
    im_.filepath_raw = str(TEX_DECO / f"{nombre}.png")
    im_.file_format = "PNG"
    im_.save()
    im_.pack()
    return im_


def material_imagen(nombre: str, im_, escala_m: float | None) -> bpy.types.Material:
    """Material con la imagen proyectada en caja (escala_m: lado de la tesela, m) o por UV (None)."""
    mt = bpy.data.materials.new(nombre)
    mt.use_nodes = True
    nt = mt.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.8
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = im_
    if escala_m:
        tx.projection, tx.projection_blend = "BOX", 0.25
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / escala_m,) * 3
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], tx.inputs["Vector"])
    nt.links.new(tx.outputs["Color"], bsdf.inputs["Base Color"])
    mt.diffuse_color = (*np.asarray(im_.pixels[:4])[:3], 1.0)
    MAT[nombre] = mt
    return mt


im_emblemas = imagen_deco("Deco_Emblemas", pt.emblemas(1024, sobrio=True))
mat_emblemas = material_imagen("Deco_Tapiz_Emblemas", im_emblemas, None)
TESELA_M = 0.30                                   # lado de la tesela de tapicería


def uv_caja(ob, escala: float = TESELA_M, capa: str = "UV_Tapiz"):
    """Capa UV de proyección en caja (m / escala) activa para la vista y el render."""
    me_ = ob.data
    bm_ = bmesh.new()
    bm_.from_mesh(me_)
    uvl_ = bm_.loops.layers.uv.get(capa) or bm_.loops.layers.uv.new(capa)
    for f_ in bm_.faces:
        k_ = int(np.argmax(np.abs(f_.normal)))
        ej = [i_ for i_ in range(3) if i_ != k_]
        for lp in f_.loops:
            co = lp.vert.co + ob.location
            lp[uvl_].uv = (co[ej[0]] / escala, co[ej[1]] / escala)
    bm_.to_mesh(me_)
    bm_.free()
    me_.uv_layers.active = me_.uv_layers[capa]
    me_.uv_layers[capa].active_render = True
for n_, rgb_, kw_ in (("Deco_Oro", (0.83, 0.64, 0.22), {"metal": 0.9, "rug": 0.3}),
                      ("Deco_Purpura", (0.32, 0.10, 0.36), {"rug": 0.5}), ("Deco_Azul", (0.15, 0.21, 0.50), {}),
                      ("Deco_Rojo", (0.88, 0.15, 0.35), {}), ("Deco_Crema", (0.95, 0.91, 0.80), {}),
                      ("Deco_Negro", (0.05, 0.05, 0.07), {}), ("Deco_Blanco", (0.97, 0.97, 0.97), {})):
    material(n_, rgb_, **kw_)

# --- Suelos y paredes ----------------------------------------------------------
# Suelo de cada zona con el color de la clave de las plantas y un motivo tono sobre tono
# (suelos_zonas.py); franjas de puerta y pasillos laterales en moqueta neutra lisa. Emblemas en las
# paredes interiores de la suite, el despacho y la sala de conferencias.
SALAS_PATRON = ("Suite presidencial", "Despacho presidencial", "Sala de conferencias")
TESELA_SUELO_M, TESELA_PARED_M = 1.20, 0.80
deco_inf["patrones"] = {}


def caras_a_material(ob, mt, criterio, conservar=()) -> int:
    """Asigna mt a las caras de ob cuyo centro y normal de mundo cumplen criterio(c, n), salvo las
    que ya llevan un material de `conservar`."""
    me_ = ob.data
    if me_.users > 1:
        ob.data = me_ = me_.copy()
    nombres = [m_.name if m_ else None for m_ in me_.materials]
    if mt.name not in nombres:
        me_.materials.append(mt)
        nombres.append(mt.name)
    i_ = nombres.index(mt.name)
    n_ = 0
    for p_ in me_.polygons:
        if nombres[p_.material_index] in conservar:
            continue
        if criterio(np.array(p_.center) + np.array(ob.location), np.array(p_.normal)):
            p_.material_index = i_
            n_ += 1
    return n_


CUB_SZ = {PRIN: sz.PRINCIPAL, SUP: sz.SUPERIOR, INF: sz.INFERIOR}
CUB_PREF = {"MD": PRIN, "UD": SUP, "LD": INF}
mat_suelo = {}
for tipo_, tz_ in sz.TIPOS.items():
    nom_ = sz.nombre_material(tipo_)
    if tz_.motivo:
        mt_ = material_imagen(nom_, imagen_deco(nom_, pt.tono_sobre_tono(pt.MOTIVOS[tz_.motivo](1024), tz_.color)), None)
    else:
        mt_ = bpy.data.materials.new(nom_)
        mt_.use_nodes = True
        lin_ = (*pt.srgb_a_lineal(pt.hex_a_rgb(tz_.color)), 1.0)
        mt_.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = lin_
        mt_.diffuse_color = lin_
        MAT[nom_] = mt_
    mt_.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.85
    mat_suelo[tipo_] = mt_
# Pasillos laterales: tramos de la cubierta principal con fachada de salas (|y| > R_SALAS)
fachadas_x = [(min(X(t.s0), X(t.s1)), max(X(t.s0), X(t.s1))) for t in TABIQUES
              if t.tipo == "fachada" and t.cubierta is PRIN]
deco_inf["suelos_zonas"] = {"materiales": {sz.nombre_material(k_): {"color": v_.color, "motivo": v_.motivo or "liso"}
                                           for k_, v_ in sz.TIPOS.items()},
                            "neutro": "AF1_Carpet (principal y superior), AF1_Hold_Floor (inferior)",
                            "tesela_m": TESELA_SUELO_M, "caras": {}}
tocados = {}
for suelo_ in [o_ for o_ in col_walls.all_objects if o_.type == "MESH" and re.match(r"^(MD|UD|LD)_Floor", o_.name)]:
    cub_ = CUB_PREF[suelo_.name[:2]]
    bm_ = bmesh.new()
    bm_.from_mesh(suelo_.data)
    planos_ = [((m.X_PROA_MUNDO - s_, 0.0, 0.0), (1.0, 0.0, 0.0)) for s_ in sz.cortes(CUB_SZ[cub_])]
    if cub_ is PRIN:                                        # el patrón no entra en los pasillos laterales
        planos_ += [((0.0, y_c, 0.0), (0.0, 1.0, 0.0)) for y_c in (e.R_SALAS, -e.R_SALAS)]
    for co_, no_ in planos_:
        g_ = bm_.verts[:] + bm_.edges[:] + bm_.faces[:]
        bmesh.ops.bisect_plane(bm_, geom=g_, plane_co=Vector(co_) - suelo_.location, plane_no=Vector(no_))
    bm_.to_mesh(suelo_.data)
    bm_.free()

    def tipo_cara(c, cub_=cub_):
        if cub_ is PRIN and abs(c[1]) > e.R_SALAS and any(a_ < c[0] < b_ for a_, b_ in fachadas_x):
            return None
        z_ = sz.zona_en(CUB_SZ[cub_], m.X_PROA_MUNDO - c[0])
        return z_.tipo if z_ else None
    caras_ = {}
    for tipo_, mt_ in mat_suelo.items():
        n_ = caras_a_material(suelo_, mt_, lambda c, n, t_=tipo_: tipo_cara(c) == t_)
        if n_:
            caras_[sz.nombre_material(tipo_)] = n_
    deco_inf["suelos_zonas"]["caras"][suelo_.name] = caras_
    tocados[suelo_.name] = TESELA_SUELO_M
# Suelos propios de cocinas y aseos: tono de servicio liso
lin_serv = (*pt.srgb_a_lineal(pt.hex_a_rgb(sz.TIPOS["Servicio"].color)), 1.0)
for mt_ in [x_ for x_ in bpy.data.materials if x_.name.split(".")[0] in ("AF1_Gal_Floor", "AF1_Lav_Floor")]:
    b_ = mt_.node_tree.nodes.get("Principled BSDF")
    for l_ in list(b_.inputs["Base Color"].links):
        mt_.node_tree.links.remove(l_)
    b_.inputs["Base Color"].default_value = lin_serv
    mt_.diffuse_color = lin_serv
    deco_inf["suelos_zonas"].setdefault("recoloreados", []).append(mt_.name)
for sala in SALAS_PATRON:
    zn = e.zona(sala, PRIN)
    xa, xb = X(zn.x1), X(zn.x0)                               # popa, proa
    xc = 0.5 * (xa + xb)
    con_fachada = any(t.tipo == "fachada" and sala in t.nombre for t in TABIQUES)
    ylim_ = e.R_SALAS if con_fachada else 9.0
    for ob in col_walls.all_objects:
        if ob.type != "MESH" or not ob.name.startswith("MD_") or ob.name.endswith("_Doors"):   # hojas de madera
            continue
        P_ = verts_mundo(ob)
        a_, b_ = P_.min(0), P_.max(0)
        if b_[0] < xa - 0.2 or a_[0] > xb + 0.2 or b_[2] < Z_SUELO:
            continue
        es_tabique = ("Bulkhead" in ob.name or "Partition" in ob.name or "Facade" in ob.name)
        es_lateral = "Sidewall" in ob.name and not con_fachada
        if not (es_tabique or es_lateral):
            continue

        def mira_dentro(c, n, xa=xa, xb=xb, xc=xc, yl=ylim_, lateral=es_lateral):
            # Las paredes laterales llegan hasta el suelo de la cubierta superior, donde el
            # revestimiento se curva hacia el eje (normal con componente vertical de hasta ≈ 0.6)
            z_max = Z_SUP if lateral else Z_TECHO_NOM
            if not (xa - 0.15 < c[0] < xb + 0.15 and abs(c[1]) < yl + 0.15 and Z_SUELO < c[2] < z_max):
                return False
            if abs(n[0]) > 0.9:
                return n[0] * (xc - c[0]) > 0
            return abs(n[2]) < 0.9 and n[1] * c[1] < 0          # paredes laterales: normal hacia el eje
        n_p = caras_a_material(ob, mat_emblemas, mira_dentro, conservar=("AF1_Window_Bezel",))
        if n_p:
            deco_inf["patrones"][f"pared {sala}: {ob.name}"] = n_p
            tocados[ob.name] = TESELA_PARED_M
for n_, esc_ in tocados.items():
    uv_caja(bpy.data.objects[n_], esc_)


# --- Búsqueda de huecos libres ----------------------------------------------
TODOS = {o.name: o for o in interior}
BB = {n_: (lambda P_: (P_.min(0), P_.max(0)))(verts_mundo(o_)) for n_, o_ in TODOS.items()}
_BVH = {}


def bvh_n(n_):
    if n_ not in _BVH:
        _BVH[n_] = bvh_obj(TODOS[n_])
    return _BVH[n_]


def bvh_caja(lo, hi):
    P_ = [(x_, y_, z_) for x_ in (lo[0], hi[0]) for y_ in (lo[1], hi[1]) for z_ in (lo[2], hi[2])]
    return BVHTree.FromPolygons(P_, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])


def libre(lo, hi, excluir=()) -> bool:
    """La caja [lo, hi] no corta ningún objeto del interior (salvo excluir) ni contiene uno entero."""
    lo, hi = np.asarray(lo), np.asarray(hi)
    bc = None
    for n_, (a_, b_) in BB.items():
        if n_ in excluir or not (np.all(a_ <= hi) and np.all(lo <= b_)):
            continue
        if np.all(a_ >= lo) and np.all(b_ <= hi):
            return False
        bc = bc or bvh_caja(lo, hi)
        if bc.overlap(bvh_n(n_)):
            return False
    return True


def sobre(soporte: str, w: float, d: float, h: float, objetivo, separacion=(), eje_w: int = 0):
    """Punto (x, y, z) de la cara superior plana de `soporte` donde cabe una caja w × d × h libre
    (w a lo largo del eje eje_w), el más cercano a `objetivo` (x, y) y a más de 0.25 m de los
    puntos de `separacion`."""
    lo_, hi_ = BB[soporte]
    bv = bvh_n(soporte)
    if eje_w == 1:
        w, d = d, w
    mejor = None
    for x_ in np.arange(lo_[0] + w / 2 + 0.02, hi_[0] - w / 2 - 0.02 + 1e-9, 0.04):
        for y_ in np.arange(lo_[1] + d / 2 + 0.02, hi_[1] - d / 2 - 0.02 + 1e-9, 0.04):
            if any(np.hypot(x_ - p_[0], y_ - p_[1]) < 0.25 for p_ in separacion):
                continue
            zs = []
            for dx_, dy_ in ((0, 0), (-w / 2, -d / 2), (w / 2, -d / 2), (-w / 2, d / 2), (w / 2, d / 2)):
                h_ = bv.ray_cast(Vector((x_ + dx_, y_ + dy_, hi_[2] + 0.3)), Vector((0, 0, -1)), 3.0)
                if h_[0] is None:
                    break
                zs.append(h_[0].z)
            if len(zs) < 5 or max(zs) - min(zs) > 0.012:
                continue
            z_ = max(zs) + 0.003
            dist_ = np.hypot(x_ - objetivo[0], y_ - objetivo[1])
            if mejor is not None and dist_ >= mejor[0]:
                continue
            if libre((x_ - w / 2, y_ - d / 2, z_), (x_ + w / 2, y_ + d / 2, z_ + h), excluir={soporte}):
                mejor = (dist_, (float(x_), float(y_), float(z_)), (w, d))
    return None if mejor is None else (*mejor[1], *mejor[2])


def registrar_deco(ob, tipo, sala, soporte=None):
    P_ = verts_mundo(ob)
    deco_inf["objetos"].append({"nombre": ob.name, "tipo": tipo, "sala": sala, "soporte": soporte,
                                "s": [round(m.X_PROA_MUNDO - P_[:, 0].max(), 3), round(m.X_PROA_MUNDO - P_[:, 0].min(), 3)],
                                "y": [round(P_[:, 1].min(), 3), round(P_[:, 1].max(), 3)],
                                "z": [round(P_[:, 2].min(), 3), round(P_[:, 2].max(), 3)]})


def lado_alto(soporte: str):
    """Punto (x, y) a 0.45 del centro hacia el borde más alto de la cara superior (cabecero, respaldo)."""
    lo_, hi_ = BB[soporte]
    c_ = 0.5 * (lo_ + hi_)
    mejor = None
    for eje in (0, 1):
        for s_ in (-1, 1):
            p_ = c_.copy()
            p_[eje] = c_[eje] + s_ * 0.45 * (hi_[eje] - lo_[eje])
            zs = []
            for f_ in np.linspace(-0.3, 0.3, 5):
                q_ = p_.copy()
                q_[1 - eje] = c_[1 - eje] + f_ * (hi_[1 - eje] - lo_[1 - eje])
                h_ = bvh_n(soporte).ray_cast(Vector((q_[0], q_[1], hi_[2] + 0.3)), Vector((0, 0, -1)), 3.0)
                zs.append(h_[0].z if h_[0] is not None else -1e9)
            if mejor is None or np.median(zs) > mejor[0]:
                mejor = (float(np.median(zs)), p_[:2].copy())
    return mejor[1]


def deco_modelo(clave: str, nombre: str, x_, y_, z_, giro: float):
    """Instancia del modelo externo `clave` girado `giro` (frente +x en giro 0), apoyado en (x, y, z)."""
    me_ = plantilla(clave).copy()
    me_.name = nombre
    me_.transform(Matrix.Translation(Vector((x_, y_, z_))) @ Matrix.Rotation(giro, 4, "Z"))
    P_ = coords(me_)
    c_ = 0.5 * (P_.min(0) + P_.max(0))
    me_.transform(Matrix.Translation(Vector(-c_)))
    ob = bpy.data.objects.new(nombre, me_)
    ob.location = Vector(c_)
    col_deco.objects.link(ob)
    return ob


# --- Figuras y peluche (modelos de Sketchfab y MMD; licencias en LICENCIAS.md) ----
puntos_deco = []
for clave, soporte, sala, frac, giro in (
        # Mesa de conferencias: en zigzag a lo largo de la mesa, sin dos figuras a la misma estación, cada
        # una mirando a la fila de sillas de enfrente; Made in Heaven en la cabecera, hacia las demás
        ("deco_made_in_heaven", "MD_Conference_Table", "Sala de conferencias", (-0.38, 0.0), 0.0),
        ("deco_dio", "MD_Conference_Table", "Sala de conferencias", (-0.19, -0.26), math.pi / 2),
        ("deco_jonathan", "MD_Conference_Table", "Sala de conferencias", (0.0, 0.26), -math.pi / 2),
        ("deco_abbacchio", "MD_Conference_Table", "Sala de conferencias", (0.19, -0.26), math.pi / 2),
        ("deco_jolyne", "MD_Conference_Table", "Sala de conferencias", (0.38, 0.26), -math.pi / 2),
        ("deco_pucci", "MD_Office_Desk", "Despacho presidencial", (0.3, 0.3), 0.0),
        ("deco_gyro", "MD_Office_Desk", "Despacho presidencial", (-0.3, 0.3), 0.0),
        ("deco_echoes_act3", "MD_Office_Coffee_Table", "Despacho presidencial", (-0.2, 0.0), math.pi),
        ("deco_iggy", "MD_Suite_Ottoman", "Suite presidencial", (0.0, 0.0), math.pi),
        ("deco_fumo_jotaro", "MD_Suite_Bed", "Suite presidencial", None, math.pi)):
    if soporte not in BB:
        deco_inf["descartes"].append(f"{clave}: falta {soporte}")
        continue
    lo_, hi_ = BB[soporte]
    if frac is None:                                          # delante de las almohadas, hacia los pies
        obj_ = lado_alto(soporte)
        obj_ = obj_ + 0.45 * (0.5 * (lo_ + hi_)[:2] - obj_)
    else:
        obj_ = 0.5 * (lo_ + hi_)[:2] + np.array(frac) * (hi_ - lo_)[:2]
    w_, d_, h_ = dim_modelo(clave, giro)
    pos = sobre(soporte, w_, d_, h_ + 0.01, obj_, puntos_deco)
    if pos is None:
        deco_inf["descartes"].append(f"{clave} en {soporte}: sin hueco libre")
        continue
    tipo = "peluche" if "fumo" in clave else "figura"
    n_fig = 1 + sum(o_["tipo"] == tipo for o_ in deco_inf["objetos"])
    ob = deco_modelo(clave, f"Deco_{'Plush' if tipo == 'peluche' else 'Figure'}_{n_fig}", pos[0], pos[1], pos[2], giro)
    puntos_deco.append(pos[:2])
    registrar_deco(ob, tipo, sala, soporte)
    deco_inf["objetos"][-1]["modelo"] = MODELOS[clave][0]

# --- Pósteres en mamparos (imágenes de JoJo, posteres_jojo.py) ------------------
# Cada cara se muestrea en y; las franjas sin puerta, mueble ni estructura forman intervalos y los
# pósteres se reparten por turno entre ellos (reparto_posteres.py), sin repetir imagen.
TAB = {t.nombre: t for t in TABIQUES}
POSTERES = sorted(TEX_DECO.glob("Deco_Poster_*.png"))
TAM_POS = {"vertical": (0.50, 0.75), "apaisado": (0.90, 0.60)}   # ancho, alto del póster enmarcado (m)
E_POS, PASO_POS = 0.02, 0.05
H_COL = max(h for _, h in TAM_POS.values())
im_pos = [bpy.data.images.load(str(r), check_existing=True) for r in POSTERES]
dims_pos = [TAM_POS["apaisado" if im.size[0] > im.size[1] else "vertical"] for im in im_pos]


def despejado(x_, y_, z_, sentido: float, dist: float = 0.5) -> bool:
    """Ningún objeto del interior delante del punto (x_, y_, z_) en dirección ±x hasta `dist` (el póster
    queda a la vista, no detrás de un armario o un monumento)."""
    a_ = np.array((min(x_, x_ + sentido * dist), y_, z_))
    b_ = np.array((max(x_, x_ + sentido * dist), y_, z_))
    for n_, (lo_, hi_) in BB.items():
        if np.all(lo_ <= b_ + 1e-6) and np.all(a_ - 1e-6 <= hi_):
            if bvh_n(n_).ray_cast(Vector((x_, y_, z_)), Vector((sentido, 0.0, 0.0)), dist)[0] is not None:
                return False
    return True


caras_pos = []                                             # (tabique, cara, x_in, x_out, zc, intervalo)
# Primero las caras de la suite presidencial, que reciben las primeras imágenes del reparto
for t_nom, cara in (("MD_Bulkhead_Forward", -1), ("MD_Bulkhead_Suite", 1),
                    ("MD_Bulkhead_21.0", 1), ("MD_Bulkhead_15.4", -1), ("MD_Bulkhead_10.1", -1),
                    ("MD_Partition_Staff", 1), ("MD_Partition_Press", -1), ("UD_Bulkhead_Aft", 1)):
    t = TAB.get(t_nom)
    if t is None:
        deco_inf["descartes"].append(f"pósteres en {t_nom}: tabique inexistente")
        continue
    if t_nom in BB:                                         # cara real del mamparo hacia la sala
        xf = (BB[t_nom][1][0] if cara > 0 else BB[t_nom][0][0]) + cara * 0.003
    else:
        xf = X(t.s0) + cara * (T / 2 + 0.003)              # 3 mm de holgura con el mamparo
    x_in, x_out = sorted((xf, xf + cara * E_POS))
    zc_ = Z0[t.cubierta] + 1.45
    lim = e.R_SALAS - 0.05 if t.cubierta is PRIN else 1.80
    x_res = x_in if cara > 0 else x_out                     # cara trasera del póster, contra el mamparo

    def respaldo(y_c: float) -> bool:
        """El mamparo está detrás del póster en toda su altura (no queda al aire fuera de su anchura)."""
        return t_nom not in BB or all(
            bvh_n(t_nom).ray_cast(Vector((x_res, y_c, z_v)), Vector((-cara, 0.0, 0.0)), 0.03)[0] is not None
            for z_v in (zc_ - H_COL / 2 + 0.02, zc_, zc_ + H_COL / 2 - 0.02))
    ys_ = np.arange(-lim + PASO_POS / 2, lim, PASO_POS)
    ok_ = [not any(abs(y_c - pu.centro) < pu.ancho / 2 + 0.10 + PASO_POS / 2 for pu in t.puertas)
           and respaldo(y_c)
           and libre((x_in, y_c - PASO_POS / 2, zc_ - H_COL / 2), (x_out, y_c + PASO_POS / 2, zc_ + H_COL / 2))
           and all(despejado((x_out if cara > 0 else x_in) + cara * 0.005, y_c, z_v, cara)
                   for z_v in (zc_ - H_COL / 2 + 0.05, zc_, zc_ + H_COL / 2 - 0.05))
           for y_c in ys_]
    for iv in rp.intervalos_desde_muestras(ys_.tolist(), ok_, PASO_POS):
        caras_pos.append((t_nom, cara, x_in, x_out, zc_, iv))
colocados, sobrantes = rp.repartir([c[5] for c in caras_pos], [w for w, _ in dims_pos])
for k in sobrantes:
    deco_inf["descartes"].append(f"póster {POSTERES[k].name}: no cabe en ningún mamparo")
for n_pos, (i_iv, k, y_c) in enumerate(sorted(colocados, key=lambda c: c[1]), start=1):
    t_nom, cara, x_in, x_out, zc_, _ = caras_pos[i_iv]
    ruta_, im_ = POSTERES[k], im_pos[k]
    W_POS, H_POS = dims_pos[k]
    mm_ = Malla(f"Deco_Poster_{n_pos}")
    mm_.caja(x_in, x_out, y_c - W_POS / 2, y_c + W_POS / 2, zc_ - H_POS / 2, zc_ + H_POS / 2, "Deco_Negro")
    ob = mm_.objeto(col_deco)
    im_.pack()
    mt_ = bpy.data.materials.get(ruta_.stem) or material_imagen(ruta_.stem, im_, None)
    me_ = ob.data
    me_.materials.append(mt_)
    bm_ = bmesh.new()
    bm_.from_mesh(me_)
    uvl_ = bm_.loops.layers.uv.new("UVMap")
    xs_ = (x_out if cara > 0 else x_in) + cara * 0.0005
    m_ = 0.025                                           # marco visible
    dy_ = cara * (W_POS / 2 - m_)                        # izquierda del observador: −dy_
    esq = [(xs_, y_c - dy_, zc_ - H_POS / 2 + m_), (xs_, y_c + dy_, zc_ - H_POS / 2 + m_),
           (xs_, y_c + dy_, zc_ + H_POS / 2 - m_), (xs_, y_c - dy_, zc_ + H_POS / 2 - m_)]
    f_ = bm_.faces.new([bm_.verts.new(Vector(q_) - ob.location) for q_ in esq])   # antihorario visto de frente
    f_.material_index = len(me_.materials) - 1
    for lp, uv_ in zip(f_.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        lp[uvl_].uv = uv_
    bm_.to_mesh(me_)
    bm_.free()
    registrar_deco(ob, "póster", t_nom, t_nom)
    deco_inf["objetos"][-1]["imagen"] = ruta_.name
    deco_inf["objetos"][-1]["y_centro_m"] = round(float(y_c), 3)

# --- Bandera de Estados Unidos en la suite presidencial --------------------------
# Mástil de interior con base, remate dorado y bandera desplegada con ondulación suave; textura con las
# proporciones oficiales (bandera_eeuu.py, Orden Ejecutiva 10834). Se busca el hueco libre de la suite
# más cercano al lado izquierdo, a los pies de la cama.
HOIST_B, FLY_B = 0.60, 0.60 * bandera_eeuu.B           # bandera de 0.60 × 1.14 m
R_MASTIL, R_BASE = 0.016, 0.17
z_f = Z0[PRIN]
alto_mastil = min(2.05, Z_TECHO_MAX - z_f - 0.20)
mejor_b = None
for s_p in np.arange(4.4, 7.4, 0.1):
    for y_p in np.r_[np.arange(1.30, 2.01, 0.05), -np.arange(1.30, 2.01, 0.05)]:
        if abs(y_p) + R_BASE > e.R_SALAS - 0.03:
            continue
        for sent in (-1.0, 1.0):                             # la bandera ondea hacia proa (+x) o hacia popa
            x_p = X(s_p)
            xs_ = (x_p - R_BASE, x_p + R_BASE, x_p + sent * (FLY_B + 0.05))
            lo_b = (min(xs_), y_p - R_BASE, z_f + 0.002)
            hi_b = (max(xs_), y_p + R_BASE, z_f + alto_mastil + 0.12)
            if not libre(lo_b, hi_b):
                continue
            d_ = np.hypot(s_p - 4.9, y_p - 1.75)
            if mejor_b is None or d_ < mejor_b[0]:
                mejor_b = (d_, x_p, y_p, sent)
if mejor_b is None:
    deco_inf["descartes"].append("bandera de EE. UU.: sin hueco libre en la suite")
else:
    _, x_p, y_p, sent = mejor_b
    z_top = z_f + alto_mastil
    mm_ = Malla("Deco_Flagpole")
    circ = lambda r_, n_=24: [(r_ * math.cos(2 * math.pi * k / n_), r_ * math.sin(2 * math.pi * k / n_)) for k in range(n_)]  # noqa: E731
    mm_.prisma([(x_p + a_, y_p + b_) for a_, b_ in circ(R_BASE)], "z", z_f + 0.002, z_f + 0.03, "Deco_Oro",
               contorno_fin=[(x_p + a_, y_p + b_) for a_, b_ in circ(R_BASE * 0.55)])
    mm_.tubo([(x_p, y_p, z_f + 0.03), (x_p, y_p, z_top)], R_MASTIL, "Deco_Oro", lados=12)
    mm_.prisma([(x_p + a_, y_p + b_) for a_, b_ in circ(0.03)], "z", z_top, z_top + 0.03, "Deco_Oro",
               contorno_fin=[(x_p + a_, y_p + b_) for a_, b_ in circ(0.012)])
    mm_.prisma([(x_p + a_, y_p + b_) for a_, b_ in circ(0.012)], "z", z_top + 0.03, z_top + 0.11, "Deco_Oro",
               contorno_fin=[(x_p + a_, y_p + b_) for a_, b_ in circ(0.001)])
    ob = mm_.objeto(col_deco)
    registrar_deco(ob, "mástil", "Suite presidencial")
    im_b = imagen_deco("Deco_Flag_US", np.flipud(bandera_eeuu.bandera(400)))
    mt_b = material_imagen("Deco_Flag_US", im_b, None)
    nu_, nv_ = 32, 8
    me_b = bpy.data.meshes.new("Deco_Flag_US")
    U_, V_ = np.meshgrid(np.linspace(0, 1, nu_), np.linspace(0, 1, nv_))
    px_ = x_p + sent * (R_MASTIL + 0.004 + U_ * FLY_B)
    py_ = y_p + 0.05 * np.sin(2 * np.pi * 1.4 * U_ + 0.6 * V_) * np.minimum(1.0, 4.0 * U_)
    pz_ = (z_top - 0.03) - V_ * HOIST_B - 0.04 * U_ ** 2      # caída leve hacia el batiente
    verts_b = np.stack((px_, py_, pz_), -1).reshape(-1, 3)
    caras_b = [(j * nu_ + i, j * nu_ + i + 1, (j + 1) * nu_ + i + 1, (j + 1) * nu_ + i)
               for j in range(nv_ - 1) for i in range(nu_ - 1)]
    me_b.from_pydata(verts_b.tolist(), [], caras_b)
    uv_b = me_b.uv_layers.new(name="UVMap")
    uv_xy = np.stack((U_.ravel(), 1.0 - V_.ravel()), -1)
    uv_b.data.foreach_set("uv", uv_xy[np.array(caras_b).ravel()].ravel())
    me_b.materials.append(mt_b)
    c_b = verts_b.mean(0)
    me_b.transform(Matrix.Translation(Vector(-c_b)))
    ob = bpy.data.objects.new("Deco_Flag_US", me_b)
    ob.location = Vector(c_b)
    col_deco.objects.link(ob)
    registrar_deco(ob, "bandera", "Suite presidencial", "Deco_Flagpole")
    deco_inf["bandera"] = {"s_mastil_m": round(m.X_PROA_MUNDO - x_p, 3), "y_mastil_m": round(float(y_p), 3),
                           "alto_mastil_m": round(alto_mastil, 3), "bandera_m": [HOIST_B, round(FLY_B, 3)],
                           "ondea_hacia": "proa" if sent > 0 else "popa",
                           "fuente": "Executive Order 10834 (1959); 4 U.S.C. §1-2"}

# --- Figura exterior sentada en el borde de ataque del ala izquierda --------------
# Entre el fuselaje y el motor interior; mira hacia proa con las rodillas por delante del borde de ataque
# y las piernas colgando. El asiento se apoya en el punto más alto del extradós bajo los muslos.
DECO_EXTERIOR = set()
FIGURA_EXTERIOR = "deco_trump_sentado"
partes_ala = [o for o in bpy.data.collections["B747_8i_Exterior"].all_objects
              if o.type == "MESH" and o.name.startswith(("wing", "slat", "spoiler", "flap", "fairing"))]
bvh_ala = [bvh_obj(o) for o in partes_ala]


def z_extrados(x_: float, y_: float):
    """Cota del extradós del ala en (x, y) o None si no hay ala."""
    zs = [h_[0].z for bv in bvh_ala
          if (h_ := bv.ray_cast(Vector((x_, y_, 30.0)), Vector((0, 0, -1)), 60.0))[0] is not None]
    return max(zs) if zs else None


def x_borde_ataque(y_: float) -> float:
    for x_ in np.arange(20.0, -10.0, -0.01):
        if z_extrados(x_, y_) is not None:
            return float(x_)
    raise RuntimeError(f"sin ala en y = {y_}")


Y_EXT = 6.7                                                 # m, ala izquierda, entre el fuselaje y el motor 2


def cruces_exterior(ob) -> list[str]:
    """Piezas del exterior del avión que atraviesa el objeto."""
    P_w = verts_mundo(ob)
    bv_f = BVHTree.FromPolygons(P_w.tolist(), [p_.vertices[:] for p_ in ob.data.polygons])
    lo_f, hi_f = P_w.min(0), P_w.max(0)
    out = []
    for o_ in bpy.data.collections["B747_8i_Exterior"].all_objects:
        if o_.type != "MESH":
            continue
        Q_ = verts_mundo(o_)
        if np.all(Q_.min(0) <= hi_f) and np.all(lo_f <= Q_.max(0)) and bv_f.overlap(bvh_obj(o_)):
            out.append(o_.name)
    return out


def colocar_figura_exterior() -> None:
    """Coloca Deco_Figure_Exterior sentada en el borde de ataque del ala izquierda; holguras
    proporcionales al alto de la figura. Si las pantorrillas tocan el borde de ataque, la figura se
    adelanta en pasos de 0.25 m hasta que no atraviesa ninguna pieza del avión."""
    me_t = plantilla(FIGURA_EXTERIOR)
    P_t = coords(me_t)
    espalda = P_t[:, 0] < P_t[:, 0].min() + 0.30 * np.ptp(P_t[:, 0])
    z_asiento = float(P_t[espalda, 2].min())                    # nalgas, en el marco de la plantilla
    alto_t = float(np.ptp(P_t[:, 2]))
    muslo = (P_t[:, 2] >= z_asiento) & (P_t[:, 2] <= z_asiento + 0.15 * alto_t)
    x_rodilla = float(P_t[muslo, 0].max())
    semi_t = 0.25 * float(np.ptp(P_t[:, 1]))                  # media separación de las piernas
    x_le = x_borde_ataque(Y_EXT - semi_t)                       # pierna interior: borde de ataque más adelantado
    for extra in np.arange(0.0, 6.01, 0.25):
        dx_t = x_le + 0.06 * alto_t + extra - x_rodilla
        zs_t = [z_extrados(x_, y_) for x_ in np.linspace(P_t[:, 0].min() + dx_t, x_le - 0.02, 16)
                for y_ in np.linspace(Y_EXT - semi_t, Y_EXT + semi_t, 7)]
        zs_t = [z_ for z_ in zs_t if z_ is not None]
        dz_t = max(zs_t) + 0.005 - z_asiento
        ob = deco_modelo(FIGURA_EXTERIOR, "Deco_Figure_Exterior", dx_t, Y_EXT, dz_t, 0.0)
        cruces = cruces_exterior(ob)
        if not cruces:
            break
        me_ = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(me_)
    DECO_EXTERIOR.add(ob.name)
    registrar_deco(ob, "figura", "Exterior: ala izquierda", "wing")
    deco_inf["objetos"][-1]["modelo"] = MODELOS[FIGURA_EXTERIOR][0]
    P_w = verts_mundo(ob)
    deco_inf["figura_exterior"] = {
        "objeto": ob.name, "y_m": Y_EXT, "x_borde_ataque_m": round(x_le, 3),
        "s_borde_ataque_m": round(m.X_PROA_MUNDO - x_le, 3), "z_asiento_m": round(dz_t + z_asiento, 3),
        "alto_m": round(float(np.ptp(P_w[:, 2])), 3),
        "rodillas_delante_del_borde_m": round(float(x_rodilla + dx_t - x_le), 3),
        "y_figura_m": [round(float(P_w[:, 1].min()), 3), round(float(P_w[:, 1].max()), 3)],
        "z_figura_m": [round(float(P_w[:, 2].min()), 3), round(float(P_w[:, 2].max()), 3)],
        "cruces_con_el_avion": cruces}

if FIGURA_EXTERIOR:
    colocar_figura_exterior()
else:
    deco_inf["descartes"].append("figura exterior desactivada")

# --- Verificación de la decoración -------------------------------------------
deco_objs = [o for o in col_deco.all_objects if o.type == "MESH" and o.name not in DECO_EXTERIOR]
ver_d = {"cortan_estructura_o_muebles": [], "en_pasillos": [], "en_salida_superior": [], "en_huecos_de_puerta": []}
for ob in deco_objs:
    P = verts_mundo(ob)
    c_ = 0.5 * (P.min(0) + P.max(0))
    Pe = c_ + (P - c_) * np.clip(1 - 0.002 / np.maximum(np.abs(P - c_), 1e-9), 0, 1)   # encogida 2 mm
    bv_ = BVHTree.FromPolygons(Pe.tolist(), [p_.vertices[:] for p_ in ob.data.polygons])
    lo_, hi_ = Pe.min(0), Pe.max(0)
    for n_, (a_, b_) in BB.items():
        if np.all(a_ <= hi_) and np.all(lo_ <= b_) and bv_.overlap(bvh_n(n_)):
            ver_d["cortan_estructura_o_muebles"].append(f"{ob.name} / {n_}")
    s = m.base_a_doc(m.X_PROA_MUNDO - P[:, 0])
    if ((s >= dist.X_PASILLOS[0] + dist.ZONA_LIBRE_PUERTA_M) & (s <= dist.X_PASILLOS[1] - dist.ZONA_LIBRE_PUERTA_M)
            & (np.abs(P[:, 1]) > e.R_SALAS + 0.002) & (P[:, 2] < Z_TECHO_MAX - 0.01) & (P[:, 2] > Z_SUELO + 0.01)).any():
        ver_d["en_pasillos"].append(ob.name)
    s_m = m.X_PROA_MUNDO - P[:, 0]
    if P[:, 2].min() > Z_SUP - 0.05 and s_m.max() > informe["puerta_superior"]["s_borde_delantero"] - 0.28 and s_m.min() < informe["puerta_superior"]["s_borde_trasero"] + 0.28:
        ver_d["en_salida_superior"].append(ob.name)
    for t in TABIQUES:
        z0_ = Z0[t.cubierta]
        if not (P[:, 2].min() < z0_ + 2.0 and P[:, 2].max() > z0_):
            continue
        for pu in t.puertas:
            if t.tipo == "mamparo":
                x0_, x1_ = X(t.s0) - 0.5, X(t.s0) + 0.5
                y0_, y1_ = pu.centro - pu.ancho / 2, pu.centro + pu.ancho / 2
            else:
                x0_, x1_ = X(pu.centro) - pu.ancho / 2, X(pu.centro) + pu.ancho / 2
                y0_, y1_ = t.y0 - 0.5, t.y0 + 0.5
            if P[:, 0].max() > x0_ and P[:, 0].min() < x1_ and P[:, 1].max() > y0_ and P[:, 1].min() < y1_:
                ver_d["en_huecos_de_puerta"].append(f"{ob.name} / {t.nombre}")
    for xd in X_PUERTAS:
        if P[:, 0].max() > xd - 0.8 and P[:, 0].min() < xd + 0.8 and np.abs(P[:, 1]).max() > e.R_SALAS:
            ver_d["en_huecos_de_puerta"].append(f"{ob.name} / puerta exterior")
deco_inf["verificacion"] = ver_d
informe["decoracion"] = deco_inf
log("Decoración", {"objetos": len(deco_objs), "tapizados": len(deco_inf["tapizados"]),
                   "descartes": deco_inf["descartes"], **{k_: len(v_) for k_, v_ in ver_d.items()}})

# ===========================================================================
# 6. Librea: ventanas y puertas pintadas en sus estaciones reales
# ===========================================================================
def piel_uv():
    """Árbol BVH de la piel y, por triángulo, las UV de sus tres vértices."""
    V, F, UV = [], [], []
    for n_ in PIEL:
        o_ = bpy.data.objects.get(n_)
        if o_ is None or not o_.data.uv_layers.active:
            continue
        me_ = o_.data
        me_.calc_loop_triangles()
        uvd = me_.uv_layers.active.data
        off = len(V)
        V += [o_.matrix_world @ v.co for v in me_.vertices]
        for tr in me_.loop_triangles:
            F.append([off + i for i in tr.vertices])
            UV.append([tuple(uvd[li].uv) for li in tr.loops])
    return BVHTree.FromPolygons(V, F), V, F, np.array(UV)


ARBOL_UV, V_UV, F_UV, T_UV = piel_uv()
V_NP, F_NP = np.array([tuple(v) for v in V_UV]), np.array(F_UV)


def uv_de(x, z, lado) -> np.ndarray:
    """UV de la piel en los puntos (x, z) vistos desde el eje hacia el costado `lado`; NaN si no hay piel."""
    out = np.full((len(x), 2), np.nan)
    d_ = Vector((0.0, float(lado), 0.0))
    idx, pts, tri = [], [], []
    for i, (xi, zi) in enumerate(zip(x, z)):
        h_ = ARBOL_UV.ray_cast(Vector((xi, 0.0, zi)), d_, 9.0)
        if h_[0] is not None:
            idx.append(i)
            pts.append(tuple(h_[0]))
            tri.append(h_[2])
    if not idx:
        return out
    tri = np.array(tri)
    A, B, C = (V_NP[F_NP[tri, k]] for k in range(3))
    p_ = np.array(pts) - C                                           # coordenadas baricéntricas
    e1, e2 = A - C, B - C
    d11, d12, d22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
    r1, r2 = (p_ * e1).sum(1), (p_ * e2).sum(1)
    det = d11 * d22 - d12 ** 2
    w1, w2 = (d22 * r1 - d12 * r2) / det, (d11 * r2 - d12 * r1) / det
    out[idx] = (w1[:, None] * T_UV[tri, 0] + w2[:, None] * T_UV[tri, 1]
                + (1 - w1 - w2)[:, None] * T_UV[tri, 2])
    return out


img_fuente = bpy.data.images.load(str(LIBREA), check_existing=True)
W_TEX = 4096
img_fuente.scale(W_TEX, W_TEX)
TEX = np.array(img_fuente.pixels[:], dtype=np.float32).reshape(W_TEX, W_TEX, 4)
CAPA = np.zeros_like(TEX)
paso_m = 0.004
lib = {"fuente": LIBREA.name, "textura": LIBREA_ABERTURAS.name, "capa_editable": CAPA_ABERTURAS.name,
       "resolucion_px": W_TEX, "ventana_exterior_m": la.VENTANA_EXT[:2], "puertas": [], "ventanas": {}}


def pintar(xz, lado, color, radio_px=0) -> int:
    uv = uv_de(xz[:, 0], xz[:, 1], lado)
    ok = ~np.isnan(uv[:, 0])
    for capa_ in (TEX, CAPA):
        la.estampar(capa_, uv[ok], color, radio_px)
    return int(ok.sum())


def pintar_puerta(nombre, x0, x1, z0, z1, lado):
    P = la.muestras_contorno(x0, x1, z0, z1, 0.12, la.ANCHO_JUNTA, paso_m)
    pintar(P, lado, la.COLOR_JUNTA)
    lib["puertas"].append({"nombre": nombre, "lado": "babor" if lado > 0 else "estribor",
                           "s_delantero": round(m.X_PROA_MUNDO - x1, 3), "s_trasero": round(m.X_PROA_MUNDO - x0, 3),
                           "z_umbral": round(z0, 3), "z_dintel": round(z1, 3)})


ps_ = informe["puerta_superior"]
SEMI_PUERTA = e.ANCHO_PUERTA_EXT / 2 + 0.005
for lado in (1, -1):
    for k_, xd in enumerate(X_PUERTAS):
        pintar_puerta(f"Puerta {k_ + 1}", xd - SEMI_PUERTA, xd + SEMI_PUERTA, Z_SUELO, Z_SUELO + e.ALTO_PUERTA_EXT + 0.01, lado)
    pintar_puerta("Salida de la cubierta superior", m.X_PROA_MUNDO - ps_["s_borde_trasero_interior"],
                  m.X_PROA_MUNDO - ps_["s_borde_delantero_interior"], Z_SUP + ps_["umbral_sobre_suelo_superior"][1],
                  Z_SUP + ps_["dintel_sobre_suelo_superior"][0], lado)
# Puertas de carga y de granel (estribor): borde libre de su panel en la piel
for n_, rotulo in (("cargo1", "Carga delantera"), ("cargo2", "Carga trasera"), ("cargo3", "Granel")):
    o_ = bpy.data.objects.get(n_)
    if o_ is None:
        continue
    me_ = o_.data
    uvd = me_.uv_layers.active.data
    cuenta = defaultdict(list)
    for poly in me_.polygons:
        for li in poly.loop_indices:
            lo = me_.loops[li]
            cuenta[tuple(sorted(me_.edges[lo.edge_index].vertices))].append(li)
    for (va, vb), lis in cuenta.items():
        if len(lis) != 1:
            continue
        li = lis[0]
        poly_ = next(p_ for p_ in me_.polygons if p_.loop_start <= li < p_.loop_start + p_.loop_total)
        sig = poly_.loop_start + (li - poly_.loop_start + 1) % poly_.loop_total
        ua, ub = np.array(uvd[li].uv), np.array(uvd[sig].uv)
        t_ = np.linspace(0, 1, 40)[:, None]
        for capa_ in (TEX, CAPA):
            la.estampar(capa_, ua + t_ * (ub - ua), la.COLOR_JUNTA, 1)
    P = np.array([tuple(o_.matrix_world @ v.co) for v in me_.vertices])
    lib["puertas"].append({"nombre": rotulo, "lado": "estribor" if P[:, 1].mean() < 0 else "babor",
                           "s_delantero": round(m.X_PROA_MUNDO - P[:, 0].max(), 3),
                           "s_trasero": round(m.X_PROA_MUNDO - P[:, 0].min(), 3),
                           "z_umbral": round(P[:, 2].min(), 3), "z_dintel": round(P[:, 2].max(), 3)})

# Ventanas: las de la textura base estiradas; la fila superior se prolonga hasta s = 26.2 m (fig. 2.7.1
# del ACAP) con el paso del modelo. Se omiten las que pisarían el contorno de una puerta.
PV, MV = la.muestras_ventana(*la.VENTANA_EXT[:2], la.VENTANA_EXT[2], la.MARCO_VENTANA, paso_m)
S_FIN_SUPERIOR = 26.2
paso_vent = m.PASO_VENTANA_BASE * KX
x_sup_iz = la.completar_fila(np.array(vent["superior_izquierdo"]["x"]) * KX, 22.0, S_FIN_SUPERIOR, paso_vent,
                             m.X_PROA_MUNDO)
for cub, lado, fila in ((PRIN, 1, "principal_izquierdo"), (PRIN, -1, "principal_derecho"),
                        (SUP, 1, "superior_izquierdo"), (SUP, -1, "superior_derecho")):
    zv = Z_VENT if cub is PRIN else Z_VENT_SUP
    xs = np.array(vent[fila]["x"]) * KX if cub is PRIN else np.array(x_sup_iz)   # fila superior simétrica
    if cub is PRIN:
        x_pu, semi = X_PUERTAS, SEMI_PUERTA
    else:
        x_pu = [m.X_PROA_MUNDO - ps_["s_centro"]]
        semi = 0.5 * (ps_["s_borde_trasero_interior"] - ps_["s_borde_delantero_interior"])
    reg = {"cabina": [], "ventanilla_de_puerta": [], "sin_hueco_interior": [], "omitida_por_puerta": [],
           "sin_piel": []}
    for xw in xs:
        cls = la.clasificar_ventana(float(xw), x_pu, semi, la.VENTANA_EXT[0] / 2 + la.MARCO_VENTANA)
        s_w = round(float(m.X_PROA_MUNDO - xw), 3)
        if cls == "tapada":
            reg["omitida_por_puerta"].append(s_w)
            continue
        xz = PV + np.array((xw, zv))
        if np.isnan(uv_de([xw], [zv], lado)[0, 0]):
            reg["sin_piel"].append(s_w)
            continue
        pintar(xz[MV], lado, la.COLOR_MARCO)
        pintar(xz[~MV], lado, la.COLOR_CRISTAL)
        clave = ("ventanilla_de_puerta" if cls == "puerta" else
                 "cabina" if any(abs(xw - xi) < 0.01 for xi in VENT_INT[(cub, lado)]) else "sin_hueco_interior")
        reg[clave].append(s_w)
    lib["ventanas"][fila] = {k_: sorted(v_) for k_, v_ in reg.items()}
# Comprobación: ninguna ventana pintada dentro de una puerta salvo las ventanillas de su hoja
pisadas = []
for fila, reg in lib["ventanas"].items():
    for s_w in reg["cabina"] + reg["sin_hueco_interior"]:
        for pu in lib["puertas"]:
            if pu["s_delantero"] - 0.12 < s_w < pu["s_trasero"] + 0.12 and (pu["lado"] == "babor") == ("izquierdo" in fila):
                if fila.startswith("superior") == pu["nombre"].startswith("Salida") and not pu["nombre"].startswith(("Carga", "Granel")):
                    pisadas.append((fila, s_w, pu["nombre"]))
lib["ventanas_dentro_de_puertas"] = pisadas
informe["librea"] = lib
img_out = bpy.data.images.new("texture_made_in_heaven_aberturas", W_TEX, W_TEX, alpha=True)
img_out.pixels.foreach_set(TEX.ravel())
img_out.filepath_raw = str(LIBREA_ABERTURAS)
img_out.file_format = "PNG"
img_out.save()
capa_img = bpy.data.images.new("aberturas_librea", W_TEX, W_TEX, alpha=True)
capa_img.pixels.foreach_set(CAPA.ravel())
capa_img.filepath_raw = str(CAPA_ABERTURAS)
capa_img.file_format = "PNG"
capa_img.save()
bpy.data.images.remove(capa_img)
bpy.data.images.remove(img_fuente)
img_out.source = "FILE"
img_out.filepath = str(LIBREA_ABERTURAS)
img_out.reload()
cambiados = set()
for mt in bpy.data.materials:
    if mt.node_tree:
        for nd in mt.node_tree.nodes:
            if nd.type == "TEX_IMAGE" and nd.image and Path(nd.image.filepath.replace("\\", "/")).name == "texture_0.jpg":
                nd.image = img_out
                cambiados.add(mt.name)
lib["materiales_con_librea"] = sorted(cambiados)
log("Librea", {k_: len(v_) if hasattr(v_, "__len__") else v_ for k_, v_ in lib.items()})

# ===========================================================================
# 7. Radomo dorsal SATCOM (exterior, colección propia)
# ===========================================================================
_V, _F, _off = [], [], 0
for _n in PIEL:
    _o = bpy.data.objects.get(_n)
    if _o is None:
        continue
    _V += [_o.matrix_world @ v.co for v in _o.data.vertices]
    _F += [[i + _off for i in p.vertices] for p in _o.data.polygons]
    _off += len(_o.data.vertices)
bvh_piel = BVHTree.FromPolygons(_V, _F)


def z_piel_sup(x: float, y: float) -> float:
    """Cota de la cara exterior superior de la piel en (x, y), por rayo vertical desde arriba."""
    hit = bvh_piel.ray_cast(Vector((x, y, 40.0)), Vector((0.0, 0.0, -1.0)), 80.0)[0]
    if hit is None:
        raise RuntimeError(f"sin piel en x={x:.2f}, y={y:.2f}")
    return float(hit.z)


x_proa_r, x_popa_r = X(rd.S_DOC[0]), X(rd.S_DOC[1])
N_U = 61
anillos = []
for u_ in np.linspace(0.0, 1.0, N_U):
    x_ = x_proa_r + u_ * (x_popa_r - x_proa_r)
    f_ = max(float(rd.perfil(u_)), 1e-4)
    anillos.append([(x_, y_, z_) for y_, z_ in rd.seccion(f_, lambda y, x_=x_: z_piel_sup(x_, y))])
n_r = len(anillos[0])
verts_r = [v_ for a_ in anillos for v_ in a_]
caras_r = [(k_ * n_r + j_, k_ * n_r + (j_ + 1) % n_r, (k_ + 1) * n_r + (j_ + 1) % n_r, (k_ + 1) * n_r + j_)
           for k_ in range(N_U - 1) for j_ in range(n_r)]
me_r = bpy.data.meshes.new("SATCOM_Radome_Dorsal")
me_r.from_pydata(verts_r, [], caras_r)
bm_ = bmesh.new()
bm_.from_mesh(me_r)
bmesh.ops.remove_doubles(bm_, verts=bm_.verts[:], dist=1e-4)          # puntas de proa y popa
bmesh.ops.recalc_face_normals(bm_, faces=bm_.faces[:])
bm_.to_mesh(me_r)
bm_.free()
for p_ in me_r.polygons:
    p_.use_smooth = True
col_ext = coleccion("AF1_Exterior_Antennas", bpy.data.collections["B747_8i_Exterior"])   # exterior para los renders
ob_r = bpy.data.objects.new("SATCOM_Radome_Dorsal", me_r)
col_ext.objects.link(ob_r)
mt_r = bpy.data.materials.new("AF1_Radome_Paint")
mt_r.use_nodes = True
b_r = mt_r.node_tree.nodes.get("Principled BSDF")
b_r.inputs["Base Color"].default_value = (0.86, 0.86, 0.86, 1.0)                # blanco de la librea
b_r.inputs["Roughness"].default_value = 0.35
mt_r.diffuse_color = (0.86, 0.86, 0.86, 1.0)
me_r.materials.append(mt_r)
P_r = np.array(verts_r)
z_piel_eje = [z_piel_sup(x_, 0.0) for x_ in np.linspace(x_proa_r, x_popa_r, 21)]
informe["radomo_satcom"] = {
    "objeto": ob_r.name, "coleccion": col_ext.name,
    "s_documento_m": list(rd.S_DOC),
    "s_modelo_m": [round(m.X_PROA_MUNDO - x_proa_r, 3), round(m.X_PROA_MUNDO - x_popa_r, 3)],
    "longitud_m": round(x_proa_r - x_popa_r, 3), "anchura_m": rd.ANCHO_M, "altura_sobre_piel_m": rd.ALTO_M,
    "espesor_maximo_en": rd.U_MAX,
    "caja_mundo": {"min": [round(float(v_), 3) for v_ in P_r.min(0)], "max": [round(float(v_), 3) for v_ in P_r.max(0)]},
    "z_piel_en_el_eje_m": [round(min(z_piel_eje), 3), round(max(z_piel_eje), 3)],
    "hipotesis": "cotas de diseño conceptual; referencia de terminal comercial Ku/Ka: Viasat GAT-5530",
}
log("Radomo SATCOM", informe["radomo_satcom"])

# --- 7b. Antenas de misión: terminales SATCOM, palas VHF/UHF y sonda HF ------------------------
mt_ant = bpy.data.materials.new("AF1_Antenna_Grey")
mt_ant.use_nodes = True
mt_ant.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.55, 0.56, 0.57, 1.0)
mt_ant.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.85
mt_ant.diffuse_color = (0.55, 0.56, 0.57, 1.0)


def objeto_antena(nombre: str, bm_, mt_) -> bpy.types.Object:
    """Objeto de malla en AF1_Exterior_Antennas a partir de un bmesh en coordenadas de mundo."""
    me_ = bpy.data.meshes.new(nombre)
    bm_.to_mesh(me_)
    bm_.free()
    me_.materials.append(mt_)
    ob_ = bpy.data.objects.new(nombre, me_)
    col_ext.objects.link(ob_)
    return ob_


def no_variedad(ob_) -> int:
    """Aristas que no comparten exactamente dos caras (0 = sólido cerrado, sin caras sueltas)."""
    bm_ = bmesh.new()
    bm_.from_mesh(ob_.data)
    n_ = sum(1 for e_ in bm_.edges if not e_.is_manifold)
    bm_.free()
    return n_


def entrada_antena(ob_, tipo: str) -> dict:
    P_ = np.array([tuple(ob_.matrix_world @ v_.co) for v_ in ob_.data.vertices])
    s_ = sorted(float(m.base_a_doc(m.X_PROA_MUNDO - x_)) for x_ in (P_[:, 0].min(), P_[:, 0].max()))
    return {"nombre": ob_.name, "tipo": tipo, "s_documento_m": [round(s_[0], 3), round(s_[1], 3)],
            "x_m": [round(float(P_[:, 0].min()), 3), round(float(P_[:, 0].max()), 3)],
            "y_m": [round(float(P_[:, 1].min()), 3), round(float(P_[:, 1].max()), 3)],
            "z_m": [round(float(P_[:, 2].min()), 3), round(float(P_[:, 2].max()), 3)],
            "aristas_no_variedad": no_variedad(ob_)}


antenas_inf = []
bvh_radomo = bvh_obj(ob_r)
# Terminales SATCOM en tándem dentro del radomo (mismo reparto lineal en x que su malla)
for t_ in am.TERMINALES:
    u_ = am.u_radomo(t_.s_doc)
    xc_ = x_proa_r + u_ * (x_popa_r - x_proa_r)
    zs_ = z_piel_sup(xc_, 0.0)
    a_ = math.radians(t_.inclinacion_deg)
    bm_ = bmesh.new()
    alto_ped = t_.pedestal_alto + 0.02                              # 0.02 m empotrado en la piel
    bmesh.ops.create_cone(bm_, cap_ends=True, segments=24, radius1=t_.pedestal_radio, radius2=t_.pedestal_radio,
                          depth=alto_ped, matrix=Matrix.Translation((xc_, 0.0, zs_ - 0.02 + alto_ped / 2)))
    c_h = t_.pedestal_alto + 0.5 * t_.largo * math.sin(a_) + t_.espesor
    giro = Matrix.Rotation(-a_, 4, "Y")                              # borde de proa más alto
    centro = Matrix.Translation((xc_, 0.0, zs_ + c_h - 0.5 * t_.espesor * math.cos(a_)))
    if t_.tipo == "plato":
        bmesh.ops.create_cone(bm_, cap_ends=True, segments=48, radius1=0.5 * t_.largo, radius2=0.5 * t_.largo,
                              depth=t_.espesor, matrix=centro @ giro)
    else:
        g_ = bmesh.ops.create_cube(bm_, size=1.0, matrix=centro @ giro @ Matrix.Diagonal((t_.largo, t_.ancho, t_.espesor, 1.0)))
    ob_t = objeto_antena(t_.nombre, bm_, mt_ant)
    hol_ = []
    for v_ in ob_t.data.vertices:
        hit_ = bvh_radomo.ray_cast(Vector(v_.co), Vector((0.0, 0.0, 1.0)), 2.0)
        hol_.append(hit_[3] if hit_[0] is not None else -1.0)
    ent_ = entrada_antena(ob_t, "terminal SATCOM " + ("protegido AEHF" if "AEHF" in t_.nombre else "Ku/Ka"))
    ent_.update({"holgura_min_al_radomo_m": round(min(hol_), 3), "cota_hipotesis": {
        "antena": t_.tipo, "largo_m": t_.largo, "ancho_m": t_.ancho, "inclinacion_deg": t_.inclinacion_deg,
        "pedestal_alto_m": t_.pedestal_alto}})
    antenas_inf.append(ent_)

# Palas VHF/UHF: islas del objeto «rakes», separadas en objetos propios
rk_ = bpy.data.objects.get("rakes")
palas_inf = {"eliminadas": [], "no_reconocidas": []}
if rk_ is not None:
    bm0 = bmesh.new()
    bm0.from_mesh(rk_.data)
    bm0.transform(rk_.matrix_world)
    bm0.verts.ensure_lookup_table()
    vistos, islas = set(), []
    for v0 in bm0.verts:
        if v0.index in vistos:
            continue
        pila, isla = [v0], set()
        vistos.add(v0.index)
        while pila:
            a0 = pila.pop()
            isla.add(a0.index)
            for e0 in a0.link_edges:
                b0 = e0.other_vert(a0)
                if b0.index not in vistos:
                    vistos.add(b0.index)
                    pila.append(b0)
        islas.append(isla)
    for isla in islas:
        s_proa = m.X_PROA_MUNDO - max(bm0.verts[i_].co.x for i_ in isla)
        ok_, nombre_ = am.pala_de(s_proa)
        if not ok_:
            palas_inf["no_reconocidas"].append(round(s_proa, 2))
            continue
        if nombre_ is None:
            palas_inf["eliminadas"].append(round(s_proa, 2))
            continue
        bm_ = bm0.copy()
        bm_.verts.ensure_lookup_table()
        bmesh.ops.delete(bm_, geom=[v_ for v_ in bm_.verts if v_.index not in isla], context="VERTS")
        ob_p = objeto_antena(nombre_, bm_, mt_r)
        antenas_inf.append(entrada_antena(ob_p, "pala " + ("VHF" if "VHF" in nombre_ else "UHF")))
    bm0.free()
    bpy.data.objects.remove(rk_)
palas_inf["no_reconocidas"] and informe["avisos"].append(f"islas de «rakes» no reconocidas: {palas_inf['no_reconocidas']}")

# Sonda HF en el borde de ataque del estabilizador vertical
vs_ = bpy.data.objects["vstab"]
PV = np.array([tuple(vs_.matrix_world @ v_.co) for v_ in vs_.data.vertices])
z_hf = PV[:, 2].max() - am.HF["bajo_extremo_m"]
banda = PV[(np.abs(PV[:, 2] - z_hf) < 0.10) & (np.abs(PV[:, 1]) < 0.5)]
x_ba = float(banda[:, 0].max())                                      # borde de ataque (proa en +x)
L_hf, r_hf = am.HF["largo_m"], am.HF["radio_m"]
bm_ = bmesh.new()
eje_x = Matrix.Rotation(math.pi / 2, 4, "Y")                         # eje del cilindro según +x
bmesh.ops.create_cone(bm_, cap_ends=True, segments=16, radius1=r_hf, radius2=r_hf, depth=L_hf - 0.2,
                      matrix=Matrix.Translation((x_ba - 0.10 + (L_hf - 0.2) / 2, 0.0, z_hf)) @ eje_x)
bmesh.ops.create_cone(bm_, cap_ends=True, segments=16, radius1=r_hf, radius2=0.004, depth=0.2,
                      matrix=Matrix.Translation((x_ba - 0.10 + L_hf - 0.1, 0.0, z_hf)) @ eje_x)
ob_hf = objeto_antena(am.HF["nombre"], bm_, mt_ant)
ent_ = entrada_antena(ob_hf, "sonda HF")
ent_["cota_hipotesis"] = {"largo_m": L_hf, "radio_m": r_hf, "empotrada_en_el_borde_de_ataque_m": 0.10,
                          "bajo_extremo_del_estabilizador_m": am.HF["bajo_extremo_m"]}
antenas_inf.append(ent_)
informe["antenas"] = antenas_inf
informe["antenas_palas_rakes"] = palas_inf
log("Antenas", [(a_["nombre"], a_["s_documento_m"], a_.get("holgura_min_al_radomo_m"), a_["aristas_no_variedad"])
                for a_ in antenas_inf], palas_inf)

for im in bpy.data.images:
    ruta_im = Path(bpy.path.abspath(im.filepath)) if im.filepath else None
    if ruta_im and EXTERNOS in ruta_im.parents and ruta_im.exists() and not im.packed_file:
        im.pack()
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_as_mainfile(filepath=str(SALIDA))
INFORME.write_text(json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")
log("Guardado", SALIDA)
