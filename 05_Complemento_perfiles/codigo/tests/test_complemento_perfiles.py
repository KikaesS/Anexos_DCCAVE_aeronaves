"""Pruebas del main.py del complemento de ALAS optimizador_perfiles.

La petición se simula por stdin; no se lanza ALAS ni el optimizador.
"""
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = _RP("")
MAIN = RAIZ / "09_Aerodinamica" / "complemento_alas" / "optimizador_perfiles" / "main.py"


@pytest.fixture()
def modulo(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("main_perfiles", MAIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    local = tmp_path / "local"
    mses = tmp_path / "mses"
    (local / "ALAS").mkdir(parents=True)
    mses.mkdir()
    (mses / "mses.exe").write_bytes(b"")
    (mses / "osmapDP.dat").write_bytes(b"")
    (local / "ALAS" / "tool-preferences.json").write_text(
        json.dumps({"mses_dir": str(mses)}), encoding="utf-8-sig")
    alas = tmp_path / "alas_v9.9.9.exe"
    alas.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("OPTIMIZADOR_PERFILES_HOME", str(tmp_path / "trabajo"))
    monkeypatch.setenv("OPTIMIZADOR_PERFILES_ALAS", str(alas))
    monkeypatch.setenv("OPTIMIZADOR_PERFILES_NO_LAUNCH", "1")
    mod.mses_esperado = mses
    return mod


def peticion(modo=0.0, **extra):
    inputs = {"modo": modo, "limite_perfiles": 2.0, "cl_raiz": 0.95,
              "cl_quiebro": 0.65, "cl_punta": 0.25, "trabajadores": 2.0}
    inputs.update(extra)
    diseno = {"preset": "", "requirements": {"cruise_mach": 0.84, "cruise_altitude_m": 11000.0}}
    return {"protocol": 1, "inputs": inputs, "design": diseno}


def test_protocolo_por_stdin_devuelve_json_valido(tmp_path):
    entorno = {
        "LOCALAPPDATA": str(tmp_path / "local"),
        "OPTIMIZADOR_PERFILES_HOME": str(tmp_path / "trabajo"),
        "OPTIMIZADOR_PERFILES_NO_LAUNCH": "1",
        "OPTIMIZADOR_PERFILES_EXE": str(tmp_path / "no_existe.exe"),
        "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""),
    }
    resultado = subprocess.run([sys.executable, "-I", str(MAIN)], input=json.dumps(peticion()),
                               capture_output=True, text=True, env=entorno, timeout=60)
    respuesta = json.loads(resultado.stdout)
    assert resultado.returncode == 0
    assert set(respuesta["outputs"].values()) == {0.0}
    assert any("Falta" in m for m in respuesta["messages"])


def test_config_guarda_diseno_y_detecta_herramientas(modulo, tmp_path):
    mensajes = []
    work = modulo.work_dir()
    cfg = modulo.build_config(peticion(), work, mensajes)
    assert mensajes == []
    guardado = json.loads(Path(cfg["aircraft_file"]).read_text(encoding="utf-8"))
    assert guardado["requirements"]["cruise_mach"] == 0.84
    assert cfg["mses_dir"] == str(modulo.mses_esperado)
    assert cfg["osmap_path"].endswith("osmapDP.dat")
    assert cfg["alas_exe"].endswith("alas_v9.9.9.exe")
    assert cfg["mach"] == 0.84 and cfg["altitude_m"] == 11000.0
    assert cfg["cl_targets"] == {"root": 0.95, "kink": 0.65, "tip": 0.25}
    assert cfg["workers"] == 2
    assert cfg["weights"] == {"cd_at_target": 40.0, "wave_cd_at_target": 20.0,
                              "cm_abs_at_target": 20.0, "cl_max_sampled": 20.0}
    assert cfg["catalog_path"].endswith("selig.txt")


def test_trabajadores_se_acotan_entre_1_y_4(modulo):
    work = modulo.work_dir()
    assert modulo.build_config(peticion(trabajadores=0.0), work, [])["workers"] == 1
    assert modulo.build_config(peticion(trabajadores=9.0), work, [])["workers"] == 4


def test_herramientas_ausentes_se_informan(modulo, monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "vacio"))
    monkeypatch.delenv("OPTIMIZADOR_PERFILES_ALAS")
    monkeypatch.setattr(modulo, "running_alas", lambda: None)
    mensajes = []
    cfg = modulo.build_config(peticion(), modulo.work_dir(), mensajes)
    assert "mses_dir" not in cfg and "alas_exe" not in cfg
    assert any("tool-preferences" in m for m in mensajes)
    assert any("ALAS" in m for m in mensajes)


def test_modo_0_escribe_config_y_vuelve(modulo, tmp_path, monkeypatch):
    exe = tmp_path / "fake.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv("OPTIMIZADOR_PERFILES_EXE", str(exe))
    monkeypatch.setattr(modulo, "port_open", lambda p: True)
    respuesta = modulo.handle(peticion(modo=0.0))
    assert set(respuesta["outputs"].values()) == {0.0}
    assert (modulo.work_dir() / "config.json").is_file()
    assert any("8766" in m for m in respuesta["messages"])


def test_resumen_de_caso_cuenta_perfiles_validos(modulo, tmp_path):
    caso = tmp_path / "caso"
    caso.mkdir()
    filas = []
    for perfil, cds in (("sc20610", (0.006, 0.005, 0.004)), ("sc20712", (0.007, 0.0045, 0.0041))):
        for seccion, cd in zip(("root", "kink", "tip"), cds):
            filas.append({"profile": perfil, "section": seccion, "success": True,
                          "metrics": {"cd_at_target": cd}})
    filas.append({"profile": "malo", "section": "root", "success": False, "metrics": {}})
    (caso / "raw_results.json").write_text(json.dumps(filas), encoding="utf-8")
    n, mejor, validos = modulo.summarize_case(caso)
    assert n == 2 and validos == ["sc20610", "sc20712"]
    assert mejor["root"] == (0.006, "sc20610")
    assert mejor["kink"] == (0.0045, "sc20712")
    assert mejor["tip"] == (0.004, "sc20610")


def test_modo_1_con_ejecutable_simulado(modulo, tmp_path, monkeypatch):
    """Un ejecutable falso escribe un caso; main.py lo resume en salidas y mensajes."""
    falso = tmp_path / "falso.py"
    falso.write_text(
        "import json,sys,pathlib\n"
        "work=pathlib.Path(sys.argv[sys.argv.index('--project')+1])\n"
        "c=work/'resultados'/'caso1'; c.mkdir(parents=True)\n"
        "(c/'case.json').write_text('{}')\n"
        "rows=[{'profile':'sc20610','section':s,'success':True,'metrics':{'cd_at_target':d}}"
        " for s,d in (('root',0.006),('kink',0.005),('tip',0.004))]\n"
        "(c/'raw_results.json').write_text(json.dumps(rows))\n", encoding="utf-8")
    exe = tmp_path / "falso.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv("OPTIMIZADOR_PERFILES_EXE", str(exe))
    monkeypatch.setattr(modulo, "POLL_S", 0.01)
    real_popen = subprocess.Popen

    def popen(cmd, *a, **k):
        return real_popen([sys.executable, str(falso)] + cmd[1:], *a, **k)

    monkeypatch.setattr(modulo.subprocess, "Popen", popen)
    respuesta = modulo.handle(peticion(modo=1.0))
    assert {k: v for k, v in respuesta["outputs"].items() if v} == {
        "perfiles_validos": 1.0, "cd_mejor_raiz": 0.006,
        "cd_mejor_quiebro": 0.005, "cd_mejor_punta": 0.004}
    assert any("SC(2)-0610" in m for m in respuesta["messages"])
    cfg = json.loads((modulo.work_dir() / "config_cribado.json").read_text(encoding="utf-8"))
    assert cfg["pilot_limit"] == 2 and cfg["scan_mode"] == "pilot"
    assert cfg["profile_names"] == "rae2822, sc20712"


def test_errores_se_devuelven_como_mensaje(modulo, monkeypatch):
    def falla(*a, **k):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(modulo, "mode_gui", falla)
    respuesta = modulo.handle(peticion(modo=0.0))
    assert set(respuesta["outputs"].values()) == {0.0}
    assert "fallo simulado" in respuesta["messages"][-1]


def test_main_lee_stdin_y_escribe_stdout(modulo, monkeypatch):
    monkeypatch.setattr(modulo, "handle", lambda r: {"outputs": {"x": 1.0}, "messages": []})
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(peticion())))
    salida = io.StringIO()
    monkeypatch.setattr(sys, "stdout", salida)
    modulo.main()
    assert json.loads(salida.getvalue())["outputs"] == {"x": 1.0}


