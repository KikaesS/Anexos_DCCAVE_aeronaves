"""Vistas de la propuesta de interior a partir del modelo ensamblado en Blender.

Abre 04_Modelo_CAD/modelos/interior/AF1_747-8i_interior_simplificado.blend (muebles como prismas) sin modificarlo y genera, con el motor
Workbench y estilo de maqueta blanca, las vistas que usa la lámina de la propuesta:

- plantas de las tres cubiertas, cortadas por un plano horizontal (clip de cámara);
- sección longitudinal por el plano de simetría;
- secciones transversales en las salas de conferencias, estado mayor y descanso;
- dos axonometrías con techo y costado de babor retirados.

Cada vista se guarda en PNG con fondo transparente y se registra en vistas.json con
su encuadre en coordenadas de estación del modelo (s, m desde la proa) y altura o
semianchura, para superponer anotaciones sin calibrar a mano.

Uso (no guarda el .blend):
    blender -b 04_Modelo_CAD/modelos/interior/AF1_747-8i_interior_simplificado.blend --python 04_Modelo_CAD/codigo/cabina/render_propuesta_blender.py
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

import bpy
import numpy as np
from mathutils import Matrix, Vector

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))

import af1_montaje as am  # noqa: E402
from piezas_lamina import omitir  # noqa: E402

SALIDA = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "render"
PX_M = 110                         # resolución de plantas y secciones (px por metro)
S_RANGO = (0.0, 68.0)              # encuadre longitudinal común (estación base)
X_PROA = am.X_PROA_MUNDO

Z_SUELO = {"superior": 2.85, "principal": 0.275, "inferior": -1.80}
Z_CORTE = {"superior": 4.20, "principal": 1.75, "inferior": -0.45}

PIEL = ("fuselage", "cargo1", "cargo2", "cargo3",
        "noseDoorL1", "noseDoorL2", "noseDoorR1", "noseDoorR2")

# Colores de maqueta (RGB lineal aproximado)
C_SUELO = (0.90, 0.88, 0.85)
C_TECHO = (0.92, 0.92, 0.92)
C_MUEBLE = (0.97, 0.97, 0.97)
C_VIDRIO = (0.62, 0.72, 0.78)
C_PIEL = (0.80, 0.81, 0.83)
C_PUERTA = (0.70, 0.70, 0.70)
C_MURO_CORTE = (0.12, 0.12, 0.12)
C_MURO_ALZADO = (0.83, 0.83, 0.83)


def x_de_s(s: float) -> float:
    return X_PROA - s


def s_doc_a_x(s_doc: float) -> float:
    return x_de_s(float(am.doc_a_base(s_doc)))


# ---------------------------------------------------------------------------
# Clasificación de objetos
# ---------------------------------------------------------------------------
def objetos_de(nombre_col: str) -> list[bpy.types.Object]:
    col = bpy.data.collections.get(nombre_col)
    return list(col.all_objects) if col else []


CUBIERTA_COL = {
    "superior": ("Walls_Upper_deck", "Furniture_Upper_deck"),
    "principal": ("Walls_Main_deck", "Furniture_Main_deck"),
    "inferior": ("Walls_Lower_deck", "Furniture_Lower_deck"),
}


def categoria(o: bpy.types.Object) -> str:
    n = o.name
    if n in PIEL:
        return "piel"
    if any(o.name in {x.name for x in objetos_de(c)} for c in ("AF1_Furniture",)):
        return "mueble"
    if "Floor" in n:
        return "suelo"
    if "Ceiling" in n:
        return "techo"
    if "Glass" in n:
        return "vidrio"
    if "Door" in n or "Hatch" in n:
        return "puerta"
    if "Stair" in n or "Ladder" in n or "Balustrade" in n:
        return "escalera"
    return "muro"


def preparar_categorias() -> dict[str, list[bpy.types.Object]]:
    muebles = {o.name for o in objetos_de("AF1_Furniture")}
    cats: dict[str, list] = {}
    for o in bpy.context.scene.objects:
        if o.type != "MESH":
            continue
        if o.name in muebles:
            c = "mueble"
        else:
            c = categoria(o)
        cats.setdefault(c, []).append(o)
    return cats


def aplicar_colores(cats, muro_cortado: bool) -> None:
    color = {
        "suelo": C_SUELO, "techo": C_TECHO, "mueble": C_MUEBLE, "vidrio": C_VIDRIO,
        "piel": C_PIEL, "puerta": C_PUERTA, "escalera": C_MUEBLE,
        "muro": C_MURO_CORTE if muro_cortado else C_MURO_ALZADO,
    }
    for c, objs in cats.items():
        rgb = color.get(c, C_MURO_ALZADO)
        for o in objs:
            o.color = (*rgb, 1.0)


def mostrar(visibles: set[str]) -> None:
    for o in bpy.context.scene.objects:
        o.hide_render = o.name not in visibles


def nombres(*cols: str) -> set[str]:
    out: set[str] = set()
    for c in cols:
        out |= {o.name for o in objetos_de(c)}
    return out


# ---------------------------------------------------------------------------
# Escena y cámara
# ---------------------------------------------------------------------------
def configurar_escena() -> bpy.types.Object:
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.resolution_percentage = 100
    sc.display.render_aa = "16"
    sc.view_settings.view_transform = "Standard"
    sh = sc.display.shading
    ajustes = {
        sh: {"light": "STUDIO", "color_type": "OBJECT", "show_shadows": True,
             "show_shadow": True, "shadow_intensity": 0.35, "show_cavity": True,
             "cavity_type": "BOTH", "curvature_ridge_factor": 0.6,
             "curvature_valley_factor": 0.8, "show_object_outline": True,
             "object_outline_color": (0.08, 0.08, 0.08), "show_specular_highlight": False},
        sc.display: {"light_direction": (0.35, -0.45, 0.82), "shadow_shift": 0.1,
                     "shadow_focus": 0.4},
    }
    for destino, valores in ajustes.items():
        for attr, val in valores.items():
            if hasattr(destino, attr):
                setattr(destino, attr, val)

    cam_data = bpy.data.cameras.new("Cam_Propuesta")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("Cam_Propuesta", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return cam


def orientar(cam, origen: Vector, derecha: Vector, arriba: Vector) -> None:
    derecha, arriba = derecha.normalized(), arriba.normalized()
    atras = derecha.cross(arriba).normalized()
    rot = Matrix((derecha, arriba, atras)).transposed()
    cam.matrix_world = Matrix.Translation(origen) @ rot.to_4x4()


def sombras(activas: bool) -> None:
    """Las sombras de Workbench ignoran el clip de cámara: solo en axonometrías."""
    sh = bpy.context.scene.display.shading
    sh.show_shadows = activas
    # Plantas y secciones en color plano (dibujo técnico); axonometrías con luz de estudio
    sh.light = "STUDIO" if activas else "FLAT"


# ---------------------------------------------------------------------------
# Líneas de corte: intersección de las mallas visibles con el plano de la vista
# ---------------------------------------------------------------------------
def _cortar(o, normal: np.ndarray, d0: float) -> np.ndarray:
    """Segmentos (n, 2, 3) de la intersección de la malla con el plano normal·p = d0."""
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    try:
        me.calc_loop_triangles()
        nv, nt = len(me.vertices), len(me.loop_triangles)
        if nt == 0:
            return np.zeros((0, 2, 3))
        co = np.empty(nv * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mw = np.array(o.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        tri = np.empty(nt * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", tri)
        tri = tri.reshape(-1, 3)
    finally:
        oe.to_mesh_clear()
    dist = co @ normal - d0
    dt = dist[tri]
    cruza = (dt.min(axis=1) < 0) & (dt.max(axis=1) > 0)
    tri, dt = tri[cruza], dt[cruza]
    if len(tri) == 0:
        return np.zeros((0, 2, 3))
    p = co[tri]                                   # (m, 3, 3)
    segs = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        da, db = dt[:, a], dt[:, b]
        m = (da * db) < 0
        t = np.where(m, da / np.where(m, da - db, 1.0), 0.0)
        pts = p[:, a] + t[:, None] * (p[:, b] - p[:, a])
        segs.append((m, pts))
    out = []
    for i in range(len(tri)):
        q = [pts[i] for m, pts in segs if m[i]]
        if len(q) >= 2:
            out.append((q[0], q[1]))
    return np.array(out) if out else np.zeros((0, 2, 3))


def lineas_corte(nombre: str, normal, d0: float, proyeccion, cats) -> None:
    """Guarda en <nombre>_corte.npz los segmentos por categoría, en coordenadas de vista."""
    normal = np.asarray(normal, dtype=float)
    grupos: dict[str, list] = {}
    for c, objs in cats.items():
        for o in objs:
            if o.hide_render or o.type != "MESH":
                continue
            s = _cortar(o, normal, d0)
            if len(s):
                grupos.setdefault(c, []).append(s)
    datos = {c: proyeccion(np.concatenate(v)) for c, v in grupos.items()}
    np.savez_compressed(SALIDA / f"{nombre}_corte.npz", **datos)


def render(cam, nombre: str, ancho_m: float, alto_m: float, clip_ini: float,
           clip_fin: float, px_m: float = PX_M) -> dict:
    sc = bpy.context.scene
    sc.render.resolution_x = max(16, round(ancho_m * px_m))
    sc.render.resolution_y = max(16, round(alto_m * px_m))
    cam.data.ortho_scale = max(ancho_m, alto_m)
    cam.data.clip_start = clip_ini
    cam.data.clip_end = clip_fin
    sc.render.filepath = str(SALIDA / f"{nombre}.png")
    bpy.ops.render.render(write_still=True)
    return {"archivo": f"{nombre}.png", "px": [sc.render.resolution_x, sc.render.resolution_y]}


# ---------------------------------------------------------------------------
# Vistas
# ---------------------------------------------------------------------------
def plantas(cam, cats, meta) -> None:
    aplicar_colores(cats, muro_cortado=True)
    sombras(False)
    y_lim = 4.0
    s0, s1 = S_RANGO
    sc_mid = 0.5 * (s0 + s1)
    for cub, (muros, muebles) in CUBIERTA_COL.items():
        visibles = nombres(muros, muebles) | set(PIEL)
        visibles.discard("fuselage.001")
        mostrar(visibles)
        z_cam = 40.0
        orientar(cam, Vector((x_de_s(sc_mid), 0.0, z_cam)),
                 derecha=Vector((-1, 0, 0)), arriba=Vector((0, -1, 0)))
        info = render(cam, f"planta_{cub}", s1 - s0, 2 * y_lim, z_cam - Z_CORTE[cub], 80.0)
        # Imagen: derecha = popa (s creciente); arriba = estribor (y < 0 de mundo)
        info.update({"extent": [s0, s1, -y_lim, y_lim], "ejes": ["s", "estribor"],
                     "z_corte": Z_CORTE[cub], "z_suelo": Z_SUELO[cub]})
        meta[f"planta_{cub}"] = info
        # Máscaras para colorear solo el suelo libre (sin mobiliario) en la lámina
        deck = nombres(muros, muebles)
        suelo = {o.name for o in cats.get("suelo", []) if o.name in deck}
        muebles_deck = nombres(muebles) | {o.name for o in cats.get("escalera", [])
                                           if o.name in deck}
        for sufijo, vis in (("m_suelo", suelo), ("m_mueble", muebles_deck)):
            mostrar(vis)
            render(cam, f"planta_{cub}_{sufijo}", s1 - s0, 2 * y_lim,
                   z_cam - Z_CORTE[cub], 80.0, px_m=PX_M / 2)
        mostrar(visibles)
        lineas_corte(f"planta_{cub}", (0, 0, 1), Z_CORTE[cub],
                     lambda g: np.stack([X_PROA - g[..., 0], -g[..., 1]], axis=-1), cats)


def seccion_longitudinal(cam, cats, meta) -> None:
    aplicar_colores(cats, muro_cortado=False)
    sombras(False)
    visibles = nombres("AF1_Interior_Walls", "AF1_Furniture") | set(PIEL)
    mostrar(visibles)
    s0, s1 = S_RANGO
    z0, z1 = -4.3, 6.1
    y_cam = 40.0
    orientar(cam, Vector((x_de_s(0.5 * (s0 + s1)), y_cam, 0.5 * (z0 + z1))),
             derecha=Vector((-1, 0, 0)), arriba=Vector((0, 0, 1)))
    info = render(cam, "seccion_longitudinal", s1 - s0, z1 - z0, y_cam - 0.05, 90.0)
    info.update({"extent": [s0, s1, z0, z1], "ejes": ["s", "z"], "y_corte": 0.05,
                 "z_suelo": Z_SUELO})
    meta["seccion_longitudinal"] = info
    lineas_corte("seccion_longitudinal", (0, 1, 0), 0.05,
                 lambda g: np.stack([X_PROA - g[..., 0], g[..., 2]], axis=-1), cats)


SECCIONES_T = {
    "conferencias": 18.6,
    "estado_mayor": 29.0,
    "descanso": 51.4,
}


def secciones_transversales(cam, cats, meta) -> None:
    aplicar_colores(cats, muro_cortado=False)
    sombras(False)
    visibles = nombres("AF1_Interior_Walls", "AF1_Furniture") | set(PIEL)
    mostrar(visibles)
    y0, y1, z0, z1 = -3.7, 3.7, -4.3, 6.1
    for clave, s_doc in SECCIONES_T.items():
        xc = s_doc_a_x(s_doc)
        dx = 40.0
        orientar(cam, Vector((xc + dx, 0.5 * (y0 + y1), 0.5 * (z0 + z1))),
                 derecha=Vector((0, 1, 0)), arriba=Vector((0, 0, 1)))
        info = render(cam, f"seccion_{clave}", y1 - y0, z1 - z0, dx, dx + 14.0, px_m=160)
        # Mirando a popa: derecha = babor (y > 0 de mundo)
        info.update({"extent": [y0, y1, z0, z1], "ejes": ["babor", "z"], "s_doc": s_doc,
                     "s_base": float(am.doc_a_base(s_doc)), "z_suelo": Z_SUELO})
        meta[f"seccion_{clave}"] = info
        lineas_corte(f"seccion_{clave}", (1, 0, 0), xc,
                     lambda g: np.stack([g[..., 1], g[..., 2]], axis=-1), cats)


AXOS = {
    "axo_ejecutiva": (2.0, 23.5),
    "axo_operaciones": (22.0, 47.0),
    "axo_popa": (46.5, 64.0),
}


def axonometrias(cam, cats, meta) -> None:
    aplicar_colores(cats, muro_cortado=False)
    sombras(True)
    bpy.context.scene.display.shading.shadow_intensity = 0.22
    bpy.context.scene.display.light_direction = (-0.45, 0.35, 0.82)
    base = nombres("Walls_Main_deck", "Furniture_Main_deck")
    retirar = {o.name for o in cats.get("techo", [])}
    retirar |= {n for n in base if omitir(n)}
    retirar |= {n for n in base if n.endswith("_L") and ("Sidewall" in n or "Window" in n
                                                         or "Door_Panels" in n)}
    mostrar(base - retirar)
    # Vista desde babor, proa a la izquierda, elevación de 42 grados
    elev, azim = math.radians(42.0), math.radians(28.0)
    d = Vector((math.sin(azim) * math.cos(elev), math.cos(azim) * math.cos(elev),
                math.sin(elev)))   # del objetivo hacia la cámara
    for clave, (sa, sb) in AXOS.items():
        xa, xb = s_doc_a_x(sa), s_doc_a_x(sb)
        objetivo = Vector((0.5 * (xa + xb), 0.0, Z_SUELO["principal"] + 0.8))
        origen = objetivo + 60.0 * d
        adelante = -d
        derecha = adelante.cross(Vector((0, 0, 1))).normalized()
        arriba = derecha.cross(adelante).normalized()
        orientar(cam, origen, derecha, arriba)
        largo = abs(xa - xb)
        ancho_m = largo * 1.02 + 2.0
        alto_m = ancho_m * 0.42
        info = render(cam, clave, ancho_m, alto_m, 1.0, 140.0, px_m=300)
        info.update({"s_doc": [sa, sb]})
        meta[clave] = info


ANGULO_ARISTA = math.radians(30.0)     # arista viva: diedro mayor que este valor


def exportar_geometria(cats) -> None:
    """Exporta en coordenadas de mundo la geometría necesaria para el dibujo vectorial.

    geometria.npz contiene, para todos los objetos de la piel, los muros y el mobiliario:
    - tri (N, 3, 3) y tri_obj (N,): triángulos y objeto al que pertenecen;
    - ari (M, 2, 3), ari_n (M, 2, 3) y ari_obj (M,): aristas vivas o de borde, con las
      normales de las dos caras contiguas (repetida si es arista de borde).
    geometria.json lista los objetos (nombre, categoría y cubierta).
    """
    import bmesh

    cubierta_de = {}
    for cub, (muros, muebles) in CUBIERTA_COL.items():
        for n in nombres(muros, muebles):
            cubierta_de[n] = cub
    objetos, tri, tri_obj, ari, ari_n, ari_obj = [], [], [], [], [], []
    dg = bpy.context.evaluated_depsgraph_get()
    for cat, objs in cats.items():
        for o in objs:
            if o.type != "MESH" or o.name == "fuselage.001":
                continue
            if cat != "piel" and o.name not in cubierta_de:
                continue
            idx = len(objetos)
            objetos.append({"nombre": o.name, "cat": cat,
                            "cubierta": cubierta_de.get(o.name, "piel")})
            bm = bmesh.new()
            bm.from_object(o, dg)
            bm.transform(o.matrix_world)
            bm.normal_update()
            t = [[tuple(l.vert.co) for l in f.loops] for f in bm.faces]
            for poligono in t:
                for k in range(1, len(poligono) - 1):
                    tri.append((poligono[0], poligono[k], poligono[k + 1]))
                    tri_obj.append(idx)
            for e in bm.edges:
                lf = e.link_faces
                if len(lf) == 2:
                    if lf[0].normal.angle(lf[1].normal, 0.0) < ANGULO_ARISTA:
                        continue
                    n0, n1 = tuple(lf[0].normal), tuple(lf[1].normal)
                elif len(lf) == 1:
                    n0 = n1 = tuple(lf[0].normal)
                else:
                    continue
                ari.append((tuple(e.verts[0].co), tuple(e.verts[1].co)))
                ari_n.append((n0, n1))
                ari_obj.append(idx)
            bm.free()
    np.savez_compressed(
        SALIDA / "geometria.npz",
        tri=np.asarray(tri, dtype=np.float32), tri_obj=np.asarray(tri_obj, dtype=np.int32),
        ari=np.asarray(ari, dtype=np.float32), ari_n=np.asarray(ari_n, dtype=np.float32),
        ari_obj=np.asarray(ari_obj, dtype=np.int32))
    (SALIDA / "geometria.json").write_text(
        json.dumps({"x_proa_mundo": X_PROA, "objetos": objetos}, ensure_ascii=False, indent=0),
        encoding="utf-8")
    print("Geometría exportada:", len(objetos), "objetos,", len(tri), "triángulos,",
          len(ari), "aristas")


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    cam = configurar_escena()
    cats = preparar_categorias()
    meta: dict = {"x_proa_mundo": X_PROA, "px_m": PX_M}
    exportar_geometria(cats)
    plantas(cam, cats, meta)
    seccion_longitudinal(cam, cats, meta)
    secciones_transversales(cam, cats, meta)
    axonometrias(cam, cats, meta)
    (SALIDA / "vistas.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print("Vistas escritas en", SALIDA)


if __name__ == "__main__":
    main()
