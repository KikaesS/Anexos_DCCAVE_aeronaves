"""Casos de ALAS 1.5 (v2) para el estudio de optimización de la MD-1.

Genera, a partir de la configuración del 747-8I para la v2
(``03_Simulaciones_ALAS/resultados/ALAS_747_8i/configuracion/B-747-8i_sin_tren_ligero_v2.yaml``):

- el caso del avión dimensionado con el método de Raymer en la memoria
  (cap. 8, 9 y 12): 337.3 t de MTOW, ala del 747-8I escalada a 65.0 m de
  envergadura, colas de la tab:colas, combustible escalado y tren elevado;
- para cada avión, un caso de análisis sin optimizar y uno por objetivo de
  optimización (combustible de bloque, masa de despegue y masa operativa en
  vacío), con la masa de despegue cerrada por la misión (``payload_adjusted``) y
  el GEnx-2B67 fijo.

Cada caso se escribe en YAML (con los comentarios de fuente) y en JSON (el que
abre la ventana de ALAS).

Uso:
    python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/casos_optimizacion.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import yaml

try:
    from vsp3_a_alas import reemplazar
except ImportError:  # importación como paquete en las pruebas
    from .vsp3_a_alas import reemplazar

RAIZ = _RP("")
BASE_747 = RAIZ / "03_Simulaciones_ALAS/resultados/ALAS_747_8i/configuracion/B-747-8i_sin_tren_ligero_v2.yaml"
DESTINO = RAIZ / "03_Simulaciones_ALAS/resultados/21112026_ALAS_v1.5_v2"

# ─── Avión de Raymer: memoria, cap. 8 (tab:comparacion-w0), 9 y 12 ─────────────
ENVERGADURA_747_M = 68.40          # ACAP 2.2.2
ENVERGADURA_RAYMER_M = 65.00       # RF-10, tab:planta-ala
MTOW_RAYMER_KG = 337_300.0         # Initial Sizing calibrado, tab:comparacion-w0
MLW_FRACCION_RAYMER = 0.70         # eq:mlw: 312.1 / 447.7 ≈ 0.70 (MLW de 236.1 t)
X_C4_MAC_M = 32.83 + 10.53 / 4.0   # cap. 9: c/4 de la MAC a 35.46 m, como el 747-8I
S_HT_747_M2, S_HT_RAYMER_M2 = 140.2, 129.0   # tab:colas
S_VT_747_M2, S_VT_RAYMER_M2 = 72.1, 82.3     # tab:colas
V_COMB_747_M3 = 238.609            # ACAP 2-3: 63 034 US gal
V_COMB_RAYMER_M3 = 204.8           # eq:volumen-combustible con S = 500.3 m²
DENSIDAD_COMB_KG_M3 = 803.0        # la de la configuración del 747-8I (ACAP 2-3)
# Cap. 12: estaciones de las patas (desde el morro) y elevación del tren.
X_MORRO_M, X_ALA_M, X_FUSELAJE_M = 7.74, 35.71, 38.78
VIA_ALA_M = 11.00
ELEVACION_TREN_M = 0.20
HOLGURA_FUSELAJE_747_M = 2.78
# Cap. 12: carga estática de morro admisible del 5 al 20 % [dccave_tema7_tren].
FRACCION_MORRO_MIN_RAYMER = 0.05

# ─── Optimización ─────────────────────────────────────────────────────────────
OBJETIVOS = {
    "combustible_bloque": "block_fuel",
    "masa_despegue": "takeoff_mass",
    "masa_vacio_operativa": "operating_empty_mass",
}
# Requisito de ALAS sin fuente en la base del 747-8I (650 kg/m²); con la masa cerrada
# por la MD-1 sería una restricción activa. Se toma el valor por defecto de ALAS.
CARGA_ALAR_MIN_KG_M2 = 485.0
LIMITE_TIEMPO_S = 300.0            # máximo que admite ALAS por etapa


@dataclass(frozen=True)
class Caso:
    avion: str            # carpeta de destino: "747_8I" o "Raymer"
    nombre: str           # nombre del archivo sin extensión
    texto: str


def _lineas(texto: str) -> list[str]:
    return texto.split("\n")


def _poner(texto: str, ruta: list[str], valor, comentario: str | None = None,
           despues_de: str | None = None) -> str:
    return "\n".join(reemplazar(_lineas(texto), ruta, valor, comentario, despues_de))


def _r(v: float, n: int = 4) -> float:
    return round(float(v), n)


# ─── Geometría ────────────────────────────────────────────────────────────────

def c4_mac_trapecio(c_raiz: float, c_punta: float, dx_punta: float) -> float:
    """Distancia del borde de ataque de raíz al cuarto de cuerda de la MAC (trapecio)."""
    lam = c_punta / c_raiz
    fr = (1.0 + 2.0 * lam) / (3.0 * (1.0 + lam))
    mac = 2.0 / 3.0 * c_raiz * (1.0 + lam + lam**2) / (1.0 + lam)
    return dx_punta * fr + mac / 4.0


def z_ala(cfg: dict, eta: float) -> float:
    """Altura del borde de ataque del ala en la fracción de semienvergadura ``eta``."""
    w = cfg["geometry"]["wing"]
    pts = [(0.0, w["root_z_m"]), (w["break_span_fraction"], w["break_z_m"]), (1.0, w["tip_z_m"])]
    pts += [(d["span_fraction"], d["z_m"]) for d in w["dihedral_stations"]]
    pts.sort()
    for (e0, z0), (e1, z1) in zip(pts, pts[1:]):
        if e0 <= eta <= e1:
            return z0 + (z1 - z0) * (eta - e0) / (e1 - e0)
    raise ValueError(eta)


def escalar_ala(texto: str, k: float) -> str:
    """Escala la planta y el diedro del ala alrededor del borde de ataque de raíz.

    Conserva alargamiento, estrechamiento, flechas, torsión y espesores relativos, y
    desplaza la raíz para que el cuarto de cuerda de la MAC siga a 35.46 m del morro.
    """
    cfg = yaml.safe_load(texto)
    w = cfg["geometry"]["wing"]
    ini = cfg["optimizer"]["design_space"]["initial_design"]
    x0, z0 = w["root_datum_x_m"], w["root_z_m"]
    x0n = x0 + (1.0 - k) * (X_C4_MAC_M - x0)
    nota = f"Avión de Raymer: ala del 747-8I escalada {k:.6f} (65.0 / 68.4 m, cap. 8 y 9)."
    texto = _poner(texto, ["geometry", "wing", "root_datum_x_m"], _r(x0n),
                   nota + "\nRaíz desplazada para mantener el c/4 de la MAC a 35.46 m (cap. 9).")
    for clave in ("break_z_m", "tip_z_m"):
        texto = _poner(texto, ["geometry", "wing", clave], _r(z0 + k * (w[clave] - z0)))
    for clave in ("tip_rake_tip_chord_m", "te_break_chord_offset_m"):
        texto = _poner(texto, ["geometry", "wing", clave], _r(k * w[clave]))
    diedro = [{"span_fraction": d["span_fraction"], "z_m": _r(z0 + k * (d["z_m"] - z0))}
              for d in w["dihedral_stations"]]
    texto = _poner(texto, ["geometry", "wing", "dihedral_stations"], diedro,
                   "Alturas del 747-8I escaladas respecto a la raíz (mismo diedro).")
    for clave in ("span_m", "root_chord_m", "break_chord_m", "tip_chord_m"):
        valor = _r(k * ini[clave])
        texto = _poner(texto, ["optimizer", "design_space", "initial_design", clave], valor)
        texto = _poner(texto, ["alas_workspace", "design_vector", clave], valor)
    return texto


def escalar_cola(texto: str, pref: str, k: float, longitud: float) -> str:
    """Escala un estabilizador conservando el c/4 de su MAC (brazo de cola del 747-8I)."""
    cfg = yaml.safe_load(texto)
    e = cfg["geometry"]["empennage"]
    cr, ct, tip = e[f"{pref}_root_chord_m"], e[f"{pref}_tip_chord_m"], e[f"{pref}_tip_le_m"]
    x0 = e[f"{pref}_root_le_x_m"]
    x0n = x0 + (1.0 - k) * c4_mac_trapecio(cr, ct, tip[0])
    ruta = ["geometry", "empennage"]
    nombre = "estabilizador" if pref == "hstab" else "deriva"
    texto = _poner(texto, ruta + [f"{pref}_root_le_x_m"], _r(x0n),
                   f"Avión de Raymer: {nombre} del 747-8I escalado {k:.5f} (superficie de tab:colas),\n"
                   "con el cuarto de cuerda de su MAC en la misma estación (brazo del 747-8I).")
    texto = _poner(texto, ruta + [f"{pref}_offset_from_tail_m"], _r(longitud - x0n))
    texto = _poner(texto, ruta + [f"{pref}_root_chord_m"], _r(k * cr))
    texto = _poner(texto, ruta + [f"{pref}_tip_chord_m"], _r(k * ct))
    texto = _poner(texto, ruta + [f"{pref}_tip_le_m"], [_r(k * v) for v in tip])
    return texto


def motores_raymer(texto: str, k: float) -> str:
    """Góndolas al 35 y 62 % de la semienvergadura, colgadas igual bajo el ala escalada."""
    cfg = yaml.safe_load(texto)
    eng = cfg["geometry"]["engine"]
    w = cfg["geometry"]["wing"]
    semi = cfg["optimizer"]["design_space"]["initial_design"]["span_m"] / 2.0
    z0 = w["root_z_m"]
    y_new, z_new = [], []
    for y, z in zip(eng["spanwise_positions_m"], eng["z_per_engine_m"]):
        eta = abs(y) / semi
        z_le = z_ala(cfg, eta)
        y_new.append(_r(k * y))
        z_new.append(_r(z0 + k * (z_le - z0) + (z - z_le)))
    ruta = ["geometry", "engine"]
    texto = _poner(texto, ruta + ["spanwise_positions_m"], y_new,
                   "Avión de Raymer: misma fracción de semienvergadura que el 747-8I (cap. 8:\n"
                   "35 y 62 %; motor exterior a 20.13 m, cap. 9).")
    texto = _poner(texto, ruta + ["z_per_engine_m"], z_new,
                   "Misma distancia vertical al borde de ataque local que en el 747-8I.")
    texto = _poner(texto, ruta + ["z_m"], _r(sum(z_new) / len(z_new)))
    return texto


def tren_raymer(texto: str) -> str:
    """Implantación del tren de la variante ajustada del cap. 12."""
    lg = ["landing_gear"]
    L = yaml.safe_load(texto)["landing_gear"]["reference_station_fuselage_length_m"]
    texto = _poner(texto, lg + ["reference_wheelbase_m"], _r(X_ALA_M - X_MORRO_M, 3),
                   "Memoria, cap. 12: morro a 7.74 m, bogies de ala a 35.71 m (0.15 m por\n"
                   "delante del 747-8I) y de fuselaje a 38.78 m.")
    texto = _poner(texto, lg + ["reference_mlg_x_fractions"],
                   [_r(X_ALA_M / L, 5)] * 2 + [_r(X_FUSELAJE_M / L, 5)] * 2)
    texto = _poner(texto, lg + ["reference_body_wheelbase_m"], _r(X_FUSELAJE_M - X_MORRO_M, 3))
    texto = _poner(texto, lg + ["reference_track_m"], VIA_ALA_M,
                   "Memoria, cap. 12: vía de 11.00 m entre los bogies de ala.")
    texto = _poner(texto, lg + ["fuselage_ground_clearance_m"],
                   _r(HOLGURA_FUSELAJE_747_M + ELEVACION_TREN_M, 3),
                   "Memoria, cap. 12: tren elevado 0.20 m sobre el del 747-8I (2.78 m).")
    return texto


def combustible_raymer(texto: str) -> str:
    """Capacidad escalada de 238.6 a 204.8 m³ (eq:volumen-combustible) en cada depósito."""
    f = V_COMB_RAYMER_M3 / V_COMB_747_M3
    tanques = yaml.safe_load(texto)["fuel_tanks"]
    for nombre, t in tanques.items():
        if isinstance(t, dict) and "published_usable_volume_l" in t:
            comentario = (f"Avión de Raymer: volúmenes del 747-8I por {f:.5f} (204.8 / 238.6 m³,\n"
                          "eq:volumen-combustible de la memoria).") if nombre == "inner_wing" else None
            texto = _poner(texto, ["fuel_tanks", nombre, "published_usable_volume_l"],
                           round(f * t["published_usable_volume_l"]), comentario)
    texto = _poner(texto, ["mass_model", "flops_transport", "maximum_fuel_capacity_kg"],
                   round(V_COMB_RAYMER_M3 * DENSIDAD_COMB_KG_M3),
                   "Avión de Raymer: 204.8 m³ (eq:volumen-combustible) a 803 kg/m³.")
    return texto


def masas_raymer(texto: str) -> str:
    texto = _poner(texto, ["requirements", "mtow_kg"], MTOW_RAYMER_KG,
                   "Memoria, tab:comparacion-w0: MTOW de 337.3 t del Initial Sizing calibrado.\n"
                   "Con payload_adjusted solo es la semilla del cierre de masa.")
    texto = _poner(texto, ["mass_model", "mlw_fraction_mtow"], MLW_FRACCION_RAYMER,
                   "Memoria, eq:mlw: MLW / MTOW = 0.70 (236.1 t con 337.3 t).")
    texto = _poner(texto, ["mass_model", "pct_load_nlg_min"], FRACCION_MORRO_MIN_RAYMER,
                   "Memoria, cap. 12: carga estática de morro del 5 al 20 % (Tema 7).")
    texto = _poner(texto, ["mass_model", "pct_load_mlg_max"], _r(1.0 - FRACCION_MORRO_MIN_RAYMER))
    return texto


CABECERA_RAYMER = """\
# ═══════════════════════════════════════════════════════════════
# Avión de la MD-1 dimensionado con el método de Raymer (memoria, cap. 8, 9 y 12)
# ═══════════════════════════════════════════════════════════════
#
# Generada por 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/casos_optimizacion.py a partir de la
# configuración del 747-8I para alas_v1.5.0_v2.exe. La memoria define el avión
# como derivado del 747-8I (RG-02): mismo fuselaje, misma planta alar escalada a
# 65.0 m de envergadura (AR y estrechamiento del 747-8I), cuatro GEnx-2B67, colas
# de tab:colas con los brazos del 747-8I, tren del cap. 12 y combustible escalado.
# El resto de datos (motor, cabina, RF-08, misión, reservas, aeródromos, resistencia,
# hipersustentación, estructura) es el del 747-8I, con sus fuentes en los comentarios.
#
# Comparación con la memoria: la superficie de referencia de ALAS del 747-8I es
# 575.5 m² (planta del .vsp3) y la de la memoria 554 m²; el factor de escala es el
# mismo (0.9503 en longitudes), así que ALAS da unos 519.7 m² frente a 500.3 m².
"""


def avion_raymer(texto_747: str) -> str:
    k = ENVERGADURA_RAYMER_M / ENVERGADURA_747_M
    cfg = yaml.safe_load(texto_747)
    longitud = cfg["optimizer"]["design_space"]["initial_design"]["fuselage_length_m"]
    texto = motores_raymer(texto_747, k)   # antes de escalar el ala: usa su diedro
    texto = escalar_ala(texto, k)
    texto = escalar_cola(texto, "hstab", math.sqrt(S_HT_RAYMER_M2 / S_HT_747_M2), longitud)
    texto = escalar_cola(texto, "vstab", math.sqrt(S_VT_RAYMER_M2 / S_VT_747_M2), longitud)
    texto = tren_raymer(texto)
    texto = combustible_raymer(texto)
    texto = masas_raymer(texto)
    cuerpo = texto.split("\npreset:", 1)[1]
    return CABECERA_RAYMER + "\npreset:" + cuerpo


# ─── Ajustes comunes y de optimización ────────────────────────────────────────

def comunes(texto: str) -> str:
    """Ajustes de todos los casos del estudio (análisis y optimización)."""
    texto = _poner(texto, ["requirements", "min_wing_loading_kg_m2"], CARGA_ALAR_MIN_KG_M2,
                   "Valor por defecto de ALAS. Los 650 kg/m² de la base no tenían fuente y, con la\n"
                   "masa cerrada por la MD-1, eran una restricción activa del optimizador.")
    texto = _poner(texto, ["optimizer", "objective", "mtow_sizing"], "payload_adjusted",
                   "La masa de despegue se cierra con la MD-1 (15 785 kg a 5980 nmi con las\n"
                   "reservas de RP-06), sin techo, y la estructura se dimensiona con esa masa:\n"
                   "es el criterio del dimensionado de Raymer de la memoria (cap. 8).")
    texto = _poner(texto, ["optimizer", "design_space", "engine_sized_by_requirements"], False,
                   "Motor fijo: cuatro GEnx-2B67 certificados (memoria, cap. 8); ALAS no escala\n"
                   "su empuje ni su masa.", despues_de="fuselage_sized_by_cabin")
    return texto


def optimizacion(texto: str, objetivo: str) -> str:
    cfg = yaml.safe_load(texto)
    longitud = cfg["optimizer"]["design_space"]["initial_design"]["fuselage_length_m"]
    texto = _poner(texto, ["optimizer", "objective", "kind"], objetivo)
    texto = _poner(texto, ["optimizer", "solver", "screening", "time_limit_s"], LIMITE_TIEMPO_S,
                   "Máximo de ALAS (300 s por etapa).")
    texto = _poner(texto, ["optimizer", "solver", "refinement", "time_limit_s"], LIMITE_TIEMPO_S)
    texto = _poner(texto, ["optimizer", "design_space", "bounds"],
                   {"fuselage_length_m": [longitud, longitud],
                    "span_m": [ENVERGADURA_RAYMER_M, 79.9]},
                   "Fuselaje fijo: la cabina del avión presidencial (RF-08) tiene cotas fijas.\n"
                   "Envergadura entre la mínima de RF-10 (65 m) y el código F (< 80 m).",
                   despues_de="initial_design")
    return texto


def a_json(texto: str) -> str:
    return json.dumps(yaml.safe_load(texto), indent=2, ensure_ascii=False)


def generar(texto_747: str) -> list[Caso]:
    bases = {"747_8I": ("B-747-8i_MD1", comunes(texto_747)),
             "Raymer": ("Raymer_MD1", comunes(avion_raymer(texto_747)))}
    casos = []
    for avion, (nombre, base) in bases.items():
        casos.append(Caso(avion, f"{nombre}_analisis", base))
        for etiqueta, objetivo in OBJETIVOS.items():
            casos.append(Caso(avion, f"{nombre}_opt_{etiqueta}", optimizacion(base, objetivo)))
    return casos


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", type=Path, default=BASE_747)
    ap.add_argument("--destino", type=Path, default=DESTINO)
    args = ap.parse_args(argv)
    for caso in generar(args.base.read_text(encoding="utf-8")):
        carpeta = args.destino / caso.avion
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / f"{caso.nombre}.yaml").write_text(caso.texto, encoding="utf-8")
        (carpeta / f"{caso.nombre}.json").write_text(a_json(caso.texto), encoding="utf-8")
        print(carpeta / caso.nombre)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