def test_pesos_nulos_usan_los_valores_por_defecto(modulo):
    assert modulo.weights_from({"peso_cd": 1.0, "peso_onda": 0.0, "peso_cm": 0.0,
                                "peso_clmax": 0.0}) == {"cd_at_target": 1.0}
    nulos = {e: 0.0 for e, _, _ in modulo.PESOS}
    assert modulo.weights_from(nulos)["cd_at_target"] == 40.0


def test_modo_2_resume_el_ultimo_caso_con_notas(modulo):
    caso = modulo.work_dir() / "resultados" / "caso"
    caso.mkdir(parents=True)
    (caso / "case.json").write_text("{}", encoding="utf-8")
    (caso / "raw_results.json").write_text("[]", encoding="utf-8")
    filas = [{"profile": "rae2822", "section": "root", "score": 87.3},
             {"profile": "cast102", "section": "root", "score": 70.7},
             {"profile": "malo", "section": "root", "score": None}]
    (caso / "ranking.json").write_text(json.dumps({"results": filas}), encoding="utf-8")
    respuesta = modulo.handle(peticion(modo=2.0))
    assert respuesta["outputs"]["nota_raiz"] == 87.3
    assert any("RAE 2822" in m for m in respuesta["messages"])


def test_entradas_y_salidas_del_manifiesto_coinciden_con_el_codigo(modulo):
    import tomllib
    m = tomllib.loads((MAIN.parent / "addon.toml").read_text(encoding="utf-8"))
    entradas = {e["name"]: e["default"] for e in m["inputs"]}
    assert {e: d for e, _, d in modulo.PESOS}.items() <= entradas.items()
    esperadas = {"perfiles_validos"} | {f"{p}_{s}" for p in ("nota", "cd_mejor")
                                        for _, s in modulo.SECCIONES}
    assert {s["name"] for s in m["outputs"]} == esperadas == set(modulo.SALIDAS)


