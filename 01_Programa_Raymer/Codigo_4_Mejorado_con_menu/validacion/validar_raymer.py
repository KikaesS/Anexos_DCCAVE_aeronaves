"""Contrastes independientes de Raymer, Excel Scholz y un caso Boeing 747-8I.

El Excel se abre sólo como ZIP/XML y se conserva su hash. Las paridades
aritméticas se separan de la comparación con fabricante y de la atribución
de fuentes; ninguna de ellas convierte un MAPE histórico en precisión del
nuevo método. Los oráculos se escriben desde las ecuaciones impresas, sin
usar los coeficientes retornados por la API evaluada.
"""
from copy import deepcopy
import argparse
import csv
import hashlib
import importlib.util
import importlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
LB_PER_KG = 2.2046226218487757
PSF_PER_N_M2 = 0.020885434233150127
S1 = "1.) Preliminary Sizing I"
S2 = "2.) Max. Glide Ratio in Cruise"
S3 = "3.) Preliminary Sizing II"

# A_kg, A_lb, C de las tablas revisadas por edición, sin mezcla de filas.
BASICAS = {"edicion_6": (.97, 1.02, -.06), "edicion_7": (1.202, 1.272, -.072)}
MAPA_EXCEL = [
    (S1, "C31", "clmax_landing", "entrada del ejemplo Scholz", "CLmax=2.6 sin atribución Raymer en la celda"),
    (S1, "C32", "beta_landing", "entrada del ejemplo Scholz", "0.75"),
    (S1, "C34", "carga_alar_TO", "correlación de pista Scholz", "kg/m²; convertir a N/m² con g"),
    (S1, "C40", "k_TO", "coeficiente empírico Scholz", "2.34; no identificar con TOP Raymer sin cotejar ecuación/unidades"),
    (S1, "C42", "clmax_TO", "regla de experiencia Scholz", "0.8*CLmaxL; no identifica una tabla Raymer"),
    (S1, "C44", "T_W", "matching simplificado Scholz", "deriva de C43*C34"),
    (S1, "C49", "AR", "entrada del ejemplo Scholz", "10.02; no es una regresión histórica"),
    (S1, "C51", "CD0_TO_base", "entrada del ejemplo Scholz", "0.02 para segundo segmento; diferente de crucero"),
    (S1, "C52", "delta_CD_flap", "correlación empírica Scholz", "incremento dependiente de CL"),
    (S1, "C55", "e_TO", "entrada del ejemplo Scholz", "0.7; diferente del 0.85 de crucero"),
    (S2, "C8", "kE_teoria", "polar parabólica general", "0.5*sqrt(pi*e/Cfeq)"),
    (S2, "C11", "kE_Raymer", "Raymer indicado por etiqueta Excel", "15.8; edición no declarada; requiere fuente primaria aparte"),
    (S2, "C18", "kE_activo", "selector del ejemplo Scholz", "C18=C11"),
    (S2, "C19", "Swet_S", "entrada del ejemplo Scholz", "6.1; no procede de buildup del receptor"),
    (S2, "C21", "LDmax", "Raymer indicado combinado con entradas manuales", "kE*sqrt(AR/(Swet/S))"),
    (S3, "C9", "e_clean", "entrada del ejemplo Scholz", "0.85"),
    (S3, "C10", "CD0_cruise", "polar parabólica general", "CD0 inferido de LDmax, AR y e"),
    (S3, "G9", "LD_cruise", "polar parabólica general", "L/D a V/Vmd=3**0.25; distinto de LDmax"),
    (S3, "C22", "alpha_BPR_altitude", "correlación Scholz Gl.5.27", "BPR y altitud; no deck GEnx ni fórmula Raymer verificada"),
    (S3, "C64", "TSFC", "entrada del ejemplo Scholz", "kg/(N*s); normalizada 1/h multiplicando g*3600"),
    (S3, "C67", "fuel_fraction_cruise", "Breguet general", "V, L/D y TSFC constantes"),
    (S3, "C73", "fuel_fraction_loiter", "Breguet general", "fracción de masa restante"),
    (S3, "C78", "fraction_TO", "Roskam indicado por tabla Excel", "0.995"),
    (S3, "C79", "fraction_climb", "Roskam indicado por tabla Excel", "0.98"),
    (S3, "C86", "mission_fuel_fraction", "producto de fracciones y Breguet", "no trayectoria integrada ni reabastecimiento"),
    (S3, "C88", "empty_fraction", "Loftin explícito en Excel", "0.23+1.04*T/W; no ley Raymer We/W0"),
    (S3, "C90", "empty_fraction_activa", "selector enlazado a Loftin", "C90=C88"),
    (S3, "C99", "MTOW", "balance de masa algebraico general", "payload/(1-fuelFraction-emptyFraction)"),
    (S3, "C101", "OEW", "resultado de Loftin/Scholz", "no We Raymer excluyendo crew"),
    (S3, "C103", "wing_area", "identidad geométrica general", "masa kg / carga alar kg/m²"),
    (S3, "C108", "fuel_incl_taxi", "convención de masa del Excel", "C76/C77 incluidos aquí, pero no en C99"),
]


