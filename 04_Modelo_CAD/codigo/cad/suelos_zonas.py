"""Suelos por zonas de la cabina del AF1 (747-8I): tipo de zona, color de la clave y motivo, por
cubierta y tramo de estación s (m desde la punta del morro). Independiente de Blender.

Los colores son los de la clave de las plantas renderizadas (04_Modelo_CAD/codigo/cabina); el suelo de cada
zona toma ese tono como dominante. Los tramos sin zona (franjas de 1.20 m frente a las puertas de
la cubierta principal y los extremos) conservan la moqueta neutra lisa.
"""

from __future__ import annotations

from dataclasses import dataclass

PRINCIPAL, SUPERIOR, INFERIOR = "principal", "superior", "inferior"


@dataclass(frozen=True)
class TipoZona:
    color: str            # '#rrggbb' sRGB de la clave
    motivo: str | None    # clave de patrones_tapiceria.MOTIVOS; None = color liso


TIPOS: dict[str, TipoZona] = {
    "Ejecutiva": TipoZona("#c9a66b", "rombos"),
    "Conferencias": TipoZona("#e2cf9f", "rombos"),
    "Estado mayor": TipoZona("#7f9db5", "emblemas"),
    "Medica": TipoZona("#d8a39e", "circulos_cruces"),
    "Seguridad": TipoZona("#b8b585", "cuadrados"),
    "Descanso": TipoZona("#9fc0a6", "gotas"),
    "Prensa": TipoZona("#b7a6c8", "circulos_cruces"),
    "Comunicaciones": TipoZona("#a8bfd1", "emblemas"),
    "Cabina de vuelo": TipoZona("#a3a3a3", "cuadrados"),
    "Servicio": TipoZona("#d9d6d0", "gotas"),
    # Cubierta inferior: color liso
    "Equipos C3": TipoZona("#6f9088", None),
    "Bodega trasera": TipoZona("#7d766a", None),
    "Servicio inferior": TipoZona("#8c877f", None),
}


@dataclass(frozen=True)
class Zona:
    cubierta: str
    s0: float
    s1: float
    tipo: str
    nombre: str


ZONAS: tuple[Zona, ...] = (
    Zona(PRINCIPAL, 1.99, 8.85, "Ejecutiva", "Suite presidencial"),
    Zona(PRINCIPAL, 10.04, 15.30, "Ejecutiva", "Despacho presidencial"),
    Zona(PRINCIPAL, 15.30, 20.86, "Conferencias", "Sala de conferencias"),
    Zona(PRINCIPAL, 20.86, 22.16, "Servicio", "Escalera y cocina delantera"),
    Zona(PRINCIPAL, 23.36, 34.11, "Estado mayor", "Estado mayor"),
    Zona(PRINCIPAL, 35.31, 40.23, "Medica", "Suite médica"),
    Zona(PRINCIPAL, 40.23, 45.54, "Seguridad", "Seguridad"),
    Zona(PRINCIPAL, 46.74, 48.18, "Servicio", "Cocina central y aseos"),
    Zona(PRINCIPAL, 48.18, 54.55, "Descanso", "Descanso de relevo"),
    Zona(PRINCIPAL, 54.55, 60.41, "Prensa", "Prensa"),
    Zona(PRINCIPAL, 61.65, 65.86, "Servicio", "Cocina trasera"),
    Zona(SUPERIOR, 4.47, 7.95, "Cabina de vuelo", "Cabina de vuelo"),
    Zona(SUPERIOR, 7.95, 10.53, "Descanso", "Descanso de tripulación de vuelo"),
    Zona(SUPERIOR, 10.53, 20.86, "Comunicaciones", "Centro de comunicaciones"),
    Zona(SUPERIOR, 20.86, 22.45, "Servicio", "Escalera superior"),
    Zona(INFERIOR, 8.04, 12.47, "Servicio inferior", "Escalera delantera"),
    Zona(INFERIOR, 12.47, 23.32, "Equipos C3", "Equipos C3"),
    Zona(INFERIOR, 41.40, 46.33, "Bodega trasera", "Bodega trasera"),
    Zona(INFERIOR, 46.33, 54.21, "Servicio inferior", "Granel"),
)

FRANJAS_PUERTA = ((8.85, 10.04), (22.16, 23.36), (34.11, 35.31), (45.54, 46.74), (60.41, 61.65))


def zona_en(cubierta: str, s: float) -> Zona | None:
    """Zona de la cubierta que contiene la estación s (None: suelo neutro)."""
    for z in ZONAS:
        if z.cubierta == cubierta and z.s0 <= s < z.s1:
            return z
    return None


def cortes(cubierta: str) -> list[float]:
    """Estaciones donde cambia el suelo de la cubierta, ordenadas y sin repetir."""
    return sorted({v for z in ZONAS if z.cubierta == cubierta for v in (z.s0, z.s1)})


def nombre_material(tipo: str) -> str:
    """Nombre del material Blender del tipo de zona (Deco_Suelo_<tipo sin espacios>)."""
    return "Deco_Suelo_" + tipo.replace(" ", "_")
