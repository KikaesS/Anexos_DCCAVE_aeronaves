"""Render en perspectiva de las vistas interiores y la exterior del modelo CAD (Blender).

Uso:
    blender -b 04_Modelo_CAD/modelos/interior/AF1_747-8i_interior.blend --python \
        04_Modelo_CAD/codigo/cabina/render_vistas_cabina.py -- [--ancho 1500] [--solo despacho,suite]
        [--motor cycles|eevee] [--muestras 256]

Las vistas interiores se calculan con Cycles (trazado de caminos, GPU y eliminación de
ruido); EEVEE queda para previsualizar el encuadre. No guarda el .blend: luces, cámaras y
retoques de materiales se hacen solo en memoria.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

import vistas_cabina as vc  # noqa: E402

# La luz de techo va justo bajo el borde más bajo del techo curvo (2.13 m sobre el suelo en
# la cubierta principal, 0.95 m en los laterales de la superior); si queda por encima, el
# techo la tapa en los bordes y aparecen bandas oscuras entre techo y paredes.
ALTURA_LUZ = {"principal": 2.05, "superior": 1.70, "inferior": 1.40}
SEMIANCHO_LUZ = {"principal": 1.5, "superior": 0.6, "inferior": 1.5}   # m
POTENCIA_W_M2 = {"eevee": 16.0, "cycles": 10.0}   # W por m² de techo
# Tramo (s0, s1) de cada cubierta que se ilumina entero en cada vista: con una luz solo
# sobre la sala, los pasillos y las salas contiguas quedan en penumbra (distribucion.py)
TRAMO_CUBIERTA = {"principal": (2.0, 65.5), "superior": (4.5, 22.6), "inferior": (8.1, 54.2)}
# Objetos que asoman por las escotillas a otra cubierta: los pasamanos de las escaleras
# de la cubierta inferior se ven como postes con travesaño junto a las puertas 1 y 4
SOLO_CUBIERTA_INFERIOR = ("LD_Stair",)
# Vistas cuyo techo es el propio casco: las literas de relevo van en la corona del fuselaje
VISTAS_CON_CASCO = ("literas_relevo",)
# Mamparo delantero de las literas de relevo: el CAD deja el casco abierto hacia proa y
# el fondo queda negro; se cierra detrás de la escalerilla (estación s, semiancho y z de
# mundo, m)
MAMPARO_LITERAS = {"s": 48.7, "semiancho": 1.6, "z": (2.80, 5.20)}
REFUERZO_RECINTO = 1.0                # recinto bajo y estrecho de las literas: más luz por m²
FRACCION_INDIRECTA = 0.3              # luz de cornisa hacia el techo, sobre la directa
COLOR_TECHO = (1.0, 0.86, 0.70)       # blanco cálido, ≈ 3500 K
EMISION_CIELO = 1.2                   # luminancia del cielo en las ventanillas
# Cielo visto por las ventanillas: horizonte claro, cénit azul y nubes por debajo
CIELO_HORIZONTE = (0.52, 0.68, 0.90)
CIELO_CENIT = (0.16, 0.34, 0.75)
NUBE = (0.97, 0.97, 0.98)
# Revestimientos de color plano y textura que reciben (carpeta de modelos_externos del CAD,
# texturas CC0 de ambientCG) con su escala: tejido fino en paredes y mamparos, como el
# tapizado textil de las cabinas, y panel plástico en techo y zócalo
REVESTIMIENTOS = {"AF1_Lining": ("acg_Fabric036/Fabric036", 2.0),
                  "AF1_Partition": ("acg_Fabric036/Fabric036", 2.0),
                  "AF1_Ceiling": ("acg_Plastic010/Plastic010", 1.5),
                  "AF1_Kickstrip": ("acg_Plastic010/Plastic010", 1.5)}
# Pantallas del panel de instrumentos (modelo del panel en el CAD, coordenadas de mundo):
# esquinas inferior izquierda, inferior derecha y superior derecha vistas desde el asiento
# (y > 0 es babor, lado del comandante)
PANTALLAS = {
    "pfd_cmd": ("pfd", (28.75, 0.91, 3.56), (28.84, 0.62, 3.56), (28.84, 0.62, 3.76)),
    "nd_cmd": ("nd", (28.84, 0.59, 3.56), (28.84, 0.29, 3.56), (28.84, 0.29, 3.76)),
    "eicas": ("eicas", (28.84, 0.15, 3.56), (28.84, -0.15, 3.56), (28.84, -0.15, 3.76)),
    "nd_fo": ("nd", (28.84, -0.29, 3.56), (28.84, -0.59, 3.56), (28.84, -0.59, 3.76)),
    "pfd_fo": ("pfd", (28.84, -0.62, 3.56), (28.75, -0.91, 3.56), (28.75, -0.91, 3.76)),
    "mfd": ("mfd", (28.65, 0.15, 3.42), (28.65, -0.15, 3.42), (28.82, -0.15, 3.53)),
}
EMISION_PANTALLA = 1.6
# Parabrisas: el CAD no modela las ventanas de la cabina de vuelo; se construyen en el
# render como un anillo de lunas planas alrededor del morro, como en el 747: dos lunas
# frontales separadas por un parante central, desde el antideslumbrante hasta el panel de
# techo, y dos ventanas laterales por lado que bajan hasta la altura del codo. El anillo
# es un tronco de cono elíptico inclinado hacia popa (≈ 45°, como el parabrisas real) que
# cabe dentro del morro del CAD, medido por trazado de rayos: centro en planta (x, y) y,
# entre las alturas z, los semiejes en x y en y (m, mundo). Cada luna lleva ángulo
# inicial y final medidos desde la proa hacia babor (grados) y z inferior y superior
ANILLO = {"centro": (28.60, 0.0), "z": (3.62, 4.42), "semieje_x": (0.95, 0.25),
          "semieje_y": (1.25, 0.75)}
LUNAS = ((2.0, 32.0, 3.85, 4.42), (36.0, 63.0, 3.62, 4.38), (67.0, 88.0, 3.62, 4.30))
CABECERO_Z = 4.60                     # el forro sigue el cono por encima de las lunas
ALFEIZAR_Z = 3.30                     # borde inferior del forro bajo las laterales
# Gama de la cabina de vuelo de Boeing: paneles marrones y forro beige tostado
MARRON_PANEL = (0.36, 0.27, 0.18)     # tinte que se multiplica sobre las texturas del panel
MEZCLA_MARRON = 0.75
FORRO_CABINA = (0.62, 0.54, 0.43)
# Revestimientos que se tiñen con el forro de la cabina de vuelo dentro de la caja de mundo
# de esta (a proa del mamparo de la cabina, x > 26.6 m, y en la cubierta superior, z > 2.8 m)
FORRO_TENIDO = ("AF1_Lining", "AF1_Ceiling", "AF1_Dado", "AF1_Kickstrip", "AF1_Partition")
CAJA_CABINA = {"x_min": 26.6, "z_min": 2.8}
OBJETOS_PANEL = ("UD_Instrument_Panel", "UD_Instrument_Panel_Base_L", "UD_Instrument_Panel_Base_R")
# Panel de techo sobre los pilotos (x de mundo inicial y final, semiancho y canto, m)
PANEL_TECHO = {"x": (27.0, 28.75), "semiancho": 0.45, "canto": 0.07}
ACLARADO_MARMOL = 0.35                # fracción de blanco que se mezcla con el mármol
# Suelo de los aseos: mosaico de gres de 5 cm con junta gris
MOSAICO = {"tesela_m": 0.05, "junta_m": 0.003, "color_a": (0.86, 0.87, 0.87),
           "color_b": (0.70, 0.75, 0.78), "junta": (0.50, 0.50, 0.48)}
# Superficies facetadas que se suavizan (dientes de sierra en el morro)
SUAVIZAR = ("Sidewall", "Ceiling")
# Decoración que no se renderiza en las vistas interiores. Carteles, figuras y peluches
# (Deco_Poster, Deco_Figure, Deco_Plush) sí aparecen; la figura humana del exterior se
# oculta aparte en ocultar_figura()
OCULTAR: tuple[str, ...] = ()


def objetos_de(nombre_col: str) -> list:
    col = bpy.data.collections.get(nombre_col)
    return [o for o in col.all_objects] if col else []


def configurar(ancho: int, alto: int, motor: str = "cycles", muestras: int = 256
               ) -> bpy.types.Object:
    sc = bpy.context.scene
    sc.render.film_transparent = False
    sc.render.resolution_x, sc.render.resolution_y = ancho, alto
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 0.0
    if motor == "cycles":
        sc.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for tipo in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = tipo
                prefs.refresh_devices()
            except TypeError:
                continue
            gpus = [d for d in prefs.devices if d.type == tipo]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == tipo
                sc.cycles.device = "GPU"
                break
        cy = sc.cycles
        cy.samples = muestras
        cy.use_adaptive_sampling = True
        cy.adaptive_threshold = 0.01
        cy.use_denoising = True
        cy.denoiser = "OPENIMAGEDENOISE"
        cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 10, 5, 4
        cy.transmission_bounces, cy.transparent_max_bounces = 6, 8
        cy.sample_clamp_indirect = 8.0      # evita luciérnagas en las superficies brillantes
        cy.use_light_tree = True
    else:
        eevee(32)
    cam_d = bpy.data.cameras.new("Cam_vistas")
    cam_d.sensor_width = 36.0
    cam_d.clip_start = 0.05
    cam_d.clip_end = 400.0
    cam = bpy.data.objects.new("Cam_vistas", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return cam


def eevee(muestras: int) -> None:
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    for attr, val in (("taa_render_samples", muestras), ("use_shadows", True),
                      ("use_raytracing", True), ("shadow_ray_count", 2),
                      ("shadow_step_count", 8), ("fast_gi_method", "GLOBAL_ILLUMINATION")):
        if hasattr(sc.eevee, attr):
            setattr(sc.eevee, attr, val)


def cielo(intensidad: float, color=(0.80, 0.87, 1.0)) -> None:
    sc = bpy.context.scene
    mundo = sc.world or bpy.data.worlds.new("Mundo_vistas")
    sc.world = mundo
    mundo.use_nodes = True
    fondo = mundo.node_tree.nodes.get("Background") or mundo.node_tree.nodes.new(
        "ShaderNodeBackground")
    fondo.inputs["Color"].default_value = (*color, 1.0)
    fondo.inputs["Strength"].default_value = intensidad


def apuntar(cam, pos, objetivo, focal_mm: float) -> None:
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(objetivo) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = focal_mm


def luces_sala(v: vc.Vista, motor: str) -> list:
    """Luz de techo en área a lo largo de toda la cubierta, como una cornisa continua.

    Una placa emite hacia el suelo y otra, más débil, hacia el techo (luz de cornisa), de
    modo que el techo no queda en penumbra. Ninguna arroja sombras: el mobiliario solo se
    modela con la luz indirecta, que da un aspecto uniforme de cabina iluminada.
    """
    # Recinto bajo (literas sobre el techo de la cubierta principal): solo su propia luz
    recinto = v.altura_luz is not None and v.altura_luz < 1.2
    s0, s1 = v.sala if recinto else TRAMO_CUBIERTA[v.cubierta]
    h = v.altura_luz or ALTURA_LUZ[v.cubierta]
    p0 = vc.a_mundo(s0, 0.0, h, v.cubierta)
    p1 = vc.a_mundo(s1, 0.0, h, v.cubierta)
    largo = abs(p1[0] - p0[0])
    semiancho = 0.9 if recinto else SEMIANCHO_LUZ[v.cubierta]
    luces = []
    for sufijo, fraccion, giro in (("", 1.0, 0.0), ("_cornisa", FRACCION_INDIRECTA, math.pi)):
        d = bpy.data.lights.new(f"Luz_{v.clave}{sufijo}", "AREA")
        d.shape = "RECTANGLE"
        d.size, d.size_y = largo * 0.9, 2 * semiancho
        d.energy = fraccion * POTENCIA_W_M2[motor] * largo * 2 * semiancho *             (REFUERZO_RECINTO if recinto else 1.0)
        d.color = COLOR_TECHO
        d.use_shadow = False                      # iluminación sin sombras arrojadas
        o = bpy.data.objects.new(d.name, d)
        o.location = Vector(0.5 * (p0 + p1))
        o.rotation_euler = (giro, 0.0, 0.0)       # 0: emite hacia -z; pi: hacia +z
        bpy.context.scene.collection.objects.link(o)
        luces.append(o)
    if v.luz_puntual:
        dp = bpy.data.lights.new(f"Luz_{v.clave}_recinto", "POINT")
        dp.energy, dp.shadow_soft_size, dp.color = 30.0, 0.40, COLOR_TECHO
        dp.use_shadow = False
        op = bpy.data.objects.new(dp.name, dp)
        op.location = Vector(vc.a_mundo(*v.luz_puntual, v.cubierta))
        bpy.context.scene.collection.objects.link(op)
        luces.append(op)
    return luces


def ocultar_figura() -> None:
    """La figura humana decorativa del exterior no aparece en ningún render."""
    for o in bpy.context.scene.objects:
        if o.name == "Deco_Figure_Exterior":
            o.hide_render = True


def texturas(base: str) -> list:
    """Color, rugosidad y normal de una textura de modelos_externos (las dos últimas, datos)."""
    ims = []
    for k in ("Color", "Roughness", "NormalGL"):
        ruta = bpy.path.abspath(f"//modelos_externos/{base}_1K-JPG_{k}.jpg")
        im = bpy.data.images.load(ruta, check_existing=True)
        if k != "Color":
            im.colorspace_settings.name = "Non-Color"
        ims.append(im)
    return ims


def grupo_cielo() -> bpy.types.NodeTree:
    """Grupo de nodos con el color del cielo según la dirección de la mirada: horizonte
    claro, cénit azul, nubes y un manto de nubes por debajo del horizonte."""
    g = bpy.data.node_groups.get("Cielo_AF1")
    if g:
        return g
    g = bpy.data.node_groups.new("Cielo_AF1", "ShaderNodeTree")
    g.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    nt = g
    nd = nt.nodes.new
    geo = nd("ShaderNodeNewGeometry")
    vista = nd("ShaderNodeVectorMath"); vista.operation = "SCALE"
    vista.inputs["Scale"].default_value = -1.0
    nt.links.new(geo.outputs["Incoming"], vista.inputs[0])
    xyz = nd("ShaderNodeSeparateXYZ")
    nt.links.new(vista.outputs["Vector"], xyz.inputs[0])
    altura = nd("ShaderNodeMapRange")
    altura.inputs["From Min"].default_value, altura.inputs["From Max"].default_value = -0.02, 0.35
    nt.links.new(xyz.outputs["Z"], altura.inputs["Value"])
    degradado = nd("ShaderNodeValToRGB")
    degradado.color_ramp.elements[0].color = (*CIELO_HORIZONTE, 1.0)
    degradado.color_ramp.elements[1].color = (*CIELO_CENIT, 1.0)
    nt.links.new(altura.outputs["Result"], degradado.inputs["Fac"])
    ruido = nd("ShaderNodeTexNoise")
    ruido.inputs["Scale"].default_value = 2.2
    ruido.inputs["Detail"].default_value = 8.0
    ruido.inputs["Roughness"].default_value = 0.55
    nt.links.new(vista.outputs["Vector"], ruido.inputs["Vector"])
    nubes = nd("ShaderNodeValToRGB")
    nubes.color_ramp.elements[0].position, nubes.color_ramp.elements[1].position = 0.50, 0.66
    nt.links.new(ruido.outputs["Fac"], nubes.inputs["Fac"])
    manto = nd("ShaderNodeMapRange")           # 1 por debajo del horizonte: mar de nubes
    manto.inputs["From Min"].default_value, manto.inputs["From Max"].default_value = 0.0, -0.08
    nt.links.new(xyz.outputs["Z"], manto.inputs["Value"])
    mascara = nd("ShaderNodeMath"); mascara.operation = "MAXIMUM"
    nt.links.new(nubes.outputs["Color"], mascara.inputs[0])
    nt.links.new(manto.outputs["Result"], mascara.inputs[1])
    mezcla = nd("ShaderNodeMix"); mezcla.data_type = "RGBA"
    nt.links.new(mascara.outputs["Value"], mezcla.inputs["Factor"])
    nt.links.new(degradado.outputs["Color"], mezcla.inputs["A"])
    mezcla.inputs["B"].default_value = (*NUBE, 1.0)
    salida = nd("NodeGroupOutput")
    nt.links.new(mezcla.outputs["Result"], salida.inputs["Color"])
    return g


def material_cielo(m: bpy.types.Material) -> None:
    """Sustituye el vidrio de las ventanillas por el cielo de grupo_cielo()."""
    nt = m.node_tree
    nt.nodes.clear()
    cielo = nt.nodes.new("ShaderNodeGroup"); cielo.node_tree = grupo_cielo()
    emision = nt.nodes.new("ShaderNodeEmission")
    emision.inputs["Strength"].default_value = EMISION_CIELO
    nt.links.new(cielo.outputs["Color"], emision.inputs["Color"])
    salida = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(emision.outputs["Emission"], salida.inputs["Surface"])


def texturizar(m: bpy.types.Material, bsdf, color, rugosidad, normal, escala: float
               ) -> None:
    """Textura de panel plástico en proyección de caja, sin depender de las UV del CAD."""
    nt = m.node_tree
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapa = nt.nodes.new("ShaderNodeMapping")
    mapa.inputs["Scale"].default_value = (escala,) * 3         # teselas por metro
    nt.links.new(coord.outputs["Object"], mapa.inputs["Vector"])

    def tex(im, no_color=False):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image, t.projection, t.projection_blend = im, "BOX", 0.3
        nt.links.new(mapa.outputs["Vector"], t.inputs["Vector"])
        return t

    base = tuple(bsdf.inputs["Base Color"].default_value)
    mezcla = nt.nodes.new("ShaderNodeMix"); mezcla.data_type = "RGBA"
    mezcla.blend_type = "MULTIPLY"
    mezcla.inputs["Factor"].default_value = 0.8
    mezcla.inputs["A"].default_value = base
    nt.links.new(tex(color).outputs["Color"], mezcla.inputs["B"])
    nt.links.new(mezcla.outputs["Result"], bsdf.inputs["Base Color"])
    rango = nt.nodes.new("ShaderNodeMapRange")
    rango.inputs["To Min"].default_value, rango.inputs["To Max"].default_value = 0.45, 0.75
    nt.links.new(tex(rugosidad).outputs["Color"], rango.inputs["Value"])
    nt.links.new(rango.outputs["Result"], bsdf.inputs["Roughness"])
    mapa_n = nt.nodes.new("ShaderNodeNormalMap")
    mapa_n.inputs["Strength"].default_value = 1.2
    nt.links.new(tex(normal).outputs["Color"], mapa_n.inputs["Color"])
    nt.links.new(mapa_n.outputs["Normal"], bsdf.inputs["Normal"])


def placa(nombre: str, esquinas, material, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
    """Cuadrilátero con UV a partir de cuatro esquinas de mundo."""
    me = bpy.data.meshes.new(nombre)
    me.from_pydata([Vector(e) for e in esquinas], [], [(0, 1, 2, 3)])
    capa = me.uv_layers.new()
    for bucle, coord in zip(me.polygons[0].loop_indices, uv):
        capa.data[bucle].uv = coord
    me.materials.append(material)
    o = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def material_imagen(nombre: str, ruta: Path, intensidad: float) -> bpy.types.Material:
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(ruta), check_existing=True)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = intensidad
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    salida = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], salida.inputs["Surface"])
    return m


def pantallas() -> None:
    """Simbología de aviónica sobre las seis pantallas del panel.

    Las imágenes las genera antes pantallas_cabina.py fuera de Blender (usa matplotlib).
    """
    import pantallas_cabina as pc

    rutas = {k: pc.CARPETA / f"{k}.png" for k in pc.PANTALLAS}
    for clave, (tipo, a, b, c) in PANTALLAS.items():
        a, b, c = Vector(a), Vector(b), Vector(c)
        d = a + (c - b)
        normal = (b - a).cross(c - b).normalized()
        if normal.x > 0:                       # la cara mira hacia el asiento (-x)
            normal = -normal
        esquinas = [p + 0.004 * normal for p in (a, b, c, d)]
        placa(f"Pantalla_{clave}", esquinas,
              material_imagen(f"Pantalla_{clave}", rutas[tipo], EMISION_PANTALLA))


def panel_techo() -> None:
    """Panel de interruptores del techo, como en la cabina del 747: una caja bajo el techo
    que va desde encima del parabrisas hasta encima de los asientos de los pilotos."""
    import pantallas_cabina as pc

    techo = bpy.data.objects.get("UD_Ceiling")
    if techo is None:
        return
    inv = techo.matrix_world.inverted()
    x0, x1 = PANEL_TECHO["x"]
    w, canto = PANEL_TECHO["semiancho"], PANEL_TECHO["canto"]
    z = {}
    for x in (x0, x1):
        ok, loc, _, _ = techo.ray_cast(inv @ Vector((x, 0.0, 3.6)),
                                      (inv.to_3x3() @ Vector((0, 0, 1))).normalized())
        z[x] = (techo.matrix_world @ loc).z if ok else 4.5
    abajo = {x: z[x] - canto for x in (x0, x1)}
    imagen = bpy.data.materials.new("Panel_techo")
    imagen.use_nodes = True
    bsdf = next(n for n in imagen.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    tex = imagen.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(pc.CARPETA / "panel_superior.png"), check_existing=True)
    imagen.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    gris = bpy.data.materials.new("Panel_techo_canto")
    gris.use_nodes = True
    next(n for n in gris.node_tree.nodes if n.type == "BSDF_PRINCIPLED"
         ).inputs["Base Color"].default_value = (0.20, 0.21, 0.23, 1.0)
    # Cara inferior con la imagen: eje largo de la imagen de proa (x1) a popa (x0)
    placa("Panel_techo", [(x1, w, abajo[x1]), (x1, -w, abajo[x1]),
                          (x0, -w, abajo[x0]), (x0, w, abajo[x0])], imagen,
          uv=((0, 1), (0, 0), (1, 0), (1, 1)))
    for k, (ya, yb) in enumerate(((w, w), (-w, -w))):
        placa(f"Panel_techo_lado_{k}", [(x0, ya, abajo[x0]), (x1, ya, abajo[x1]),
                                         (x1, ya, z[x1] + 0.02), (x0, ya, z[x0] + 0.02)], gris)
    placa("Panel_techo_popa", [(x0, w, abajo[x0]), (x0, -w, abajo[x0]),
                               (x0, -w, z[x0] + 0.02), (x0, w, z[x0] + 0.02)], gris)


def tono_cabina() -> None:
    """Tiñe de marrón el panel de instrumentos del CAD (un modelo de A350, gris) para darle
    la gama de las cabinas de Boeing; las pantallas quedan cubiertas por pantallas()."""
    materiales = {s.material for n in OBJETOS_PANEL if n in bpy.data.objects
                  for s in bpy.data.objects[n].material_slots if s.material}
    for m in materiales:
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        mezcla = nt.nodes.new("ShaderNodeMix"); mezcla.data_type = "RGBA"
        mezcla.blend_type = "MULTIPLY"
        mezcla.inputs["Factor"].default_value = MEZCLA_MARRON
        mezcla.inputs["B"].default_value = (*(c * 2.2 for c in MARRON_PANEL), 1.0)
        if bsdf.inputs["Base Color"].links:
            nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, mezcla.inputs["A"])
        else:
            mezcla.inputs["A"].default_value = bsdf.inputs["Base Color"].default_value
        nt.links.new(mezcla.outputs["Result"], bsdf.inputs["Base Color"])


def forro_cabina() -> None:
    """Tiñe el forro, el techo y los zócalos del CAD dentro de la cabina de vuelo con el
    beige tostado del anillo de lunas, mediante una máscara por posición de mundo."""
    for nombre in FORRO_TENIDO:
        m = bpy.data.materials.get(nombre)
        if m is None:
            continue
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo.outputs["Position"], xyz.inputs[0])
        en_x = nt.nodes.new("ShaderNodeMath"); en_x.operation = "GREATER_THAN"
        en_x.inputs[1].default_value = CAJA_CABINA["x_min"]
        nt.links.new(xyz.outputs["X"], en_x.inputs[0])
        en_z = nt.nodes.new("ShaderNodeMath"); en_z.operation = "GREATER_THAN"
        en_z.inputs[1].default_value = CAJA_CABINA["z_min"]
        nt.links.new(xyz.outputs["Z"], en_z.inputs[0])
        dentro = nt.nodes.new("ShaderNodeMath"); dentro.operation = "MULTIPLY"
        nt.links.new(en_x.outputs["Value"], dentro.inputs[0])
        nt.links.new(en_z.outputs["Value"], dentro.inputs[1])
        mezcla = nt.nodes.new("ShaderNodeMix"); mezcla.data_type = "RGBA"
        mezcla.blend_type = "MULTIPLY"
        nt.links.new(dentro.outputs["Value"], mezcla.inputs["Factor"])
        mezcla.inputs["B"].default_value = (*(min(c * 1.25, 1.0) for c in FORRO_CABINA), 1.0)
        if bsdf.inputs["Base Color"].links:
            nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, mezcla.inputs["A"])
        else:
            mezcla.inputs["A"].default_value = bsdf.inputs["Base Color"].default_value
        nt.links.new(mezcla.outputs["Result"], bsdf.inputs["Base Color"])


def ventanas_cabina() -> None:
    """Anillo de lunas, parantes, cabecero y alféizares de la cabina de vuelo (ANILLO)."""
    cx, cy = ANILLO["centro"]
    z0a, z1a = ANILLO["z"]

    def punto(angulo, z, escala=1.0):
        t = (z - z0a) / (z1a - z0a)
        ax_, ay_ = (e0 + (e1 - e0) * t for e0, e1 in (ANILLO["semieje_x"], ANILLO["semieje_y"]))
        a = math.radians(angulo)
        return (cx + escala * ax_ * math.cos(a), cy + escala * ay_ * math.sin(a), z)

    def cara(nombre, a0, a1, zi, zs, material, escala=1.0, lado=1.0):
        esquinas = [punto(a0, zi, escala), punto(a1, zi, escala), punto(a1, zs, escala),
                    punto(a0, zs, escala)]
        placa(nombre, esquinas if lado > 0 else esquinas[::-1], material)

    cielo = bpy.data.materials["AF1_Window_Glass"]
    forro = bpy.data.materials.new("Forro_cabina_vuelo")
    forro.use_nodes = True
    bsdf = next(n for n in forro.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*FORRO_CABINA, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.7
    parante = bpy.data.materials.new("Parante_parabrisas")
    parante.use_nodes = True
    next(n for n in parante.node_tree.nodes if n.type == "BSDF_PRINCIPLED"
         ).inputs["Base Color"].default_value = (*FORRO_CABINA, 1.0)
    for lado in (1.0, -1.0):
        previo = None
        for k, (a0, a1, zi, zs) in enumerate(LUNAS):
            a0, a1 = lado * a0, lado * a1
            cara(f"Luna_{k}_{lado:+.0f}", a0, a1, zi, zs, cielo, lado=lado)
            cara(f"Cabecero_{k}_{lado:+.0f}", a0, a1, zs, CABECERO_Z, forro, lado=lado)
            if k > 0:
                cara(f"Alfeizar_{k}_{lado:+.0f}", a0, a1, ALFEIZAR_Z, zi, forro, lado=lado)
            # Parante entre esta luna y la anterior (o el central, para la primera), un
            # poco hacia dentro para que tape los bordes de las lunas
            b0 = previo if previo is not None else -a0
            zb = min(zi, LUNAS[k - 1][2]) if k else zi
            cara(f"Parante_{k}_{lado:+.0f}", b0, a0, zb, CABECERO_Z, parante, 0.985, lado)
            previo = a1


def mosaico(m: bpy.types.Material) -> None:
    """Suelo de gres en mosaico para los aseos, con textura de ladrillo sin desfase."""
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    for enlace in list(bsdf.inputs["Base Color"].links) + list(bsdf.inputs["Roughness"].links):
        nt.links.remove(enlace)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    ladrillo = nt.nodes.new("ShaderNodeTexBrick")
    ladrillo.offset, ladrillo.squash = 0.0, 1.0
    t = MOSAICO["tesela_m"]
    ladrillo.inputs["Scale"].default_value = 1.0
    ladrillo.inputs["Brick Width"].default_value = t
    ladrillo.inputs["Row Height"].default_value = t
    ladrillo.inputs["Mortar Size"].default_value = MOSAICO["junta_m"]
    ladrillo.inputs["Bias"].default_value = 0.0
    ladrillo.inputs["Color1"].default_value = (*MOSAICO["color_a"], 1.0)
    ladrillo.inputs["Color2"].default_value = (*MOSAICO["color_b"], 1.0)
    ladrillo.inputs["Mortar"].default_value = (*MOSAICO["junta"], 1.0)
    nt.links.new(coord.outputs["Object"], ladrillo.inputs["Vector"])
    nt.links.new(ladrillo.outputs["Color"], bsdf.inputs["Base Color"])
    rugosidad = nt.nodes.new("ShaderNodeMapRange")       # esmalte brillante, junta mate
    rugosidad.inputs["To Min"].default_value, rugosidad.inputs["To Max"].default_value = 0.2, 0.8
    nt.links.new(ladrillo.outputs["Fac"], rugosidad.inputs["Value"])
    nt.links.new(rugosidad.outputs["Result"], bsdf.inputs["Roughness"])


def aseos() -> None:
    """Puerta de los aseos con el material de las demás puertas y mármol en su interior.

    En el CAD la hoja de la puerta es una cara del tabique con su mismo material, de modo
    que no se distingue; se reconoce por ser vertical, de ≈ 1 m² y más de 1.5 m de alto
    (el frente de la encimera tiene la misma área, pero 0.5 m de alto). El mármol va solo
    en las caras que miran al interior del módulo; por fuera se mantiene el panel plástico.
    """
    puerta = bpy.data.materials.get("AF1_Door_Leaf")
    panel = bpy.data.materials.get("AF1_Lav_Panel")
    if panel is None:
        return
    marmol = bpy.data.materials.get("AF1_Lav_Marmol")
    if marmol is None:
        marmol = panel.copy()
        marmol.name = "AF1_Lav_Marmol"
        imagenes = dict(zip(("Color", "Roughness", "NormalGL"),
                            texturas("acg_Marble014/Marble014")))
        for n in marmol.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                for k, im in imagenes.items():
                    if f"_{k}" in n.image.name or f"_{k}" in n.image.filepath:
                        n.image = im
        # Mármol aclarado: mezcla del color de la textura con blanco
        nt = marmol.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        if bsdf.inputs["Base Color"].links:
            fuente = bsdf.inputs["Base Color"].links[0].from_socket
            claro = nt.nodes.new("ShaderNodeMix"); claro.data_type = "RGBA"
            claro.inputs["Factor"].default_value = ACLARADO_MARMOL
            claro.inputs["B"].default_value = (1.0, 1.0, 1.0, 1.0)
            nt.links.new(fuente, claro.inputs["A"])
            nt.links.new(claro.outputs["Result"], bsdf.inputs["Base Color"])
    for o in bpy.data.objects:
        if not o.name.startswith("MD_Lavatory") or o.type != "MESH":
            continue
        me = o.data
        for m in (puerta, marmol):
            if m and m.name not in me.materials:
                me.materials.append(m)
        nombres = [m.name if m else None for m in me.materials]
        i_puerta, i_marmol = nombres.index(puerta.name), nombres.index(marmol.name)
        centro = sum((Vector(c) for c in o.bound_box), Vector()) / 8.0
        for f in me.polygons:
            if nombres[f.material_index] != "AF1_Lav_Panel":
                continue
            zs = [me.vertices[k].co.z for k in f.vertices]
            if abs(f.normal.z) < 0.1 and 0.9 < f.area < 1.1 and max(zs) - min(zs) > 1.5:
                f.material_index = i_puerta
            elif f.normal.dot(centro - f.center) > 0:
                f.material_index = i_marmol


def preparar_interior() -> None:
    """Retoques en memoria para las vistas interiores.

    Oculta el exterior del avión; suaviza los revestimientos facetados; pone cielo en las
    ventanillas; da textura de panel a los revestimientos de color plano y a moqueta,
    madera y tapicería la rugosidad de un acabado real.
    """
    exterior = bpy.data.collections.get("B747_8i_Exterior")
    for o in (o for o in (exterior.all_objects if exterior else []) if o is not None):
        # El casco y el cajón del ala atraviesan el suelo de la cubierta principal en el
        # estado mayor; dentro no aportan nada, puesto que el cielo lo dan las ventanillas
        o.hide_render = True
    for o in bpy.context.scene.objects:
        if OCULTAR and o.name.startswith(OCULTAR):
            o.hide_render = True
        elif o.type == "MESH" and any(k in o.name for k in SUAVIZAR) and \
                any(c.name.startswith("Walls_") or c.name.endswith("_Floor_Ceiling")
                    or "Sidewalls" in c.name for c in o.users_collection):
            o.data.shade_smooth()
            o.data.set_sharp_from_angle(angle=math.radians(35.0))
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        if m.name == "AF1_Window_Glass":
            material_cielo(m)
            continue
        if m.name == "AF1_Lav_Floor":
            mosaico(m)
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        nombre = m.name.lower()
        if m.name in REVESTIMIENTOS and not bsdf.inputs["Base Color"].links:
            base, escala = REVESTIMIENTOS[m.name]
            texturizar(m, bsdf, *texturas(base), escala)
        elif "carpet" in nombre or nombre.startswith("deco_suelo"):
            for enlace in list(bsdf.inputs["Roughness"].links):   # moqueta: sin reflejos
                m.node_tree.links.remove(enlace)
            bsdf.inputs["Roughness"].default_value = 0.92
            bsdf.inputs["Specular IOR Level"].default_value = 0.2
        elif any(k in nombre for k in ("wood", "ash", "desk", "table")):
            bsdf.inputs["Roughness"].default_value = 0.35
            bsdf.inputs["Coat Weight"].default_value = 0.3
        elif any(k in nombre for k in ("sofa", "chair", "seat", "armchair", "ottoman")):
            bsdf.inputs["Roughness"].default_value = 0.55
            bsdf.inputs["Sheen Weight"].default_value = 0.2
    aseos()
    pantallas()
    s_m = MAMPARO_LITERAS["s"]
    x_m = float(vc.a_mundo(s_m, 0.0, 0.0, "superior")[0])
    w, (z0, z1) = MAMPARO_LITERAS["semiancho"], MAMPARO_LITERAS["z"]
    placa("Mamparo_literas", [(x_m, w, z0), (x_m, -w, z0), (x_m, -w, z1), (x_m, w, z1)],
          bpy.data.materials["AF1_Partition"])
    tono_cabina()
    forro_cabina()
    ventanas_cabina()
    panel_techo()


def suelo_exterior() -> None:
    """Plataforma de hormigón bajo el tren para la vista exterior."""
    zs = [(o.matrix_world @ Vector(c)).z for o in objetos_de("B747_8i_Exterior")
          for c in o.bound_box]
    bpy.ops.mesh.primitive_plane_add(size=600.0, location=(0.0, 0.0, min(zs)))
    p = bpy.context.active_object
    m = bpy.data.materials.new("Plataforma")
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.30, 0.30, 0.29, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
    p.data.materials.append(m)


def sol(elevacion_deg: float, azimut_deg: float, energia: float) -> None:
    d = bpy.data.lights.new("Sol_vistas", "SUN")
    d.energy = energia
    d.angle = math.radians(2.0)
    o = bpy.data.objects.new("Sol_vistas", d)
    o.rotation_euler = (math.radians(90.0 - elevacion_deg), 0.0, math.radians(azimut_deg))
    bpy.context.scene.collection.objects.link(o)


def render(cam, v: vc.Vista) -> Path:
    pos, obj = vc.camara_mundo(v)
    apuntar(cam, pos, obj, v.focal_mm)
    ruta = vc.SALIDA / f"{v.clave}.png"
    bpy.context.scene.render.filepath = str(ruta)
    bpy.ops.render.render(write_still=True)
    return ruta


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--ancho", type=int, default=1500)
    p.add_argument("--solo", default=None, help="claves separadas por comas")
    p.add_argument("--motor", choices=("cycles", "eevee"), default="cycles")
    p.add_argument("--muestras", type=int, default=256)
    p.add_argument("--salida", default=None, help="carpeta de salida (por defecto, la de vc)")
    a = p.parse_args(argv)
    solo = set(a.solo.split(",")) if a.solo else None
    if a.salida:
        vc.SALIDA = Path(a.salida)
    vc.SALIDA.mkdir(parents=True, exist_ok=True)
    cam = configurar(a.ancho, round(a.ancho * 2 / 3), a.motor, a.muestras)
    interiores = [v for v in vc.VISTAS if solo is None or v.clave in solo]
    if interiores:
        ocultar_figura()
        preparar_interior()
        cielo(0.0)
        for v in interiores:
            for o in bpy.context.scene.objects:
                if o.name.startswith(SOLO_CUBIERTA_INFERIOR):
                    o.hide_render = v.cubierta != "inferior"
            casco = bpy.data.collections.get("B747_8i_Exterior")
            for o in (o for o in (casco.all_objects if casco else []) if o is not None):
                o.hide_render = v.clave not in VISTAS_CON_CASCO
            luces = luces_sala(v, a.motor)
            print("Vista", render(cam, v))
            for o in luces:
                bpy.data.objects.remove(o)
    if solo is None or "exterior" in solo:
        # Sin fondo ni sombra: fondo transparente y sin plataforma; el cielo solo ilumina
        ocultar_figura()
        cielo(1.0, (0.85, 0.90, 1.0))
        sol(38.0, -130.0, 3.0)
        sc = bpy.context.scene
        eevee(64)
        sc.view_settings.look = "AgX - High Contrast"
        sc.render.film_transparent = True
        sc.render.image_settings.color_mode = "RGBA"
        sc.view_settings.exposure = 0.0
        bpy.context.scene.render.resolution_y = round(a.ancho * 9 / 16)
        print("Vista", render(cam, vc.EXTERIOR))


if __name__ == "__main__":
    main()
