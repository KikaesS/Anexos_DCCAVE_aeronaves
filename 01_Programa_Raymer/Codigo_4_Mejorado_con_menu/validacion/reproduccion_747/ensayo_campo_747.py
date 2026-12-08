"""Ensayo de pista del 747-8I con APIs Codigo4, sin ajustar sus coeficientes.

La geometría, los pesos y el empuje estático se fijan externamente. El lapse
del motor, CLmax, resistencia, fricción y rotación siguen siendo estimaciones
del modelo. Se informa comparación parcial con intervalos leídos del ACAP;
no un error exacto ni una validación certificada.
"""
from copy import deepcopy
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
DEFAULT_CODE = Path(__file__).resolve().parents[2]


def cargar_apis(codigo):
    """Carga exclusivamente el código elegido; falla si se mezclan checkouts."""
    codigo = Path(codigo).resolve()
    if not (codigo/"ecuaciones/campo.py").is_file():
        raise ValueError("--codigo debe señalar la instalación Codigo4 con ecuaciones/campo.py")
    existing = sys.modules.get("ecuaciones")
    if existing is not None and Path(existing.__file__).resolve().parent != codigo/"ecuaciones":
        raise ValueError("Ya hay otro checkout de ecuaciones cargado; ejecutar el harness en un proceso nuevo")
    sys.path.insert(0, str(codigo))
    from ecuaciones.atmosfera import G
    from ecuaciones.aerodinamica import parametros_estado
    from ecuaciones.propulsion import MapaMotor
    from ecuaciones.actuaciones import despegue, aterrizaje
    from ecuaciones.campo import campo_compensado
    import ecuaciones.campo
    loaded = Path(ecuaciones.campo.__file__).resolve()
    if loaded.parent != codigo/"ecuaciones":
        raise ValueError("La API cargada no pertenece a --codigo")
    return SimpleNamespace(G=G, parametros_estado=parametros_estado, MapaMotor=MapaMotor,
        despegue=despegue, aterrizaje=aterrizaje, campo_compensado=campo_compensado,
        codigo=codigo, archivo_campo=loaded)


REFERENCIAS = {
    "documento": "Boeing D6-58326-3, revisión E, enero 2026",
    "url": "https://www.boeing.com/content/dam/boeing/v2/airports/acaps/747-8_Rev_E.pdf",
    "masas": {"pagina_pdf": 14, "seccion": "2-3", "mtow_kg": 447695, "mlw_kg": 312071,
              "nota": "Pesos de la variante de pasajeros 747-8; no 747-8F"},
    "takeoff": {"pagina_pdf": 40, "seccion": "3-8", "rango_m": [3050, 3150],
        "peso_lb": 987000, "flaps": 20, "altitud_m": 0, "delta_isa_k": 0,
        "condiciones": "Pista seca; viento y pendiente cero; aire acondicionado OFF; límite de CG delantero; standard day 15 C a SL.",
        "lectura": "Lectura visual aproximada de la curva SEA LEVEL/15.0 C cerca de 10.15 miles de pies (3.09 km); intervalo de lectura, no dato tabulado. La curva superior 2000 ft/11.0 C no se usa.",
        "ambiguedad": "El encabezado de la página dice Model 747-8F, mientras el recuadro interno del gráfico dice 747-8. No se resuelve esta discrepancia editorial."},
    "landing_dry": {"pagina_pdf": 44, "seccion": "3-12", "rango_m": [1930, 2030],
        "peso_lb": 688000, "flaps": 30, "altitud_m": 0, "delta_isa_k": 0,
        "condiciones": "Pista seca (curva discontinua); standard day; viento y pendiente cero; autospoilers y antiskid operativos; límite CG delantero.",
        "lectura": "Lectura visual aproximada de curva SEA LEVEL a MLW: 6.5 miles de pies, aproximadamente 1.98 km."},
    "landing_wet": {"pagina_pdf": 44, "seccion": "3-12", "rango_m": [2240, 2320],
        "peso_lb": 688000, "flaps": 30,
        "lectura": "Curva continua SEA LEVEL a MLW: aproximadamente 7.5 miles de pies, 2.28 km.",
        "comparacion_modelo": "No evaluada: el modelo no incorpora un modelo validado de frenada en mojado."},
}


