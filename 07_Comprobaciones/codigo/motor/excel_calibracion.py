"""Genera el Excel de calibración del ciclo turbofán de ALAS.

El libro reproduce con fórmulas el ciclo de `ciclo_turbofan.py` (el de ALAS) en
seis casos y deja preparado Solver para recalcular FPR y TIT con otro motor.
Los valores iniciales de FPR y TIT son los que da la calibración en Python.

Uso: python excel_calibracion.py [salida.xlsx]
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.defined_name import DefinedName

from ciclo_turbofan import GENX_2B67, LB_KG, PASO_FPR, Gas, calibracion_completa

RAIZ = _RP("")
SALIDA = RAIZ / "03_Resultados" / "ALAS_747_8i" / "calibracion_motor" / "calibracion_ciclo_turbofan.xlsx"

FUENTE = "Arial"
AZUL = Font(name=FUENTE, color="0000FF")
VERDE = Font(name=FUENTE, color="008000")
NEGRO = Font(name=FUENTE)
NEGRITA = Font(name=FUENTE, bold=True)
TITULO = Font(name=FUENTE, bold=True, size=13)
AMARILLO = PatternFill("solid", fgColor="FFFF00")
GRIS = PatternFill("solid", fgColor="E7E6E6")
FINO = Side(style="thin", color="BFBFBF")
BORDE = Border(top=FINO, bottom=FINO, left=FINO, right=FINO)


def _celda(ws, ref, valor, fuente=NEGRO, formato=None, relleno=None, nota=None):
    c = ws[ref]
    c.value = valor
    c.font = fuente
    if formato:
        c.number_format = formato
    if relleno:
        c.fill = relleno
    if nota:
        c.comment = Comment(nota, "Calibración")
    return c


# ── Hoja Entradas ────────────────────────────────────────────────────────────
# (etiqueta, nombre definido, valor, unidad, formato, fuente)
DATOS_MOTOR = [
    ("Motor", None, "GEnx-2B67", "", None, "Designación"),
    ("Empuje de despegue, nivel del mar ISA", "F_TO", 299.8, "kN", "0.0",
     "EASA TCDS IM.E.102, issue 12 (2026), pág. 9; GE GEnx Datasheet (2022): 66 500 lbf"),
    ("Gasto de aire en despegue", "MDOT_LB", 2297.0, "lb/s", "0.0", "GE GEnx Datasheet (2022), columna -2B67"),
    ("Derivación en despegue", "BPR_TO", 8.0, "-", "0.00", "GE GEnx Datasheet (2022)"),
    ("OPR en despegue", "OPR_TO", 44.7, "-", "0.0", "GE GEnx Datasheet (2022)"),
    ("Derivación en fin de ascenso", "BPR_CR", 7.4, "-", "0.00", "GE GEnx Datasheet (2022)"),
    ("OPR en fin de ascenso", "OPR_CR", 52.4, "-", "0.0", "GE GEnx Datasheet (2022)"),
    ("Mach de crucero", "M_CR", 0.85, "-", "0.00", "Memoria, RP-02 y cap. 8"),
    ("Altitud de crucero", "H_CR", 10668.0, "m", "0", "Memoria, cap. 8 (FL350)"),
    ("Consumo de crucero de referencia", "TSFC_REF", 0.5, "1/h", "0.000", "Memoria, cap. 8 (Raymer); solo comprobación"),
    ("EGT máxima en despegue (T49)", "EGT_MAX", 1060.0, "°C", "0", "EASA TCDS IM.E.102, pág. 14; solo comprobación"),
]

GAS = Gas()
DATOS_GAS = [
    ("Recuperación de presión de la toma", "REC", GAS.inlet_pressure_recovery),
    ("Relación de compresión del LPC", "PI_LPC", GAS.lpc_pressure_ratio_split),
    ("Rendimiento politrópico del LPC", "E_LPC", GAS.lpc_polytropic_efficiency),
    ("Rendimiento politrópico del HPC", "E_HPC", GAS.hpc_polytropic_efficiency),
    ("Rendimiento politrópico del fan", "E_FAN", GAS.fan_polytropic_efficiency),
    ("Relación de presiones de la cámara", "PI_B", GAS.combustor_pressure_ratio),
    ("Rendimiento de la combustión", "ETA_B", GAS.combustor_efficiency),
    ("Rendimiento politrópico de la HPT", "E_HPT", GAS.hpt_polytropic_efficiency),
    ("Rendimiento politrópico de la LPT", "E_LPT", GAS.lpt_polytropic_efficiency),
    ("Rendimiento mecánico de las turbinas", "ETA_M", GAS.turbine_mechanical_efficiency),
    ("Relación de presiones de la tobera del núcleo", "PI_N", GAS.core_nozzle_pressure_ratio),
    ("Relación de presiones de la tobera del fan", "PI_FN", GAS.fan_nozzle_pressure_ratio),
    ("Rendimiento de la tobera del núcleo", "ETA_N", GAS.core_nozzle_efficiency),
    ("Rendimiento de la tobera del fan", "ETA_FN", GAS.fan_nozzle_efficiency),
    ("Poder calorífico inferior (kJ/kg)", "LHV", GAS.fuel_heating_value_kj_kg),
    ("cp de la zona fría (J/(kg·K))", "CPC", GAS.cp_cold_j_kgk),
    ("γ de la zona fría", "GC", GAS.gamma_cold),
    ("cp de la zona caliente (J/(kg·K))", "CPH", GAS.cp_hot_j_kgk),
    ("γ de la zona caliente", "GH", GAS.gamma_hot),
]

CONSTANTES = [
    ("Gravedad estándar (m/s²)", "G0", 9.80665),
    ("Constante del aire (J/(kg·K))", "R_AIRE", 287.05287),
    ("Libra masa (kg)", "LB_KG", LB_KG),
    ("Paso en FPR de la derivada", "DFPR", PASO_FPR),
]


def _nombre(wb, nombre, hoja, ref):
    wb.defined_names[nombre] = DefinedName(nombre, attr_text=f"'{hoja}'!${ref[0]}${ref[1:]}")


def hoja_entradas(wb):
    ws = wb.active
    ws.title = "Entradas"
    _celda(ws, "A1", "Entradas de la calibración", TITULO)
    _celda(ws, "A2", "Celdas en azul: datos que se cambian para otro motor. Valores de ejemplo: GEnx-2B67.", NEGRO)
    for col, txt in zip("ABCD", ("Magnitud", "Valor", "Unidad", "Fuente")):
        _celda(ws, f"{col}4", txt, NEGRITA, relleno=GRIS)
    fila = 5
    for etiqueta, nombre, valor, unidad, fmt, fuente in DATOS_MOTOR:
        _celda(ws, f"A{fila}", etiqueta)
        _celda(ws, f"B{fila}", valor, AZUL, fmt)
        _celda(ws, f"C{fila}", unidad)
        _celda(ws, f"D{fila}", fuente)
        if nombre:
            _nombre(wb, nombre, "Entradas", f"B{fila}")
        fila += 1
    _celda(ws, f"A{fila}", "Gasto de aire en despegue")
    _celda(ws, f"B{fila}", "=MDOT_LB*LB_KG", NEGRO, "0.0")
    _celda(ws, f"C{fila}", "kg/s")
    _celda(ws, f"D{fila}", "Conversión")
    _nombre(wb, "MDOT_TO", "Entradas", f"B{fila}")
    fila += 1
    _celda(ws, f"A{fila}", "Empuje específico estático objetivo")
    _celda(ws, f"B{fila}", "=F_TO*1000/MDOT_TO", NEGRO, "0.00")
    _celda(ws, f"C{fila}", "m/s")
    _celda(ws, f"D{fila}", "F_TO / gasto")
    _nombre(wb, "FS_OBJ", "Entradas", f"B{fila}")

    fila += 2
    _celda(ws, f"A{fila}", "Rendimientos y propiedades del gas (pestaña Propulsion de ALAS)", NEGRITA)
    fila += 1
    _celda(ws, f"A{fila}", "Valores por defecto de ALAS v1.5.0, que coinciden con las constantes fijas de su motor "
                         "de misión. Sin dato del fabricante: no se calibran.", NEGRO)
    fila += 1
    for etiqueta, nombre, valor in DATOS_GAS:
        _celda(ws, f"A{fila}", etiqueta)
        _celda(ws, f"B{fila}", valor, AZUL, "0.000" if valor < 10 else "0.0")
        _celda(ws, f"D{fila}", "ALAS v1.5.0, valor por defecto (alas-config/src/propulsion.rs)")
        _nombre(wb, nombre, "Entradas", f"B{fila}")
        fila += 1
    fila += 1
    _celda(ws, f"A{fila}", "Constantes", NEGRITA)
    fila += 1
    for etiqueta, nombre, valor in CONSTANTES:
        _celda(ws, f"A{fila}", etiqueta)
        _celda(ws, f"B{fila}", valor, NEGRO, "0.000000" if valor < 1 else "0.00000")
        _nombre(wb, nombre, "Entradas", f"B{fila}")
        fila += 1
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 8
    ws.column_dimensions["D"].width = 80


# ── Hoja Calibración (variables y residuos) ─────────────────────────────────
def hoja_calibracion(wb, fpr, tit):
    ws = wb.create_sheet("Calibración")
    _celda(ws, "A1", "Calibración de FPR y TIT", TITULO)
    _celda(ws, "A2", "Variables de Solver (amarillo). Para otro motor: Datos > Solver > Resolver; "
                     "el modelo ya está guardado en la hoja.", NEGRO)
    filas = [
        ("FPR (relación de compresión del fan)", fpr, "0.0000", "FPR", True),
        ("TIT (temperatura de entrada a turbina, K)", tit, "0.0", "TIT", True),
    ]
    for i, (et, val, fmt, nombre, var) in enumerate(filas, start=4):
        _celda(ws, f"A{i}", et)
        _celda(ws, f"B{i}", val, AZUL, fmt, AMARILLO,
               "Variable de Solver. Valor inicial: resultado de 07_Comprobaciones/codigo/motor/ciclo_turbofan.py.")
        _nombre(wb, nombre, "Calibración", f"B{i}")

    _celda(ws, "A7", "Condiciones", NEGRITA)
    _celda(ws, "A8", "R1: empuje específico estático / objetivo − 1")
    _celda(ws, "B8", "=Ciclo!C40/FS_OBJ-1", VERDE, "0.00E+00")
    _celda(ws, "A9", "R2: (FPR/Fs)·dFs/dFPR en despegue (FPR de empuje específico máximo)")
    _celda(ws, "B9", "=(Ciclo!D40-Ciclo!E40)/(2*DFPR)*FPR/Ciclo!C40", VERDE, "0.00E+00")
    _celda(ws, "A10", "Objetivo de Solver: 10⁶·(R1² + R2²), a minimizar")
    _celda(ws, "B10", "=1E6*(B8^2+B9^2)", NEGRO, "0.00E+00")
    _nombre(wb, "OBJ_SOLVER", "Calibración", "B10")

    _celda(ws, "A12", "Valores para ALAS (bloque geometry.engine.turbofan)", NEGRITA)
    salida = [
        ("fan_pressure_ratio", "=ROUND(FPR,3)", "0.000", "Calibrado"),
        ("turbine_inlet_temp_k", "=ROUND(TIT,1)", "0.0", "Calibrado"),
        ("bypass_ratio", "=BPR_CR", "0.00", "Derivación de ciclo (fin de ascenso)"),
        ("takeoff_bypass_ratio", "=BPR_TO", "0.00", "Derivación en despegue"),
        ("overall_pressure_ratio", "=OPR_TO", "0.0", "OPR en despegue"),
    ]
    for i, (clave, f, fmt, nota) in enumerate(salida, start=13):
        _celda(ws, f"A{i}", clave)
        _celda(ws, f"B{i}", f, VERDE, fmt)
        _celda(ws, f"C{i}", nota)

    _celda(ws, "A19", "Comprobaciones", NEGRITA)
    comprob = [
        ("Gasto en despegue con el ciclo calibrado (kg/s)", "=F_TO*1000/Ciclo!C40", "0.0",
         "Debe coincidir con el dato"),
        ("Gasto de anclaje que calcula ALAS (kg/s)", "=F_TO*1000/Ciclo!G40", "0.0",
         "ALAS ancla con bypass_ratio y la OPR de despegue"),
        ("V19/V9 en despegue", "=Ciclo!C43", "0.000", "Reparto de velocidades de chorro"),
        ("T45 en despegue (°C)", "=Ciclo!C24-273.15", "0.0", "Entrada de la LPT"),
        ("EGT máxima certificada (°C)", "=EGT_MAX", "0", "T49 está aguas abajo de T45"),
        ("T45 por debajo de la EGT máxima", '=IF(Ciclo!C24-273.15<EGT_MAX,"Sí","No")', None, ""),
        ("Consumo de crucero con datos de fin de ascenso (1/h)", "=Ciclo!F41", "0.000", "Comparar con la referencia"),
        ("Consumo de crucero de la vista previa de ALAS (1/h)", "=Ciclo!H41", "0.000", "BPR de ciclo y OPR de despegue"),
        ("Consumo de referencia (1/h)", "=TSFC_REF", "0.000", "Memoria"),
        ("Toberas del núcleo con expansión en todos los casos", '=IF(MIN(Ciclo!C44:H44)>0,"Sí","No")', None,
         "Si es No, el punto no tiene sentido físico"),
    ]
    for i, (et, f, fmt, nota) in enumerate(comprob, start=20):
        _celda(ws, f"A{i}", et)
        _celda(ws, f"B{i}", f, VERDE if "Ciclo!" in f else NEGRO, fmt)
        _celda(ws, f"C{i}", nota)
    ws.column_dimensions["A"].width = 62
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 48

    # Modelo de Solver guardado en la hoja (nombres locales que Excel lee al abrir Solver).
    local = {
        "solver_opt": "'Calibración'!$B$10",
        "solver_typ": "2",
        "solver_val": "0",
        "solver_adj": "'Calibración'!$B$4:$B$5",
        "solver_num": "0",
        "solver_eng": "1",
        "solver_neg": "1",
        "solver_cvg": "1E-10",
        "solver_pre": "1E-10",
        "solver_itr": "1000",
        "solver_ver": "3",
    }
    for nombre, valor in local.items():
        ws.defined_names[nombre] = DefinedName(nombre, attr_text=valor)


# ── Hoja Ciclo ───────────────────────────────────────────────────────────────
CASOS = [
    # columna, título, Mach, altitud, BPR, OPR, FPR
    ("C", "Despegue (calibración)", "0", "0", "BPR_TO", "OPR_TO", "FPR"),
    ("D", "Despegue, FPR + paso", "0", "0", "BPR_TO", "OPR_TO", "FPR+DFPR"),
    ("E", "Despegue, FPR − paso", "0", "0", "BPR_TO", "OPR_TO", "FPR-DFPR"),
    ("F", "Crucero, datos de fin de ascenso", "M_CR", "H_CR", "BPR_CR", "OPR_CR", "FPR"),
    ("G", "Anclaje estático de ALAS", "0", "0", "BPR_CR", "OPR_TO", "FPR"),
    ("H", "Vista previa de ALAS (crucero)", "M_CR", "H_CR", "BPR_CR", "OPR_TO", "FPR"),
]

# (fila, etiqueta, fórmula con {c} = columna propia)
FILAS = [
    (5, "Mach de vuelo, M0", None),
    (6, "Altitud (m)", None),
    (7, "Derivación, BPR", None),
    (8, "OPR", None),
    (9, "FPR", None),
    (10, "TIT, Tt4 (K)", "=TIT"),
    (11, "Temperatura ambiente, T0 (K)", "=IF({c}6<=11000,288.15-0.0065*{c}6,216.65)"),
    (12, "Presión ambiente, p0 (Pa)",
     "=IF({c}6<=11000,101325*({c}11/288.15)^(G0/(R_AIRE*0.0065)),"
     "101325*(216.65/288.15)^(G0/(R_AIRE*0.0065))*EXP(-G0*({c}6-11000)/(R_AIRE*216.65)))"),
    (13, "Velocidad de vuelo, V0 (m/s)", "={c}5*SQRT(GC*R_AIRE*{c}11)"),
    (14, "Tt2 (K)", "={c}11*(1+0.5*(GC-1)*{c}5^2)"),
    (15, "Pt2 (Pa)", "={c}12*({c}14/{c}11)^(GC/(GC-1))*REC"),
    (16, "Tt13, salida del fan (K)", "={c}14*{c}9^((GC-1)/GC/E_FAN)"),
    (17, "Pt13, entrada de la tobera del fan (Pa)", "={c}15*{c}9*PI_FN"),
    (18, "Tt25, salida del LPC (K)", "={c}14*PI_LPC^((GC-1)/GC/E_LPC)"),
    (19, "Relación de compresión del HPC", "=MAX({c}8/PI_LPC,1)"),
    (20, "Tt3, salida del HPC (K)", "={c}18*{c}19^((GC-1)/GC/E_HPC)"),
    (21, "Pt3 (Pa)", "={c}15*PI_LPC*{c}19"),
    (22, "Dosado, f", "=(CPH*{c}10-CPC*{c}20)/(ETA_B*LHV*1000-CPH*{c}10)"),
    (23, "Pt4 (Pa)", "={c}21*PI_B"),
    (24, "Tt45, salida de la HPT (K)", "={c}10-CPC*({c}20-{c}18)/((1+{c}22)*CPH*ETA_M)"),
    (25, "Pt45 (Pa)", "={c}23*({c}24/{c}10)^(GH/((GH-1)*E_HPT))"),
    (26, "Tt5, salida de la LPT (K)",
     "={c}24-(CPC*({c}18-{c}14)+{c}7*CPC*({c}16-{c}14))/((1+{c}22)*CPH*ETA_M)"),
    (27, "Pt5 (Pa)", "={c}25*({c}26/{c}24)^(GH/((GH-1)*E_LPT))"),
    (28, "Pt6, entrada de la tobera del núcleo (Pa)", "={c}27*PI_N"),
    (29, "Tobera del núcleo: presión crítica (Pa)", "={c}28*(2/(GH+1))^(GH/(GH-1))"),
    (30, "Tobera del núcleo: p9 (Pa)", "=MAX({c}29,{c}12)"),
    (31, "Tobera del núcleo: T9 (K)", "={c}26-ETA_N*({c}26-{c}26*({c}30/{c}28)^((GH-1)/GH))"),
    (32, "Tobera del núcleo: V9 (m/s)",
     "=IF({c}29>={c}12,SQRT(GH*CPH*(GH-1)/GH*{c}31),SQRT(MAX(2*CPH*({c}26-{c}31),0)))"),
    (33, "V9 equivalente (m/s)",
     "={c}32+({c}30-{c}12)/MAX({c}30/MAX(CPH*(GH-1)/GH*{c}31,1E-9)*{c}32,1E-9)"),
    (34, "Tobera del fan: presión crítica (Pa)", "={c}17*(2/(GC+1))^(GC/(GC-1))"),
    (35, "Tobera del fan: p19 (Pa)", "=MAX({c}34,{c}12)"),
    (36, "Tobera del fan: T19 (K)", "={c}16-ETA_FN*({c}16-{c}16*({c}35/{c}17)^((GC-1)/GC))"),
    (37, "Tobera del fan: V19 (m/s)",
     "=IF({c}34>={c}12,SQRT(GC*CPC*(GC-1)/GC*{c}36),SQRT(MAX(2*CPC*({c}16-{c}36),0)))"),
    (38, "V19 equivalente (m/s)",
     "={c}37+({c}35-{c}12)/MAX({c}35/MAX(CPC*(GC-1)/GC*{c}36,1E-9)*{c}37,1E-9)"),
    (39, "Empuje por unidad de gasto del núcleo (m/s)", "=(1+{c}22)*({c}33-{c}13)+{c}7*({c}38-{c}13)"),
    (40, "Empuje específico por gasto total, Fs (m/s)", "={c}39/(1+{c}7)"),
    (41, "Consumo específico, TSFC (1/h)", "={c}22/{c}39*G0*3600"),
    (42, "Consumo específico (mg/(N·s))", "={c}22/{c}39*1E6"),
    (43, "V19/V9", "={c}37/{c}32"),
    (44, "Margen de expansión del núcleo, Pt6/p0 − 1", "={c}28/{c}12-1"),
]


def hoja_ciclo(wb):
    ws = wb.create_sheet("Ciclo")
    _celda(ws, "A1", "Ciclo de flujos separados de ALAS (alas-prop/src/cycle.rs), por casos", TITULO)
    _celda(ws, "A2", "Temperaturas y presiones de remanso salvo en las toberas. Atmósfera ISA (ICAO Doc 7488).", NEGRO)
    _celda(ws, "A4", "Magnitud", NEGRITA, relleno=GRIS)
    for col, titulo, *_ in CASOS:
        c = _celda(ws, f"{col}4", titulo, NEGRITA, relleno=GRIS)
        c.alignment = Alignment(wrap_text=True, horizontal="center")
    for fila, etiqueta, formula in FILAS:
        _celda(ws, f"A{fila}", etiqueta)
        for col, _t, mach, alt, bpr, opr, fpr in CASOS:
            entrada = {5: mach, 6: alt, 7: bpr, 8: opr, 9: fpr}
            f = f"={entrada[fila]}" if fila in entrada else formula.format(c=col)
            fmt = "0.0000" if fila in (9, 22, 43, 44) else ("0.000" if fila in (5, 41) else "0.0")
            _celda(ws, f"{col}{fila}", f, VERDE if fila in entrada or fila == 10 else NEGRO, fmt)
            ws[f"{col}{fila}"].border = BORDE
    ws.column_dimensions["A"].width = 46
    for col, *_ in CASOS:
        ws.column_dimensions[col].width = 17
    ws.row_dimensions[4].height = 45
    ws.freeze_panes = "C5"


def hoja_instrucciones(wb, cal):
    ws = wb.create_sheet("Instrucciones")
    texto = [
        ("Calibración del ciclo turbofán de ALAS", TITULO),
        ("", NEGRO),
        ("Qué hace", NEGRITA),
        ("Ajusta FPR y TIT para que el ciclo de ALAS reproduzca el empuje y el gasto de aire publicados en "
         "despegue, con el FPR que da el empuje específico máximo (consumo mínimo) para esa TIT.", NEGRO),
        ("Los rendimientos de la pestaña Propulsion no se calibran: el fabricante no los publica y "
         "los datos disponibles no bastan para identificarlos. Se usan los de ALAS.", NEGRO),
        ("", NEGRO),
        ("Uso con otro motor", NEGRITA),
        ("1. Cambiar las celdas azules de la hoja Entradas (empuje, gasto, derivación y OPR).", NEGRO),
        ("2. Datos > Solver > Resolver. El modelo está guardado: minimizar Calibración!B10 cambiando B4:B5, "
         "método GRG Nonlinear.", NEGRO),
        ("3. Comprobar en Calibración que R1 y R2 son menores que 10⁻⁶ y que las comprobaciones dan Sí.", NEGRO),
        ("4. Copiar a ALAS los valores del bloque 'Valores para ALAS'.", NEGRO),
        ("Si Solver no converge, partir de FPR = 1.6 y TIT = 1600 K. Si la tobera del núcleo no expande, "
         "bajar FPR.", NEGRO),
        ("", NEGRO),
        ("Alcance en ALAS v1.5.0", NEGRITA),
        ("Pruebas del 2026-11-11 con el caso del 747-8I:", NEGRO),
        ("- Pestaña Propulsion (propulsion_cycle): solo cambia la vista previa y las gráficas del ciclo. Con "
         "todos sus rendimientos rebajados 0.08, design_database.json sale idéntico.", NEGRO),
        ("- FPR y TIT del bloque del motor: entran en el motor de misión, que está anclado al consumo y al empuje "
         "de crucero de la memoria. Pasar de 1.5 y 1650 K a los valores calibrados deja el empuje igual y baja "
         "el consumo de crucero un 0.04 %. Valores fuera de la zona válida (FPR 1.8 y TIT 1450 K) rompen el motor "
         "de misión.", NEGRO),
        ("- Las gráficas de Results de ALAS v1.5.0 usan en crucero una TIT de unas 0.886 veces la configurada; la vista "
         "previa T-s de la pestaña Propulsion usa la completa y coincide con la columna H. ALAS emplea además una "
         "atmósfera ajustada por B-spline (unos 2 K más que la ISA a FL350).", NEGRO),
        ("- La vista previa ancla el gasto con bypass_ratio (fin de ascenso) y la OPR de despegue, por eso su gasto "
         "difiere del publicado (columna G).", NEGRO),
        ("", NEGRO),
        ("Resultado con el GEnx-2B67", NEGRITA),
        (f"FPR = {cal.fpr:.4f}; TIT = {cal.tit_k:.1f} K; gasto de anclaje de ALAS = {cal.anclaje_alas_kg_s:.1f} kg/s; "
         f"consumo de crucero del ciclo = {cal.crucero.tsfc_h:.3f} h⁻¹ frente a 0.5 h⁻¹ de la memoria.", NEGRO),
        ("", NEGRO),
        ("Código", NEGRITA),
        ("07_Comprobaciones/codigo/motor/ciclo_turbofan.py (ciclo y calibración) y excel_calibracion.py (este libro). "
         "Pruebas en 00_Comun/codigo/tests/test_ciclo_turbofan.py.", NEGRO),
    ]
    for i, (t, f) in enumerate(texto, start=1):
        c = _celda(ws, f"A{i}", t, f)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 120


def generar(salida: Path = SALIDA) -> Path:
    cal = calibracion_completa(GENX_2B67)
    wb = Workbook()
    hoja_entradas(wb)
    hoja_calibracion(wb, round(cal.fpr, 6), round(cal.tit_k, 3))
    hoja_ciclo(wb)
    hoja_instrucciones(wb, cal)
    wb.move_sheet("Instrucciones", offset=-3)
    wb.active = 0
    salida.parent.mkdir(parents=True, exist_ok=True)
    wb.save(salida)
    return salida


if __name__ == "__main__":
    print(generar(Path(sys.argv[1]) if len(sys.argv) > 1 else SALIDA))
