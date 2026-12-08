"""Rutas del proyecto original dentro del repositorio organizado por anexos.

El código se escribió en una carpeta de trabajo con otra estructura (02_Codigo, 03_Resultados,
07_CAD...). Este módulo traduce esas rutas a las carpetas numeradas del repositorio, de modo
que los programas funcionan sin cambios en su lógica:

    from _rutas_repositorio import RAIZ_PROYECTO
    RAIZ_PROYECTO / "03_Resultados" / "cabina"   # -> 04_Modelo_CAD/resultados/cabina

Al importarse añade además las carpetas `codigo/` de cada anexo a `sys.path`, para que los
paquetes de un anexo puedan importar los de otro (por ejemplo, `figuras`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path, PurePosixPath

RAIZ_REPOSITORIO = Path(__file__).resolve().parent

# Ruta en la carpeta de trabajo (relativa a su raíz) -> ruta en el repositorio. Gana el
# prefijo más largo; una ruta sin prefijo conocido se resuelve en la raíz del repositorio.
MAPA: dict[str, str] = {
    # A.4 y A.5 Programa de dimensionamiento por el método de Raymer
    "codigo": "01_Programa_Raymer",
    "02_Codigo/dimensionamiento_saul": "01_Programa_Raymer/Codigo_4_Mejorado_con_menu",
    "02_Codigo/dimensionado_inicial": "01_Programa_Raymer/codigo/dimensionado_inicial",
    # A.6 Traductor de OpenVSP a ALAS
    "02_Codigo/vsp3_a_alas": "02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas",
    "07_CAD/ModelosOpenVSP": "02_Traductor_OpenVSP_ALAS/ModelosOpenVSP",
    # A.7 Simulaciones de ALAS
    "02_Codigo/aerodinamica_13": "03_Simulaciones_ALAS/codigo/aerodinamica_13",
    "02_Codigo/aerodinamica_747": "03_Simulaciones_ALAS/codigo/aerodinamica_747",
    "02_Codigo/extraccion_alas": "03_Simulaciones_ALAS/codigo/extraccion_alas",
    "03_Resultados/ALAS_747_8i": "03_Simulaciones_ALAS/resultados/ALAS_747_8i",
    "03_Resultados/21112026_ALAS_v1.5_v2": "03_Simulaciones_ALAS/resultados/21112026_ALAS_v1.5_v2",
    "03_Resultados/ALAS_v1.3": "03_Simulaciones_ALAS/resultados/ALAS_v1.3",
    "03_Resultados/aerodinamica_13": "03_Simulaciones_ALAS/resultados/aerodinamica_13",
    "06_Herramientas": "Herramientas_externas",
    # A.8 Modelo CAD y vistas
    "02_Codigo/cad": "04_Modelo_CAD/codigo/cad",
    "02_Codigo/cabina": "04_Modelo_CAD/codigo/cabina",
    "03_Resultados/cabina": "04_Modelo_CAD/resultados/cabina",
    "07_CAD/interior": "04_Modelo_CAD/modelos/interior",
    "07_CAD/boeing-747-8i": "04_Modelo_CAD/modelos/boeing-747-8i",
    # A.9 Complemento de ALAS para la elección de perfiles
    "09_Aerodinamica/complemento_alas": "05_Complemento_perfiles/complemento_alas",
    "09_Aerodinamica/optimizacion_perfiles_mk2": "05_Complemento_perfiles/optimizacion_perfiles_mk2",
    # A.10 Simulación de OpenFOAM
    "aircraft_cfd_drag_simple": "06_OpenFOAM/aircraft_cfd_drag_simple",
    "09_Aerodinamica/FOAM/extraido/Entrega_CFD_747-8I/aircraft_cfd_drag_simple":
        "06_OpenFOAM/aircraft_cfd_drag_simple",
    # A.11 Comprobaciones de las misiones
    "verificacion_md1": "07_Comprobaciones/verificacion_md1",
    "01_Memoria/calculos_comprobacion": "07_Comprobaciones/verificacion_md1/calculos_comprobacion",
    "estabilidad": "07_Comprobaciones/estabilidad",
    "sizing_tren_aterrizaje": "07_Comprobaciones/sizing_tren_aterrizaje",
    "02_Codigo/centrado": "07_Comprobaciones/codigo/centrado",
    "02_Codigo/verificacion_md2": "07_Comprobaciones/codigo/verificacion_md2",
    "02_Codigo/motor": "07_Comprobaciones/codigo/motor",
    "02_Codigo/tren": "07_Comprobaciones/codigo/tren",
    "03_Resultados/centrado": "07_Comprobaciones/resultados/centrado",
    "03_Resultados/verificacion_md2": "07_Comprobaciones/resultados/verificacion_md2",
    # A.12 Modelo económico
    "02_Codigo/economia": "08_Economia/codigo/economia",
    "03_Resultados/economia": "08_Economia/resultados/economia",
    "10_Economia": "08_Economia/modelo",
    # Código común: estilo de figuras, figuras generales, planificación y motores
    "02_Codigo/figuras": "00_Comun/codigo/figuras",
    "02_Codigo/planificacion": "00_Comun/codigo/planificacion",
    "02_Codigo/motores": "00_Comun/codigo/motores",
    "02_Codigo/tests": "00_Comun/codigo/tests",
}


def traducir(rel: str) -> str:
    """Traduce una ruta relativa de la carpeta de trabajo a la del repositorio."""
    rel = rel.replace("\\", "/").strip("/")
    partes = rel.split("/") if rel else []
    for k in range(len(partes), 0, -1):
        prefijo = "/".join(partes[:k])
        if prefijo in MAPA:
            return "/".join([MAPA[prefijo], *partes[k:]])
    return rel


class RutaProyecto(os.PathLike):
    """Ruta de la carpeta de trabajo que se resuelve en el repositorio al usarse."""

    __slots__ = ("_partes",)

    def __init__(self, *partes: str) -> None:
        self._partes = tuple(p for p in partes if p)

    def __truediv__(self, otra) -> "RutaProyecto | Path":
        if isinstance(otra, Path) and otra.is_absolute():
            return otra
        nuevas = [p for p in str(os.fspath(otra)).replace("\\", "/").split("/") if p]
        return RutaProyecto(*self._partes, *nuevas)

    def real(self) -> Path:
        rel = traducir("/".join(self._partes))
        return RAIZ_REPOSITORIO / PurePosixPath(rel) if rel else RAIZ_REPOSITORIO

    @property
    def parent(self) -> "RutaProyecto | Path":
        return RutaProyecto(*self._partes[:-1]) if self._partes else self.real().parent

    @property
    def parents(self) -> list:
        return [RutaProyecto(*self._partes[:k]) for k in range(len(self._partes) - 1, -1, -1)] \
            + list(RAIZ_REPOSITORIO.parents)

    @property
    def name(self) -> str:
        return self._partes[-1] if self._partes else RAIZ_REPOSITORIO.name

    def joinpath(self, *otras) -> "RutaProyecto | Path":
        r = self
        for o in otras:
            r = r / o
        return r

    def __fspath__(self) -> str:
        return str(self.real())

    def __str__(self) -> str:
        return str(self.real())

    def __repr__(self) -> str:
        return f"RutaProyecto({'/'.join(self._partes)!r} -> {self.real()})"

    def __eq__(self, otra) -> bool:
        try:
            return self.real() == Path(os.fspath(otra)).resolve()
        except TypeError:
            return NotImplemented

    def __hash__(self) -> int:
        return hash(self.real())

    def __getattr__(self, nombre):
        return getattr(self.real(), nombre)


RAIZ_PROYECTO = RutaProyecto()


def ruta_proyecto(rel: str = "") -> RutaProyecto:
    """Ruta de la carpeta de trabajo, por ejemplo ruta_proyecto("02_Codigo/cabina")."""
    return RAIZ_PROYECTO / rel if rel else RAIZ_PROYECTO


for _codigo in sorted(RAIZ_REPOSITORIO.glob("*/codigo")):
    if str(_codigo) not in sys.path:
        sys.path.append(str(_codigo))