def json_clean(obj):
    if isinstance(obj, dict):
        return {k: json_clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def interpretar(valor, referencia):
    if valor is None or not math.isfinite(valor):
        return "sin solución del modelo"
    if valor < referencia[0]:
        return "por debajo del intervalo visual Boeing; comparabilidad parcial"
    if valor > referencia[1]:
        return "por encima del intervalo visual Boeing; comparabilidad parcial"
    return "dentro del intervalo visual Boeing; no acredita validación"


def ensayo(cfg, geometry, mapa, *, mtow_kg=447695, mlw_kg=312071,
           area_m2=554.0, envergadura_m=68.4, empuje_motor_sin_instalar_n=None,
           codigo=DEFAULT_CODE):
    """API independiente: no muta cfg, geometry ni archivos Codigo4."""
    api = cargar_apis(codigo)
    G, parametros_estado = api.G, api.parametros_estado
    despegue, aterrizaje, campo_compensado = api.despegue, api.aterrizaje, api.campo_compensado
    c, geo = deepcopy(cfg), deepcopy(geometry)
    known = c.get("aeronave_conocida", {})
    thrust = empuje_motor_sin_instalar_n or known.get("empuje_motor_sin_instalar_n") or c["propulsion"].get("empuje_motor_sin_instalar_n")
    if thrust is None or not math.isfinite(thrust) or thrust <= 0:
        raise ValueError("Aportar empuje real por motor sin instalar mediante config o --empuje-motor-n")
    if not 0 < mlw_kg <= mtow_kg or min(area_m2, envergadura_m) <= 0:
        raise ValueError("Masas y geometría de referencia no válidas")
    if abs(geo["ala"]["superficie_m2"]-area_m2) > .1:
        raise ValueError("La geometría compartida no tiene el área de referencia solicitada")
    c["_geometria_actual"] = geo
    # Condiciones coincidentes con las curvas; no se ajusta ningún coeficiente.
    c["aeropuerto"]["altitud_m"] = 0.0
    c["aeropuerto"]["delta_isa_k"] = 0.0
    c["aerodinamica"]["ar"] = envergadura_m**2/area_m2
    params = parametros_estado(c, 0, .25, geo)
    for key in ("cd0", "cd0_to", "cd0_landing", "cd0_approach", "clmax_clean", "clmax_to", "clmax_landing", "clmax_approach"):
        c["aerodinamica"][key] = params[key]
    n = c["propulsion"]["numero_motores"]
    eta = c["propulsion"]["eta_instalacion_sl"]
    ws = mtow_kg*G/area_m2
    tw = n*thrust*eta/(mtow_kg*G)
    beta = mlw_kg/mtow_kg
    rows = []
    raw = {}
    for steps in (160, 320, 640):
        ae = despegue(ws, tw, c, mapa, pasos=steps)
        field = campo_compensado(ws, tw, c, mapa, pasos=steps)
        land = aterrizaje(ws, beta, c, pasos=steps)
        raw[str(steps)] = {"despegue_aeo": ae, "campo_compensado": field, "aterrizaje": land}
        for name, values, ref in (("despegue_AEO_aproximado", ae, None),
                                  ("campo_compensado_conceptual", field, REFERENCIAS["takeoff"]),
                                  ("pista_aterrizaje_factorizada", land, REFERENCIAS["landing_dry"])):
            total = values["total_m"]
            rows.append({"ensayo": name, "pasos": steps, "masa_kg": mlw_kg if "aterrizaje" in name else mtow_kg,
                "ws_n_m2": ws, "tw_neto_instalado": tw, "modelo_m": total,
                "referencia_min_m": ref["rango_m"][0] if ref else None,
                "referencia_max_m": ref["rango_m"][1] if ref else None,
                "pagina_pdf": ref["pagina_pdf"] if ref else None,
                "comparacion": interpretar(total, ref["rango_m"]) if ref else "AEO no se coteja con requisito de pista FAA/EASA",
                "error_exacto_pct": None,
                "v1_m_s": values.get("v1_m_s"), "v2_m_s": values.get("v2_m_s"),
                "equilibrado": values.get("equilibrado"),
                "residuo_equilibrio_m": values.get("residuo_equilibrio_m")})
    for row in rows:
        baseline = next(r for r in rows if r["ensayo"] == row["ensayo"] and r["pasos"] == 640)
        row["diferencia_vs640_m"] = (row["modelo_m"]-baseline["modelo_m"]
                                     if math.isfinite(row["modelo_m"]) and math.isfinite(baseline["modelo_m"]) else None)
    aero = {k: c["aerodinamica"][k] for k in ("ar", "e", "cd0", "cd0_to", "cd0_landing", "clmax_clean", "clmax_to", "clmax_landing")}
    return {"aeronave": "Boeing 747-8I, ensayo con geometría/pesos fijados",
        "entrada": {"mtow_kg": mtow_kg, "mlw_kg": mlw_kg, "superficie_alar_m2": area_m2,
            "envergadura_m": envergadura_m, "empuje_motor_sin_instalar_n": thrust,
            "numero_motores": n, "eta_instalacion_sl": eta, "ws_n_m2": ws, "tw": tw,
            "aerodinamica": aero,
            "aeropuerto": c["aeropuerto"]},
        "codigo_evaluado": str(api.codigo), "modulo_campo_cargado": str(api.archivo_campo),
        "referencias": deepcopy(REFERENCIAS), "resultados": rows, "detalle_integracion": raw,
        "limitaciones": [
            "No se ha cambiado ni calibrado ningún coeficiente Codigo4 para acertar la gráfica.",
            "S=554 m² es una entrada fijada externamente; el ACAP aquí consultado confirma dimensiones, pero no publica S en la tabla utilizada.",
            "CLmax y resistencia provienen de hipótesis de perfil, fracción de flap/slat y buildup. No son valores certificados del 747-8.",
            "El modelo no relaciona explícitamente estos incrementos con flaps 20/30 grados; comparación de configuración parcial.",
            "El empuje estático real no convierte el mapa de lapse/TSFC sintético en un deck GEnx real.",
            "Eficiencia de instalación, fricción, rotación, reacción al fallo, velocidad de despegue y fase aérea son hipótesis del modelo.",
            "Campo compensado conceptual no demuestra todas las condiciones FAA/EASA; AEO no equivale a pista requerida.",
            "Los intervalos Boeing son lecturas visuales, no valores numéricos tabulados. No se calcula error porcentual exacto.",
            "La discrepancia 747-8F/747-8 en encabezado/recuadro de la página de despegue queda sin resolver.",
            "Pista mojada no se reproduce con el modelo de fricción disponible."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codigo", type=Path, default=DEFAULT_CODE,
                        help="Instalación Codigo4 evaluada; default raíz si el harness está en validacion/reproduccion_747")
    parser.add_argument("--config", type=Path, default=HERE/"config_747.json")
    parser.add_argument("--geometria", type=Path, default=HERE/"geometria_747.json")
    parser.add_argument("--mapa-motor", type=Path, help="Default: datos/mapa_motor.csv de --codigo")
    parser.add_argument("--empuje-motor-n", type=float)
    parser.add_argument("--salida", type=Path, default=HERE/"resultados_campo")
    args = parser.parse_args()
    args.salida.mkdir(parents=True, exist_ok=True)
    try:
        args.codigo = args.codigo.resolve()
        api = cargar_apis(args.codigo)
        args.mapa_motor = args.mapa_motor or args.codigo/"datos/mapa_motor.csv"
        cfg = json.loads(args.config.read_text(encoding="utf-8-sig"))
        geom = cfg.get("_geometria_actual")
        if geom is None:
            geom = json.loads(args.geometria.read_text(encoding="utf-8-sig"))
            geom = geom.get("geometria", geom)
        model = args.codigo/"datos/modelo_componentes.json"
        if "_modelo_componentes" not in cfg:
            cfg["_modelo_componentes"] = json.loads(model.read_text(encoding="utf-8-sig"))
        known = cfg.get("aeronave_conocida", {})
        motor = api.MapaMotor(args.mapa_motor, cfg["propulsion"].get("factor_tsfc", 1.0))
        report = ensayo(cfg, geom, motor, mtow_kg=known.get("mtow_kg", 447695),
            mlw_kg=known.get("mlw_kg", 312071), area_m2=known.get("superficie_alar_m2", 554.0),
            envergadura_m=known.get("envergadura_m", 68.4), empuje_motor_sin_instalar_n=args.empuje_motor_n,
            codigo=args.codigo)
        pdf_path = args.codigo/"fuentes_pdf/Boeing_747_8_ACAP_Rev_E_2026.pdf"
        report["referencias"]["archivo_pdf_local"] = str(pdf_path)
        report["archivos_entrada"] = {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (args.config, args.geometria, args.mapa_motor, model,
                      pdf_path) if p.exists()}
        report["sha256_codigo_evaluado"] = {str(p.relative_to(args.codigo)):
            hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (args.codigo/"ecuaciones").glob("*.py")}
        clean = json_clean(report)
        (args.salida/"ensayo_campo_747.json").write_text(json.dumps(clean, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        with (args.salida/"ensayo_campo_747.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(clean["resultados"][0]), delimiter=";")
            writer.writeheader()
            writer.writerows(clean["resultados"])
        print(json.dumps({"aero": report["entrada"]["aerodinamica"], "resultados_640": [r for r in clean["resultados"] if r["pasos"]==640]}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        (args.salida/"estado_ensayo.json").write_text(json.dumps({"estado": "fallo", "error": str(exc)}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("ERROR: "+str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
