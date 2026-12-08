"""Diagrama de Gantt de la memoria a partir de 04_Editables/Planificacion_Gantt.xlsx.

Lee la primera hoja del libro (tareas con fechas de inicio y fin) y escribe
01_Memoria/figuras/2_objetivos/gantt.svg. Uso: python 00_Comun/codigo/figuras/fig_gantt.py
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from estilo import (ANCHO_TEXTO_IN, GRIS_CLARO, GRIS_OSCURO, PROJECT_ROOT, VERDE,  # noqa: E402
                    VERDE_CLARO, VERDE_OSCURO, VERDE_TINTE, aplicar_estilo, ruta_salida)

LIBRO = PROJECT_ROOT / "04_Editables" / "Planificacion_Gantt.xlsx"
CURSIVA = {"First Order Sizing": r"$\it{First\ Order\ Sizing}$",
           "Matching chart": r"$\it{Matching\ chart}$",
           "Initial Sizing Method": r"$\it{Initial\ Sizing\ Method}$",
           "Scripts": r"$\it{Scripts}$"}


@dataclass
class Fila:
    codigo: str
    nombre: str
    tipo: str
    inicio: dt.date | None
    fin: dt.date | None


def leer(libro: Path = LIBRO) -> list[Fila]:
    """Tareas, hitos y fases; las fases abarcan sus tareas."""
    hoja = load_workbook(libro).worksheets[0]
    filas: list[Fila] = []
    for v in hoja.iter_rows(min_row=10, max_col=8, values_only=True):
        codigo, nombre, tipo = v[0], v[1], v[7]
        if codigo is None or tipo not in ("Fase", "Tarea", "Ampliación", "Hito"):
            continue
        ini, fin = (x.date() if isinstance(x, dt.datetime) else None for x in v[3:5])
        nombre = nombre.replace(" (si da tiempo)", "").replace("Mínimo de la rúbrica", "Diseño mínimo")
        filas.append(Fila(str(codigo), nombre, tipo, ini, fin))
    for i, f in enumerate(filas):
        if f.tipo == "Fase":
            hijas = []
            for g in filas[i + 1:]:
                if g.tipo == "Fase":
                    break
                if g.tipo != "Hito":
                    hijas.append(g)
            f.inicio, f.fin = min(g.inicio for g in hijas), max(g.fin for g in hijas)
    return filas


def simplificar(filas: list[Fila]) -> list[Fila]:
    """Omite las tareas de la fase 0, que no figuran en la tabla de objetivos."""
    return [f for f in filas if not f.codigo.startswith("0.")]


def _rotulo(nombre: str) -> str:
    for a, b in CURSIVA.items():
        nombre = nombre.replace(a, b)
    return nombre


def figura(filas: list[Fila], salida: Path) -> None:
    """Gantt en forma de tabla: columnas Nº y actividad, y una columna por semana."""
    aplicar_estilo()
    filas = simplificar(filas)
    n = len(filas)
    lunes0 = min(f.inicio for f in filas)
    lunes0 -= dt.timedelta(days=lunes0.weekday())
    ultimo = max(f.fin for f in filas)
    semanas = (ultimo - lunes0).days // 7 + 1
    x0, x1 = mdates.date2num(lunes0), mdates.date2num(lunes0 + dt.timedelta(weeks=semanas))

    alto_fila, alto_cab, frac_texto = 0.19, 0.26, 0.40
    alto = alto_fila * n + alto_cab
    fig = plt.figure(figsize=(ANCHO_TEXTO_IN, alto + 0.3))
    ax = fig.add_axes((frac_texto, 0.3 / (alto + 0.3), 1 - frac_texto, alto / (alto + 0.3)))
    ax.set_xlim(x0, x1)
    ax.set_ylim(n - 0.5, -0.5 - alto_cab / alto_fila)
    ax.axis("off")
    filas_tr = ax.get_yaxis_transform()  # x en fracción de ejes, y en filas
    izq = -frac_texto / (1 - frac_texto)  # borde izquierdo de la tabla en fracción de ejes
    y_cab = -0.5 - alto_cab / alto_fila / 2
    fs = 7

    # Cabecera
    ax.text(izq + 0.01, y_cab, "Nº", transform=filas_tr, va="center", fontsize=fs)
    ax.text(izq + 0.075, y_cab, "Actividad", transform=filas_tr, va="center", fontsize=fs)
    for k in range(semanas):
        d = lunes0 + dt.timedelta(weeks=k)
        ax.text(mdates.date2num(d) + 3.5, y_cab, d.strftime("%d/%m"), ha="center", va="center",
                fontsize=6.5, color=GRIS_OSCURO)
        ax.plot([mdates.date2num(d)] * 2, [y_cab - alto_cab / alto_fila / 2, n - 0.5],
                color=GRIS_CLARO, lw=0.4, zorder=1)

    def regla(y: float, lw: float, color: str = GRIS_OSCURO) -> None:
        ax.plot([izq, 1], [y, y], transform=filas_tr, color=color, lw=lw, clip_on=False, zorder=2)

    regla(-0.5 - alto_cab / alto_fila, 1.0)
    regla(-0.5, 1.0)
    colores = {"Tarea": VERDE, "Ampliación": VERDE_CLARO}
    for i, f in enumerate(filas):
        if f.tipo == "Fase":
            ax.add_patch(plt.Rectangle((izq, i - 0.5), 1 - izq, 1, transform=filas_tr,
                                       color=VERDE_TINTE, clip_on=False, zorder=0, lw=0))
            if i > 0:
                regla(i - 0.5, 0.6)
        elif i > 0 and filas[i - 1].tipo != "Fase":
            regla(i - 0.5, 0.4, GRIS_CLARO)
        ax.text(izq + 0.01, i, f.codigo, transform=filas_tr, va="center", fontsize=fs)
        ax.text(izq + 0.075, i, _rotulo(f.nombre), transform=filas_tr, va="center", fontsize=fs)
        a = mdates.date2num(f.inicio)
        if f.tipo == "Hito":
            ax.plot(a + 0.5, i, "D", color=VERDE_OSCURO, ms=4.5, zorder=4)
        elif f.tipo == "Fase":
            ax.barh(i, mdates.date2num(f.fin) - a + 1, left=a, height=0.3, color=GRIS_OSCURO, zorder=3)
        else:
            ax.barh(i, mdates.date2num(f.fin) - a + 1, left=a, height=0.6, color=colores[f.tipo],
                    zorder=3)
    regla(n - 0.5, 1.0)

    tipos = [("Fase", GRIS_OSCURO), ("Tarea", VERDE), ("Ampliación", VERDE_CLARO)]
    # La ampliación solo figura en la leyenda si alguna tarea es de ese tipo.
    tipos = [(t, c) for t, c in tipos if t != "Ampliación" or any(f.tipo == t for f in filas)]
    manejadores = [plt.Rectangle((0, 0), 1, 1, color=c) for _, c in tipos]
    manejadores.append(plt.Line2D([], [], marker="D", color=VERDE_OSCURO, ls="", ms=4.5))
    fig.legend(manejadores, [t for t, _ in tipos] + ["Hito"], loc="lower center", ncol=len(manejadores),
               fontsize=fs, handlelength=1.2, columnspacing=1.5, bbox_to_anchor=(0.5, 0.0))
    fig.savefig(salida)
    plt.close(fig)


if __name__ == "__main__":
    figura(leer(), ruta_salida("2_objetivos", "gantt.svg"))
