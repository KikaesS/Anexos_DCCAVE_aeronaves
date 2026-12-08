"""Pósteres del interior a partir de las imágenes de JoJo aportadas por la usuaria.

Ejecución (Python con Pillow, fuera de Blender), antes del montaje:
    python 04_Modelo_CAD/codigo/cad/posteres_jojo.py

Entrada:  04_Modelo_CAD/modelos/interior/texturas_decoracion/posteres_origen/<NN>_<nombre>.<ext>
Salida:   04_Modelo_CAD/modelos/interior/texturas_decoracion/Deco_Poster_<NN>_<nombre>.png, vertical (600 × 900 px,
          póster de 0.50 × 0.75 m) o apaisado (900 × 600 px, 0.90 × 0.60 m) según la proporción.

Las imágenes son ilustraciones con derechos de autor (Araki, Shueisha, David Production y editoriales);
el modelo que las contiene es de uso privado y no se redistribuye.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

from pathlib import Path

from PIL import Image

RAIZ = _RP("")
ORIGEN = RAIZ / "04_Modelo_CAD/modelos/interior/texturas_decoracion/posteres_origen"
SALIDA = RAIZ / "04_Modelo_CAD/modelos/interior/texturas_decoracion"
VERTICAL = (600, 900)                                  # ancho, alto (px)
APAISADO = (900, 600)
TOLERANCIA = 0.12                                      # diferencia relativa de proporción que se recorta
FONDO = (8, 8, 10)                                     # paspartú negro cuando la imagen no se recorta
EXTENSIONES = {".png", ".jpg", ".jpeg", ".webp"}


def formato(ancho: int, alto: int) -> tuple[int, int]:
    """Formato de salida: apaisado si la imagen es más ancha que alta."""
    return APAISADO if ancho > alto else VERTICAL


def encajar(img: Image.Image, tamano: tuple[int, int], tolerancia: float = TOLERANCIA) -> Image.Image:
    """Ajusta la imagen al tamaño de salida. Si su proporción difiere menos de `tolerancia` se recorta
    centrada (cubre todo el póster); si no, se encaja entera sobre un paspartú negro."""
    w, h = tamano
    r_img, r_out = img.width / img.height, w / h
    if abs(r_img / r_out - 1.0) <= tolerancia:
        k = max(w / img.width, h / img.height)
        img = img.resize((max(w, round(img.width * k)), max(h, round(img.height * k))), Image.LANCZOS)
        x0, y0 = (img.width - w) // 2, (img.height - h) // 2
        return img.crop((x0, y0, x0 + w, y0 + h))
    k = min(w / img.width, h / img.height)
    img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    out = Image.new("RGB", tamano, FONDO)
    out.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
    return out


def preparar(origen: Path = ORIGEN, salida: Path = SALIDA) -> list[Path]:
    """Convierte todas las imágenes de `origen` y devuelve las rutas escritas (orden alfabético)."""
    salida.mkdir(parents=True, exist_ok=True)
    for viejo in salida.glob("Deco_Poster_*.png"):
        viejo.unlink()
    rutas = []
    for f in sorted(p for p in origen.iterdir() if p.suffix.lower() in EXTENSIONES):
        img = Image.open(f).convert("RGB")
        ruta = salida / f"Deco_Poster_{f.stem}.png"
        encajar(img, formato(*img.size)).save(ruta)
        rutas.append(ruta)
    return rutas


def main() -> None:
    for r in preparar():
        print("póster", r.name, Image.open(r).size)


if __name__ == "__main__":
    main()
