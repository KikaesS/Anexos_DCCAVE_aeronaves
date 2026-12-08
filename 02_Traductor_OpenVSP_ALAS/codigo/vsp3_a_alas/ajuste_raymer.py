"""Variantes del avión de Raymer con el tren principal retrasado.

Parte del caso de análisis ``Raymer/Raymer_MD1_analisis.yaml``, que no se modifica,
y escribe en ``Raymer/ajuste/`` un caso por desplazamiento del tren principal
(bogies de ala y de fuselaje juntos, hacia la cola). El tren de morro no se mueve.

La posición del tren principal se elige con el reparto estático de carga entre
patas: con el tren de morro en x_n y el principal efectivo en x_m, la fracción
del peso sobre el morro con el centro de gravedad en x_cg es

    N = (x_m - x_cg) / (x_m - x_n)

y debe quedar entre el 5 y el 20 % (memoria, cap. 12) en todo el intervalo de
centrados.

Con ``--morro-min`` se fija además la carga mínima en el tren de morro (y la máxima del
principal, su complemento) y los casos se escriben en ``Raymer/ajuste_morro<valor>/``.
El 747-8I usa 0.0531, calibrado con la sección 7.3 del ACAP.

Uso:
    python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/ajuste_raymer.py 0.6 1.1 1.6 [--morro-min 0.0531] [--ejecutar]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

try:
    from casos_optimizacion import DESTINO, _poner, _r, a_json
except ImportError:  # importación como paquete en las pruebas
    from .casos_optimizacion import DESTINO, _poner, _r, a_json

BASE_RAYMER = DESTINO / "Raymer" / "Raymer_MD1_analisis.yaml"
CARPETA_AJUSTE = DESTINO / "Raymer" / "ajuste"


def fraccion_morro(x_m: float, x_cg: float, x_n: float) -> float:
    """Fracción del peso sobre el tren de morro (equilibrio estático en el suelo)."""
    return (x_m - x_cg) / (x_m - x_n)


def x_principal_para(fraccion: float, x_cg: float, x_n: float) -> float:
    """Estación del tren principal efectivo que da la fracción de morro pedida."""
    return (x_cg - fraccion * x_n) / (1.0 - fraccion)


def nombre_caso(desplazamiento_m: float) -> str:
    return f"Raymer_MD1_tren_{round(desplazamiento_m * 100):+04d}cm".replace("+", "mas").replace("-", "menos")


def retrasar_tren(texto: str, desplazamiento_m: float) -> str:
    """Desplaza todas las patas principales ``desplazamiento_m`` hacia la cola."""
    lg = yaml.safe_load(texto)["landing_gear"]
    L = lg["reference_station_fuselage_length_m"]
    x_n = lg["reference_nlg_x_fraction"] * L
    xs = [f * L + desplazamiento_m for f in lg["reference_mlg_x_fractions"]]
    x_ala, x_fus = xs[0], xs[-1]
    texto = _poner(texto, ["landing_gear", "reference_mlg_x_fractions"], [_r(x / L, 5) for x in xs],
                   f"Ajuste del avión de Raymer: tren principal {desplazamiento_m:+.2f} m respecto al\n"
                   f"cap. 12 (bogies de ala a {x_ala:.2f} m y de fuselaje a {x_fus:.2f} m) para\n"
                   "que la carga de morro quede entre el 5 y el 20 % con su centrado.")
    texto = _poner(texto, ["landing_gear", "reference_wheelbase_m"], _r(x_ala - x_n, 3))
    texto = _poner(texto, ["landing_gear", "reference_body_wheelbase_m"], _r(x_fus - x_n, 3))
    return texto


def fijar_morro_min(texto: str, fraccion: float) -> str:
    """Carga mínima en el tren de morro y máxima en el principal (su complemento)."""
    texto = _poner(texto, ["mass_model", "pct_load_nlg_min"], _r(fraccion, 4),
                   "Igual que el 747-8I: centrado más retrasado del ACAP, sección 7.3.")
    return _poner(texto, ["mass_model", "pct_load_mlg_max"], _r(1.0 - fraccion, 4))


def carpeta_morro(fraccion: float) -> Path:
    return DESTINO / "Raymer" / f"ajuste_morro{round(fraccion * 10000):04d}"


def generar(desplazamientos: list[float], base: Path = BASE_RAYMER,
            destino: Path = CARPETA_AJUSTE, morro_min: float | None = None) -> list[Path]:
    texto = base.read_text(encoding="utf-8")
    if morro_min is not None:
        texto = fijar_morro_min(texto, morro_min)
    destino.mkdir(parents=True, exist_ok=True)
    casos = []
    for d in desplazamientos:
        nuevo = retrasar_tren(texto, d)
        ruta = destino / f"{nombre_caso(d)}.yaml"
        ruta.write_text(nuevo, encoding="utf-8")
        ruta.with_suffix(".json").write_text(a_json(nuevo), encoding="utf-8")
        casos.append(ruta.with_suffix(".json"))
    return casos


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("desplazamientos", type=float, nargs="+", help="metros hacia la cola")
    ap.add_argument("--morro-min", type=float, default=None,
                    help="carga mínima en el tren de morro (fracción del peso)")
    ap.add_argument("--ejecutar", action="store_true", help="analizar cada caso con ALAS")
    args = ap.parse_args(argv)
    destino = CARPETA_AJUSTE if args.morro_min is None else carpeta_morro(args.morro_min)
    casos = generar(args.desplazamientos, destino=destino, morro_min=args.morro_min)
    for c in casos:
        print(c)
    if args.ejecutar:
        try:
            from ejecutar_casos_optimizacion import ejecutar
        except ImportError:
            from .ejecutar_casos_optimizacion import ejecutar
        for c in casos:
            ejecutar(c)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
