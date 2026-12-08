"""Carga de pago de la cabina en ALAS, redibujada en SVG con el estilo de la memoria.

Sustituye a la captura de la página de carga de ALAS, cuyos rótulos de masas se montaban
unos sobre otros. Toma los datos del propio caso de ALAS: contorno lateral del fuselaje y
suelos (plots/cabin_payload.json), zonas y masas puntuales (payload_layout.json) y centro de
gravedad sin combustible (design_database.json).

Salida: 01_Memoria/figuras/11_fuselaje/alas_cabina_interior.svg y copia en 04_Editables.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import esquema_sistemas as es  # noqa: E402

RAIZ = _RP("")
CASO = RAIZ / "03_Resultados" / "aerodinamica_13" / "casos" / "MD1_final"
DESTINO = RAIZ / "01_Memoria" / "figuras" / "11_fuselaje" / "alas_cabina_interior.svg"
EDITABLE = RAIZ / "04_Editables" / "propuesta_cabina" / "alas_cabina_interior.svg"

LILA = "rgb(232,222,240)"         # zonas de cabina, como en ALAS pero más claro
LILA_LN = "rgb(150,120,175)"
GRIS_PUERTA = "white"
ROJO = "rgb(192,57,43)"

# Masas puntuales agrupadas para rotularlas sin solapes: (ids, rótulo, posición del texto
# en (s, z) de ALAS, ancla)
GRUPOS = (
    (("rf08_blindaje_com",), ["Blindaje HEMP del centro", "de comunicaciones, 3.0 t"], (6.0, 8.6), "middle"),
    (("rf08_mando", "rf08_blindaje_c3"), ["Equipos de mando, 5.0 t, y", "blindaje HEMP de la bodega C3, 3.6 t"],
     (14.0, -5.4), "middle"),
    (("equipaje_1", "equipaje_2", "equipaje_3"), "Equipaje, 3 × 1.0 t", (36.0, -5.4), "middle"),
    (("suministros_1", "suministros_2"), "Suministros para 72 h, 2 × 1.25 t", (55.0, -5.4), "middle"),
)


def datos():
    plot = json.loads((CASO / "plots" / "cabin_payload.json").read_text(encoding="utf-8"))
    lateral = plot["panels"][3]["series"]
    contorno = np.c_[lateral[0]["x"], lateral[0]["y"]]
    suelos = [float(s["y"][0]) for s in lateral[1:3]]
    capa = json.loads((CASO / "payload_layout.json").read_text(encoding="utf-8"))
    zonas = [it for it in capa["layout"]["items"] if it["kind"] == "zone"
             and not it["label"].endswith("(occupants)")]
    masas = {p["id"]: p for p in capa["effective_config"]["cabin"]["payload_items"]["point_masses"]}
    bd = json.loads((CASO / "design_database.json").read_text(encoding="utf-8"))
    cg = next(s for s in bd["feasibility"]["mass_balance"]["states"] if s["state"] == "zero fuel")
    return contorno, suelos, zonas, masas, cg


def figura(destino: Path | None = None, editable: Path | None = None) -> Path:
    destino = destino or DESTINO
    editable = editable or EDITABLE
    contorno, suelos, zonas, masas, cg = datos()
    L = es.Lienzo()
    L.add(f'<rect id="Fondo" x="0" y="0" width="{es.ANCHO:g}" height="ALTO" style="fill:white;"/>')
    E = es.Escala(s0=-1.5, z1=10.0, k=(es.ANCHO - 30) / 77.5, x0=15.0, y0=6.0)

    L.abrir("Fuselaje")
    L.add(f'<path d="{es.ruta([E(s, z) for s, z in contorno])}Z" style="fill:white;'
          f'stroke:{es.TINTA};stroke-width:1px;"/>')
    for z in suelos:
        L.add(f'<path d="{es.ruta([E(2.0, z), E(66.0, z)])}" style="fill:none;'
              f'stroke:{es.GRIS_LN};stroke-width:0.6px;stroke-dasharray:3,2;"/>')
    L.cerrar()

    L.abrir("Zonas")
    for it in zonas:
        g = it["geometry_m"]
        s0, s1 = g["center_x"] - g["length"] / 2, g["center_x"] + g["length"] / 2
        z0, z1 = g["center_z"] - g["height"] / 2, g["center_z"] + g["height"] / 2
        x0, y0 = E(s0, z1)
        x1, y1 = E(s1, z0)
        puerta = it["label"].startswith("Puerta")
        L.add(f'<rect id="{L.id("Zona_" + it["label"].split()[0])}" x="{es._f(x0)}" '
              f'y="{es._f(y0)}" width="{es._f(x1 - x0)}" height="{es._f(y1 - y0)}" '
              f'style="fill:{GRIS_PUERTA if puerta else LILA};stroke:{LILA_LN};stroke-width:0.6px;"/>')
    L.cerrar()

    # Centro de gravedad sin combustible
    L.abrir("CG_sin_combustible")
    xg = cg["cg_m"][0]
    L.add(f'<path d="{es.ruta([E(xg, 7.6), E(xg, -3.9)])}" style="fill:none;stroke:{ROJO};'
          'stroke-width:1px;stroke-dasharray:4,3;"/>')
    es.texto(L, E(xg, 7.6)[0], E(xg, 7.6)[1] - 4,
             f"CG sin combustible: {cg['cg_pct_mac']:.1f} % de la CMA", 12, ROJO, "middle")
    L.cerrar()

    L.abrir("Masas_puntuales")
    for ids, texto, pos, ancla in GRUPOS:
        pts = []
        for i in ids:
            p = masas[i]
            x, y = E(p["x_m"], p["z_m"])
            if (round(x), round(y)) not in [(round(a), round(b)) for a, b in pts]:
                L.add(f'<path id="{L.id("Masa_" + i)}" d="{es.ruta([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)])}Z" '
                      f'style="fill:{es.VERDE_CLARO};stroke:{es.VERDE};stroke-width:1px;"/>')
            pts.append((x, y))
        destinos = []
        for x, y in pts:
            if (x, y) not in destinos:
                destinos.append((x, y - 6) if pos[1] > 0 else (x, y + 6))
        es.rotulo(L, "R_" + ids[0], texto, E(*pos), destinos, ancla)
    L.cerrar()

    # Leyenda
    L.abrir("Leyenda")
    xl, yl = E(58.0, 9.4)
    for k, (fill, stroke, txt, rombo) in enumerate((
            (LILA, LILA_LN, "Zona de cabina", False),
            (GRIS_PUERTA, LILA_LN, "Franja de puerta", False),
            (es.VERDE_CLARO, es.VERDE, "Masa puntual", True))):
        x, yl_k = xl, yl + k * 15
        if rombo:
            L.add(f'<path d="{es.ruta([(x + 7, yl_k - 9), (x + 12, yl_k - 4), (x + 7, yl_k + 1), (x + 2, yl_k - 4)])}Z" '
                  f'style="fill:{fill};stroke:{stroke};stroke-width:1px;"/>')
        else:
            L.add(f'<rect x="{es._f(x)}" y="{es._f(yl_k - 9)}" width="14" height="10" '
                  f'style="fill:{fill};stroke:{stroke};stroke-width:0.8px;"/>')
        es.texto(L, x + 20, yl_k, txt, 12, es.GRIS_TX)
    L.cerrar()

    alto = E(0, -7.6)[1]
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(L.svg(alto), encoding="utf-8")
    editable.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(destino, editable)
    return destino


if __name__ == "__main__":
    print(figura())
