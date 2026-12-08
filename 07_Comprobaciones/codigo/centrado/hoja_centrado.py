"""Hoja de carga y centrado propia del avión de la MD-1, independiente de la de ALAS.

Reconstruye la envolvente de centrado con las masas de ALAS (caso MD1_ih30_m053), pero
sitúa la carga de pago y los equipos de misión (RF-08) en las estaciones del CAD de
cabina, y conserva el vector de combustible de ALAS, que depende de los depósitos y no de
la carga. Los límites de centrado se toman de ALAS, porque dependen de
la geometría (tren, colas, punto neutro) y no del reparto de la carga.

Uso desde la raíz del proyecto:

    python 07_Comprobaciones/codigo/centrado/hoja_centrado.py [--sin-figura]

Escribe 07_Comprobaciones/resultados/centrado/hoja_centrado.json y la figura
01_Memoria/figuras/14_estabilidad/envolvente_cg_cad.svg.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo"))

CASO = RAIZ / "03_Resultados" / "aerodinamica_13" / "casos" / "MD1_ih30_m053"
CARGAS_CAD = RAIZ / "03_Resultados" / "cabina" / "comprobaciones" / "cargas_centrado.csv"
SALIDA = RAIZ / "03_Resultados" / "centrado"

# ALAS reparte los 18 t de RF-08 dentro del mobiliario, en su estación única (hallazgo
# documentado en 08_Notas_relevantes/hallazgos_alas.md).
MASA_RF08_KG = 18_000.0


@dataclass(frozen=True)
class Masa:
    nombre: str
    kg: float
    x: float


def momento(masas: list[Masa]) -> tuple[float, float]:
    """Masa total y estación de su centro de gravedad."""
    m = sum(c.kg for c in masas)
    return m, sum(c.kg * c.x for c in masas) / m


def cma_desde_estados(estados: list[dict]) -> tuple[float, float]:
    """Borde de ataque y longitud de la CMA ajustados a los estados de ALAS (x, % CMA)."""
    x = np.array([e["cg_m"][0] for e in estados])
    p = np.array([e["cg_pct_mac"] for e in estados]) / 100.0
    longitud, borde = np.polyfit(p, x, 1)
    return float(borde), float(longitud)


def leer_caso(caso: Path = CASO) -> dict:
    db = json.loads((caso / "design_database.json").read_text(encoding="utf-8"))
    env = json.loads((caso / "plots" / "cg_envelope.json").read_text(encoding="utf-8"))
    balance = db["feasibility"]["mass_balance"]
    series = {s["name"]: s for s in env["panels"][0]["series"]}
    return {"balance": balance, "series": series,
            "combustible_ruta_kg": db["feasibility"]["fuel_loading"]["analyzed_carried_fuel_kg"],
            "combustible_aterrizaje_kg": (db["feasibility"]["fuel_loading"]["analyzed_landing_mass_kg"]
                                          - db["feasibility"]["fuel_loading"]["zero_fuel_mass_kg"]),
            "mtow_kg": db["weights"]["mtow_kg"]}


def oew_alas(balance: dict) -> list[Masa]:
    return [Masa(r["id"], r["mass_kg"], r["position_m"][0]) for r in balance["ledger_items"]
            if r["group"] != "payload"]


def pago_alas(balance: dict) -> list[Masa]:
    return [Masa(r["id"], r["mass_kg"], r["position_m"][0]) for r in balance["ledger_items"]
            if r["group"] == "payload"]


def leer_cargas_cad(ruta: Path = CARGAS_CAD) -> tuple[list[Masa], list[Masa]]:
    """Carga de pago (RF-01 a RF-07) y equipos de misión (RF-08) con estaciones del CAD."""
    pago, rf08 = [], []
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            c = Masa(r["Elemento"], float(r["Masa (kg)"]), float(r["Estación (m)"]))
            (rf08 if r["Grupo"] == "RF-08" else pago).append(c)
    return pago, rf08


def oew_cad(balance: dict, rf08: list[Masa]) -> list[Masa]:
    """OEW de ALAS con los 18 t de RF-08 llevados del mobiliario a las estaciones del CAD."""
    masas = oew_alas(balance)
    mob = next(c for c in masas if c.nombre == "furnishings")
    assert abs(sum(c.kg for c in rf08) - MASA_RF08_KG) < 1e-6
    masas = [c for c in masas if c.nombre != "furnishings"]
    masas.append(Masa("furnishings_sin_rf08", mob.kg - MASA_RF08_KG, mob.x))
    return masas + rf08


def vector_combustible(balance: dict, cargas_kg: np.ndarray) -> np.ndarray:
    """Momento (kg·m) del combustible con el vector de ALAS (centro del combustible frente a
    su masa, con la secuencia de llenado y el reparto dentro de cada depósito)."""
    curva = balance["fuel_cg_curve"]
    q = np.array([p["fuel_kg"] for p in curva])
    x = np.array([p["cg_m"][0] for p in curva])
    if cargas_kg.max() > q[-1] + 1e-6:
        raise ValueError("La carga de combustible supera la capacidad de los depósitos")
    return cargas_kg * np.interp(cargas_kg, q, x)


def patata_embarque(base: list[Masa], pago: list[Masa]) -> tuple[np.ndarray, ...]:
    """Embarque de bodega y después ocupantes, de delante a atrás y de atrás a delante."""
    bodega = [c for c in pago if any(k in c.nombre for k in ("Equipaje", "Suministros",
                                                              "point_mass"))]
    ocup = sorted((c for c in pago if c not in bodega), key=lambda c: c.x)
    m0, x0 = momento(base)
    mb, xb = momento(bodega)
    m1, mom1 = m0 + mb, m0 * x0 + mb * xb
    curvas = []
    for orden in (ocup, ocup[::-1]):
        m, mom = [m0, m1], [m0 * x0, mom1]
        for c in orden:
            m.append(m[-1] + c.kg)
            mom.append(mom[-1] + c.kg * c.x)
        curvas.append((np.array(m), np.array(mom) / np.array(m)))
    return curvas[0][0], curvas[0][1], curvas[1][1]


def limite_rotacion(series: dict, masa_kg: np.ndarray) -> np.ndarray:
    """Límite delantero de despegue de ALAS, extrapolado linealmente fuera de su intervalo."""
    s = series["takeoff CG limit forward"]
    m, x = np.array(s["y"]), np.array(s["x"])
    out = np.interp(masa_kg, m, x)
    alto = masa_kg > m[-1]
    out[alto] = x[-1] + (x[-1] - x[-2]) / (m[-1] - m[-2]) * (masa_kg[alto] - m[-1])
    return out


def cruce_minimo(masa: np.ndarray, x_pct: np.ndarray, limite: np.ndarray) -> float | None:
    """Primera masa a partir de la cual el centrado queda detrás del límite delantero."""
    d = x_pct - limite
    if d[0] >= 0:
        return float(masa[0])
    for i in range(1, len(d)):
        if d[i - 1] < 0 <= d[i]:
            return float(masa[i - 1] + (masa[i] - masa[i - 1]) * -d[i - 1] / (d[i] - d[i - 1]))
    return None


def calcular(caso: Path = CASO) -> dict:
    c = leer_caso(caso)
    bal, series = c["balance"], c["series"]
    borde, cma = cma_desde_estados(bal["states"])
    pct = lambda x: 100.0 * (np.asarray(x) - borde) / cma  # noqa: E731
    pago_cad, rf08 = leer_cargas_cad()
    lim_vuelo = float(series["flight CG limit forward"]["x"][0])
    lim_tras = float(series["takeoff CG limit aft"]["x"][0])

    casos = {"ALAS": (oew_alas(bal), pago_alas(bal)), "CAD": (oew_cad(bal, rf08), pago_cad)}
    combustible = np.linspace(0.0, c["mtow_kg"] - sum(m.kg for m in casos["ALAS"][0])
                              - sum(m.kg for m in casos["ALAS"][1]), 400)
    out: dict = {"cma_borde_ataque_m": borde, "cma_m": cma,
                 "limite_trasero_pct": lim_tras, "limite_delantero_vuelo_pct": lim_vuelo,
                 "casos": {}}
    for nombre, (oew, pago) in casos.items():
        m_oew, x_oew = momento(oew)
        m_zfw, x_zfw = momento(oew + pago)
        res = {"OEW": {"masa_t": m_oew / 1e3, "x_m": x_oew, "pct": float(pct(x_oew))},
               "ZFW": {"masa_t": m_zfw / 1e3, "x_m": x_zfw, "pct": float(pct(x_zfw))}}
        mp, fwd, aft = patata_embarque(oew, pago)
        res["patata"] = {"masa_t": (mp / 1e3).tolist(), "delante_atras_pct": pct(fwd).tolist(),
                         "atras_delante_pct": pct(aft).tolist()}
        mom = vector_combustible(bal, combustible)
        masa = m_zfw + combustible
        p = pct((m_zfw * x_zfw + mom) / masa)
        lim = limite_rotacion(series, masa)
        estados = {}
        for clave, q in (("Aterrizaje con reservas", c["combustible_aterrizaje_kg"]),
                         ("Despegue de la ruta", c["combustible_ruta_kg"]),
                         ("MTOW", combustible[-1])):
            i = int(np.argmin(abs(combustible - q)))
            estados[clave] = {"masa_t": masa[i] / 1e3, "pct": float(p[i]),
                              "limite_rotacion_pct": float(lim[i])}
        m_min = cruce_minimo(masa, p, lim)
        m_vuelo = cruce_minimo(masa, p, np.full_like(p, lim_vuelo))
        k = int(np.argmax(p))
        res.update({
            "masa_t": (masa / 1e3).tolist(), "pct": p.tolist(), "estados": estados,
            "combustible_minimo_despegue_t": None if m_min is None else (m_min - m_zfw) / 1e3,
            "combustible_minimo_vuelo_t": None if m_vuelo is None else (m_vuelo - m_zfw) / 1e3,
            "centrado_mas_retrasado": {"masa_t": float(masa[k] / 1e3), "pct": float(p[k])},
            "centrado_mas_adelantado_en_vuelo_pct": float(p[masa <= 236_110].min()),
        })
        out["casos"][nombre] = res
    # Comprobación: con las entradas de ALAS y su secuencia se reproduce su curva.
    alas_fc = series["fuel curve"]
    s = out["casos"]["ALAS"]
    out["error_max_frente_a_curva_ALAS_pct"] = float(np.max(np.abs(
        np.interp(np.array(alas_fc["y"]) / 1e3, s["masa_t"], s["pct"]) - np.array(alas_fc["x"]))))
    out["limite_rotacion"] = {"masa_t": [v / 1e3 for v in series["takeoff CG limit forward"]["y"]],
                              "pct": series["takeoff CG limit forward"]["x"]}
    return out


def figura(r: dict, destino: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from figuras.estilo import (ANCHO_TEXTO_IN, GRIS, GRIS_CLARO, GRIS_OSCURO, VERDE,
                                VERDE_OSCURO, aplicar_estilo)

    aplicar_estilo()
    fig, ax = plt.subplots(figsize=(ANCHO_TEXTO_IN, 3.9), layout="constrained")
    m = np.linspace(185, 340, 50)
    lr = limite_rotacion({"takeoff CG limit forward": {
        "y": [v * 1e3 for v in r["limite_rotacion"]["masa_t"]], "x": r["limite_rotacion"]["pct"]}},
        m * 1e3)
    ax.plot(lr[m >= 204], m[m >= 204], color="black", lw=1.0, label="Límite de rotación")
    ax.axvline(r["limite_delantero_vuelo_pct"], color="black", lw=0.8, ls=(0, (6, 3)),
               label="Límite delantero en vuelo")
    ax.axvline(r["limite_trasero_pct"], color="black", lw=1.0, ls="-.",
               label="Límite trasero (carga de morro)")
    estilos = {"ALAS": dict(color=GRIS, lw=1.0), "CAD": dict(color=VERDE_OSCURO, lw=1.4)}
    for caso, rot in (("ALAS", "ALAS"), ("CAD", "estaciones del CAD")):
        c = r["casos"][caso]
        p = c["patata"]
        ax.fill_betweenx(p["masa_t"], p["delante_atras_pct"], p["atras_delante_pct"],
                         color=VERDE if caso == "CAD" else GRIS_CLARO, alpha=0.35, lw=0,
                         label=f"Embarque, {rot}")
        ax.plot(c["pct"], c["masa_t"], **estilos[caso], label=f"Combustible, {rot}")
        puntos = [(e, c[e]) for e in ("OEW", "ZFW")] + [
            (et, c["estados"][k]) for et, k in (("LW", "Aterrizaje con reservas"),
                                                 ("TOW", "Despegue de la ruta"), ("MTOW", "MTOW"))]
        for et, e in puntos:
            ax.plot(e["pct"], e["masa_t"], "o", ms=3, color=estilos[caso]["color"], zorder=5)
            if caso == "CAD" or et in ("OEW", "ZFW"):
                dcha = et in ("TOW", "MTOW")
                ax.annotate(et, (e["pct"], e["masa_t"]), xytext=(5 if dcha else -4, -8 if dcha else 3),
                            textcoords="offset points", ha="left" if dcha else "right", fontsize=7,
                            color=GRIS_OSCURO)
    ax.set_xlabel("Posición del centro de gravedad (% CMA)")
    ax.set_ylabel("Masa del avión (t)")
    ax.set_xlim(8, 36)
    ax.set_ylim(185, 342)
    ax.grid(True, color=GRIS_CLARO, lw=0.5)
    ax.set_axisbelow(True)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    ax.legend(loc="upper left", fontsize=7)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sin-figura", action="store_true")
    a = ap.parse_args(argv)
    r = calcular()
    SALIDA.mkdir(parents=True, exist_ok=True)
    resumen = {k: v for k, v in r.items()}
    (SALIDA / "hoja_centrado.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False),
                                               encoding="utf-8")
    if not a.sin_figura:
        figura(r, RAIZ / "01_Memoria" / "figuras" / "14_estabilidad" / "envolvente_cg_cad.svg")
    print(f"CMA: borde {r['cma_borde_ataque_m']:.3f} m, longitud {r['cma_m']:.3f} m")
    print(f"Error frente a la curva de ALAS: {r['error_max_frente_a_curva_ALAS_pct']:.3f} % CMA")
    for caso, c in r["casos"].items():
        print(f"\n{caso}: OEW {c['OEW']['pct']:.2f} %, ZFW {c['ZFW']['pct']:.2f} %")
        print(f"  mín. combustible en vuelo {c['combustible_minimo_vuelo_t']:.2f} t")
        print(f"  mín. combustible despegue {c['combustible_minimo_despegue_t']:.1f} t, "
              f"más retrasado {c['centrado_mas_retrasado']}, más adelantado en vuelo "
              f"{c['centrado_mas_adelantado_en_vuelo_pct']:.2f} %")
        for k, e in c["estados"].items():
            print(f"    {k}: {e['masa_t']:.1f} t, {e['pct']:.2f} % "
                  f"(rotación {e['limite_rotacion_pct']:.2f} %)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
