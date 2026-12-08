"""Regresiones potenciales transparentes, sin coeficientes ocultos.

    y = a * (x/x_ref)**b
    ln(y) = ln(a) + b*ln(x/x_ref)

Mínimos cuadrados en logaritmos naturales. Se predice la mediana lognormal;
no se aplica corrección de sesgo ni se afirma un intervalo de confianza.
"""
from dataclasses import dataclass, asdict
import csv
import math
from collections import defaultdict


@dataclass
class Potencial:
    nombre: str
    a: float
    b: float
    x_ref: float
    n: int = 0
    r2_log: float | None = None
    rmse: float | None = None
    x_min: float = 0
    x_max: float = 0
    fuente: str = "coeficientes prescritos"

    def evaluar(self, x):
        if x <= 0 or self.a <= 0 or self.x_ref <= 0:
            raise ValueError("Regresión potencial: x, a y x_ref deben ser positivos")
        return self.a * (x / self.x_ref) ** self.b

    def diccionario(self):
        return asdict(self)


def ajustar_potencial(x, y, nombre="ajuste", x_ref=400000):
    if len(x) != len(y) or len(x) < 3:
        raise ValueError("Se requieren al menos 3 pares para ajustar una regresión")
    if any(v <= 0 or not math.isfinite(v) for v in [*x, *y]):
        raise ValueError("Los datos de regresión deben ser positivos y finitos")
    lx = [math.log(v / x_ref) for v in x]
    ly = [math.log(v) for v in y]
    mx, my = sum(lx) / len(x), sum(ly) / len(y)
    sxx = sum((v - mx) ** 2 for v in lx)
    if sxx < 1e-15:
        raise ValueError("No hay variación de MTOW para ajustar la regresión")
    b = sum((u - mx) * (v - my) for u, v in zip(lx, ly)) / sxx
    a = math.exp(my - b * mx)
    pred = [a * (v / x_ref) ** b for v in x]
    sst = sum((v - my) ** 2 for v in ly)
    sse = sum((math.log(p) - v) ** 2 for p, v in zip(pred, ly))
    return Potencial(nombre, a, b, x_ref, len(x), 1 - sse / sst if sst > 1e-15 else None,
                     math.sqrt(sum((p-v)**2 for p, v in zip(pred, y)) / len(x)),
                     min(x), max(x), "OLS log-log sobre CSV editable; agrupado por subfamilia")


def leer_analogos(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(8192)
        f.seek(0)
        delimiter = ";" if sample.splitlines()[0].count(";") else ","
        rows = list(csv.DictReader(f, delimiter=delimiter))
    for i, row in enumerate(rows, 2):
        for key in ["mtow_kg", "oew_kg", "longitud_m", "envergadura_m", "superficie_m2"]:
            raw = row.get(key, "").strip()
            try:
                row[key] = float(raw.replace(",", ".")) if raw else None
            except ValueError as e:
                raise ValueError(f"{path}, fila {i}, columna {key}: número inválido {raw!r}") from e
    return rows


def datos_agrupados(rows, y_key, agrupar=True):
    groups = defaultdict(list)
    rejected = []
    for i, r in enumerate(rows):
        if str(r.get("activo", "1")).strip().lower() not in {"1", "true", "si", "sí"}:
            continue
        x, y = r.get("mtow_kg"), r.get(y_key)
        if not x or not y or x <= 0 or y <= 0 or not math.isfinite(x+y):
            rejected.append(r.get("modelo", str(i)))
            continue
        if y_key == "oew_kg" and y >= x:
            raise ValueError(f"OEW >= MTOW en {r['modelo']}; corrige la tabla")
        key = (r.get("grupo") or r["modelo"]) if agrupar else f"{i}:{r['modelo']}"
        groups[key].append((x, y))
    # Media geométrica coherente con el ajuste en logaritmos. Una observación
    # por subfamilia evita dar más peso a familias con muchas motorizaciones.
    data = [{"grupo": k, "x": math.exp(sum(math.log(v[0]) for v in vals)/len(vals)),
             "y": math.exp(sum(math.log(v[1]) for v in vals)/len(vals)),
             "variantes": len(vals)} for k, vals in groups.items()]
    return data, rejected


def preparar(rows, tables):
    models, audit = {}, {}
    for name, spec in tables["regresiones"].items():
        data, rejected = datos_agrupados(rows, spec["columna_y"], tables["agrupar_por_subfamilia"])
        if spec["modo"] == "ajustar_csv":
            model = ajustar_potencial([d["x"] for d in data], [d["y"] for d in data], name, spec["x_ref"])
        elif spec["modo"] == "coeficientes":
            model = Potencial(name, spec["a"], spec["b"], spec["x_ref"], fuente=spec["fuente_coeficientes"])
        else:
            raise ValueError(f"Modo desconocido para regresión {name}")
        models[name] = model
        audit[name] = {"datos": data, "excluidos_por_dato_incompleto": rejected, "modelo": model.diccionario()}
    return models, audit
