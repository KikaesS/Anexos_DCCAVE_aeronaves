"""Regenera únicamente el esquema y los ejemplos de datos/menu.

Ejecutar desde la carpeta raíz: python datos/menu/regenerar_ejemplos.py
No modifica proyectos de usuario ni el núcleo científico.
"""
from copy import deepcopy
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from menu_app.proyectos import AlmacenProyectos
from menu_app.catalogo import catalogo
from ecuaciones.raymer import PARAMETROS, ESTRATEGIAS_AERODINAMICAS


def escribir(nombre, datos):
    (ROOT / "datos/menu" / nombre).write_text(
        json.dumps(datos, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def objeto(properties=None, **extra):
    return {"type": "object", **({"properties": properties} if properties is not None else {}), **extra}


def condicion_ejecucion(clave, valor, restriccion):
    return {
        "if": objeto({"ejecucion": objeto({clave: valor}, required=[clave])}),
        "then": objeto({"ejecucion": objeto(restriccion)}),
    }


def esquema():
    path = {"type": "string", "pattern": r"^(?:$|datos/(?!\.\.(?:/|$))(?!.*\/\.\.(?:/|$))[^:\\]+|asset:[^/\\:]+)$",
            "description": "Ruta relativa de datos/ o asset:nombre. El menú verifica existencia y permanencia dentro de la carpeta."}
    scalar_csv = {"type": ["number", "string"], "description": "Número SI o celda CSV vacía. El dominio se valida en el programa."}
    selector = objeto({
        "modo": {"enum": ["modelo_actual", "manual", "historico"]},
        "valor": {"type": "number"}, "correlacion": {"type": "string"},
        "edicion": {"enum": ["edicion_6", "edicion_7"]}, "clase": {"type": "string"},
        "posicion_rango": {"type": "number", "minimum": 0, "maximum": 1},
        "entradas": objeto(), "_ayuda": {"type": ["string", "object"]},
    }, additionalProperties=True, allOf=[
        {"if": objeto({"modo": {"const": "manual"}}, required=["modo"]), "then": {"required": ["valor"]}},
        {"if": objeto({"modo": {"const": "historico"}}, required=["modo"]), "then": {"required": ["correlacion"]}},
    ])
    cfg = {name: objeto() for name in (
        "masas", "mision", "aerodinamica", "propulsion", "aeropuerto", "ascenso", "geometria", "combustible",
        "estabilidad", "seleccion", "solver", "sensibilidad", "control", "reabastecimiento", "maniobras", "analisis",
        "calidad_datos", "oei_ruta", "analisis_adicionales", "primer_orden", "initial_sizing", "zara", "estimaciones")}
    for section, key in (
        ("masas", "archivo_payload"), ("masas", "archivo_inventario_vvip"), ("masas", "archivo_reparto_vacio"),
        ("mision", "archivo_segmentos"), ("propulsion", "archivo_mapa_motor"),
        ("geometria", "archivo_zonas_cabina"), ("estimaciones", "archivo")):
        cfg[section].setdefault("properties", {})[key] = deepcopy(path)
    cfg["archivo_modelo_componentes"] = deepcopy(path)
    cfg["academicos"] = objeto({item["id"]: {
        "type": "array" if item["id"] in ("ala_multitramo", "dinamica") else "object",
        "description": item["descripcion"],
    } for item in catalogo(ROOT)["academicos"]}, additionalProperties=True)
    mission = {key: deepcopy(scalar_csv) for key in (
        "valor", "altitud_m", "altitud_fin_m", "mach", "mach_fin", "duracion_s", "motores_operativos",
        "fraccion_empuje", "tasa_transferencia_kg_s", "eficiencia_transferencia", "combustible_objetivo_bruto_kg",
        "reserva_min_precontacto_kg")}
    mission.update({
        "nombre": {"type": "string", "minLength": 1},
        "tipo": {"enum": ["fraccion", "ascenso", "crucero", "step_climb", "descenso", "trayectoria", "alternativo", "espera", "reserva_tiempo", "reabastecimiento"]},
        "grupo": {"enum": ["mision", "reserva"]}, "procedencia": {"type": "string"},
        "configuracion": {"type": "string"}, "rating_motor": {"type": "string"},
        "contacto_exitoso": {"type": ["string", "boolean", "number"]},
    })
    execution = {
        "etapa": {"enum": ["first_order", "initial_sizing", "integrado"]},
        "modo": {"enum": ["dimensionar", "verificar_aeronave"]},
        "perfil_estimacion": {"enum": ["conservar", "manual", "historico_6", "historico_7", "componentes"]},
        "md2": {"enum": ["no", "documento", "polar", "ambos"]},
        "omitir_contacto": {"type": ["integer", "null"], "minimum": 1},
    }
    execution.update({key: {"type": "boolean"} for key in (
        "graficos", "sensibilidad", "analisis_adicionales", "auditar_historicos", "validacion_estricta")})
    assets = []
    for kind, content in (("csv", "contenido"), ("json", "contenido"), ("xlsx", "base64")):
        spec = {"type": ["string", "object", "array"] if kind == "json" else "string",
                **({"contentEncoding": "base64"} if kind == "xlsx" else {"maxLength": 4194304})}
        assets.append(objeto({"tipo": {"const": kind}, content: spec}, required=["tipo", content], additionalProperties=False))
    properties = {
        "$schema": {"type": "string"}, "formato": {"const": "DMCVA_MENU"}, "version": {"const": 1},
        "id": {"type": "string", "pattern": "^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$"},
        "nombre": {"type": "string", "minLength": 1, "maxLength": 180},
        "descripcion": {"type": "string"}, "plantilla": {"type": "string"},
        "creado": {"type": "string"}, "actualizado": {"type": "string"},
        "configuracion": objeto(cfg, required=["masas", "mision", "aerodinamica", "propulsion", "solver"],
                                **{"not": {"required": ["carpeta_base_datos"]}}, additionalProperties=True),
        "estimaciones": objeto({
            "version": {"type": "integer"}, "activo": {"type": "boolean"},
            "edicion": {"enum": ["edicion_6", "edicion_7"]}, "clase": {"type": "string"},
            "permitir_mezcla_ediciones": {"type": "boolean"}, "permitir_fuera_dominio": {"type": "boolean"},
            "estrategia_aerodinamica": {"enum": list(ESTRATEGIAS_AERODINAMICAS)},
            "origen_swet_s": {"enum": ["seleccion", "geometria_actual"]}, "entradas": objeto(),
            "parametros": objeto(propertyNames={"enum": list(PARAMETROS)}, additionalProperties=selector),
            "componentes": objeto(propertyNames={"enum": ["ala", "fuselaje", "cola_horizontal", "cola_vertical", "tren_principal", "tren_morro"]}, additionalProperties=objeto()),
        }, additionalProperties=True),
        "mision_tramos": {"type": "array", "maxItems": 2000, "items": objeto(
            mission, required=["nombre", "tipo", "grupo"], additionalProperties={"type": ["string", "number", "boolean", "null"]})},
        "ejecucion": objeto(execution, required=list(execution), additionalProperties=False),
        "comparacion": objeto({"excel": deepcopy(path), "referencia_real": {"type": ["string", "null"]}}, additionalProperties=False),
        "archivos": objeto(maxProperties=50, propertyNames={"pattern": r"^[a-zA-Z0-9áéíóúÁÉÍÓÚñÑ][a-zA-Z0-9áéíóúÁÉÍÓÚñÑ _.-]{0,119}$"}, additionalProperties={"oneOf": assets}),
        "referencias_reales": {"type": "array", "items": objeto({
            "id": {"type": "string"}, "nombre": {"type": "string"}, "fuente": {"type": ["string", "array", "object"]},
            "condiciones": {"type": ["string", "object"]}, "datos": objeto(additionalProperties={"type": ["number", "null"]}),
            "roles": objeto(), "nota": {"type": "string"},
        }, required=["id", "nombre", "datos"], additionalProperties=True)},
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Proyecto DMCVA_MENU v1",
        "description": "Contrato estructural del menú. El programa comprueba además rutas existentes, dependencias históricas, misión y dominio físico. Este archivo no se usa para ejecutar código.",
        **objeto(properties, required=["formato", "version", "id", "nombre", "configuracion", "estimaciones", "mision_tramos", "ejecucion", "comparacion", "archivos", "referencias_reales"], additionalProperties=False),
        "allOf": [
            condicion_ejecucion("md2", {"enum": ["documento", "polar", "ambos"]}, {"etapa": {"const": "initial_sizing"}}),
            condicion_ejecucion("modo", {"const": "verificar_aeronave"}, {"etapa": {"const": "integrado"}}),
            condicion_ejecucion("etapa", {"const": "first_order"}, {"perfil_estimacion": {"not": {"const": "componentes"}}}),
            condicion_ejecucion("etapa", {"enum": ["first_order", "initial_sizing"]}, {
                "sensibilidad": {"const": False}, "analisis_adicionales": {"const": False}}),
            condicion_ejecucion("md2", {"const": "no"}, {"omitir_contacto": {"type": "null"}}),
            {
                "if": objeto({"ejecucion": objeto({"etapa": {"enum": ["first_order", "initial_sizing"]}}, required=["etapa"])}),
                "then": objeto({"mision_tramos": {"not": {"contains": objeto({"tipo": {"const": "reabastecimiento"}}, required=["tipo"])}}}),
            },
        ],
    }


def generar():
    escribir("esquema_proyecto.json", esquema())
    store = AlmacenProyectos(ROOT)
    examples = []
    for template, name, identifier in (
        ("zara_inicial", "Ejemplo Zara · dimensionamiento inicial", "ejemplo_zara_inicial"),
        ("historico_6", "Ejemplo Zara · históricos Raymer 6", "ejemplo_zara_historico6"),
        ("zara_inicial", "Ejemplo docente · 18 bloques académicos", "ejemplo_academicos_docentes")):
        project = store.nuevo(template, name)
        project["id"] = identifier
        project["comparacion"]["referencia_real"] = "b747_8i"
        project["descripcion"] = "Proyecto completo editable. Mantenga unidades y procedencia; revise las limitaciones de la guía."
        if identifier == "ejemplo_academicos_docentes":
            project["configuracion"]["academicos"] = {item["id"]: item["plantilla"] for item in catalogo(ROOT)["academicos"]}
            project["descripcion"] = "Ejemplos numéricos docentes, no entradas verificadas del VVIP. Use Análisis académicos para evaluar los 18 bloques; certificación permanece fuera de alcance."
        examples.append(project)
    project = store.nuevo("integrado", "Ejemplo Zara · verificación integrada de avión fijo")
    project["id"] = "ejemplo_integrado_zara"
    cfg = json.loads((ROOT / "datos/ejemplos/caso_integrado_Zara.json").read_text(encoding="utf-8-sig"))
    project["configuracion"] = cfg
    project["ejecucion"].update(etapa="integrado", modo="verificar_aeronave")
    project["comparacion"]["referencia_real"] = "b747_8i"
    project["descripcion"] = "Evalúa el avión fijado de initial sizing con el perfil propuesto. Conserva los incumplimientos conocidos de trim y drag de descenso; no es un caso certificado ni una masa predicha."
    project["estimaciones"] = json.loads((ROOT / cfg["estimaciones"]["archivo"]).read_text(encoding="utf-8-sig"))
    project["estimaciones"].update(cfg["estimaciones"].get("opciones", {}))
    with (ROOT / cfg["mision"]["archivo_segmentos"]).open(encoding="utf-8-sig", newline="") as stream:
        project["mision_tramos"] = list(csv.DictReader(stream, delimiter=";"))
    examples.append(project)
    for project in examples:
        project.pop("creado", None)
        project.pop("actualizado", None)
        validation = store.validar(project)
        if not validation["valido"]:
            raise ValueError(project["id"] + ": " + str(validation))
        escribir(project["id"] + ".json", project)
        print(project["id"] + ": validación del menú satisfecha")
    print("Esquema escrito; parámetros reconocidos:", len(PARAMETROS))


if __name__ == "__main__":
    generar()
