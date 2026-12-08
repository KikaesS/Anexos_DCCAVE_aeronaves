"""Lectores de las salidas de ALAS 1.3.1.

Cada lector devuelve registros neutros, sin decidir el capítulo de la memoria:

* ``Escalar``: una magnitud con clave estable entre ejecuciones.
* ``Tabla``: filas homogéneas (barridos de AVL, capa límite de MSES, cabina).
* ``Aviso``: hallazgo de la verificación física del registro de ejecución.

Las claves son estables para que dos ejecuciones se alineen fila a fila.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

NUMERO = r"[-−]?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?"


@dataclass(frozen=True)
class Escalar:
    clave: str
    valor: Any
    unidad: str
    fuente: str


@dataclass
class Tabla:
    nombre: str
    fuente: str
    columnas: list[str]
    filas: list[list[Any]] = field(default_factory=list)


@dataclass(frozen=True)
class Aviso:
    nivel: str
    texto: str
    actual: float | None
    limite: float | None
    unidad: str
    fuente: str


def numero(texto: str) -> float:
    """Convierte un número de ALAS (con comas de millar o signo tipográfico)."""
    return float(texto.replace("−", "-").replace(",", ""))


# ── Unidades por sufijo de clave ────────────────────────────────────────────
_SUFIJOS = [
    ("_kg_m2", "kg·m²"), ("_m_s2", "m/s²"), ("_m_s", "m/s"), ("_pct_mac", "% MAC"),
    ("_kg_m3", "kg/m³"), ("_m2", "m²"), ("_m3", "m³"), ("_kg", "kg"), ("_deg", "°"),
    ("_nmi", "nmi"), ("_pa", "Pa"), ("_kn", "kN"), ("_hz", "Hz"), ("_n", "N"),
    ("_s", "s"), ("_m", "m"), ("_l", "L"),
]


def unidad_de(clave: str) -> str:
    hoja = clave.split(".")[-1].lower()
    hoja = re.sub(r"\[.*?\]", "", hoja)
    if ".inertia_cg_kg_m2." in clave:
        return "kg·m²"
    if ".component_masses_kg." in clave or ".operating_items_kg." in clave or ".systems_kg." in clave:
        return "kg"
    if ".mass_coordinates_m." in clave or clave.endswith("physical_cg_m"):
        return "m"
    for sufijo, unidad in _SUFIJOS:
        if hoja.endswith(sufijo):
            return unidad
    return ""


# ── design_database.json ────────────────────────────────────────────────────
_ETIQUETAS_LISTA = ("id", "state", "name", "kind")


def aplanar_json(datos: Any, fuente: str, prefijo: str = "") -> list[Escalar]:
    """Aplana un JSON en escalares; las listas de objetos usan su id como índice."""
    salida: list[Escalar] = []

    def recorrer(obj: Any, ruta: str) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                recorrer(v, f"{ruta}.{k}" if ruta else k)
        elif isinstance(obj, list):
            if obj and all(isinstance(e, (int, float)) and not isinstance(e, bool) for e in obj):
                if len(obj) <= 3:
                    for i, e in enumerate(obj):
                        salida.append(Escalar(f"{ruta}[{'xyz'[i] if len(obj) == 3 else i}]", e,
                                              unidad_de(ruta), fuente))
                else:
                    for i, e in enumerate(obj):
                        salida.append(Escalar(f"{ruta}[{i}]", e, unidad_de(ruta), fuente))
                return
            for i, e in enumerate(obj):
                etiqueta = str(i)
                if isinstance(e, dict):
                    for campo in _ETIQUETAS_LISTA:
                        if isinstance(e.get(campo), str):
                            etiqueta = e[campo]
                            break
                recorrer(e, f"{ruta}[{etiqueta}]")
        else:
            if isinstance(obj, str) and len(obj) > 400:
                return  # transcripciones de solvers: no son resultados
            salida.append(Escalar(ruta, obj, unidad_de(ruta), fuente))

    recorrer(datos, prefijo)
    return salida


def leer_database(carpeta: Path) -> list[Escalar]:
    ruta = carpeta / "design_database.json"
    return aplanar_json(json.loads(ruta.read_text(encoding="utf-8")), "design_database.json")


# ── run.log ─────────────────────────────────────────────────────────────────
_PAR_INTERNO = re.compile(rf"([A-Za-z][\w/\- ]*?)\s*=\s*({NUMERO})\s*([^\s,)]*)")
_UNIDAD = re.compile(r"^(kg|m\^2|m|deg|%|N|s|Hz|kt|nm|t)$")


def _valores_resumen(nombre: str, resto: str, fuente: str, seccion: str = "") -> list[Escalar]:
    base = "runlog." + (f"{seccion}." if seccion else "")
    clave = base + re.sub(r"[^a-z0-9]+", "_", nombre.lower()).strip("_")
    numeros = re.findall(rf"({NUMERO})\s*([A-Za-z%^0-9]*)", resto.split("(")[0])
    salida: list[Escalar] = []
    if not numeros:
        return [Escalar(clave, resto.strip(), "", fuente)]
    if len(numeros) > 2 and "/" not in nombre and "->" not in resto:
        return [Escalar(clave, resto.strip(), "", fuente)]  # listas (ángulos no convergidos)
    partes = [p.strip() for p in nombre.split("/")]
    if len(partes) > 1 and len(numeros) == len(partes):
        comun = numeros[-1][1] if all(not u for _, u in numeros[:-1]) and len(set(partes)) == len(partes) else ""
        for i, (parte, (valor, unidad)) in enumerate(zip(partes, numeros)):
            # «Root / break / tip chord ... m»: unidad común; «ribs / spacing : 32 / 1.10 m»: propia.
            unidad = unidad if (unidad or i == len(numeros) - 1) else (comun if "chord" in nombre else "")
            subclave = re.sub(r"[^a-z0-9]+", "_", parte.lower()).strip("_")
            salida.append(Escalar(f"{clave}.{subclave}", numero(valor),
                                  (unidad if _UNIDAD.match(unidad or "-") else "").replace("^2", "²"), fuente))
    else:
        valor, unidad = numeros[0]
        if unidad and not _UNIDAD.match(unidad):
            unidad = ""
        salida.append(Escalar(clave, numero(valor), unidad.replace("^2", "²"), fuente))
        if "->" in resto:  # "14.08 m semispan; sweep 41.7 -> 41.7 deg"
            for sub, (v, _u) in zip(("flecha_interior", "flecha_exterior"), numeros[1:3]):
                salida.append(Escalar(f"{clave}.{sub}", numero(v), "deg", fuente))
    if "(" in resto:
        for sub, valor, unidad in _PAR_INTERNO.findall(resto[resto.index("("):]):
            subclave = re.sub(r"[^a-z0-9]+", "_", sub.lower()).strip("_")
            salida.append(Escalar(f"{clave}.{subclave}", numero(valor),
                                  unidad if _UNIDAD.match(unidad or "-") else "", fuente))
    return salida


def leer_runlog(carpeta: Path) -> tuple[list[Escalar], list[Aviso]]:
    texto = (carpeta / "run.log").read_text(encoding="utf-8", errors="replace")
    escalares: list[Escalar] = []
    avisos: list[Aviso] = []
    vistos: set[str] = set()
    seccion = "resumen"
    for linea in texto.splitlines():
        if linea.startswith("--- "):
            seccion = re.sub(r"[^a-z0-9]+", "_", linea.strip("- ").lower()).strip("_")[:30]
            continue
        m = re.match(r"\s+- (WARNING|ERROR): (.*)$", linea)
        if m:
            if linea in vistos:
                continue
            vistos.add(linea)
            nivel, cuerpo = m.groups()
            a = re.search(rf"actual ({NUMERO})\s*([^,]*), limit ({NUMERO})\s*([^)]*)\)", cuerpo)
            avisos.append(Aviso(nivel, cuerpo, numero(a.group(1)) if a else None,
                                numero(a.group(3)) if a else None,
                                a.group(2).strip() if a else "", "run.log"))
            continue
        m = re.match(r"^\s{0,2}([A-Za-z][A-Za-z0-9 /().\-]*?)\s*:\s+(.+)$", linea)
        if not m or linea.startswith(("Wrote", "Saved")):
            continue
        nombre, resto = m.groups()
        if re.search(r"status|boundary|balance", nombre, re.I) and seccion == "resumen":
            clave = "runlog." + re.sub(r"[^a-z0-9]+", "_", nombre.lower()).strip("_")
            escalares.append(Escalar(clave, resto.strip(), "", "run.log"))
            for sub, valor, unidad in re.findall(rf"([A-Za-z|][\w|/ -]*?) ({NUMERO})\s*(%|N|m/s\^2|m/s|m|kg)?(?=[ ,;)]|$)", resto):
                sub = re.sub(r"[^a-z0-9]+", "_", sub.lower()).strip("_")
                if sub:
                    escalares.append(Escalar(f"{clave}.{sub}", numero(valor), unidad or "", "run.log"))
            continue
        escalares.extend(_valores_resumen(nombre, resto, "run.log",
                                          "" if seccion == "resumen" else seccion))
    # Claves únicas: el resumen repite «Sweep» en dos líneas.
    unicos: dict[str, Escalar] = {}
    for e in escalares:
        clave, n = e.clave, 2
        while clave in unicos:
            clave, n = f"{e.clave}_{n}", n + 1
        unicos[clave] = Escalar(clave, e.valor, e.unidad, e.fuente)
    return list(unicos.values()), avisos


# ── AVL ─────────────────────────────────────────────────────────────────────
def leer_avl(carpeta: Path) -> Tabla:
    tabla = Tabla("AVL: barrido en ángulo de ataque (fuerzas totales)", "avl/*.ft", [])
    filas: list[dict[str, float]] = []
    for ruta in sorted((carpeta / "avl").glob("*.ft")):
        fila: dict[str, float] = {}
        for linea in ruta.read_text(encoding="utf-8", errors="replace").splitlines():
            if "|" not in linea:
                continue
            izq, der = linea.split("|", 1)
            nombres = [n.strip() for n in der.split(",") if n.strip()]
            valores = re.findall(NUMERO, izq)
            if der.strip().startswith("Trefftz"):
                nombres = ["CLff", "CDff", "CYff", "e"]
            if len(nombres) == len(valores):
                for n, v in zip(nombres, valores):
                    fila.setdefault(n, numero(v))
        if fila:
            filas.append(fila)
    if filas:
        tabla.columnas = list(dict.fromkeys(k for f in filas for k in f))
        filas.sort(key=lambda f: f.get("Alpha", 0.0))
        tabla.filas = [[f.get(c) for c in tabla.columnas] for f in filas]
    return tabla


# ── MSES ────────────────────────────────────────────────────────────────────
def leer_mses(carpeta: Path) -> tuple[list[Escalar], list[Tabla]]:
    escalares: list[Escalar] = []
    tablas: list[Tabla] = []
    for nombre in ("polar_diagnostics.json", "pressure_diagnostics.json"):
        ruta = carpeta / "mses" / nombre
        if not ruta.exists():
            continue
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        polar = {k: v for k, v in datos.items()
                 if isinstance(v, list) and v and all(isinstance(e, (int, float)) for e in v)}
        if polar and nombre.startswith("polar"):
            columnas = list(polar)
            n = max(len(v) for v in polar.values())
            tablas.append(Tabla("MSES: polar del perfil", f"mses/{nombre}", columnas,
                                [[polar[c][i] if i < len(polar[c]) else None for c in columnas]
                                 for i in range(n)]))
        escalares.extend(e for e in aplanar_json(
            {k: v for k, v in datos.items() if k not in polar and k not in ("points", "solver_attempts")},
            f"mses/{nombre}", f"mses.{nombre.split('_')[0]}")
            if not e.clave.endswith("osmap_path"))
    ruta = carpeta / "mses" / "bl_dump.txt"
    if ruta.exists():
        lineas = ruta.read_text(encoding="utf-8", errors="replace").splitlines()
        cabecera = lineas[0].lstrip("#").split()
        filas = [[numero(v) for v in l.split()] for l in lineas if l.strip() and not l.startswith("#")]
        filas = [f for f in filas if len(f) == len(cabecera)]
        tablas.append(Tabla("MSES: capa límite sobre el perfil", "mses/bl_dump.txt", cabecera, filas))
    return escalares, tablas


# ── Cabina y perfil ─────────────────────────────────────────────────────────
def leer_cabina(carpeta: Path) -> tuple[list[Escalar], Tabla]:
    datos = json.loads((carpeta / "payload_layout.json").read_text(encoding="utf-8"))
    capa = datos["layout"]
    resumen = {k: v for k, v in capa["summary"].items()}
    resumen.update({k: capa[k] for k in ("total_mass_kg", "cg_x_m", "cg_y_m") if k in capa})
    for clave in ("classes", "deck_utilization"):
        if isinstance(resumen.get(clave), list):
            resumen[clave] = "; ".join(f"{a}: {b}" for a, b in resumen[clave])
    escalares = [Escalar(e.clave, e.valor, "t" if e.clave.endswith("_t") else e.unidad, e.fuente)
                 for e in aplanar_json(resumen, "payload_layout.json", "cabina")]
    columnas = ["kind", "label", "deck", "center_x", "center_y", "center_z", "length", "width",
                "height", "mass_kg", "abreast"]
    filas = []
    for it in capa["items"]:
        g = it.get("geometry_m", {})
        meta = it.get("meta", {})
        filas.append([it.get("kind"), it.get("label"), it.get("deck") or meta.get("deck"),
                      g.get("center_x"), g.get("center_y"), g.get("center_z"), g.get("length"),
                      g.get("width"), g.get("height"), it.get("mass_kg"), meta.get("abreast")])
    return escalares, Tabla("Cabina: elementos colocados (posición en m, masa en kg)",
                            "payload_layout.json", columnas, filas)


ENTRADAS_CONFIGURACION = ("performance.cl_max", "control_surfaces.", "requirements.target_static_margin",
                          "requirements.cg_range_pct_mac", "requirements.min_physical_static_margin")


def leer_entradas(carpeta: Path) -> list[Escalar]:
    """Entradas de la configuración efectiva que ALAS no calcula pero usa (CLmax, mandos)."""
    datos = json.loads((carpeta / "payload_layout.json").read_text(encoding="utf-8"))
    return [Escalar("entrada." + e.clave, e.valor, e.unidad, "payload_layout.json (effective_config)")
            for e in aplanar_json(datos.get("effective_config", {}), "")
            if e.clave.startswith(ENTRADAS_CONFIGURACION) and not e.clave.endswith("_source")]


def leer_perfil(carpeta: Path) -> Tabla:
    tabla = Tabla("Perfil de raíz del ala (coordenadas x/c, y/c)", "airfoils/optimized_root.dat",
                  ["x/c", "y/c"])
    ruta = carpeta / "airfoils" / "optimized_root.dat"
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf-8").splitlines()[1:]:
            v = linea.split()
            if len(v) == 2:
                tabla.filas.append([float(v[0]), float(v[1])])
    return tabla
