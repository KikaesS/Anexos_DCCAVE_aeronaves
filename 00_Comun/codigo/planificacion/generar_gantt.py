"""Generación del diagrama de Gantt del trabajo DCCAVE con el estilo de la memoria.

Uso:
    python 00_Comun/codigo/planificacion/generar_gantt.py [ruta_salida.xlsx]

Por defecto se escribe Planificacion_Gantt.xlsx en la raíz del proyecto.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

PROJECT_ROOT = _RP("")
DEFAULT_OUT = PROJECT_ROOT / "04_Editables" / "Planificacion_Gantt.xlsx"

# Paleta de la plantilla de la memoria (template_informe.typ)
GREEN = "5FBE1C"
GREEN_DARK = "3D7D12"
GREEN_LIGHT = "CDE9B5"
GREEN_TINT = "EEF7E6"
CHARCOAL = "3A3A3A"
GREY_TXT = "555555"
GREY_LINE = "D9D9D9"
WEEKEND = "F2F2F2"
TODAY = "FCE4D6"
INPUT_BLUE = "1F4E79"
FONT = "Times New Roman"

START = dt.date(2026, 10, 6)
END = dt.date(2026, 12, 4)
N_DAYS = (END - START).days + 1

FIRST_DAY_COL = 10  # columna J
ROW_MONTH, ROW_WEEK, ROW_DAY, ROW_HEAD = 6, 7, 8, 9
FIRST_TASK_ROW = 10


@dataclass(frozen=True)
class Item:
    code: str
    name: str
    kind: str  # "Fase", "Tarea", "Ampliación" o "Hito"
    start: dt.date | None = None
    end: dt.date | None = None


def d(day: int, month: int) -> dt.date:
    return dt.date(2026, month, day)


PLAN: list[Item] = [
    Item("1", "Definición de la misión", "Fase"),
    Item("1.1", "Misión, ConOps y requisitos de diseño", "Tarea", d(6, 10), d(12, 10)),
    Item("1.2", "Aeronaves de referencia y base estadística", "Tarea", d(6, 10), d(12, 10)),
    Item("2", "Dimensionado", "Fase"),
    Item("2.1", "First Order Sizing con penalizaciones de misión", "Tarea", d(13, 10), d(15, 10)),
    Item("2.2", "Matching chart y punto de diseño", "Tarea", d(16, 10), d(17, 10)),
    Item("2.3", "Initial Sizing Method y selección del motor", "Tarea", d(18, 10), d(19, 10)),
    Item("3", "Configuración", "Fase"),
    Item("3.1", "Fuselaje, cabina y bodega", "Tarea", d(20, 10), d(26, 10)),
    Item("3.2", "Ala y dispositivos hipersustentadores", "Tarea", d(27, 10), d(2, 11)),
    Item("3.3", "Empenaje y superficies de control", "Tarea", d(3, 11), d(6, 11)),
    Item("3.4", "Tren de aterrizaje", "Tarea", d(7, 11), d(9, 11)),
    Item("H1", "Mínimo de la rúbrica completado", "Hito", d(9, 11), d(9, 11)),
    Item("4", "Cierre del diseño", "Fase"),
    Item("4.1", "Masas por componentes y centrado", "Tarea", d(10, 11), d(13, 11)),
    Item("4.2", "Estabilidad estática", "Tarea", d(14, 11), d(16, 11)),
    Item("4.3", "Actuaciones por modo de operación", "Tarea", d(17, 11), d(23, 11)),
    Item("5", "Ampliaciones (si da tiempo)", "Fase"),
    Item("5.1", "Diagrama V-n y cajón del ala", "Ampliación", d(24, 11), d(30, 11)),
    Item("5.2", "VLM y estabilidad dinámica", "Ampliación", d(24, 11), d(30, 11)),
    Item("5.3", "CFD RANS en crucero", "Ampliación", d(24, 11), d(30, 11)),
    Item("5.4", "Subsistemas (eléctrico, térmico, combustible)", "Ampliación", d(24, 11), d(30, 11)),
    Item("5.5", "Aeroelasticidad", "Ampliación", d(24, 11), d(30, 11)),
    Item("6", "Documentación y entrega", "Fase"),
    Item("6.1", "Excel de verificación", "Tarea", d(24, 11), d(30, 11)),
    Item("6.2", "Redacción de la memoria y figuras", "Tarea", d(24, 11), d(30, 11)),
    Item("6.3", "Revisión final", "Tarea", d(1, 12), d(4, 12)),
    Item("H2", "Entrega del trabajo", "Hito", d(4, 12), d(4, 12)),
]

MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def font(size: float = 10, bold: bool = False, color: str = "000000",
         italic: bool = False) -> Font:
    return Font(name=FONT, size=size, bold=bold, color=color, italic=italic)


def fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", start_color=hex_color, end_color=hex_color)


thin_grey = Side(style="thin", color=GREY_LINE)
week_sep = Side(style="thin", color="A6A6A6")
green_rule = Side(style="medium", color=GREEN)


def build(out: Path = DEFAULT_OUT) -> Path:
    """Construye el libro de Excel y devuelve la ruta escrita."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Gantt"
    ws.sheet_view.showGridLines = False
    wb.calculation.fullCalcOnLoad = True

    last_day_col = FIRST_DAY_COL + N_DAYS - 1
    last_col_letter = get_column_letter(last_day_col)
    first_day_letter = get_column_letter(FIRST_DAY_COL)

    # Anchos de columna
    widths = {"A": 5, "B": 44, "C": 13, "D": 10, "E": 10, "F": 6, "G": 8, "H": 11, "I": 1.5}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    for c in range(FIRST_DAY_COL, last_day_col + 1):
        ws.column_dimensions[get_column_letter(c)].width = 2.7

    # Cabecera del documento
    ws["A1"] = "PLANIFICACIÓN DEL TRABAJO"
    ws["A1"].font = font(18, bold=True)
    ws["A2"] = ("Diseño, cálculo y certificación de aeronaves y vehículos espaciales  |  "
                "MUIA  |  Aeronave híbrida Air Force One – Doomsday")
    ws["A2"].font = font(10, italic=True, color=GREY_TXT)
    for c in range(1, last_day_col + 1):
        ws.cell(row=3, column=c).border = Border(bottom=green_rule)
    ws.row_dimensions[3].height = 6

    ws["B4"] = "Inicio de la planificación"
    ws["B5"] = "Fecha de hoy"
    for ref in ("B4", "B5"):
        ws[ref].font = font(10, color=GREY_TXT)
        ws[ref].alignment = Alignment(horizontal="right")
    ws["D4"] = START
    ws["D4"].font = font(10, bold=True, color=INPUT_BLUE)
    ws["D5"] = "=TODAY()"
    ws["D5"].font = font(10)
    for ref in ("D4", "D5"):
        ws[ref].number_format = "dd/mm/yyyy"
        ws[ref].alignment = Alignment(horizontal="center")
    ws.merge_cells("D4:E4")
    ws.merge_cells("D5:E5")

    # Escala temporal: fechas encadenadas desde el inicio (D4)
    for i in range(N_DAYS):
        col = FIRST_DAY_COL + i
        letter = get_column_letter(col)
        prev = get_column_letter(col - 1)
        c = ws.cell(row=ROW_DAY, column=col)
        c.value = "=$D$4" if i == 0 else f"={prev}{ROW_DAY}+1"
        c.number_format = "d"
        c.font = font(8)
        c.alignment = Alignment(horizontal="center")
        w = ws.cell(row=ROW_HEAD, column=col)
        w.value = f'=CHOOSE(WEEKDAY({letter}{ROW_DAY},2),"L","M","X","J","V","S","D")'
        w.font = font(8, color=GREY_TXT)
        w.alignment = Alignment(horizontal="center")
        w.border = Border(bottom=Side(style="thin", color="000000"))

    # Fila de meses (agrupación calculada para el inicio previsto)
    i = 0
    while i < N_DAYS:
        day = START + dt.timedelta(days=i)
        j = i
        while j + 1 < N_DAYS and (START + dt.timedelta(days=j + 1)).month == day.month:
            j += 1
        c0, c1 = FIRST_DAY_COL + i, FIRST_DAY_COL + j
        cell = ws.cell(row=ROW_MONTH, column=c0)
        name = MONTHS_ES[day.month - 1].upper()
        cell.value = (name if j - i >= 8 else name[:3] + ".") + f" {day.year}"
        cell.font = font(9, bold=True)
        cell.alignment = Alignment(horizontal="center")
        cell.fill = fill(GREEN_TINT)
        for c in range(c0, c1 + 1):
            ws.cell(row=ROW_MONTH, column=c).fill = fill(GREEN_TINT)
            ws.cell(row=ROW_MONTH, column=c).border = Border(
                left=week_sep if c == c0 else None, right=week_sep if c == c1 else None)
        if c1 > c0:
            ws.merge_cells(start_row=ROW_MONTH, start_column=c0, end_row=ROW_MONTH, end_column=c1)
        i = j + 1

    # Fila de semanas (bloques de 7 días desde el inicio)
    week_starts: list[int] = []
    for k, i0 in enumerate(range(0, N_DAYS, 7)):
        i1 = min(i0 + 6, N_DAYS - 1)
        c0, c1 = FIRST_DAY_COL + i0, FIRST_DAY_COL + i1
        week_starts.append(c0)
        cell = ws.cell(row=ROW_WEEK, column=c0)
        cell.value = f"S{k + 1}"
        cell.font = font(8, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center")
        for c in range(c0, c1 + 1):
            ws.cell(row=ROW_WEEK, column=c).fill = fill(GREEN)
            ws.cell(row=ROW_WEEK, column=c).border = Border(left=Side(style="thin", color="FFFFFF") if c == c0 else None)
        if c1 > c0:
            ws.merge_cells(start_row=ROW_WEEK, start_column=c0, end_row=ROW_WEEK, end_column=c1)

    # Cabecera de la tabla de tareas
    headers = ["Id", "Tarea", "Responsable", "Inicio", "Fin", "Días", "Avance", "Tipo"]
    for col, text in enumerate(headers, start=1):
        c = ws.cell(row=ROW_HEAD, column=col, value=text)
        c.font = font(10, bold=True)
        c.alignment = Alignment(horizontal="left" if col == 2 else "center", vertical="center")
        c.border = Border(bottom=Side(style="thin", color="000000"))
    ws.row_dimensions[ROW_HEAD].height = 18

    # Filas de tareas
    rows_of_phase: dict[int, list[int]] = {}
    current_phase = 0
    for k, item in enumerate(PLAN):
        r = FIRST_TASK_ROW + k
        if item.kind == "Fase":
            current_phase = r
            rows_of_phase[r] = []
        else:
            rows_of_phase[current_phase].append(r)

    last_row = FIRST_TASK_ROW + len(PLAN) - 1
    for k, item in enumerate(PLAN):
        r = FIRST_TASK_ROW + k
        ws.row_dimensions[r].height = 16
        is_phase = item.kind == "Fase"
        ws.cell(row=r, column=1, value=item.code)
        ws.cell(row=r, column=2, value=item.name)
        ws.cell(row=r, column=8, value=item.kind)

        if is_phase:
            children = rows_of_phase[r]
            r0, r1 = children[0], children[-1]
            ws.cell(row=r, column=4, value=f"=MIN(D{r0}:D{r1})")
            ws.cell(row=r, column=5, value=f"=MAX(E{r0}:E{r1})")
            ws.cell(row=r, column=6, value=f"=E{r}-D{r}+1")
            ws.cell(row=r, column=7,
                    value=f'=IFERROR(SUMPRODUCT(F{r0}:F{r1},G{r0}:G{r1})/SUM(F{r0}:F{r1}),0)')
        else:
            ws.cell(row=r, column=4, value=item.start)
            ws.cell(row=r, column=5, value=item.end)
            ws.cell(row=r, column=6, value=f'=IF(H{r}="Hito",0,E{r}-D{r}+1)')
            if item.kind != "Hito":
                ws.cell(row=r, column=7, value=0)

        for col in range(1, 9):
            c = ws.cell(row=r, column=col)
            c.font = font(10, bold=is_phase, italic=item.kind == "Hito",
                          color=INPUT_BLUE if (not is_phase and col in (3, 4, 5, 7)) else "000000")
            c.alignment = Alignment(
                horizontal="left" if col == 2 else "center", vertical="center",
                indent=0 if (col != 2 or is_phase) else 1)
            c.border = Border(bottom=thin_grey)
            if is_phase:
                c.fill = fill(GREEN_TINT)
        ws.cell(row=r, column=4).number_format = "dd/mm/yy"
        ws.cell(row=r, column=5).number_format = "dd/mm/yy"
        ws.cell(row=r, column=6).number_format = '0;-0;"–"'
        ws.cell(row=r, column=7).number_format = "0%"
        ws.cell(row=r, column=8).font = font(9, color=GREY_TXT, italic=True)

        # Celdas de la escala: marcador de hito y separadores de semana
        for col in range(FIRST_DAY_COL, last_day_col + 1):
            c = ws.cell(row=r, column=col)
            letter = get_column_letter(col)
            if item.kind == "Hito":
                c.value = f'=IF({letter}${ROW_DAY}=$E{r},"◆","")'
                c.font = Font(name="Segoe UI Symbol", size=10, color=GREEN_DARK)
                c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = Border(bottom=thin_grey, left=week_sep if col in week_starts else None)

    # Desplegable del tipo de fila
    dv = DataValidation(type="list", formula1='"Fase,Tarea,Ampliación,Hito"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add(f"H{FIRST_TASK_ROW}:H{last_row}")
    pct = DataValidation(type="decimal", operator="between", formula1="0", formula2="1")
    ws.add_data_validation(pct)
    pct.add(f"G{FIRST_TASK_ROW}:G{last_row}")

    # Formato condicional del diagrama (prioridad en orden de inserción)
    grid = f"{first_day_letter}{FIRST_TASK_ROW}:{last_col_letter}{last_row}"
    a = f"{first_day_letter}${ROW_DAY}"
    r0 = FIRST_TASK_ROW
    rules = [
        (f'AND($H{r0}="Fase",{a}>=$D{r0},{a}<=$E{r0})', CHARCOAL),
        (f'AND(OR($H{r0}="Tarea",$H{r0}="Ampliación"),{a}>=$D{r0},'
         f'{a}<$D{r0}+ROUND($F{r0}*$G{r0},0))', GREEN_DARK),
        (f'AND($H{r0}="Tarea",{a}>=$D{r0},{a}<=$E{r0})', GREEN),
        (f'AND($H{r0}="Ampliación",{a}>=$D{r0},{a}<=$E{r0})', GREEN_LIGHT),
        (f"{a}=TODAY()", TODAY),
        (f"WEEKDAY({a},2)>5", WEEKEND),
    ]
    for formula, color in rules:
        ws.conditional_formatting.add(grid, FormulaRule(formula=[formula], fill=fill(color)))
    head = f"{first_day_letter}{ROW_DAY}:{last_col_letter}{ROW_HEAD}"
    ws.conditional_formatting.add(head, FormulaRule(formula=[f"{a}=TODAY()"], fill=fill(TODAY)))
    ws.conditional_formatting.add(head, FormulaRule(formula=[f"WEEKDAY({a},2)>5"], fill=fill(WEEKEND)))

    # Leyenda
    lr = last_row + 2
    ws.cell(row=lr, column=2, value="LEYENDA").font = font(10, bold=True)
    for c in range(1, 9):
        ws.cell(row=lr, column=c).border = Border(bottom=green_rule)
    legend = [
        (GREEN, "", "Tarea planificada"),
        (GREEN_DARK, "", "Parte completada (según la columna Avance)"),
        (GREEN_LIGHT, "", "Ampliación, solo si da tiempo"),
        (CHARCOAL, "", "Duración total de la fase"),
        (None, "◆", "Hito"),
        (TODAY, "", "Día de hoy"),
        (WEEKEND, "", "Fin de semana"),
    ]
    for k, (color, symbol, text) in enumerate(legend):
        r = lr + 1 + k
        sample = ws.cell(row=r, column=1, value=symbol or None)
        if color:
            sample.fill = fill(color)
        if symbol:
            sample.font = Font(name="Segoe UI Symbol", size=10, color=GREEN_DARK)
        sample.alignment = Alignment(horizontal="center")
        sample.border = Border(left=thin_grey, right=thin_grey, top=thin_grey, bottom=thin_grey)
        ws.cell(row=r, column=2, value=text).font = font(10)

    nr = lr + 1 + len(legend) + 1
    notes = [
        "Celdas editables (texto azul): Responsable, Inicio, Fin y Avance de cada tarea, "
        "y la fecha de inicio de la planificación (D4).",
        "Las fechas y el avance de cada fase se calculan a partir de sus tareas; "
        "el avance de la fase está ponderado por la duración.",
        "Avance: fracción entre 0 % y 100 %. Las barras se redibujan al modificar fechas o avance.",
        "Las cabeceras de mes y semana están agrupadas para el inicio previsto (06/10/2026).",
    ]
    for k, text in enumerate(notes):
        c = ws.cell(row=nr + k, column=2, value=text)
        c.font = font(9, italic=True, color=GREY_TXT)

    # Vista e impresión
    ws.freeze_panes = ws.cell(row=FIRST_TASK_ROW, column=FIRST_DAY_COL)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{ROW_MONTH}:{ROW_HEAD}"
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.oddFooter.center.text = "Planificación del trabajo – Página &P de &N"
    ws.oddFooter.center.font = FONT

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("salida", nargs="?", type=Path, default=DEFAULT_OUT,
                        help="ruta del fichero .xlsx de salida")
    args = parser.parse_args()
    print(f"Diagrama generado: {build(args.salida)}")


if __name__ == "__main__":
    main()