def positivo(value, name):
    if not math.isfinite(value) or value <= 0:
        raise ValueError(name+" debe ser positivo y finito")
    return value


def oraculo_basico(masa_kg, edicion="edicion_6", kvs=1.0):
    """Raymer We/W0 en MKS: coeficientes impresos, no API/catálogo evaluado."""
    a_kg, _, exponent = BASICAS[edicion]
    return a_kg*positivo(masa_kg, "masa")**exponent*positivo(kvs, "Kvs")


def oraculo_refinado_v7(masa_kg, ar, tw, ws_n_m2, mach_max, kvs=1.0):
    """Tabla 15.1 actualizada, jet transport; W0 lb y W/S lb/ft², sin offset."""
    for value, name in ((masa_kg, "masa"), (ar, "AR"), (tw, "T/W"),
                        (ws_n_m2, "W/S"), (mach_max, "Mach"), (kvs, "Kvs")):
        positivo(value, name)
    return (.869*(masa_kg*LB_PER_KG)**-.037*ar**.398*tw**.1
            *(ws_n_m2*PSF_PER_N_M2)**-.161*mach_max**.05*kvs)


def oraculo_refinado_v6(masa_kg, ar, tw, ws_n_m2, mach_max, kvs=1.0):
    """Tabla 6.1: jet transport; conserva el término independiente 0.32."""
    for value, name in ((masa_kg, "masa"), (ar, "AR"), (tw, "T/W"),
                        (ws_n_m2, "W/S"), (mach_max, "Mach"), (kvs, "Kvs")):
        positivo(value, name)
    return (.32+.66*(masa_kg*LB_PER_KG)**-.13*ar**.3*tw**.06
            *(ws_n_m2*PSF_PER_N_M2)**-.05*mach_max**.05)*kvs


