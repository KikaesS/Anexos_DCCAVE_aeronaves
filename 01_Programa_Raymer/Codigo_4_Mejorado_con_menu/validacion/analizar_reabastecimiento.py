"""Auditoría del receptor con diseño cerrado; no redimensiona ni simula cisterna.

Ejemplo:
  python validacion/analizar_reabastecimiento.py --resultados resultados_refuel/resultados.json --salida validacion/resultados/reabastecimiento

Los fallos y sensibilidades conservan la carga inicial nominal. La comparación
0/1/2 contactos conserva ruta, duración, geometría, empuje y payload, y dispara
solamente la carga inicial. Un caso inviable se exporta con su error explícito.
"""
from copy import deepcopy
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ecuaciones.atmosfera import G
from ecuaciones.aerodinamica import parametros_estado
from ecuaciones.mision import calcular_mision_4
from ecuaciones.propulsion import MapaMotor


def leer_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def analizar_resultado(result, cfg, segmentos, mapa, progress=None):
    """Repite casos con la misma masa seca, área y empuje del diseño nominal."""
    c = deepcopy(cfg)
    c["_geometria_actual"] = deepcopy(result["geometria"])
    m0 = result["mtow_kg"]
    ws = result["punto_diseno"]["ws_n_m2"]
    tw = result["punto_diseno"]["tw"]
    dry = result["mision"].get("masa_seca_kg", result["pesos"]["oew_vvip_kg"]+result["pesos"]["payload_kg"])
    fuel0 = result["mision"].get("combustible_inicial_kg", result["mision"]["combustible_vuelo_kg"])
    capacity = result["geometria"]["combustible"]["capacidad_kg"]
    max_mass = c.get("reabastecimiento", {}).get("masa_max_vuelo_kg") or m0*c.get("reabastecimiento", {}).get("factor_masa_max_vuelo", 1.0)
    contacts = [i for i, seg in enumerate(segmentos) if seg["tipo"] == "reabastecimiento"]
    rows = []
    detail = {}

    def ejecutar(label, category, profile, config, fixed=True, changed=None):
        if progress:
            progress(label)
        row = {"caso": label, "categoria": category,
               "combustible_inicial_fijo": fixed, "contactos_planificados": sum(s["tipo"] == "reabastecimiento" for s in profile),
               "paso_s": config["mision"]["paso_integracion_s"], "modificacion": changed,
               "estado": "error", "error": None, "balance_cumple": None,
               "capacidad_cumple": None, "masa_maxima_cumple": None,
               "reserva_final_cumple": None, "precontactos_cumplen": None,
               "empuje_cumple": None, "perdida_cumple": None,
               "combustible_inicial_kg": fuel0 if fixed else None,
               "combustible_recibido_kg": None, "combustible_consumido_kg": None,
               "combustible_final_kg": None, "balance_residuo_kg": None,
               "pico_combustible_kg": None, "pico_masa_kg": None,
               "reserva_final_exigida_kg": None, "margen_empuje_min_n": None,
               "margen_cl_min": None, "duracion_total_s": None}
        try:
            mission = calcular_mision_4(m0, ws, config, profile, mapa, masa_seca_kg=dry,
                capacidad_combustible_kg=capacity, masa_max_vuelo_kg=max_mass,
                combustible_inicial_kg=fuel0 if fixed else None, comprobar_limites=True)
            tol = max(.05, config["mision"].get("tolerancia_combustible_kg", .05))
            # Recalcular capacidad/reservas/balance en el auditor, sin confiar
            # solamente en el booleano publicado por el motor.
            row.update(combustible_inicial_kg=mission["combustible_inicial_kg"],
                combustible_recibido_kg=mission["combustible_recibido_kg"],
                combustible_consumido_kg=mission["combustible_consumido_kg"],
                combustible_final_kg=mission["combustible_final_kg"],
                balance_residuo_kg=mission["combustible_inicial_kg"]+mission["combustible_recibido_kg"]-mission["combustible_consumido_kg"]-mission["combustible_final_kg"],
                pico_combustible_kg=mission["max_combustible_mision_kg"],
                pico_masa_kg=mission["max_masa_vuelo_kg"],
                reserva_final_exigida_kg=mission["reserva_final_exigida_kg"],
                duracion_total_s=mission["duracion_total_s"])
            row["balance_cumple"] = abs(row["balance_residuo_kg"]) <= tol
            row["capacidad_cumple"] = row["pico_combustible_kg"] <= capacity+tol
            row["masa_maxima_cumple"] = row["pico_masa_kg"] <= max_mass+tol
            row["reserva_final_cumple"] = row["combustible_final_kg"]+tol >= row["reserva_final_exigida_kg"]
            row["precontactos_cumplen"] = all(e["combustible_antes_kg"]+tol >= e["reserva_min_precontacto_kg"] for e in mission["eventos_reabastecimiento"])
            thrust_margins, cl_margins = [], []
            aero_cache = {}
            for st in mission["estados_trayectoria"]:
                thrust_margins.append(tw*m0*G*st["alpha"]-st["empuje_requerido_n"])
                key = st["h"], st["mach"]
                if key not in aero_cache:
                    aero_cache[key] = parametros_estado(config, *key)
                cl_margins.append(st.get('clmax',aero_cache[key]["clmax_clean"])-st["cl"])
            row["margen_empuje_min_n"] = min(thrust_margins) if thrust_margins else None
            row["margen_cl_min"] = min(cl_margins) if cl_margins else None
            row["empuje_cumple"] = min(thrust_margins) >= -1 if thrust_margins else None
            row["perdida_cumple"] = min(cl_margins) >= -1e-6 if cl_margins else None
            physical_checks = [row[k] for k in ("balance_cumple", "capacidad_cumple", "masa_maxima_cumple", "reserva_final_cumple", "precontactos_cumplen", "empuje_cumple", "perdida_cumple")]
            row["estado"] = "cumple comprobaciones auditadas" if all(x is True for x in physical_checks) else "no cumple comprobaciones auditadas"
            detail[label] = {"eventos": mission["eventos_reabastecimiento"],
                             "advertencias": mission["advertencias_mision"],
                             "disparo_iteraciones": mission["disparo_iteraciones"]}
        except (ValueError, RuntimeError, KeyError, TypeError, OSError) as exc:
            row["estado"] = "inviable o no evaluable"
            row["error"] = str(exc)
        rows.append(row)
        return row

    ejecutar("nominal_repetido_misma_carga", "repetición", deepcopy(segmentos), deepcopy(c))
    for index in contacts:
        profile = deepcopy(segmentos)
        profile[index]["contacto_exitoso"] = 0
        ejecutar("fallo_"+profile[index]["nombre"], "fallo con carga nominal", profile, deepcopy(c))
    if contacts:
        profile = deepcopy(segmentos)
        for index in contacts:
            profile[index]["contacto_exitoso"] = 0
        ejecutar("fallo_todos_contactos", "fallo con carga nominal", profile, deepcopy(c))
    for scope in [[i] for i in contacts]+([contacts] if len(contacts)>1 else []):
        scope_name = segmentos[scope[0]]["nombre"] if len(scope)==1 else "todos"
        for factor in (.9, 1.1):
            profile = deepcopy(segmentos)
            for index in scope:
                seg = profile[index]
                rate = float(seg["tasa_transferencia_kg_s"])
                target = seg.get("combustible_objetivo_bruto_kg")
                seg["tasa_transferencia_kg_s"] = rate*factor
                if target not in (None, ""):
                    seg["combustible_objetivo_bruto_kg"] = float(target)*factor
            ejecutar(f"transferencia_{scope_name}_{factor:.1f}", "transferencia con carga nominal", profile, deepcopy(c), changed=factor)
    convergence = []
    for step in (120, 60, 30):
        conf = deepcopy(c)
        conf["mision"]["paso_integracion_s"] = step
        convergence.append(ejecutar(f"integracion_{step}s", "convergencia con carga nominal", deepcopy(segmentos), conf))
    reference = next(r for r in convergence if r["paso_s"]==30)
    for row in convergence:
        row["diferencia_consumo_vs30_kg"] = (row["combustible_consumido_kg"]-reference["combustible_consumido_kg"]
            if row["combustible_consumido_kg"] is not None and reference["combustible_consumido_kg"] is not None else None)
    for count in range(min(2, len(contacts))+1):
        profile = deepcopy(segmentos)
        for j, index in enumerate(contacts):
            if j >= count:
                original = profile[index]
                profile[index] = {"nombre": original["nombre"]+" sin transferencia (espera equivalente)",
                    "tipo": "espera", "grupo": original["grupo"], "altitud_m": original["altitud_m"],
                    "mach": original["mach"], "duracion_s": original["duracion_s"]}
        ejecutar(f"comparacion_{count}_contactos", "misma ruta y diseño; carga inicial recalculada", profile, deepcopy(c), fixed=False)
    return {"objetivo": "Auditar balances y robustez del receptor con diseño nominal cerrado",
            "masa_referencia_kg": m0, "masa_seca_kg": dry, "ws_n_m2": ws, "tw": tw,
            "capacidad_combustible_kg": capacity, "masa_max_vuelo_kg": max_mass,
            "combustible_inicial_nominal_kg": fuel0, "contactos_nominales": len(contacts),
            "criterio_convergencia": "Diferencia de consumo contra dt=30 s, con misma carga inicial; inspeccionar magnitud, sin umbral inventado",
            "limites": ["No valida cisterna, disponibilidad, formación ni certificación de contacto.",
                        "Las comparaciones 0/1/2 mantienen geometría y masa seca; no son diseños recerrados.",
                        "Los fallos conservan carga inicial nominal; un error físico se registra y no se rescata recalculando combustible.",
                        "Empuje disponible de la misión usa el lapse nominal AEO; no audita ratings térmicos ni motor real."],
            "casos": rows, "detalle_casos": detail,
            "errores_registrados": sum(r["error"] is not None for r in rows),
            "nominal_repetido_cumple": rows[0]["estado"] == "cumple comprobaciones auditadas"}