RESUMEN = {"preset": "", "design_vector": {"span_m": 65.0, "root_chord_m": 15.77}}


def _avion_propio(modulo, envergadura=65.0):
    destino = modulo.own_aircraft(modulo.work_dir())
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({
        "preset": "", "geometry": {}, "requirements": {"cruise_mach": 0.85}, "alas_workspace": {},
        "optimizer": {"design_space": {"initial_design": {"span_m": envergadura}}}}),
        encoding="utf-8")


def test_resumen_de_alas_usa_el_avion_propio(modulo):
    _avion_propio(modulo)
    mensajes = []
    cfg = modulo.build_config({"inputs": {}, "design": RESUMEN}, modulo.work_dir(), mensajes)
    guardado = json.loads(Path(cfg["aircraft_file"]).read_text(encoding="utf-8"))
    assert "design_vector" not in guardado and "alas_workspace" not in guardado
    assert cfg["mach"] == 0.85
    assert not any("Aviso" in m for m in mensajes)


def test_avion_abierto_distinto_del_archivo_avisa(modulo):
    _avion_propio(modulo, envergadura=71.75)
    mensajes = []
    modulo.resolve_aircraft(RESUMEN, modulo.work_dir(), mensajes)
    assert any("Aviso" in m and "span_m" in m for m in mensajes)


def test_resumen_con_preset_sin_archivo_traduce_el_vector(modulo):
    r = modulo.resolve_aircraft({"preset": "AVE", "design_vector": {"span_m": 10.0}},
                                modulo.work_dir(), [])
    assert r == {"preset": "AVE",
                 "optimizer": {"design_space": {"initial_design": {"span_m": 10.0}}}}


