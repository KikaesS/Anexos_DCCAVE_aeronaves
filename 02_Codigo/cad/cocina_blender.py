"""Construcción en Blender de la cocina (galley) del avión presidencial a partir de cocina_geometria.

Lo usan modelar_cocina_af1.py (archivo aislado, con revestimiento curvo) y
ensamblar_interior_af1.py (módulos colocados en las cajas de las cocinas). Reutiliza las
primitivas, la colocación y la fusión de aseo_blender, y sus texturas CC0 de ambientCG.
"""

from __future__ import annotations

import bpy

import aseo_blender as ab
import aseo_geometria as ag
import cocina_geometria as cg

ab.TABLA_MAT.update({
    "AF1_Gal_Panel": ((0.72, 0.73, 0.74), 0.0, 0.45, "Plastic010", 1.5, 0.20),
    "AF1_Gal_Wall": ((0.66, 0.61, 0.53), 0.0, 0.60, "Plastic010", 1.0, 0.30, False),
    "AF1_Gal_Floor": ((0.07, 0.15, 0.48), 0.0, 0.80, "Rubber004", 1.2, 0.50, False),
    "AF1_Gal_Counter": ((0.58, 0.60, 0.88), 0.0, 0.35, "Plastic010", 2.0, 0.10, False),
    "AF1_Gal_Cart": ((0.80, 0.81, 0.82), 0.3, 0.35, "Plastic010", 2.0, 0.10, False),  # aluminio pintado
    "AF1_Gal_Latch": ((0.72, 0.06, 0.06), 0.0, 0.35, None, 1.0, 0.0),
    "AF1_Gal_Black": ((0.04, 0.04, 0.045), 0.0, 0.40, None, 1.0, 0.0),
    "AF1_Gal_Placard": ((0.94, 0.94, 0.92), 0.0, 0.30, None, 1.0, 0.0),
})

GRUPOS = ("envolvente", "estructura", "carros", "unidades", "armario")


