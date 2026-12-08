"""Leave-one-family-out de OEW/longitud y referencias primarias de escala.

Se retira toda una familia (p.ej. A340, no sólo A340-600). Cada entrenamiento
mantiene la agrupación geométrica y los datos activos del cálculo principal.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ecuaciones import regresiones
from validacion.auditar_excel import guardar_csv


def familia(row):
    # FAST conserva algunos grupos mal etiquetados (A350 como A340-900).
    # A350 se corrige explícitamente; Boeing usa códigos ICAO de variante
    # (B744/B748, B772/B773...) y el grupo conserva su familia amplia.
    model=row.get('modelo','').upper().replace(' ','')
    if model.startswith('A350'):return 'A350'
    aliases={'B744':'B747','B748':'B747','B772':'B777','B773':'B777','B788':'B787','B789':'B787','B781':'B787','B764':'B767'}
    for raw in (row.get('grupo',''),row.get('modelo','')):
        label=raw.upper().replace(' ','')
        m = re.match(r"(A\d{3}|B\d{3}|MD\d{2}|DC\d{1,2}|L\d{4}|C[-_]?\d{2,3})", label)
        if m:
            name=m[1].replace("-", "").replace("_", "")
            return aliases.get(name,name)
    label = (row.get('grupo') or row.get('modelo','')).upper().replace(' ','')
    return re.split(r"[-_]", label)[0]


def validacion_cruzada(rows, y_key="oew_kg", x_ref=400000, agrupar=True):
    active = [r for r in rows if str(r.get("activo", "1")).strip().lower() in {"1", "true", "si", "sí"}]
    folds = []
    for held in sorted({familia(r) for r in active}):
        training = [r for r in active if familia(r) != held]
        testing = [r for r in active if familia(r) == held]
        train, rejected_train = regresiones.datos_agrupados(training, y_key, agrupar)
        test, rejected_test = regresiones.datos_agrupados(testing, y_key, agrupar)
        if len(train) < 3 or not test:
            folds.append({"familia_retenida": held, "estado": "datos insuficientes", "variable": y_key})
            continue
        model = regresiones.ajustar_potencial([d["x"] for d in train], [d["y"] for d in train], y_key, x_ref)
        train_families = sorted({familia(r) for r in training})
        for d in test:
            pred = model.evaluar(d["x"])
            err = pred-d["y"]
            folds.append({"familia_retenida": held, "grupo_retenido": d["grupo"], "variable": y_key,
                          "estado": "evaluado fuera de familia", "mtow_kg": d["x"], "real": d["y"], "predicho": pred,
                          "error": err, "error_relativo": err/d["y"], "error_log": math.log(pred/d["y"]),
                          "extrapolacion_masa": not model.x_min <= d["x"] <= model.x_max,
                          "familias_entrenamiento": ",".join(train_families), "n_grupos_entrenamiento": model.n,
                          "min_masa_train_kg": model.x_min, "max_masa_train_kg": model.x_max,
                          "coef_a": model.a, "coef_b": model.b, "x_ref": model.x_ref,
                          "rechazados_train": rejected_train, "rechazados_test": rejected_test})
    ok = [r for r in folds if "error_relativo" in r]
    per_family = {}
    for f in {r["familia_retenida"] for r in ok}:
        rs = [r for r in ok if r["familia_retenida"] == f]
        per_family[f] = sum(abs(r["error_relativo"]) for r in rs)/len(rs)
    summary = {"variable": y_key, "familias": len(per_family), "grupos_retenidos": len(ok),
               "mae": sum(abs(r["error"]) for r in ok)/len(ok) if ok else None,
               "rmse": math.sqrt(sum(r["error"]**2 for r in ok)/len(ok)) if ok else None,
               "mape_grupos": sum(abs(r["error_relativo"]) for r in ok)/len(ok) if ok else None,
               "mape_familias_peso_igual": sum(per_family.values())/len(per_family) if per_family else None,
               "max_error_relativo_abs": max((abs(r["error_relativo"]) for r in ok), default=None),
               "errores_familia": per_family,
               "advertencia": "Validación cruzada sobre el mismo conjunto FAST; no es validación externa del avión ni distribución de incertidumbre de MTOW."}
    return folds, summary


def analizar(root=ROOT, resultados=None):
    root = Path(root)
    rows = regresiones.leer_analogos(root/"datos/analogos.csv")
    tables = json.loads((root/"datos/tablas.json").read_text(encoding="utf-8-sig"))
    specs = tables["regresiones"]
    folds, summaries = [], []
    for name, spec in specs.items():
        f, s = validacion_cruzada(rows, spec["columna_y"], spec["x_ref"], tables.get("agrupar_por_subfamilia", True))
        s["modelo"] = name
        s["modo_configurado"] = spec["modo"]
        s["objeto_validado"] = "Ley OLS ajustada a CSV; si modo=coeficientes, no valida los coeficientes manuales prescritos"
        folds.extend(f)
        summaries.append(s)
    refs = json.loads((root/"datos/validacion_benchmarks.json").read_text(encoding="utf-8-sig"))
    benchmarks = []
    for aircraft in refs["aeronaves"]:
        train_rows = [r for r in rows if familia(r) != aircraft["familia_excluir"]]
        for model_name, spec in specs.items():
            key = spec["columna_y"]
            data, _ = regresiones.datos_agrupados(train_rows, key, tables.get("agrupar_por_subfamilia", True))
            model = regresiones.ajustar_potencial([d["x"] for d in data], [d["y"] for d in data], model_name, spec["x_ref"])
            known = aircraft.get(key)
            pred = model.evaluar(aircraft["mtow_kg"])
            benchmarks.append({"aeronave": aircraft["id"], "variable": key,
                               "familia_excluida": aircraft["familia_excluir"], "dato_primario": known,
                               "prediccion_sin_familia": pred, "error_relativo": (pred-known)/known if known else None,
                               "estado": "dato primario ausente" if known is None else ("contraste fuera de dominio" if aircraft["id"] == "C-17" else "contraste con familia excluida"),
                               "n_grupos_train": model.n, "fuente": aircraft["fuente_masas_dimensiones_fuel"],
                               "nota": aircraft["advertencia"]})
    scale = []
    if resultados:
        result = json.loads(Path(resultados).read_text(encoding="utf-8-sig")) if not isinstance(resultados, dict) else resultados
        geom = result["geometria"]
        values = {"mtow_kg": result["mtow_kg"], "longitud_m": geom["fuselaje"]["longitud_m"],
                  "envergadura_m": geom["ala"]["envergadura_m"], "fuel_util_kg": result["mision"]["combustible_vuelo_kg"]}
        for aircraft in refs["aeronaves"]:
            for key, value in values.items():
                known = aircraft.get(key)
                scale.append({"aeronave": aircraft["id"], "variable": key, "concepto_vvip": value, "referencia_publicada": known,
                              "ratio_concepto_referencia": value/known if known else None,
                              "interpretacion": "Comparación de escala entre configuraciones distintas; no prueba de igualdad ni certificación"})
    paths = [root/"datos/analogos.csv", root/"datos/tablas.json", root/"datos/validacion_benchmarks.json", root/"ecuaciones/regresiones.py", Path(__file__)]
    return {"metodo": "Leave-one-family-out; familias amplias excluidas íntegramente; entrenamiento agrupado por subfamilia como caso base",
            "validacion_cruzada": folds, "resumen": summaries, "benchmarks": benchmarks, "referencias": refs, "escala_vvip": scale,
            "sha256": {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "limites": ["No se utiliza el R² de entrenamiento como medida de validación.",
                        "LOFO no corrige errores de transcripción o sesgo de selección de FAST; deben auditarse las familias.",
                        "No hay límites de aceptación aeronáutica inferidos de estos errores estadísticos.",
                        "La referencia C-17 acredita un receptor existente, pero no su transferibilidad al VVIP ni su OEW.",
                        "Ratings de empuje nominal no equivalen al empuje neto instalado; no se construye un engine deck.",
                        "Combustible requerido de una misión no equivale a capacidad máxima de tanque."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--resultados", type=Path)
    p.add_argument("--salida", type=Path, default=ROOT/"validacion/resultados")
    args = p.parse_args()
    result = analizar(args.root, args.resultados)
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida/"validacion_regresion.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    guardar_csv(args.salida/"leave_one_family_out.csv", result["validacion_cruzada"])
    guardar_csv(args.salida/"benchmarks_independientes.csv", result["benchmarks"])
    guardar_csv(args.salida/"escala_vvip.csv", result["escala_vvip"])
    print(json.dumps(result["resumen"], ensure_ascii=False))


if __name__ == "__main__":
    main()
