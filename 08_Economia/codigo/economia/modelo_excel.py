"""Genera el modelo económico dinámico del avión presidencial (capítulo 18).

El libro trabaja en dólares constantes de 2026 y se recalcula al cambiar las
celdas de entrada (texto azul sobre fondo verde claro) o los selectores de
escenario, régimen de tasas y seguro. Todas las cifras derivadas son fórmulas.

Uso:
    python 08_Economia/codigo/economia/modelo_excel.py [ruta_salida.xlsx]
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.text import RichText, Text
from openpyxl.chart.title import Title
from openpyxl.drawing.text import CharacterProperties, Font as FuenteDibujo, Paragraph, ParagraphProperties, RegularTextRun
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import datos  # type: ignore
else:
    from . import datos

RAIZ = _RP("")
SALIDA = RAIZ / "08_Economia/modelo" / "Modelo_Economico_MadeInHeaven.xlsx"

# Identidad visual de la memoria (template_informe.typ)
VERDE = "5FBE1C"
VERDE_OSCURO = "3D7D12"
VERDE_CABECERA = "D9F2D0"
VERDE_TINTE = "EEF7E6"
GRIS_NOTA = "F2F2F2"
GRIS_TEXTO = "555555"
GRIS_LINEA = "BFBFBF"
AZUL_ENTRADA = "0000FF"
FUENTE = "Times New Roman"

F_TITULO = Font(name=FUENTE, size=16, bold=True, color=VERDE_OSCURO)
F_SUBTITULO = Font(name=FUENTE, size=10, italic=True, color=GRIS_TEXTO)
F_SECCION = Font(name=FUENTE, size=11, bold=True, color=VERDE_OSCURO)
F_CABECERA = Font(name=FUENTE, size=10, bold=True)
F_NORMAL = Font(name=FUENTE, size=10)
F_TOTAL = Font(name=FUENTE, size=10, bold=True)
F_ENTRADA = Font(name=FUENTE, size=10, color=AZUL_ENTRADA)
F_NOTA = Font(name=FUENTE, size=9, italic=True, color=GRIS_TEXTO)
F_KPI = Font(name=FUENTE, size=18, bold=True, color=VERDE_OSCURO)
F_KPI_ETQ = Font(name=FUENTE, size=9, color=GRIS_TEXTO)

R_CABECERA = PatternFill("solid", fgColor=VERDE_CABECERA)
R_ENTRADA = PatternFill("solid", fgColor=VERDE_TINTE)
R_NOTA = PatternFill("solid", fgColor=GRIS_NOTA)
R_TOTAL = PatternFill("solid", fgColor=VERDE_TINTE)

LINEA = Side(style="thin", color=GRIS_LINEA)
LINEA_FUERTE = Side(style="medium", color="000000")
B_CABECERA = Border(top=LINEA_FUERTE, bottom=Side(style="thin", color="000000"))
B_FILA = Border(bottom=LINEA)
B_TOTAL = Border(top=Side(style="thin", color="000000"), bottom=LINEA_FUERTE)
B_KPI = Border(left=Side(style="thick", color=VERDE))

FMT_M = '#,##0.0;(#,##0.0);"-"'
FMT_M2 = '#,##0.00;(#,##0.00);"-"'
FMT_ENTERO = '#,##0;(#,##0);"-"'
FMT_PCT = '0.0%;(0.0%);"-"'
FMT_DEC = '#,##0.000'

ESCENARIOS = ("Bajo", "Nominal", "Alto")
REGIMENES = ("Estado (exento)", "Civil equivalente")
SEGUROS = ("Autoseguro federal", "Equivalente comercial")


# --------------------------------------------------------------------------- utilidades

def _nombre(wb: Workbook, nombre: str, hoja: str, celda: str) -> None:
    col, fila = "".join(c for c in celda if c.isalpha()), "".join(c for c in celda if c.isdigit())
    wb.defined_names[nombre] = DefinedName(nombre, attr_text=f"'{hoja}'!${col}${fila}")


def _nombre_rango(wb: Workbook, nombre: str, hoja: str, rango: str) -> None:
    a, b = rango.split(":")
    fa = lambda c: "$" + "".join(x for x in c if x.isalpha()) + "$" + "".join(x for x in c if x.isdigit())
    wb.defined_names[nombre] = DefinedName(nombre, attr_text=f"'{hoja}'!{fa(a)}:{fa(b)}")


def _hoja(wb: Workbook, titulo: str, encabezado: str, subtitulo: str, anchos: dict[str, float]):
    ws = wb.create_sheet(titulo)
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 100
    ws.column_dimensions["A"].width = 2.5
    for col, ancho in anchos.items():
        ws.column_dimensions[col].width = ancho
    ws["B2"] = encabezado
    ws["B2"].font = F_TITULO
    ws["B3"] = subtitulo
    ws["B3"].font = F_SUBTITULO
    ws.row_dimensions[2].height = 24
    return ws


def _seccion(ws, fila: int, texto: str, col_ini: int = 2, col_fin: int = 8) -> None:
    c = ws.cell(fila, col_ini, texto)
    c.font = F_SECCION
    for col in range(col_ini, col_fin + 1):
        ws.cell(fila, col).border = Border(bottom=Side(style="thin", color=VERDE))


def _cabecera(ws, fila: int, textos: list[str], col_ini: int = 2) -> None:
    for i, t in enumerate(textos):
        c = ws.cell(fila, col_ini + i, t)
        c.font = F_CABECERA
        c.fill = R_CABECERA
        c.border = B_CABECERA
        c.alignment = Alignment(horizontal="left" if i == 0 else "center", vertical="center", wrap_text=True)
    ws.row_dimensions[fila].height = 30


def _fila(ws, fila: int, valores: list, formatos: list[str | None], col_ini: int = 2,
          total: bool = False, entrada: set[int] | None = None) -> None:
    entrada = entrada or set()
    for i, v in enumerate(valores):
        c = ws.cell(fila, col_ini + i, v)
        c.font = F_TOTAL if total else (F_ENTRADA if i in entrada else F_NORMAL)
        if i in entrada:
            c.fill = R_ENTRADA
        elif total:
            c.fill = R_TOTAL
        c.border = B_TOTAL if total else B_FILA
        fmt = formatos[i] if i < len(formatos) else None
        if fmt:
            c.number_format = fmt
        c.alignment = Alignment(horizontal="left" if i == 0 else "right", vertical="center",
                                wrap_text=(i == 0))


def _nota(ws, fila: int, texto: str, col_ini: int = 2, col_fin: int = 8) -> None:
    ws.merge_cells(start_row=fila, start_column=col_ini, end_row=fila, end_column=col_fin)
    c = ws.cell(fila, col_ini, texto)
    c.font = F_NOTA
    c.fill = R_NOTA
    c.alignment = Alignment(wrap_text=True, vertical="top")
    ancho = sum(ws.column_dimensions[get_column_letter(c)].width or 8.43 for c in range(col_ini, col_fin + 1))
    lineas = max(1, -(-len(texto) // int(ancho * 1.15)))
    ws.row_dimensions[fila].height = max(ws.row_dimensions[fila].height or 15, 13 * lineas + 3)


def _props(tam: int = 900, negrita: bool = False, color: str = "3A3A3A") -> CharacterProperties:
    from openpyxl.drawing.fill import ColorChoice
    cp = CharacterProperties(latin=FuenteDibujo(typeface=FUENTE), sz=tam, b=negrita)
    cp.solidFill = ColorChoice(srgbClr=color)
    return cp


def _texto(tam: int = 900) -> RichText:
    cp = _props(tam)
    return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])


def _titulo(texto: str) -> Title:
    cp = _props(1000, True, "000000")
    par = Paragraph(pPr=ParagraphProperties(defRPr=cp), r=[RegularTextRun(rPr=cp, t=texto)])
    t = Title(tx=Text(rich=RichText(p=[par])))
    t.overlay = False
    return t


def _grafico_estilo(ch, titulo: str, y_titulo: str | None = None) -> None:
    ch.title = _titulo(titulo)
    ch.roundedCorners = False
    ch.style = 2
    if ch.legend is not None:
        ch.legend.overlay = False
        ch.legend.position = "b"
        ch.legend.txPr = _texto(900)
    if hasattr(ch, "x_axis"):
        ch.x_axis.delete = False
        ch.y_axis.delete = False
        ch.y_axis.majorGridlines = None
        ch.x_axis.txPr = _texto(900)
        ch.y_axis.txPr = _texto(900)
        if y_titulo:
            ch.y_axis.title = y_titulo


def _barras_horizontales(ch) -> None:
    """Categorías de arriba abajo y eje de valores en la parte inferior."""
    ch.x_axis.scaling.orientation = "maxMin"
    ch.y_axis.crosses = "max"


def _color_series(ch, colores: list[str]) -> None:
    for s, col in zip(ch.series, colores):
        s.graphicalProperties.solidFill = col
        s.graphicalProperties.line.solidFill = col
        s.invertIfNegative = False


def _formato(p) -> str:
    """Formato con los decimales justos para los tres valores del parámetro."""
    dec = 0
    for v in (p.bajo, p.nominal, p.alto):
        txt = f"{v:.3f}".rstrip("0").rstrip(".")
        dec = max(dec, len(txt.split(".")[1]) if "." in txt else 0)
    return "#,##0" + ("." + "0" * dec if dec else "")


# --------------------------------------------------------------------------- hojas

def hoja_entradas(wb: Workbook) -> dict[str, tuple[int, int]]:
    """Escribe las entradas y devuelve {nombre: (fila, fila)} para localizar bajo/alto."""
    ws = _hoja(wb, "Entradas", "Entradas del modelo",
               "Dólares constantes de 2026. Las celdas en azul sobre verde claro son editables.",
               {"B": 44, "C": 13, "D": 11, "E": 11, "F": 11, "G": 9, "H": 13, "I": 9})

    # Selectores
    _seccion(ws, 5, "Selectores", 2, 9)
    selectores = (
        ("Escenario", "escenario", "Nominal", ESCENARIOS),
        ("Régimen de tasas", "regimen", REGIMENES[0], REGIMENES),
        ("Seguro", "seguro", SEGUROS[0], SEGUROS),
    )
    for i, (etq, nombre, valor, opciones) in enumerate(selectores):
        f = 6 + i
        ws.cell(f, 2, etq).font = F_NORMAL
        ws.merge_cells(start_row=f, start_column=3, end_row=f, end_column=5)
        c = ws.cell(f, 3, valor)
        c.font = F_ENTRADA
        c.fill = R_ENTRADA
        c.alignment = Alignment(horizontal="center")
        dv = DataValidation(type="list", formula1='"' + ",".join(opciones) + '"', allow_blank=False)
        ws.add_data_validation(dv)
        dv.add(f"C{f}")
        _nombre(wb, nombre, "Entradas", f"C{f}")
    ws.cell(6, 7, "Editable").font = F_ENTRADA
    ws.cell(6, 7).fill = R_ENTRADA
    ws.cell(7, 7, "Fórmula").font = F_NORMAL
    ws.cell(8, 7, "Fuentes: hoja Fuentes; H = hipótesis").font = F_NOTA

    # Tabla de parámetros
    fila = 10
    _cabecera(ws, fila, ["Parámetro", "Unidad", "Bajo", "Nominal", "Alto", "Año USD", "Activo (2026)", "Fuente"])
    cab = fila
    fila += 1
    posiciones: dict[str, tuple[int, int]] = {}
    fila_ipc = None  # se completa abajo; las fórmulas usan nombres
    for sec in datos.SECCIONES:
        ws.cell(fila, 2, sec.titulo).font = F_SECCION
        fila += 1
        for p in sec.parametros:
            es_pct = p.unidad.startswith("%")
            fmt = FMT_PCT if es_pct else ("0" if p.unidad == "año" else _formato(p))
            esc = f'IF(G{fila}="",1,ipc_ref/INDEX(ipc_valores,MATCH(G{fila},ipc_anios,0)))'
            activo = f"=INDEX(D{fila}:F{fila},MATCH(escenario,$D${cab}:$F${cab},0))*{esc}"
            _fila(ws, fila, [p.etiqueta, p.unidad, p.bajo, p.nominal, p.alto, p.anio, activo, p.fuente],
                  [None, None, fmt, fmt, fmt, "0", fmt, None], entrada={2, 3, 4, 5})
            ws.cell(fila, 3).alignment = Alignment(horizontal="center")
            ws.cell(fila, 9).alignment = Alignment(horizontal="center")
            ws.cell(fila, 8).font = Font(name=FUENTE, size=10, bold=True)
            _nombre(wb, p.nombre, "Entradas", f"H{fila}")
            posiciones[p.nombre] = (fila, fila)
            fila += 1
        fila += 1

    # IPC
    fila += 1
    _seccion(ws, fila, "Índice de precios al consumo (IPC-U, BLS)", 2, 9)
    fila += 1
    _cabecera(ws, fila, ["Año", "IPC-U", "Factor a 2026"])
    fila += 1
    f0 = fila
    for anio, val in datos.IPC.items():
        _fila(ws, fila, [anio, val, None], ["0", "#,##0.000", "0.000"], entrada={1})
        ws.cell(fila, 2).alignment = Alignment(horizontal="left")
        fila += 1
    f1 = fila - 1
    for r in range(f0, f1 + 1):
        ws.cell(r, 4, f"=ipc_ref/C{r}").number_format = "0.000"
    _nombre_rango(wb, "ipc_anios", "Entradas", f"B{f0}:B{f1}")
    _nombre_rango(wb, "ipc_valores", "Entradas", f"C{f0}:C{f1}")
    _nombre(wb, "ipc_ref", "Entradas", f"C{f1}")
    _nota(ws, fila + 1, "2026: media de enero a octubre. Los importes con año distinto de 2026 se "
          "multiplican por el factor de su fila.", 2, 9)
    for nombre, (lo, hi) in (("anios_des", (3, 8)), ("vida", (20, 35))):
        fila = posiciones[nombre][0]
        dv = DataValidation(type="whole", operator="between", formula1=str(lo), formula2=str(hi),
                            showErrorMessage=True, errorTitle="Fuera de rango",
                            error=f"Valor entero entre {lo} y {hi}.")
        ws.add_data_validation(dv)
        dv.add(f"D{fila}:F{fila}")
    ws.freeze_panes = "C11"
    return posiciones


def hoja_interior(wb: Workbook) -> None:
    ws = _hoja(wb, "Interior", "Acabado VVIP de la cabina",
               "Coste por zona = área · factor de acabado · coste por m². Áreas de la memoria, capítulo 11.",
               {"B": 38, "C": 11, "D": 9, "E": 10, "F": 15, "G": 3, "H": 8, "I": 20, "J": 9})
    _seccion(ws, 5, "Zonas de cabina", 2, 6)
    _cabecera(ws, 6, ["Zona", "Área (m²)", "Clase", "Factor", "Coste por avión (M USD)"])
    f = 7
    for zona, area, clase in datos.ZONAS_CABINA:
        _fila(ws, f, [zona, area, clase, f"=INDEX(clase_factor,MATCH(D{f},clase_id,0))",
                      f"=C{f}*E{f}*interior_m2"], [None, "0", None, "0.00", FMT_M], entrada={1, 2})
        ws.cell(f, 4).alignment = Alignment(horizontal="center")
        f += 1
    dv = DataValidation(type="list", formula1='"A,B,C"')
    ws.add_data_validation(dv)
    dv.add(f"D7:D{f - 1}")
    _fila(ws, f, ["Total", f"=SUM(C7:C{f - 1})", None, None, f"=SUM(F7:F{f - 1})"],
          [None, "0", None, None, FMT_M], total=True)
    _nombre(wb, "interior_av", "Interior", f"F{f}")
    _nombre(wb, "area_cabina", "Interior", f"C{f}")

    # Clases de acabado
    _seccion(ws, 5, "Clases de acabado", 8, 10)
    _cabecera(ws, 6, ["Clase", "Uso", "Factor"], col_ini=8)
    for i, (k, (desc, fac)) in enumerate(datos.CLASES_ACABADO.items()):
        _fila(ws, 7 + i, [k, desc, fac], [None, None, "0.00"], col_ini=8, entrada={2})
        ws.cell(7 + i, 8).alignment = Alignment(horizontal="center")
        ws.cell(7 + i, 9).alignment = Alignment(horizontal="left")
    n = len(datos.CLASES_ACABADO)
    _nombre_rango(wb, "clase_id", "Interior", f"H7:H{6 + n}")
    _nombre_rango(wb, "clase_factor", "Interior", f"J7:J{6 + n}")
    _nota(ws, 8 + n, "Factores de acabado: hipótesis. La clase C incluye monumentos.", 8, 10)

    # Partidas
    f += 3
    _seccion(ws, f, "Reparto por partidas", 2, 6)
    f += 1
    _cabecera(ws, f, ["Partida", "Peso", "", "", "Coste por avión (M USD)"])
    f += 1
    p0 = f
    for partida, peso in datos.PARTIDAS_INTERIOR:
        _fila(ws, f, [partida, peso, None, None, f"=C{f}*interior_av"], [None, FMT_PCT, None, None, FMT_M],
              entrada={1})
        f += 1
    _fila(ws, f, ["Total", f"=SUM(C{p0}:C{f - 1})", None, None, f"=SUM(F{p0}:F{f - 1})"],
          [None, FMT_PCT, None, None, FMT_M], total=True)
    ws.conditional_formatting.add(f"C{f}", CellIsRule(operator="notEqual", formula=["1"],
                                                      font=Font(color="C00000", bold=True)))
    _nota(ws, f + 2, "Coste por m² calibrado para que la cabina nominal cueste lo mismo que el acabado de un 747-8 "
          "de jefe de Estado: ≈ 2/3 · 10⁹ USD acabado menos 378 M USD en verde ≈ 289 M USD de 2021 [F2]. "
          "Reparto por partidas: hipótesis.", 2, 6)


def hoja_adquisicion(wb: Workbook) -> int:
    ws = _hoja(wb, "Adquisición", "Adquisición y conversión",
               "Programa de 2 aeronaves derivadas de 747-8I usados. M USD de 2026.",
               {"B": 46, "C": 14, "D": 14, "E": 12, "F": 12, "G": 3})
    _seccion(ws, 5, "Desglose del programa", 2, 6)
    _cabecera(ws, 6, ["Partida", "Por avión (M USD)", "Flota (M USD)", "Peso", "Flota (M EUR)"])
    recurrentes = [
        ("Célula 747-8I usada", "=celula"),
        ("Interior VVIP (hoja Interior)", "=interior_av"),
        ("Estructura, receptáculo UARRSI y radomo", "=c_estructura"),
        ("Mando, SATCOM y redes segregadas", "=c_mando"),
        ("Protección HEMP", "=c_hemp"),
        ("Autoprotección", "=c_autoprot"),
        ("Segunda APU y generación eléctrica", "=c_energia"),
        ("Escaleras y cargador propios", "=c_embarque"),
        ("Pintura exterior", "=c_pintura"),
    ]
    f = 7
    for etq, form in recurrentes:
        _fila(ws, f, [etq, form, f"=C{f}*n_av", f"=D{f}/prog_total", f"=D{f}/usd_eur"],
              [None, FMT_M, FMT_M, FMT_PCT, FMT_M])
        f += 1
    rec_fin = f - 1
    _fila(ws, f, ["Subtotal recurrente", f"=SUM(C7:C{rec_fin})", f"=SUM(D7:D{rec_fin})",
                  f"=D{f}/prog_total", f"=D{f}/usd_eur"], [None, FMT_M, FMT_M, FMT_PCT, FMT_M], total=True)
    _nombre(wb, "rec_av", "Adquisición", f"C{f}")
    f += 1
    programa = [
        ("Ingeniería no recurrente y certificación", "=nre"),
        ("Contingencia", "=contingencia*(nre+n_av*(rec_av-celula))"),
        ("Repuestos iniciales", "=repuestos*n_av*rec_av"),
        ("Motores de repuesto", "=n_motor_rep*motor"),
        ("Formación inicial", "=personal_total*form_ini/1E6"),
        ("Hangar e instalaciones", "=infra"),
    ]
    p0 = f
    for etq, form in programa:
        _fila(ws, f, [etq, f"=D{f}/n_av", form, f"=D{f}/prog_total", f"=D{f}/usd_eur"],
              [None, FMT_M, FMT_M, FMT_PCT, FMT_M])
        f += 1
    _nombre(wb, "nre_flota", "Adquisición", f"D{p0}")
    _nombre(wb, "conting_flota", "Adquisición", f"D{p0 + 1}")
    _nombre(wb, "repuestos_flota", "Adquisición", f"D{p0 + 2}")
    _nombre(wb, "motores_flota", "Adquisición", f"D{p0 + 3}")
    _nombre(wb, "form_flota", "Adquisición", f"D{p0 + 4}")
    _fila(ws, f, ["Total del programa", f"=D{f}/n_av", f"=D{rec_fin + 1}+SUM(D{p0}:D{f - 1})",
                  f"=D{f}/prog_total", f"=D{f}/usd_eur"], [None, FMT_M, FMT_M, FMT_PCT, FMT_M], total=True)
    _nombre(wb, "prog_total", "Adquisición", f"D{f}")
    _nombre(wb, "prog_av", "Adquisición", f"C{f}")
    tot = f

    # Gráfico de partidas (por avión)
    ch = BarChart()
    ch.type = "bar"
    ch.grouping = "clustered"
    data = Reference(ws, min_col=4, min_row=6, max_row=rec_fin)
    cats = Reference(ws, min_col=2, min_row=7, max_row=rec_fin)
    ch.add_data(data, titles_from_data=True)
    ch.set_categories(cats)
    _grafico_estilo(ch, "Partidas recurrentes de la flota (M USD)")
    ch.legend = None
    ch.y_axis.numFmt = "#,##0"
    _barras_horizontales(ch)
    _color_series(ch, [VERDE])
    ch.height, ch.width = 8.5, 16
    ws.add_chart(ch, "H5")

    # Contraste
    f = tot + 3
    _seccion(ws, f, "Contraste con programas de referencia", 2, 6)
    f += 1
    _cabecera(ws, f, ["Programa", "Valor (M USD de su año)", "Año USD", "Valor (M USD 2026)", "Modelo / referencia"])
    f += 1
    for etq, val, anio, fid in datos.CONTRASTE_PROGRAMA:
        es_1 = "1 avión" in etq
        modelo = "prog_av" if es_1 else "prog_total"
        _fila(ws, f, [f"{etq} [{fid}]", val, anio,
                      f"=C{f}*ipc_ref/INDEX(ipc_valores,MATCH(D{f},ipc_anios,0))", f"={modelo}/E{f}"],
              [None, FMT_M, "0", FMT_M, "0.00"])
        f += 1
    _nota(ws, f + 1, "El VC-25B no lleva reabastecimiento en vuelo; el E-4C cubre una flota de puestos de "
          "mando sin cifra publicada; la conversión de Catar es una solución provisional. Ninguno es "
          "equivalente: acotan el orden de magnitud.", 2, 6)
    ws.freeze_panes = "C7"
    return tot


def hoja_operacion(wb: Workbook) -> None:
    ws = _hoja(wb, "Operación", "Operación y sostenimiento (O&S)",
               "Coste por hora de vuelo y coste anual de la flota. USD de 2026.",
               {"B": 42, "C": 15, "D": 15, "E": 10, "F": 13, "G": 3})
    _seccion(ws, 5, "Coste por hora de vuelo", 2, 6)
    _cabecera(ws, 6, ["Concepto", "Valor", "Unidad"])
    filas = [
        ("Consumo horario (MD-1)", "=comb_md1/t_md1", FMT_M2, "t/h", "consumo_h"),
        ("Precio del combustible", "=p_comb/(3.785411784*densidad)*1000", FMT_ENTERO, "USD/t", "p_comb_t"),
        ("Combustible por hora", "=consumo_h*p_comb_t", FMT_ENTERO, "USD/h", "cpfh_comb"),
        ("Sostenimiento por hora, sin combustible", "=cpfh_sost", FMT_ENTERO, "USD/h", None),
    ]
    f = 7
    for etq, form, fmt, ud, nombre in filas:
        _fila(ws, f, [etq, form, ud], [None, fmt, None])
        ws.cell(f, 4).alignment = Alignment(horizontal="center")
        if nombre:
            _nombre(wb, nombre, "Operación", f"C{f}")
        f += 1
    _fila(ws, f, ["Coste por hora de vuelo", "=cpfh_comb+cpfh_sost", "USD/h"], [None, FMT_ENTERO, None], total=True)
    ws.cell(f, 4).alignment = Alignment(horizontal="center")
    _nombre(wb, "cpfh_total", "Operación", f"C{f}")
    f += 2
    _cabecera(ws, f, ["Contraste", "USD/h de su año", "Año USD", "USD/h de 2026", "Modelo / ref."])
    f += 1
    for etq, val, anio in (("E-4B, tarifa DoD FY2026 [F10]", 178924, 2026), ("VC-25A, FY2021 [F11]", 177843, 2021)):
        _fila(ws, f, [etq, val, anio, f"=C{f}*ipc_ref/INDEX(ipc_valores,MATCH(D{f},ipc_anios,0))",
                      f"=cpfh_total/E{f}"], [None, FMT_ENTERO, "0", FMT_ENTERO, "0.00"])
        f += 1
    _nota(ws, f, "Las tarifas de referencia incluyen combustible, consumibles y reparables; el personal se "
          "calcula aparte. El sostenimiento sin combustible es una hipótesis acotada por ambas.", 2, 6)

    # Coste anual
    f += 2
    _seccion(ws, f, "Coste anual de la flota", 2, 6)
    f += 1
    _cabecera(ws, f, ["Partida", "M USD/año", "USD/h de vuelo", "Peso", "M EUR/año"])
    f += 1
    _fila(ws, f, ["Horas de vuelo de la flota (h/año)", "=n_av*horas_av"], [None, FMT_ENTERO])
    _nombre(wb, "horas_flota", "Operación", f"C{f}")
    f += 1
    ws.cell(f - 1, 2).font = F_NOTA
    partidas = [
        ("Combustible", "=horas_flota*cpfh_comb/1E6", "os_comb"),
        ("Mantenimiento y sostenimiento", "=horas_flota*cpfh_sost/1E6", "os_sost"),
        ("Tripulaciones", "=n_av*n_trip*tripulacion*coste_trip/1E6", "os_trip"),
        ("Personal de mantenimiento", "=n_av*mecanicos*coste_mec/1E6", "os_mec"),
        ("Formación recurrente", "=personal_total*form_rec/1E6", "os_form"),
        ("Seguro", '=IF(seguro="Autoseguro federal",0,seguro_tasa*n_av*rec_av)', "os_seguro"),
        ("Gastos directos de los viajes", "=viajes*md1_directo/1E6", "os_viajes"),
    ]
    a0 = f
    for etq, form, nombre in partidas:
        _fila(ws, f, [etq, form, f"=C{f}*1E6/horas_flota", f"=C{f}/os_anual", f"=C{f}/usd_eur"],
              [None, FMT_M, FMT_ENTERO, FMT_PCT, FMT_M])
        _nombre(wb, nombre, "Operación", f"C{f}")
        f += 1
    _fila(ws, f, ["Total O&S", f"=SUM(C{a0}:C{f - 1})", f"=C{f}*1E6/horas_flota", f"=C{f}/os_anual",
                  f"=C{f}/usd_eur"], [None, FMT_M, FMT_ENTERO, FMT_PCT, FMT_M], total=True)
    _nombre(wb, "os_anual", "Operación", f"C{f}")
    f += 1
    _fila(ws, f, ["Personal asignado a la flota (pers.)", "=n_av*(n_trip*tripulacion+mecanicos)"],
          [None, FMT_ENTERO])
    ws.cell(f, 2).font = F_NOTA
    _nombre(wb, "personal_total", "Operación", f"C{f}")
    _nota(ws, f + 1, "Seguro: los bienes federales no se aseguran (autoseguro) [F20]; la opción «Equivalente "
          "comercial» aplica una tasa de casco sobre el valor recurrente de la flota.", 2, 6)

    ch = BarChart()
    ch.type = "bar"
    data = Reference(ws, min_col=3, min_row=a0, max_row=a0 + len(partidas) - 1)
    cats = Reference(ws, min_col=2, min_row=a0, max_row=a0 + len(partidas) - 1)
    ch.add_data(data, titles_from_data=False)
    ch.set_categories(cats)
    _grafico_estilo(ch, "O&S anual de la flota (M USD/año)")
    ch.legend = None
    _barras_horizontales(ch)
    ch.y_axis.numFmt = "#,##0"
    _color_series(ch, [VERDE])
    ch.height, ch.width = 8, 15
    ws.add_chart(ch, "H5")
    ws.freeze_panes = "C7"


def hoja_misiones(wb: Workbook) -> None:
    ws = _hoja(wb, "Misiones", "Coste de las misiones de diseño",
               "MD-1: viaje oficial KADW-RJTT de ida y vuelta. MD-2: activación de 72 h como puesto de mando.",
               {"B": 44, "C": 15, "D": 12, "E": 12, "F": 3, "G": 36, "H": 14})
    _seccion(ws, 5, "MD-1, ida y vuelta", 2, 5)
    _cabecera(ws, 6, ["Concepto", "USD", "Peso", "M EUR"])
    f = 7
    _fila(ws, f, ["Horas de vuelo (h)", "=2*t_md1"], [None, "0.0"])
    ws.cell(f, 2).font = F_NOTA
    f += 1
    _fila(ws, f, ["Combustible consumido (t)", "=2*comb_md1"], [None, "0.0"])
    ws.cell(f, 2).font = F_NOTA
    f += 1
    conceptos = [
        ("Combustible", "=2*comb_md1*p_comb_t"),
        ("Mantenimiento y sostenimiento", "=2*t_md1*cpfh_sost"),
        ("Dietas de la tripulación", "=tripulacion*noches*dieta"),
        ("Catering", "=ocupantes*comidas*2*p_comida"),
        ("Servicios en tierra", "=2*handling"),
        ("Tasas", '=IF(regimen="Estado (exento)",0,tasas_civil)'),
    ]
    m0 = f
    for etq, form in conceptos:
        _fila(ws, f, [etq, form, f"=C{f}/md1_total", f"=C{f}/usd_eur/1E6"], [None, FMT_ENTERO, FMT_PCT, FMT_M2])
        f += 1
    _fila(ws, f, ["Total del viaje", f"=SUM(C{m0}:C{f - 1})", f"=C{f}/md1_total", f"=C{f}/usd_eur/1E6"],
          [None, FMT_ENTERO, FMT_PCT, FMT_M2], total=True)
    _nombre(wb, "md1_total", "Misiones", f"C{f}")
    f += 1
    _fila(ws, f, ["Gastos directos (dietas, catering, tierra y tasas)", f"=SUM(C{m0 + 2}:C{m0 + 5})"],
          [None, FMT_ENTERO])
    _nombre(wb, "md1_directo", "Misiones", f"C{f}")
    f += 1
    _fila(ws, f, ["Coste por hora de vuelo (USD/h)", f"=md1_total/(2*t_md1)"], [None, FMT_ENTERO])

    # Tasas civiles
    _seccion(ws, 5, "Tasas en régimen civil equivalente", 7, 8)
    _cabecera(ws, 6, ["Concepto", "JPY"], col_ini=7)
    tasas = [
        ("Aterrizaje en Haneda", "=t_aterrizaje*mtow"),
        ("Estacionamiento", "=t_parking*mtow*noches"),
        ("Navegación: aeródromo", "=t_nav_aerod*(MIN(mtow,250)/50)^0.7"),
        ("Navegación: ruta (ida y vuelta)", "=2*t_nav_ruta*(d_ruta_jp-9.26)/100*(mtow/50)^0.5"),
        ("Navegación: oceánica (ida y vuelta)", "=2*t_nav_ocean"),
    ]
    g = 7
    for etq, form in tasas:
        _fila(ws, g, [etq, form], [None, FMT_ENTERO], col_ini=7)
        g += 1
    _fila(ws, g, ["Total (JPY)", f"=SUM(H7:H{g - 1})"], [None, FMT_ENTERO], col_ini=7, total=True)
    g += 1
    _fila(ws, g, ["Total (USD)", f"=H{g - 1}/jpy_usd"], [None, FMT_ENTERO], col_ini=7, total=True)
    _nombre(wb, "tasas_civil", "Misiones", f"H{g}")
    _nota(ws, g + 1, "Haneda y la red japonesa eximen a las aeronaves oficiales [F17, F18]; la FAA no cobra "
          "sobrevuelo al Gobierno de EE. UU. [F19]. Este bloque solo se aplica con el régimen civil.", 7, 8)

    # MD-2
    f += 3
    _seccion(ws, f, "MD-2, activación de 72 h", 2, 5)
    f += 1
    _cabecera(ws, f, ["Concepto", "USD", "Peso", "M EUR"])
    f += 1
    _fila(ws, f, ["Combustible quemado (t)", "=md2_inicial+md2_recibido-md2_final"], [None, "0.0"])
    ws.cell(f, 2).font = F_NOTA
    _nombre(wb, "md2_comb", "Misiones", f"C{f}")
    f += 1
    conceptos2 = [
        ("Combustible", "=md2_comb*p_comb_t"),
        ("Mantenimiento y sostenimiento", "=md2_horas*cpfh_sost"),
        ("Cisternas KC-46A", "=salidas_kc*h_salida_kc*tarifa_kc46"),
    ]
    k0 = f
    for etq, form in conceptos2:
        _fila(ws, f, [etq, form, f"=C{f}/md2_total", f"=C{f}/usd_eur/1E6"], [None, FMT_ENTERO, FMT_PCT, FMT_M2])
        f += 1
    _fila(ws, f, ["Total de la activación", f"=SUM(C{k0}:C{f - 1})", f"=C{f}/md2_total", f"=C{f}/usd_eur/1E6"],
          [None, FMT_ENTERO, FMT_PCT, FMT_M2], total=True)
    _nombre(wb, "md2_total", "Misiones", f"C{f}")
    f += 1
    _fila(ws, f, ["Coste por hora de vuelo (USD/h)", "=md2_total/md2_horas"], [None, FMT_ENTERO])
    _nota(ws, f + 2, "El combustible transferido se valora al precio del JP-8; la tarifa de la cisterna cubre "
          "su propia operación. Combustibles de la MD-2 según el escenario de resistencia (f = 1.00, 1.05 y 1.10).",
          2, 5)


def hoja_ciclo(wb: Workbook, max_anios: int = 44) -> None:
    ws = _hoja(wb, "Ciclo de vida", "Coste del ciclo de vida (LCC)",
               "Flujos anuales en M USD de 2026 y valor actual con la tasa real de descuento.",
               {"B": 6, "C": 7, "D": 11, "E": 12, "F": 12, "G": 11, "H": 10, "I": 11, "J": 9, "K": 11,
                "L": 12, "M": 12, "N": 3})
    # Resumen superior
    _seccion(ws, 5, "Resumen", 2, 7)
    res = [
        ("LCC no descontado (M USD)", "=SUM(I12:I{u})", FMT_M, "lcc_const"),
        ("LCC, valor actual (M USD)", "=SUM(K12:K{u})", FMT_M, "lcc_va"),
        ("Peso de la O&S en el LCC no descontado", "=SUM(G12:G{u})/lcc_const", FMT_PCT, "peso_os"),
        ("Factor de anualidad de la operación", '=SUMPRODUCT((D12:D{u}="Operación")*J12:J{u})', "0.000", "af_os"),
    ]
    u = 11 + max_anios
    for i, (etq, form, fmt, nombre) in enumerate(res):
        r = 6 + i
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        ws.cell(r, 2, etq).font = F_NORMAL
        c = ws.cell(r, 6, form.format(u=u))
        c.number_format = fmt
        c.font = F_TOTAL
        _nombre(wb, nombre, "Ciclo de vida", f"F{r}")
    # Factores de descuento medios por fase de la adquisición
    aux = [
        ("fd_des", f"=SUMPRODUCT((B12:B{u}<=anios_des)*J12:J{u})/anios_des"),
        ("fd_conv", f"=SUMPRODUCT((B12:B{u}>anios_des-2)*(B12:B{u}<=anios_des)*J12:J{u})/2"),
        ("fd_ult", f"=INDEX(J12:J{u},anios_des)"),
        ("fd_1", "=J12"),
    ]
    etiquetas_fd = {"fd_des": "FD medio, desarrollo", "fd_conv": "FD medio, conversión",
                    "fd_ult": "FD, último año de desarrollo", "fd_1": "FD, primer año"}
    for i, (nombre, form) in enumerate(aux):
        ws.cell(6 + i, 9, etiquetas_fd[nombre]).font = F_NOTA
        c = ws.cell(6 + i, 10, form)
        c.number_format = "0.000"
        c.font = F_NOTA
        _nombre(wb, nombre, "Ciclo de vida", f"J{6 + i}")

    _cabecera(ws, 11, ["k", "Año", "Fase", "Desarrollo", "Adquisición", "O&S", "Retirada", "Total",
                       "Factor desc.", "Valor actual", "Acumulado", "Acum. actual"])
    for k in range(1, max_anios + 1):
        r = 11 + k
        fase = (f'=IF(B{r}<=anios_des,"Desarrollo",IF(B{r}<=anios_des+vida,"Operación",'
                f'IF(B{r}=anios_des+vida+1,"Retirada","")))')
        adq = (f"=IF(B{r}=1,n_av*celula,0)+IF(AND(B{r}>anios_des-2,B{r}<=anios_des),n_av*(rec_av-celula)/2,0)"
               f"+IF(B{r}=anios_des,repuestos_flota+motores_flota+form_flota+infra,0)")
        vals = [k, f'=IF(D{r}="","",anio_inicio+B{r}-1)', fase,
                f"=IF(B{r}<=anios_des,(nre_flota+conting_flota)/anios_des,0)", adq,
                f'=IF(D{r}="Operación",os_anual,0)', f'=IF(D{r}="Retirada",retirada*prog_total,0)',
                f"=SUM(E{r}:H{r})", f"=IF(D{r}=\"\",0,1/(1+tasa_desc)^B{r})", f"=I{r}*J{r}",
                f"=I{r}" if k == 1 else f"=L{r - 1}+I{r}", f"=K{r}" if k == 1 else f"=M{r - 1}+K{r}"]
        fmts = ["0", "0", None, FMT_M, FMT_M, FMT_M, FMT_M, FMT_M, "0.000", FMT_M, FMT_ENTERO, FMT_ENTERO]
        _fila(ws, r, vals, fmts)
        ws.cell(r, 2).alignment = Alignment(horizontal="center")
        ws.cell(r, 4).alignment = Alignment(horizontal="center")
    ws.conditional_formatting.add(f"B12:M{u}", CellIsRule(operator="equal", formula=['""'], font=F_NOTA))
    _fila(ws, u + 1, ["", "Total", "", f"=SUM(E12:E{u})", f"=SUM(F12:F{u})", f"=SUM(G12:G{u})",
                      f"=SUM(H12:H{u})", f"=SUM(I12:I{u})", "", f"=SUM(K12:K{u})", "", ""],
          [None, None, None, FMT_M, FMT_M, FMT_M, FMT_M, FMT_M, None, FMT_M], total=True)

    ch = LineChart()
    ch.add_data(Reference(ws, min_col=12, min_row=11, max_row=u), titles_from_data=True)
    ch.add_data(Reference(ws, min_col=13, min_row=11, max_row=u), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=3, min_row=12, max_row=u))
    _grafico_estilo(ch, "Coste acumulado del ciclo de vida (M USD)")
    ch.y_axis.numFmt = "#,##0"
    for s, col in zip(ch.series, [VERDE_OSCURO, VERDE]):
        s.graphicalProperties.line.solidFill = col
        s.graphicalProperties.line.width = 22000
        s.smooth = False
    ch.series[1].graphicalProperties.line.dashStyle = "dash"
    ch.x_axis.tickLblSkip = 5
    ch.height, ch.width = 8.5, 17
    ws.add_chart(ch, "O5")
    ws.freeze_panes = "B12"


def hoja_sensibilidad(wb: Workbook, pos: dict[str, tuple[int, int]]) -> None:
    ws = _hoja(wb, "Sensibilidad", "Sensibilidad",
               "Variación del LCC en valor actual al llevar cada entrada a su valor bajo o alto, con el resto activo.",
               {"B": 40, "C": 14, "D": 14, "E": 3, "F": 16, "G": 11, "H": 11, "I": 11, "J": 11, "K": 11})

    def ratio(nombre: str, col: str) -> str:
        fila = pos[nombre][0]
        return f"(Entradas!${col}${fila}/INDEX(Entradas!$D${fila}:$F${fila},MATCH(escenario,Entradas!$D$10:$F$10,0))-1)"

    def fila_t(nombre: str, base: str) -> tuple[str, str]:
        return f"={base}*{ratio(nombre, 'D')}", f"={base}*{ratio(nombre, 'F')}"

    conv = "n_av*(fd_conv+contingencia*fd_des+repuestos*fd_ult)"
    drivers = [
        ("Precio del combustible", "p_comb", "os_comb*af_os"),
        ("Sostenimiento por hora", "cpfh_sost", "os_sost*af_os"),
        ("Horas de vuelo anuales", "horas_av", "(os_comb+os_sost)*af_os"),
        ("Consumo de combustible", "comb_md1", "os_comb*af_os"),
        ("Coste de las tripulaciones", "coste_trip", "os_trip*af_os"),
        ("Tripulaciones por avión", "n_trip", "(os_trip+n_av*n_trip*tripulacion*form_rec/1E6)*af_os"),
        ("Ingeniería no recurrente", "nre", "nre*(1+contingencia)*fd_des"),
        ("Mando, SATCOM y redes", "c_mando", f"c_mando*{conv}"),
        ("Protección HEMP", "c_hemp", f"c_hemp*{conv}"),
        ("Acabado VVIP por m²", "interior_m2", f"interior_av*{conv}"),
        ("Célula 747-8I usada", "celula", "n_av*celula*(fd_1+repuestos*fd_ult)"),
    ]
    _seccion(ws, 5, "Diagrama de tornado (Δ LCC actual, M USD)", 2, 4)
    _cabecera(ws, 6, ["Entrada", "Valor bajo", "Valor alto"])
    f = 7
    for etq, nombre, base in drivers:
        b, a = fila_t(nombre, base)
        _fila(ws, f, [etq, b, a], [None, FMT_M, FMT_M])
        f += 1
    fin = f - 1
    _nota(ws, f + 1, "Las entradas son lineales en el LCC; las de la adquisición incluyen la contingencia y los "
          "repuestos asociados.", 2, 4)

    ch = BarChart()
    ch.type = "bar"
    ch.grouping = "clustered"
    ch.overlap = 100
    ch.gapWidth = 40
    ch.add_data(Reference(ws, min_col=3, max_col=4, min_row=6, max_row=fin), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=2, min_row=7, max_row=fin))
    _grafico_estilo(ch, "Tornado: Δ LCC actual (M USD)")
    _barras_horizontales(ch)
    ch.y_axis.numFmt = "#,##0"
    ch.x_axis.tickLblPos = "low"
    _color_series(ch, ["A6A6A6", VERDE])
    ch.height, ch.width = 9, 16
    ws.add_chart(ch, "F23")

    # Tasa de descuento
    _seccion(ws, 5, "LCC actual según la tasa de descuento", 6, 8)
    _cabecera(ws, 6, ["Tasa real", "LCC actual (M USD)"], col_ini=6)
    for i, t in enumerate((0.0, 0.01, 0.02, 0.03, 0.04, 0.05)):
        r = 7 + i
        n = 11 + 44
        _fila(ws, r, [t, f"=SUMPRODUCT('Ciclo de vida'!$I$12:$I${n},('Ciclo de vida'!$D$12:$D${n}<>\"\")"
                         f"/(1+F{r})^'Ciclo de vida'!$B$12:$B${n})"], ["0.0%", FMT_M], col_ini=6, entrada={0})

    # Tabla de doble entrada
    r0 = 15
    _seccion(ws, r0, "O&S anual de la flota (M USD): precio del combustible y horas por avión", 6, 11)
    ws.cell(r0 + 1, 6, "USD/gal \\ h/avión").font = F_CABECERA
    ws.cell(r0 + 1, 6).fill = R_CABECERA
    horas = (300, 400, 450, 500, 600)
    precios = (2.0, 2.5, 3.0, 3.67, 4.18)
    for j, h in enumerate(horas):
        c = ws.cell(r0 + 1, 7 + j, h)
        c.font = F_ENTRADA
        c.fill = R_ENTRADA
        c.number_format = "0"
    for i, p in enumerate(precios):
        r = r0 + 2 + i
        c = ws.cell(r, 6, p)
        c.font = F_ENTRADA
        c.fill = R_ENTRADA
        c.number_format = "0.00"
        for j in range(len(horas)):
            col = get_column_letter(7 + j)
            celda = ws.cell(r, 7 + j, f"=(os_anual-os_comb-os_sost)+n_av*{col}${r0 + 1}*"
                                      f"(consumo_h*$F{r}/(3.785411784*densidad)*1000+cpfh_sost)/1E6")
            celda.number_format = FMT_ENTERO
            celda.font = F_NORMAL
            celda.border = B_FILA


def hoja_fuentes(wb: Workbook) -> None:
    ws = _hoja(wb, "Fuentes", "Fuentes y estado de verificación",
               "Las claves coinciden con la bibliografía de la memoria.",
               {"B": 6, "C": 28, "D": 80, "E": 22})
    _cabecera(ws, 5, ["ID", "Clave", "Dato", "Estado"])
    for i, (fid, clave, desc, estado) in enumerate(datos.FUENTES):
        _fila(ws, 6 + i, [fid, clave, desc, estado], [None, None, None, None])
        ws.cell(6 + i, 2).alignment = Alignment(horizontal="center")
        ws.cell(6 + i, 3).alignment = Alignment(horizontal="left")
        ws.cell(6 + i, 4).alignment = Alignment(horizontal="left", wrap_text=True)
        ws.cell(6 + i, 5).alignment = Alignment(horizontal="left")
    n = 6 + len(datos.FUENTES)
    ws.conditional_formatting.add(f"E6:E{n}", CellIsRule(operator="equal", formula=['"Pendiente de verificar"'],
                                                         font=Font(color="C00000")))


def hoja_resumen(wb: Workbook) -> None:
    ws = wb.active
    ws.title = "Resumen"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 2.5
    for col in "BCDEFGHIJKLM":
        ws.column_dimensions[col].width = 12
    ws["B2"] = "Made in Heaven: análisis económico"
    ws["B2"].font = F_TITULO
    ws["B3"] = "Avión presidencial y puesto de mando derivado del Boeing 747-8I. Flota de 2 aeronaves. USD de 2026."
    ws["B3"].font = F_SUBTITULO
    ws["B4"] = '="Escenario: "&escenario&"   ·   Tasas: "&regimen&"   ·   Seguro: "&seguro'
    ws["B4"].font = Font(name=FUENTE, size=10, bold=True, color=GRIS_TEXTO)

    kpis = [
        ("Programa de adquisición", "=prog_total", "M USD", FMT_M),
        ("Coste por avión", "=prog_av", "M USD", FMT_M),
        ("O&S anual de la flota", "=os_anual", "M USD/año", FMT_M),
        ("Coste por hora de vuelo", "=cpfh_total", "USD/h", FMT_ENTERO),
        ("Viaje MD-1 de ida y vuelta", "=md1_total/1E6", "M USD", FMT_M2),
        ("Activación MD-2 de 72 h", "=md2_total/1E6", "M USD", FMT_M2),
        ("LCC no descontado", "=lcc_const", "M USD", FMT_ENTERO),
        ("LCC, valor actual", "=lcc_va", "M USD", FMT_ENTERO),
    ]
    for i, (etq, form, ud, fmt) in enumerate(kpis):
        fila = 6 + (i // 4) * 4
        col = 2 + (i % 4) * 3
        ws.cell(fila, col, etq).font = F_KPI_ETQ
        c = ws.cell(fila + 1, col, form)
        c.font = F_KPI
        c.number_format = fmt
        c.alignment = Alignment(horizontal="left")
        ws.cell(fila + 2, col, ud).font = F_KPI_ETQ
        if ud.startswith("M USD"):
            e = ws.cell(fila + 2, col + 1, form.replace("=", "=(", 1) + ")/usd_eur")
            e.number_format = FMT_M if fmt != FMT_ENTERO else FMT_ENTERO
            e.font = F_KPI_ETQ
            ws.cell(fila + 2, col + 2, "M EUR").font = F_KPI_ETQ
        for r in range(fila, fila + 3):
            ws.cell(r, col).border = B_KPI

    # Tabla resumen para gráficos
    ws["B15"] = "Reparto del LCC no descontado"
    ws["B15"].font = F_SECCION
    _cabecera(ws, 16, ["Fase", "", "M USD", "Peso"])
    fases = [("Desarrollo", "E"), ("Adquisición", "F"), ("O&S", "G"), ("Retirada", "H")]
    for i, (fase, col) in enumerate(fases):
        r = 17 + i
        _fila(ws, r, [fase, None, f"=SUM('Ciclo de vida'!{col}12:{col}55)", f"=D{r}/lcc_const"],
              [None, None, FMT_ENTERO, FMT_PCT])
    _nota(ws, 22, "GAO: la O&S supone históricamente ≈ 70 % del coste total de un sistema de armas [F25]. "
          "Cambiar el escenario y los selectores en la hoja Entradas.", 2, 5)

    ch = BarChart()
    ch.type = "col"
    ch.add_data(Reference(ws, min_col=4, min_row=16, max_row=20), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=2, min_row=17, max_row=20))
    _grafico_estilo(ch, "LCC por fase (M USD)")
    ch.legend = None
    ch.y_axis.numFmt = "#,##0"
    ch.dataLabels = DataLabelList()
    ch.dataLabels.showVal = True
    ch.dataLabels.showSerName = False
    ch.dataLabels.showCatName = False
    ch.dataLabels.showLegendKey = False
    ch.dataLabels.numFmt = "#,##0"
    ch.dataLabels.txPr = _texto(900)
    _color_series(ch, [VERDE])
    ch.height, ch.width = 7.5, 13
    ws.add_chart(ch, "H15")

    ch2 = BarChart()
    ch2.type = "bar"
    op = wb["Operación"]
    # Partidas anuales: localizar por texto
    filas = [r for r in range(1, op.max_row + 1) if op.cell(r, 2).value in
             ("Combustible", "Gastos directos de los viajes")]
    ch2.add_data(Reference(op, min_col=3, min_row=filas[0], max_row=filas[-1]), titles_from_data=False)
    ch2.set_categories(Reference(op, min_col=2, min_row=filas[0], max_row=filas[-1]))
    _grafico_estilo(ch2, "O&S anual de la flota (M USD/año)")
    ch2.legend = None
    _barras_horizontales(ch2)
    ch2.y_axis.numFmt = "#,##0"
    _color_series(ch2, [VERDE_OSCURO])
    ch2.height, ch2.width = 7.5, 13
    ws.add_chart(ch2, "B31")

    cv = wb["Ciclo de vida"]
    ch3 = LineChart()
    ch3.add_data(Reference(cv, min_col=12, min_row=11, max_row=55), titles_from_data=True)
    ch3.add_data(Reference(cv, min_col=13, min_row=11, max_row=55), titles_from_data=True)
    ch3.set_categories(Reference(cv, min_col=3, min_row=12, max_row=55))
    _grafico_estilo(ch3, "LCC acumulado (M USD)")
    ch3.y_axis.numFmt = "#,##0"
    for s, col in zip(ch3.series, [VERDE_OSCURO, VERDE]):
        s.graphicalProperties.line.solidFill = col
        s.graphicalProperties.line.width = 22000
        s.smooth = False
    ch3.series[1].graphicalProperties.line.dashStyle = "dash"
    ch3.x_axis.tickLblSkip = 10
    ch3.height, ch3.width = 7.5, 13
    ws.add_chart(ch3, "H31")


# --------------------------------------------------------------------------- principal

def construir(ruta: Path = SALIDA) -> Path:
    wb = Workbook()
    wb.active.title = "Resumen"
    pos = hoja_entradas(wb)
    hoja_interior(wb)
    hoja_adquisicion(wb)
    hoja_operacion(wb)
    hoja_misiones(wb)
    hoja_ciclo(wb)
    hoja_sensibilidad(wb, pos)
    hoja_fuentes(wb)
    hoja_resumen(wb)
    # Comentarios con la fuente de cada parámetro
    ws = wb["Entradas"]
    desc = {fid: f"{clave}: {texto} ({estado})" for fid, clave, texto, estado in datos.FUENTES}
    for r in range(11, ws.max_row + 1):
        fid = ws.cell(r, 9).value
        if isinstance(fid, str) and fid in desc:
            ws.cell(r, 9).comment = Comment(desc[fid], "Modelo")
    for hoja in wb.worksheets:
        hoja.sheet_properties.tabColor = VERDE if hoja.title in ("Resumen", "Entradas") else VERDE_CABECERA
        hoja.page_setup.orientation = "landscape"
        hoja.page_setup.paperSize = hoja.PAPERSIZE_A4
        hoja.sheet_properties.pageSetUpPr.fitToPage = True
        hoja.page_setup.fitToWidth = 1
        hoja.page_setup.fitToHeight = 0
    wb.calculation.fullCalcOnLoad = True
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    return ruta


if __name__ == "__main__":
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else SALIDA
    print(construir(destino))
