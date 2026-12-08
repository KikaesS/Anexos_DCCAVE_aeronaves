"""Pruebas del generador del diagrama de Gantt (00_Comun/codigo/planificacion/generar_gantt.py).

Ejecución desde la raíz del proyecto:
    python -m unittest discover -s 00_Comun/codigo/tests -v
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(_RP("02_Codigo") / "planificacion"))

import generar_gantt as gg  # noqa: E402


class TestPlan(unittest.TestCase):
    """Coherencia de los datos de la planificación."""

    def test_dates_inside_planning_window(self) -> None:
        for item in gg.PLAN:
            if item.kind == "Fase":
                continue
            with self.subTest(item=item.code):
                self.assertGreaterEqual(item.start, gg.START)
                self.assertLessEqual(item.end, gg.END)
                self.assertLessEqual(item.start, item.end)

    def test_milestones_last_one_day(self) -> None:
        for item in gg.PLAN:
            if item.kind == "Hito":
                self.assertEqual(item.start, item.end, item.code)

    def test_phases_have_no_dates_and_children(self) -> None:
        for k, item in enumerate(gg.PLAN):
            if item.kind == "Fase":
                self.assertIsNone(item.start)
                self.assertIsNone(item.end)
                self.assertLess(k + 1, len(gg.PLAN))
                self.assertNotEqual(gg.PLAN[k + 1].kind, "Fase", item.code)

    def test_first_item_is_phase(self) -> None:
        self.assertEqual(gg.PLAN[0].kind, "Fase")

    def test_delivery_milestone_on_deadline(self) -> None:
        self.assertEqual(gg.PLAN[-1].kind, "Hito")
        self.assertEqual(gg.PLAN[-1].end, dt.date(2026, 12, 4))

    def test_kinds_are_valid(self) -> None:
        valid = {"Fase", "Tarea", "Ampliación", "Hito"}
        for item in gg.PLAN:
            self.assertIn(item.kind, valid, item.code)


class TestWorkbook(unittest.TestCase):
    """Estructura del libro generado."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.path = gg.build(Path(cls._tmp.name) / "gantt.xlsx")
        cls.ws = load_workbook(cls.path).active

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_file_written(self) -> None:
        self.assertTrue(self.path.exists())

    def test_timeline_chained_from_start(self) -> None:
        first = self.ws.cell(row=gg.ROW_DAY, column=gg.FIRST_DAY_COL).value
        self.assertEqual(first, "=$D$4")
        for i in range(1, gg.N_DAYS):
            col = gg.FIRST_DAY_COL + i
            prev = get_column_letter(col - 1)
            self.assertEqual(self.ws.cell(row=gg.ROW_DAY, column=col).value,
                             f"={prev}{gg.ROW_DAY}+1")
        after = self.ws.cell(row=gg.ROW_DAY, column=gg.FIRST_DAY_COL + gg.N_DAYS).value
        self.assertIsNone(after)

    def test_start_date_cell(self) -> None:
        value = self.ws["D4"].value
        self.assertEqual(value.date() if isinstance(value, dt.datetime) else value, gg.START)

    def test_phase_formulas_span_their_children(self) -> None:
        rows = {gg.FIRST_TASK_ROW + k: item for k, item in enumerate(gg.PLAN)}
        phase_rows = [r for r, it in rows.items() if it.kind == "Fase"]
        bounds = phase_rows[1:] + [gg.FIRST_TASK_ROW + len(gg.PLAN)]
        for r, nxt in zip(phase_rows, bounds):
            r0, r1 = r + 1, nxt - 1
            with self.subTest(row=r):
                self.assertEqual(self.ws[f"D{r}"].value, f"=MIN(D{r0}:D{r1})")
                self.assertEqual(self.ws[f"E{r}"].value, f"=MAX(E{r0}:E{r1})")

    def test_task_rows_hold_plan_dates(self) -> None:
        for k, item in enumerate(gg.PLAN):
            if item.kind == "Fase":
                continue
            r = gg.FIRST_TASK_ROW + k
            start = self.ws[f"D{r}"].value
            end = self.ws[f"E{r}"].value
            with self.subTest(item=item.code):
                self.assertEqual(start.date(), item.start)
                self.assertEqual(end.date(), item.end)

    def test_milestone_markers(self) -> None:
        for k, item in enumerate(gg.PLAN):
            if item.kind != "Hito":
                continue
            r = gg.FIRST_TASK_ROW + k
            letter = get_column_letter(gg.FIRST_DAY_COL)
            self.assertEqual(self.ws.cell(row=r, column=gg.FIRST_DAY_COL).value,
                             f'=IF({letter}${gg.ROW_DAY}=$E{r},"◆","")')

    def test_conditional_formatting_rules(self) -> None:
        last_row = gg.FIRST_TASK_ROW + len(gg.PLAN) - 1
        last_col = get_column_letter(gg.FIRST_DAY_COL + gg.N_DAYS - 1)
        grid = f"{get_column_letter(gg.FIRST_DAY_COL)}{gg.FIRST_TASK_ROW}:{last_col}{last_row}"
        ranges = {str(cf.sqref): len(cf.rules) for cf in self.ws.conditional_formatting}
        self.assertEqual(ranges.get(grid), 6)

    def test_font_is_document_font(self) -> None:
        self.assertEqual(self.ws["A1"].font.name, gg.FONT)
        self.assertEqual(self.ws["B10"].font.name, gg.FONT)


if __name__ == "__main__":
    unittest.main()
