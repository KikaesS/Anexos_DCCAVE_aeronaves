"""Carga de pago personalizada de ALAS v1.5.0 con la cabina del avión presidencial.

Traduce la distribución de 04_Modelo_CAD/codigo/cabina/distribucion.py (zonas, plazas y bodegas
de la propuesta de interior) a ``cabin.payload_items`` de ALAS:

- cada zona de las cubiertas principal y superior pasa a una zona de suelo con sus
  ocupantes, su extensión longitudinal y su anchura útil;
- el equipaje facturado y los suministros de RF-07 pasan a masas puntuales en los
  cinco contenedores de la bodega trasera;
- la cubierta inferior no admite zonas en ALAS (solo ``main`` y ``upper``);
- con ``--situar-rf08``, los 18 000 kg de equipos de RF-08 dejan de ser margen de
  masa en vacío y pasan a OEW situada, por los bloques de la memoria (cap. 7, tab:desglose-rf08), sin
  subdividirlos: mando y receptáculo en la bodega de equipos C3; blindaje HEMP
  repartido por longitud entre esa bodega y el centro de comunicaciones;
  configuración presidencial como mobiliario uniforme por unidad de superficie de
  las zonas de cabina. Los tres criterios de posición son hipótesis.

Esquema de ALAS v1.5.0, comprobado con ``--save-config`` (el ejecutable rechaza los
campos desconocidos):

- zona: name, kind (seats, office, bedroom, ops, galley, lav, cargo, custom),
  deck (main, upper), x_start_m, x_end_m, width_m, y_center_m,
  furnishing_kg_per_m2, total_mass_kg, occupants, carve_seat_floor, movable,
  x_range_m;
- masa puntual: id, name, x_m, y_m, z_m, mass_kg, category (payload, equipment),
  inertia_kgm2, releasable, drag_area_m2, movable, x_range_m.

Comportamiento comprobado con pasadas de prueba:

- cada ocupante pesa ``passenger_mass_kg - checked_bag_mass_kg``;
- con ``custom_only``, la carga de pago es solo la suma de ocupantes y masas
  ``payload`` (sin tara de contenedores ni equipaje automático);
- las masas ``equipment`` y el mobiliario de las zonas van a la OEW: con el margen
  anulado y 18 000 kg situados, la OEW de la MD-1 no cambia (209 831 kg);
- pero el balance por elementos suma también esas masas a la carga de pago (33 785
  frente a 15 785 kg), lo declara no físico y ALAS no calcula el CG por elementos.
  El CG concentrado tampoco cambia al mover los equipos. Por eso, por defecto, RF-08
  sigue como margen de masa en vacío.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "cabina"))

import distribucion as dist  # noqa: E402

# Tipo de zona de ALAS para cada área de la propuesta.
TIPO_ALAS = {
    dist.Area.EJECUTIVA: "office",
    dist.Area.CONFERENCIAS: "office",
    dist.Area.ESTADO_MAYOR: "ops",
    dist.Area.COMUNICACIONES: "ops",
    dist.Area.MEDICA: "custom",
    dist.Area.SEGURIDAD: "seats",
    dist.Area.PRENSA: "seats",
    dist.Area.DESCANSO: "bedroom",
    dist.Area.VUELO: "custom",
    dist.Area.SERVICIO: "galley",
    dist.Area.PUERTA: "seats",
}
# Excepciones por nombre: dormitorio presidencial y accesos sin cocina.
TIPO_POR_NOMBRE = {
    "Suite presidencial": "bedroom",
    "Escalera": "custom",
}

CUBIERTA_ALAS = {dist.Cubierta.PRINCIPAL: "main", dist.Cubierta.SUPERIOR: "upper"}

# RF-07 (memoria, cap. 7): equipaje facturado de 30 kg por persona y material
# diplomático y suministros para 72 h.
EQUIPAJE_KG = 30.0 * dist.OCUPACION_TOTAL
SUMINISTROS_KG = 2500.0
# Bodega trasera de distribucion.py (zona de carga, 41.5 a 46.5 m): 3 contenedores de
# equipaje y 2 de suministros, a paso de 1.6 m (LD-1/AKE de 1.56 m de largo, ACAP 2.7)
# y dos por fila, como en la bodega inferior del 747. Los suministros ocupan las
# últimas posiciones.
CONTENEDORES_EQUIPAJE = 3
CONTENEDORES_SUMINISTROS = 2
PASO_CONTENEDOR_M = 1.6
CONTENEDORES_POR_FILA = 2
# Altura del centro de los AKE en la bodega trasera de ALAS (payload_layout.json de
# la pasada MD-1: -1.44 m a 48.84 m). Solo interviene en el centrado vertical.
Z_BODEGA_M = -1.44
# Altura de las filas de asientos de la cubierta superior de ALAS (mismo archivo).
Z_SUPERIOR_M = 3.61

# RF-08 (memoria, cap. 7, tab:desglose-rf08 y RD-04), en kg.
RF08_MANDO_KG = 5000.0         # equipos de mando y receptáculo UARRSI
RF08_BLINDAJE_KG = 6600.0      # endurecimiento HEMP: 3 % de la OEW básica
RF08_PRESIDENCIAL_KG = 6400.0  # interior ejecutivo, suite médica, autoprotección, etc.
RF08_TOTAL_KG = RF08_MANDO_KG + RF08_BLINDAJE_KG + RF08_PRESIDENCIAL_KG


@dataclass(frozen=True)
class ZonaAlas:
    name: str
    kind: str
    deck: str
    x_start_m: float
    x_end_m: float
    width_m: float
    occupants: int
    origen: str


@dataclass(frozen=True)
class MasaAlas:
    id: str
    name: str
    x_m: float
    z_m: float
    mass_kg: float
    category: str = "payload"


def _zona(nombre: str) -> dist.Zona:
    return next(z for z in dist.ZONAS if z.nombre == nombre)


def anchura_util(z: dist.Zona) -> float:
    """Anchura media (m) de la zona: la de la cubierta menos los pasillos laterales."""
    x = np.linspace(z.x0, z.x1, 200)
    ancho = 2.0 * dist.semiancho(z.cubierta, x)
    if z.cubierta is dist.Cubierta.PRINCIPAL and z.area is not dist.Area.PUERTA:
        tramo = (x >= dist.X_PASILLOS[0]) & (x <= dist.X_PASILLOS[1])
        ancho = np.where(tramo, ancho - 2.0 * dist.ANCHO_PASILLO_M, ancho)
    return round(float(ancho.mean()), 2)


def zonas() -> list[ZonaAlas]:
    salida = []
    for z in dist.ZONAS:
        if z.cubierta not in CUBIERTA_ALAS:
            continue
        tipo = TIPO_POR_NOMBRE.get(z.nombre, TIPO_ALAS[z.area])
        grupos = ", ".join(f"{g}: {n}" for g, n in z.plazas.items())
        literas = f"; {z.literas} literas" if z.literas else ""
        salida.append(ZonaAlas(
            name=z.nombre, kind=tipo, deck=CUBIERTA_ALAS[z.cubierta],
            x_start_m=round(z.x0, 2), x_end_m=round(z.x1, 2), width_m=anchura_util(z),
            occupants=z.total_plazas,
            origen=f"{z.uso_md1}" + (f" ({grupos}{literas})" if grupos or literas else ""),
        ))
    return salida


def bodega_trasera() -> dist.Zona:
    """Zona de carga de distribucion.py en la que se estiban los contenedores."""
    return next(z for z in dist.ZONAS if z.area is dist.Area.CARGA)


def masas_bodega() -> list[MasaAlas]:
    """Contenedores de equipaje y suministros, dos por fila desde la proa de la bodega.

    ALAS solo recibe la estación y la altura, de modo que los dos contenedores de una
    fila comparten estación; el último, si queda solo, se supone en el plano de simetría.
    """
    bodega = bodega_trasera()
    n = CONTENEDORES_EQUIPAJE + CONTENEDORES_SUMINISTROS
    filas = -(-n // CONTENEDORES_POR_FILA)
    if filas * PASO_CONTENEDOR_M > bodega.x1 - bodega.x0 + 1e-9:
        raise ValueError(f"{n} contenedores no caben en {bodega.nombre} "
                         f"({bodega.x0} a {bodega.x1} m)")
    centros = [bodega.x0 + PASO_CONTENEDOR_M * (i // CONTENEDORES_POR_FILA + 0.5)
               for i in range(n)]
    m_eq = EQUIPAJE_KG / CONTENEDORES_EQUIPAJE
    m_su = SUMINISTROS_KG / CONTENEDORES_SUMINISTROS
    salida = [MasaAlas(f"equipaje_{i + 1}", f"Equipaje facturado {i + 1}", round(x, 2),
                       Z_BODEGA_M, round(m_eq, 1))
              for i, x in enumerate(centros[:CONTENEDORES_EQUIPAJE])]
    salida += [MasaAlas(f"suministros_{i + 1}", f"Suministros 72 h {i + 1}", round(x, 2),
                        Z_BODEGA_M, round(m_su, 1))
               for i, x in enumerate(centros[CONTENEDORES_EQUIPAJE:])]
    return salida


def equipos_rf08() -> list[MasaAlas]:
    """Bloques de mando y de blindaje de RF-08 como masas de equipo (OEW)."""
    c3 = _zona("Bodega delantera: equipos C3")
    com = _zona("Centro de comunicaciones")
    x_c3, x_com = (c3.x0 + c3.x1) / 2, (com.x0 + com.x1) / 2
    f_c3 = c3.longitud / (c3.longitud + com.longitud)
    return [
        MasaAlas("rf08_mando", "RF-08 mando y receptáculo UARRSI", round(x_c3, 2),
                 Z_BODEGA_M, RF08_MANDO_KG, "equipment"),
        MasaAlas("rf08_blindaje_c3", "RF-08 blindaje HEMP, bodega C3", round(x_c3, 2),
                 Z_BODEGA_M, round(RF08_BLINDAJE_KG * f_c3, 1), "equipment"),
        MasaAlas("rf08_blindaje_com", "RF-08 blindaje HEMP, comunicaciones", round(x_com, 2),
                 Z_SUPERIOR_M, round(RF08_BLINDAJE_KG * (1.0 - f_c3), 1), "equipment"),
    ]


def area_cabina_m2() -> float:
    """Superficie (m²) de las zonas declaradas en ALAS: longitud por anchura útil."""
    return sum((z.x_end_m - z.x_start_m) * z.width_m for z in zonas())


def mobiliario_presidencial_kg(z: ZonaAlas) -> float:
    """Parte del bloque presidencial de RF-08 de la zona, proporcional a su superficie.

    Se declara como masa total y no como densidad porque ALAS recorta la anchura de
    las zonas de proa a su propia sección: con densidad, la suma quedaría corta.
    """
    return round(RF08_PRESIDENCIAL_KG * (z.x_end_m - z.x_start_m) * z.width_m
                 / area_cabina_m2(), 1)


def carga_total_kg(masa_ocupante_kg: float) -> float:
    return (sum(z.occupants for z in zonas()) * masa_ocupante_kg
            + sum(m.mass_kg for m in masas_bodega()))


def equipos_total_kg() -> float:
    return (sum(m.mass_kg for m in equipos_rf08())
            + sum(mobiliario_presidencial_kg(z) for z in zonas()))


def _masa_yaml(m: MasaAlas) -> list[str]:
    return [
        f"    - id: {m.id}",
        f"      name: {m.name}",
        f"      x_m: {m.x_m}",
        "      y_m: 0.0",
        f"      z_m: {m.z_m}",
        f"      mass_kg: {m.mass_kg}",
        f"      category: {m.category}",
    ]


def bloque_yaml(situar_rf08: bool = False) -> str:
    """Bloque ``payload_items`` con sangría de dos espacios (hijo de ``cabin``)."""
    if situar_rf08:
        mobiliario = [
            "  # Mobiliario de las zonas (OEW): bloque de configuración presidencial de RF-08",
            f"  # (6400 kg, memoria, tab:desglose-rf08) repartido en {area_cabina_m2():.1f} m2 de",
            "  # cabina, como masa total de cada zona proporcional a su superficie. Reparto",
            "  # uniforme: hipótesis, la memoria no desglosa el bloque. El mobiliario",
            "  # comercial ya está en la OEW de FLOPS.",
            "  # Aviso: ALAS v1.5.0 suma el mobiliario y las masas de equipo a la carga de pago",
            "  # en el balance por elementos, lo declara no físico y no calcula el CG por",
            "  # elementos (la OEW sí es correcta).",
        ]
    else:
        mobiliario = [
            "  # Las zonas no llevan mobiliario: RF-08 sigue como margen de masa en vacío,",
            "  # porque ALAS v1.5.0 suma el mobiliario y las masas de equipo a la carga de pago",
            "  # en el balance por elementos (carga_af1.py --situar-rf08 los sitúa).",
        ]
    l = [
        "  # Carga de pago personalizada: cabina del avión presidencial de",
        "  # 04_Modelo_CAD/codigo/cabina/distribucion.py (propuesta de 04_Modelo_CAD/resultados/cabina/propuesta),",
        "  # generada con 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/carga_af1.py. Sustituye a la cabina",
        "  # comercial automática: las clases, belly_cargo_kg y la tara de contenedores",
        "  # dejan de contar. Cada ocupante pesa passenger_mass_kg - checked_bag_mass_kg",
        "  # (101.535 kg, media de la MD-1: 10 255 kg / 101).",
        *mobiliario,
        "  payload_items:",
        "    custom_only: true",
        "    zones:",
    ]
    for z in zonas():
        l += [
            f"    # {z.origen}.",
            f"    - name: {z.name}",
            f"      kind: {z.kind}",
            f"      deck: {z.deck}",
            f"      x_start_m: {z.x_start_m}",
            f"      x_end_m: {z.x_end_m}",
            f"      width_m: {z.width_m}",
            "      y_center_m: 0.0",
            "      furnishing_kg_per_m2: 0.0",
            *([f"      total_mass_kg: {mobiliario_presidencial_kg(z)}"] if situar_rf08 else []),
            f"      occupants: {z.occupants}",
        ]
    l += [
        "    # RF-07: equipaje facturado (3030 kg) y suministros para 72 h (2500 kg) en los",
        "    # 5 contenedores de la bodega trasera (38.5 a 46.5 m), a paso de 1.6 m. Altura:",
        "    # la de los AKE de la bodega de ALAS.",
        "    point_masses:",
    ]
    for m in masas_bodega():
        l += _masa_yaml(m)
    if not situar_rf08:
        return "\n".join(l) + "\n"
    l += [
        "    # RF-08 (OEW): mando y receptáculo UARRSI (5000 kg) en la bodega de equipos C3",
        "    # (11.0 a 23.5 m) y blindaje HEMP (6600 kg, RD-04) en las bahías de misión,",
        "    # repartido por longitud entre esa bodega y el centro de comunicaciones",
        "    # (10.6 a 21.0 m). Posiciones: hipótesis, la memoria no las fija.",
    ]
    for m in equipos_rf08():
        l += _masa_yaml(m)
    return "\n".join(l) + "\n"


MARGEN_RF08 = re.compile(
    r"    # RF-08:[^\n]*\n(?:    #[^\n]*\n)*    empty_mass_margin_fraction: [^\n]*\n")


# Margen de mision_md1 (vsp3_a_alas.py): 18 000 kg sobre 185 712.2 kg de estructura,
# propulsión y sistemas de FLOPS.
MARGEN_SIN_SITUAR = (
    "    # RF-08: 18 000 kg de equipos permanentes de misión en la OEW. ALAS no admite una\n"
    "    # masa fija: se introduce como margen de masa en vacío de FLOPS, fracción de\n"
    "    # estructura, propulsión y sistemas (185 712 kg). En el centrado se reparte como\n"
    "    # el margen, porque la memoria no sitúa estos equipos.\n"
    f"    empty_mass_margin_fraction: {round(18000.0 / 185712.2, 5)}\n")


def anular_margen_rf08(texto: str, situar_rf08: bool = True) -> str:
    """Anula el margen de masa en vacío de RF-08 si se sitúa, o lo restablece si no."""
    nuevo = MARGEN_SIN_SITUAR if not situar_rf08 else ("    # RF-08: los 18 000 kg de equipos de misión van situados en\n"
             "    # cabin.payload_items (masas de equipo y mobiliario de las zonas), no como\n"
             "    # margen de masa en vacío.\n"
             "    empty_mass_margin_fraction: 0.0\n")
    texto, n = MARGEN_RF08.subn(lambda _: nuevo, texto)
    if n != 1:
        raise ValueError("Margen de masa en vacío de RF-08 no encontrado")
    return texto


def insertar(texto: str, situar_rf08: bool = False) -> str:
    """Añade (o sustituye) ``cabin.payload_items`` en el YAML de ALAS.

    Con ``situar_rf08`` sitúa además los equipos de RF-08 y anula su margen de masa en
    vacío; sin él, conserva (o restablece) el margen.
    """
    texto = anular_margen_rf08(texto, situar_rf08)
    i_cab = texto.index("\ncabin:\n")
    i_fin = texto.index("\nmission:\n", i_cab)
    cabina = texto[i_cab:i_fin + 1]
    marca = "  # Carga de pago personalizada: cabina del avión presidencial"
    if marca in cabina:
        cabina = cabina[:cabina.index(marca)]
    elif "\n  payload_items:" in cabina:
        raise ValueError("La configuración ya tiene otra cabin.payload_items")
    return texto[:i_cab] + cabina + bloque_yaml(situar_rf08) + texto[i_fin + 1:]


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("yaml", type=Path, help="configuración de ALAS que se modifica")
    ap.add_argument("--situar-rf08", action="store_true",
                    help="situar los equipos de RF-08 en lugar del margen de masa en vacío")
    args = ap.parse_args(argv)
    texto = insertar(args.yaml.read_text(encoding="utf-8"), args.situar_rf08)
    args.yaml.write_text(texto, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
