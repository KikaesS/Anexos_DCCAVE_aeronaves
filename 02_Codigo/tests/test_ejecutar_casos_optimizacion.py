"""Pruebas del ejecutor de los casos de optimización (sin lanzar ALAS)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vsp3_a_alas"))
import ejecutar_casos_optimizacion as ej  # noqa: E402


def test_destino_de_cada_avion():
    c747 = ej.CASOS / "747_8I" / "B-747-8i_MD1_opt_masa_despegue.json"
    craymer = ej.CASOS / "Raymer" / "Raymer_MD1_analisis.json"
    assert ej.carpeta_resultados(c747) == (
        ej.RAIZ / "03_Resultados/ALAS_747_8i" / f"{ej.FECHA}_MD1_opt_masa_despegue")
    assert ej.carpeta_resultados(craymer) == ej.CASOS / "Raymer" / "Raymer_MD1_analisis"


def test_analisis_antes_que_optimizaciones():
    nombres = ["Raymer/Raymer_MD1_opt_masa_despegue.json", "747_8I/B-747-8i_MD1_analisis.json",
               "Raymer/Raymer_MD1_analisis.json", "747_8I/B-747-8i_MD1_opt_combustible_bloque.json"]
    ordenados = [p.stem for p in ej.orden([ej.CASOS / n for n in nombres])]
    assert ordenados[:2] == ["B-747-8i_MD1_analisis", "Raymer_MD1_analisis"]
    assert all("_opt_" in n for n in ordenados[2:])
