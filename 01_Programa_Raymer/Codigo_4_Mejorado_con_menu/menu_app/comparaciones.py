"""Contrastes trazables de resultados; no modifica ni vuelve a ajustar el modelo.

La comparación con el libro utiliza su evaluador de fórmulas existente, sin
automatizar Excel. Cada solicitud conserva informes propios dentro del trabajo.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import quote
import base64
import csv
import html
import json
import math
import time
import uuid

from .proyectos import _ARCHIVOS_CONFIG, _dentro, _escribir_json, _leer_json, _ruta_datos


# Nombres canónicos SI. Ausencia significa dato no calculado, nunca cero.
MAGNITUDES = {
    "mtow_kg": ("Masa conceptual / masa del avión fijado", "kg"),
    "oew_kg": ("Masa operativa en vacío del modelo", "kg"),
    "We_kg": ("Vacío sin tripulación", "kg"),
    "payload_kg": ("Carga de pago", "kg"),
    "combustible_kg": ("Combustible inicial / dimensionado", "kg"),
    "combustible_consumido_kg": ("Combustible consumido", "kg"),
    "combustible_final_kg": ("Combustible al terminar las reservas", "kg"),
    "combustible_recibido_kg": ("Combustible recibido neto", "kg"),
    "combustible_util_kg": ("Capacidad útil de combustible", "kg"),
    "S_m2": ("Superficie alar de referencia", "m²"),
    "b_m": ("Envergadura", "m"),
    "ar": ("Alargamiento alar", "1"),
    "ws_n_m2": ("Carga alar", "N/m²"),
    "tw": ("Relación empuje instalado / peso", "1"),
    "empuje_total_neto_n": ("Empuje total neto instalado de referencia", "N"),
    "empuje_motor_n": ("Empuje por motor sin instalar de referencia", "N"),
    "cd0": ("CD0 limpio", "1"),
    "k": ("Factor de resistencia inducida", "1"),
    "e": ("Eficiencia de Oswald", "1"),
    "ld_max": ("L/D máximo de la polar", "1"),
    "ld_crucero": ("L/D de crucero del sizing", "1"),
    "tsfc_crucero_h_inv": ("TSFC de crucero del sizing", "h⁻¹"),
    "alcance_destino_nmi": ("Alcance hasta el destino", "nmi"),
    "duracion_total_h": ("Duración simulada de la misión", "h"),
}


def _numero(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _obtener(obj, path):
    for key in path.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def _primero(obj, *paths):
    for path in paths:
        value = _obtener(obj, path)
        if _numero(value):
            return value
    return None


def _desviacion(value, target):
    if value is None or not _numero(target) or target == 0:
        return None
    delta = 100 * (value / target - 1)
    return delta if math.isfinite(delta) else None


def metricas(result):
    """Resumen plano y pequeño de los dos esquemas nativos de resultados.

    No infiere una masa a partir de otra, ni confunde combustible quemado con
    combustible inicial, ni empuje neto con rating del motor sin instalar.
    """
    if not isinstance(result, dict):
        return {}
    paths = {
        "mtow_kg": ("m0_kg", "mtow_kg"),
        "oew_kg": ("OEW_modelo_kg", "pesos.oew_vvip_kg"),
        "We_kg": ("We_kg", "pesos.vacio_sin_crew_kg"),
        "payload_kg": ("payload_kg", "pesos.payload_kg"),
        "combustible_kg": ("combustible_kg", "mision.combustible_inicial_kg"),
        "combustible_consumido_kg": ("combustible_quemado_kg", "mision.combustible_consumido_kg"),
        "combustible_final_kg": ("mision.combustible_final_kg",),
        "combustible_recibido_kg": ("mision.combustible_recibido_kg",),
        "combustible_util_kg": ("capacidad_combustible_kg", "geometria.combustible.capacidad_kg"),
        "S_m2": ("S_m2", "geometria.ala.superficie_m2"),
        "b_m": ("b_m", "geometria.ala.envergadura_m"),
        "ar": ("ar", "geometria.ala.ar"),
        "ws_n_m2": ("ws_n_m2", "punto_diseno.ws_n_m2"),
        "tw": ("tw", "punto_diseno.tw"),
        "empuje_total_neto_n": ("empuje_total_neto_n", "geometria.propulsion.empuje_total_neto_n"),
        "empuje_motor_n": ("empuje_motor_sin_instalar_n", "geometria.propulsion.empuje_motor_sin_instalar_n"),
        "cd0": ("cd0_base_limpia", "polar_crucero_final.cd0"),
        "k": ("k", "polar_crucero_final.k"),
        "e": ("e_inferida",),
        "ld_max": ("ld_max", "polar_crucero_final.ld_max_efectivo_limpio"),
        "ld_crucero": ("ld_crucero",),
        "tsfc_crucero_h_inv": ("tsfc_crucero_h_inv",),
        "alcance_destino_nmi": ("mision.alcance_destino_nmi",),
    }
    out = {key: value for key, variants in paths.items()
           if (value := _primero(result, *variants)) is not None}
    seconds = _primero(result, "mision.duracion_total_s")
    if seconds is not None:
        out["duracion_total_h"] = seconds / 3600
    return out


def _referencia(root, value):
    if value in (None, ""):
        return None
    if isinstance(value, str):
        from .catalogo import referencias_reales
        for item in referencias_reales(root):
            if item["id"] == value:
                return item
        raise ValueError("Referencia real desconocida; elija una del catálogo o un objeto con datos y unidades")
    if not isinstance(value, dict):
        raise ValueError("La referencia debe ser su identificador o un objeto JSON")
    reference = deepcopy(value)
    if "tabla" in reference and "datos" not in reference:
        data, units = {}, {}
        for row in reference["tabla"]:
            key = row.get("magnitud", row.get("parametro"))
            if key not in MAGNITUDES:
                raise ValueError("Referencia CSV: magnitud desconocida; use nombres canónicos de la guía")
            try:
                data[key] = float(str(row["valor"]).replace(",", "."))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Referencia CSV: cada fila requiere magnitud, valor y unidad") from exc
            units[key] = row.get("unidad")
        reference.update(datos=data, unidades=units)
    data = reference.get("datos")
    if not isinstance(data, dict):
        raise ValueError("La referencia requiere datos:{mtow_kg:..., S_m2:...} en unidades SI")
    units = reference.get("unidades", {})
    if not isinstance(units, dict) or not isinstance(reference.get("roles", {}), dict):
        raise ValueError("unidades y roles deben ser objetos por magnitud")
    for key, val in data.items():
        if key not in MAGNITUDES:
            raise ValueError("Magnitud de referencia no admitida: " + str(key))
        if val is not None and not _numero(val):
            raise ValueError("La referencia sólo admite números finitos o null: " + key)
        if key in units and units[key] != MAGNITUDES[key][1]:
            raise ValueError("Unidad de referencia incompatible para " + key + ": use " + MAGNITUDES[key][1])
    reference.setdefault("nombre", "Referencia propia")
    reference.setdefault("roles", {})
    return reference


def _reubicar_configuracion(root, gestor, job_id, config, project):
    """Reconecta entradas conocidas a esta copia, sin abrir rutas antiguas.

    El proyecto conserva los nombres lógicos (datos/ o asset:) y la ejecución
    conserva la misión CSV y los assets materializados. Se dejan intactas las
    rutas de procedencia que sólo documentan de dónde vino el cálculo.
    """
    cfg = deepcopy(config)
    if "carpeta_base_datos" in cfg:
        raise ValueError("La comparación del menú no admite redirigir carpeta_base_datos")
    logical_config = project.get("configuracion", {})
    for location in _ARCHIVOS_CONFIG:
        keys = location.split(".")
        parent = cfg
        for key in keys[:-1]:
            parent = parent.get(key) if isinstance(parent, dict) else None
        if not isinstance(parent, dict) or keys[-1] not in parent:
            continue
        value = parent[keys[-1]]
        if value in (None, ""):
            continue
        if not isinstance(value, str):
            raise ValueError("Referencia de archivo no válida: " + location)
        logical = _obtener(logical_config, location)
        if location == "mision.archivo_segmentos":
            try:
                parent[keys[-1]] = str(gestor.archivo(job_id, "entradas/mision.csv"))
                continue
            except FileNotFoundError:
                # Entradas de ensayos antiguos sin misión materializada:
                # sólo se permite la referencia lógica segura del proyecto.
                pass
        asset = logical if isinstance(logical, str) and logical.startswith("asset:") else value
        if asset.startswith("asset:"):
            parent[keys[-1]] = str(gestor.archivo(job_id, "entradas/archivos/" + asset[6:]))
            continue
        # Los snapshots normalizados pueden usar una tabla de opciones distinta
        # a la referencia inicial; una ruta relativa ya normalizada prevalece.
        normal = value.replace("\\", "/")
        if Path(value).is_absolute() or PureWindowsPath(value).is_absolute():
            parts = PurePosixPath(normal).parts
            if "datos" in parts:
                # Sólo conserva el sufijo bajo datos/; nunca abre la raíz
                # absoluta antigua ni acepta salidas hacia otra carpeta.
                normal = PurePosixPath(*parts[parts.index("datos"):]).as_posix()
        if not (normal == "datos" or normal.startswith("datos/")):
            normal = logical
        if not isinstance(normal, str) or not normal:
            raise ValueError("No se puede reubicar la entrada " + location + "; falta su referencia lógica datos/ o asset:")
        parent[keys[-1]] = str(_ruta_datos(root, normal))
    return cfg


def _configuracion(root, gestor, job_id, result, project):
    closed = result.get("configuracion_cerrada")
    if isinstance(closed, dict) and closed.get("aerodinamica"):
        cfg = _reubicar_configuracion(root, gestor, job_id, closed, project)
    else:
        path = gestor.archivo(job_id, "entradas/configuracion_combinada.json")
        from motor_calculo.solver import cargar
        inputs = _reubicar_configuracion(root, gestor, job_id, _leer_json(path), project)
        cfg = cargar(root, path, configuracion=inputs,
                     etapa=project.get("ejecucion", {}).get("etapa"))[0]
    # Las filas históricas o las iteraciones pueden resolver un valor distinto
    # al del JSON previo; el contraste utiliza el valor efectivo del resultado.
    metrics = metricas(result)
    if "ar" in metrics:
        cfg["aerodinamica"]["ar"] = metrics["ar"]
    if "payload_kg" in metrics:
        cfg["masas"]["payload_kg"] = metrics["payload_kg"]
    return cfg


def _excel_path(root, gestor, job_id, project, requested, current_project, out):
    selected = requested
    if selected is True:
        selected = project.get("comparacion", {}).get("excel")
    if not isinstance(selected, str) or not selected:
        raise ValueError("Seleccione un libro Excel incluido o un asset:archivo.xlsx")
    if selected.startswith("asset:"):
        name = selected[6:]
        if Path(name).suffix.lower() != ".xlsx":
            raise ValueError("El asset de comparación debe ser un libro .xlsx")
        # Si se aporta el proyecto abierto, el libro seleccionado puede haber
        # cambiado después del cálculo. Su hash queda en el informe; el avión
        # y su configuración siguen siendo los de la ejecución conservada.
        if isinstance(current_project, dict) and name in current_project.get("archivos", {}):
            validation = gestor.store.validar(current_project)
            if not validation["valido"]:
                raise ValueError("Proyecto del Excel no válido: " + "; ".join(validation["errores"]))
            spec = current_project["archivos"][name]
            if not isinstance(spec, dict) or spec.get("tipo") != "xlsx":
                raise ValueError("El asset de comparación debe ser un libro xlsx incorporado")
            target = _dentro(out / "libro_incorporado.xlsx", out)
            target.write_bytes(base64.b64decode(spec["base64"], validate=True))
            return target
        # Los assets de la ejecución ya están materializados; no se aceptan
        # rutas absolutas del navegador ni se lee fuera de su carpeta.
        try:
            return gestor.archivo(job_id, "entradas/archivos/" + name)
        except FileNotFoundError as exc:
            raise ValueError("El libro incorporado no está en esta ejecución ni en el proyecto actual; guarde y ejecute el proyecto o incorpore el libro") from exc
    normal = selected.replace("\\", "/")
    relative = PurePosixPath(normal)
    if relative.is_absolute() or ":" in normal or ".." in relative.parts or relative.parts[0] != "datos":
        raise ValueError("Referencia no permitida; el libro debe estar bajo datos/ o incorporado como asset")
    path = _dentro(Path(root) / normal, Path(root) / "datos")
    if not path.is_file() or path.suffix.lower() != ".xlsx":
        raise ValueError("El adaptador requiere un archivo .xlsx bajo datos/ o incorporado como asset")
    return path


def _anclas(project, result):
    """Identifica entradas impuestas, sin presumir independencia por coincidir."""
    cfg = project.get("configuracion", {})
    execution = project.get("ejecucion", {})
    fixed = set()
    if execution.get("modo") == "verificar_aeronave" or result.get("modo_analisis") == "verificar_aeronave":
        fixed.update({"mtow_kg", "S_m2", "b_m", "empuje_motor_n", "empuje_total_neto_n"})
    if cfg.get("propulsion", {}).get("modo_empuje") == "fijo":
        fixed.update({"empuje_motor_n", "empuje_total_neto_n"})
    if cfg.get("masas", {}).get("metodo_oew") in {"vacio_manual", "manual"}:
        fixed.update({"oew_kg", "We_kg"})
    selectors = result.get("estimaciones_aplicadas", {})
    for path, names in {
        "masas.vacio": {"oew_kg", "We_kg"},
        "masas.vacio_sin_crew_kg": {"oew_kg", "We_kg"},
        "geometria.superficie_alar_m2": {"S_m2"},
        "geometria.envergadura_m": {"b_m"},
        "aerodinamica.ar": {"ar"},
    }.items():
        if isinstance(selectors.get(path), dict) and selectors[path].get("metodo") == "manual":
            fixed.update(names)
    return fixed


def _escribir_informe(folder, report):
    _escribir_json(folder / "comparacion_menu.json", report)
    with (folder / "comparacion_menu.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["id", "magnitud", "unidad", "trabajo", "valor", "referencia", "diferencia_pct", "rol_referencia", "entrada_impuesta"]
        writer = csv.DictWriter(stream, fields, delimiter=";")
        writer.writeheader()
        for row in report["filas"]:
            for key, val in row["valores"].items():
                writer.writerow({**{field: row.get(field) for field in ("id", "magnitud", "unidad", "referencia", "rol_referencia")},
                                 "trabajo": key, "valor": val, "diferencia_pct": row["diferencia_pct"].get(key),
                                 "entrada_impuesta": key in row.get("entradas_impuestas", [])})
    esc = lambda value: html.escape(str(value))
    text = '<!doctype html><html lang="es"><meta charset="utf-8"><title>Comparación del menú</title>'
    text += '<style>body{font:16px system-ui;max-width:1250px;margin:35px auto;padding:0 20px}table{border-collapse:collapse;width:100%}td,th{padding:9px;border:1px solid #ddd}th{background:#183e59;color:white}.nota{background:#fff6db;padding:12px}a{color:#176177}</style>'
    text += '<h1>Comparación de resultados</h1><p>Desviación = 100 × (valor / referencia − 1). Los límites publicados no son objetivos de error predictivo.</p>'
    text += '<div class="nota">' + ''.join('<p>' + esc(note) + '</p>' for note in report["avisos"]) + '</div>'
    for job in report["trabajos"]:
        text += '<p><strong>' + esc(job["id"]) + '</strong>: ' + esc(job["nombre"]) + ' · ' + esc(job["etapa"]) + '</p>'
    text += '<table><tr><th>Magnitud</th><th>Unidad</th>' + ''.join('<th>' + esc(job["id"]) + '</th>' for job in report["trabajos"]) + '<th>Referencia</th><th>Desviación % por ejecución</th><th>Contexto</th></tr>'
    for row in report["filas"]:
        text += '<tr><td>' + esc(row["magnitud"]) + '</td><td>' + esc(row["unidad"]) + '</td>'
        text += ''.join('<td>' + esc(row["valores"].get(job["id"])) + '</td>' for job in report["trabajos"])
        context = row["interpretacion"]
        if row.get("entradas_impuestas"):
            context += ". Entrada impuesta en: " + ", ".join(row["entradas_impuestas"])
        text += '<td>' + esc(row["referencia"]) + '</td><td>' + esc(row["diferencia_pct"]) + '</td><td>' + esc(context) + '</td></tr>'
    text += '</table><h2>Contrastes del libro Excel</h2>'
    for entry in report["excel"]:
        text += '<p>' + esc(entry["trabajo"]) + ': '
        if entry.get("html_url"):
            # Los informes Excel son hijos de esta carpeta incluso cuando
            # comparan otro trabajo. El vínculo relativo funciona tanto bajo
            # /archivos/ como después de descomprimir el ZIP sin servidor.
            # html_url conserva su ruta de API en el JSON para el menú.
            relative_url = quote("excel_" + entry["trabajo"] + "/comparacion_excel.html", safe="/")
            text += '<a href="' + esc(relative_url) + '">Abrir fórmulas y banco armonizado</a>'
        else:
            text += esc(entry.get("error", "Sin contraste"))
        text += '</p>'
    text += '</html>'
    (folder / "comparacion_menu.html").write_text(text, encoding="utf-8")


def comparar(root, gestor, data):
    """API: {trabajos:[id], referencia:id|objeto|null, excel:ruta|true|null}.

    Devuelve filas, avisos, trabajos, referencia, excel y html_url. El proyecto
    actual opcional sólo aporta un Excel incorporado, no cambia ningún cálculo.
    """
    root = Path(root).resolve()
    ids = data.get("trabajos") if isinstance(data, dict) else None
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 8
            or any(not isinstance(key, str) for key in ids) or len(set(ids)) != len(ids)):
        raise ValueError("Seleccione de una a ocho ejecuciones distintas")
    reference = _referencia(root, data.get("referencia"))
    results, projects, jobs, values, anchors = {}, {}, [], {}, {}
    for key in ids:
        job = gestor.obtener(key)
        if job.get("estado") != "completado":
            raise ValueError("Sólo se comparan ejecuciones completadas: " + key)
        try:
            result = gestor.obtener_resultado(key)
        except FileNotFoundError as exc:
            raise ValueError("La acción " + str(job.get("accion")) + " no exporta un avión; consulte sus propios informes") from exc
        summary = metricas(result)
        if not summary:
            raise ValueError("La ejecución no contiene magnitudes de una aeronave: " + key)
        results[key], values[key] = result, summary
        projects[key] = _leer_json(gestor.archivo(key, "proyecto.json"))
        anchors[key] = _anclas(projects[key], result)
        jobs.append({"id": key, "nombre": job.get("nombre", key),
                     "etapa": result.get("etapa", "integrado"),
                     "modo": result.get("modo_analisis", projects[key].get("ejecucion", {}).get("modo")),
                     "factible_comprobaciones_implementadas": result.get("factible_comprobaciones_implementadas")})
    warnings = ["Comparar magnitudes no homologa modelos: iguale misión, reservas, cabina, convención de OEW, rating e instalación del motor.",
                "Masa conceptual, combustible dimensionado y capacidad del tanque son magnitudes distintas; un dato ausente permanece vacío."]
    if reference:
        warnings.append("Los MTOW/MLW/MZFW y ratings publicados son límites; su desviación porcentual no mide exactitud para una misión VVIP distinta.")
        if reference.get("nota"):
            warnings.append(str(reference["nota"]))
        if not reference.get("fuente"):
            warnings.append("La referencia propia no identifica una fuente; sus números no constituyen validación independiente.")
    elif len(ids) > 1:
        warnings.append("Sin referencia real, las desviaciones se calculan respecto a la primera ejecución seleccionada; no representan un error de validación.")
    else:
        warnings.append("Una sola ejecución sin referencia permite consultar magnitudes, pero no calcular desviaciones.")
    if len({job["etapa"] for job in jobs}) > 1:
        warnings.append("Se comparan etapas distintas: primer orden no simula trayectoria, y initial sizing y el integrado pueden emplear hipótesis diferentes.")
    if any(job["modo"] == "verificar_aeronave" for job in jobs):
        warnings.append("En verificar_aeronave, masa, geometría y motor fijados son entradas: la coincidencia con ellos no es un acierto predictivo.")
    if any(anchors.values()):
        warnings.append("Las filas identifican entradas impuestas por ejecución (anclas). Una coincidencia de vacío, geometría o motor manual con la referencia no valida su estimación.")
    if any(job["factible_comprobaciones_implementadas"] is False for job in jobs):
        warnings.append("Alguna ejecución completada incumple comprobaciones físicas implementadas; revise sus resultados antes de aceptar el diseño.")
    if any(job["etapa"] == "first_order" for job in jobs):
        warnings.append("El balance de primer orden no demuestra actuaciones de pista, AAR, estabilidad ni capacidad del motor.")
    rows = []
    ref_data = reference.get("datos", {}) if reference else {}
    roles = reference.get("roles", {}) if reference else {}
    for metric, (label, unit) in MAGNITUDES.items():
        vals = {key: values[key].get(metric) for key in ids}
        target = ref_data.get(metric) if reference else (values[ids[0]].get(metric) if len(ids) > 1 else None)
        if all(val is None for val in vals.values()) and target is None:
            continue
        role = roles.get(metric, "referencia_documental") if reference else ("primera_ejecucion" if len(ids) > 1 else "sin_referencia")
        interpretation = ("Desviación respecto a un límite publicado; no error de predicción" if role == "limite" else
                          "Referencia de entrada: comprobar que no sea un ancla impuesta en el caso" if role == "entrada" else
                          "Diferencia descriptiva; requiere condiciones equivalentes")
        if metric == "empuje_motor_n":
            interpretation += "; rating sin instalar, distinto del empuje neto instalado"
        delta = {key: _desviacion(val, target) for key, val in vals.items()}
        rows.append({"id": metric, "magnitud": label, "unidad": unit, "valores": vals,
                     "referencia": target, "diferencia_pct": delta,
                     "rol_referencia": role, "interpretacion": interpretation,
                     "entradas_impuestas": [key for key in ids if metric in anchors[key]]})
    tag = time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:8]
    folder = _dentro(gestor.archivo(ids[0], "proyecto.json").parent / "comparaciones" / tag,
                     gestor.archivo(ids[0], "proyecto.json").parent)
    folder.mkdir(parents=True, exist_ok=False)
    report = {"version": 1, "trabajos": jobs, "referencia": reference, "filas": rows,
              "avisos": warnings, "excel": [], "convencion": "100*(valor/referencia-1); null si no hay referencia o es cero"}
    excel = data.get("excel")
    if excel not in (None, "", False):
        from herramientas.comparar_excel_mejorado import comparar as comparar_libro
        for key in ids:
            excel_folder = folder / ("excel_" + key)
            excel_folder.mkdir()
            try:
                path = _excel_path(root, gestor, key, projects[key], excel, data.get("proyecto"), excel_folder)
                cfg = _configuracion(root, gestor, key, results[key], projects[key])
                result = comparar_libro(root, cfg, deepcopy(results[key]), path, out=excel_folder)
                url = "/archivos/" + quote(ids[0]) + "/" + quote((excel_folder / "comparacion_excel.html").relative_to(folder.parent.parent).as_posix(), safe="/")
                report["excel"].append({"trabajo": key, "html_url": url, "informe": result})
                if not result["balance_excel_admisible"]:
                    warnings.append("Excel / " + key + ": balance Loftin no físico para estas entradas; no se fuerza equivalencia con una masa negativa.")
            except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
                error = str(exc)
                _escribir_json(excel_folder / "error_excel.json", {"trabajo": key, "error": error})
                report["excel"].append({"trabajo": key, "error": error})
                warnings.append("No se pudo contrastar Excel para " + key + ": " + error)
        warnings.append("Excel: se evalúan las fórmulas del libro con el adaptador existente; el banco de ecuaciones comunes comprueba álgebra, y la comparación entre modelos conserva sus distintas hipótesis. No es ejecución nativa de Microsoft Excel.")
    url = "/archivos/" + quote(ids[0]) + "/" + quote((folder / "comparacion_menu.html").relative_to(folder.parent.parent).as_posix(), safe="/")
    report["html_url"] = url
    _escribir_informe(folder, report)
    return report
