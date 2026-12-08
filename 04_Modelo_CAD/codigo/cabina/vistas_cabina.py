"""Vistas en perspectiva del modelo CAD de cabina para la memoria (capítulo 11).

Define las cámaras de las vistas interiores y de la vista exterior en coordenadas del
documento (estación s desde el morro, u con estribor positivo, altura sobre el suelo de la
cubierta) y las pasa a coordenadas de mundo del CAD. No depende de Blender: el render lo
hace render_vistas_cabina.py y la composición de la lámina, figura_vistas().
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "cad"))

import af1_montaje as am  # noqa: E402

SALIDA = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "vistas"
FIGURAS = RAIZ / "01_Memoria" / "figuras" / "11_fuselaje"
EDITABLES = RAIZ / "04_Editables" / "propuesta_cabina"

# Suelo de cada cubierta en z de mundo (m), como en render_planos_realistas
Z_SUELO = {"superior": 2.85, "principal": 0.275, "inferior": -1.80}
ALTURA_OJO = 1.60                     # m sobre el suelo, de pie
ALTURA_SENTADO = 1.20                 # m sobre el suelo, sentado


@dataclass(frozen=True)
class Vista:
    clave: str
    titulo: str
    cubierta: str
    camara: tuple[float, float, float]     # (s, u, altura sobre el suelo)
    objetivo: tuple[float, float, float]
    focal_mm: float = 24.0
    sala: tuple[float, float] | None = None  # tramo (s0, s1) que se ilumina
    altura_luz: float | None = None          # altura de la luz de techo si no es la de la cubierta
    luz_puntual: tuple[float, float, float] | None = None  # luz propia de un recinto cerrado


# Cámaras a la altura de los ojos, en un extremo de cada sala y mirando hacia el otro.
# Focal de 20-24 mm (equivalente a 35 mm) para no deformar las salas; 18 mm solo en los
# espacios de menos de 2 m de fondo (aseo, cabina de vuelo).
VISTAS: tuple[Vista, ...] = (
    # Cubierta superior
    Vista("cabina_vuelo", "Cabina de vuelo", "superior",
          (7.95, 0.0, 1.35), (4.6, 0.0, 1.15), focal_mm=18.0, sala=(4.5, 8.0),
          altura_luz=1.55),
    Vista("descanso_tripulacion", "Descanso de la tripulación", "superior",
          (10.45, 0.0, 1.40), (8.2, 0.25, 0.70), focal_mm=18.0, sala=(8.0, 10.6)),
    Vista("comunicaciones", "Centro de comunicaciones", "superior",
          (20.6, 0.9, 1.50), (11.5, -0.4, 0.70), focal_mm=22.0, sala=(10.6, 21.0)),
    # Cubierta principal
    Vista("suite", "Suite presidencial", "principal",
          (7.2, -0.3, ALTURA_OJO), (2.4, 0.7, 0.70), focal_mm=20.0, sala=(2.0, 8.9)),
    Vista("aseo_suite", "Aseo de la suite", "principal",
          (8.71, -1.85, ALTURA_OJO), (7.52, -0.75, 1.00), focal_mm=16.0, sala=(7.3, 8.8),
          luz_puntual=(8.11, -1.3, 1.90)),
    Vista("despacho", "Despacho presidencial", "principal",
          (15.2, -1.8, ALTURA_OJO), (10.4, 0.7, 0.75), focal_mm=20.0, sala=(10.1, 15.4)),
    Vista("conferencias", "Sala de conferencias", "principal",
          (20.7, -1.7, ALTURA_OJO), (15.7, 0.8, 0.80), focal_mm=20.0, sala=(15.4, 21.0)),
    Vista("estado_mayor", "Estado mayor", "principal",
          (33.8, 1.8, ALTURA_OJO), (25.0, -0.9, 0.75), focal_mm=24.0, sala=(23.5, 34.1)),
    Vista("medica", "Unidad médica", "principal",
          (40.15, -0.9, ALTURA_OJO), (37.6, 0.7, 0.60), focal_mm=18.0, sala=(37.5, 40.3)),
    Vista("seguridad", "Servicio Secreto", "principal",
          (45.5, -1.8, ALTURA_OJO), (40.6, 0.8, 0.80), focal_mm=22.0, sala=(40.3, 45.7)),
    Vista("cocina_central", "Cocina central y aseos", "principal",
          (45.8, -1.9, ALTURA_OJO), (48.0, 0.6, 1.00), focal_mm=18.0, sala=(45.7, 48.3)),
    Vista("descanso_relevo", "Descanso de relevo", "principal",
          (54.3, 1.8, ALTURA_OJO), (48.6, -0.8, 0.80), focal_mm=22.0, sala=(48.3, 54.5)),
    Vista("literas_relevo", "Literas de relevo", "superior",
          (54.2, 0.0, 0.75), (49.5, 0.0, 0.35), focal_mm=18.0, sala=(48.6, 54.6),
          altura_luz=1.05),
    Vista("prensa", "Prensa y acompañantes", "principal",
          (60.0, 1.8, ALTURA_OJO), (55.0, -0.8, 0.80), focal_mm=22.0, sala=(54.5, 60.2)),
    # Cubierta inferior
    Vista("bodega_c3", "Bodega de equipos C3", "inferior",
          (23.0, 0.0, 1.10), (14.0, 0.0, 0.60), focal_mm=20.0, sala=(13.6, 23.3)),
)

# Vista exterior: tres cuartos delantero por babor, desde el suelo (u < 0 es babor)
EXTERIOR = Vista("exterior", "Exterior", "principal",
                 (-6.0, -50.0, 3.0), (29.5, -4.0, 1.2), focal_mm=22.5)


def a_mundo(s: float, u: float, h: float, cubierta: str) -> np.ndarray:
    """Punto del documento (s, u, h) en coordenadas de mundo del CAD."""
    x = am.X_PROA_MUNDO - float(am.doc_a_base(s))
    return np.array([x, -u, Z_SUELO[cubierta] + h])


def camara_mundo(v: Vista) -> tuple[np.ndarray, np.ndarray]:
    return a_mundo(*v.camara, v.cubierta), a_mundo(*v.objetivo, v.cubierta)


def figura_vistas(destino_png: Path | None = None, destino_svg: Path | None = None,
                  ancho_mm: float = 160.0, columnas: int = 3) -> tuple[Path, Path]:
    """Lámina con las vistas interiores en cuadrícula y su rótulo bajo cada una."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import lamina_propuesta as lp

    lp.estilo()
    destino_png = destino_png or FIGURAS / "fig_4_vistas_interiores.png"
    destino_svg = destino_svg or EDITABLES / "fig_4_vistas_interiores.svg"
    imgs = [plt.imread(SALIDA / f"{v.clave}.png") for v in VISTAS]
    filas = int(np.ceil(len(VISTAS) / columnas))
    alto_img, ancho_img = imgs[0].shape[:2]
    hueco, rotulo = 2.0, 4.0                                   # mm
    w = (ancho_mm - (columnas - 1) * hueco) / columnas
    h = w * alto_img / ancho_img
    alto_mm = filas * (h + rotulo) + (filas - 1) * hueco
    fig = plt.figure(figsize=(ancho_mm / 25.4, alto_mm / 25.4))
    letras = "abcdefghijklmnopqrstuvwxyz"
    for k, (v, img) in enumerate(zip(VISTAS, imgs)):
        f, c = divmod(k, columnas)
        x0 = c * (w + hueco)
        y0 = alto_mm - f * (h + rotulo + hueco) - h
        ax = fig.add_axes((x0 / ancho_mm, y0 / alto_mm, w / ancho_mm, h / alto_mm),
                          gid=f"Vista/{v.clave}")
        ax.imshow(img, interpolation="lanczos")
        ax.axis("off")
        fig.text((x0 + 0.5 * w) / ancho_mm, (y0 - 1.0) / alto_mm, f"({letras[k]}) {v.titulo}",
                 ha="center", va="top", fontsize=lp.FS_MIN + 1)
    destino_png.parent.mkdir(parents=True, exist_ok=True)
    destino_svg.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino_png, dpi=400)
    fig.savefig(destino_svg)
    plt.close(fig)
    return destino_png, destino_svg


