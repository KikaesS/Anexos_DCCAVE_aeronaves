"""Traduce un modelo OpenVSP (.vsp3) a una configuración YAML de ALAS v1.5.

ALAS no importa archivos .vsp3: describe la aeronave con parámetros de planta,
cuerpo y góndolas. El traductor muestrea las superficies
del .vsp3 (muestreo_vsp.py), las reduce a esos parámetros en ejes de ALAS y los
escribe sobre una configuración base, cuyos comentarios de fuentes se
conservan en todo lo que no es geometría.

Convenios de ALAS v1.5 comprobados con su propia exportación a OpenVSP:
    - Ejes: x hacia atrás desde el morro, y hacia la punta derecha, z hacia
      arriba desde el eje del fuselaje.
    - Ala: planta de transporte (``PlantaAla``) con diedro y espesor por
      estación (``dihedral_stations``, ``thickness_stations``). Las secciones
      personalizadas de ala no sirven: ALAS las inserta con saltos de envergadura
      nula sobre la planta trapecial, lo que deja la superficie en diente de
      sierra.
    - Secciones de fuselaje: ``z_m`` es el centro de la sección; ``width_m`` y
      ``height_m`` son cotas totales; ``shape`` es el exponente de superelipse.
      ``generated_sections`` sustituye las 20 secciones paramétricas.

Como ALAS reconstruye la geometría con sus propias leyes (por ejemplo, la
torsión se mide sobre su cuerda de referencia), el traductor puede calibrar
los parámetros en bucle cerrado: ejecuta ALAS sin optimizar, mide su .vsp3
exportado con el mismo muestreo que el original y corrige las entradas hasta
que las desviaciones dejan de reducirse.

Uso (desde Trabajo_DCCAVE):
    python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py \\
        02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/B-747-8i_sin_tren_ligero.vsp3 \\
        --base 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/base/b747_8i_base.yaml \\
        --salida 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/B-747-8i_sin_tren_ligero.yaml \\
        --calibrar 3
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import math
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import yaml
from scipy.optimize import linprog

sys.path.insert(0, str(Path(__file__).resolve().parent))

import carga_af1  # noqa: E402
import muestreo_vsp as mv  # noqa: E402

RAIZ = mv.RAIZ
ALAS_EXE = RAIZ / "Herramientas_externas" / "ALAS" / "alas_v1.5.0.exe"
MSES_DIR = RAIZ / "Herramientas_externas" / "mses"
# Perfiles candidatos: la familia NASA SC(2) de TP-2969 que contiene el corpus
# de ALAS v1.5.0 (se resuelve por nombre). Las coordenadas se toman de la base
# UIUC que distribuye AeroSandbox, la misma de 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/perfiles.py.
SC2_CORPUS_ALAS = (
    "sc20010", "sc20012", "sc20402", "sc20403", "sc20404", "sc20406", "sc20410",
    "sc20412", "sc20414", "sc20503", "sc20518", "sc20606", "sc20610", "sc20612",
    "sc20614", "sc20706", "sc20710", "sc20712", "sc20714", "sc21006", "sc21010",
)

# Nombres de componente en la exportación de ALAS a OpenVSP.
ALAS_ALA, ALAS_FUSELAJE = "Main Wing", "Fuselage"
ALAS_ESTABILIZADOR, ALAS_DERIVA = "Horizontal Stabilizer", "Vertical Stabilizer"

ABULTAMIENTOS_PERFIL = ("bump_upper_front", "bump_upper_rear", "bump_lower_mid", "bump_lower_rear")

# Extensión de la cabina en ALAS (02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/base/b747_8i_base.yaml).
# No se deduce del tramo de anchura máxima del .vsp3 (15 m a 48 m): ALAS coloca los
# asientos entre estos límites y con él solo cabían 265 de las 419 plazas.
# Las secciones del .vsp3 sustituyen a la ley paramétrica, de modo que la forma no
# cambia, siempre que el levantamiento de la quilla no sea más largo que el cono:
# de lo contrario ALAS deforma el fuselaje hasta 1.46 m.
CABINA_INICIO_M = 6.0
CONO_COLA_M = 17.0
# CLmax de despegue calibrado con la TODR del ACAP (véase calibrar_despegue).
CLMAX_DESPEGUE = 2.23
# Aeropuerto de salida de la ruta MD-1 (véase salida_desde_andrews).
# Código ICAO: la biblioteca de ALAS (my-airports/KADW.json) lo resuelve; el nombre
# con el código entre paréntesis no.
SALIDA = "KADW"
# Joroba y cubierta superior. Las cotas de la joroba se leen del .vsp3; la altura
# del suelo es la diferencia entre las holguras B y C del ACAP y sus extremos, la
# lectura de la figura 2.3.2.
JOROBA = {
    "hump_height_m": 1.027,
    "hump_start_x_m": 6.0,
    "hump_crown_start_x_m": 12.0,
    "hump_crown_end_x_m": 22.5,
    "hump_end_x_m": 34.0,
    "hump_fairing_exponent": 2.0,
    "upper_deck_floor_height_m": 2.74,
    "upper_deck_start_x_m": 7.3,
    "upper_deck_end_x_m": 30.4,
}


@dataclass
class Componentes:
    """Nombres de los componentes del .vsp3 de origen."""

    ala: str = "Ala"
    fuselaje: str = "Fuselaje"
    estabilizador: str = "Estabilizador_horizontal"
    deriva: str = "Deriva"
    # Pares (capó, núcleo) de cada góndola del lado derecho, de dentro afuera.
    gondolas: tuple[tuple[str, str], ...] = (
        ("Gondola_interior_capo", "Gondola_interior_nucleo"),
        ("Gondola_exterior_capo", "Gondola_exterior_nucleo"),
    )


# ---------------------------------------------------------------------------
# Extracción
# ---------------------------------------------------------------------------

@dataclass
class Gondola:
    y: float
    z: float
    x_labio: float
    longitud: float
    radio_max: float
    perfil: list[tuple[float, float]]
    x_silueta: np.ndarray  # desde el labio (m)
    r_silueta: np.ndarray  # radio exterior (m)


@dataclass
class Origen:
    """Geometría del .vsp3 en ejes del modelo (z desde el suelo)."""

    ala: list[mv.SeccionAla]
    perfiles_ala: list[np.ndarray]
    ajustes_ala: list[AjustePerfil]
    ajustes_escalados: list[AjustePerfil]
    estabilizador: list[mv.SeccionAla]
    perfil_cola: str
    deriva: list[mv.SeccionAla]
    fuselaje: list[mv.SeccionFuselaje]
    fuselaje_denso: list[mv.SeccionFuselaje]
    gondolas: list[Gondola]
    no_traducidos: list[str]
    # Cotas del ACAP aplicadas (ajustar_a_acap) y borde de salida de la punta
    # impuesto en la planta, o libre.
    cotas_acap: bool = False
    x_bs_punta: float | None = None
    _plantas: dict[int, PlantaAla] = field(default_factory=dict, repr=False)

    def planta(self, kb: int) -> PlantaAla:
        """Planta de ALAS ajustada con el quiebro en la estación ``kb`` (en caché)."""
        if kb not in self._plantas:
            self._plantas[kb] = ajustar_planta(self.ala, kb, x_bs_punta=self.x_bs_punta)
        return self._plantas[kb]

    @property
    def z_eje(self) -> float:
        """Altura del eje del fuselaje: centro del tramo de sección constante."""
        f = self.fuselaje
        mejor, actual = (0, 0), 0
        for i in range(1, len(f)):
            igual = (abs(f[i].z_centro - f[i - 1].z_centro) < 1e-3
                     and abs(f[i].altura - f[i - 1].altura) < 1e-3
                     and abs(f[i].anchura - f[i - 1].anchura) < 1e-3)
            actual = actual + 1 if igual else 0
            if actual > mejor[1] - mejor[0]:
                mejor = (i - actual, i)
        return float(np.mean([s.z_centro for s in f[mejor[0] : mejor[1] + 1]]))

    @property
    def longitud(self) -> float:
        return self.fuselaje[-1].x - self.fuselaje[0].x


def _secciones_definidas(md: mv.ModeloVsp, nombre: str) -> list[mv.SeccionAla]:
    u = md.u_secciones(nombre)
    return [mv.seccion_ala(c) for c in md.rebanadas(nombre, u, 241)]


def envolvente_radial(mallas: list[np.ndarray], y_eje: float, z_eje: float,
                      x: np.ndarray) -> np.ndarray:
    """Radio exterior máximo en cada ``x`` de las superficies (na, nb, 3) dadas.

    Se interpola a lo largo de las aristas de la rejilla en lugar de tomar el
    máximo de los puntos por banda de x: una banda sin puntos de la cara
    exterior devolvería el radio de la cara interior y ondularía la silueta.
    """
    env = np.zeros_like(x)
    for m in mallas:
        xm, rm = m[..., 0], np.hypot(m[..., 1] - y_eje, m[..., 2] - z_eje)
        for xs, rs in ((xm, rm), (xm.T, rm.T)):
            for a, b, ra, rb in zip(xs[:, :-1].ravel(), xs[:, 1:].ravel(),
                                    rs[:, :-1].ravel(), rs[:, 1:].ravel()):
                i = np.searchsorted(x, min(a, b))
                j = np.searchsorted(x, max(a, b), side="right")
                if i < j:
                    v = (ra + (x[i:j] - a) / (b - a) * (rb - ra)) if b != a else max(ra, rb)
                    env[i:j] = np.maximum(env[i:j], v)
    return env


def reducir_silueta(x: np.ndarray, r: np.ndarray, n: int) -> list[int]:
    """Índices de ``n`` puntos de la silueta, añadidos donde el error en r es mayor.

    A diferencia de un reparto fijo en x, conserva los cambios bruscos, como el
    escalón entre la tobera del capó y el núcleo.
    """
    idx = [0, len(x) - 1]
    while len(idx) < n:
        error = np.abs(r - np.interp(x, x[idx], r[idx]))
        idx = sorted({*idx, int(np.argmax(error))})
    return idx


def _gondola(md: mv.ModeloVsp, capo: str, nucleo: str, n_perfil: int = 20) -> Gondola:
    """Silueta exterior de capó y núcleo como radio frente a x."""
    mallas = [md.malla(n, 181, 181) for n in (capo, nucleo)]
    lo, hi = md.caja(capo)
    y_eje, z_eje = 0.5 * (lo[1] + hi[1]), 0.5 * (lo[2] + hi[2])
    x0 = min(float(m[..., 0].min()) for m in mallas)
    x1 = max(float(m[..., 0].max()) for m in mallas)
    x = np.linspace(x0, x1, 600)
    r = envolvente_radial(mallas, y_eje, z_eje, x)
    r_max = float(r.max())
    perfil = [(float(x[i] - x0), float(r[i] / r_max)) for i in reducir_silueta(x, r / r_max, n_perfil)]
    return Gondola(y_eje, z_eje, x0, x1 - x0, r_max, perfil, x - x0, r)


def extraer(ruta: Path, comp: Componentes,
            candidatos: dict[str, np.ndarray] | None = None) -> Origen:
    md = mv.ModeloVsp(ruta)
    n_ala = md.vsp.GetNumXSec(md.vsp.GetXSecSurf(md._ids[comp.ala], 0))
    perfiles = [md.perfil(comp.ala, i) for i in range(n_ala)]
    if any(isinstance(p, str) for p in perfiles):
        raise ValueError("El traductor espera perfiles de archivo en todas las secciones del ala.")
    cola = {md.perfil(comp.estabilizador, 0), md.perfil(comp.deriva, 0)}
    if len(cola) != 1 or not isinstance(next(iter(cola)), str):
        raise ValueError(f"ALAS admite un solo perfil de cola de serie NACA; se encontraron {cola}.")
    cand = candidatos or candidatos_base()
    usados = {comp.ala, comp.fuselaje, comp.estabilizador, comp.deriva} | {
        n for par in comp.gondolas for n in par}
    return Origen(
        ala=_secciones_definidas(md, comp.ala),
        perfiles_ala=perfiles,
        ajustes_ala=[ajustar_perfil(q, cand) for q in perfiles],
        ajustes_escalados=[ajustar_perfil(q, cand, escalar=True) for q in perfiles],
        estabilizador=_secciones_definidas(md, comp.estabilizador),
        perfil_cola=next(iter(cola)),
        deriva=_secciones_definidas(md, comp.deriva),
        fuselaje=[mv.seccion_fuselaje(c) for c in md.rebanadas(
            comp.fuselaje, md.u_secciones(comp.fuselaje), 181)],
        fuselaje_denso=mv.secciones_fuselaje(md, comp.fuselaje, nu=1201, nw=145),
        gondolas=[_gondola(md, a, b) for a, b in comp.gondolas],
        no_traducidos=[n for n in md.nombres if n not in usados],
    )


@dataclass(frozen=True)
class CotasAcap:
    """Cotas de la figura 2.2.2 del ACAP D6-58326-3 rev. E que ALAS debe reproducir.

    Prevalecen sobre las del .vsp3 cuando difieren. La anchura del fuselaje
    (6.50 m) ya coincide en el tramo de sección constante, que es la que lee ALAS
    como diámetro; los 6.54 m del .vsp3 son un ensanchamiento local de la joroba.
    La vía del tren de fuselaje (3.83 m) no figura: ALAS la fija en el 45 % de la
    del tren de ala.
    """

    longitud_fuselaje_m: float = 74.22     # 243 ft 6 in
    x_bs_punta_m: float = 55.34            # 181 ft 7 in, del morro a la punta del ala
    x_tomas_m: tuple[float, ...] = (27.25, 35.86)   # 89 ft 5 in y 117 ft 8 in
    y_gondolas_m: tuple[float, ...] = (11.93, 21.18)  # 39 ft 2 in y 69 ft 6 in


COTAS_ACAP = CotasAcap()


def ajustar_a_acap(o: Origen, c: CotasAcap, imponer_punta: bool = False) -> Origen:
    """Origen con las cotas del ACAP en lugar de las del .vsp3.

    - Fuselaje: abscisas escaladas a la longitud del ACAP (secciones sin cambio).
    - Estabilizador y deriva: desplazados lo mismo que la punta de la cola.
    - Góndolas: eje y labio en las cotas del ACAP; silueta, radio y altura del .vsp3.
    - Ala: con ``imponer_punta``, borde de salida de la punta impuesto en el
      ajuste de la planta. En el 747-8I eleva el error del borde de ataque
      exterior de 0.19 a 0.33 m, porque la ley de ALAS no reproduce la punta
      curva; por defecto la planta queda libre.
    """
    if len(c.x_tomas_m) != len(o.gondolas) or len(c.y_gondolas_m) != len(o.gondolas):
        raise ValueError("El ACAP y el .vsp3 no tienen el mismo número de góndolas por lado.")
    x0, L = o.fuselaje[0].x, o.longitud
    kx = c.longitud_fuselaje_m / L
    dx_cola = c.longitud_fuselaje_m - L

    def fus(s: mv.SeccionFuselaje) -> mv.SeccionFuselaje:
        return replace(s, x=x0 + (s.x - x0) * kx)

    def cola(s: mv.SeccionAla) -> mv.SeccionAla:
        return replace(s, x_ba=s.x_ba + dx_cola)

    return replace(
        o,
        fuselaje=[fus(s) for s in o.fuselaje],
        fuselaje_denso=[fus(s) for s in o.fuselaje_denso],
        estabilizador=[cola(s) for s in o.estabilizador],
        deriva=[cola(s) for s in o.deriva],
        gondolas=[replace(g, y=y, x_labio=x) for g, x, y in zip(o.gondolas, c.x_tomas_m, c.y_gondolas_m)],
        cotas_acap=True,
        x_bs_punta=c.x_bs_punta_m if imponer_punta else None,
        _plantas={},
    )


# ---------------------------------------------------------------------------
# Paso a parámetros de ALAS
# ---------------------------------------------------------------------------

@dataclass
class Correcciones:
    """Corrección aditiva de cada entrada, ajustada en la calibración."""

    ala: dict[int, dict[str, float]] = field(default_factory=dict)
    toma_motor: float = 0.0
    gondolas_z: dict[int, float] = field(default_factory=dict)
    fuselaje: dict[int, dict[str, float]] = field(default_factory=dict)
    generadas: dict[int, dict[str, float]] = field(default_factory=dict)
    estabilizador: dict[str, float] = field(default_factory=dict)
    deriva: dict[str, float] = field(default_factory=dict)

    def de(self, i: int, clave: str) -> float:
        return self.ala.get(i, {}).get(clave, 0.0)


def indice_quiebro(ala: list[mv.SeccionAla], eta_max: float = 0.8) -> int:
    """Estación de mayor cambio de pendiente del borde de salida en planta."""
    b2 = ala[-1].y
    x_bs = np.array([s.x_ba + s.cuerda * math.cos(math.radians(s.torsion_deg)) for s in ala])
    y = np.array([s.y for s in ala])
    pend = np.diff(x_bs) / np.diff(y)
    salto = np.abs(np.diff(pend))
    candidatos = [i for i in range(1, len(ala) - 1) if y[i] / b2 < eta_max]
    return max(candidatos, key=lambda i: salto[i - 1])


def indice_raiz_estabilizador(est: list[mv.SeccionAla]) -> int:
    """Raíz expuesta del estabilizador: estación de cuerda máxima.

    Las estaciones interiores a ella forman el relleno oculto en el cono de cola.
    """
    return int(np.argmax([s.cuerda for s in est]))


def indice_raiz_deriva(der: list[mv.SeccionAla], tol: float = 0.03) -> int:
    """Primera estación del tramo de borde de ataque recto que llega a la punta.

    Lo que queda por debajo es la aleta dorsal.
    """
    x = np.array([s.x_ba for s in der])
    z = np.array([s.z_ba for s in der])
    pend = np.diff(x) / np.diff(z)
    k = len(pend) - 1
    while k > 0 and abs(pend[k - 1] - pend[-1]) < tol:
        k -= 1
    return k


def _r(v: float, n: int = 4) -> float:
    return float(round(float(v), n))


_X_PERFIL = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, 161)))


def superficies(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Extradós e intradós de un contorno (x/c, z/c) en una malla coseno común."""
    i_ba = int(np.argmin(p[:, 0]))
    a, b = p[: i_ba + 1][::-1], p[i_ba:]
    ext, intr = (a, b) if a[:, 1].mean() > b[:, 1].mean() else (b, a)
    return (np.interp(_X_PERFIL, ext[:, 0], ext[:, 1]),
            np.interp(_X_PERFIL, intr[:, 0], intr[:, 1]))