def cargar_modulo(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def auditar_excel_independiente(path, codigo=ROOT):
    """Valores calculados desde fórmulas; nunca cachés como precedentes."""
    path = Path(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    auditor = cargar_modulo(Path(codigo)/"validacion/auditar_excel.py", "auditor_scholz_para_raymer")
    book = auditor.leer_xlsx(path)
    ev = auditor.Evaluador(book)
    rows = []
    for sheet, cell, param, source, note in MAPA_EXCEL:
        raw = book["hojas"][sheet][cell]
        row = {"parametro": param, "hoja": sheet, "celda": cell, "formula": raw["formula"],
               "literal": raw["valor_literal"], "recalculado": None, "atribucion": source,
               "nota": note, "error": None}
        try:
            row["recalculado"] = ev.cell(sheet, cell)
        except (ValueError, KeyError, TypeError, ArithmeticError, SyntaxError) as exc:
            row["error"] = str(exc)
        rows.append(row)
    parity = auditor.contrastes_codigo(book)
    after = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"archivo": str(path.resolve()), "sha256_antes": before, "sha256_despues": after,
            "original_preservado": before == after, "mapa_atribucion": rows,
            "paridades_ecuaciones_compartidas": parity,
            "limites": ["El libro es un ejemplo Scholz que combina Raymer, Loftin, Roskam y fórmulas generales.",
                        "La paridad verifica aritmética/unidades; no prueba precisión predictiva Raymer ni del receptor.",
                        "El evaluador XML no es una recalculación nativa de Microsoft Excel."]}


def validar_motor(codigo=ROOT):
    """Compara API real con puntos calculados a mano y rechazos esperados."""
    module = cargar_modulo(Path(codigo)/"ecuaciones/raymer.py", "raymer_bajo_prueba")
    catalog = module.cargar_catalogo(codigo)
    rows = []
    shared = dict(mtow_kg=400000., ar=8.5, tw=.3, ws_n_m2=7000., mach_max=.85,
                  swet_s=6.1, e=.85, cfe=.0026, sweep_le_deg=40., kvs=1.)

    def caso(name, id, edition, cls, inputs, expected, tolerance=1e-10):
        row = dict(caso=name, id=id, edicion=edition, clase=cls, esperado=expected,
                   calculado=None, error_absoluto=None, coincide=False, estado="no evaluable",
                   tolerancia=tolerance, error=None)
        try:
            answer = module.estimar(id, inputs, edicion=edition, clase=cls, catalogo=catalog)
            value = answer["valor"]
            row.update(calculado=value, error_absoluto=value-expected,
                       coincide=math.isclose(value, expected, rel_tol=tolerance, abs_tol=tolerance),
                       fuente=answer["fuente"], formula_id=answer["formula_id"],
                       unidad=answer["unidad"], pagina=answer.get("pagina"), pagina_pdf=answer.get("pagina_pdf"))
            row["estado"] = "coincide con oráculo" if row["coincide"] else "difiere del oráculo"
        except (ValueError, KeyError, TypeError, RuntimeError, OSError) as exc:
            row["error"] = str(exc)
        rows.append(row)

    for edition in ("edicion_6", "edicion_7"):
        for mass in (100000., 400000., 447695., 800000.):
            for kvs in (1., 1.04):
                inputs = {**shared, "mtow_kg": mass, "kvs": kvs}
                caso(f"básica {edition} {mass:g} kg Kvs={kvs:g}", "fraccion_vacio_basica",
                     edition, "jet_transport", inputs, oraculo_basico(mass, edition, kvs))
    caso("refinada 6 con offset", "fraccion_vacio_refinada", "edicion_6", "jet_transport", shared,
         oraculo_refinado_v6(400000, 8.5, .3, 7000, .85))
    caso("refinada 7 sin offset", "fraccion_vacio_refinada", "edicion_7", "jet_transport", shared,
         oraculo_refinado_v7(400000, 8.5, .3, 7000, .85))
    caso("L/D Raymer 6 civil jet K=15.5", "ld_maximo", "edicion_6", "civil_jet", shared,
         15.5*math.sqrt(8.5/6.1))
    caso("fricción equivalente civil transport", "cf_equivalente", "edicion_6", "civil_transport", shared, .0026)
    caso("CD0 desde Cfe, sin sumar buildup", "cd0", "edicion_6", "jet_transport", shared, .0026*6.1)
    ld = 15.5*math.sqrt(8.5/6.1)
    caso("CD0 desde polar L/D", "cd0_desde_ldmax", "edicion_6", "jet_transport", {**shared, "ld_max": ld},
         math.pi*8.5*.85/(4*ld**2))
    caso("Oswald usa LE=40 grados", "oswald", "edicion_6", "normal_swept_wing", shared,
         4.61*(1-.045*8.5**.68)*math.cos(math.radians(40))**.15-3.1)
    caso("volumen cola horizontal", "volumen_cola_h", "edicion_6", "jet_transport", shared, 1.)
    caso("volumen cola vertical", "volumen_cola_v", "edicion_6", "jet_transport", shared, .09)
    caso("longitud 6 coeficiente MKS", "longitud_fuselaje", "edicion_6", "jet_transport", shared, .287*400000**.43)
    caso("T/W máximo Mach edición6", "tw_referencia", "edicion_6", "jet_transport", shared, .267*.85**.363)
    caso("T/W máximo Mach edición7", "tw_referencia", "edicion_7", "jet_transport", shared, .297*.85**.35)
    caso("TSFC crucero normalizada 1/h", "tsfc_crucero", "edicion_6", "high_bypass_turbofan", shared, .5)
    caso("TSFC espera normalizada 1/h", "tsfc_espera", "edicion_6", "high_bypass_turbofan", shared, .4)
    caso("CLmax limpio usa cuarto de cuerda, no LE", "clmax_limpio", "edicion_6", "high_aspect_ratio_wing",
         {**shared, "clmax_perfil": 1.8, "sweep_deg": 37.5, "sweep_le_deg": 40.},
         .9*1.8*math.cos(math.radians(37.5)))
    for position, expected in ((0., 7.5), (.5, 8.75), (1., 10.)):
        caso(f"AR rango publicado posición {position:g}", "ar", "edicion_6", "jet_transport",
             {**shared, "posicion_rango": position}, expected)
    rejects = []
    for name, id, inputs, edition, cls in (
            ("edición inexistente", "fraccion_vacio_basica", shared, "edicion_inexistente", "jet_transport"),
            ("ID no documentado no hereda otra fórmula", "id_inexistente", shared, "edicion_6", "jet_transport"),
            ("masa no positiva", "fraccion_vacio_basica", {**shared, "mtow_kg": 0}, "edicion_6", "jet_transport"),
            ("masa no finita", "fraccion_vacio_basica", {**shared, "mtow_kg": float("nan")}, "edicion_6", "jet_transport"),
            ("rango no se extrapola por defecto", "ar", {**shared, "posicion_rango": 1.1}, "edicion_6", "jet_transport"),
            ("Kvs fuera de tabla", "fraccion_vacio_basica", {**shared, "kvs": 1.5}, "edicion_6", "jet_transport"),
            ("edición 7 no hereda Oswald barrido de edición 6", "oswald", {**shared, "sweep_le_deg": 40.}, "edicion_7", "jet_transport")):
        row = {"caso": name, "rechazo_esperado": True, "rechazado": False, "detalle": None}
        try:
            module.estimar(id, inputs, edicion=edition, clase=cls, catalogo=catalog)
        except (ValueError, KeyError) as exc:
            row.update(rechazado=True, detalle=str(exc))
        rejects.append(row)
    # Manual cero legítimo y precedencia frente a una ruta histórica distinta.
    cfg = {"geometria": {"flecha_cuarto_cuerda_deg": 37.5}, "_raymer_catalogo": catalog,
           "_opciones_estimacion": {"activo": True, "edicion": "edicion_6", "clase": "jet_transport",
             "parametros": {"geometria.flecha_cuarto_cuerda_deg": {"modo": "manual", "valor": 0., "unidad": "deg"}}}}
    original = deepcopy(cfg)
    manual = module.resolver_parametro(cfg, "geometria.flecha_cuarto_cuerda_deg", shared)
    manual_check = {"valor": manual["valor"], "metodo": manual["metodo"],
                    "cero_conservado": manual["valor"] == 0, "configuracion_no_mutada": cfg == original}
    unit_rows = []
    for edition, (a_kg, a_lb, exponent) in BASICAS.items():
        kg = oraculo_basico(400000, edition)
        lb = a_lb*(400000*LB_PER_KG)**exponent
        unit_rows.append({"edicion": edition, "A_kg_impreso": a_kg,
            "A_kg_convertido_desde_A_lb": a_lb*LB_PER_KG**exponent,
            "fraccion_mks": kg, "fraccion_fps": lb, "diferencia_relativa": kg/lb-1,
            "dentro_redondeo_1pct": abs(kg/lb-1) < .01,
            "nota": "Tolerancia por coeficientes impresos redondeados; no precisión del modelo"})
    workbook_difference = {"k_excel": 15.8, "k_raymer6_publicado": 15.5,
        "LD_excel": 15.8*math.sqrt(10.02/6.1), "LD_raymer6": 15.5*math.sqrt(10.02/6.1),
        "interpretacion": "Fuentes/coeficientes distintos; no exigir paridad del nuevo K con el Excel ni llamar error de implementación a esta diferencia"}
    return {"estado": "ejecutado", "casos": rows, "rechazos": rejects,
            "manual": manual_check, "unidades_impresas": unit_rows,
            "diferencia_explicada_excel": workbook_difference,
            "todos_oraculos_coinciden": all(r["coincide"] for r in rows),
            "todos_rechazos_correctos": all(r["rechazado"] for r in rejects)}, module, catalog


def contrastar_747(module, catalog):
    """Caso externo publicado; OEW y We tienen convenciones diferentes."""
    rows, length_rows = [], []
    for edition in ("edicion_6", "edicion_7"):
        answer = module.estimar("fraccion_vacio_basica", {"mtow_kg": 447695., "kvs": 1.},
                                edicion=edition, clase="jet_transport", catalogo=catalog)
        we = answer["valor"]*447695.
        oew = we+1200.
        rows.append({"edicion": edition, "mtow_kg": 447695., "We_predicho_kg": we,
            "crew_supuesto_kg": 1200., "OEW_predicho_con_crew_supuesto_kg": oew,
            "OEW_Boeing_kg": 220128., "diferencia_OEW_kg": oew-220128.,
            "diferencia_relativa_OEW": oew/220128.-1,
            "comparabilidad": "parcial: We Raymer excluye crew; crew=1200 kg supuesto, no especificado en OEW ACAP",
            "fuente": "Boeing D6-58326-3 Rev E enero2026, PDFp14/sección2-3",
            "precision_global_metodo": None})
        length = module.estimar("longitud_fuselaje", {"mtow_kg": 447695., "mach_max": .85},
                                edicion=edition, clase="jet_transport", catalogo=catalog)
        length_rows.append({"edicion": edition, "longitud_predicha_m": length["valor"],
            "longitud_Boeing_m": 76.25, "diferencia_m": length["valor"]-76.25,
            "fuente": "Boeing D6-58326-3 Rev E enero2026, PDFp16/sección2-5",
            "nota": "Un punto de contraste de preestimación; cabina real tiene prioridad. C2=0 para esta clase: Mach no altera esta predicción.",
            "precision_global_metodo": None})
    return {"casos": rows, "interpretacion": "Un caso externo, sin calibrar coeficientes, no estima accuracy global ni MAPE de la familia",
            "longitudes": length_rows,
            "pista": {"takeoff_visual_Boeing_m": [3050, 3150], "landing_dry_visual_Boeing_m": [1930, 2030],
                "nota": "Referencia de ensayos independientes en validacion/reproduccion_747; no nueva predicción de pista en este módulo"}}


def verificar_semantica_crew(codigo, catalog):
    """Ejecuta la integración pesos: We Raymer no descuenta crew de referencia."""
    codigo = Path(codigo).resolve()
    cfg = json.loads((codigo/"datos/requisitos.json").read_text(encoding="utf-8-sig"))
    cfg["masas"].update(metodo_oew="raymer_historico", factor_tecnologia_oew=1.,
        tripulantes=12, masa_por_tripulante_kg=100., crew_incluido_oew_referencia_kg=10000.,
        interior_vvip_adicional_kg=0., sistemas_adicionales_kg=0., redundancia_adicional_kg=0.)
    cfg["_raymer_catalogo"] = catalog
    cfg["_opciones_estimacion"] = {"activo": True, "edicion": "edicion_6", "clase": "jet_transport",
        "parametros": {"masas.fraccion_vacio": {"modo": "historico", "correlacion": "fraccion_vacio_basica"}}}
    if str(codigo) not in sys.path:
        sys.path.insert(0, str(codigo))
    pesos = importlib.import_module("ecuaciones.pesos")
    if Path(pesos.__file__).resolve().parent != codigo/"ecuaciones":
        raise ValueError("Módulo de pesos cargado de otro checkout; ejecutar en proceso nuevo")
    result = pesos.masas(400000., cfg, None)
    expected_empty = 400000.*oraculo_basico(400000.)
    return {"WE_esperado_kg": expected_empty, "WE_calculado_kg": result["vacio_sin_crew_kg"],
            "OEW_esperado_kg": expected_empty+1200., "OEW_calculado_kg": result["oew_vvip_kg"],
            "crew_referencia_intencionalmente_distinto_kg": 10000.,
            "crew_referencia_deducido_kg": result["crew_referencia_deducido_kg"],
            "crew_una_sola_vez": math.isclose(result["oew_vvip_kg"], expected_empty+1200., abs_tol=1e-6),
            "no_descuenta_crew_referencia": result["crew_referencia_deducido_kg"] == 0.}


def comparar_metodos_excel(excel_report, module, catalog):
    """Mismos datos observables; no exige igualdad entre métodos diferentes."""
    values = {(r["hoja"], r["celda"]): r["recalculado"] for r in excel_report["mapa_atribucion"]}
    mass = values[S3, "C99"]
    ar, swet = values[S1, "C49"], values[S2, "C19"]
    inputs = {"mtow_kg": mass, "ar": ar, "swet_s": swet, "cfe": .0026,
              "e": values[S3, "C9"], "kvs": 1.}
    rows = []
    for edition in ("edicion_6", "edicion_7"):
        value = module.estimar("fraccion_vacio_basica", inputs, edition, "jet_transport", catalog)["valor"]
        rows.append({"parametro": "fracción vacía", "metodo": edition+" básica",
            "hoja": S3, "celda": "C88", "valor_excel": values[S3, "C88"], "valor_historico": value,
            "igualdad_exigida": False,
            "nota": "Excel usa Loftin y masa operativa; Raymer usa We sin crew. No se calcula accuracy entre convenciones distintas."})
    ld = module.estimar("ld_maximo", inputs, "edicion_6", "civil_jet", catalog)["valor"]
    rows.append({"parametro": "L/D máximo", "metodo": "Raymer6 KLD15.5",
        "hoja": S2, "celda": "C21", "valor_excel": values[S2, "C21"], "valor_historico": ld,
        "igualdad_exigida": False, "nota": "Mismos AR y Swet/S; coeficiente Excel15.8 frente libro6ª15.5, fuente/edición distinta."})
    cd_cf = module.estimar("cd0", inputs, "edicion_6", "jet_transport", catalog)["valor"]
    cd_ld = module.estimar("cd0_desde_ldmax", {**inputs, "ld_max": ld}, "edicion_6", "jet_transport", catalog)["valor"]
    for method, cd in (("Cfe equivalente Raymer6", cd_cf), ("polar desde LDmax Raymer6", cd_ld)):
        rows.append({"parametro": "CD0 crucero", "metodo": method, "hoja": S3, "celda": "C10",
            "valor_excel": values[S3, "C10"], "valor_historico": cd, "igualdad_exigida": False,
            "nota": "Alternativas para CD0; no sumarlas entre sí ni a buildup. Excel infiere CD0 desde LDmax elegido."})
    for param, sheet, cell, reason in (
            ("Oswald", S3, "C9", "Excel prescribe e y no proporciona flecha: faltan entradas para una comparación de fórmula histórica."),
            ("CLmax aterrizaje", S1, "C31", "Excel prescribe CLmax; no aporta perfil, flecha ni geometría de dispositivos comparables."),
            ("CLmax despegue", S1, "C42", "Excel aplica 0.8*CLmaxL; no equivale por sí mismo al modelo de dispositivos Raymer."),
            ("T/W despegue", S1, "C44", "Excel usa kTO=2.34 y pista empírica; no es la integración de campo compensado ni una regresión Raymer.")):
        rows.append({"parametro": param, "metodo": "sin comparación directa", "hoja": sheet, "celda": cell,
            "valor_excel": values[sheet, cell], "valor_historico": None, "igualdad_exigida": False, "nota": reason})
    return rows


def escribir_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codigo", type=Path, default=ROOT)
    parser.add_argument("--excel", type=Path)
    parser.add_argument("--salida", type=Path, default=ROOT/"validacion/resultados/raymer")
    args = parser.parse_args()
    args.codigo = args.codigo.resolve()
    if str(args.codigo) not in sys.path:
        sys.path.insert(0, str(args.codigo))
    excel = args.excel or args.codigo/"datos_origen/A-C_Preliminary_Sizing.xlsx"
    args.salida.mkdir(parents=True, exist_ok=True)
    report = {"alcance": "Paridad de ecuaciones, atribución de fuentes y contraste parcial con fabricante",
              "no_es": "No es precisión global del nuevo modelo ni validación certificada",
              "mape_historico_459": "No se reutiliza como accuracy Raymer; pertenece al análisis estadístico previo"}
    try:
        report["excel"] = auditar_excel_independiente(excel, args.codigo)
        report["raymer"], module, catalog = validar_motor(args.codigo)
        report["boeing_747"] = contrastar_747(module, catalog)
        report["semantica_crew"] = verificar_semantica_crew(args.codigo, catalog)
        report["comparacion_metodos_excel"] = comparar_metodos_excel(report["excel"], module, catalog)
        escribir_csv(args.salida/"mapa_atribucion_excel.csv", report["excel"]["mapa_atribucion"])
        escribir_csv(args.salida/"paridad_excel.csv", report["excel"]["paridades_ecuaciones_compartidas"])
        escribir_csv(args.salida/"raymer_oraculos.csv", report["raymer"]["casos"])
        escribir_csv(args.salida/"raymer_unidades_redondeadas.csv", report["raymer"]["unidades_impresas"])
        escribir_csv(args.salida/"boeing_747_pesos.csv", report["boeing_747"]["casos"])
        escribir_csv(args.salida/"boeing_747_longitudes.csv", report["boeing_747"]["longitudes"])
        escribir_csv(args.salida/"comparacion_metodos_excel.csv", report["comparacion_metodos_excel"])
        (args.salida/"validacion_raymer.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        good = (report["excel"]["original_preservado"] and
                all(r.get("coincide_1e_9") is True for r in report["excel"]["paridades_ecuaciones_compartidas"]) and
                report["raymer"]["todos_oraculos_coinciden"] and report["raymer"]["todos_rechazos_correctos"] and
                report["raymer"]["manual"]["cero_conservado"] and report["raymer"]["manual"]["configuracion_no_mutada"] and
                report["semantica_crew"]["crew_una_sola_vez"] and report["semantica_crew"]["no_descuenta_crew_referencia"])
        print(json.dumps({"excel_preservado": report["excel"]["original_preservado"],
                          "oraculos": len(report["raymer"]["casos"]), "verificacion_aritmetica_cumple": good}, ensure_ascii=False))
        return 0 if good else 2
    except (ValueError, KeyError, TypeError, RuntimeError, OSError) as exc:
        (args.salida/"estado_validacion.json").write_text(json.dumps({"estado": "fallo", "error": str(exc)}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("ERROR: "+str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
