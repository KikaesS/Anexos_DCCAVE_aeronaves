# Complemento de ALAS (protocolo process v1): optimizador de perfiles MK2.
#
#   stdin : {"protocol": 1, "inputs": {nombre: numero}, "design": {...}}
#   stdout: {"outputs": {nombre: numero}, "messages": [texto]}
#   stderr: texto libre
#
# modo 0: abre la interfaz en una ventana propia (servicio local desligado de este proceso).
# modo 1: cribado de perfiles sin interfaz hasta "limite_perfiles".
# modo 2: resume el ultimo caso.
# modo 3: elige el archivo JSON del avion (guardado desde ALAS).
#
# ALAS solo envia en "design" el preset y el vector de diseno; el avion completo sale de ese archivo.
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

PORT = 8766
ADDON_DIR = Path(__file__).resolve().parent
EXE_NAME = "OptimizadorPerfilesMK2.exe"
CATALOG_REL = Path("data") / "selig.txt"
DEFAULT_MACH = 0.85
DEFAULT_ALTITUDE_M = 10668.0
POLL_S = 2.0
# Perfiles del cribado corto: supercriticos o transonicos de ala, sin los de rotor.
# Con mas perfiles que esta lista, MK2 elige por si mismo en el catalogo elegible.
PRIORIDAD = ["rae2822", "sc20712", "sc20710", "sc20610", "cast102", "dfvlrr4", "sc20612",
             "sc20714", "sc20614", "whitcomb", "sc20414", "sc20412", "sc20410", "sc21010"]
# Entrada del complemento, criterio de MK2 y peso por defecto.
PESOS = (("peso_cd", "cd_at_target", 40.0), ("peso_onda", "wave_cd_at_target", 20.0),
         ("peso_cm", "cm_abs_at_target", 20.0), ("peso_clmax", "cl_max_sampled", 20.0))
ESPESORES = {"root": (0.098, 0.142), "kink": (0.098, 0.142), "tip": (0.08, 0.123)}
SECCIONES = (("root", "raiz"), ("kink", "quiebro"), ("tip", "punta"))


# ALAS rechaza la respuesta si falta alguna salida declarada en addon.toml.
SALIDAS = ("perfiles_validos",) + tuple(
    f"{n}_{s}" for n in ("nota", "cd_mejor") for _, s in SECCIONES)


def weights_from(inputs):
    """Pesos no negativos; si todos son nulos se usan los valores por defecto."""
    w = {c: max(0.0, float(inputs.get(e, d))) for e, c, d in PESOS}
    w = {c: v for c, v in w.items() if v > 0}
    return w or {c: d for _, c, d in PESOS}


def log(text):
    print(text, file=sys.stderr, flush=True)


def work_dir():
    """Carpeta de trabajo (config, avion y resultados), fuera de la carpeta del complemento."""
    env = os.environ.get("OPTIMIZADOR_PERFILES_HOME")
    if env:
        base = Path(env)
    else:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = Path(local) / "OptimizadorPerfilesMK2"
    base.mkdir(parents=True, exist_ok=True)
    return base


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def local_appdata():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")


def detect_mses(messages):
    prefs = local_appdata() / "ALAS" / "tool-preferences.json"
    try:
        mses = Path(read_json(prefs)["mses_dir"])
    except (OSError, ValueError, KeyError, TypeError):
        messages.append("No se pudo leer mses_dir de %LOCALAPPDATA%\\ALAS\\tool-preferences.json.")
        return None
    if not (mses / "mses.exe").is_file():
        messages.append(f"mses.exe no existe en {mses}.")
        return None
    return mses


def _version_key(path):
    nums = tuple(int(n) for n in re.findall(r"\d+", path.stem))
    return (nums, path.stat().st_mtime)


