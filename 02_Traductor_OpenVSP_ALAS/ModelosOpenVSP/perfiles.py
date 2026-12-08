"""Perfiles del ala: familia NASA SC(2) y mezclas por estación.

Coordenadas de NASA TP-2969 [harris1990_tp2969], tal como las distribuye la base
de datos de AeroSandbox (UIUC). Se copian a perfiles/ para que el modelo sea
autocontenido. La ley de perfiles reproduce la de 03_Simulaciones_ALAS/codigo/aerodinamica_747/
geometria_747.py (HIPÓTESIS H6): SC(2)-0712 hasta el costado del fuselaje,
SC(2)-0710 en el quiebro y mezcla al 50 % de SC(2)-0610 y SC(2)-0606
(t/c ≈ 8 %) en la punta, con transición lineal entre estaciones.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

RUTA = Path(__file__).resolve().parent / "perfiles"
BASE = ("sc20712", "sc20710", "sc20610", "sc20606")
Y_COSTADO = 3.25    # semianchura del fuselaje, ACAP 2-5
Y_QUIEBRO = 14.08   # geometria_747.DatosAla.y_quiebro


def copiar_base() -> None:
    """Copia los perfiles SC(2) desde la base de datos de AeroSandbox."""
    RUTA.mkdir(exist_ok=True)
    faltan = [n for n in BASE if not (RUTA / f"{n}.dat").exists()]
    if not faltan:
        return
    import aerosandbox
    origen = Path(aerosandbox.__file__).parent / "geometry" / "airfoil" / "airfoil_database"
    for n in faltan:
        shutil.copy(origen / f"{n}.dat", RUTA / f"{n}.dat")


def leer(nombre: str) -> tuple[np.ndarray, np.ndarray]:
    """Extradós e intradós (x creciente) de un perfil en formato Selig o Lednicer."""
    copiar_base()
    filas = []
    for linea in (RUTA / f"{nombre}.dat").read_text().splitlines()[1:]:
        try:
            filas.append([float(v) for v in linea.split()[:2]])
        except ValueError:
            continue
    p = np.array([f for f in filas if len(f) == 2])
    i_ba = int(np.argmin(p[:, 0]))
    a, b = p[: i_ba + 1][::-1], p[i_ba:]
    ext, intr = (a, b) if a[:, 1].mean() > b[:, 1].mean() else (b, a)
    return ext, intr


def mezclar(pesos: dict[str, float], n: int = 81) -> np.ndarray:
    """Combinación lineal de perfiles en distribución coseno; contorno Selig."""
    x = 0.5 * (1 - np.cos(np.linspace(0, np.pi, n)))
    ye = np.zeros(n)
    yi = np.zeros(n)
    for nombre, w in pesos.items():
        ext, intr = leer(nombre)
        ye += w * np.interp(x, ext[:, 0], ext[:, 1])
        yi += w * np.interp(x, intr[:, 0], intr[:, 1])
    return np.r_[np.c_[x[::-1], ye[::-1]], np.c_[x[1:], yi[1:]]]


def pesos_estacion(y: float, y_punta: float) -> dict[str, float]:
    """Pesos de los perfiles base en la estación y (m)."""
    punta = {"sc20610": 0.5, "sc20606": 0.5}
    if y <= Y_COSTADO:
        return {"sc20712": 1.0}
    if y <= Y_QUIEBRO:
        f = (y - Y_COSTADO) / (Y_QUIEBRO - Y_COSTADO)
        return {"sc20712": 1 - f, "sc20710": f}
    f = min((y - Y_QUIEBRO) / (y_punta - Y_QUIEBRO), 1.0)
    pesos = {"sc20710": 1 - f}
    for k, w in punta.items():
        pesos[k] = f * w
    return pesos


def escribir_estacion(y: float, y_punta: float) -> Path:
    """Escribe el perfil de la estación y devuelve su ruta."""
    copiar_base()
    ruta = RUTA / f"ala_y{y:06.3f}.dat"
    pesos = pesos_estacion(y, y_punta)
    p = mezclar(pesos)
    cabecera = "747-8I y = %.3f m: " % y + " + ".join(f"{w:.3f} {k}" for k, w in pesos.items())
    ruta.write_text(cabecera + "\n" + "\n".join(f"{a:.6f} {b:.6f}" for a, b in p) + "\n")
    return ruta


def espesor_relativo(p: np.ndarray) -> float:
    n = (len(p) + 1) // 2
    ext = p[:n][::-1]
    intr = p[n - 1:]
    return float(np.max(ext[:, 1] - np.interp(ext[:, 0], intr[:, 0], intr[:, 1])))