def cargar_contexto(result_path, config_path=None):
    result_path = Path(result_path).resolve()
    result = leer_json(result_path)
    snapshot = result_path.parent/"entradas_utilizadas"
    if config_path:
        cfg = leer_json(config_path)
        config_source = str(Path(config_path).resolve())
    elif result.get("configuracion_cerrada"):
        cfg = deepcopy(result["configuracion_cerrada"])
        config_source = "configuracion_cerrada en resultados.json"
    elif (snapshot/"requisitos.json").exists():
        cfg = leer_json(snapshot/"requisitos.json")
        config_source = str(snapshot/"requisitos.json")
    else:
        raise ValueError("Falta configuración cerrada/snapshot; aportar --config del resultado nominal")
    if cfg.get('estimaciones',{}).get('archivo'):
        from ecuaciones.raymer import preparar_configuracion
        applied=snapshot/'datos/opciones_estimacion_aplicadas.json'
        if not config_path and applied.exists():
            cfg['estimaciones']={'archivo':'datos/opciones_estimacion_aplicadas.json'}
        elif not config_path and result.get('opciones_estimacion_aplicadas') and (snapshot/'datos/raymer/catalogo.json').exists():
            # Compatibilidad con snapshots anteriores: usar el diccionario ya guardado.
            cfg['estimaciones']={'archivo':'datos/opciones_estimacion.json','opciones':result['opciones_estimacion_aplicadas']}
        estimates_root=snapshot if not config_path and (snapshot/'datos/raymer/catalogo.json').exists() else ROOT
        preparar_configuracion(cfg,estimates_root)
    sources = {"resultados": str(result_path), "configuracion": config_source}
    if cfg["aerodinamica"].get("metodo") == "buildup":
        p = snapshot/"modelo_componentes.json"
        if not p.exists():
            p = ROOT/"datos/modelo_componentes.json"
        cfg["_modelo_componentes"] = leer_json(p)
        sources["modelo_componentes"] = str(p)
    profile_path = Path(cfg["mision"].get("archivo_segmentos", "datos/segmentos_mision.csv"))
    p = snapshot/profile_path.name
    if not p.exists():
        p = profile_path if profile_path.is_absolute() else ROOT/profile_path
    with p.open(encoding="utf-8-sig", newline="") as f:
        segments = list(csv.DictReader(f, delimiter=";"))
    sources["segmentos"] = str(p)
    motor_path = snapshot/"mapa_motor.csv"
    if not motor_path.exists():
        motor_path = ROOT/"datos/mapa_motor.csv"
    sources["mapa_motor"] = str(motor_path)
    sources["sha256"] = {key: hashlib.sha256(Path(value).read_bytes()).hexdigest()
                         for key, value in sources.items() if key != "sha256" and Path(value).is_file()}
    return result, cfg, segments, MapaMotor(motor_path, cfg["propulsion"]["factor_tsfc"]), sources


