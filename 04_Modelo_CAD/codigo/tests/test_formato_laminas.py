"""Pruebas del formato de las láminas para la memoria: tipografía, cuerpo mínimo y banda."""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from pathlib import Path

import pytest

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cabina"))

VISTAS = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "render" / "vistas.json"
pytestmark = pytest.mark.skipif(not VISTAS.exists(), reason="faltan las vistas del CAD")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

lp = pytest.importorskip("lamina_propuesta")


def test_texto_ajustado_respeta_espacio_fijo_y_guiones():
    nota = "Anchura útil 5.66 m " + "(RF-09: ≥ 5.5 m).".replace(" ", lp.ESPACIO_FIJO)
    t = lp.texto_ajustado(nota, 25.0, lp.FS_MIN)
    assert lp.ESPACIO_FIJO not in t
    assert "RF-\n" not in t
    assert "(RF-09: ≥ 5.5 m)." in t.replace("\n", " ")


@pytest.mark.parametrize("nombre", ["lamina_plantas", "lamina_secciones", "lamina_diagramas"])
def test_cuerpo_minimo_y_tipografia(nombre):
    lp.estilo()
    fig = getattr(lp, nombre)()
    try:
        textos = [t for ax in fig.axes for t in ax.texts if t.get_text().strip()]
        assert textos
        assert min(t.get_fontsize() for t in textos) >= lp.FS_MIN
        assert {t.get_fontname() for t in textos} == {lp.FUENTE}
        assert any(lp.SIGLAS_ASIGNATURA in t.get_text() for t in textos)
        tam = tuple(fig.get_size_inches() * 25.4)
        assert tam == pytest.approx(lp.A4) or tam == pytest.approx(lp.A4_VERTICAL)
    finally:
        plt.close(fig)


@pytest.mark.parametrize("nombre", ["lamina_plantas", "lamina_secciones", "lamina_diagramas",
                                    "figura_axonometrias"])
def test_figura_sin_banda_cabe_en_el_bloque_de_texto(nombre, monkeypatch):
    monkeypatch.setattr(lp, "FIGURA", True)
    lp.estilo()
    fig = getattr(lp, nombre)()
    try:
        w, h = fig.get_size_inches() * 25.4
        vertical = h > w
        # Bloque de texto de la memoria: 155 x 247 mm (vertical) o 242 x 160 mm (apaisado)
        assert w <= (155.0 if vertical else 242.0) + 1e-6
        assert h <= (247.0 if vertical else 160.0) - 10.0      # sitio para el pie
        textos = [t for ax in fig.axes for t in ax.texts if t.get_text().strip()]
        assert textos
        assert min(t.get_fontsize() for t in textos) >= lp.FS_MIN
        assert not any(lp.SIGLAS_ASIGNATURA in t.get_text() for t in textos)
        assert not any("lámina" in t.get_text().lower() for t in textos)
    finally:
        plt.close(fig)
