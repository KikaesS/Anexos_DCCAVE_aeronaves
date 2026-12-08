"""Controlador directo de MSES 3.12 para secciones 2D.

Reproduce los formatos de entrada del controlador de ALAS (alas-aero/src/mses/deck.rs)
y se usa en los perfiles de los estabilizadores, que ALAS no analiza con MSES.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline

from .lectura import RAIZ

MSES = RAIZ / "Herramientas_externas/mses"
CATALOGO = RAIZ / "Herramientas_externas/ALAS/codigo_fuente_v1.4.0/alas/crates/alas-geom/data/selig.txt"


def leer_catalogo(ruta: Path = CATALOGO) -> dict[str, tuple[str, np.ndarray]]:
    """Nombre interno -> (descripción, coordenadas Selig)."""
    perfiles: dict[str, tuple[str, np.ndarray]] = {}
    for bloque in ruta.read_text(encoding="utf-8", errors="replace").split("@")[1:]:
        lineas = bloque.splitlines()
        pts = []
        for linea in lineas[2:]:
            p = linea.split()
            if len(p) == 2:
                try:
                    pts.append((float(p[0]), float(p[1])))
                except ValueError:
                    pass
        if len(pts) > 10:
            perfiles[lineas[0].strip()] = (lineas[1].strip(), np.array(pts))
    return perfiles


def repanelar(xy: np.ndarray, n: int = 80) -> np.ndarray:
    """Distribución de coseno por lado, del borde de salida superior al inferior."""
    ds = np.hypot(*np.diff(xy, axis=0).T)
    xy = xy[np.r_[True, ds > 1e-9]]
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    cx, cy = CubicSpline(s, xy[:, 0]), CubicSpline(s, xy[:, 1])
    fino = np.linspace(0, s[-1], 4000)
    s_ba = fino[np.argmin(cx(fino))]
    u = 0.5 * (1 - np.cos(np.linspace(0, np.pi, n)))
    t = np.r_[s_ba * u, s_ba + (s[-1] - s_ba) * u[1:]]
    return np.c_[cx(t), cy(t)]


def espesor(xy: np.ndarray) -> float:
    """Espesor relativo máximo."""
    i = int(np.argmin(xy[:, 0]))
    sup, inf = xy[: i + 1][::-1], xy[i:]
    x = np.linspace(0.02, 0.98, 400)
    return float(np.max(np.interp(x, sup[:, 0], sup[:, 1]) - np.interp(x, inf[:, 0], inf[:, 1])))


@dataclass
class Punto:
    alfa: float
    cl: float
    cd: float
    cm: float
    cdw: float


@dataclass
class Polar:
    perfil: str
    mach: float
    reynolds: float
    puntos: list[Punto] = field(default_factory=list)

    def columna(self, nombre: str) -> np.ndarray:
        return np.array([getattr(p, nombre) for p in self.puntos])


def _ejecutar(exe: str, entrada: str, carpeta: Path, limite: float = 60.0) -> str:
    entorno = dict(os.environ, MSES_OSMAP=str(MSES / "osmapDP.dat"))
    try:
        r = subprocess.run(
            [str(MSES / exe), "case"], input=entrada, capture_output=True, text=True,
            cwd=carpeta, env=entorno, timeout=limite, errors="replace",
        )
        return r.stdout
    except subprocess.TimeoutExpired:
        return ""


def _caso(mach: float, alfa: float, re_: float, ncrit: float) -> str:
    return (
        "3  4  5  7\n3  4  5  7\n"
        f"{mach}   0.0   {alfa} | MACHin  CLIFin  ALFAin\n"
        "3  2                             | ISMOM  IFFBC  [ DOUXin DOUYin SRCEin ]\n"
        f"{re_}  {ncrit}          | REYNin ACRIT [ KTRTYP ]\n"
        "1.0    1.0                   | XTR1 XTR2\n"
        "0.99  1.0                      | MCRIT  MUCON\n"
        "0    0                           | ISMOVE  ISPRES\n"
        "0    0                           | NMODN   NPOSN\n\n"
    )


def _malla(carpeta: Path, alfa: float) -> None:
    _ejecutar(
        "mset.exe",
        f"15\ncase\n7\nn 141\ne 0.4\ni 37\no 37\nx 0.85\n\n1\n{alfa}\n2\n\n3\n4\n0\n",
        carpeta, 30,
    )


def leer_polar(texto: str) -> list[Punto]:
    """Puntos de un polar.case de mpolar."""
    puntos: list[Punto] = []
    activo = False
    for linea in texto.splitlines():
        c = linea.split()
        if linea.strip().startswith("------"):
            activo = True
        elif activo and len(c) >= 6:
            try:
                a, cl, cd, cm, cdw = map(float, c[:5])
            except ValueError:
                continue
            if cd > 0:
                puntos.append(Punto(a, cl, cd, cm, cdw))
    return puntos


def leer_cp(texto: str) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """x/c y Cp de las capas límite volcadas por mplot, sin estela, por lado."""
    datos = []
    for linea in texto.splitlines():
        if linea.startswith("#"):
            continue
        c = linea.split()
        try:
            datos.append([float(c[0]), float(c[2]), float(c[4])])
        except (IndexError, ValueError):
            continue
    d = np.array(datos)
    cortes = [0, *(np.where(np.diff(d[:, 1]) < 0)[0] + 1), len(d)]
    xs, cps = [], []
    for a, b in zip(cortes[:-1], cortes[1:]):
        tramo = d[a:b]
        tramo = tramo[tramo[:, 0] <= 1.0005]
        xs.append(tramo[:, 0])
        cps.append(tramo[:, 2])
    return xs, cps


def _preparar(d: Path, nombre: str, xy: np.ndarray) -> None:
    (d / "blade.case").write_text(
        f"{nombre:<32}\n  -2.0    3.0    -2.5    3.5\n"
        + "".join(f"{x:14.6f} {y:14.6f}\n" for x, y in repanelar(xy))
    )


def _arranque(d: Path, mach: float, alfa: float, re_: float, ncrit: float) -> bool:
    """Punto inicial; si falla, rampa de Mach desde la mitad del valor."""
    _malla(d, alfa)
    for rampa in ([mach], list(np.linspace(0.5 * mach, mach, 4))):
        sal = ""
        for m in rampa:
            (d / "mses.case").write_text(_caso(round(float(m), 5), alfa, re_, ncrit))
            sal = _ejecutar("mses.exe", "80\n0\n", d)
        if "Converged on tolerance" in sal:
            return True
        _malla(d, alfa)
    return False


def polar(
    nombre: str, xy: np.ndarray, mach: float, re_: float, alfas: list[float],
    ncrit: float = 9.0, limite: float = 240.0,
) -> Polar:
    """Barrido con mpolar; reinicia la malla en el siguiente ángulo tras un fallo."""
    res = Polar(nombre, mach, re_)
    pendientes, fallos = list(alfas), 0
    while pendientes and fallos < 3:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            _preparar(d, nombre, xy)
            if not _arranque(d, mach, pendientes[0], re_, ncrit):
                fallos += 1
                pendientes = pendientes[1:]
                continue
            (d / "spec.case").write_text("5\n" + "\n".join(map(str, pendientes)) + "\n")
            _ejecutar("mpolar.exe", "", d, limite)
            f = d / "polar.case"
            nuevos = leer_polar(f.read_text()) if f.exists() else []
        validos = [p for p in nuevos if any(abs(p.alfa - a) < 2e-3 for a in pendientes)]
        res.puntos += validos
        hechos = max((p.alfa for p in validos), default=-1e9)
        resto = [a for a in pendientes if a > hechos + 2e-3]
        if resto and (not validos or len(resto) == len(pendientes)):
            resto = resto[1:]
        if resto:
            fallos += 1
        pendientes = resto
    return res


def distribucion_cp(
    nombre: str, xy: np.ndarray, mach: float, re_: float, alfa: float, ncrit: float = 9.0,
) -> tuple[list[np.ndarray], list[np.ndarray]] | None:
    """Cp por lado en un punto; None si no converge."""
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        _preparar(d, nombre, xy)
        if not _arranque(d, mach, alfa, re_, ncrit):
            return None
        _ejecutar("mplot.exe", "12\nbl.txt\n0\n0\n", d, 30)
        f = d / "bl.txt"
        return leer_cp(f.read_text(errors="replace")) if f.exists() else None
