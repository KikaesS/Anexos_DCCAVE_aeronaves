"""Lee XLSX como ZIP/XML y recalcula el subconjunto escalar del ejemplo Scholz.

No abre Excel, no escribe el libro y nunca usa cachés como precedentes de fórmula.
No es un motor Excel general: fórmulas/celdas desconocidas se informan como error.
"""
from __future__ import annotations
import argparse
import ast
import csv
import hashlib
import json
import math
import operator
from pathlib import Path
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
S1 = "1.) Preliminary Sizing I"
S2 = "2.) Max. Glide Ratio in Cruise"
S3 = "3.) Preliminary Sizing II"


def trasladar_formula(formula, origen, destino):
    """Expande referencias A1 relativas de fórmulas shared OpenXML; conserva $."""
    def coordenadas(addr):
        m = re.fullmatch(r"([A-Z]+)(\d+)", addr)
        col = 0
        for letter in m[1]:
            col = 26*col+ord(letter)-64
        return col, int(m[2])
    oc, of = coordenadas(origen)
    dc, df = coordenadas(destino)
    def move(m):
        col, row = coordenadas(m[2]+m[4])
        col += 0 if m[1] else dc-oc
        row += 0 if m[3] else df-of
        if col < 1 or row < 1:
            raise ValueError("Referencia trasladada fuera de hoja")
        letters = ""
        while col:
            col, rem = divmod(col-1, 26)
            letters = chr(65+rem)+letters
        return m[1]+letters+m[3]+str(row)
    parts = re.split(r'("(?:[^"]|"")*")', formula)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"(?<![\w])([$]?)([A-Z]{1,3})([$]?)(\d+)(?![\w])", move, parts[i])
    return "".join(parts)


