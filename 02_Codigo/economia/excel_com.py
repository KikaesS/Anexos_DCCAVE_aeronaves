"""Recalcula un libro con Excel (COM) y comprueba que no haya errores de fórmula."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

ERRORES = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!")


def recalcular(ruta: Path, pdf: Path | None = None) -> None:
    """Abre el libro en Excel, fuerza el cálculo completo y guarda los valores.

    Si se indica `pdf`, exporta además el libro completo a PDF para revisarlo.
    """
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    xl = win32com.client.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    try:
        wb = xl.Workbooks.Open(str(Path(ruta).resolve()))
        xl.CalculateFull()
        wb.Save()
        if pdf is not None:
            wb.ExportAsFixedFormat(0, str(Path(pdf).resolve()))
        wb.Close(SaveChanges=False)
    finally:
        xl.Quit()
        pythoncom.CoUninitialize()


def errores(ruta: Path) -> list[tuple[str, str, str]]:
    """Devuelve (hoja, celda, error) de las celdas con error tras recalcular."""
    wb = load_workbook(ruta, data_only=True)
    return [(ws.title, c.coordinate, c.value) for ws in wb.worksheets for fila in ws.iter_rows()
            for c in fila if isinstance(c.value, str) and c.value in ERRORES]


def valores(ruta: Path, nombres: list[str]) -> dict[str, float]:
    """Lee el valor calculado de los nombres definidos indicados."""
    wb = load_workbook(ruta, data_only=True)
    salida = {}
    for n in nombres:
        dest = list(wb.defined_names[n].destinations)[0]
        salida[n] = wb[dest[0]][dest[1].replace("$", "")].value
    return salida
