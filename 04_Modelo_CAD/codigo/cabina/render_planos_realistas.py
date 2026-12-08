"""Plantas y perfil realistas de la cabina a partir del modelo completo en Blender.

Abre 04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend (materiales y texturas reales) sin
modificarlo y renderiza con EEVEE una planta por cubierta, vista desde arriba con la
proa hacia arriba, al estilo de los mapas de asientos de las aerolíneas: el revestimiento
y los techos se cortan con el plano de recorte de la cámara y las alas quedan visibles. El perfil es la sección por el plano de simetría vista desde
babor, con el mismo criterio.

Cada vista se guarda en PNG con fondo transparente en 04_Modelo_CAD/resultados/cabina/propuesta/
realista y se registra en vistas_realistas.json con su encuadre en estación s (m desde
la proa) y coordenada transversal (m, estribor positivo), para que la composición
(planos_realistas.py) coloque flechas y llaves sin calibrar a mano.

La figura exterior de decoración (Deco_Figure_Exterior) no se renderiza.

Uso (no guarda el .blend):
    blender -b 04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend --python 04_Modelo_CAD/codigo/cabina/render_planos_realistas.py [-- --px-m 80 --solo principal]
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

import af1_montaje as am  # noqa: E402

SALIDA = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "realista"
X_PROA = am.X_PROA_MUNDO

# Suelo y plano de corte de cada cubierta (z de mundo, m)
Z_SUELO = {"superior": 2.85, "principal": 0.275, "inferior": -1.80}
Z_CORTE = {"superior": 4.10, "principal": 1.60, "inferior": -0.30}

# Encuadre (s desde la proa; y con estribor positivo). La cubierta superior se recorta
# detrás de la joroba, donde el corte ya no atraviesa ningún espacio interior.
ENCUADRE = {
    "superior": (-1.0, 27.0, 7.0),
    "principal": (-1.0, 71.0, 7.0),
    "inferior": (-1.0, 71.0, 7.0),
}

# Colecciones de interior que se ocultan en cada planta (las que quedan por encima)
OCULTAR = {
    "superior": (),
    "principal": ("Walls_Upper_deck", "Furniture_Upper_deck"),
    "inferior": ("Walls_Upper_deck", "Furniture_Upper_deck",
                 "Walls_Main_deck", "Furniture_Main_deck"),
}
# "rakes" son las antenas de pala del modelo exterior: en perfil y secciones dejan ganchos
# en la silueta del fuselaje
EXCLUIR = ("Deco_Figure_Exterior", "rakes")
# La caja del ala del modelo exterior es un bloque aproximado: asoma hasta 0.09 m sobre el
# suelo de la cubierta principal y en la bodega llega hasta s = 45.2 m, por encima del suelo
# de la bodega trasera. Se oculta en todas las plantas; en la inferior la trama de zona sin
# uso marca la caja del ala del diseño.
OCULTAR_EXTERIOR = {"superior": ("wingbox",), "principal": ("wingbox",),
                    "inferior": ("wingbox",)}
# Los contenedores AKE se cortan por el plano de la planta inferior y tapan el suelo de la
# bodega trasera: se quitan del render y su huella se dibuja en trazo en la figura
EN_TRAZO = {"superior": (), "principal": (), "inferior": ("LD_Container_AKE_",)}
SUELOS = {"superior": "Walls_Upper_deck", "principal": "Walls_Main_deck",
          "inferior": "Walls_Lower_deck"}


def objetos_de(nombre_col: str) -> list[bpy.types.Object]:
    col = bpy.data.collections.get(nombre_col)
    return [o for o in col.all_objects if o] if col else []


def configurar_escena(px_m: float) -> bpy.types.Object:
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    ee = sc.eevee
    for attr, val in (("taa_render_samples", 32), ("use_shadows", True),
                      ("use_raytracing", True), ("shadow_ray_count", 2),
                      ("shadow_step_count", 8), ("fast_gi_method", "GLOBAL_ILLUMINATION")):
        if hasattr(ee, attr):
            setattr(ee, attr, val)

    # Luz: cielo blanco uniforme y sol casi cenital, suave (aspecto de mapa de asientos)
    mundo = sc.world or bpy.data.worlds.new("Mundo_planos")
    sc.world = mundo
    if not mundo.node_tree:
        mundo.use_nodes = True
    fondo = mundo.node_tree.nodes.get("Background")
    if fondo is None:
        fondo = mundo.node_tree.nodes.new("ShaderNodeBackground")
    fondo.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    fondo.inputs["Strength"].default_value = 0.9
    sol_d = bpy.data.lights.new("Sol_planos", "SUN")
    sol_d.energy = 2.2
    sol_d.angle = math.radians(12.0)
    sol = bpy.data.objects.new("Sol_planos", sol_d)
    sc.collection.objects.link(sol)
    sol.rotation_euler = (math.radians(14.0), math.radians(-10.0), 0.0)

    cam_d = bpy.data.cameras.new("Cam_planos")
    cam_d.type = "ORTHO"
    cam = bpy.data.objects.new("Cam_planos", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return cam


def preparar_objetos() -> None:
    """Oculta la figura exterior y los techos; el revestimiento no arroja sombra."""
    techos = {o.name for o in bpy.context.scene.objects if "Ceiling" in o.name}
    exterior = {o.name for o in objetos_de("B747_8i_Exterior")}
    for o in bpy.context.scene.objects:
        if o.name in EXCLUIR or o.name in techos or o.name == "fuselage.001":
            o.hide_render = True
        if o.name in exterior and hasattr(o, "visible_shadow"):
            # La mitad superior del revestimiento queda fuera del corte pero arrojaría
            # sombra sobre la cabina
            o.visible_shadow = False


def mostrar_cubierta(cub: str, exterior: bool = False) -> None:
    """Planta cortada de la cubierta o, con exterior=True, solo el avión por fuera."""
    if exterior:
        ocultos = {o.name for c in ("AF1_Interior_Walls", "AF1_Furniture", "AF1_Decoration")
                   for o in objetos_de(c)}
    else:
        ocultos = set(OCULTAR_EXTERIOR[cub])
        for c in OCULTAR[cub]:
            ocultos |= {o.name for o in objetos_de(c)}
        ocultos |= {o.name for o in objetos_en_trazo(cub)}
    for o in bpy.context.scene.objects:
        if o.type in {"CAMERA", "LIGHT"}:
            continue
        base = o.name in EXCLUIR or "Ceiling" in o.name or o.name == "fuselage.001"
        o.hide_render = base or o.name in ocultos


def orientar(cam, origen: Vector, derecha: Vector, arriba: Vector) -> None:
    derecha, arriba = derecha.normalized(), arriba.normalized()
    atras = derecha.cross(arriba).normalized()
    rot = Matrix((derecha, arriba, atras)).transposed()
    cam.matrix_world = Matrix.Translation(origen) @ rot.to_4x4()


def objetos_en_trazo(cub: str) -> list[bpy.types.Object]:
    return [o for o in bpy.context.scene.objects
            if o.type == "MESH" and o.name.startswith(EN_TRAZO[cub])]


def huellas_en_trazo(cub: str) -> list[dict]:
    """Huella en planta (s, u) de los objetos que se dibujan en trazo; u = -y (estribor)."""
    huellas = []
    for o in sorted(objetos_en_trazo(cub), key=lambda o: o.name):
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        xs, ys = [v.x for v in bb], [v.y for v in bb]
        huellas.append({"nombre": o.name, "s": [X_PROA - max(xs), X_PROA - min(xs)],
                        "u": [-max(ys), -min(ys)]})
    return huellas


# Exterior que queda por encima del corte de una planta y se dibuja en discontinua
POR_ENCIMA = {"superior": {"Radomo SATCOM": "SATCOM_Radome"}, "principal": {}, "inferior": {}}


def envolvente_convexa(pts: np.ndarray) -> list[tuple[float, float]]:
    """Envolvente convexa en 2D por cadena monótona (Blender no trae scipy)."""
    p = sorted(set(map(tuple, np.round(pts, 5))))
    if len(p) < 3:
        return p

    def giro(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    bajo, alto = [], []
    for q in p:
        while len(bajo) >= 2 and giro(bajo[-2], bajo[-1], q) <= 0:
            bajo.pop()
        bajo.append(q)
    for q in reversed(p):
        while len(alto) >= 2 and giro(alto[-2], alto[-1], q) <= 0:
            alto.pop()
        alto.append(q)
    return bajo[:-1] + alto[:-1]


def huellas_por_encima(cub: str) -> dict[str, list[list[float]]]:
    """Contorno en planta (u, s) de los objetos de POR_ENCIMA: envolvente convexa."""
    out = {}
    for rotulo, prefijo in POR_ENCIMA[cub].items():
        pts = []
        for o in bpy.context.scene.objects:
            if o.type == "MESH" and o.name.startswith(prefijo):
                mw = np.array(o.matrix_world)
                co = np.array([v.co for v in o.data.vertices]) @ mw[:3, :3].T + mw[:3, 3]
                pts.append(np.c_[-co[:, 1], X_PROA - co[:, 0]])
        if pts:
            pts = np.vstack(pts)
            out[rotulo] = np.asarray(envolvente_convexa(pts)).round(4).tolist()
    return out


def tramo_suelo(cub: str) -> tuple[float, float]:
    """Estaciones de inicio y fin de los suelos de la cubierta (zona que se muestra cortada)."""
    s = [X_PROA - (o.matrix_world @ Vector(c)).x for o in objetos_de(SUELOS[cub])
         if o and "Floor" in o.name for c in o.bound_box]
    return min(s), max(s)


def planta(cam, cub: str, px_m: float, exterior: bool = False) -> dict:
    s0, s1, y_lim = ENCUADRE[cub]
    mostrar_cubierta(cub, exterior)
    sc = bpy.context.scene
    alto_m, ancho_m = s1 - s0, 2.0 * y_lim
    sc.render.resolution_x = round(ancho_m * px_m)
    sc.render.resolution_y = round(alto_m * px_m)
    z_cam = 40.0
    # Proa hacia arriba (+x de mundo) y estribor (y < 0 de mundo) a la derecha
    orientar(cam, Vector((X_PROA - 0.5 * (s0 + s1), 0.0, z_cam)),
             derecha=Vector((0, -1, 0)), arriba=Vector((1, 0, 0)))
    cam.data.ortho_scale = max(alto_m, ancho_m)
    cam.data.clip_start = 1.0 if exterior else z_cam - Z_CORTE[cub]
    cam.data.clip_end = 80.0
    nombre = f"planta_{cub}" + ("_exterior" if exterior else "")
    sc.render.filepath = str(SALIDA / f"{nombre}.png")
    bpy.ops.render.render(write_still=True)
    return {"archivo": f"{nombre}.png", "px": [sc.render.resolution_x, sc.render.resolution_y],
            "extent": [-y_lim, y_lim, s1, s0], "ejes": ["estribor", "s"],
            "z_corte": Z_CORTE[cub], "z_suelo": Z_SUELO[cub]}


# ---------------------------------------------------------------------------
# Perfil: sección por el plano de simetría vista desde babor
# ---------------------------------------------------------------------------
Y_CORTE_PERFIL = 0.05             # m; plano de corte (a babor del plano de simetría)
INTERIOR = ("AF1_Interior_Walls", "AF1_Furniture", "AF1_Decoration")


def caja_exterior() -> tuple[float, float, float, float]:
    """Estaciones y alturas extremas del avión (s0, s1, z0, z1)."""
    pts = [o.matrix_world @ Vector(c) for o in objetos_de("B747_8i_Exterior")
           if o.type == "MESH" and o.name != "fuselage.001" for c in o.bound_box]
    s = [X_PROA - p.x for p in pts]
    z = [p.z for p in pts]
    return min(s), max(s), min(z), max(z)


_CARAS_BLANCAS = False


# Color plano de las paredes del fuselaje vistas por dentro (zona entre el revestimiento y
# los paneles, sobre el techo y bajo el suelo). Mismo valor en planos_realistas.COLOR_PARED.
COLOR_PARED = "#b9c3cf"


def _lineal(hexa: str) -> tuple[float, float, float, float]:
    """Color sRGB en hexadecimal a lineal (la vista Standard lo devuelve tal cual)."""
    c = [int(hexa[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return (*(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c), 1.0)


def caras_interiores_blancas() -> None:
    """Las caras interiores del revestimiento exterior pasan a COLOR_PARED (solo en memoria).

    En la sección se ven por dentro y mostrarían la librea pintada por fuera. Se usa una
    emisión de intensidad 1 para que el color salga plano, sin sombreado.
    """
    global _CARAS_BLANCAS
    if _CARAS_BLANCAS:
        return
    _CARAS_BLANCAS = True
    hechos = set()
    for o in objetos_de("B747_8i_Exterior"):
        for ranura in getattr(o, "material_slots", []):
            m = ranura.material
            if m is None or m.name in hechos or not m.node_tree:
                continue
            hechos.add(m.name)
            nodos, enlaces = m.node_tree.nodes, m.node_tree.links
            salida = next((n for n in nodos if n.type == "OUTPUT_MATERIAL" and n.is_active_output),
                          None)
            if salida is None or not salida.inputs["Surface"].is_linked:
                continue
            origen = salida.inputs["Surface"].links[0].from_socket
            geo = nodos.new("ShaderNodeNewGeometry")
            pared = nodos.new("ShaderNodeEmission")
            pared.inputs["Color"].default_value = _lineal(COLOR_PARED)
            pared.inputs["Strength"].default_value = 1.0
            mezcla = nodos.new("ShaderNodeMixShader")
            enlaces.new(geo.outputs["Backfacing"], mezcla.inputs["Fac"])
            enlaces.new(origen, mezcla.inputs[1])
            enlaces.new(pared.outputs["Emission"], mezcla.inputs[2])
            enlaces.new(mezcla.outputs["Shader"], salida.inputs["Surface"])


def luz_perfil() -> None:
    """Sol desde babor, 35 grados sobre el horizonte; solo dan sombra los muebles de estribor.

    La mitad de babor queda fuera del corte pero, si arrojara sombra, oscurecería la
    sección entera.
    """
    bpy.data.objects["Sol_planos"].rotation_euler = (math.radians(-55.0), 0.0, 0.0)
    muebles = {o.name for c in ("AF1_Furniture", "AF1_Decoration") for o in objetos_de(c)}
    for o in bpy.context.scene.objects:
        if not hasattr(o, "visible_shadow") or o.type != "MESH":
            continue
        y = sum((o.matrix_world @ Vector(c)).y for c in o.bound_box) / 8.0
        o.visible_shadow = o.name in muebles and y < -Y_CORTE_PERFIL


def perfil(cam, px_m: float, exterior: bool = False) -> dict:
    s0, s1, z0, z1 = caja_exterior()
    s0, s1, z0, z1 = s0 - 0.3, s1 + 0.3, z0 - 0.3, z1 + 0.3
    if exterior:
        ocultos = {o.name for c in INTERIOR for o in objetos_de(c)}
    else:
        # Alas, góndolas y soportes de estribor: en la sección solo asomarían a trozos
        # (los motores no están todos en la colección del exterior: se filtra toda la escena)
        interior = {o.name for c in INTERIOR for o in objetos_de(c)}
        ocultos = {o.name for o in bpy.context.scene.objects
                   if o.type == "MESH" and o.name not in interior
                   and abs(sum((o.matrix_world @ Vector(c)).y for c in o.bound_box) / 8.0) > 4.0}
    for o in bpy.context.scene.objects:
        if o.type in {"CAMERA", "LIGHT"}:
            continue
        o.hide_render = o.name in EXCLUIR or o.name == "fuselage.001" or o.name in ocultos
    sc = bpy.context.scene
    ancho_m, alto_m = s1 - s0, z1 - z0
    sc.render.resolution_x = round(ancho_m * px_m)
    sc.render.resolution_y = round(alto_m * px_m)
    y_cam = 40.0
    # Vista desde babor: proa a la izquierda (s creciente hacia la derecha) y z hacia arriba
    orientar(cam, Vector((X_PROA - 0.5 * (s0 + s1), y_cam, 0.5 * (z0 + z1))),
             derecha=Vector((-1, 0, 0)), arriba=Vector((0, 0, 1)))
    cam.data.ortho_scale = max(ancho_m, alto_m)
    cam.data.clip_start = 1.0 if exterior else y_cam - Y_CORTE_PERFIL
    cam.data.clip_end = 90.0
    nombre = "perfil" + ("_exterior" if exterior else "")
    sc.render.filepath = str(SALIDA / f"{nombre}.png")
    bpy.ops.render.render(write_still=True)
    info = {"archivo": f"{nombre}.png", "px": [sc.render.resolution_x, sc.render.resolution_y],
            "extent": [s0, s1, z0, z1], "ejes": ["s", "z"], "y_corte": Y_CORTE_PERFIL,
            "z_suelo": Z_SUELO}
    if not exterior:
        # Corte por el mismo plano, en (s, z)
        cortes = lineas_corte(1, Y_CORTE_PERFIL)
        for t, v in cortes.items():
            if len(v):
                v[..., 0] = X_PROA - v[..., 0]
        np.savez(SALIDA / "perfil_corte.npz", **cortes)
        info["corte"] = "perfil_corte.npz"
    return info


# ---------------------------------------------------------------------------
# Secciones transversales vistas hacia popa
# ---------------------------------------------------------------------------
# Estaciones del documento (m), las mismas que las secciones de la lámina vectorial
SECCIONES_T = {"conferencias": 18.6, "estado_mayor": 29.0, "descanso": 51.4}
ENCUADRE_SECCION = (-3.7, 3.7, -4.3, 6.1)       # y0, y1, z0, z1 (m)
# m vistos detrás del plano de corte: hasta la cola, porque con cámara ortográfica los rayos
# corren paralelos al tubo y, sin un mamparo detrás, no tocan nada (quedaría transparente)
PROFUNDIDAD_SECCION = 90.0
PIEL_SECCION = ("fuselage", "cargo", "noseDoor", "SATCOM_Radome")  # revestimiento visible


def mostrar_seccion() -> None:
    """Solo el fuselaje y el interior: sin alas, góndolas ni empenaje detrás del corte."""
    interior = {o.name for c in INTERIOR for o in objetos_de(c)}
    for o in bpy.context.scene.objects:
        if o.type in {"CAMERA", "LIGHT"}:
            continue
        piel = o.name.startswith(PIEL_SECCION) and o.name != "fuselage.001"
        o.hide_render = o.name in EXCLUIR or not (o.name in interior or piel)


def luz_seccion(x_corte: float) -> None:
    """Sol desde proa, 40 grados sobre el horizonte; solo dan sombra los muebles de detrás.

    Lo que queda delante del plano de corte no se ve, pero taparía la luz.
    """
    bpy.data.objects["Sol_planos"].rotation_euler = (math.radians(8.0), math.radians(50.0), 0.0)
    muebles = {o.name for c in ("AF1_Furniture", "AF1_Decoration") for o in objetos_de(c)}
    for o in bpy.context.scene.objects:
        if not hasattr(o, "visible_shadow") or o.type != "MESH":
            continue
        x = sum((o.matrix_world @ Vector(c)).x for c in o.bound_box) / 8.0
        o.visible_shadow = o.name in muebles and x < x_corte


# Tipos de línea de corte según la colección del CAD (el mobiliario no se traza)
TIPOS_CORTE = ("piel", "suelo", "tabique", "revestimiento")


def tipo_corte(o) -> str | None:
    """Tipo de línea de corte de un objeto, por su colección o, en el exterior, su nombre."""
    if o.name.startswith(PIEL_SECCION):
        return "piel"
    for c in o.users_collection:
        n = c.name
        if n.endswith("Floor_Ceiling"):
            return "suelo"
        if "Bulkheads_Partitions" in n or n.endswith("_Doors") or n.endswith("Doors"):
            return "tabique"
        if "Sidewalls" in n:
            return "revestimiento"
    return None


def lineas_corte(eje: int, valor: float) -> dict[str, np.ndarray]:
    """Segmentos (n, 2, 2) de la intersección de lo visible con el plano eje = valor.

    eje 0 (x): coordenadas (y, z); eje 1 (y): coordenadas (x, z). Se agrupan por tipo.
    """
    otros = [k for k in range(3) if k != eje]
    dg = bpy.context.evaluated_depsgraph_get()
    segs: dict[str, list] = {t: [] for t in TIPOS_CORTE}
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        tipo = tipo_corte(o)
        if tipo is None:
            continue
        xs = [(o.matrix_world @ Vector(c))[eje] for c in o.bound_box]
        if not min(xs) < valor < max(xs):
            continue
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        try:
            me.calc_loop_triangles()
            nv, nt = len(me.vertices), len(me.loop_triangles)
            if nt == 0:
                continue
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
        dist = co[:, eje] - valor
        dt = dist[tri]
        cruza = (dt.min(axis=1) < 0) & (dt.max(axis=1) > 0)
        p, dt = co[tri[cruza]], dt[cruza]
        puntos = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            da, db = dt[:, a], dt[:, b]
            m = da * db < 0
            t = np.where(m, da / np.where(m, da - db, 1.0), 0.0)
            puntos.append((m, p[:, a] + t[:, None] * (p[:, b] - p[:, a])))
        mascaras = np.stack([m for m, _ in puntos], axis=1)
        validos = mascaras.sum(axis=1) == 2
        for i in np.nonzero(validos)[0]:
            q = [pts[i] for m, pts in puntos if m[i]]
            segs[tipo].append(((q[0][otros[0]], q[0][otros[1]]),
                               (q[1][otros[0]], q[1][otros[1]])))
    return {t: np.asarray(v, dtype=np.float32).reshape(-1, 2, 2) for t, v in segs.items()}


def seccion(cam, clave: str, s_doc: float, px_m: float) -> dict:
    s_mod = float(am.doc_a_base(s_doc))
    xc = X_PROA - s_mod
    y0, y1, z0, z1 = ENCUADRE_SECCION
    mostrar_seccion()
    luz_seccion(xc)
    sc = bpy.context.scene
    sc.render.resolution_x = round((y1 - y0) * px_m)
    sc.render.resolution_y = round((z1 - z0) * px_m)
    dx = 40.0
    # Mirando a popa desde proa: derecha = babor (y > 0 de mundo), arriba = z
    orientar(cam, Vector((xc + dx, 0.5 * (y0 + y1), 0.5 * (z0 + z1))),
             derecha=Vector((0, 1, 0)), arriba=Vector((0, 0, 1)))
    cam.data.ortho_scale = max(y1 - y0, z1 - z0)
    cam.data.clip_start = dx
    cam.data.clip_end = dx + PROFUNDIDAD_SECCION
    nombre = f"seccion_{clave}"
    sc.render.filepath = str(SALIDA / f"{nombre}.png")
    bpy.ops.render.render(write_still=True)
    np.savez(SALIDA / f"{nombre}_corte.npz", **lineas_corte(0, xc))
    return {"archivo": f"{nombre}.png", "px": [sc.render.resolution_x, sc.render.resolution_y],
            "corte": f"{nombre}_corte.npz",
            "extent": [y0, y1, z0, z1], "ejes": ["babor", "z"], "s_doc": s_doc,
            "s_modelo": s_mod, "z_suelo": Z_SUELO}


def argumentos() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--px-m", type=float, default=80.0)
    p.add_argument("--solo", choices=(*Z_CORTE, "perfil", "secciones"), default=None)
    return p.parse_args(argv)


def main() -> None:
    args = argumentos()
    SALIDA.mkdir(parents=True, exist_ok=True)
    cam = configurar_escena(args.px_m)
    preparar_objetos()
    ruta_meta = SALIDA / "vistas_realistas.json"
    meta = json.loads(ruta_meta.read_text(encoding="utf-8")) if ruta_meta.exists() else {}
    meta.update({"x_proa_mundo": X_PROA, "px_m": args.px_m})
    plantas = ([args.solo] if args.solo in Z_CORTE else []) if args.solo else list(Z_CORTE)
    for cub in plantas:
        info = planta(cam, cub, args.px_m)
        info["exterior"] = planta(cam, cub, args.px_m, exterior=True)["archivo"]
        info["tramo_suelo"] = list(tramo_suelo(cub))
        info["en_trazo"] = huellas_en_trazo(cub)
        info["por_encima"] = huellas_por_encima(cub)
        meta[f"planta_{cub}"] = info
    if args.solo in (None, "perfil"):
        luz_perfil()
        exterior = perfil(cam, args.px_m, exterior=True)["archivo"]
        caras_interiores_blancas()
        info = perfil(cam, args.px_m)
        info["exterior"] = exterior
        info["tramo_suelo"] = {cub: list(tramo_suelo(cub)) for cub in Z_CORTE}
        meta["perfil"] = info
    if args.solo in (None, "secciones"):
        caras_interiores_blancas()
        for clave, s_doc in SECCIONES_T.items():
            meta[f"seccion_{clave}"] = seccion(cam, clave, s_doc, 1.6 * args.px_m)
    ruta_meta.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print("Plantas realistas escritas en", SALIDA)


if __name__ == "__main__":
    main()
