"""Distribución de cabina propuesta para el avión presidencial derivado del 747-8I.

Contiene la geometría esquemática de las tres cubiertas y la asignación de zonas, plazas
y requisitos (RF-01 a RF-11, FU-06 del capítulo de requisitos). Las cotas de referencia
proceden del ACAP del 747-8 (Boeing D6-58326-3 rev. E, apartados 2.2, 2.5, 2.6 y 2.7):

- anchura exterior de la sección constante: 6.50 m;
- altura libre de la cubierta principal: 2.41 m;
- cubierta superior: termina a 23.11 m de la proa;
- puertas de la cubierta principal: 9.5, 22.9, 34.7, 46.3 y 60.8 m desde la proa;
- bodega delantera: 7 contenedores de ancho completo; trasera: 5; granel: 640 ft³.

La semianchura útil de la cubierta principal, 2.83 m, es la cara interior del panel
lateral medida en el interior ensamblado a escala real (04_Modelo_CAD/codigo/cad,
informe_montaje_af1.json, clave doble_pasillo.cara_interior_lateral_m). Equivale a
descontar 0.42 m de estructura y revestimiento a la semianchura exterior de 3.25 m.

El eje x es longitudinal desde la proa (m) y el eje y transversal desde el plano de
simetría (m). Los contornos de cubierta son aproximaciones esquemáticas, no superficies
de diseño.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np

# ---------------------------------------------------------------------------
# Cotas de referencia (ACAP 747-8, rev. E)
# ---------------------------------------------------------------------------
ANCHO_EXTERIOR_M = 6.50
SEMIANCHO_CABINA_M = 2.83          # cara interior del panel lateral (anchura útil de 5.66 m)
SEMIANCHO_SUELO_M = 3.05           # semianchura del suelo en la piel interior (esquema)
ALTURA_LIBRE_M = 2.41
PUERTAS_PRINCIPAL_M = (9.5, 22.9, 34.7, 46.3, 60.8)
FIN_CUBIERTA_SUPERIOR_M = 23.11
ANCHO_PASILLO_M = 0.60             # CS 25.815: mínimo 0.51 m por encima de 25 in
ANCHO_PASILLO_MIN_CS25_M = 0.51
ZONA_LIBRE_PUERTA_M = 1.20         # pasillo transversal frente a cada puerta

# Ocupación exigida por grupo (tabla de ocupación, RF-01 a RF-05)
OCUPACION_REQUERIDA = {
    "RF-01": 15,  # autoridad presidencial y delegación
    "RF-02": 30,  # tripulación de vuelo y de cabina, con relevo para 72 h
    "RF-03": 28,  # estado mayor y operadores C3
    "RF-04": 16,  # seguridad y personal sanitario
    "RF-05": 12,  # prensa y acompañantes técnicos
}
OCUPACION_TOTAL = 101


class Cubierta(str, Enum):
    SUPERIOR = "superior"
    PRINCIPAL = "principal"
    INFERIOR = "inferior"


class Area(str, Enum):
    """Las ocho áreas de RF-09 más las categorías auxiliares."""

    EJECUTIVA = "Ejecutiva"
    CONFERENCIAS = "Conferencias"
    ESTADO_MAYOR = "Estado mayor"
    COMUNICACIONES = "Comunicaciones"
    MEDICA = "Médica"
    SEGURIDAD = "Seguridad"
    PRENSA = "Prensa"
    DESCANSO = "Descanso"
    VUELO = "Cabina de vuelo"
    SERVICIO = "Servicio"
    PUERTA = "Puerta"
    EQUIPOS = "Equipos de misión"
    CARGA = "Carga"
    NO_UTIL = "No utilizable"


AREAS_RF09 = (
    Area.EJECUTIVA, Area.CONFERENCIAS, Area.ESTADO_MAYOR, Area.COMUNICACIONES,
    Area.MEDICA, Area.SEGURIDAD, Area.PRENSA, Area.DESCANSO,
)


@dataclass(frozen=True)
class Zona:
    nombre: str
    cubierta: Cubierta
    area: Area
    x0: float
    x1: float
    plazas: dict[str, int] = field(default_factory=dict)
    literas: int = 0
    uso_md1: str = ""
    uso_md2: str = ""
    requisitos: tuple[str, ...] = ()

    @property
    def longitud(self) -> float:
        return self.x1 - self.x0

    @property
    def total_plazas(self) -> int:
        return sum(self.plazas.values())


# ---------------------------------------------------------------------------
# Contornos esquemáticos de cada cubierta: semianchura útil en función de x
# ---------------------------------------------------------------------------
LIMITES_CUBIERTA = {
    Cubierta.SUPERIOR: (4.5, 22.6),
    Cubierta.PRINCIPAL: (2.0, 65.5),
    # Cubierta inferior: límites de las bodegas que admite el fuselaje en el CAD
    # (mamparos de informe_montaje_af1.json, pasados a estaciones del documento)
    Cubierta.INFERIOR: (8.1, 54.2),
}


def semiancho(cubierta: Cubierta, x: np.ndarray | float) -> np.ndarray:
    """Semianchura útil (m) de la cubierta en la estación x (m)."""
    x = np.asarray(x, dtype=float)
    if cubierta is Cubierta.PRINCIPAL:
        # Proa: arco que da unos 2.07 m a 5.49 m, frente a 2.43 - 0.42 = 2.01 m que
        # resultan de la anchura exterior de 4.85 m (ACAP 2.5.1) menos la pared
        proa = SEMIANCHO_CABINA_M * np.sqrt(np.clip(1.0 - ((13.0 - x) / 11.0) ** 2, 0.0, 1.0))
        cola = SEMIANCHO_CABINA_M - 0.115 * np.clip(x - 58.0, 0.0, None)
        h = np.where(x < 13.0, proa, np.minimum(SEMIANCHO_CABINA_M, cola))
    elif cubierta is Cubierta.SUPERIOR:
        # Anchura útil de unos 3.6 m (6 en fila, ACAP 2.5.3); estrechamiento en la cabina de vuelo
        h = np.where(x < 9.0, 1.20 + (1.80 - 1.20) * np.clip((x - 4.5) / 4.5, 0.0, 1.0), 1.80)
    else:
        # Bodega: contenedor de 3.18 m de base ancha, holgura de estructura
        h = np.where(x < 11.0, 1.2 + 1.4 * np.clip((x - 6.5) / 4.5, 0.0, 1.0), 2.6)
        h = np.minimum(h, 2.6 - 0.12 * np.clip(x - 50.0, 0.0, None))
    x0, x1 = LIMITES_CUBIERTA[cubierta]
    return np.where((x >= x0) & (x <= x1), h, 0.0)


# Tramo de la cubierta principal con doble pasillo lateral continuo
X_PASILLOS = (PUERTAS_PRINCIPAL_M[0] - ZONA_LIBRE_PUERTA_M / 2,
              PUERTAS_PRINCIPAL_M[-1] + ZONA_LIBRE_PUERTA_M / 2)


def _puerta(i: int) -> Zona:
    xd = PUERTAS_PRINCIPAL_M[i]
    return Zona(
        f"Puerta {i + 1}", Cubierta.PRINCIPAL, Area.PUERTA,
        xd - ZONA_LIBRE_PUERTA_M / 2, xd + ZONA_LIBRE_PUERTA_M / 2,
        plazas={"RF-02": 2},
        uso_md1="2 asientos de TCP", uso_md2="2 asientos de TCP",
        requisitos=("RF-09", "RF-02"),
    )


ZONAS: tuple[Zona, ...] = (
    # ---------------- Cubierta superior ----------------
    Zona("Cabina de vuelo", Cubierta.SUPERIOR, Area.VUELO, 4.5, 8.0,
         plazas={"RF-02": 4}, uso_md1="2 pilotos, navegante, mecánico",
         uso_md2="Igual; reabastecimiento en vuelo", requisitos=("RF-02", "FU-04")),
    Zona("Descanso de tripulación de vuelo", Cubierta.SUPERIOR, Area.DESCANSO, 8.0, 10.6,
         literas=4, uso_md1="Literas del relevo de vuelo", uso_md2="Relevo cada 12 h",
         requisitos=("FU-06", "RF-02")),
    Zona("Centro de comunicaciones", Cubierta.SUPERIOR, Area.COMUNICACIONES, 10.6, 21.0,
         plazas={"RF-03": 8}, uso_md1="SATCOM, HF/VHF/UHF, red de la Casa Blanca",
         uso_md2="Enlaces AEHF, E-4C y E-6B; redes segregadas",
         requisitos=("FU-02", "FU-03", "RF-03")),
    Zona("Escalera", Cubierta.SUPERIOR, Area.SERVICIO, 21.0, 22.6,
         uso_md1="Acceso a cubierta principal", uso_md2="Igual", requisitos=("RF-09",)),

    # ---------------- Cubierta principal ----------------
    Zona("Suite presidencial", Cubierta.PRINCIPAL, Area.EJECUTIVA, 2.0, 8.9,
         plazas={"RF-01": 2}, uso_md1="Dormitorio, aseo y vestidor",
         uso_md2="Descanso de la autoridad nacional", requisitos=("RF-01", "FU-06")),
    _puerta(0),
    Zona("Despacho presidencial", Cubierta.PRINCIPAL, Area.EJECUTIVA, 10.1, 15.4,
         plazas={"RF-01": 3}, uso_md1="Despacho y asesores principales",
         uso_md2="Puesto de decisión de la autoridad nacional", requisitos=("RF-01",)),
    Zona("Sala de conferencias", Cubierta.PRINCIPAL, Area.CONFERENCIAS, 15.4, 21.0,
         plazas={"RF-01": 10}, uso_md1="Gabinete; videoconferencia cifrada",
         uso_md2="Sala de crisis con el estado mayor", requisitos=("RF-01", "FU-06")),
    Zona("Escalera y cocina delantera", Cubierta.PRINCIPAL, Area.SERVICIO, 21.0, 22.3,
         uso_md1="Escalera a cubierta superior; cocina", uso_md2="Igual",
         requisitos=("RF-09",)),
    _puerta(1),
    Zona("Estado mayor", Cubierta.PRINCIPAL, Area.ESTADO_MAYOR, 23.5, 34.1,
         plazas={"RF-03": 20}, uso_md1="Enlace estratégico y personal de la Casa Militar",
         uso_md2="Área de trabajo del equipo de operaciones, en turnos",
         requisitos=("RF-03", "FU-01")),
    _puerta(2),
    Zona("Suite médica", Cubierta.PRINCIPAL, Area.MEDICA, 35.3, 40.3,
         plazas={"RF-04": 4}, uso_md1="Quirófano, 2 camillas y antesala",
         uso_md2="Igual", requisitos=("RF-04", "FU-06")),
    Zona("Seguridad", Cubierta.PRINCIPAL, Area.SEGURIDAD, 40.3, 45.7,
         plazas={"RF-04": 12}, uso_md1="Servicio Secreto; armero",
         uso_md2="Igual; control de acceso a zonas delanteras", requisitos=("RF-04",)),
    _puerta(3),
    Zona("Cocina central y aseos", Cubierta.PRINCIPAL, Area.SERVICIO, 46.9, 48.3,
         uso_md1="Cocina y aseos", uso_md2="Igual; reservas de 72 h", requisitos=("RF-07",)),
    Zona("Descanso de relevo", Cubierta.PRINCIPAL, Area.DESCANSO, 48.3, 54.5,
         plazas={"RF-02": 16}, literas=12,
         uso_md1="Asientos cama de la tripulación de relevo",
         uso_md2="Rotación de tripulación y estado mayor (literas en módulo superior)",
         requisitos=("RF-02", "FU-06")),
    Zona("Prensa y acompañantes", Cubierta.PRINCIPAL, Area.PRENSA, 54.5, 60.2,
         plazas={"RF-05": 12}, uso_md1="Prensa acreditada y técnicos",
         uso_md2="Plazas de reserva y descanso; prensa sin acceso a enlaces",
         requisitos=("RF-05",)),
    _puerta(4),
    Zona("Cocina trasera y almacén", Cubierta.PRINCIPAL, Area.SERVICIO, 61.4, 65.5,
         uso_md1="Cocina y almacén de suministros", uso_md2="Igual",
         requisitos=("RF-07",)),

    # ---------------- Cubierta inferior ----------------
    Zona("Escalera integrada delantera", Cubierta.INFERIOR, Area.SERVICIO, 8.1, 12.6,
         uso_md1="Embarque autónomo por la puerta 1", uso_md2="Igual en aeródromo degradado",
         requisitos=("RF-11", "FU-05")),
    Zona("Bodega delantera: equipos C3", Cubierta.INFERIOR, Area.EQUIPOS, 12.6, 23.5,
         uso_md1="Bastidores de comunicaciones y aviónica militar, protección HEMP",
         uso_md2="Igual", requisitos=("RF-08", "FU-03")),
    Zona("Caja central del ala", Cubierta.INFERIOR, Area.NO_UTIL, 23.5, 33.5,
         uso_md1="Estructura y depósito central", uso_md2="Igual"),
    Zona("Pozos del tren principal", Cubierta.INFERIOR, Area.NO_UTIL, 33.5, 41.5,
         uso_md1="Tren de aterrizaje", uso_md2="Igual"),
    Zona("Bodega trasera: equipaje y 72 h", Cubierta.INFERIOR, Area.CARGA, 41.5, 46.5,
         uso_md1="6 contenedores AKE: 3 de equipaje y 3 de suministros",
         uso_md2="Suministros para 72 h", requisitos=("RF-07",)),
    Zona("Granel: cargador y escalera trasera", Cubierta.INFERIOR, Area.SERVICIO, 46.5, 54.2,
         uso_md1="Cargador de equipaje propio y escalera trasera", uso_md2="Igual",
         requisitos=("RF-11", "FU-05")),
)


def zonas_de(cubierta: Cubierta) -> list[Zona]:
    return [z for z in ZONAS if z.cubierta is cubierta]


def plazas_por_grupo() -> dict[str, int]:
    total: dict[str, int] = {k: 0 for k in OCUPACION_REQUERIDA}
    for z in ZONAS:
        for grupo, n in z.plazas.items():
            total[grupo] += n
    return total


def superficie(zona: Zona, n: int = 400) -> float:
    """Superficie útil (m²) de la zona, descontando los pasillos laterales."""
    x = np.linspace(zona.x0, zona.x1, n)
    ancho = 2.0 * semiancho(zona.cubierta, x)
    if zona.cubierta is Cubierta.PRINCIPAL and zona.area is not Area.PUERTA:
        en_tramo = (x >= X_PASILLOS[0]) & (x <= X_PASILLOS[1])
        ancho = np.where(en_tramo, np.maximum(ancho - 2.0 * ANCHO_PASILLO_M, 0.0), ancho)
    return float(np.trapezoid(ancho, x))


def solapes(cubierta: Cubierta) -> list[tuple[str, str]]:
    zs = sorted(zonas_de(cubierta), key=lambda z: z.x0)
    return [(a.nombre, b.nombre) for a, b in zip(zs, zs[1:]) if b.x0 < a.x1 - 1e-9]


def huecos(cubierta: Cubierta) -> list[tuple[float, float]]:
    zs = sorted(zonas_de(cubierta), key=lambda z: z.x0)
    x0, x1 = LIMITES_CUBIERTA[cubierta]
    resultado, cursor = [], x0
    for z in zs:
        if z.x0 > cursor + 1e-9:
            resultado.append((cursor, z.x0))
        cursor = max(cursor, z.x1)
    if cursor < x1 - 1e-9:
        resultado.append((cursor, x1))
    return resultado