def copiar_vistas(destinos: tuple[Path, ...] | None = None) -> list[Path]:
    """Copia el render de cada sala, con su clave como nombre, a la memoria y a editables."""
    import shutil

    destinos = destinos or (FIGURAS / "vistas_interiores", EDITABLES / "vistas_interiores")
    copias = []
    for carpeta in destinos:
        carpeta.mkdir(parents=True, exist_ok=True)
        for k, v in enumerate(VISTAS, start=1):
            copias.append(Path(shutil.copy2(SALIDA / f"{v.clave}.png",
                                            carpeta / f"{k:02d}_{v.clave}.png")))
    return copias


MARGEN_EXTERIOR = 0.02                    # fracción del ancho alrededor del avión


def figura_exterior(destino_png: Path | None = None) -> Path:
    """Vista exterior sin fondo ni sombra, recortada a la silueta del avión."""
    from PIL import Image

    destino_png = destino_png or FIGURAS / "fig_6_exterior.png"
    im = Image.open(SALIDA / "exterior.png").convert("RGBA")
    x0, y0, x1, y1 = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    m = round(MARGEN_EXTERIOR * im.width)
    im.crop((max(x0 - m, 0), max(y0 - m, 0), min(x1 + m, im.width), min(y1 + m, im.height))
            ).save(destino_png)
    return destino_png


if __name__ == "__main__":
    print(*figura_vistas(), *copiar_vistas(), figura_exterior(), sep=chr(10))