def construir(c: cg.Cotas, prefijo: str, colecciones: dict[str, bpy.types.Collection],
              envolvente: bool = True) -> dict[str, list[bpy.types.Object]]:
    """Construye la cocina; colecciones debe tener las claves de GRUPOS."""
    k = ab.Constructor(c, prefijo, colecciones)
    W, D, L = c.ancho, c.fondo, c.lateral
    et = c.espesor_trasero
    z_bajo_enc = c.z_encimera - c.espesor_encimera

    # Envolvente: el modelo aislado lleva mamparo, revestimiento curvo y suelo; en el avión, solo el suelo
    if envolvente:
        e = c.envolvente()
        k.caja("Floor", 0.0, D + c.pasillo, float(ag.y_pared(0.0, e)), W / 2 + 0.30, -c.espesor_suelo, 0.0,
               "AF1_Gal_Floor", "envolvente", bisel=0.0)
        k.objeto("Wall_Back", ag.prisma(ag.seccion_mamparo(e), -e.espesor, 0.0, "x"), "AF1_Gal_Wall", "envolvente")
        k.objeto("Wall_Outboard", ag.prisma(ag.seccion_revestimiento(e), 0.0, D + c.pasillo, "x"), "AF1_Gal_Wall",
                 "envolvente", suave=True)
    else:
        k.caja("Floor", 0.0, c.fondo_total, -W / 2, W / 2, -c.espesor_suelo, 0.0, "AF1_Gal_Floor", "estructura",
               bisel=0.0)

    # Estructura: panel trasero, laterales, separadores, estante y encimera
    k.objeto("Back_Panel", ag.prisma(cg.seccion_trasera(c, c.z_armario[1]), 0.0, et, "x"), "AF1_Gal_Panel",
             "estructura")
    for tag, y0, y1 in (("Outboard", -W / 2, -W / 2 + L), ("Inboard", W / 2 - L, W / 2)):
        k.caja(f"Side_{tag}", et, D, y0, y1, 0.0, z_bajo_enc, "AF1_Gal_Panel", "estructura", bisel=0.003)
    zs0, zs1 = c.z_estante, c.z_estante + c.espesor_estante
    k.caja("Shelf", et, D, -W / 2 + L, W / 2 - L, zs0, zs1, "AF1_Gal_Panel", "estructura", bisel=0.003)
    for i in range(1, c.n_carros):
        y = -W / 2 + L + i * c.paso
        k.caja(f"Divider_Low_{i}", et, D, y - 0.006, y + 0.006, 0.0, zs0, "AF1_Gal_Panel", "estructura", bisel=0.002)
        k.caja(f"Divider_High_{i}", et, D, y - 0.006, y + 0.006, zs1, z_bajo_enc, "AF1_Gal_Panel", "estructura",
               bisel=0.002)
    k.caja("Countertop", 0.0, c.fondo_total, -W / 2, W / 2, z_bajo_enc, c.z_encimera, "AF1_Gal_Counter", "estructura",
           bisel=0.004)

    # Carros con ruedas y pestillos giratorios rojos en el canto del estante
    xf = D - 0.005
    for i, yc in enumerate(c.centros_huecos()):
        n = i + 1
        a = c.ancho_carro / 2
        k.caja(f"Cart_{n}", xf - c.fondo_carro, xf, yc - a, yc + a, 2 * c.r_rueda, c.alto_carro, "AF1_Gal_Cart",
               "carros", bisel=0.006)
        k.caja(f"Cart_{n}_Door", xf, xf + 0.003, yc - 0.12, yc + 0.12, 0.10, 0.50, "AF1_Gal_Cart", "carros",
               bisel=0.0015)
        k.caja(f"Cart_{n}_Door_Latch", xf + 0.003, xf + 0.006, yc + 0.075, yc + 0.105, 0.27, 0.33, "AF1_Gal_Black",
               "carros", bisel=0.001)
        k.caja(f"Cart_{n}_Handle", xf, xf + 0.002, yc - 0.08, yc + 0.08, c.alto_carro - 0.06, c.alto_carro - 0.035,
               "AF1_Gal_Black", "carros", bisel=0.001)
        k.caja(f"Cart_{n}_Placard", xf, xf + 0.002, yc - 0.06, yc + 0.06, 0.53, 0.57, "AF1_Gal_Placard", "carros",
               bisel=0.001)
        k.objeto(f"Cart_{n}_Wheels", cg.ruedas(c, yc), "AF1_Gal_Black", "carros", suave=True)
        for tag, dy in (("L", -0.10), ("R", 0.10)):
            y = yc + dy
            k.caja(f"Turnbutton_{n}{tag}", D, D + 0.008, y - 0.008, y + 0.008, zs0 - 0.055, zs1 - 0.004,
                   "AF1_Gal_Latch", "carros", bisel=0.002)
            k.objeto(f"Turnbutton_{n}{tag}_Pivot", ag.cilindro((D, y, zs0 + 0.004), (D + 0.012, y, zs0 + 0.004), 0.006),
                     "AF1_Gal_Black", "carros", suave=True)

    # Unidades estándar sobre el estante: contenedores y horno con mando
    zu0, zu1 = zs1 + 0.005, z_bajo_enc - 0.005
    zm = 0.5 * (zu0 + zu1)
    for i, yc in enumerate(c.centros_huecos()):
        n = i + 1
        tipo = c.tipo_unidad(i)
        k.caja(f"Unit_{n}_{tipo}", xf - c.fondo_unidad, xf, yc - 0.145, yc + 0.145, zu0, zu1, "AF1_Gal_Cart",
               "unidades", bisel=0.005)
        if tipo == "horno":
            k.caja(f"Unit_{n}_Handle", xf, xf + 0.002, yc - 0.10, yc + 0.10, zu1 - 0.05, zu1 - 0.035, "AF1_Gal_Black",
                   "unidades", bisel=0.001)
            k.objeto(f"Unit_{n}_Knob", ag.cilindro((xf, yc, zm - 0.02), (xf + 0.018, yc, zm - 0.02), 0.03, 32),
                     "AF1_Lav_Chrome", "unidades", suave=True)
            k.objeto(f"Unit_{n}_Dial", ag.cilindro((xf + 0.018, yc, zm - 0.02), (xf + 0.020, yc, zm - 0.02), 0.022, 32),
                     "AF1_Gal_Black", "unidades", suave=True)
        else:
            k.caja(f"Unit_{n}_Handle", xf, xf + 0.002, yc - 0.06, yc + 0.06, zu1 - 0.05, zu1 - 0.038, "AF1_Gal_Placard",
                   "unidades", bisel=0.001)
            k.caja(f"Unit_{n}_Placard", xf, xf + 0.002, yc - 0.035, yc + 0.035, zm - 0.06, zm - 0.01, "AF1_Gal_Placard",
                   "unidades", bisel=0.001)

    # Armario alto de dos puertas con pestillos empotrados
    ya, yb = cg.y0_armario(c), W / 2
    za, zb = c.z_armario
    fa = c.fondo_armario
    k.caja("Overhead_Cabinet", et, fa, ya, yb, za, zb, "AF1_Gal_Panel", "armario", bisel=0.006)
    ym = 0.5 * (ya + yb)
    for tag, y0, y1, yl in (("L", ya + 0.006, ym - 0.002, ym - 0.05), ("R", ym + 0.002, yb - 0.006, ym + 0.05)):
        k.caja(f"Cabinet_Door_{tag}", fa, fa + 0.012, y0, y1, za + 0.008, zb - 0.008, "AF1_Gal_Panel", "armario",
               bisel=0.003)
        zc = 0.5 * (za + zb)
        k.caja(f"Cabinet_Latch_{tag}", fa + 0.012, fa + 0.016, yl - 0.02, yl + 0.02, zc - 0.04, zc + 0.04,
               "AF1_Gal_Black", "armario", bisel=0.002)
        k.caja(f"Cabinet_Latch_{tag}_Paddle", fa + 0.016, fa + 0.018, yl - 0.012, yl + 0.012, zc - 0.028, zc + 0.028,
               "AF1_Gal_Placard", "armario", bisel=0.001)
    return k.piezas