def leer_xlsx(path):
    """Conserva valor literal, fórmula, caché y atributos de fórmula por separado."""
    path = Path(path)
    with ZipFile(path) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        targets = {r.attrib["Id"]: r.attrib["Target"] for r in rels}
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = ["".join(si.itertext()) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        names = {n.attrib["name"]: n.text for n in wb.findall("s:definedNames/s:definedName", NS)}
        sheets = {}
        for s in wb.findall("s:sheets/s:sheet", NS):
            target = targets[s.attrib[f"{{{REL}}}id"]]
            part = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
            sheet = ET.fromstring(z.read(part))
            cells = {}
            for c in sheet.findall(".//s:sheetData/s:row/s:c", NS):
                addr, typ = c.attrib["r"], c.attrib.get("t", "n")
                f, v = c.find("s:f", NS), c.find("s:v", NS)
                raw = None if v is None else v.text
                if typ == "s":
                    val = strings[int(raw)] if raw is not None else None
                elif typ == "inlineStr":
                    val = "".join(c.find("s:is", NS).itertext())
                elif typ in {"str", "e"}:
                    val = raw
                elif typ == "b":
                    val = raw == "1"
                else:
                    val = float(raw) if raw not in (None, "") else None
                cells[addr] = {"celda": addr, "tipo": typ, "formula": None if f is None else (f.text or ""),
                               "atributos_formula": {} if f is None else dict(f.attrib),
                               "valor_literal": val if f is None else None,
                               "cache_guardada": val if f is not None else None}
            masters = {c["atributos_formula"].get("si"): (addr, c["formula"])
                       for addr, c in cells.items() if c["atributos_formula"].get("t") == "shared" and c["formula"]}
            for addr, c in cells.items():
                if c["atributos_formula"].get("t") == "shared":
                    c["formula_xml_original"] = c["formula"]
                    master = masters.get(c["atributos_formula"].get("si"))
                    if master:
                        c["formula"] = trasladar_formula(master[1], master[0], addr)
                        c["origen_formula_compartida"] = master[0]
            sheets[s.attrib["name"]] = cells
        calc = wb.find("s:calcPr", NS)
    return {"archivo": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "propiedades_calculo": {} if calc is None else calc.attrib, "nombres": names, "hojas": sheets}


class Evaluador:
    """Evaluador AST de operaciones escalares inspeccionadas; sin eval ni ejecución."""
    binary = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
              ast.Div: operator.truediv, ast.Pow: operator.pow}
    compare = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
               ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}

    def __init__(self, book):
        self.book, self.memo, self.active = book, {}, set()

    def cell(self, sheet, address):
        address = address.replace("$", "")
        key = (sheet, address)
        if key in self.memo:
            return self.memo[key]
        if key in self.active:
            raise ValueError(f"Referencia circular: {sheet}!{address}")
        c = self.book["hojas"].get(sheet, {}).get(address)
        if c is None:
            raise ValueError(f"Celda ausente: {sheet}!{address}")
        if c["formula"] is None:
            if c["tipo"] == "e":
                raise ValueError(f"Error literal: {sheet}!{address}: {c['valor_literal']}")
            return c["valor_literal"]
        if not c["formula"] or c["atributos_formula"].get("t") in {"array", "dataTable"}:
            raise ValueError("Fórmula compartida/matricial/data table no soportada")
        self.active.add(key)
        try:
            value = self.expression(c["formula"], sheet)
            self.memo[key] = value
            return value
        finally:
            self.active.remove(key)

    def expression(self, formula, sheet):
        expr = formula.removeprefix("=").replace("^", "**").replace("<>", "!=")
        expr = re.sub(r"(?<![<>=!])=(?!=)", "==", expr)
        # Quoted sheet references first; local references outside string literals second.
        expr = re.sub(r"'((?:[^']|'')+)'!(\$?[A-Z]+\$?\d+)",
                      lambda m: f'REF({json.dumps(m[1].replace(chr(39)*2, chr(39)))},{json.dumps(m[2])})', expr)
        parts = re.split(r'("(?:[^"\\]|\\.)*")', expr)
        for i in range(0, len(parts), 2):
            parts[i] = re.sub(r"(?<![\w])\$?([A-Z]{1,3})\$?(\d+)(?![\w])",
                              lambda m: f'REF({json.dumps(sheet)},{json.dumps(m[1]+m[2])})', parts[i])
        return self.node(ast.parse("".join(parts), mode="eval").body, sheet)

    def node(self, n, sheet):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in self.binary:
            return self.binary[type(n.op)](self.node(n.left, sheet), self.node(n.right, sheet))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            val = self.node(n.operand, sheet)
            return -val if isinstance(n.op, ast.USub) else val
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in self.compare:
            return self.compare[type(n.ops[0])](self.node(n.left, sheet), self.node(n.comparators[0], sheet))
        if isinstance(n, ast.Name):
            target = self.book["nombres"].get(n.id)
            if target is None:
                raise ValueError(f"Nombre no soportado: {n.id}")
            return self.expression(target, sheet)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            name = n.func.id.upper()
            if name == "IF" and len(n.args) == 3:
                return self.node(n.args[1] if self.node(n.args[0], sheet) else n.args[2], sheet)
            if name == "CHOOSE":
                choice = self.node(n.args[0], sheet)
                if choice != int(choice) or not 1 <= choice < len(n.args):
                    raise ValueError("Índice CHOOSE inválido")
                return self.node(n.args[int(choice)], sheet)
            args = [self.node(a, sheet) for a in n.args]
            if name == "REF" and len(args) == 2:
                return self.cell(*args)
            functions = {"SQRT": math.sqrt, "POWER": operator.pow, "PI": lambda: math.pi,
                         "EXP": math.exp, "LN": math.log, "MIN": min, "MAX": max, "ABS": abs}
            if name in functions:
                return functions[name](*args)
        raise ValueError(f"Sintaxis Excel no soportada: {ast.dump(n)}")


