"""Ejecuciones aisladas y no bloqueantes del núcleo existente, sin shell."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import base64
import csv
import hashlib
import io
import json
import os
import signal
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile

from .proyectos import (EJECUCION_DEFAULT, _ARCHIVOS_CONFIG, _ahora, _dentro,
                        _escribir_json, _id_seguro, _leer_json)

ACCIONES = {"calcular", "casos_zara", "auditoria_historicos", "galeria_raymer", "pruebas", "benchmarks", "academicos_solos"}


def _metricas(result):
    from .comparaciones import metricas
    return metricas(result)


def _leer_resultado(path):
    """Los resultados pueden ser mayores que un proyecto de entrada."""
    path = Path(path)
    if path.stat().st_size > 160 * 1024 * 1024:
        raise ValueError('Resultado demasiado grande para el visor; consulte sus CSV e informes')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _comprobaciones(result, state):
    rows = list(result.get("comprobaciones_preliminares", []))
    rows.extend(result.get("comprobaciones", []))
    balance = result.get("comprobaciones_del_balance", {})
    if balance:
        rows.insert(0, {"nombre": "Balance de masas", "cumple": balance.get("balance_cumple"), "detalle": balance})
    feasible = result.get("factible_comprobaciones_implementadas", state.get("factible_comprobaciones_implementadas"))
    return {"filas": rows, "factible_comprobaciones_implementadas": feasible,
            "convergido": state.get("convergido"), "certificacion": False,
            "nota": "Terminar el cálculo y cerrar el balance no demuestran la factibilidad completa ni certifican la aeronave."}


class GestorTrabajos:
    def __init__(self, root, store):
        self.root = Path(root).resolve()
        self.store = store
        self.storage = self.root / "ejecuciones_menu"
        self.storage.mkdir(parents=True, exist_ok=True)
        self._processes = {}
        self._lock = threading.RLock()

    def _folder(self, identificador):
        return _dentro(self.storage / _id_seguro(identificador), self.storage)

    def _save(self, record):
        _escribir_json(self._folder(record["id"]) / "trabajo.json", record)

    def _materializar(self, proyecto, folder):
        entries = folder / "entradas"
        entries.mkdir(parents=True, exist_ok=True)
        _escribir_json(folder / "proyecto.json", proyecto)
        assets = {}
        for name, spec in proyecto.get("archivos", {}).items():
            path = _dentro(entries / "archivos" / name, entries)
            path.parent.mkdir(parents=True, exist_ok=True)
            if spec["tipo"] == "csv":
                path.write_text(spec["contenido"], encoding="utf-8-sig")
            elif spec['tipo'] == 'json':
                content = spec['contenido']
                _escribir_json(path, json.loads(content) if isinstance(content, str) else content)
            else:
                path.write_bytes(base64.b64decode(spec["base64"], validate=True))
            assets[name] = path
        config = deepcopy(proyecto["configuracion"])
        options = {**EJECUCION_DEFAULT, **proyecto.get('ejecucion', {})}
        config.setdefault('analisis', {}).update(etapa=options['etapa'], modo=options['modo'])

        def replace(value, prefix=""):
            if not isinstance(value, dict):
                return
            for key, item in value.items():
                location = prefix + "." + key if prefix else key
                if location in _ARCHIVOS_CONFIG and isinstance(item, str) and item.startswith("asset:"):
                    value[key] = str(assets[item[6:]])
                elif isinstance(item, dict):
                    replace(item, location)
        replace(config)
        baseline = {}
        source = config.get('estimaciones', {}).get('archivo')
        if source:
            baseline = _leer_json(self.root / source)
        from ecuaciones.entradas_mejorado import combinar
        baseline = combinar(baseline, config.get('estimaciones', {}).get('opciones', {}))
        # Un snapshot completo incluye auxiliares que la estrategia actual
        # conserva sin aplicar. Sólo las filas realmente cambiadas son una
        # nueva selección explícita para el normalizador de entradas nativo.
        selected = proyecto.get('estimaciones', {})
        changed = {key: deepcopy(spec) for key, spec in selected.get('parametros', {}).items()
                   if spec != baseline.get('parametros', {}).get(key)}
        config["estimaciones"] = {"opciones": deepcopy(proyecto.get("estimaciones", {}))}
        mission = proyecto.get("mision_tramos", [])
        mission_path = None
        if mission:
            mission_path = entries / "mision.csv"
            fields = list(dict.fromkeys(k for row in mission for k in row))
            with mission_path.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fields, delimiter=";")
                writer.writeheader()
                writer.writerows(mission)
            config.setdefault("mision", {})["archivo_segmentos"] = str(mission_path)
        _escribir_json(entries / "configuracion.json", config)
        _escribir_json(entries / "estimaciones.json", {'parametros': changed})
        _escribir_json(entries / 'estimaciones_completas.json', selected)
        # Permite comprobar qué copia de las ecuaciones y tablas produjo la salida.
        hashes = {}
        for location in ('ecuaciones', 'motor_calculo', 'datos'):
            for path in sorted((self.root / location).rglob('*')):
                if path.is_file() and path.suffix.lower() in {'.py', '.json', '.csv', '.xlsx'}:
                    hashes[path.relative_to(self.root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        hashes['main.py'] = hashlib.sha256((self.root / 'main.py').read_bytes()).hexdigest()
        _escribir_json(entries / 'procedencia_calculo.json', {'sha256': hashes, 'python': sys.version, 'nota': 'No se modifica el núcleo científico al usar el menú'})
        excel = proyecto.get("comparacion", {}).get("excel")
        excel_path = assets.get(excel[6:]) if excel and excel.startswith("asset:") else (self.root / excel if excel else None)
        return entries, mission_path, excel_path

    def iniciar(self, proyecto, accion="calcular"):
        if accion not in ACCIONES:
            raise ValueError("Acción no permitida")
        validation = self.store.validar(proyecto)
        if not validation["valido"]:
            raise ValueError("; ".join(validation["errores"]))
        project = deepcopy(proyecto)
        key = time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:10]
        folder = self._folder(key)
        folder.mkdir(parents=True, exist_ok=False)
        entries, mission, excel = self._materializar(project, folder)
        output = folder / "resultados"
        output.mkdir()
        options = {**EJECUCION_DEFAULT, **project.get("ejecucion", {})}
        if accion in {"calcular", "casos_zara"}:
            command = [sys.executable, "-u", str(self.root / "main.py"), "--salida", str(output)]
            if accion == "casos_zara":
                command.append("--casos-zara")
            else:
                command.extend(["--config", str(entries / "configuracion.json"), "--parametros", str(entries / "estimaciones.json"),
                                "--guardar-configuracion", str(entries / "configuracion_combinada.json"),
                                "--etapa", options["etapa"], "--modo", options["modo"],
                                "--perfil-estimacion", options["perfil_estimacion"]])
                if mission:
                    command.extend(["--mision-csv", str(mission)])
                if options["md2"] != "no":
                    command.extend(["--md2", options["md2"]])
                if options["omitir_contacto"] is not None:
                    command.extend(["--omitir-contacto", str(options["omitir_contacto"])])
                for option, flag in (("analisis_adicionales", "--analisis-adicionales"), ("auditar_historicos", "--auditar-historicos"), ("validacion_estricta", "--validacion-estricta")):
                    if options[option]:
                        command.append(flag)
            if not options["graficos"]:
                command.append("--sin-graficos")
            if not options["sensibilidad"]:
                command.append("--sin-sensibilidad")
            # Excel comparison is explicit through the comparison API. Merely
            # selecting a reference must not make an otherwise valid run fail.
        else:
            if accion == "academicos_solos":
                for job in self.listar():
                    if job.get("proyecto_id") == project["id"] and job.get("estado") == "completado" and job.get('accion') == 'calcular':
                        previous = self._folder(job["id"]) / "resultados" / "resultados.json"
                        prior_project = _leer_json(self._folder(job['id']) / 'proyecto.json')
                        compatible = all(prior_project.get(k) == project.get(k) for k in ('configuracion','estimaciones','mision_tramos','ejecucion','archivos'))
                        # Cambiar únicamente la lista académica no altera la
                        # aeronave, pero exige el resto del caso idéntico.
                        prior_cfg=deepcopy(prior_project['configuracion']);current_cfg=deepcopy(project['configuracion'])
                        prior_cfg.pop('academicos',None);current_cfg.pop('academicos',None)
                        compatible = prior_cfg == current_cfg and all(prior_project.get(k)==project.get(k) for k in ('estimaciones','mision_tramos','ejecucion','archivos'))
                        if previous.is_file() and compatible:
                            shutil.copyfile(previous, entries / 'resultado_referencia.json')
                            break
            command = [sys.executable, "-u", "-m", "menu_app.trabajos", "--worker", accion, str(self.root), str(folder)]
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["MPLBACKEND"] = "Agg"
        env["MPLCONFIGDIR"] = str(folder / "cache_graficos")
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        temp = folder / 'temporales'
        temp.mkdir()
        env['TEMP'] = env['TMP'] = str(temp)
        record = {"id": key, "proyecto_id": project["id"], "nombre": project["nombre"], "accion": accion,
                  "etapa": options['etapa'] if accion == 'calcular' else accion, 'modo': options['modo'] if accion == 'calcular' else None,
                  "estado": "en_curso", "status": "en_curso", "creado": _ahora(), "finalizado": None,
                  "exit_code": None, "avisos": validation["avisos"], "resumen": {}, "comando": command}
        self._save(record)
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            with (folder / "ejecucion.log").open("wb") as log:
                proc = subprocess.Popen(command, cwd=self.root, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=subprocess.STDOUT, shell=False, creationflags=flags,
                                        start_new_session=os.name != "nt")
            with self._lock:
                self._processes[key] = proc
            record["pid"] = proc.pid
            self._save(record)
            threading.Thread(target=self._esperar, args=(key, proc), name="DMCVA-" + key, daemon=True).start()
        except OSError as exc:
            record.update(estado="error", status="error", error=str(exc), finalizado=_ahora())
            self._save(record)
        return self.obtener(key)

    def _esperar(self, key, process):
        code = process.wait()
        with self._lock:
            record = _leer_json(self._folder(key) / "trabajo.json")
            if record["estado"] != "cancelado":
                record["estado"] = "completado" if code in (0, 3) else "error"
            record.update(status=record["estado"], exit_code=code, finalizado=_ahora())
            self._save(record)
            self._processes.pop(key, None)

    def listar(self):
        rows = []
        for path in self.storage.glob("*/trabajo.json"):
            try:
                record = _leer_json(path)
                command = record.get('comando',[])
                for key, flag in (('etapa','--etapa'),('modo','--modo')):
                    if not record.get(key) and isinstance(command,list) and flag in command:
                        position = command.index(flag)+1
                        if position<len(command):record[key]=command[position]
                if record['estado'] == 'en_curso':
                    process = self._processes.get(record['id'])
                    if process is None:
                        record.update(estado='error', status='error')
                    elif process.poll() is not None:
                        status = 'completado' if process.returncode in (0,3) else 'error'
                        record.update(estado=status,status=status,exit_code=process.returncode)
                rows.append({k: record.get(k) for k in ("id", "proyecto_id", "nombre", "accion", "etapa", "modo", "estado", "status", "creado", "finalizado", "exit_code")})
            except (OSError, ValueError):
                continue
        return sorted(rows, key=lambda item: item["creado"], reverse=True)

    def obtener(self, identificador):
        folder = self._folder(identificador)
        record = _leer_json(folder / "trabajo.json")
        process = self._processes.get(identificador)
        if record['estado'] == 'en_curso' and process is not None and process.poll() is not None:
            status = 'completado' if process.returncode in (0,3) else 'error'
            record.update(estado=status,status=status,exit_code=process.returncode,finalizado=_ahora())
        if record["estado"] == "en_curso" and identificador not in self._processes:
            # A previous server instance cannot safely own or terminate this PID.
            record.update(estado="error", status="error", error="Se perdió la supervisión de esta ejecución al reiniciar el menú; revise el registro.")
        log = folder / "ejecucion.log"
        if log.is_file():
            with log.open("rb") as stream:
                stream.seek(max(0, log.stat().st_size - 160000))
                record["log"] = stream.read().decode("utf-8", errors="replace")
        else:
            record["log"] = ""
        result_path = folder / "resultados" / "resultados.json"
        state_path = folder / "resultados" / "estado_ejecucion.json"
        try:
            result = _leer_resultado(result_path) if result_path.is_file() else {}
            state = _leer_json(state_path) if state_path.is_file() else {}
        except ValueError:
            result, state = {}, {}
        record["estado_motor"] = state
        record['etapa'] = result.get('etapa') or ('integrado' if 'mtow_kg' in result else record.get('etapa',record.get('accion')))
        record['modo'] = result.get('modo_analisis',record.get('modo','dimensionar'))
        record["resumen"] = _metricas(result)
        record["comprobaciones"] = _comprobaciones(result, state)
        record["artefactos"] = []
        allowed = {".json", ".csv", ".txt", ".md", ".html", ".png", ".svg", ".pdf", ".xlsx", ".log"}
        for current, directories, files in os.walk(folder):
            directories[:] = sorted(d for d in directories if d not in {'temporales','cache_graficos','__pycache__'})
            for name in sorted(files):
                path = Path(current)/name
                if path.is_symlink() or path.suffix.lower() not in allowed:continue
                try:
                    _dentro(path, folder)
                    size = path.stat().st_size
                except (ValueError, OSError):
                    continue
                record["artefactos"].append({"ruta": path.relative_to(folder).as_posix(), "nombre": path.name,
                                              "tipo": path.suffix.lower()[1:], "bytes": size})
        return record

    def obtener_resultado(self, identificador):
        path = self.archivo(identificador, "resultados/resultados.json")
        return _leer_resultado(path)

    def exportar_zip(self, identificador):
        """Paquete de entradas, resultados y registros de una sola ejecución."""
        folder = self._folder(identificador)
        record = self.obtener(identificador)
        if record['estado'] == 'en_curso':
            raise ValueError('Espere a que termine el cálculo antes de exportarlo')
        target = self.storage / (identificador + '.zip')
        temp = self.storage / (identificador + '.' + uuid.uuid4().hex + '.tmp')
        try:
            with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED) as archive:
                for artifact in record['artefactos']:
                    path = self.archivo(identificador, artifact['ruta'])
                    archive.write(path, artifact['ruta'])
            os.replace(temp, target)
        finally:
            if temp.exists():temp.unlink()
        return target

    def archivo(self, identificador, relative):
        folder = self._folder(identificador)
        if not isinstance(relative, str) or Path(relative).is_absolute() or ":" in relative or ".." in relative.replace("\\", "/").split("/"):
            raise ValueError("Ruta de artefacto no permitida")
        if any(part in {'temporales','cache_graficos','__pycache__'} for part in relative.replace('\\','/').split('/')):
            raise ValueError('Los archivos temporales no son resultados exportables')
        path = _dentro(folder / relative, folder)
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError("El artefacto no existe")
        if path.suffix.lower() not in {".json", ".csv", ".txt", ".md", ".html", ".png", ".svg", ".pdf", ".xlsx", ".log"}:
            raise ValueError("Tipo de artefacto no permitido")
        return path

    def cancelar(self, identificador):
        with self._lock:
            process = self._processes.get(identificador)
            record = _leer_json(self._folder(identificador) / "trabajo.json")
            if process is not None and process.poll() is None:
                record.update(estado="cancelado", status="cancelado", finalizado=_ahora())
                self._save(record)
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False,
                                   creationflags=subprocess.CREATE_NO_WINDOW, timeout=15, check=False)
                else:
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
        return self.obtener(identificador)


def _worker(action, root, folder):
    """Sólo acciones de una lista fija; los argumentos nunca proceden de código JSON."""
    root, folder = Path(root), Path(folder)
    out = folder / "resultados"
    config = _leer_json(folder / "entradas" / "configuracion.json")
    if action == "auditoria_historicos":
        from validacion.auditar_historicos_mejorado import auditar
        data = auditar(root, out)
        _escribir_json(out / "auditoria_historicos.json", data)
        print("Auditoría histórica:", "satisfecha" if data["cumple"] else "hay discrepancias")
        return 0 if data["cumple"] else 3
    if action == "galeria_raymer":
        from herramientas.graficas_raymer import Gallery
        Gallery(root, out).run()
        print("Galería Raymer generada")
        return 0
    if action == "pruebas":
        import ast
        import unittest
        source_files = list(root.glob('*.py'))
        for location in ('ecuaciones','motor_calculo','menu_app','herramientas','validacion','tests'):
            source_files.extend((root/location).rglob('*.py'))
        for path in source_files:
            ast.parse(path.read_text(encoding='utf-8-sig'),filename=str(path))
        suite = unittest.defaultTestLoader.discover(str(root / "tests"))
        answer = unittest.TextTestRunner(verbosity=2).run(suite)
        from validacion.auditar_historicos_mejorado import auditar
        audit=auditar(root,out/'auditoria_historicos')
        success=answer.wasSuccessful() and audit['cumple']
        _escribir_json(out / "pruebas.json", {"ejecutadas": answer.testsRun, "fallos": len(answer.failures), "errores": len(answer.errors), 'omitidas':len(answer.skipped), 'archivos_python_sintaxis':len(source_files), 'auditoria_historica_cumple':audit['cumple'], "cumple": success})
        return 0 if success else 2
    if action == "academicos_solos":
        from ecuaciones.academicos_mejorado import evaluar_academicos
        prior = folder / "entradas" / "resultado_referencia.json"
        reference = _leer_resultado(prior) if prior.exists() else {}
        data = evaluar_academicos(config, reference, root)
        _escribir_json(out / "analisis_academicos.json", data)
        _escribir_json(out / "resultados.json", {"etapa": "academicos_solos", "analisis_academicos": data,
            "resultado_previo_utilizado": prior.exists(), "factible_comprobaciones_implementadas": None})
        print("Bloques académicos:", ", ".join(key + "=" + row["estado"] for key, row in data.items()))
        return 0
    if action == "benchmarks":
        from motor_calculo.solver import cargar
        from ecuaciones.first_order import first_order
        refs = _leer_json(root / "datos/benchmarks51/benchmarks51.json")
        rows = []
        for ref in refs["aeronaves"]:
            path = root / "datos/casos/revision51" / (ref["id"] + ".json")
            if not path.exists():
                continue
            print("Benchmark", ref["id"], flush=True)
            try:
                cfg, _, _, _, segs, _, _ = cargar(root, config_path=path, etapa="first_order")
                result = first_order(root, cfg, segs)
                _escribir_json(out / (ref["id"] + ".json"), result)
                rows.append({"id": ref["id"], "mtow_modelo_kg": result["m0_kg"], "mtow_publicada_kg": ref["mtow_kg"],
                    "diferencia_pct": 100 * (result["m0_kg"] / ref["mtow_kg"] - 1), "oew_modelo_kg": result.get("OEW_modelo_kg"),
                    "oew_publicada_kg": ref.get("oew_kg"), "nota": "Contraste condicionado por misión, reservas, crew y definición de OEW; no es error predictivo independiente."})
            except (ValueError, RuntimeError, ArithmeticError) as exc:
                rows.append({"id": ref["id"], "error": str(exc)})
        _escribir_json(out / "benchmarks.json", {"sin_calibracion": True, "validacion_fisica_completa": False, "aeronaves": rows})
        return 0
    raise ValueError("Acción de trabajo no permitida")


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] != "--worker" or sys.argv[2] not in ACCIONES - {"calcular", "casos_zara"}:
        raise SystemExit("Invocación de trabajo no permitida")
    try:
        raise SystemExit(_worker(sys.argv[2], sys.argv[3], sys.argv[4]))
    except Exception as exc:
        print("ERROR:", str(exc), file=sys.stderr)
        raise