def guardar(summary, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out/"analisis_reabastecimiento.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")
    rows = summary["casos"]
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with (out/"analisis_reabastecimiento.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resultados", type=Path, default=ROOT/"resultados/resultados.json")
    parser.add_argument("--salida", type=Path, default=ROOT/"validacion/resultados/reabastecimiento")
    parser.add_argument("--config", type=Path, help="Sólo si el resultado no incluye configuración/snapshot")
    args = parser.parse_args()
    try:
        result, cfg, segments, motor, sources = cargar_contexto(args.resultados, args.config)
        summary = analizar_resultado(result, cfg, segments, motor, progress=lambda label: print("Evaluando "+label))
        summary["entradas"] = sources
        guardar(summary, args.salida)
        print(f"Casos: {len(summary['casos'])}; errores físicos/no evaluables registrados: {summary['errores_registrados']}")
        print("Resultados: "+str(args.salida.resolve()))
        return 0 if summary["nominal_repetido_cumple"] else 2
    except (ValueError, RuntimeError, KeyError, TypeError, OSError) as exc:
        args.salida.mkdir(parents=True, exist_ok=True)
        (args.salida/"estado_analisis.json").write_text(json.dumps({"estado": "fallo", "error": str(exc)}, indent=2, ensure_ascii=False), encoding="utf-8")
        print("ERROR: "+str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
