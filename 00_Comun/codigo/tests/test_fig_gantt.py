"""Pruebas de la figura del diagrama de Gantt."""
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402
import sys
from pathlib import Path

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
import fig_gantt as fg  # noqa: E402


def test_filas_con_fechas_y_fases_que_abarcan_sus_tareas():
    filas = fg.leer()
    assert all(f.inicio and f.fin and f.inicio <= f.fin for f in filas)
    fase = next(f for f in filas if f.tipo == "Fase" and f.codigo == "2")
    tareas = [f for f in filas if f.codigo.startswith("2.")]
    assert (fase.inicio, fase.fin) == (min(t.inicio for t in tareas), max(t.fin for t in tareas))


def test_escribe_la_figura(tmp_path):
    salida = tmp_path / "gantt.svg"
    fg.figura(fg.leer(), salida)
    assert salida.stat().st_size > 10_000