def leer_dat(ruta: Path) -> np.ndarray:
    """Coordenadas de un archivo .dat (Selig), sin cabecera."""
    filas = []
    for linea in ruta.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
        try:
            filas.append([float(v) for v in linea.split()[:2]])
        except ValueError:
            continue
    return np.array([f for f in filas if len(f) == 2])


@dataclass(frozen=True)
class AjustePerfil:
    """Perfil del corpus de ALAS que mejor reproduce el de una estación."""

    nombre: str
    tc_objetivo: float
    tc_base: float
    error: float  # máximo de |Δz/c| entre contornos


def ajustar_perfil(p: np.ndarray, candidatos: dict[str, np.ndarray],
                   escalar: bool = False) -> AjustePerfil:
    """Candidato cuyo contorno menos se separa del perfil objetivo.

    Con ``escalar``, el candidato se compara con el espesor llevado al del
    objetivo sobre su línea media, que es la transformación que aplica
    ``geometry.wing.thickness_stations`` (morph_airfoil de ALAS).
    """
    ue, ui = superficies(p)
    tc = float(np.max(ue - ui))
    mejor = None
    for nombre, q in candidatos.items():
        ce, ci = superficies(q)
        tc_q = float(np.max(ce - ci))
        s = tc / tc_q if escalar else 1.0
        media, semi = 0.5 * (ce + ci), 0.5 * (ce - ci)
        error = float(max(np.max(np.abs(media + s * semi - ue)),
                          np.max(np.abs(media - s * semi - ui))))
        if mejor is None or error < mejor.error:
            mejor = AjustePerfil(nombre, tc, tc_q, error)
    return mejor


def candidatos_base() -> dict[str, np.ndarray]:
    import aerosandbox  # noqa: PLC0415

    carpeta = Path(aerosandbox.__file__).parent / "geometry" / "airfoil" / "airfoil_database"
    return {n: leer_dat(carpeta / f"{n}.dat") for n in SC2_CORPUS_ALAS}


