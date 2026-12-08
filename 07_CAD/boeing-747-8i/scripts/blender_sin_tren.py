"""Versión del modelo Blender del 747-8I sin tren de aterrizaje y con las compuertas cerradas.

Elimina ruedas, patas, tirantes, amortiguadores y bogies, y lleva cada compuerta
abierta a su posición cerrada:
    Door1 (pata del tren de ala): el origen está en la bisagra y la compuerta se
        abrió girando ±100° en x; se anula ese giro (se conserva el de 2° en y).
    noseDoor1 (laterales del tren de morro): ídem con ±90° en x.
    Door2 y Door3 (patas del tren de fuselaje): su origen no está en la
        bisagra. Se giran alrededor de su arista superior (eje paralelo a x)
        hasta que el borde libre alcanza el borde común con las trampillas
        (|y| = 1.879 m en coordenadas del Blender), lo que cierra la franja
        trasera del hueco del carenado ala-fuselaje (x = -4.75...-3.03 m).
    Trap1-Trap4 y noseDoor2: ya están cerradas en el modelo original (siguen el
        contorno del hueco del carenado y la boca del pozo del morro) y no se
        modifican.

Uso (modo headless). Parte siempre de la copia original, que crea la primera vez:
    blender -b ../source/748_sin_tren.blend --python blender_sin_tren.py
"""

import json
import math
import shutil
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

TREN = ("Wheel", "Gear", "Strut", "Piston", "Suspension", "Bogie")
ANULAR_GIRO_X = ("Door1", "noseDoorL1", "noseDoorR1")
GIRO_BISAGRA = ("Door2", "Door3")
Y_BORDE_TRAMPILLAS = 1.879   # borde común de Trap3/Trap4 y del hueco del carenado
Z_BORDE_TRAMPILLAS = -2.596
PIEL = ("fuselage", "wingbox", "wing", "wingL1", "wingR1")


def es_tren(nombre: str) -> bool:
    return any(k in nombre for k in TREN) and "Door" not in nombre and "Trap" not in nombre


def vertices(obj: bpy.types.Object) -> list[Vector]:
    return [obj.matrix_world @ v.co for v in obj.data.vertices]


def cerrar_por_bisagra(obj: bpy.types.Object) -> float:
    """Gira la compuerta alrededor de su arista superior; devuelve el giro (°)."""
    v = vertices(obj)
    z_max = max(p.z for p in v)
    bisagra = [p for p in v if p.z > z_max - 0.02]
    libre = [p for p in v if p.z < min(p.z for p in v) + 0.02]
    h = sum(bisagra, Vector()) / len(bisagra)
    f = sum(libre, Vector()) / len(libre)
    signo = 1.0 if h.y > 0 else -1.0
    objetivo = Vector((0.0, signo * Y_BORDE_TRAMPILLAS, Z_BORDE_TRAMPILLAS))
    actual = math.atan2(f.z - h.z, f.y - h.y)
    deseado = math.atan2(objetivo.z - h.z, objetivo.y - h.y)
    giro = deseado - actual
    pivote = Matrix.Translation(Vector((0.0, h.y, h.z)))
    obj.matrix_world = pivote @ Matrix.Rotation(giro, 4, "X") @ pivote.inverted() @ obj.matrix_world
    return math.degrees(giro)


def distancia_a_piel(obj: bpy.types.Object) -> tuple[float, float]:
    """Distancia mínima y máxima de los vértices de obj a la superficie más próxima."""
    deps = bpy.context.evaluated_depsgraph_get()
    dist = []
    for p in vertices(obj):
        d = []
        for n in PIEL:
            host = bpy.data.objects[n].evaluated_get(deps)
            ok, q, *_ = host.closest_point_on_mesh(host.matrix_world.inverted() @ p)
            if ok:
                d.append((host.matrix_world @ q - p).length)
        dist.append(min(d))
    return min(dist), max(dist)


def main() -> None:
    ruta = Path(bpy.data.filepath)
    copia = ruta.with_name(ruta.stem + "_antes_de_editar.blend")
    if copia.exists():
        # se rehace siempre desde el original para que el script sea repetible
        bpy.ops.wm.open_mainfile(filepath=str(copia))
    else:
        shutil.copy2(ruta, copia)

    eliminados = sorted(o.name for o in bpy.data.objects if o.type == "MESH" and es_tren(o.name))
    for nombre in eliminados:
        bpy.data.objects.remove(bpy.data.objects[nombre], do_unlink=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True)

    informe = {"eliminados": eliminados, "compuertas": {}}
    for o in sorted(bpy.data.objects, key=lambda o: o.name):
        if "Door" not in o.name and "Trap" not in o.name:
            continue
        if o.name.endswith(ANULAR_GIRO_X):
            giro = -math.degrees(o.rotation_euler[0])
            o.rotation_euler[0] = 0.0
        elif o.name.endswith(GIRO_BISAGRA):
            giro = cerrar_por_bisagra(o)
        else:
            giro = 0.0
        bpy.context.view_layer.update()
        dmin, dmax = distancia_a_piel(o)
        informe["compuertas"][o.name] = {"giro_deg": round(giro, 1),
                                         "distancia_piel_m": [round(dmin, 3), round(dmax, 3)]}
    bpy.ops.wm.save_as_mainfile(filepath=str(ruta))
    (Path(__file__).resolve().parent / "informe_sin_tren.json").write_text(
        json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")


main()