def running_alas():
    """Ruta del ejecutable de ALAS en marcha (Windows), si existe."""
    if os.name != "nt":
        return None
    script = (
        "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'alas*.exe' } "
        "| Select-Object -First 1 -ExpandProperty ExecutablePath"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(out) if out and Path(out).is_file() else None


def detect_alas(mses, messages):
    env = os.environ.get("OPTIMIZADOR_PERFILES_ALAS")
    if env and Path(env).is_file():
        return Path(env)
    found = running_alas()
    if found:
        return found
    candidates = []
    roots = []
    if mses:
        roots.append(mses.parent / "ALAS")
        roots.append(mses.parent)
    roots.append(local_appdata() / "Programs" / "ALAS")
    for root in roots:
        candidates += [Path(p) for p in glob.glob(str(root / "alas*.exe"))]
        candidates += [Path(p) for p in glob.glob(str(root / "ALAS.exe"))]
    candidates = [c for c in candidates if c.is_file()]
    if candidates:
        return max(candidates, key=_version_key)
    messages.append("No se encontro el ejecutable de ALAS; definir OPTIMIZADOR_PERFILES_ALAS.")
    return None


def design_value(design, *path, default):
    node = design
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return default
        node = node[key]
    return node if isinstance(node, (int, float)) and not isinstance(node, bool) else default


def own_aircraft(work):
    return work / "avion" / "avion_propio.json"


def vector_of(design):
    """Vector de diseno de un archivo de avion de ALAS."""
    node = design
    for key in ("optimizer", "design_space", "initial_design"):
        node = node.get(key) if isinstance(node, dict) else None
    return node if isinstance(node, dict) else {}


def vector_differences(a, b, tol=0.005):
    """Variables numericas comunes que difieren en mas de una fraccion tol."""
    out = []
    for key in sorted(set(a) & set(b)):
        x, y = a[key], b[key]
        if all(isinstance(v, (int, float)) for v in (x, y)):
            if abs(x - y) > tol * max(abs(x), abs(y), 1e-6) and abs(x - y) > 1e-6:
                out.append(key)
    return out


def resolve_aircraft(design, work, messages):
    """Avion que se calcula: diseno completo, archivo propio o preset con su vector."""
    design = design if isinstance(design, dict) else {}
    if "geometry" in design or "requirements" in design:
        return {k: v for k, v in design.items() if k != "alas_workspace"}
    vector = design.get("design_vector") or {}
    if own_aircraft(work).is_file():
        own = read_json(own_aircraft(work))
        own.pop("alas_workspace", None)
        messages.append(f"Avión: {own_aircraft(work)}.")
        diff = vector_differences(vector_of(own), vector)
        if vector and diff:
            messages.append("Aviso: el avión abierto en ALAS difiere del archivo en "
                            + ", ".join(diff) + ". Se calcula el del archivo; con la acción 3 se cambia.")
        return own
    preset = str(design.get("preset") or "").strip()
    if preset:
        messages.append(f"Avión: preset {preset} con las 16 variables del diseño abierto. Los demás cambios "
                        "no llegan al complemento; para un avión propio, acción 3.")
        out = {"preset": preset}
        if vector:
            out["optimizer"] = {"design_space": {"initial_design": vector}}
        return out
    messages.append("ALAS no envía el avión propio: guardarlo como JSON y elegirlo con la acción 3.")
    return None


def build_config(request, work, messages):
    """Guarda el diseno recibido y escribe la configuracion de MK2."""
    inputs = request.get("inputs") or {}
    design = request.get("design")
    aircraft = work / "avion" / "diseno_alas.json"
    aircraft.parent.mkdir(parents=True, exist_ok=True)
    resolved = resolve_aircraft(design, work, messages)
    if resolved:
        aircraft.write_text(json.dumps(resolved, indent=2), encoding="utf-8")
    elif aircraft.is_file():
        aircraft.unlink()
    design = resolved
    mses = detect_mses(messages)
    alas = detect_alas(mses, messages)
    catalog = ADDON_DIR / CATALOG_REL
    weights = weights_from(inputs)
    cfg = {
        "alas_exe": str(alas or ""),
        "mses_dir": str(mses or ""),
        "osmap_path": str(mses / "osmapDP.dat") if mses else "",
        "catalog_path": str(catalog),
        "mach": design_value(design or {}, "requirements", "cruise_mach", default=DEFAULT_MACH),
        "altitude_m": design_value(
            design or {}, "requirements", "cruise_altitude_m", default=DEFAULT_ALTITUDE_M),
        "section": "all",
        "comparison_mode": "target",
        "cl_targets": {
            "root": float(inputs.get("cl_raiz", 0.60)),
            "kink": float(inputs.get("cl_quiebro", 0.79)),
            "tip": float(inputs.get("cl_punta", 0.75)),
        },
        "weights": weights,
        "criteria_order": list(weights),
        "normalization": "minmax",
        "section_constraints": {s: {"min_thickness": a, "max_thickness": b}
                                for s, (a, b) in ESPESORES.items()},
        "alpha_halfwidth_deg": 5,
        "alpha_points": 11,
        "timeout_seconds": 1800,
        "workers": int(min(4, max(1, round(float(inputs.get("trabajadores", 4)))))),
        "unknown_policy": "provisional",
    }
    if aircraft.is_file():
        cfg["aircraft_file"] = str(aircraft)
    for key in ("alas_exe", "mses_dir", "osmap_path"):
        if not cfg[key]:
            cfg.pop(key)
    return cfg


def exe_path():
    return Path(os.environ.get("OPTIMIZADOR_PERFILES_EXE") or ADDON_DIR / EXE_NAME)


def port_open(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def spawn_detached(command, cwd):
    """Lanza un proceso desligado de este (y, si la tarea de Windows lo permite, de su trabajo)."""
    if os.name != "nt":
        return subprocess.Popen(command, cwd=cwd, start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
    base = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED, NEW_PROCESS_GROUP, NO_WINDOW
    for flags in (base | 0x01000000, base):  # BREAKAWAY_FROM_JOB primero
        try:
            return subprocess.Popen(command, cwd=cwd, creationflags=flags,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, close_fds=True)
        except OSError:
            continue  # sin permiso para desligarse de la tarea: segundo intento
    raise OSError("No se pudo lanzar el servicio de la interfaz")


def service_busy():
    """True si la interfaz abierta tiene un calculo en marcha; None si no responde."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/state", timeout=3) as f:
            job = json.load(f).get("job") or {}
    except (OSError, ValueError, AttributeError):
        return None
    state = str(job.get("state") or job.get("status") or "idle").lower()
    return state in ("running", "starting", "queued", "preparing", "cancelling", "canceling")


def stop_service(work):
    """Cierra el servicio lanzado por este complemento (solo si el PID es de MK2)."""
    try:
        pid = int((work / "servicio.pid").read_text())
    except (OSError, ValueError):
        return False
    flt = ["tasklist", "/FI", f"PID eq {pid}", "/FI", f"IMAGENAME eq {EXE_NAME}", "/NH"]
    try:
        if str(pid) not in subprocess.run(flt, capture_output=True, text=True, timeout=15).stdout:
            return False
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return False
    for _ in range(20):
        if not port_open(PORT):
            return True
        time.sleep(0.25)
    return False


def browser_app():
    """Edge o Chrome, para abrir la interfaz en una ventana sin barras."""
    roots = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for root in roots:
            if root and (Path(root) / rel).is_file():
                return Path(root) / rel
    return None


def open_window(work, url):
    """Ventana propia; si no hay Edge ni Chrome, el navegador por defecto."""
    app = browser_app()
    if app is None:
        webbrowser.open(url)
        return False
    try:
        spawn_detached([str(app), f"--app={url}", f"--user-data-dir={work / 'ventana'}",
                        "--window-size=1500,950", "--no-first-run",
                        "--no-default-browser-check", "--disable-sync"], str(work))
        return True
    except OSError as error:
        log(f"Ventana propia no disponible: {error}")
        webbrowser.open(url)
        return False


def mode_gui(request, work, messages):
    cfg = build_config(request, work, messages)
    # La ventana parte de la elección manual con la lista propia.
    cfg.update({"scan_mode": "pilot", "pilot_limit": len(PRIORIDAD), "profile_names": ", ".join(PRIORIDAD)})
    (work / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    url = f"http://127.0.0.1:{PORT}"
    exe = exe_path()
    if not exe.is_file():
        messages.append(f"Falta {exe}.")
        return {}
    launch = os.environ.get("OPTIMIZADOR_PERFILES_NO_LAUNCH") != "1"
    if port_open(PORT):
        if launch and service_busy() is False:
            stop_service(work)
        if port_open(PORT):
            messages.append("El optimizador ya estaba abierto y calculando: conserva su configuración.")
    if launch and not port_open(PORT):
        service = spawn_detached([str(exe), "gui", "--project", str(work), "--port", str(PORT),
                                  "--no-browser", "--idle-exit", "600"], str(work))
        (work / "servicio.pid").write_text(str(service.pid))
        for _ in range(40):
            if port_open(PORT):
                break
            time.sleep(0.25)
        else:
            messages.append("El optimizador no respondió en 10 s.")
            return {}
    if launch:
        open_window(work, url)
    messages.append("Optimizador abierto en su ventana. Seguir los pasos 1 a 4.")
    messages.append(f"Si no aparece, abrir {url} en el navegador.")
    return {}


def ask_file(initial):
    """Dialogo de Windows para elegir el JSON del avion; cadena vacia si se cancela."""
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return filedialog.askopenfilename(parent=root, title="Avión guardado desde ALAS (JSON)",
                                          initialdir=initial, filetypes=[("JSON", "*.json")])
    finally:
        root.destroy()


def mode_aircraft(request, work, messages):
    """Copia el archivo elegido como avion propio."""
    name = ask_file(str(Path.home() / "Documents"))
    if not name:
        messages.append("Sin cambios: no se eligió ningún archivo.")
        return {}
    try:
        data = read_json(name)
    except (OSError, ValueError) as error:
        messages.append(f"No se puede leer {name}: {error}")
        return {}
    if not isinstance(data, dict) or "geometry" not in data:
        messages.append(f"{name} no es un avión de ALAS (falta geometry).")
        return {}
    target = own_aircraft(work)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(name, target)
    messages.append(f"Avión propio elegido: {name}.")
    return {}


def newest_case(work):
    cases = [p for p in (work / "resultados").glob("*") if (p / "case.json").is_file()]
    return max(cases, key=lambda p: p.stat().st_mtime) if cases else None


def summarize_case(case):
    """Perfiles validos y mejor Cd por seccion a partir de raw_results.json."""
    try:
        rows = read_json(case / "raw_results.json")
    except (OSError, ValueError):
        return 0, {}, []
    rows = rows if isinstance(rows, list) else rows.get("rows", [])
    per_profile = {}
    best = {}
    for row in rows:
        ok = row.get("success") is True
        per_profile.setdefault(row.get("profile"), []).append(ok)
        cd = (row.get("metrics") or {}).get("cd_at_target")
        if ok and isinstance(cd, (int, float)) and cd > 0:
            section = row.get("section")
            if section not in best or cd < best[section][0]:
                best[section] = (cd, row.get("profile"))
    valid = [p for p, oks in per_profile.items() if len(oks) >= 3 and all(oks)]
    return len(valid), best, sorted(valid)


FIJOS = {"cast102": "CAST 10-2", "dfvlrr4": "DFVLR R-4", "whitcomb": "Whitcomb integral",
         "n0012": "NACA 0012", "n0011sc": "NACA 0011 SC", "k1": "Grumman K-1", "k2": "Grumman K-2",
         "k3": "Grumman K-3", "nlr7301": "NLR 7301", "nasasc2-0714": "SC(2)-0714 (modelo)"}


def nice_name(name):
    """Designación legible de un perfil del catálogo."""
    n = str(name or "")
    if n in FIJOS:
        return FIJOS[n]
    if re.fullmatch(r"sc2\d{4}", n):
        return f"SC(2)-{n[3:]}"
    for prefix, label in (("rae", "RAE "), ("naca", "NACA ")):
        if n.startswith(prefix) and n[len(prefix):].isdigit():
            return label + n[len(prefix):]
    return n


def ranking_lines(case, top=5):
    """Clasificación por sección, en texto, para el panel de ALAS."""
    try:
        rows = read_json(case / "ranking.json").get("results", [])
    except (OSError, ValueError, AttributeError):
        return []
    lines, single = [], True
    for section, title in (("root", "RAÍZ"), ("kink", "QUIEBRO"), ("tip", "PUNTA")):
        good = sorted((r for r in rows if r.get("section") == section
                       and isinstance(r.get("score"), (int, float))), key=lambda r: -r["score"])
        if not good:
            lines.append(f"{title}: ningún perfil clasificado.")
            continue
        lines.append(f"{title} ({len(good)} perfil{'es' if len(good) > 1 else ''})")
        single = single and len(good) == 1
        for i, row in enumerate(good[:top], 1):
            m = row.get("metrics") or {}
            parts = [f"   {i}. {nice_name(row.get('profile'))}: nota {row['score']:.1f}"]
            for key, label, fmt in (("cd_at_target", "Cd", ".5f"), ("cm_abs_at_target", "|Cm|", ".3f"),
                                    ("cl_max_sampled", "Cl máx.", ".2f")):
                if isinstance(m.get(key), (int, float)):
                    parts.append(f"{label} {m[key]:{fmt}}")
            lines.append(" · ".join(parts))
    if single and any("nota" in line for line in lines):
        lines.append("Con un solo perfil la nota no compara: se necesitan dos o más.")
    return lines


def best_scores(case):
    """Mejor nota por seccion (incluye los perfiles provisionales) segun ranking.json."""
    try:
        rows = read_json(case / "ranking.json").get("results", [])
    except (OSError, ValueError, AttributeError):
        return {}
    best = {}
    for row in rows:
        score, section = row.get("score"), row.get("section")
        if isinstance(score, (int, float)) and (section not in best or score > best[section][0]):
            best[section] = (float(score), row.get("profile"))
    return best


def report_case(case, messages):
    """Mensajes y salidas numericas de un caso terminado."""
    count, best, valid = summarize_case(case)
    scores = best_scores(case)
    outputs = {"perfiles_validos": float(count)}
    for section, label in SECCIONES:
        if section in scores:
            outputs[f"nota_{label}"] = scores[section][0]
        if section in best:
            outputs[f"cd_mejor_{label}"] = float(best[section][0])
    messages += ranking_lines(case)
    messages.append("Perfiles con las tres secciones válidas: "
                    + (", ".join(nice_name(p) for p in valid) if valid else "ninguno") + ".")
    messages.append(f"Carpeta: {case}")
    return outputs


def mode_last(request, work, messages):
    """Recoge el ultimo caso de la carpeta de trabajo."""
    case = newest_case(work)
    if case is None:
        messages.append("Todavía no hay ninguna calificación guardada.")
        return {}
    return report_case(case, messages)


def mode_screen(request, work, messages):
    inputs = request.get("inputs") or {}
    limit = int(min(1665, max(1, round(float(inputs.get("limite_perfiles", 3))))))
    cfg = build_config(request, work, messages)
    nombres = ", ".join(PRIORIDAD[:limit]) if limit <= len(PRIORIDAD) else ""
    cfg.update({"scan_mode": "pilot", "pilot_limit": limit, "profile_names": nombres})
    exe = exe_path()
    if not exe.is_file():
        messages.append(f"Falta {exe}.")
        return {}
    for key in ("alas_exe", "mses_dir", "aircraft_file"):
        if key not in cfg:
            messages.append(f"No se puede ejecutar el cribado sin {key}.")
            return {}
    config_file = work / "config_cribado.json"
    config_file.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    started = time.time()
    with open(work / "cribado.log", "w", encoding="utf-8") as out:
        process = subprocess.Popen([str(exe), "run", "--project", str(work),
                                    "--config", str(config_file)],
                                   cwd=str(work), stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                time.sleep(POLL_S)
        except BaseException:
            process.kill()
            raise
    case = newest_case(work)
    if case is None or case.stat().st_mtime < started - 5:
        messages.append("El cribado no genero resultados; consultar cribado.log en la carpeta de trabajo.")
        return {}
    return report_case(case, messages)


def handle(request):
    messages = []
    work = work_dir()
    mode = int(round(float((request.get("inputs") or {}).get("modo", 0))))
    try:
        outputs = {1: mode_screen, 2: mode_last, 3: mode_aircraft}.get(mode, mode_gui)(request, work, messages)
    except Exception as error:  # el protocolo exige siempre una respuesta JSON
        log(f"Error: {error!r}")
        messages.append(f"Error: {error}")
        outputs = {}
    if mode in (1, 2) and not outputs:
        messages.append("Sin resultados: las salidas valen 0.")
    outputs = {**dict.fromkeys(SALIDAS, 0.0), **outputs}
    return {"outputs": outputs, "messages": messages}


def main():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    request = json.load(sys.stdin)
    json.dump(handle(request), sys.stdout)
    sys.stdout.flush()


if __name__ == "__main__":
    main()
