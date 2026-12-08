"""Figura de exposición a las amenazas por fase, en SVG editable.

Reproduce el diseño de la versión retocada en Affinity: perfil esquemático arriba, matriz
de exposición abajo, leyenda a la izquierda y las dos componentes del HEMP agrupadas. Los
datos (fases, amenazas y niveles) se toman de fig_amenazas_fases para que ambas versiones
no se contradigan.

Uso:
    python 00_Comun/codigo/figuras/fig_amenazas_editable.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

import fig_amenazas_fases as datos
import svg_util as su
from estilo import GRIS_CLARO, GRIS_OSCURO, GRIS_TEXTO, VERDE, VERDE_OSCURO, ruta_salida

ANCHO, ALTO = 1000, 340
X_TABLA = 260.0                  # inicio de las columnas de fase
W_FASE = (ANCHO - 10 - X_TABLA) / len(datos.FASES)
Y_GRAF_SUP, Y_GRAF_INF = 15.0, 128.0
Z_MAX_KM = 14.0
Y_CABECERA, H_CABECERA = 128.0, 42.0
H_FILA = 27.0
X_GRUPO = 0.0                    # columna del rótulo de grupo (HEMP)
W_GRUPO = 62.0

# Colores de la versión de Affinity: baja, media y alta
COLORES = {0: "#ffffff", 1: "#c9e7c0", 2: "#e6ebb8", 3: "#ebb9bc"}
NOMBRES_NIVEL = {1: "Amenaza baja", 2: "Amenaza media", 3: "Amenaza alta"}

# Rótulos de fila: (grupo, rótulo). Las filas consecutivas con el mismo grupo se agrupan.
ROTULOS: tuple[tuple[str | None, str], ...] = (
    (None, "Ataque contra la base de operaciones"),
    (None, "MANPADS"),
    ("HEMP", "Componentes E1 y E2"),
    ("HEMP", "E3 y pérdida de infraestructura"),
    (None, "Ciberataques y guerra electrónica"),
    (None, "Sabotaje y espionaje en tierra"),
)


def _x_fase(x: float) -> float:
    return X_TABLA + x * W_FASE


def _y_alt(z_km: float) -> float:
    return Y_GRAF_INF - z_km / Z_MAX_KM * (Y_GRAF_INF - Y_GRAF_SUP)


def _grafica() -> str:
    partes = []
    for k in range(len(datos.FASES) + 1):
        x = _x_fase(k)
        partes.append(su.polilinea(((x, Y_GRAF_SUP), (x, Y_GRAF_INF)), GRIS_CLARO, 0.6))
    for z in (0, 6, 12):
        y = _y_alt(z)
        partes.append(su.polilinea(((X_TABLA - 5, y), (X_TABLA, y)), GRIS_OSCURO, 0.8))
        partes.append(su.texto(str(z), X_TABLA - 9, y + 4, 11, GRIS_OSCURO, "end"))
    partes.append(su.polilinea(((X_TABLA, Y_GRAF_SUP), (X_TABLA, Y_GRAF_INF)), GRIS_OSCURO, 0.8))
    partes.append(su.texto("Altitud (km)", X_TABLA - 32, (Y_GRAF_SUP + Y_GRAF_INF) / 2, 11,
                           GRIS_OSCURO, rotacion=-90))
    y_m = _y_alt(datos.ALCANCE_MANPADS_KM)
    partes.append(su.polilinea(((X_TABLA, y_m), (ANCHO - 10, y_m)), GRIS_TEXTO, 0.8, "4 3"))
    perfil = tuple((_x_fase(x), _y_alt(z)) for x, z in zip(datos.PERFIL_X, datos.PERFIL_Z))
    partes.append(su.polilinea(perfil, "#000000", 1.6))
    cx, cy = _x_fase(4.56), _y_alt(10.0)
    partes.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{0.26 * W_FASE:.1f}" ry="6" '
                  f'fill="none" stroke="{VERDE_OSCURO}" stroke-width="0.8"/>')
    return f'<g id="perfil">{"".join(partes)}</g>'


def _cabecera() -> str:
    partes = []
    for k, fase in enumerate(datos.FASES):
        x = _x_fase(k)
        partes.append(f'<rect x="{x:.1f}" y="{Y_CABECERA}" width="{W_FASE:.1f}" '
                      f'height="{H_CABECERA}" fill="#ffffff" stroke="{GRIS_OSCURO}" stroke-width="0.6"/>')
        partes.append(su.texto_centrado(tuple(fase.split("\n")), x + W_FASE / 2,
                                        Y_CABECERA + H_CABECERA / 2, 11, "#000000"))
    return f'<g id="fases">{"".join(partes)}</g>'


def _matriz() -> str:
    y0 = Y_CABECERA + H_CABECERA
    filas = []
    for i, (grupo, rotulo) in enumerate(ROTULOS):
        y = y0 + i * H_FILA
        celdas = []
        x_rot = X_GRUPO + W_GRUPO if grupo else X_GRUPO
        celdas.append(f'<rect x="{x_rot:.1f}" y="{y:.1f}" width="{X_TABLA - x_rot:.1f}" '
                      f'height="{H_FILA}" fill="#ffffff" stroke="{GRIS_OSCURO}" stroke-width="0.6"/>')
        celdas.append(su.texto(rotulo, x_rot + 5, y + H_FILA / 2 + 4, 11, "#000000",
                               "start", negrita=grupo is None))
        for j, nivel in enumerate(datos.EXPOSICION[i]):
            celdas.append(f'<rect x="{_x_fase(j):.1f}" y="{y:.1f}" width="{W_FASE:.1f}" '
                          f'height="{H_FILA}" fill="{COLORES[int(nivel)]}" stroke="{GRIS_OSCURO}" '
                          f'stroke-width="0.6"/>')
        filas.append(f'<g id="fila_{i + 1}">{"".join(celdas)}</g>')
    # Rótulos de grupo (filas consecutivas con el mismo grupo)
    grupos = []
    i = 0
    while i < len(ROTULOS):
        g = ROTULOS[i][0]
        if g is None:
            i += 1
            continue
        n = 1
        while i + n < len(ROTULOS) and ROTULOS[i + n][0] == g:
            n += 1
        y = y0 + i * H_FILA
        grupos.append(f'<g id="grupo_{g}"><rect x="{X_GRUPO}" y="{y:.1f}" width="{W_GRUPO}" '
                      f'height="{n * H_FILA}" fill="#ffffff" stroke="{GRIS_OSCURO}" stroke-width="0.6"/>'
                      f'{su.texto_centrado(g, X_GRUPO + W_GRUPO / 2, y + n * H_FILA / 2, 13, "#000000", negrita=True)}</g>')
        i += n
    return f'<g id="matriz">{"".join(filas)}{"".join(grupos)}</g>'


def _leyenda() -> str:
    partes = []
    for k, nivel in enumerate((1, 2, 3)):
        y = 35 + k * 22
        partes.append(f'<rect x="15" y="{y}" width="26" height="14" fill="{COLORES[nivel]}"/>')
        partes.append(su.texto(NOMBRES_NIVEL[nivel], 50, y + 11, 11, "#000000", "start"))
    return f'<g id="leyenda">{"".join(partes)}</g>'


def construir_svg() -> str:
    assert len(ROTULOS) == len(datos.AMENAZAS) == datos.EXPOSICION.shape[0]
    return su.documento(ANCHO, ALTO, _grafica() + _cabecera() + _matriz() + _leyenda())


def generar(salida: Path | None = None) -> Path:
    salida = salida or ruta_salida("3_contexto_geopolitico", "amenazas_fases.svg")
    salida.write_text(construir_svg(), encoding="utf-8")
    return salida


if __name__ == "__main__":
    print(f"Figura generada: {generar()}")