@dataclass(frozen=True)
class PlantaAla:
    """Planta de transporte de ALAS v1.5.0 ajustada a la del origen.

    Reproduce la ley de ``WingConfig::transport_planform``: borde de ataque
    recto de raíz a quiebro con la flecha interior y de quiebro a punta con la
    del vector de diseño; cuerda lineal de quiebro a la cuerda de punta recta;
    desde ``y_inclinacion`` el borde de ataque retrocede en línea recta hasta
    dejar ``cuerda_final`` en la punta, con el de salida en su recta. Los
    quiebros del borde de salida suman a la cuerda recta un incremento que se
    interpola linealmente entre quiebro, quiebros e inicio de la inclinación.
    """

    x_raiz: float
    cuerda_raiz: float
    y_quiebro: float
    cuerda_quiebro: float
    semienvergadura: float
    tan_interior: float
    tan_exterior: float
    cuerda_punta_recta: float
    y_inclinacion: float
    cuerda_final: float
    quiebros_bs: tuple[tuple[float, float], ...]
    error: float  # máximo de |Δx| en bordes de ataque y salida del tramo exterior

    def bordes(self, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Bordes de ataque y de salida en las posiciones ``y`` (m)."""
        y = np.asarray(y, float)
        yk, b2 = self.y_quiebro, self.semienvergadura
        x_ba_k = self.x_raiz + yk * self.tan_interior
        recto = x_ba_k + (y - yk) * self.tan_exterior
        x_inc = x_ba_k + (self.y_inclinacion - yk) * self.tan_exterior
        x_punta = (x_ba_k + (b2 - yk) * self.tan_exterior
                   + self.cuerda_punta_recta - self.cuerda_final)
        f = np.clip((y - self.y_inclinacion) / (b2 - self.y_inclinacion), 0.0, 1.0)
        ba_ext = np.where(y <= self.y_inclinacion, recto, x_inc + f * (x_punta - x_inc))
        c_ext = (self.cuerda_quiebro
                 + (y - yk) / (b2 - yk) * (self.cuerda_punta_recta - self.cuerda_quiebro))
        nodos = [yk, *(q[0] for q in self.quiebros_bs), self.y_inclinacion, b2]
        incrementos = [0.0, *(q[1] for q in self.quiebros_bs), 0.0, 0.0]
        bs_ext = recto + c_ext + np.interp(y, nodos, incrementos)
        ba_int = self.x_raiz + y * self.tan_interior
        bs_int = ba_int + self.cuerda_raiz + y / yk * (self.cuerda_quiebro - self.cuerda_raiz)
        interior = y <= yk
        return np.where(interior, ba_int, ba_ext), np.where(interior, bs_int, bs_ext)


def _minimax(A: np.ndarray, b: np.ndarray, A_eq: np.ndarray | None = None,
             b_eq: np.ndarray | None = None) -> tuple[float, np.ndarray]:
    """Solución de min max |A q - b| como problema lineal, con A_eq q = b_eq opcional."""
    n = A.shape[1]
    uno = np.ones((len(A), 1))
    eq = {} if A_eq is None else {"A_eq": np.c_[A_eq, np.zeros(len(A_eq))], "b_eq": b_eq}
    r = linprog(np.r_[np.zeros(n), 1.0],
                A_ub=np.block([[A, -uno], [-A, -uno]]), b_ub=np.r_[b, -b],
                bounds=[(None, None)] * n + [(0.0, None)], method="highs", **eq)
    return float(r.x[-1]), r.x[:-1]


def ajustar_planta(ala: list[mv.SeccionAla], kb: int, max_quiebros: int = 2,
                   eta_inclinacion: float = 0.85, paso_m: float = 0.1,
                   n_puntos: int = 300, x_bs_punta: float | None = None) -> PlantaAla:
    """Planta de ALAS que minimiza el máximo error de los bordes exteriores.

    Con ``x_bs_punta`` el borde de salida de la punta se impone en esa abscisa
    (cota del ACAP) y el minimax reparte el error en el resto del tramo.

    El tramo interior pasa por las estaciones de raíz y quiebro. En el
    exterior, para cada inicio de la inclinación de punta (rejilla de
    ``paso_m`` desde ``eta_inclinacion``) y cada combinación de hasta
    ``max_quiebros`` estaciones del origen como quiebros del borde de salida,
    flecha, cuerda de punta recta e incrementos de cuerda son lineales en los
    bordes y se resuelven con un problema minimax lineal. La cuerda final se
    impone igual a la de punta del origen: dejarla libre rebaja el error de los
    bordes a costa de afinar la punta (0.49 m frente a 0.87 m en el 747-8I). Los
    bordes del origen se interpolan linealmente entre estaciones, como el loft
    de alas de OpenVSP en planta.
    """
    y = np.array([s.y for s in ala])
    ba = np.array([s.x_ba for s in ala])
    bs = ba + np.array([s.cuerda for s in ala])
    yk, b2 = y[kb], y[-1]
    ba_k, ck = ba[kb], bs[kb] - ba[kb]
    yy = np.linspace(yk, b2, n_puntos)
    objetivo = np.r_[np.interp(yy, y, ba), np.interp(yy, y, bs)]
    t = (yy - yk) / (b2 - yk)
    cuerda_final = float(bs[-1] - ba[-1])

    def sistema(yr: float, nodos: tuple[float, ...]) -> tuple[np.ndarray, np.ndarray]:
        # Incógnitas: tan_exterior, cuerda_punta_recta, incrementos.
        f = np.clip((yy - yr) / (b2 - yr), 0.0, 1.0)
        a_ba = np.zeros((len(yy), 2 + len(nodos)))
        a_ba[:, 0] = np.minimum(yy, yr) - yk + f * (b2 - yr)
        a_ba[:, 1] = f
        a_bs = np.zeros_like(a_ba)
        a_bs[:, 0], a_bs[:, 1] = yy - yk, t
        for j in range(len(nodos)):
            e = np.eye(len(nodos))[j]
            a_bs[:, 2 + j] = np.interp(yy, [yk, *nodos, yr, b2], [0.0, *e, 0.0, 0.0])
        b0 = np.r_[ba_k - f * cuerda_final, ba_k + ck * (1.0 - t)]
        return np.vstack([a_ba, a_bs]), objetivo - b0

    def punta(nodos: tuple[float, ...]) -> tuple[np.ndarray | None, np.ndarray | None]:
        # Borde de salida en la punta: ba_k + (b2 - yk) tan_exterior + cuerda_punta_recta.
        if x_bs_punta is None:
            return None, None
        return np.r_[b2 - yk, 1.0, np.zeros(len(nodos))][None, :], np.array([x_bs_punta - ba_k])

    mejor = None
    for yr in np.arange(max(eta_inclinacion * b2, yk + paso_m), b2 - 0.5 * paso_m, paso_m):
        estaciones = [float(v) for v in y if yk < v < yr - 0.5 * paso_m]
        for k in range(max_quiebros + 1):
            for nodos in itertools.combinations(estaciones, k):
                error, q = _minimax(*sistema(float(yr), nodos), *punta(nodos))
                if mejor is None or error < mejor[0] - 1e-6:
                    mejor = (error, float(yr), nodos, q)
    error, yr, nodos, q = mejor
    return PlantaAla(
        x_raiz=float(ba[0]), cuerda_raiz=float(bs[0] - ba[0]), y_quiebro=float(yk),
        cuerda_quiebro=float(ck), semienvergadura=float(b2),
        tan_interior=float((ba_k - ba[0]) / yk), tan_exterior=float(q[0]),
        cuerda_punta_recta=float(q[1]), y_inclinacion=yr, cuerda_final=cuerda_final,
        quiebros_bs=tuple((float(v), float(d)) for v, d in zip(nodos, q[2:])), error=error)


def torsion_lineal(ala: list[mv.SeccionAla], kb: int) -> tuple[float, float, float]:
    """Torsión de raíz, quiebro y punta de la ley lineal a tramos de ALAS.

    Raíz y quiebro son las del origen; la de punta ajusta por mínimos
    cuadrados las estaciones exteriores al quiebro.
    """
    y = np.array([s.y for s in ala])
    tw = np.array([s.torsion_deg for s in ala])
    t = (y[kb:] - y[kb]) / (y[-1] - y[kb])
    d = tw[kb:] - tw[kb]
    return float(tw[0]), float(tw[kb]), float(tw[kb] + np.dot(t, d) / np.dot(t, t))


def estaciones_generadas(cabina_x: float, cono_cola: float, longitud: float) -> np.ndarray:
    """Abscisas de las 20 secciones paramétricas del fuselaje de ALAS v1.5.0.

    Diez en el morro con espaciado senoidal hasta el inicio de cabina, la del
    inicio del cono de cola y nueve equiespaciadas hasta la cola, comprobadas
    con la exportación de ALAS.
    """
    morro = cabina_x * (1.0 - np.cos(np.linspace(0.0, 0.5 * np.pi, 10)))
    cola = np.linspace(longitud - cono_cola, longitud, 10)
    return np.r_[morro, cola]


def estaciones_joroba(joroba: dict[str, float]) -> np.ndarray:
    """Abscisas de las secciones que ALAS añade a la joroba (6 + 1 y 8 + 1 tramos).

    ALAS las construye con su ley paramétrica salvo que ya exista una sección en
    esa abscisa. Declararlas conserva la forma del .vsp3 con la cubierta superior.
    """
    return np.r_[np.linspace(joroba["hump_start_x_m"], joroba["hump_crown_start_x_m"], 7),
                 np.linspace(joroba["hump_crown_end_x_m"], joroba["hump_end_x_m"], 9)]


def _seccion_fuselaje_en(f: list[mv.SeccionFuselaje], x: float) -> mv.SeccionFuselaje:
    xs = [s.x for s in f]
    v = lambda g: float(np.interp(x, xs, [g(s) for s in f]))  # noqa: E731
    return mv.SeccionFuselaje(x, v(lambda s: s.anchura), v(lambda s: s.altura),
                              v(lambda s: s.z_centro), v(lambda s: s.exponente))


def parametros(o: Origen, cor: Correcciones) -> dict:
    """Bloques de ALAS (geometría y diseño inicial) derivados del origen."""
    Z = o.z_eje
    L = o.longitud
    ala = o.ala
    n = len(ala)
    b2 = ala[-1].y
    kb = indice_quiebro(ala)
    raiz, quiebro, punta = ala[0], ala[kb], ala[-1]
    eta_k = quiebro.y / b2
    pl = o.planta(kb)

    # Torsión lineal a tramos (raíz, quiebro, punta); la calibración resta el
    # sesgo con que ALAS la reconstruye en cada uno de esos puntos.
    tw0, twk, twt = torsion_lineal(ala, kb)
    torsion = {0: tw0 + cor.de(0, "tw"), kb: twk + cor.de(kb, "tw"), n - 1: twt + cor.de(n - 1, "tw")}

    # Diedro: estaciones interiores a más de 0.03 de semienvergadura del
    # quiebro (separación mínima de ALAS v1.5.0).
    diedro_i = [i for i in range(1, n - 1) if abs(ala[i].y / b2 - eta_k) > 0.03]
    z = lambda i: ala[i].z_ba - Z + cor.de(i, "z")  # noqa: E731
    diedro = [{"span_fraction": _r(ala[i].y / b2, 6), "z_m": _r(z(i))} for i in diedro_i]

    # Espesor: t/c del origen frente al del perfil base de ALAS en cada estación
    # (el de raíz hasta el quiebro y la mezcla raíz-punta por fuera). La punta
    # (η = 1) no lleva estación: ALAS v1.5.0 no dimensiona entonces el ala a
    # resistencia; mantiene la escala de la última.
    aj_raiz, aj_punta = o.ajustes_escalados[0], o.ajustes_escalados[-1]

    def tc_base(eta: float) -> float:
        if eta <= eta_k:
            return aj_raiz.tc_base
        f = (eta - eta_k) / (1.0 - eta_k)
        return aj_raiz.tc_base + f * (aj_punta.tc_base - aj_raiz.tc_base)

    espesor_i = list(range(n - 1))
    espesores = [{
        "span_fraction": _r(ala[i].y / b2, 6),
        "thickness_scale": _r(ala[i].espesor_rel / tc_base(ala[i].y / b2)
                              * cor.ala.get(i, {}).get("t", 1.0), 5),
    } for i in espesor_i]

    quiebros = list(pl.quiebros_bs) + [(None, None)] * (2 - len(pl.quiebros_bs))
    wing = {
        "root_datum_x_m": _r(pl.x_raiz),
        "root_z_m": _r(z(0)),
        "root_twist_deg": _r(torsion[0], 3),
        "break_span_fraction": _r(eta_k, 6),
        "kink_span_fraction": _r(eta_k, 6),
        "break_z_m": _r(z(kb)),
        "break_twist_deg": _r(torsion[kb], 3),
        "tip_z_m": _r(z(n - 1)),
        "side_of_body_span_fraction": None,
        "side_of_body_chord_ratio": None,
        "outboard_sweep_decrement_deg": 0.0,
        "inboard_le_sweep_deg": _r(math.degrees(math.atan(pl.tan_interior)), 4),
        "outboard_le_sweep_deg": _r(math.degrees(math.atan(pl.tan_exterior)), 4),
        "tip_rake_start_span_fraction": _r(pl.y_inclinacion / b2, 6),
        "tip_rake_tip_chord_m": _r(pl.cuerda_final),
        "te_break_span_fraction": None if quiebros[0][0] is None else _r(quiebros[0][0] / b2, 6),
        "te_break_chord_offset_m": None if quiebros[0][1] is None else _r(quiebros[0][1]),
        "te_break_2_span_fraction": None if quiebros[1][0] is None else _r(quiebros[1][0] / b2, 6),
        "te_break_2_chord_offset_m": None if quiebros[1][1] is None else _r(quiebros[1][1]),
        "dihedral_stations": diedro,
        "thickness_stations": espesores,
        "wing_profile_interpolation": "linear",
        "root_airfoil": aj_raiz.nombre,
        "tip_airfoil": aj_punta.nombre,
        "airfoil_class": "supercritical",
        "n_subdivisions": 24,
    }
    design = {
        "span_m": _r(2.0 * b2),
        "root_chord_m": _r(pl.cuerda_raiz),
        "break_chord_m": _r(pl.cuerda_quiebro),
        "tip_chord_m": _r(pl.cuerda_punta_recta),
        "sweep_deg": _r(math.degrees(math.atan(pl.tan_exterior)), 4),
        "tip_twist_deg": _r(torsion[n - 1], 3),
        "fuselage_length_m": _r(L),
    }

    # Estabilizador horizontal: trapecio desde la raíz expuesta hasta la punta.
    est = o.estabilizador
    kr = indice_raiz_estabilizador(est)
    er, et = est[kr], est[-1]
    ce = cor.estabilizador
    empennage = {
        "tail_airfoil": o.perfil_cola,
        "n_subdivisions": 6,
        "hstab_offset_from_tail_m": _r(L - er.x_ba - ce.get("x", 0.0)),
        "hstab_root_le_x_m": _r(er.x_ba + ce.get("x", 0.0)),
        "hstab_root_station_y_m": _r(er.y),
        "hstab_z_m": _r(er.z_ba - Z + ce.get("z", 0.0)),
        "hstab_root_chord_m": _r(er.cuerda + ce.get("c", 0.0)),
        "hstab_tip_chord_m": _r(et.cuerda + ce.get("ct", 0.0)),
        "hstab_root_twist_deg": _r(er.torsion_deg, 3),
        "hstab_tip_twist_deg": _r(et.torsion_deg, 3),
        "hstab_tip_le_m": [_r(et.x_ba - er.x_ba + ce.get("tx", 0.0)),
                           _r(et.y + ce.get("ty", 0.0)),
                           _r(et.z_ba - er.z_ba + ce.get("tz", 0.0))],
    }

    # Deriva: tramo recto desde su raíz; la aleta dorsal cubre lo inferior.
    der = o.deriva
    kv = indice_raiz_deriva(der)
    vr, vt, v0 = der[kv], der[-1], der[0]
    cv = cor.deriva
    empennage.update({
        "vstab_offset_from_tail_m": _r(L - vr.x_ba - cv.get("x", 0.0)),
        "vstab_root_le_x_m": _r(vr.x_ba + cv.get("x", 0.0)),
        "vstab_z_m": _r(vr.z_ba - Z + cv.get("z", 0.0)),
        "vstab_root_chord_m": _r(vr.cuerda + cv.get("c", 0.0)),
        "vstab_tip_chord_m": _r(vt.cuerda + cv.get("ct", 0.0)),
        "vstab_tip_le_m": [_r(vt.x_ba - vr.x_ba + cv.get("tx", 0.0)), 0.0,
                           _r(vt.z_ba - vr.z_ba + cv.get("tz", 0.0))],
    })
    if kv > 0:
        empennage.update({
            "vstab_dorsal_x_start_m": _r(v0.x_ba + cv.get("dx", 0.0)),
            "vstab_dorsal_height_m": _r(vr.z_ba - v0.z_ba + cv.get("dh", 0.0)),
            "vstab_dorsal_in_aero": False,
        })

    # Fuselaje: parámetros globales, una sección por estación definida y las 20
    # secciones paramétricas de ALAS sustituidas por las del origen en su abscisa
    # (sin ellas, ALAS interpone su forma paramétrica entre las del origen).
    f = o.fuselaje
    x0 = f[0].x
    w_max = max(s.anchura for s in f)
    cil = [s for s in f if abs(s.z_centro - Z) < 1e-3 and s.anchura > 0.99 * w_max]
    quilla = Z - cil[0].altura / 2.0
    tras_quilla = [s.x for s in f if s.x > cil[0].x and s.z_centro - s.altura / 2.0 > quilla + 0.01]
    cabina_x, cono = CABINA_INICIO_M, CONO_COLA_M
    x_gen = estaciones_generadas(_r(cabina_x), _r(cono), L)
    cf, cg = cor.fuselaje, cor.generadas

    def seccion(s: mv.SeccionFuselaje, c: dict[str, float]) -> dict:
        return {
            "x_fraction": _r((s.x - x0) / L, 7),
            "width_m": _r(max(s.anchura + c.get("w", 0.0), 0.02)),
            "height_m": _r(max(s.altura + c.get("h", 0.0), 0.02)),
            "z_m": _r(s.z_centro - Z + c.get("z", 0.0)),
            "shape": _r(min(max(s.exponente, 1.5), 4.0), 3),
        }

    propias = [seccion(s, cf.get(i, {})) for i, s in enumerate(f) if 0 < i < len(f) - 1]
    ocupadas = [s.x - x0 for s in f]
    joroba = [seccion(_seccion_fuselaje_en(o.fuselaje_denso, x0 + float(x)), {})
              for x in estaciones_joroba(JOROBA)
              if min(abs(float(x) - y) for y in ocupadas) > 1.0e-4]
    fuselage = {
        "diameter_m": _r(cil[0].anchura),
        "height_m": _r(cil[0].altura),
        "nose_z_m": _r(f[0].z_centro - Z),
        "cabin_start_x_m": _r(cabina_x),
        "cabin_z_m": 0.0,
        "tailcone_length_m": _r(cono),
        "tail_z_m": _r(f[-1].z_centro - Z),
        "belly_upsweep_length_m": _r(cono),
        **JOROBA,
        "custom_sections": sorted(propias + joroba, key=lambda s: s["x_fraction"]),
        "generated_sections": [seccion(_seccion_fuselaje_en(o.fuselaje_denso, x0 + x), cg.get(k, {}))
                               for k, x in enumerate(x_gen)],
        "n_subdivisions": 12,
    }

    # Góndolas: posición por motor; la toma se referencia al borde de ataque.
    g = o.gondolas
    ba_gondola, _ = pl.bordes(np.array([n_.y for n_ in g]))
    tomas = [float(xb - n_.x_labio) for xb, n_ in zip(ba_gondola, g)]
    # Los nodos de cada góndola pueden diferir: se reduce la silueta media.
    x_perfil = g[0].x_silueta
    r_media = np.mean([np.interp(x_perfil, n_.x_silueta, n_.r_silueta) for n_ in g], axis=0)
    r_media /= np.mean([n_.radio_max for n_ in g])
    nodos = reducir_silueta(x_perfil, r_media, len(g[0].perfil))
    x_perfil, perfil_medio = x_perfil[nodos], r_media[nodos]
    z_motor = [n_.z - Z + cor.gondolas_z.get(k, 0.0) for k, n_ in enumerate(g)]
    engine = {
        "nacelle_profile": [[_r(x, 3), _r(r, 4)] for x, r in zip(x_perfil, perfil_medio)],
        "radius_scale_m": _r(np.mean([n_.radio_max for n_ in g])),
        "spanwise_positions_m": [v for n_ in g for v in (_r(n_.y), _r(-n_.y))],
        "z_m": _r(np.mean(z_motor)),
        "z_per_engine_m": [v for zk in z_motor for v in (_r(zk),) * 2],
        "inlet_x_offset_m": _r(np.mean(tomas) + cor.toma_motor),
    }
    return {"wing": wing, "empennage": empennage, "fuselage": fuselage,
            "engine": engine, "design": design,
            "_info": {"z_eje": Z, "longitud": L, "quiebro": kb, "raiz_est": kr,
                      "raiz_deriva": kv, "tomas": tomas, "planta": pl,
                      "torsion": torsion, "diedro": diedro_i, "espesor": espesor_i,
                      "torsion_objetivo": {0: tw0, kb: twk, n - 1: twt},
                      "x_generadas": x_gen, "perfiles": (aj_raiz, aj_punta)}}


# ---------------------------------------------------------------------------
# Edición del YAML base conservando comentarios
# ---------------------------------------------------------------------------

_CLAVE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):(\s|$)")


def _sangria(linea: str) -> int:
    return len(linea) - len(linea.lstrip(" "))


def localizar(lineas: list[str], ruta: list[str]) -> tuple[int, int, int] | None:
    """Bloque [inicio, fin) de una clave, con sus comentarios previos.

    Devuelve también la sangría de la clave. Las listas en estilo de bloque
    pueden ir a la misma sangría que su clave, como las escribe PyYAML.
    """
    ini, fin, sangria = 0, len(lineas), -1
    i_clave = None
    for clave in ruta:
        i_clave = None
        hijo = None
        for i in range(ini, fin):
            texto = lineas[i]
            if not texto.strip() or texto.lstrip().startswith("#"):
                continue
            s = _sangria(texto)
            if s <= sangria:
                break
            if hijo is None:
                hijo = s
            m = _CLAVE.match(texto)
            if m and s == hijo and m.group(2) == clave:
                i_clave = i
                break
        if i_clave is None:
            return None
        sangria = _sangria(lineas[i_clave])
        ini, fin = i_clave + 1, len(lineas)
        for j in range(i_clave + 1, len(lineas)):
            t = lineas[j]
            if not t.strip() or t.lstrip().startswith("#"):
                continue
            s = _sangria(t)
            if s < sangria or (s == sangria and not t.lstrip().startswith("- ")):
                fin = j
                break
        # Las líneas en blanco o comentarios finales pertenecen al bloque siguiente.
        while fin > ini and (not lineas[fin - 1].strip() or lineas[fin - 1].lstrip().startswith("#")):
            fin -= 1
    inicio = i_clave
    while inicio > 0 and lineas[inicio - 1].lstrip().startswith("#") and _sangria(lineas[inicio - 1]) == sangria:
        inicio -= 1
    return inicio, fin, sangria


def _volcar(clave: str, valor, sangria: int, comentario: str | None) -> list[str]:
    pre = " " * sangria
    texto = yaml.safe_dump({clave: valor}, sort_keys=False, allow_unicode=True,
                           default_flow_style=False, width=200).rstrip("\n").split("\n")
    salida = [f"{pre}# {c}" for c in (comentario or "").split("\n") if comentario]
    return salida + [pre + t for t in texto]


def sustituir_bloque(lineas: list[str], ruta: list[str], valores: dict,
                     notas: dict[str, str]) -> list[str]:
    """Reescribe por completo el bloque de ``ruta`` con las claves dadas."""
    inicio, fin, s = localizar(lineas, ruta)
    nuevo = [" " * s + f"{ruta[-1]}:"]
    for clave, valor in valores.items():
        nuevo += _volcar(clave, valor, s + 2, notas.get(clave))
    return lineas[:inicio] + nuevo + lineas[fin:]


def reemplazar(lineas: list[str], ruta: list[str], valor, comentario: str | None = None,
               despues_de: str | None = None) -> list[str]:
    """Sustituye (o inserta tras ``despues_de``) la clave indicada."""
    pos = localizar(lineas, ruta)
    if pos is None:
        ref = localizar(lineas, ruta[:-1] + [despues_de]) if despues_de else None
        padre = localizar(lineas, ruta[:-1])
        if ref is None and padre is None:
            raise KeyError("/".join(ruta))
        if ref is not None:
            i, s = ref[1], ref[2]
        else:
            i, s = padre[1], padre[2] + 2
        return lineas[:i] + _volcar(ruta[-1], valor, s, comentario) + lineas[i:]
    inicio, fin, s = pos
    return lineas[:inicio] + _volcar(ruta[-1], valor, s, comentario) + lineas[fin:]


CABECERA = """\
# ═══════════════════════════════════════════════════════════════
# Boeing 747-8 Intercontinental: configuración ALAS v1.5.0 traducida del
# modelo OpenVSP {modelo}
# ═══════════════════════════════════════════════════════════════
#
# Generada por 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py. No editar a mano la
# geometría: se regenera desde el .vsp3.
#
# Geometría (geometry.wing, geometry.empennage, geometry.fuselage, posición y
# silueta de las góndolas y optimizer.design_space.initial_design): muestreada
# de las superficies del .vsp3, cuyas fuentes recoge
# 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/LEEME.md (ACAP D6-58326-3 rev. E, modelo 748.blend
# escalado, perfiles NASA SC(2) de TP-2969).
#
# Perfiles del ala: ALAS v1.5.0 solo resuelve por nombre perfiles de su corpus
# (no rutas a .dat por línea de comandos), así que cada estación usa el SC(2)
# del corpus más parecido al perfil del .vsp3 (mezclas SC(2) por estación).
# Diferencia de forma y de espesor por estación en el informe.
#
# Resto de datos (requisitos, motor, masas, tren, cabina, misión, combustible):
# los de {base}, con sus fuentes en los comentarios.
#
# Ejes de ALAS: x hacia atrás desde el morro, y hacia la punta derecha, z hacia
# arriba desde el eje del fuselaje, que en el .vsp3 está a {z_eje:.4f} m del
# suelo (tramo de sección constante).
#
# Componentes del .vsp3 sin equivalente en ALAS (no traducidos):
#   {no_traducidos}
#
# Cotas del ACAP que prevalecen sobre el .vsp3 (CotasAcap del traductor):
# longitud del fuselaje y eje y toma de las góndolas.
#
# Desviaciones de la reconstrucción de ALAS frente al .vsp3: véase
# {informe}.
#
# Uso sin optimizar:
#   alas_v1.5.0.exe --config {salida} --no-optimize --output outputs/b747_8i_vsp3 --plots
"""


def componer(base: str, p: dict, o: Origen, modelo: Path, salida: Path, base_ruta: Path,
             informe: Path) -> str:
    lineas = base.split("\n")
    primera = next(i for i, t in enumerate(lineas) if _CLAVE.match(t))
    def rel(r: Path) -> str:
        r = Path(r).resolve()
        return r.relative_to(RAIZ).as_posix() if r.is_relative_to(RAIZ) else r.as_posix()

    cab = CABECERA.format(
        modelo=modelo.name, base=rel(base_ruta),
        z_eje=p["_info"]["z_eje"], no_traducidos=",\n#   ".join(o.no_traducidos) or "ninguno",
        informe=rel(informe), salida=rel(salida))
    lineas = cab.rstrip("\n").split("\n") + [""] + lineas[primera:]

    i = p["_info"]
    w, e, f, g, d = p["wing"], p["empennage"], p["fuselage"], p["engine"], p["design"]
    pl = i["planta"]
    acap = o.cotas_acap
    notas_ala = {
        "root_datum_x_m":
            "vsp3, componente del ala: borde de ataque de la estación de raíz (y = 0). La\n"
            "torsión es la de la cuerda borde de ataque-borde de salida.",
        "root_twist_deg":
            "Torsión lineal a tramos (ley de ALAS): raíz y quiebro del .vsp3, punta ajustada\n"
            "por mínimos cuadrados a las estaciones exteriores; sesgo de reconstrucción\n"
            "de ALAS restado en la calibración.",
        "break_span_fraction": f"vsp3: estación {i['quiebro']}, quiebro del borde de salida en planta.",
        "side_of_body_span_fraction":
            "Sin estación de costado de fuselaje: el tramo interior del .vsp3 es recto.",
        "inboard_le_sweep_deg":
            "Planta: borde de ataque interior recto de raíz a quiebro. El exterior, la\n"
            "inclinación de punta y los quiebros del borde de salida se ajustan por\n"
            "minimax a los bordes del .vsp3 entre quiebro y punta (error máximo\n"
            f"{pl.error:.3f} m)"
            + (f", con el borde de salida de la punta en {o.x_bs_punta:.2f} m (ACAP,\n"
               "fig. 2.2.2)" if o.x_bs_punta is not None else "")
            + ". outboard_le_sweep_deg no se lee con kink_span_fraction:\n"
            "la flecha exterior es optimizer.design_space.initial_design.sweep_deg.",
        "tip_rake_start_span_fraction":
            "Punta inclinada: el borde de ataque retrocede en línea recta desde aquí.",
        "te_break_span_fraction":
            "Quiebros exteriores del borde de salida: cuerda añadida a la recta de\n"
            "quiebro a punta.",
        "dihedral_stations":
            "vsp3: altura del borde de ataque de cada estación definida, salvo las que\n"
            "distan menos de 0.03 de semienvergadura del quiebro (separación mínima de\n"
            "ALAS); ajustada en la calibración.",
        "thickness_stations":
            "t/c del .vsp3 en cada estación frente al del perfil base de ALAS (el de raíz\n"
            "hasta el quiebro y la mezcla raíz-punta por fuera), ajustado en la\n"
            "calibración. Sin estación en la punta (η = 1): ALAS v1.5.0 no dimensiona\n"
            "entonces el ala a resistencia; se mantiene la escala de la última.",
        "wing_profile_interpolation": "Interpolación lineal entre secciones, como el loft del .vsp3.",
        "root_airfoil":
            "SC(2) del corpus más próximo, con el espesor escalado, a los perfiles de raíz\n"
            "y punta del .vsp3.",
    }
    lineas = sustituir_bloque(lineas, ["geometry", "wing"], w, notas_ala)

    notas_cola = {
        "tail_airfoil": "vsp3: perfil de estabilizador y deriva.",
        "hstab_offset_from_tail_m":
            f"vsp3: raíz expuesta del estabilizador en la estación {i['raiz_est']} (cuerda máxima);\n"
            "las estaciones interiores son el relleno oculto en el cono de cola.",
        "vstab_offset_from_tail_m":
            f"vsp3: deriva desde la estación {i['raiz_deriva']}, inicio del borde de ataque recto;\n"
            "ALAS prolonga la raíz hasta el fuselaje. Lo inferior es la aleta dorsal.",
        "vstab_dorsal_x_start_m": "vsp3: aleta dorsal desde la estación inferior de la deriva.",
    }
    lineas = sustituir_bloque(lineas, ["geometry", "empennage"], e, notas_cola)

    notas_fus = {
        "diameter_m": "vsp3: anchura y altura del tramo de sección constante.",
        "nose_z_m": "vsp3: altura de las puntas de morro y de cola sobre el eje.",
        "cabin_start_x_m": "Extensión de la cabina de la configuración base: fija el suelo disponible.",
        "belly_upsweep_length_m": "Igual al cono de cola: un valor mayor deforma el fuselaje.",
        "hump_height_m": "Joroba y cubierta superior: vsp3 y ACAP, véase JOROBA en el traductor.",
        "custom_sections":
            "vsp3: una sección por estación definida del fuselaje (anchura y altura totales,\n"
            "centro sobre el eje y exponente de superelipse ajustado a 45°). Incluye la joroba.",
        "generated_sections":
            "vsp3: las 20 secciones paramétricas de ALAS (10 de morro, inicio del cono de\n"
            "cola y 9 de cono) con la sección del .vsp3 en su abscisa; ajustadas en la\n"
            "calibración.",
    }
    lineas = sustituir_bloque(lineas, ["geometry", "fuselage"], f, notas_fus)

    notas_motor = {
        "nacelle_profile":
            "vsp3: silueta exterior de capó y núcleo (media de las dos góndolas),\n"
            "x desde el labio y radio relativo a radius_scale_m.",
        "radius_scale_m": "vsp3: radio exterior máximo del capó.",
        "spanwise_positions_m": ("ACAP, fig. 2.2.2: eje de cada góndola (11.93 y 21.18 m)."
                                 if acap else "vsp3: eje de cada góndola."),
        "z_m": "vsp3: altura media del eje de las góndolas; z_per_engine_m da la de cada una\n"
               "(ajustada en la calibración).",
        "inlet_x_offset_m":
            ("ACAP, fig. 2.2.2: tomas a 27.25 y 35.86 m del morro. Retroceso medio del\n"
             "labio respecto al borde de ataque en la estación de cada góndola ({}).\n"
             "ALAS admite un solo valor: cada toma queda a la mitad de la diferencia." if acap else
             "vsp3: retroceso medio del labio respecto al borde de ataque en la estación\n"
             "de cada góndola ({}). ALAS admite un solo valor.").format(
                ", ".join(f"{t:.3f} m" for t in i["tomas"])),
    }
    for clave, prev in [("nacelle_profile", None), ("radius_scale_m", None),
                        ("spanwise_positions_m", None), ("z_m", None),
                        ("z_per_engine_m", "z_m"), ("inlet_x_offset_m", None)]:
        lineas = reemplazar(lineas, ["geometry", "engine", clave], g[clave],
                            notas_motor.get(clave), despues_de=prev)

    notas_diseno = {
        "span_m": "vsp3: envergadura y cuerdas de raíz y quiebro.",
        "tip_chord_m":
            "Cuerda de punta de la planta recta de quiebro a punta; la de la punta\n"
            "inclinada es geometry.wing.tip_rake_tip_chord_m.",
        "sweep_deg": "Flecha del borde de ataque exterior, ajustada por minimax (geometry.wing).",
        "tip_twist_deg": "Torsión de punta de la ley lineal a tramos (geometry.wing).",
        "fuselage_length_m": ("ACAP, fig. 2.2.2: longitud del fuselaje (74.22 m); secciones del\n"
                              ".vsp3 escaladas a ella." if acap
                              else "vsp3: longitud del componente del fuselaje."),
    }
    for clave in d:
        lineas = reemplazar(lineas, ["optimizer", "design_space", "initial_design", clave],
                            d[clave], notas_diseno.get(clave))

    lineas = reemplazar(lineas, ["mses", "mses_dir"], str(MSES_DIR),
                        "MSES del grupo, en Herramientas_externas/mses.")
    return "\n".join(lineas)



# ---------------------------------------------------------------------------
# Comparación con la exportación de ALAS y calibración
# ---------------------------------------------------------------------------

def ejecutar_alas(config: Path, salida: Path, cpacs: Path | None = None) -> Path:
    """Ejecuta ALAS sin optimizar y devuelve el .vsp3 que exporta.

    Con ``cpacs``, la geometría se toma de ese documento en lugar del YAML.
    """
    datos = yaml.safe_load(config.read_text(encoding="utf-8"))
    for bloque in ("mses", "structures", "mission"):
        datos.setdefault(bloque, {})["enabled"] = False
    datos["downstream"] = {"openvsp": True, "vspaero": False, "avl": False, "flowunsteady": False}
    salida.mkdir(parents=True, exist_ok=True)
    prueba = salida / "config_calibracion.yaml"
    prueba.write_text(yaml.safe_dump(datos, sort_keys=False, allow_unicode=True), encoding="utf-8")
    entrada = ["--cpacs-input", str(cpacs)] if cpacs else []
    r = subprocess.run([str(ALAS_EXE), "-c", str(prueba), *entrada, "-o", str(salida), "--no-optimize",
                        "--no-baseline", "--no-mission", "--quiet"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    vsp3 = salida / "openvsp" / "optimized_aircraft.vsp3"
    if not vsp3.exists():
        raise RuntimeError(f"ALAS no exportó el .vsp3:\n{r.stdout[-3000:]}\n{r.stderr[-2000:]}")
    return vsp3


def _ordenar(sec: list, clave) -> tuple[np.ndarray, list]:
    orden = sorted(sec, key=clave)
    q, unicos = np.unique([clave(s) for s in orden], return_index=True)
    return q, [orden[k] for k in unicos]


_CAMPOS_ALA = (("ba", lambda s: s.x_ba), ("bs", lambda s: s.x_ba + s.cuerda),
               ("z", lambda s: s.z_ba), ("c", lambda s: s.cuerda),
               ("tw", lambda s: s.torsion_deg), ("t", lambda s: s.espesor_rel))


def _interp_secciones(sec: list[mv.SeccionAla], eje: str, valores) -> dict[str, np.ndarray]:
    """Magnitudes de sección interpoladas en ``y`` (alas) o en ``z`` (derivas)."""
    q, orden = _ordenar(sec, {"y": lambda s: s.y, "z": lambda s: s.z_ba}[eje])
    return {nombre: np.interp(valores, q, [f(s) for s in orden]) for nombre, f in _CAMPOS_ALA}


def _interp_fuselaje(sec: list[mv.SeccionFuselaje], valores) -> dict[str, np.ndarray]:
    q, orden = _ordenar(sec, lambda s: s.x)
    return {nombre: np.interp(valores, q, [f(s) for s in orden])
            for nombre, f in (("w", lambda s: s.anchura), ("h", lambda s: s.altura),
                              ("z", lambda s: s.z_centro))}


def comparar(o: Origen, p: dict, vsp3_alas: Path, n_denso: int = 600) -> dict:
    """Desviaciones (ALAS - origen) en ejes de ALAS.

    Cada elemento se compara en una malla densa, no solo en las estaciones del
    origen, para detectar también lo que ALAS interpone entre ellas. Las
    desviaciones en las estaciones se interpolan de la malla densa.
    """
    info = p["_info"]
    Z = info["z_eje"]
    md = mv.ModeloVsp(vsp3_alas)

    # Ala: el origen es lineal entre estaciones definidas (loft de OpenVSP).
    # Las tapas de extremo dan muchas secciones en la misma y con espesor
    # creciente: de cada y se conserva la más gruesa.
    por_y: dict[float, mv.SeccionAla] = {}
    for s in mv.secciones_ala(md, ALAS_ALA, nu=1201, nw=161):
        clave = round(s.y, 6)
        if s.y >= -1e-9 and (clave not in por_y or s.espesor_rel > por_y[clave].espesor_rel):
            por_y[clave] = s
    ala = list(por_y.values())
    b2 = min(o.ala[-1].y, max(s.y for s in ala))
    yy = np.linspace(0.0, b2, n_denso)
    a, r = _interp_secciones(ala, "y", yy), _interp_secciones(o.ala, "y", yy)
    r["z"] = r["z"] - Z
    dif_ala = {"y": yy, **{k: a[k] - r[k] for k in ("ba", "bs", "z", "c", "tw", "t")},
               "t_rel": a["t"] / r["t"]}
    ba_mod, bs_mod = info["planta"].bordes(yy)
    dif_ala["modelo"] = float(max(np.max(np.abs(a["ba"] - ba_mod)), np.max(np.abs(a["bs"] - bs_mod))))
    kb, n = info["quiebro"], len(o.ala)
    y_ley = [o.ala[0].y, o.ala[kb].y, o.ala[-1].y]
    ley = np.interp(yy, y_ley, [info["torsion_objetivo"][i] for i in (0, kb, n - 1)])
    dif_ala["tw_ley"] = a["tw"] - ley

    # Fuselaje: muestreo denso de ambos en las mismas abscisas.
    x0 = o.fuselaje[0].x
    xx = np.linspace(0.05, o.longitud - 0.05, 2 * n_denso)
    fa = _interp_fuselaje(mv.secciones_fuselaje(md, ALAS_FUSELAJE, nu=1501, nw=145), xx)
    fo = _interp_fuselaje(o.fuselaje_denso, xx + x0)
    fo["z"] = fo["z"] - Z
    dif_fus = {"x": xx, **{k: fa[k] - fo[k] for k in ("w", "h", "z")}}

    kr = info["raiz_est"]
    est_o = o.estabilizador[kr:]
    est = [s for s in mv.secciones_ala(md, ALAS_ESTABILIZADOR, nu=601) if s.y >= -1e-9]
    ye = np.linspace(est_o[0].y, min(est_o[-1].y, max(s.y for s in est)), n_denso // 2)
    e, eo = _interp_secciones(est, "y", ye), _interp_secciones(est_o, "y", ye)
    dif_est = {"y": ye, "x": e["ba"] - eo["ba"], "z": e["z"] - (eo["z"] - Z), "c": e["c"] - eo["c"]}

    der = mv.secciones_ala(md, ALAS_DERIVA, nu=601)
    zo = np.array([s.z_ba for s in o.deriva])
    zv = np.linspace(zo[0], min(zo[-1], max(s.z_ba for s in der) + Z), n_denso // 2)
    v, vo = _interp_secciones(der, "z", zv - Z), _interp_secciones(o.deriva, "z", zv)
    # La exportación de ALAS a OpenVSP no incluye la aleta dorsal: por debajo de
    # la raíz de la deriva prolonga su borde de ataque recto hasta el fuselaje.
    dif_der = {"z": zv - Z, "x": v["ba"] - vo["ba"], "c": v["c"] - vo["c"],
               "z_raiz": o.deriva[info["raiz_deriva"]].z_ba - Z}

    gond = []
    for nombre in md.nombres:
        if nombre.startswith("Nacelle"):
            lo, hi = md.caja(nombre)
            gond.append((0.5 * (lo[1] + hi[1]), 0.5 * (lo[2] + hi[2]), lo[0], hi[0], 0.5 * (hi[2] - lo[2]), nombre))
    dif_gon = []
    for g in o.gondolas:
        cand = min(gond, key=lambda t: abs(t[0] - g.y))
        xs = np.linspace(cand[2], cand[3], 300)
        r_alas = envolvente_radial([md.malla(cand[5], 121, 121)], cand[0], cand[1], xs)
        r_orig = np.interp((xs - cand[2]) / (cand[3] - cand[2]) * g.longitud, g.x_silueta, g.r_silueta)
        dif_gon.append({"y": g.y, "dy": cand[0] - g.y, "dz": cand[1] - (g.z - Z),
                        "dsilueta": float(np.abs(r_alas - r_orig).max()),
                        "dx_labio": cand[2] - g.x_labio,
                        "dlong": (cand[3] - cand[2]) - g.longitud, "dr": cand[4] - g.radio_max})
    return {"ala": dif_ala, "fuselaje": dif_fus, "estabilizador": dif_est,
            "deriva": dif_der, "gondolas": dif_gon}


def en_estaciones(d: dict, o: Origen) -> dict[str, np.ndarray]:
    """Desviaciones del ala interpoladas en las estaciones del origen."""
    a, y = d["ala"], np.array([s.y for s in o.ala])
    return {k: np.interp(y, a["y"], a[k]) for k in ("ba", "bs", "z", "c", "tw", "tw_ley", "t", "t_rel")}


def resumen(d: dict) -> dict[str, float]:
    m = lambda v: float(np.max(np.abs(v)))  # noqa: E731
    a, f = d["ala"], d["fuselaje"]
    sobre = d["deriva"]["z"] >= d["deriva"]["z_raiz"] - 1e-9
    return {
        "ala_ba": m(a["ba"]), "ala_bs": m(a["bs"]), "ala_z": m(a["z"]),
        "ala_tw": m(a["tw"]), "ala_tc": m(a["t"]),
        "fus_w": m(f["w"]), "fus_h": m(f["h"]), "fus_z": m(f["z"]),
        "est_x": m(d["estabilizador"]["x"]), "est_z": m(d["estabilizador"]["z"]),
        "est_c": m(d["estabilizador"]["c"]),
        "der_x": m(d["deriva"]["x"][sobre]), "der_c": m(d["deriva"]["c"][sobre]),
        "gon_x": max(abs(g["dx_labio"]) for g in d["gondolas"]),
        "gon_yz": max(max(abs(g["dy"]), abs(g["dz"])) for g in d["gondolas"]),
        "gon_sil": max(g["dsilueta"] for g in d["gondolas"]),
    }


def corregir(cor: Correcciones, d: dict, p: dict, o: Origen) -> Correcciones:
    """Resta a cada entrada la desviación que produjo (punto fijo).

    La planta no se corrige: la reproduce la ley de ALAS (``PlantaAla``), cuya
    concordancia con la exportación se comprueba en ``d["ala"]["modelo"]``.
    """
    nueva = copy.deepcopy(cor)
    info = p["_info"]
    kb, n = info["quiebro"], len(o.ala)
    e = en_estaciones(d, o)
    for i in (0, kb, n - 1):
        c = nueva.ala.setdefault(i, {})
        c["tw"] = c.get("tw", 0.0) - float(e["tw_ley"][i])
    for i in sorted({0, kb, n - 1, *info["diedro"]}):
        c = nueva.ala.setdefault(i, {})
        c["z"] = c.get("z", 0.0) - float(e["z"][i])
    for i in info["espesor"]:
        c = nueva.ala.setdefault(i, {})
        c["t"] = c.get("t", 1.0) / float(e["t_rel"][i])

    fz, x0 = d["fuselaje"], o.fuselaje[0].x
    puntos = [(nueva.fuselaje, i, s.x - x0) for i, s in enumerate(o.fuselaje) if 0 < i < len(o.fuselaje) - 1]
    puntos += [(nueva.generadas, k, x) for k, x in enumerate(info["x_generadas"])]
    for destino, k, x in puntos:
        c = destino.setdefault(k, {})
        for clave in ("w", "h", "z"):
            c[clave] = c.get(clave, 0.0) - float(np.interp(x, fz["x"], fz[clave]))

    est, ce = d["estabilizador"], nueva.estabilizador
    ce["x"] = ce.get("x", 0.0) - float(est["x"][0])
    ce["z"] = ce.get("z", 0.0) - float(est["z"][0])
    ce["c"] = ce.get("c", 0.0) - float(est["c"][0])
    ce["ct"] = ce.get("ct", 0.0) - float(est["c"][-1])
    ce["tx"] = ce.get("tx", 0.0) - float(est["x"][-1] - est["x"][0])
    ce["tz"] = ce.get("tz", 0.0) - float(est["z"][-1] - est["z"][0])

    v, cv = d["deriva"], nueva.deriva
    z_raiz = o.deriva[info["raiz_deriva"]].z_ba - info["z_eje"]
    dx_r = float(np.interp(z_raiz, v["z"], v["x"]))
    dc_r = float(np.interp(z_raiz, v["z"], v["c"]))
    cv["x"] = cv.get("x", 0.0) - dx_r
    cv["c"] = cv.get("c", 0.0) - dc_r
    cv["ct"] = cv.get("ct", 0.0) - float(v["c"][-1])
    cv["tx"] = cv.get("tx", 0.0) - float(v["x"][-1] - dx_r)

    for k, g in enumerate(d["gondolas"]):
        nueva.gondolas_z[k] = nueva.gondolas_z.get(k, 0.0) - g["dz"]
    nueva.toma_motor -= float(np.mean([g["dx_labio"] for g in d["gondolas"]]))
    return nueva


def tabla_informe(o: Origen, p: dict, d: dict, historia: list[dict]) -> str:
    """Informe Markdown de desviaciones finales."""
    f, est, v = d["fuselaje"], d["estabilizador"], d["deriva"]
    e = en_estaciones(d, o)
    pl: PlantaAla = p["_info"]["planta"]
    x0 = o.fuselaje[0].x
    lin = ["# Desviaciones de ALAS v1.5.0 frente al .vsp3", "",
           "Generado por `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py`. Desviación = geometría que",
           "reconstruye ALAS (su .vsp3 exportado) menos la del modelo de origen, ambas",
           "muestreadas con `muestreo_vsp.py` en mallas densas (también entre estaciones).", ""]
    if o.cotas_acap:
        lin += ["El origen lleva las cotas del ACAP (`CotasAcap`): fuselaje escalado a 74.22 m",
                "de longitud, colas desplazadas con la punta de la cola y",
                "góndolas en su eje y su toma"
                + (", con el borde de salida de la punta del ala impuesto." if o.x_bs_punta is not None
                   else "; la planta del ala sigue al .vsp3."), ""]
    lin += [
           "## Convergencia de la calibración", "",
           "| Iteración | " + " | ".join(historia[0]) + " |",
           "|---" * (len(historia[0]) + 1) + "|"]
    for k, h in enumerate(historia):
        lin.append(f"| {k} | " + " | ".join(f"{val:.3f}" for val in h.values()) + " |")
    lin += ["", "Máximos absolutos en la malla densa: posiciones y cuerdas en m, torsión en grados,",
            "espesor relativo en fracción de cuerda.", "",
            "## Ala", "",
            f"Planta ajustada (minimax de bordes exteriores): error máximo previsto {pl.error:.3f} m;",
            f"diferencia entre la planta exportada por ALAS y la ley ajustada: {d['ala']['modelo']:.3f} m.",
            "La torsión de ALAS es lineal a tramos entre raíz, quiebro y punta.", "",
            "| Estación, y (m) | Δx BA (m) | Δx BS (m) | Δz BA (m) | Δtorsión (°) | Δ(t/c) |",
            "|---|---|---|---|---|---|"]
    lin += [f"| {s.y:.3f} | {e['ba'][i]:+.3f} | {e['bs'][i]:+.3f} | {e['z'][i]:+.3f} | "
            f"{e['tw'][i]:+.2f} | {e['t'][i]:+.4f} |" for i, s in enumerate(o.ala)]
    lin += ["", "## Fuselaje", "", "| Estación, x (m) | Δanchura (m) | Δaltura (m) | Δz centro (m) |",
            "|---|---|---|---|"]
    for s in o.fuselaje[1:-1]:
        x = s.x - x0
        val = [float(np.interp(x, f["x"], f[k])) for k in ("w", "h", "z")]
        lin.append(f"| {x:.3f} | {val[0]:+.3f} | {val[1]:+.3f} | {val[2]:+.3f} |")
    lin += ["", "## Estabilizador horizontal (tramo expuesto)", "",
            "| Estación, y (m) | Δx BA (m) | Δz BA (m) | Δcuerda (m) |", "|---|---|---|---|"]
    for s in o.estabilizador[p["_info"]["raiz_est"]:]:
        val = [float(np.interp(s.y, est["y"], est[k])) for k in ("x", "z", "c")]
        lin.append(f"| {s.y:.3f} | {val[0]:+.3f} | {val[1]:+.3f} | {val[2]:+.3f} |")
    lin += ["", "## Deriva", "",
            "Desviaciones máximas por encima de la raíz. Por debajo, la aleta dorsal del .vsp3",
            "no figura en la exportación de ALAS a OpenVSP (que prolonga el borde de ataque",
            "de la deriva hasta el fuselaje); ALAS la modela con vstab_dorsal_x_start_m y",
            "vstab_dorsal_height_m.", "",
            "| Estación, z (m) | Δx BA (m) | Δcuerda (m) |", "|---|---|---|"]
    for s in o.deriva:
        zs = s.z_ba - p["_info"]["z_eje"]
        val = [float(np.interp(zs, v["z"], v[k])) for k in ("x", "c")]
        lin.append(f"| {zs:.3f} | {val[0]:+.3f} | {val[1]:+.3f} |")
    lin += ["", "## Góndolas", "", "| Eje, y (m) | Δy (m) | Δz (m) | Δx labio (m) | Δlongitud (m) | Δradio (m) | Δsilueta máx. (m) |",
            "|---|---|---|---|---|---|---|"]
    lin += [f"| {g['y']:.3f} | {g['dy']:+.3f} | {g['dz']:+.3f} | {g['dx_labio']:+.3f} | {g['dlong']:+.3f} | {g['dr']:+.3f} | {g['dsilueta']:.3f} |"
            for g in d["gondolas"]]
    lin += ["", "## Componentes no traducidos", ""] + [f"- {n}" for n in o.no_traducidos] + [""]
    return "\n".join(lin)


def cabina_dos_cubiertas(texto: str) -> str:
    """Pasa la cabina de la configuración base a las 467 plazas del ACAP (p. 2-3).

    Con cubierta superior, ALAS coloca primero esa cubierta empezando por business
    y continúa la principal desde esa clase, de modo que la primera clase no se
    sienta. Por eso las 19 plazas de primera se declaran como business.
    """
    cambios = [
        (r"  # ACAP 2-3: 467 plazas.*?\n  num_passengers: 419\n",
         "  # ACAP 2-3: 467 plazas, de las que 48 business van en la cubierta superior.\n"
         "  # ALAS no sienta la primera clase con cubierta superior: sus 19 plazas se\n"
         "  # declaran como business (115 business y 352 turista).\n"
         "  num_passengers: 467\n"),
        (r"(first:\n\s*share_pct: 0\.0\n\s*count:) 19", r"\1 0"),
        (r"(business:\n\s*share_pct: 0\.0\n\s*count:) 48", r"\1 115"),
        (r"    # Carga de pago a la MZFW.*?\n    belly_cargo_kg: 31950\.0\n",
         "    # Carga de pago a la MZFW: 295 288 - 220 128 = 75 160 kg (ACAP 2-3).\n"
         "    # Pasajeros con equipaje de 16 kg: 115 · 106 + 352 · 100 = 47 390 kg.\n"
         "    # Bodega: 75 160 - 47 390 = 27 770 kg, menos los 791 kg que ALAS asigna de\n"
         "    # más a los pasajeros: 26 979 kg.\n"
         "    belly_cargo_kg: 26979.0\n"),
    ]
    for patron, nuevo in cambios:
        texto, n = re.subn(patron, nuevo, texto, flags=re.S)
        if n != 1:
            raise ValueError(f"Bloque de cabina no encontrado: {patron}")
    return texto


def calibrar_despegue(texto: str) -> str:
    """Sustituye el CLmax de despegue estimado por el calibrado con el ACAP.

    Con CLMAX_DESPEGUE, ALAS da una TODR de 3086 m a 987 000 lb, nivel del mar
    y día estándar; la figura 3.3.5 del ACAP da unos 3094 m.
    """
    patron = r"  cl_max_to: 2\.1\n  cl_max_to_source: '[^\n]*'\n"
    nuevo = (
        "  # Calibrado: TODR de ALAS de 3086 m frente a unos 3094 m de la figura 3.3.5\n"
        "  # del ACAP (987 000 lb, nivel del mar, día estándar).\n"
        f"  cl_max_to: {CLMAX_DESPEGUE}\n"
        "  cl_max_to_source: 'CALIBRATED: reproduces the ACAP D6-58326-3 Rev E Fig. 3.3.5 "
        "takeoff field length at 987,000 lb, sea level, standard day (about 3094 m)'\n"
    )
    texto, n = re.subn(patron, nuevo, texto)
    if n != 1:
        raise ValueError("CLmax de despegue de la configuración base no encontrado")
    return texto


def salida_desde_andrews(texto: str) -> str:
    """Sustituye la salida provisional de Boston por Andrews (KADW), ruta MD-1.

    KADW se lee de la biblioteca de aeropuertos de ALAS (my-airports/KADW.json):
    TODA de 3327.8 m, 85 m de elevación e ISA+15 °C (RP-03).
    """
    patron = r"# Ruta de la MD-1 de la memoria.*?\ndeparture_airport: Boston Logan \(KBOS\)\n"
    nuevo = (
        "# Ruta de la MD-1 de la memoria: Andrews (KADW)-Haneda (RJTT) por Alaska y el\n"
        "# Pacífico norte. ALAS la lee de Herramientas_externas/ALAS/alas/data/routes/KADW_RJTT.kml\n"
        "# (02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/ruta_md1_kml.py): 5975 nmi en WGS84 y 5961 nmi con la\n"
        "# esfera de ALAS. KADW procede de la biblioteca de aeropuertos de ALAS\n"
        "# (my-airports/KADW.json): TODA de 3327.8 m, 85 m de elevación e ISA+15 °C.\n"
        f"departure_airport: {SALIDA}\n"
    )
    texto, n = re.subn(patron, nuevo, texto, flags=re.S)
    if n != 1:
        raise ValueError("Aeropuerto de salida de la configuración base no encontrado")
    return texto


# Misión MD-1 de la memoria (capítulos 4, 7 y 8).
RUTA_MD1_NMI = 5961.2          # ruta KADW_RJTT.kml medida por ALAS (esfera de 6371 km)
# RP-01 (memoria, cap. 7): alcance mínimo de 5980 nmi. La ruta de la figura mide 5975.1
# nmi sobre el elipsoide WGS84 y 5961.2 con la esfera de ALAS; el requisito redondea a
# decenas hacia arriba y ALAS dimensiona con él.
ALCANCE_RP01_NMI = 5980.0
# Cierre de la masa de despegue con la misión, sin tope (optimizer.objective.mtow_sizing).
MTOW_SIZING_MD1 = "payload_adjusted"
# Límites de velocidad del 747-8: EASA TCDS IM.A.196, issue 19 (17 dic. 2024), sección 7,
# apartado III.9, p. 61: VMO/MMO 365/0.9 (KCAS).
VMO_KCAS = 365.0
VMO_M_S = round(VMO_KCAS * 1852.0 / 3600.0, 3)
MMO = 0.90
# Cargas por pata del ACAP [1], tab. 7.3 (747-8, peso máximo de rodaje de 990 000 lb): cuatro patas
# principales con 234 348 lb cada una con el centrado más retrasado, y 70 112 lb en el tren de morro
# con el más adelantado. Con el centrado más retrasado, el tren de morro soporta el resto.
PESO_RODAJE_LB = 990000.0
CARGA_PATA_ATRAS_LB = 234348.0
N_PATAS_PRINCIPALES = 4
FRACCION_PRINCIPAL_MAX = round(N_PATAS_PRINCIPALES * CARGA_PATA_ATRAS_LB / PESO_RODAJE_LB, 4)
FRACCION_MORRO_MIN = round(1.0 - FRACCION_PRINCIPAL_MAX, 4)
ALTERNATIVO_MD1_NMI = 33.0     # RP-06: Haneda-Narita (RJAA)
MACH_MD1 = 0.85                # RP-02 y cap. 8: crucero a M 0.85 en FL350
# Velocidad del sonido ISA a FL350 (10 668 m, 218.81 K) [ICAO Doc 7488]: 296.54 m/s.
MASA_PERSONA_MD1_KG = round((10255.0 + 3030.0) / 101.0, 3)  # RF-06 y RF-07, por persona
# ALAS v1.5.0 suma a la carga de pago la tara de los contenedores de bodega: con la
# MD-1 son 6 AKE y 492 kg (payload_layout.json), que se descuentan de RF-07.
TARA_ULD_MD1_KG = 492.0
BODEGA_MD1_KG = 2500.0 - TARA_ULD_MD1_KG
# RF-08: 18 000 kg de equipos permanentes de misión en la OEW. ALAS v1.5.0 no
# admite una masa fija en la OEW; se introduce como margen de masa en vacío de
# FLOPS, fracción de estructura, propulsión y sistemas (185 712 kg con la MTOW de
# 447 695 kg, design_database.json de la MD-1 sin margen).
EQUIPOS_RF08_KG = 18000.0
BASE_MARGEN_FLOPS_KG = 185712.2
MARGEN_RF08 = round(EQUIPOS_RF08_KG / BASE_MARGEN_FLOPS_KG, 5)
def tas_m0_85(altitud_m: float) -> float:
    """Velocidad verdadera (m/s) a M 0.85 a la altitud ISA indicada (troposfera)."""
    return round(MACH_MD1 * math.sqrt(1.4 * 287.05287 * (288.15 - 0.0065 * altitud_m)), 2)


TAS_CRUCERO_MD1_M_S = tas_m0_85(10668.0)
# Por encima de la tropopausa ISA (11 000 m, 216.65 K) la temperatura no varía.
# Niveles del crucero escalonado (FL310, FL330, FL350) como fracción de FL350 (10 668 m).
NIVEL_1_FRACCION = round(31.0 / 35.0, 6)
NIVEL_2_FRACCION = round(33.0 / 35.0, 6)
TAS_CRUCERO_ESTRATOSFERA_M_S = round(MACH_MD1 * math.sqrt(1.4 * 287.05287 * 216.65), 2)


def mision_md1(texto: str) -> str:
    """Pasa la misión y la carga de pago a las de la MD-1 de la memoria.

    - Ocupación (RF-01 a RF-06): 101 personas, todas carga de pago. Las de 105 kg
      (RF-01 y RF-04, 31) van en business y las de 100 kg (RF-02, RF-03 y RF-05,
      70) en turista. ALAS v1.5.0 pesa a todas con ``requirements.passenger_mass_kg``
      (equipaje facturado incluido), que toma la media de la MD-1.
    - Suministros y material diplomático de RF-07 (2500 kg) en bodega, menos la
      tara de contenedores que ALAS suma a la carga de pago.
    - Crucero único a FL350 y M 0.85, sin escalones; reservas de 14 CFR 121.645
      con el alternativo de Narita a 33 nmi (RP-06).

    - OEW: la que calcula ALAS con la cabina de 101 plazas más los 18 000 kg de
      equipos de RF-08, como margen de masa en vacío.
    """
    lineas = texto.split("\n")
    cambios = [
        (["requirements", "cruise_mach"], MACH_MD1,
         "Memoria, RP-02 y cap. 8: crucero de la MD-1 a M 0.85 en FL350."),
        (["requirements", "num_passengers"], 101,
         "Memoria, RF-06: 101 personas (30 tripulantes y 71 pasajeros), todas como\n"
         "carga de pago de la MD-1."),
        (["requirements", "passenger_mass_kg"], MASA_PERSONA_MD1_KG,
         "ALAS v1.5.0 asigna a cada persona esta masa, con el equipaje facturado\n"
         "incluido, y no la de su clase: media de la MD-1, (10 255 + 3030) / 101 kg\n"
         "(RF-06 y RF-07)."),
        (["cabin", "passenger", "first", "count"], 0, None),
        (["cabin", "passenger", "business", "count"], 31,
         "RF-01 (15) y RF-04 (16): 105 kg por persona con el equipaje de mano."),
        (["cabin", "passenger", "business", "mass_per_pax_kg"], 105.0, None),
        (["cabin", "passenger", "economy", "count"], 70,
         "RF-02 (30), RF-03 (28) y RF-05 (12): 100 kg por persona con el equipaje de mano."),
        (["cabin", "passenger", "economy", "mass_per_pax_kg"], 100.0, None),
        (["cabin", "passenger", "checked_bag_mass_kg"], 30.0,
         "RF-07: equipaje facturado de 30 kg por persona (3030 kg)."),
        (["cabin", "passenger", "belly_cargo_kg"], BODEGA_MD1_KG,
         "RF-07: material diplomático y suministros para 72 h (2500 kg), menos la tara de\n"
         f"los contenedores que ALAS suma a la carga de pago ({TARA_ULD_MD1_KG:.0f} kg, 6 AKE). Carga\n"
         "de pago de la MD-1 en ALAS: 10 255 + 3030 + 2500 = 15 785 kg."),
        (["mass_model", "flops_structure", "empty_mass_margin_fraction"], MARGEN_RF08,
         "RF-08: 18 000 kg de equipos permanentes de misión en la OEW. ALAS no admite una\n"
         "masa fija: se introduce como margen de masa en vacío de FLOPS, fracción de\n"
         "estructura, propulsión y sistemas (185 712 kg). En el centrado se reparte como\n"
         "el margen, porque la memoria no sitúa estos equipos."),
        (["fuel_policy", "alternate_distance_nmi"], ALTERNATIVO_MD1_NMI,
         "RP-06: alternativo de Narita (RJAA), a 33 nmi de Haneda."),
        (["optimizer", "objective", "design_range_nmi"], ALCANCE_RP01_NMI,
         "RP-01: alcance mínimo de 5980 nmi (la ruta KADW_RJTT.kml mide 5975.1 nmi en WGS84\n"
         "y 5961.2 nmi con la esfera de ALAS)."),
        (["mass_model", "flops_transport", "design_range_nmi"], ALCANCE_RP01_NMI,
         "RP-01: alcance mínimo de 5980 nmi (el ACAP da 5900 nmi en su punto de carga máxima)."),
        (["optimizer", "objective", "mtow_sizing"], MTOW_SIZING_MD1,
         "La masa de despegue se cierra con la misión (carga de pago de 15 785 kg, alcance de 5980 nmi\n"
         "y reservas de RP-06), sin tope: con la MD-1 el avión no llega a la MTOW del ACAP (447 695 kg).\n"
         "La estructura se dimensiona con esa masa. Con la MTOW fija (fixed_requirement) se evalúan\n"
         "pista, tren y cargas a la MTOW publicada, que es lo que piden RP-03 y RP-04."),
        (["mission", "profile", "initial_climb_altitude_fraction"], NIVEL_1_FRACCION,
         "MD-1: crucero escalonado en FL310, FL330 y FL350 (fracciones de la altitud de crucero,\n"
         "FL350). La memoria (cap. 8) dice que el 747-8I no puede iniciar el crucero a FL350 con\n"
         "la MTOW y 300 ft/min, así que empieza más bajo y acaba en FL350; FL310 es el mínimo de\n"
         "RP-02 (31 000 a 41 000 ft) y los escalones son de 2000 ft. Niveles elegidos, no\n"
         "calculados: comprobar con ALAS cuando dimensione la misión. Reparto de distancia de la base."),
        (["mission", "profile", "step_climb_1_altitude_fraction"], NIVEL_2_FRACCION, None),
        (["mission", "profile", "cruise_1_air_speed_m_s"], tas_m0_85(9448.8),
         "M 0.85 con la atmósfera ISA (ICAO Doc 7488) en cada nivel: FL310, FL330 y FL350."),
        (["mission", "profile", "cruise_1_distance_fraction"], 0.28169, None),
        (["mission", "profile", "cruise_2_air_speed_m_s"], tas_m0_85(10058.4), None),
        (["mission", "profile", "cruise_2_distance_fraction"], 0.33803, None),
        (["mission", "profile", "cruise_3_air_speed_m_s"], TAS_CRUCERO_MD1_M_S, None),
        (["mission", "profile", "cruise_3_distance_fraction"], 0.38028, None),
    ]
    for ruta, valor, nota in cambios:
        if localizar(lineas, ruta) is None:
            raise KeyError(f"Clave de la configuración base no encontrada: {'/'.join(ruta)}")
        lineas = reemplazar(lineas, ruta, valor, nota)
    lineas = reemplazar(lineas, ["mission", "profile", "cruise_altitude_policy"], "optimum_step",
                        "Memoria, tab:segmentos-md1 y RP-02: crucero escalonado (FL310, FL330 y FL350).\n"
                        "PENDIENTE: comprobar los niveles cuando ALAS dimensione la misión; la vista previa\n"
                        "los dibuja por fracción y en la ejecución ALAS puede elegir otro nivel inicial.",
                        despues_de="cruise_3_distance_fraction")
    lineas = reemplazar(lineas, ["mission", "profile", "max_operating_mach"], MMO,
                        "EASA TCDS IM.A.196, issue 19, sección 7 (747-8), p. 61: MMO 0.90.",
                        despues_de="cruise_altitude_policy")
    lineas = reemplazar(lineas, ["mission", "profile", "max_operating_cas_m_s"], VMO_M_S,
                        "EASA TCDS IM.A.196, issue 19, sección 7 (747-8), p. 61: VMO 365 KCAS (187.772 m/s).",
                        despues_de="max_operating_mach")
    # El comentario de la política de reservas de la base cita el alternativo comercial.
    texto = "\n".join(lineas).replace(
        "ALAS atribuye a los diagramas de Boeing (alternativo de 200 nmi).",
        "ALAS atribuye a los diagramas de Boeing (allí, con un alternativo de 200 nmi).")
    # La base fijaba la MTOW publicada; el comentario ya no describe el valor.
    texto = texto.replace("    # El avión base se analiza a su MTOW publicada, sin redimensionar.\n", "")
    # Procedencia del alcance FLOPS: ya no es el punto de carga máxima del ACAP.
    antiguo = "        location: section 3.2.2 payload/range, MZFW corner at about 5,900 nmi (+-100 nmi read)\n"
    nuevo = ("        location: memoria RP-01 (cap. 7), alcance minimo de 5980 nmi; ACAP section 3.2.2 "
             "(MZFW corner at about 5,900 nmi) as reference\n")
    return texto.replace(antiguo, nuevo)


# Motor de la memoria (cap. 8, sec. seleccion-motor y tab:motores-candidatos):
# GEnx-2B67, con derivación 8.0 en despegue y 7.4 en fin de ascenso y OPR de 44.7
# en despegue [GE, hoja del GEnx]; consumo de crucero de Raymer (tab:raymer-consumo),
# porque el TCDS y la hoja de GE no lo dan; empuje disponible en crucero a FL350 del
# 20 % del de despegue (alfa del techo inicial, Scholz).
DERIVACION_DESPEGUE = 8.0
DERIVACION_FIN_ASCENSO = 7.4
OPR_DESPEGUE = 44.7
TSFC_CRUCERO = 0.5
ALFA_CRUCERO = 0.20
EMPUJE_DESPEGUE_KN = 299.8
# FPR y TIT calibrados con el ciclo de ALAS (07_Comprobaciones/codigo/motor/ciclo_turbofan.py y
# 03_Simulaciones_ALAS/resultados/ALAS_747_8i/calibracion_motor/): empuje de 299.8 kN con el gasto de
# 2297 lb/s de la hoja de GE y FPR de empuje específico máximo en despegue.
FPR_CALIBRADO = 1.644
TIT_CALIBRADA_K = 1574.5
# Consumo por modo del GEnx-2B67 en el banco de datos de emisiones de OACI (ICAO EEDB,
# versión v32B de 11/2026, alojado por EASA), fila 11GE139 "GEnx-2B67": ensayo en PTO,
# Ohio (2009), nivel del mar estático, Jet A. Modos LTO: ralentí 7 %, aproximación 30 %,
# ascenso 85 % y despegue 100 % del empuje nominal (299.8 kN). Datos en kg/s por motor.
EEDB_UID = "11GE139"
CONSUMO_DESPEGUE_KG_S = 2.451
CONSUMO_ASCENSO_KG_S = 2.012
CONSUMO_APROXIMACION_KG_S = 0.701
CONSUMO_RALENTI_KG_S = 0.216
RAZONES_CONSUMO_PARCIAL = [
    round(CONSUMO_RALENTI_KG_S / CONSUMO_DESPEGUE_KG_S, 8),
    round(CONSUMO_APROXIMACION_KG_S / CONSUMO_DESPEGUE_KG_S, 8),
    round(CONSUMO_ASCENSO_KG_S / CONSUMO_DESPEGUE_KG_S, 8),
    1.0,
]
FUENTE_CONSUMO_PARCIAL = (
    f"ICAO EEDB 11/2026 (v32B), UID {EEDB_UID} GEnx-2B67: consumo en nivel del mar estático "
    "a 7, 30, 85 y 100 % del empuje nominal (299.8 kN): 0.216, 0.701, 2.012 y 2.451 kg/s por motor"
)


def motor_memoria(texto: str) -> str:
    """Ajusta el GEnx-2B67 de ALAS a los datos del capítulo 8 de la memoria.

    ALAS distingue ``bypass_ratio`` (ciclo, punto de diseño) de
    ``takeoff_bypass_ratio`` (despegue a nivel del mar): el primero toma el de fin de
    ascenso y el segundo el de despegue. El OPR de la hoja de GE es el de despegue y
    se usa para el ciclo, a falta de otro valor. El consumo en espera de la memoria
    (0.4 h⁻¹) y el empuje máximo continuo (260.2 kN) no tienen clave en ALAS v1.5.0.
    """
    lineas = texto.split("\n")
    t = ["geometry", "engine", "turbofan"]
    e = ["geometry", "engine"]
    cambios = [
        (t + ["bypass_ratio"], DERIVACION_FIN_ASCENSO,
         "Memoria, tab:motores-candidatos [GE]: derivación 8.0 en despegue y 7.4 en fin de\n"
         "ascenso. ALAS: bypass_ratio del ciclo y takeoff_bypass_ratio del despegue."),
        (t + ["takeoff_bypass_ratio"], DERIVACION_DESPEGUE, None),
        (t + ["overall_pressure_ratio"], OPR_DESPEGUE,
         "Memoria, tab:motores-candidatos [GE]: relación de compresión de 44.7 en despegue."),
        (t + ["fan_pressure_ratio"], FPR_CALIBRADO,
         "CALIBRADOS (calibracion_motor/calibracion_ciclo_turbofan.xlsx): FPR y TIT con los que el\n"
         "ciclo de ALAS da 299.8 kN con 2297 lb/s [GE] y el FPR de empuje específico máximo."),
        (t + ["turbine_inlet_temp_k"], TIT_CALIBRADA_K, None),
        (e + ["fan_pressure_ratio"], FPR_CALIBRADO, None),
        (e + ["turbine_inlet_temp_k"], TIT_CALIBRADA_K, None),
        (t + ["part_power_fuel_flow_ratios"], RAZONES_CONSUMO_PARCIAL,
         "Banco de datos de emisiones de OACI (EEDB), fila 11GE139 GEnx-2B67: consumo en los modos LTO\n"
         "dividido por el de despegue (ralentí 7 %, aproximación 30 %, ascenso 85 %, despegue 100 %)."),
        (t + ["takeoff_fuel_flow_kg_s"], CONSUMO_DESPEGUE_KG_S,
         "EEDB 11GE139: consumo de despegue de 2.451 kg/s por motor (la fila 07P27GE238 del /P da 2.457)."),
        (t + ["part_power_source"], FUENTE_CONSUMO_PARCIAL, None),
        (e + ["part_power_fuel_flow_ratios"], RAZONES_CONSUMO_PARCIAL, None),
        (e + ["part_power_source"], FUENTE_CONSUMO_PARCIAL, None),
        (t + ["cruise_tsfc_kg_kgf_hr"], TSFC_CRUCERO,
         "Memoria, cap. 8: c = 0.5 h⁻¹ en crucero (Raymer, tab:raymer-consumo); el TCDS y\n"
         "la hoja de GE no dan el consumo en crucero."),
        (t + ["off_design", "cruise_reference_thrust_n"],
         round(ALFA_CRUCERO * EMPUJE_DESPEGUE_KN * 1000.0, 1),
         "Memoria, cap. 8: empuje disponible en crucero a FL350 del 20 % del de despegue\n"
         "(alfa del techo inicial, Scholz): 0.20 · 299.8 kN."),
        (t + ["off_design", "cruise_reference_mach"], MACH_MD1, None),
        (t + ["off_design", "evidence"], "aircraft-requirement-calibration", None),
        (t + ["off_design", "source"],
         "Memoria cap. 8: alfa = 0.20 del empuje de despegue a FL350 y M 0.85 (Scholz)", None),
        (e + ["bypass_ratio"], DERIVACION_FIN_ASCENSO, None),
        (e + ["overall_pressure_ratio"], OPR_DESPEGUE, None),
        (e + ["cruise_tsfc_kg_kgf_hr"], TSFC_CRUCERO, None),
    ]
    for ruta, valor, nota in cambios:
        if localizar(lineas, ruta) is None:
            raise KeyError(f"Clave de la configuración base no encontrada: {'/'.join(ruta)}")
        lineas = reemplazar(lineas, ruta, valor, nota)
    texto = "\n".join(lineas)
    # Comentarios de la base que ya no describen los valores.
    for viejo in (
        "      # GE: relación de derivación 8.0 (crucero) y 7.4 (despegue).\n",
        "      # ESTIMACIÓN: OPR, FPR, TIT y TSFC tomados del GEnx-1B del catálogo de\n"
        "      # ALAS (familia), con el OPR rebajado por el menor tamaño del 2B.\n",
        "        # Svoboda: 0.2 · 299 800 + 890 N.\n",
        "      # ESTIMACIÓN: consumo de despegue del GEnx-1B (2.704 kg/s a 339 kN)\n"
        "      # escalado al empuje del 2B67.\n",
    ):
        texto = texto.replace(viejo, "")
    return texto


def sobre_de_trabajo(diseno: dict[str, float]) -> str:
    """Bloque que la ventana de ALAS lee como vector de diseño.

    Al cargar un archivo, la ventana no toma
    optimizer.design_space.initial_design, sino ``alas_workspace.design_vector``;
    sin él conserva el del caso anterior (flecha de 34° y fuselaje de 76.72 m) y
    dibuja otra planta. La línea de comandos usa initial_design. La ventana exige
    las 16 variables, sin valores por defecto: initial_design no incluye los
    abultamientos de perfil, que aquí valen cero.
    Con ``mode: sandbox`` el archivo abre el modo sandbox con este avión; sin él,
    entrar en ese modo desde la ventana parte del avión de referencia AVE.
    """
    completo = {**diseno, **{k: 0.0 for k in ABULTAMIENTOS_PERFIL}}
    lineas = ["# Vector de diseño para la ventana de ALAS (initial_design sin abultamientos).",
              "alas_workspace:", "  version: 1", "  mode: sandbox", "  design_vector:"]
    lineas += [f"    {k}: {v}" for k, v in completo.items()]
    return "\n".join(lineas) + "\n"


def tren_acap(texto: str) -> str:
    """Declara el reparto de carga entre trenes que da el ACAP (tab. 7.3).

    Con el centrado más retrasado, las cuatro patas principales cargan 234 348 lb cada una de las
    990 000 lb del peso máximo de rodaje: 94.69 % en el tren principal y 5.31 % en el de morro.
    ALAS exige un 6 % mínimo en el tren de morro y supone un 93 % máximo en el principal; ambos
    valores son los de la configuración base, sin fuente del 747-8.
    """
    lineas = texto.split("\n")
    lineas = reemplazar(
        lineas, ["mass_model", "pct_load_nlg_min"], FRACCION_MORRO_MIN,
        "ACAP 7.3 (7-6): 990 000 lb de peso de rodaje y 4 patas principales de 234 348 lb con el\n"
        "centrado más retrasado: el tren de morro soporta el 5.31 % (el 6 % de la base no tenía fuente).")
    lineas = reemplazar(
        lineas, ["mass_model", "pct_load_mlg_max"], FRACCION_PRINCIPAL_MAX,
        "ACAP 7.3 (7-6): 4 x 234 348 lb de 990 000 lb con el centrado más retrasado (94.69 %).")
    return "\n".join(lineas)


MMO_REQUISITOS = 0.90   # EASA TCDS IM.A.196, issue 19, sección 7 (747-8), p. 61


def requisitos_v2(texto: str) -> str:
    """Claves que solo conoce la v2 de ALAS 1.5 (la v1 rechaza los campos desconocidos)."""
    lineas = texto.split("\n")
    lineas = reemplazar(
        lineas, ["requirements", "max_operating_mach"], MMO_REQUISITOS,
        "EASA TCDS IM.A.196, issue 19, sección 7 (747-8), p. 61: MMO 0.90. La v2 toma de él el\n"
        "Mach de crucero de diseño de las cargas de ráfaga y de picado (MD = MMO + 0.07).",
        despues_de="dive_speed_m_s")
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vsp3", type=Path)
    ap.add_argument("--base", type=Path, required=True, help="YAML de ALAS con el resto de datos")
    ap.add_argument("--salida", type=Path, required=True)
    ap.add_argument("--calibrar", type=int, default=0, help="iteraciones de calibración con ALAS")
    ap.add_argument("--sin-acap", action="store_true",
                    help="conservar las cotas del .vsp3 en lugar de las del ACAP (CotasAcap)")
    ap.add_argument("--carga-acap", action="store_true",
                    help="conservar la cabina comercial del ACAP (467 plazas) en lugar de la MD-1")
    ap.add_argument("--sin-interior", action="store_true",
                    help="no declarar la cabina del avión presidencial como carga personalizada")
    ap.add_argument("--situar-rf08", action="store_true",
                    help="situar los equipos de RF-08 en la cabina en lugar del margen de masa en vacío")
    ap.add_argument("--imponer-punta", action="store_true",
                    help="imponer el borde de salida de la punta del ACAP en la planta del ala")
    ap.add_argument("--v2", action="store_true",
                    help="variante para alas_v1.5.0_v2.exe: sitúa RF-08 (implica --situar-rf08) y declara "
                         "claves que la v1 rechaza (requirements.max_operating_mach)")
    args = ap.parse_args(argv)

    o = extraer(args.vsp3, Componentes())
    if not args.sin_acap:
        o = ajustar_a_acap(o, COTAS_ACAP, imponer_punta=args.imponer_punta)
    informe = args.salida.with_suffix(".desviaciones.md")
    base = args.base.read_text(encoding="utf-8")

    cor = Correcciones()
    historia: list[dict] = []
    mejor = None
    with tempfile.TemporaryDirectory(prefix="vsp3_a_alas_") as tmp:
        for k in range(args.calibrar + 1):
            p = parametros(o, cor)
            texto = componer(base, p, o, args.vsp3, args.salida, args.base, informe)
            texto = cabina_dos_cubiertas(texto)
            texto = calibrar_despegue(texto)
            texto = salida_desde_andrews(texto)
            texto = motor_memoria(texto)
            texto = tren_acap(texto)
            if not args.carga_acap:
                texto = mision_md1(texto)
                if not args.sin_interior:
                    texto = carga_af1.insertar(texto, args.situar_rf08 or args.v2)
            if args.v2:
                texto = requisitos_v2(texto)
            inicial = yaml.safe_load(texto)["optimizer"]["design_space"]["initial_design"]
            texto = texto.rstrip("\n") + "\n" + sobre_de_trabajo(inicial)
            yaml.safe_load(texto)  # comprobación de sintaxis
            if args.calibrar == 0:
                args.salida.parent.mkdir(parents=True, exist_ok=True)
                args.salida.write_text(texto, encoding="utf-8")
                return 0
            cfg = Path(tmp) / f"iter{k}.yaml"
            cfg.write_text(texto, encoding="utf-8")
            d = comparar(o, p, ejecutar_alas(cfg, Path(tmp) / f"out{k}"))
            r = resumen(d)
            historia.append(r)
            print(f"iteración {k}: " + ", ".join(f"{c}={val:.3f}" for c, val in r.items())
                  + f" (planta frente a la ley: {d['ala']['modelo']:.3f} m)", flush=True)
            puntuacion = sum(r.values())
            if mejor is None or puntuacion < mejor[0]:
                mejor = (puntuacion, texto, d, p)
            cor = corregir(cor, d, p, o)

    _, texto, d, p = mejor
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(texto, encoding="utf-8")
    informe.write_text(tabla_informe(o, p, d, historia), encoding="utf-8")
    (args.salida.with_suffix(".desviaciones.json")).write_text(
        json.dumps({"historia": historia}, indent=2), encoding="utf-8")
    print(f"Escrito {args.salida} y {informe}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
