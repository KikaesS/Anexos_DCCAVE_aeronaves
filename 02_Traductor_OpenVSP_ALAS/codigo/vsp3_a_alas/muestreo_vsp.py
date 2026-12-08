"""Muestreo de superficies de un modelo OpenVSP (.vsp3) con su API de Python.

Se evalúan las superficies paramétricas (u, w) de cada componente y se reducen a
secciones: para un ala, borde de ataque, cuerda, torsión y altura por estación
en envergadura; para un fuselaje, anchura, altura, centro vertical y exponente
de superelipse por estación longitudinal. Las cotas se toman de la superficie
evaluada, no de los parámetros de las secciones, de modo que incluyen
traslaciones, giros y simetrías del componente.

Convenio de OpenVSP en alas: w = 0 y w = 1 coinciden en el borde de salida y el
contorno recorre intradós y extradós [1].

[1] OpenVSP 3.55.0, API Reference: CompPnt01, CompVecPnt01.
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
PYTHON_VSP = RAIZ / "Herramientas_externas" / "OpenVSP-3.55.0" / "python"


def importar_vsp():
    """Importa el módulo openvsp de la distribución del proyecto."""
    for paquete in ("openvsp", "degen_geom", "openvsp_config", "utilities"):
        ruta = str(PYTHON_VSP / paquete)
        if ruta not in sys.path:
            sys.path.insert(0, ruta)
    import openvsp as vsp  # noqa: PLC0415

    return vsp


@dataclass(frozen=True)
class SeccionAla:
    """Sección de un ala en ejes del modelo (m, grados)."""

    y: float
    x_ba: float
    z_ba: float
    cuerda: float
    torsion_deg: float
    espesor_rel: float


@dataclass(frozen=True)
class SeccionFuselaje:
    """Sección transversal de un cuerpo en ejes del modelo (m)."""

    x: float
    anchura: float
    altura: float
    z_centro: float
    exponente: float


class ModeloVsp:
    """Modelo .vsp3 cargado y consultable por nombre de componente."""

    def __init__(self, ruta: Path) -> None:
        self.vsp = importar_vsp()
        self.vsp.ClearVSPModel()
        self.vsp.ReadVSPFile(str(ruta))
        self.vsp.Update()
        # Nombres repetidos (p. ej. góndolas de ALAS) se distinguen con «#k».
        self._ids: dict[str, str] = {}
        for g in self.vsp.FindGeoms():
            nombre, k = self.vsp.GetGeomName(g), 1
            clave = nombre
            while clave in self._ids:
                k += 1
                clave = f"{nombre}#{k}"
            self._ids[clave] = g

    @property
    def nombres(self) -> list[str]:
        return list(self._ids)

    def tipo(self, nombre: str) -> str:
        return self.vsp.GetGeomTypeName(self._ids[nombre])

    def caja(self, nombre: str) -> tuple[np.ndarray, np.ndarray]:
        g = self._ids[nombre]
        a, b = self.vsp.GetGeomBBoxMin(g), self.vsp.GetGeomBBoxMax(g)
        return np.array([a.x(), a.y(), a.z()]), np.array([b.x(), b.y(), b.z()])

    def malla(self, nombre: str, nu: int, nw: int, superficie: int = 0) -> np.ndarray:
        """Puntos de la superficie en una rejilla (nu, nw, 3)."""
        return self.rebanadas(nombre, np.linspace(0.0, 1.0, nu), nw, superficie)

    def rebanadas(self, nombre: str, u: np.ndarray, nw: int, superficie: int = 0) -> np.ndarray:
        """Contornos de la superficie en los valores de u dados (len(u), nw, 3)."""
        g = self._ids[nombre]
        uu, ww = np.meshgrid(np.asarray(u, float), np.linspace(0.0, 1.0, nw), indexing="ij")
        pts = self.vsp.CompVecPnt01(g, superficie, list(uu.ravel()), list(ww.ravel()))
        return np.array([[p.x(), p.y(), p.z()] for p in pts]).reshape(uu.shape + (3,))

    def u_secciones(self, nombre: str) -> np.ndarray:
        """Valor de u de cada sección definida (XSec) del componente.

        OpenVSP asigna un intervalo unidad de U a cada tramo entre secciones y
        otro a cada tapa de extremo activa (CapUMinOption, CapUMaxOption) [1].
        """
        g = self._ids[nombre]
        n = self.vsp.GetNumXSec(self.vsp.GetXSecSurf(g, 0))
        tapa_min = int(self.vsp.GetParmVal(g, "CapUMinOption", "EndCap") != 0)
        tapa_max = int(self.vsp.GetParmVal(g, "CapUMaxOption", "EndCap") != 0)
        u_max = (n - 1) + tapa_min + tapa_max
        return (tapa_min + np.arange(n)) / u_max

    def perfil(self, nombre: str, indice: int) -> np.ndarray | str:
        """Perfil de la sección indicada.

        Devuelve las coordenadas Selig (x/c, z/c) si el perfil es de archivo,
        o la designación ``nacaMPTT`` si es de la serie de cuatro cifras.
        """
        g = self._ids[nombre]
        xs = self.vsp.GetXSec(self.vsp.GetXSecSurf(g, 0), indice)
        forma = self.vsp.GetXSecShape(xs)
        if forma == self.vsp.XS_FILE_AIRFOIL:
            sup = [(p.x(), p.y()) for p in self.vsp.GetAirfoilUpperPnts(xs)]
            inf = [(p.x(), p.y()) for p in self.vsp.GetAirfoilLowerPnts(xs)]
            return np.array(sup[::-1] + inf[1:])
        if forma == self.vsp.XS_FOUR_SERIES:
            valor = lambda p: self.vsp.GetParmVal(self.vsp.GetXSecParm(xs, p))  # noqa: E731
            m = round(100.0 * valor("Camber"))
            p = round(10.0 * valor("CamberLoc")) if m else 0
            tt = round(100.0 * valor("ThickChord"))
            return f"naca{m:d}{p:d}{tt:02d}"
        raise ValueError(f"{nombre}[{indice}]: tipo de perfil {forma} no admitido")


def seccion_ala(contorno: np.ndarray) -> SeccionAla:
    """Reduce un contorno de perfil (nw, 3) a sus parámetros de sección."""
    bs = 0.5 * (contorno[0] + contorno[-1])
    distancia = np.linalg.norm(contorno - bs, axis=1)
    ba = contorno[int(np.argmax(distancia))]
    cuerda = float(distancia.max())
    eje = (bs - ba) / cuerda
    # Torsión positiva con el borde de ataque por encima del de salida.
    torsion = float(np.degrees(np.arctan2(ba[2] - bs[2], bs[0] - ba[0])))
    normal = np.array([-eje[2], 0.0, eje[0]])
    alturas = (contorno - ba) @ normal
    estaciones = (contorno - ba) @ eje
    espesor = _espesor_maximo(estaciones, alturas) / cuerda
    return SeccionAla(float(ba[1]), float(ba[0]), float(ba[2]), cuerda, torsion, espesor)


def _espesor_maximo(s: np.ndarray, h: np.ndarray) -> float:
    """Máximo de extradós menos intradós sobre una malla común de cuerda."""
    i_ba = int(np.argmin(s))
    rama_a, rama_b = (s[: i_ba + 1], h[: i_ba + 1]), (s[i_ba:], h[i_ba:])
    malla = np.linspace(0.0, min(rama_a[0].max(), rama_b[0].max()), 200)
    ha = np.interp(malla, rama_a[0][::-1], rama_a[1][::-1])
    hb = np.interp(malla, rama_b[0], rama_b[1])
    return float(np.max(np.abs(ha - hb)))


def secciones_ala(modelo: ModeloVsp, nombre: str, nu: int = 241, nw: int = 161) -> list[SeccionAla]:
    """Secciones de la mitad derecha (o del plano xz en derivas) ordenadas en u."""
    rejilla = modelo.malla(nombre, nu, nw)
    secciones = []
    for contorno in rejilla:
        if np.ptp(contorno[:, 0]) < 1e-6:
            continue  # tapa degenerada
        secciones.append(seccion_ala(contorno))
    return secciones


def seccion_fuselaje(contorno: np.ndarray) -> SeccionFuselaje:
    """Anchura, altura, centro y exponente de superelipse de un contorno cerrado."""
    x = float(contorno[:, 0].mean())
    y, z = contorno[:, 1], contorno[:, 2]
    anchura, altura = float(np.ptp(y)), float(np.ptp(z))
    zc = 0.5 * float(z.max() + z.min())
    yc = 0.5 * float(y.max() + y.min())
    exponente = _exponente_superelipse(y - yc, z - zc, 0.5 * anchura, 0.5 * altura)
    return SeccionFuselaje(x, anchura, altura, zc, exponente)


def _exponente_superelipse(y: np.ndarray, z: np.ndarray, a: float, b: float) -> float:
    """Exponente n de |y/a|^n + |z/b|^n = 1 que mejor ajusta el contorno.

    Se usa el punto a 45° del centro, cuya posición radial fija n en forma
    cerrada: r = 2^(-1/n) en coordenadas normalizadas.
    """
    if a < 1e-6 or b < 1e-6:
        return 2.0
    yn, zn = np.abs(y / a), np.abs(z / b)
    angulo = np.arctan2(zn, yn)
    radio = np.hypot(yn, zn)
    cerca = np.abs(angulo - np.pi / 4.0) < np.radians(6.0)
    if not np.any(cerca):
        return 2.0
    r45 = float(np.median(radio[cerca]))
    # Punto diagonal (t, t) con 2 t^n = 1 y r = t·√2.
    t = r45 / np.sqrt(2.0)
    if not 0.5 < t < 1.0:
        return 2.0
    return float(np.log(0.5) / np.log(t))


def secciones_fuselaje(modelo: ModeloVsp, nombre: str, nu: int = 301, nw: int = 145) -> list[SeccionFuselaje]:
    """Secciones transversales del cuerpo ordenadas de morro a cola."""
    rejilla = modelo.malla(nombre, nu, nw)
    return [seccion_fuselaje(c) for c in rejilla]