def contrastes_codigo(book):
    """Casos de mismo dato y ecuación compartida; no compara aviones distintos."""
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from ecuaciones.mision import breguet_crucero, breguet_espera
    from ecuaciones.geometria import ala
    from ecuaciones.atmosfera import G
    from ecuaciones.aerodinamica import carga_empuje, factor_inducido, ld_max
    ev = Evaluador(book)
    v = lambda addr: ev.cell(S3, addr)
    tsfc_h = v("C64") * v("C16") * 3600
    rows = []
    def add(test, cell, expected, actual, unit, note=""):
        error = actual-expected
        rows.append({"prueba": test, "hoja": S3, "celda": cell, "excel_recalculado": expected,
                     "codigo": actual, "error_absoluto": error,
                     "error_relativo": error/expected if expected else None,
                     "coincide_1e_9": math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-10),
                     "unidad": unit, "nota": note})
    add("Breguet crucero", "C67", v("C67"), breguet_crucero(v("C56"), v("C52"), v("G9"), tsfc_h), "fracción masa",
        "TSFC Excel kg/(N*s) convertido mediante g_excel*3600 a 1/h")
    add("Breguet espera", "C73", v("C73"), breguet_espera(v("C70"), v("G9"), tsfc_h), "fracción masa")
    add("Polar L/D máximo", "C7", v("C7"), ld_max(v("C10"), factor_inducido(v("C8"), v("C9"))), "1")
    add("Superficie desde carga alar", "C103", v("C103"), ala(v("C99"), v("C43")*G, v("C8"), 0.3)["superficie_m2"], "m²",
        "W/S Excel es kg/m²; se multiplica por g del módulo geométrico")
    for r in (22, 30, 33, 37):
        q = v(f"E{r}")*v("C15")*v("C12")**2/2
        ws = v(f"F{r}")*v("C16")
        actual = carga_empuje(ws, q, v("C10"), factor_inducido(v("C8"), v("C9")), 1, v(f"C{r}"))
        add("Restricción crucero con alpha del Excel", f"D{r}", v(f"D{r}"), actual, "T/W",
            "Usa el lapse empírico Excel, NO valida el mapa motor del VVIP")
    return rows


def auditar(path):
    book = leer_xlsx(path)
    evaluator = Evaluador(book)
    rows = []
    for name, cells in book["hojas"].items():
        for address, c in cells.items():
            if c["formula"] is None:
                continue
            row = {"hoja": name, **c}
            try:
                result = evaluator.cell(name, address)
                cache = c["cache_guardada"]
                row.update(recalculado_independiente=result, estado="recalculado")
                if isinstance(result, (int, float)) and not isinstance(result, bool) and isinstance(cache, (int, float)):
                    row["error_cache"] = result-cache
                    row["cache_coincide_1e_9"] = math.isclose(result, cache, rel_tol=1e-9, abs_tol=1e-9)
                else:
                    row["cache_coincide_1e_9"] = result == cache
            except (ValueError, KeyError, TypeError, ArithmeticError, SyntaxError) as error:
                row.update(recalculado_independiente=None, estado="no soportado o error", detalle=str(error))
            rows.append(row)
    try:
        comparisons = contrastes_codigo(book)
    except (ValueError, KeyError, TypeError, ArithmeticError, SyntaxError) as error:
        comparisons = [{"estado": "contraste no disponible", "detalle": str(error)}]
    return {"libro": book, "formulas": rows, "contrastes_codigo": comparisons,
            "resumen": {"formulas": len(rows), "recalculadas": sum(r["estado"] == "recalculado" for r in rows),
                        "sin_soporte_o_error": sum(r["estado"] != "recalculado" for r in rows)},
            "unidades": {"carga_alar": "kg/m² Excel; multiplicar por g para N/m²", "sfc": "kg/(N*s) Excel; multiplicar por g*3600 para 1/h",
                         "alcance": "NM*1852 -> m", "altitud": "km en tabla; m en misión; ft en presentación", "g_excel": 9.81},
            "limites": ["Cachés conservadas como evidencia histórica, no usadas para recalcular.",
                        "Evaluador escalar limitado al subconjunto inspeccionado, no motor Excel general.",
                        "No se ha ejecutado la recalculación nativa de Microsoft Excel.",
                        "Misión y polar del ejemplo Scholz no son requisitos ni calibración del VVIP.",
                        "Excel tiene superficies y empuje, no geometría 3D ni CG/trim/dinámica.",
                        "C76/C77 (arranque/taxi) se añaden en fuel C108, pero no en balance MTOW C99: revisar convención masa rampa/despegue antes de comparar totales."]}


def guardar_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, delimiter=";")
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("excel", type=Path)
    p.add_argument("--salida", type=Path, default=Path("resultados_validacion"))
    args = p.parse_args()
    result = auditar(args.excel)
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida/"auditoria_excel.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    guardar_csv(args.salida/"formulas_excel.csv", result["formulas"])
    guardar_csv(args.salida/"contrastes_excel_codigo.csv", result["contrastes_codigo"])
    print(json.dumps(result["resumen"], ensure_ascii=False))
    return 1 if result["resumen"]["sin_soporte_o_error"] or any(r.get("coincide_1e_9") is not True for r in result["contrastes_codigo"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
