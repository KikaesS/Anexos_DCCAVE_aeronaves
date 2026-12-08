"""Ejecuta con alas_v1.5.0_v2.exe los casos de casos_optimizacion.py.

Resultados del 747-8I en 03_Simulaciones_ALAS/resultados/ALAS_747_8i/<fecha>_<caso>/ y del avión de
Raymer en 03_Simulaciones_ALAS/resultados/21112026_ALAS_v1.5_v2/Raymer/<caso>/. Cada carpeta guarda la
salida de ALAS (gráficas SVG con sus datos, design_database.json, run_manifest.json),
el registro de consola (consola.log) y una copia del caso (caso.json y caso.yaml).

Uso:
    python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/ejecutar_casos_optimizacion.py [--solo NOMBRE ...]
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import shutil
import subprocess
import time
from pathlib import Path

RAIZ = _RP("")
EXE = RAIZ / "Herramientas_externas/ALAS/alas_v1.5.0_v2.exe"
CASOS = RAIZ / "03_Simulaciones_ALAS/resultados/21112026_ALAS_v1.5_v2"
FECHA = "2026-11-21"
SEMILLA = 20260922  # la de ALAS por defecto, explícita para poder repetir la búsqueda


def carpeta_resultados(caso: Path) -> Path:
    if caso.parent.name == "747_8I":
        return RAIZ / "03_Simulaciones_ALAS/resultados/ALAS_747_8i" / f"{FECHA}_{caso.stem.removeprefix('B-747-8i_')}"
    return caso.parent / caso.stem


def orden(casos: list[Path]) -> list[Path]:
    """Primero los análisis, después las optimizaciones."""
    return sorted(casos, key=lambda p: ("_opt_" in p.stem, p.parent.name, p.stem))


def ejecutar(caso: Path) -> int:
    salida = carpeta_resultados(caso)
    if salida.exists():
        shutil.rmtree(salida)
    salida.mkdir(parents=True)
    shutil.copy2(caso, salida / "caso.json")
    shutil.copy2(caso.with_suffix(".yaml"), salida / "caso.yaml")
    orden_alas = [str(EXE), "--config", str(caso), "--output", str(salida), "--plot-data",
                  "--no-baseline", "--seed", str(SEMILLA)]
    if "_opt_" in caso.stem:
        orden_alas += ["--optimization-solver", "vlm"]
    else:
        orden_alas += ["--no-optimize"]
    t0 = time.time()
    r = subprocess.run(orden_alas, cwd=EXE.parent, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    dt = time.time() - t0
    (salida / "consola.log").write_text(
        "$ " + " ".join(orden_alas) + "\n\n" + r.stdout + "\n--- stderr ---\n" + r.stderr
        + f"\n--- código de salida {r.returncode}, {dt:.0f} s ---\n", encoding="utf-8")
    print(f"{caso.stem}: código {r.returncode} en {dt:.0f} s -> {salida}", flush=True)
    return r.returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--solo", nargs="*", default=None, help="nombres de caso (sin extensión)")
    args = ap.parse_args(argv)
    casos = orden(sorted(CASOS.glob("*/*.json")))
    if args.solo:
        casos = [c for c in casos if c.stem in args.solo]
    for caso in casos:
        ejecutar(caso)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
