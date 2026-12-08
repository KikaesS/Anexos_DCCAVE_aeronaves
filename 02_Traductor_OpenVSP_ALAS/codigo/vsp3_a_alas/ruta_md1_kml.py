"""Ruta de la MD-1 (KADW-RJTT por Alaska y el Pacífico norte) en KML para ALAS.

ALAS v1.5.0 vuela la ruta de un archivo ``<origen>_<destino>.kml`` de su carpeta
de rutas (``routes_dir``, por defecto ``alas/data/routes`` junto al ejecutable)
antes que la ortodrómica entre aeropuertos. Solo lee el bloque
``<coordinates>`` (ternas ``lon,lat,alt``) y mide cada tramo con la fórmula del
semiverseno sobre una esfera de 6 371 km.

La ruta es la de la memoria (``00_Comun/codigo/figuras/fig_ruta_md1.py``): geodésicas
WGS84 entre Andrews, Elmendorf, 52° N 170° E, 45° N 155° E y Haneda, que evitan
el territorio ruso. Se muestrea densa para que ALAS siga esas geodésicas.

Uso desde la raíz del proyecto:
    python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/ruta_md1_kml.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import sys
from pathlib import Path

import numpy as np

RAIZ = _RP("")
sys.path.insert(0, str(RAIZ / "02_Codigo" / "figuras"))

import fig_ruta_md1 as fr  # noqa: E402

RADIO_ALAS_M = 6_371_000.0  # EARTH_RADIUS_M de alas-route
NMI_M = 1852.0
CARPETA_RUTAS = RAIZ / "Herramientas_externas" / "ALAS" / "alas" / "data" / "routes"


def distancia_alas_nmi(lon: np.ndarray, lat: np.ndarray) -> float:
    """Longitud de la polilínea como la mide ALAS (semiverseno, esfera de 6371 km)."""
    f1, f2 = np.radians(lat[:-1]), np.radians(lat[1:])
    dl = np.radians(lon[1:] - lon[:-1])
    a = np.sin((f2 - f1) / 2.0) ** 2 + np.cos(f1) * np.cos(f2) * np.sin(dl / 2.0) ** 2
    return float(np.sum(2.0 * RADIO_ALAS_M * np.arcsin(np.sqrt(a)))) / NMI_M


def kml(lon: np.ndarray, lat: np.ndarray) -> str:
    """Documento KML mínimo con la ruta como LineString."""
    puntos = " ".join(f"{x:.6f},{y:.6f},0" for x, y in zip(lon, lat))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n'
        "<name>MD-1 KADW-RJTT</name>\n"
        "<Placemark><name>KADW-PAED-52N170E-45N155E-RJTT</name><LineString>\n"
        f"<coordinates>{puntos}</coordinates>\n"
        "</LineString></Placemark>\n"
        "</Document></kml>\n"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--carpeta", type=Path, default=CARPETA_RUTAS, help="carpeta de rutas de ALAS")
    ap.add_argument("--puntos", type=int, default=120, help="puntos por tramo geodésico")
    args = ap.parse_args(argv)
    lon, lat = fr.trazado_ruta(n=args.puntos)
    args.carpeta.mkdir(parents=True, exist_ok=True)
    salida = args.carpeta / f"{fr.KADW.oaci}_{fr.RJTT.oaci}.kml"
    salida.write_text(kml(lon, lat), encoding="utf-8")
    print(f"Escrito {salida}: {len(lon)} puntos; {fr.distancia_ruta_nm():.1f} nmi en WGS84, "
          f"{distancia_alas_nmi(lon, lat):.1f} nmi medidas por ALAS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
