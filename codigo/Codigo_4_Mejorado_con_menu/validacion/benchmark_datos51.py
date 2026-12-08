"""Audita las referencias 5.1 sin ejecutar ni calibrar el modelo aeronáutico.

Sólo utiliza la biblioteca estándar. Los PDF y las lecturas manuales son las
fuentes de los datos; este programa comprueba integridad, no su validez física.
Ejemplo: python -B validacion/benchmark_datos51.py --salida resultados/datos51
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen


def cargar_catalogo(raiz: str | Path | None = None) -> dict:
    root = Path(raiz) if raiz else Path(__file__).resolve().parents[1]
    return json.loads((root / "datos/benchmarks51/benchmarks51.json").read_text(encoding="utf-8"))


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def auditar_catalogo(catalogo: dict, raiz: str | Path) -> dict:
    """Devuelve comprobaciones documentales; no significa validación de avión."""
    root = Path(raiz)
    manifest = json.loads((root / "fuentes_pdf/manifest_benchmarks51.json").read_text(encoding="utf-8"))
    sources = {s["id"]: s for s in manifest["fuentes"]}
    checks: list[dict] = []

    def check(cid: str, ok: bool, evidence: str, warning: bool = False) -> None:
        checks.append({"id": cid, "estado": "OK" if ok else "ADVERTENCIA" if warning else "ERROR", "evidencia": evidence})

    rows = catalogo["aeronaves"]
    ids = [a["id"] for a in rows]
    check("ids_unicos", len(ids) == len(set(ids)), ", ".join(ids))
    plan = catalogo["particion_previa"]
    train = set(plan["entrenamiento"])
    hold = set(plan["holdout"]) | set(plan["holdout_exploratorio"])
    check("particion_sin_solape", not train & hold and train | hold == set(ids), str(plan))
    check("747_excluido_ajuste", "b747_8i" not in train and "b747_8i" in hold, "747 queda reservado fuera de entrenamiento.")
    families_train = {a["familia"] for a in rows if a["id"] in train}
    families_hold = {a["familia"] for a in rows if a["id"] in hold}
    check("familias_sin_solape", not families_train & families_hold, f"train={sorted(families_train)}, holdout={sorted(families_hold)}")
    check("plan_previo", plan.get("estado") == "CONGELADA_ANTES_DE_AJUSTAR", "La declaración temporal es documental; este auditor no demuestra por sí solo ausencia de contaminación previa.")
    for sid, src in sources.items():
        path = root / "fuentes_pdf" / src["archivo"]
        exists = path.is_file()
        check(sid + ".archivo", exists, str(path))
        if exists:
            check(sid + ".sha256", _hash(path) == src["sha256"], _hash(path))
            check(sid + ".pdf", path.read_bytes().startswith(b"%PDF"), src["archivo"])
        check(sid + ".paginas", all(1 <= p["pdf"] <= src["numero_paginas"] for p in src["paginas"]), "Páginas documentadas dentro de los límites del PDF.")
    required = ["mtow_kg", "oew_kg", "mlw_kg", "mzfw_kg", "combustible_util_kg", "combustible_util_l", "envergadura_m", "longitud_m", "diametro_m", "empuje_to_por_motor_n", "empuje_mct_por_motor_n"]
    for a in rows:
        aid = a["id"]
        check(aid + ".masas", 0 < a["oew_kg"] < a["mzfw_kg"] <= a["mtow_kg"] and a["oew_kg"] < a["mlw_kg"] <= a["mtow_kg"], "OEW < MZFW/MLW <= MTOW; no afirma que MTOW admita full fuel + full payload.")
        for field in required:
            provenance = a.get("trazabilidad", {}).get(field, {})
            src = sources.get(provenance.get("fuente"), {})
            page = provenance.get("pagina_pdf")
            ok = isinstance(a.get(field), (int, float)) and a[field] > 0 and src and isinstance(page, int) and 1 <= page <= src["numero_paginas"]
            check(aid + ".fuente." + field, bool(ok), str(provenance))
        check(aid + ".crew_no_inventado", a["crew_kg_publicado"] is None and a["oew_sin_crew_kg"] is None, a["crew_convencion"])
        check(aid + ".S_auxiliar", a["superficie_alar_m2"] is None and a["trazabilidad"]["superficie_auxiliar_m2"]["rol"] == "hipotesis_entrada", "Superficie auxiliar separada de referencia primaria no disponible.")
        check(aid + ".sin_deck_ficticio", a["motor_convencion"]["mapa_vuelo_primario"] is None and a["motor_convencion"]["tsfc_crucero_primario"] is None, "Un rating estático no se transforma en un mapa certificado de vuelo.")
        mission = a["payload_range"]
        lb = catalogo["convenciones"]["masa_lb_a_kg"]
        calc_fuel = (mission["brake_release_lb"] - mission["zfw_lb_aprox"]) * lb
        check(aid + ".balance_lectura", abs(calc_fuel - mission["combustible_al_soltar_frenos_kg_aprox"]) < 1e-6, "BRGW-ZFW = combustible cargado al soltar frenos, no consumo.")
        check(aid + ".payload_lectura", abs((mission["zfw_lb_aprox"] - a["oew_lb"]) * lb - mission["payload_kg_aprox"]) < 1e-6, "Payload derivado del OEW de la misma fila, no de un peso vacío ajeno.")
        check(aid + ".lectura_dentro_capacidad", calc_fuel <= a["combustible_util_kg"] + mission["incertidumbre_zfw_lb"] * lb, "Capacidad contrastada con incertidumbre orientativa de lectura.")
        check(aid + ".reservas_no_inventadas", mission["reservas_cuantificadas"] is None and mission["perfil_publicado"]["reservas_cuantificadas"] is None, "Typical mission rules no especifica reservas cuantitativas.")
        for field in ["pista_to", "pista_landing"]:
            runway = a[field]
            lo, hi = runway["intervalo_m"]
            check(aid + "." + field, 0 < lo < hi and runway["pagina_pdf"] > 0, f"{lo}–{hi} m; {runway['metodo']}")
        check(aid + ".landing_a_mlw", abs(a["pista_landing"]["peso_kg"] - a["mlw_kg"]) < 1, "No se extrapola la curva landing a MTOW.")
        check(aid + ".mision_comparable_exacta", False, mission["comparabilidad_mision"], warning=True)
    check("muestra_pequena", False, "Dos familias de entrenamiento: no sustentan ajuste multiparamétrico ni una validación estadística general.", warning=True)
    tsfc_path = root / "datos/benchmarks51/tsfc_motor_nasa2020.json"
    if tsfc_path.is_file():
        tsfc = json.loads(tsfc_path.read_text(encoding="utf-8"))
        exact = {r["motor_solicitado"]: r for r in tsfc["filas"] if r["tipo_fila"] == "exacto_publicado"}
        absent = {r["motor_solicitado"]: r for r in tsfc["filas"] if r["tipo_fila"] == "solicitado_ausente"}
        check("tsfc_modelos_exactos", set(exact) == {"CFM56-7B26", "GE90-115B"}, "Sólo estos dos modelos solicitados aparecen en la tabla IX.")
        check("tsfc_ausencias_explicitas", set(absent) == {"GEnx-1B67", "GEnx-2B67"} and all(r["tsfc_lb_lbf_h"] is None for r in absent.values()), "Un vecino de familia y un motor simulado no rellenan automáticamente la ausencia.")
        for r in tsfc["filas"]:
            if r["tsfc_lb_lbf_h"] is None:
                continue
            # Dos convenciones distintas deben concordar dimensionalmente:
            # flujo másico/empuje y flujo de peso/empuje.
            kg_n_s = r["tsfc_lb_lbf_h"] * 0.45359237 / (4.4482216152605 * 3600)
            check("tsfc_unidad." + r["motor_tabla"], abs(kg_n_s - r["tsfc_kg_n_s"]) < 1e-12 and abs(r["c_peso_h_1"] - r["tsfc_lb_lbf_h"]) < 1e-12, "Conversión lb/(lbf h) a kg/(N s), con gravedad estándar y altitud/Mach separados.")
        check("tsfc_no_deck", False, "La recopilación NASA no declara throttle, sangrados, instalación o degradación por fila; no certifica un mapa de vuelo.", warning=True)
    failures = sum(x["estado"] == "ERROR" for x in checks)
    return {"estado": "INTEGRIDAD_DOCUMENTAL_OK_CON_LIMITACIONES" if not failures else "ERROR_INTEGRIDAD_DOCUMENTAL", "validacion_fisica": False, "errores": failures, "advertencias": sum(x["estado"] == "ADVERTENCIA" for x in checks), "sha256_catalogo": _hash(root / "datos/benchmarks51/benchmarks51.json"), "sha256_manifest": _hash(root / "fuentes_pdf/manifest_benchmarks51.json"), "comprobaciones": checks}


def resumen_aeronaves(catalogo: dict) -> list[dict]:
    fields = ["id", "familia", "variante", "particion", "mtow_kg", "oew_kg", "mlw_kg", "mzfw_kg", "combustible_util_kg", "combustible_util_l", "envergadura_m", "longitud_m", "diametro_m", "superficie_alar_m2", "superficie_auxiliar_m2", "motores", "motor", "empuje_to_por_motor_n", "empuje_mct_por_motor_n", "mach_crucero", "crew_kg_publicado", "oew_nota"]
    return [{k: a.get(k) for k in fields} for a in catalogo["aeronaves"]]


def _csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else "NO_DISPONIBLE" if v is None else v for k, v in row.items()})


def exportar(raiz: str | Path, salida: str | Path) -> dict:
    root, out = Path(raiz), Path(salida)
    cat = cargar_catalogo(root)
    result = auditar_catalogo(cat, root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "auditoria_datos51.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    _csv(out / "aeronaves51.csv", resumen_aeronaves(cat))
    trace = [{"aeronave": a["id"], "parametro": k, "valor": a.get(k), **v} for a in cat["aeronaves"] for k, v in a["trazabilidad"].items()]
    _csv(out / "trazabilidad51.csv", trace)
    _csv(out / "payload_range51.csv", [{"aeronave": a["id"], **a["payload_range"]} for a in cat["aeronaves"]])
    _csv(out / "pistas51.csv", [{"aeronave": a["id"], "operacion": k, **a[k]} for a in cat["aeronaves"] for k in ["pista_to", "pista_landing"]])
    _csv(out / "comprobaciones_datos51.csv", result["comprobaciones"])
    return result


def descargar_fuentes(raiz: str | Path) -> None:
    """Descarga sólo ausentes y exige el hash registrado; nunca pisa un PDF."""
    root = Path(raiz)
    manifest = json.loads((root / "fuentes_pdf/manifest_benchmarks51.json").read_text(encoding="utf-8"))
    for src in manifest["fuentes"]:
        path = root / "fuentes_pdf" / src["archivo"]
        if path.exists():
            if _hash(path) != src["sha256"]:
                raise ValueError("Fuente existente con hash diferente: " + str(path))
            continue
        payload = urlopen(Request(src["url"], headers={"User-Agent": "Mozilla/5.0"}), timeout=90).read()
        if not payload.startswith(b"%PDF") or hashlib.sha256(payload).hexdigest() != src["sha256"]:
            raise ValueError("El PDF remoto cambió o no es la revisión registrada: " + src["url"])
        with path.open("xb") as file:
            file.write(payload)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--salida", type=Path, help="Exporta auditoría y CSV. Si se omite, sólo lee y muestra estado.")
    parser.add_argument("--descargar-fuentes", action="store_true", help="Requiere red; sólo fuentes oficiales ausentes y hash idéntico.")
    args = parser.parse_args()
    if args.descargar_fuentes:
        descargar_fuentes(args.raiz)
    result = exportar(args.raiz, args.salida) if args.salida else auditar_catalogo(cargar_catalogo(args.raiz), args.raiz)
    print(json.dumps({k: v for k, v in result.items() if k != "comprobaciones"}, ensure_ascii=False, indent=2))
    return 1 if result["errores"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
