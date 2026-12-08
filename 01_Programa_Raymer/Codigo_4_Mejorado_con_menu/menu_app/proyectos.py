"""Proyectos JSON reproducibles; nunca se interpreta código de sus entradas."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import hashlib
import json
import math
import os
import re
import threading
import time
import uuid
import zipfile


MAX_JSON_BYTES = 12 * 1024 * 1024
MAX_CSV_BYTES = 4 * 1024 * 1024
_ID = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$")
_ARCHIVOS_CONFIG = {
    "masas.archivo_payload", "masas.archivo_inventario_vvip",
    "masas.archivo_reparto_vacio", "mision.archivo_segmentos",
    "propulsion.archivo_mapa_motor", "propulsion.archivo_catalogo_tsfc", "geometria.archivo_zonas_cabina",
    "estimaciones.archivo", "archivo_modelo_componentes",
    "academicos.polar_externa.archivo",
}
_EXTENSIONES_DATOS = {".json", ".csv", ".txt", ".md", ".html", ".png", ".svg", ".pdf", ".xlsx"}
_IO_LOCK = threading.RLock()


def _ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _id_seguro(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("Identificador inválido")
    return value


def _dentro(path, directory):
    path, directory = Path(path).resolve(), Path(directory).resolve()
    if not path.is_relative_to(directory):
        raise ValueError("La ruta debe permanecer dentro de su carpeta")
    return path


def _json_puro(value, depth=0):
    if depth > 45:
        raise ValueError("JSON demasiado anidado")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("Las claves JSON deben ser texto")
            _json_puro(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > 60000:
            raise ValueError("Lista JSON demasiado larga")
        for item in value:
            _json_puro(item, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Todos los números deben ser finitos")
    elif value is not None and not isinstance(value, (str, int, float, bool)):
        raise ValueError("El proyecto sólo admite valores JSON")


def _leer_json(path):
    path = Path(path)
    if path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError("El JSON supera el límite de tamaño")
    with _IO_LOCK:
        content = path.read_text(encoding='utf-8-sig')
    value = json.loads(content)
    _json_puro(value)
    return value


def _escribir_json(path, value):
    _json_puro(value)
    data = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    if len(data.encode("utf-8")) > MAX_JSON_BYTES:
        raise ValueError("El proyecto supera el límite de tamaño")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(data, encoding="utf-8")
        for attempt in range(12):
            try:
                with _IO_LOCK:
                    os.replace(temp, path)
                break
            except PermissionError:
                # Windows puede retener brevemente el archivo durante una
                # lectura concurrente o la inspección del antivirus.
                if attempt == 11:raise
                time.sleep(min(.02 * (attempt+1), .15))
    finally:
        if temp.exists():
            temp.unlink()


def _ruta_datos(root, value):
    if not isinstance(value, str):
        raise ValueError("Las referencias de archivos deben ser texto")
    if not value:
        return None
    normal = value.replace("\\", "/")
    relative = PurePosixPath(normal)
    if relative.is_absolute() or ":" in normal or ".." in relative.parts or relative.parts[0] != "datos":
        raise ValueError("Referencia no permitida; use archivos de datos/ o un CSV embebido")
    path = _dentro(Path(root) / normal, Path(root) / "datos")
    if not path.is_file() or path.suffix.lower() not in {".json", ".csv"}:
        raise ValueError("No existe el archivo de datos autorizado: " + value)
    return path


def _validar_config(root, config, prefix="", assets=None):
    if not isinstance(config, dict):
        raise ValueError("La configuración debe ser un objeto JSON")
    for key, value in config.items():
        if key == '_ayuda':
            continue
        path = prefix + "." + key if prefix else key
        if key == "carpeta_base_datos":
            raise ValueError("carpeta_base_datos no se admite en proyectos del menú")
        if key.startswith("_") and key != "_ayuda":
            raise ValueError("No se admiten claves internas: " + path)
        if path in _ARCHIVOS_CONFIG:
            if isinstance(value, str) and value.startswith("asset:"):
                if value[6:] not in (assets or {}):
                    raise ValueError("No existe el archivo embebido: " + value)
            else:
                _ruta_datos(root, value)
        elif (key.startswith('archivo_') or key == 'archivo') and value and isinstance(value, str):
            raise ValueError('Referencia de archivo no reconocida: ' + path)
        elif isinstance(value, dict):
            _validar_config(root, value, path, assets)


def _xlsx_seguro(data):
    import io
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if len(archive.infolist()) > 4000 or sum(x.file_size for x in archive.infolist()) > 80 * 1024 * 1024:
                raise ValueError("Libro demasiado grande")
            names = [n.lower().replace("\\", "/") for n in archive.namelist()]
            # Objetos OLE y ajustes de impresora del libro docente son datos
            # opacos: nuestro lector sólo evalúa XML, nunca los abre/ejecuta.
            if any("vba" in n or n.startswith("xl/externallinks/") or n.endswith((".exe", ".dll", '.com', '.vbs', '.ps1')) for n in names):
                raise ValueError("Sólo se admiten XLSX sin macros ni enlaces externos")
            if "xl/workbook.xml" not in names:
                raise ValueError("El archivo no es un libro XLSX")
    except zipfile.BadZipFile as exc:
        raise ValueError("Libro XLSX inválido") from exc
    return data


EJECUCION_DEFAULT = {
    "etapa": "initial_sizing", "modo": "dimensionar", "perfil_estimacion": "conservar",
    "graficos": True, "sensibilidad": False, "analisis_adicionales": False,
    "md2": "no", "omitir_contacto": None, "auditar_historicos": False,
    "validacion_estricta": False,
}
PLANTILLAS = {
    "zara_inicial": ("Zara · initial sizing calibrado", "datos/casos_zara/initial_calibrado.json", "initial_sizing"),
    "first_order": ("Zara · primer orden", "datos/casos_zara/primer_orden.json", "first_order"),
    "historico_6": ("Zara · histórico sexta edición", "datos/casos_zara/historico_6.json", "first_order"),
    "integrado": ("Zara · verificación integrada del avión fijo", "datos/ejemplos/caso_integrado_Zara.json", "integrado"),
    "base_vvip": ("VVIP · base integrada editable", "datos/requisitos.json", "integrado"),
    "pdf1_v4b_motor_fijo": ("PDF1 · Loftin con motor fijo", "datos/casos_pdf_sizing/pdf1_v4b_motor_fijo.json", "initial_sizing"),
    "pdf2_raymer_v4_first_order": ("PDF2 · Raymer primer orden", "datos/casos_pdf_sizing/pdf2_raymer_v4_first_order.json", "first_order"),
    "pdf2_raymer_v4_first_order_refinado": ("PDF2 · Raymer primer orden refinado", "datos/casos_pdf_sizing/pdf2_raymer_v4_first_order_refinado.json", "first_order"),
    "pdf2_raymer_v4_initial": ("PDF2 · Raymer dimensionamiento inicial", "datos/casos_pdf_sizing/pdf2_raymer_v4_initial.json", "initial_sizing"),
}


class AlmacenProyectos:
    """Cada proyecto se guarda en un único JSON portátil, sin rutas arbitrarias."""

    def __init__(self, root, storage=None):
        self.root = Path(root).resolve()
        self.storage = Path(storage or self.root / "proyectos").resolve()
        self.storage.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def plantillas(self):
        return [{"id": key, "nombre": spec[0], "etapa": spec[2]} for key, spec in PLANTILLAS.items()
                if (self.root / spec[1]).is_file()]

    def nuevo(self, plantilla="zara_inicial", nombre=None):
        import csv
        aliases = {"initial": "zara_inicial", "initial_sizing": "zara_inicial", "zara": "zara_inicial", "fo": "first_order", "baseVVIP": "base_vvip"}
        plantilla = aliases.get(plantilla, plantilla)
        from .catalogo import SOLVERS
        templates = dict(PLANTILLAS)
        templates.update({s['id']: (s['nombre'], s['ruta_config'], s['etapas'][0]) for s in SOLVERS if (self.root / s['ruta_config']).is_file()})
        if plantilla not in templates:
            raise ValueError("Plantilla desconocida")
        label, relative, stage = templates[plantilla]
        config = _leer_json(self.root / relative)
        reference = config.get("estimaciones", {}).get("archivo", "datos/opciones_estimacion.json")
        estimates = _leer_json(_ruta_datos(self.root, reference)) if reference else {}
        # Las opciones parciales de una plantilla no deben borrar los demás
        # selectores del archivo base. Es la misma combinación que usa el motor.
        from ecuaciones.entradas_mejorado import combinar
        estimates = combinar(estimates, config.get("estimaciones", {}).get("opciones", {}))
        mission_file = config.get("mision", {}).get("archivo_segmentos", "datos/segmentos_mision.csv")
        with _ruta_datos(self.root, mission_file).open(encoding="utf-8-sig", newline="") as stream:
            mission = list(csv.DictReader(stream, delimiter=";"))
        execution = deepcopy(EJECUCION_DEFAULT)
        execution["etapa"] = stage
        execution["modo"] = config.get("analisis", {}).get("modo", "dimensionar")
        return {
            "formato": "DMCVA_MENU", "version": 1, "id": uuid.uuid4().hex,
            "nombre": nombre or label, "descripcion": "", "plantilla": plantilla,
            "creado": _ahora(), "actualizado": _ahora(), "configuracion": config,
            "estimaciones": estimates, "mision_tramos": mission, "ejecucion": execution,
            "comparacion": {"excel": "datos/referencia/A-C_Preliminary_Sizing.xlsx", "referencia_real": "" if plantilla.startswith(('pdf1_','pdf2_')) else "b747_8i"},
            "archivos": {}, "referencias_reales": [],
        }

    def validar(self, proyecto):
        import base64
        errors, warnings = [], []
        context = {}
        try:
            _json_puro(proyecto)
            if not isinstance(proyecto, dict):
                raise ValueError("El proyecto debe ser un objeto JSON")
            if proyecto.get("formato") != "DMCVA_MENU" or proyecto.get("version") != 1:
                raise ValueError("Formato o versión de proyecto no compatible")
            _id_seguro(proyecto.get("id"))
            if not isinstance(proyecto.get("nombre"), str) or not proyecto["nombre"].strip() or len(proyecto["nombre"]) > 180:
                raise ValueError("El nombre debe tener entre 1 y 180 caracteres")
            if len(json.dumps(proyecto, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_JSON_BYTES:
                raise ValueError("El proyecto supera el límite de tamaño")
            assets = proyecto.get("archivos", {})
            if not isinstance(assets, dict) or len(assets) > 50:
                raise ValueError("archivos debe ser un objeto con hasta 50 archivos")
            for name, spec in assets.items():
                if not re.fullmatch(r"[a-zA-Z0-9áéíóúÁÉÍÓÚñÑ][a-zA-Z0-9áéíóúÁÉÍÓÚñÑ _.-]{0,119}", name) or name in {".", ".."}:
                    raise ValueError("Nombre de archivo embebido inválido")
                if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))} or name.endswith((' ','.')):
                    raise ValueError('Nombre de archivo reservado en Windows')
                if not isinstance(spec, dict):
                    raise ValueError("Archivo embebido inválido")
                ext = Path(name).suffix.lower()
                if ext == ".csv" and spec.get("tipo") == "csv":
                    content = spec.get("contenido")
                    if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_CSV_BYTES or "\x00" in content:
                        raise ValueError("CSV embebido inválido o demasiado grande")
                elif ext == '.json' and spec.get('tipo') == 'json':
                    content = spec.get('contenido')
                    if isinstance(content, str):
                        content = json.loads(content)
                    if not isinstance(content, (dict, list)):
                        raise ValueError('El archivo JSON debe contener un objeto o lista')
                    _json_puro(content)
                elif ext == ".xlsx" and spec.get("tipo") == "xlsx":
                    _xlsx_seguro(base64.b64decode(spec.get("base64", ""), validate=True))
                else:
                    raise ValueError("Sólo se admiten archivos CSV, JSON y XLSX sin macros")
            config = proyecto.get("configuracion")
            _validar_config(self.root, config, assets=assets)
            for section in ("masas", "mision", "aerodinamica", "propulsion", "solver"):
                if not isinstance(config.get(section), dict):
                    errors.append("Falta la sección de configuración: " + section)
            initial = config.get("initial_sizing", {})
            if isinstance(initial, dict) and "punto_diseno" in initial:
                point = initial["punto_diseno"]
                if not isinstance(point, dict):
                    errors.append("initial_sizing.punto_diseno debe ser un objeto")
                else:
                    if point.get("metodo", "legacy") not in {"legacy", "loftin_pdf1", "raymer_v4"}:
                        errors.append("Método de punto inicial no admitido")
                    if point.get("criterio", "manual") not in {"manual", "minimo_tw", "maximo_ws", "motor_fijo"}:
                        errors.append("Criterio de punto inicial no admitido")
                    if not isinstance(point.get("aplicar", False), bool):
                        errors.append("initial_sizing.punto_diseno.aplicar debe ser verdadero o falso")
            estimates = proyecto.get("estimaciones", {})
            if not isinstance(estimates, dict):
                errors.append("estimaciones debe ser un objeto")
            else:
                from ecuaciones.raymer import PARAMETROS
                for key, spec in estimates.get("parametros", {}).items():
                    if key not in PARAMETROS:
                        errors.append("Parámetro desconocido: " + key)
                    elif not isinstance(spec, dict) or spec.get("modo", "modelo_actual") not in {"modelo_actual", "manual", "historico"}:
                        errors.append("Selector inválido: " + key)
                    elif spec.get("modo") == "manual" and (isinstance(spec.get('valor'),bool) or not isinstance(spec.get("valor"), (int, float))):
                        errors.append("Falta el valor manual: " + key)
            mission = proyecto.get("mision_tramos", [])
            if not isinstance(mission, list) or len(mission) > 2000 or any(not isinstance(r, dict) for r in mission):
                errors.append("mision_tramos debe contener hasta 2000 filas de misión")
            elif not mission:
                errors.append('La misión debe incluir al menos la fracción inicial y los tramos requeridos')
            else:
                valid_types = {'fraccion', 'crucero', 'ascenso', 'step_climb', 'descenso', 'trayectoria', 'alternativo', 'espera', 'reserva_tiempo', 'reabastecimiento'}
                reserve = False
                for i, row in enumerate(mission, 1):
                    if row.get('tipo') not in valid_types:
                        errors.append(f'Tramo {i}: tipo desconocido')
                    if row.get('grupo') not in {'mision', 'reserva'}:
                        errors.append(f'Tramo {i}: grupo debe ser mision o reserva')
                    if reserve and row.get('grupo') == 'mision':
                        errors.append(f'Tramo {i}: las reservas deben ir al final')
                    reserve = reserve or row.get('grupo') == 'reserva'
                if mission[0].get('tipo') != 'fraccion':
                    errors.append('El primer tramo debe ser tipo fraccion')
            execution = {**EJECUCION_DEFAULT, **proyecto.get("ejecucion", {})}
            unknown = set(execution) - set(EJECUCION_DEFAULT)
            if unknown:
                errors.append("Opciones de ejecución desconocidas: " + ", ".join(sorted(unknown)))
            enums = {"etapa": {"first_order", "initial_sizing", "integrado"}, "modo": {"dimensionar", "verificar_aeronave"}, "perfil_estimacion": {"conservar", "manual", "historico_6", "historico_7", "componentes"}, "md2": {"no", "documento", "polar", "ambos"}}
            for key, allowed in enums.items():
                if execution.get(key) not in allowed:
                    errors.append("Opción inválida: " + key)
            for key in ("graficos", "sensibilidad", "analisis_adicionales", "auditar_historicos", "validacion_estricta"):
                if not isinstance(execution.get(key), bool):
                    errors.append("La opción " + key + " debe ser verdadero o falso")
            if execution["md2"] != "no" and execution["etapa"] != "initial_sizing":
                errors.append("MD2 requiere la etapa initial_sizing")
            if execution['modo'] == 'verificar_aeronave' and execution['etapa'] != 'integrado':
                errors.append('Verificar aeronave fija requiere la etapa integrado')
            if execution['etapa'] != 'integrado' and any(r.get('tipo') == 'reabastecimiento' for r in mission):
                errors.append('Los contactos por tramos requieren integrado; para MD2 use initial_sizing sin contactos MD1')
            omitted = execution.get("omitir_contacto")
            if omitted is not None and (isinstance(omitted, bool) or not isinstance(omitted, int) or omitted < 1 or execution["md2"] == "no"):
                errors.append("Omitir contacto requiere MD2 y un número de contacto positivo")
            if execution["perfil_estimacion"] == "componentes" and execution["etapa"] == "first_order":
                errors.append("Componentes requiere initial_sizing o integrado")
            if execution['etapa'] == 'first_order' and estimates.get('activo') is False and execution['perfil_estimacion'] == 'conservar':
                errors.append('Primer orden necesita los selectores activos: active «Aplicar las selecciones de este proyecto» en Parámetros o aplique un perfil compatible')
            if estimates.get('activo', False):
                # Comprobar las incompatibilidades científicas de los
                # selectores antes de arrancar el proceso de cálculo.
                # La estrategia puede derivar e/L/D o anular auxiliares; no
                # supone que cada fila declarada sea una entrada independiente.
                from ecuaciones.raymer import cargar_catalogo, validar_opciones
                selected = deepcopy(estimates)
                if execution['etapa'] == 'first_order':
                    selected['estrategia_aerodinamica'] = 'raymer_first_order'
                    policy = config.get('primer_orden', {}).get('metodo_vacio', 'selector')
                    if policy in {'basico', 'refinado'}:
                        selected.setdefault('parametros', {})['masas.fraccion_vacio'] = {
                            'modo':'historico', 'correlacion':'fraccion_vacio_' + ('basica' if policy == 'basico' else 'refinada'),
                            'edicion':selected.get('edicion','edicion_6')}
                        selected['parametros']['masas.vacio_sin_crew_kg'] = {'modo':'modelo_actual'}
                    if any(spec.get('modo','modelo_actual') != 'modelo_actual' for spec in selected.get('componentes', {}).values()):
                        errors.append('Primer orden necesita vacío global: desactive las sustituciones de pesos por componentes en Parámetros')
                try:
                    validar_opciones(selected, cargar_catalogo(self.root))
                except (ValueError, TypeError, KeyError, AttributeError) as exc:
                    errors.append('Selectores de Parámetros incompatibles: ' + str(exc))
            if execution["etapa"] != "integrado" and execution["analisis_adicionales"]:
                errors.append("Los análisis adicionales del solver sólo se aplican en integrado")
            if execution['etapa'] != 'integrado' and execution['sensibilidad']:
                errors.append('La sensibilidad con redimensionamiento sólo está disponible en integrado')
            if execution['etapa'] != 'integrado':
                warnings.append('La misión preliminar usa alcance, fracciones y reservas del JSON; el CSV sólo se emplea para validar compatibilidad, no integra esta trayectoria')
            if execution['etapa'] == 'first_order':
                weight_policy = config.get('primer_orden', {}).get('metodo_vacio', 'selector')
                if weight_policy in {'basico', 'refinado'}:
                    warnings.append('Primer orden: metodo_vacio=' + weight_policy + ' fija la correlación global de vacío; para respetar la fila de vacío de Parámetros elija metodo_vacio=selector')
                warnings.append('Primer orden infiere e para mantener coherencia entre CD0 y L/D. No calcula el layout, CLmax de campo ni las restricciones del matching')
            if execution["etapa"] == "integrado":
                warnings.append("Integrado utiliza los tramos CSV; Mach y altitud de cada fila prevalecen sobre los valores generales")
            comparison = proyecto.get("comparacion", {})
            excel = comparison.get("excel") if isinstance(comparison, dict) else None
            if excel and excel.startswith("asset:"):
                if excel[6:] not in assets or not excel.lower().endswith(".xlsx"):
                    errors.append("La referencia Excel debe identificar un XLSX embebido")
            elif excel:
                target = _dentro(self.root / excel, self.root / "datos")
                if target.suffix.lower() != ".xlsx":
                    errors.append("La referencia Excel debe ser un archivo XLSX")
                elif not target.is_file():
                    warnings.append("No se encontró el Excel de referencia; importe un XLSX para compararlo")
            if not isinstance(proyecto.get("referencias_reales", []), list):
                errors.append("referencias_reales debe ser una lista")
            context = {"etapa": execution["etapa"], "modo": execution["modo"], "filas_mision": len(mission), "archivos_embebidos": len(assets), "md2": execution["md2"]}
        except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError) as exc:
            errors.append(str(exc))
        return {"valido": not errors, "errores": errors, "avisos": warnings, "contexto": context}

    def guardar(self, proyecto):
        validation = self.validar(proyecto)
        if not validation["valido"]:
            raise ValueError("; ".join(validation["errores"]))
        saved = deepcopy(proyecto)
        saved["actualizado"] = _ahora()
        saved.setdefault("creado", saved["actualizado"])
        saved["ejecucion"] = {**EJECUCION_DEFAULT, **saved.get("ejecucion", {})}
        with self._lock:
            _escribir_json(self.storage / (saved["id"] + ".json"), saved)
        return saved

    def cargar(self, identificador):
        path = _dentro(self.storage / (_id_seguro(identificador) + ".json"), self.storage)
        return _leer_json(path)

    def listar(self):
        rows = []
        for path in self.storage.glob("*.json"):
            try:
                project = self.cargar(path.stem)
                rows.append({k: project.get(k, "") for k in ("id", "nombre", "descripcion", "actualizado", "creado", "plantilla")})
            except (ValueError, OSError):
                continue
        return sorted(rows, key=lambda row: row["actualizado"], reverse=True)

    def importar(self, proyecto):
        if isinstance(proyecto, (str, bytes)):
            proyecto = json.loads(proyecto)
        project = deepcopy(proyecto)
        project["id"] = uuid.uuid4().hex
        project["creado"] = _ahora()
        return self.guardar(project)

    def duplicar(self, identificador, nombre=None):
        project = self.cargar(identificador)
        project["nombre"] = nombre or project["nombre"] + " · copia"
        return self.importar(project)

    def exportar_json(self, identificador):
        return json.dumps(self.cargar(identificador), ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")

    def exportar_zip(self, identificador, ejecuciones=None):
        """Devuelve bytes ZIP de datos; ejecuciones son carpetas ya autorizadas."""
        import io
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("proyecto.json", self.exportar_json(identificador))
            for folder in ejecuciones or []:
                folder = _dentro(folder, self.root / "ejecuciones_menu")
                for path in sorted(folder.rglob("*")):
                    if path.is_file() and not path.is_symlink() and path.suffix.lower() in _EXTENSIONES_DATOS:
                        path = _dentro(path, folder)
                        if path.suffix.lower() == ".xlsx":
                            _xlsx_seguro(path.read_bytes())
                        archive.write(path, "ejecuciones/" + folder.name + "/" + path.relative_to(folder).as_posix())
        return payload.getvalue()