def test_cribado_sin_avion_no_calcula(modulo, tmp_path, monkeypatch):
    exe = tmp_path / "fake.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv("OPTIMIZADOR_PERFILES_EXE", str(exe))
    respuesta = modulo.handle({"inputs": {"modo": 1.0}, "design": RESUMEN})
    assert set(respuesta["outputs"].values()) == {0.0}
    assert any("acción 3" in m for m in respuesta["messages"])
    assert any("aircraft_file" in m for m in respuesta["messages"])


@pytest.mark.parametrize("datos, valido", [({"geometry": {}}, True), ({"x": 1}, False)])
def test_modo_3_copia_solo_aviones_de_alas(modulo, tmp_path, monkeypatch, datos, valido):
    origen = tmp_path / "avion.json"
    origen.write_text(json.dumps(datos), encoding="utf-8")
    monkeypatch.setattr(modulo, "ask_file", lambda i: str(origen))
    modulo.handle({"inputs": {"modo": 3.0}})
    assert modulo.own_aircraft(modulo.work_dir()).is_file() is valido


def test_ventana_propia_usa_modo_aplicacion(modulo, tmp_path, monkeypatch):
    ordenes = []
    monkeypatch.setattr(modulo, "browser_app", lambda: tmp_path / "msedge.exe")
    monkeypatch.setattr(modulo, "spawn_detached", lambda c, d: ordenes.append(c))
    assert modulo.open_window(tmp_path, "http://127.0.0.1:8766")
    assert "--app=http://127.0.0.1:8766" in ordenes[0]


@pytest.mark.parametrize("modo", [0.0, 1.0, 2.0, 3.0])
def test_todos_los_modos_devuelven_todas_las_salidas(modulo, monkeypatch, modo):
    """ALAS rechaza la respuesta si falta alguna salida declarada."""
    monkeypatch.setattr(modulo, "ask_file", lambda i: "")
    respuesta = modulo.handle({"inputs": {"modo": modo}, "design": RESUMEN})
    assert set(respuesta["outputs"]) == set(modulo.SALIDAS)


def test_clasificacion_en_texto_ordena_por_nota(modulo, tmp_path):
    filas = [{"profile": p, "section": "root", "score": s, "metrics": {"cd_at_target": 0.005}}
             for p, s in (("cast102", 70.7), ("rae2822", 87.3), ("malo", None))]
    (tmp_path / "ranking.json").write_text(json.dumps({"results": filas}), encoding="utf-8")
    lineas = modulo.ranking_lines(tmp_path)
    assert lineas[0] == "RAÍZ (2 perfiles)"
    assert "1. RAE 2822: nota 87.3 · Cd 0.00500" in lineas[1] and "CAST 10-2" in lineas[2]
    assert lineas[-1].startswith("PUNTA: ningún")


@pytest.mark.parametrize("perfil, legible", [("sc20712", "SC(2)-0712"), ("rae2822", "RAE 2822"),
                                             ("naca0012", "NACA 0012"), ("ag23", "ag23")])
def test_nombre_legible(modulo, perfil, legible):
    assert modulo.nice_name(perfil) == legible


def test_respuesta_con_acentos_es_utf8(tmp_path):
    r = subprocess.run([sys.executable, "-I", str(MAIN)], capture_output=True, timeout=60,
                       input=json.dumps({"inputs": {"modo": 2.0}, "design": RESUMEN}).encode("utf-8"),
                       env={**__import__("os").environ, "PYTHONIOENCODING": "cp1252",
                            "OPTIMIZADOR_PERFILES_HOME": str(tmp_path / "t")})
    assert json.loads(r.stdout.decode("utf-8"))["messages"]


def test_la_ventana_parte_de_la_lista_propia(modulo, tmp_path, monkeypatch):
    monkeypatch.setenv("OPTIMIZADOR_PERFILES_NO_LAUNCH", "1")
    monkeypatch.setattr(modulo, "exe_path", lambda: MAIN)
    modulo.mode_gui({"inputs": {}, "design": RESUMEN}, tmp_path, [])
    cfg = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert (cfg["scan_mode"], cfg["pilot_limit"]) == ("pilot", len(modulo.PRIORIDAD))
    assert cfg["profile_names"].split(", ") == modulo.PRIORIDAD
