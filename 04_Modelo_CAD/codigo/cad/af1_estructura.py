"""Distribución estructural del interior del avión presidencial (sin dependencias de Blender).

Define, en coordenadas del documento de cabina (estación s desde la proa e y transversal,
positiva a babor), los tabiques, puertas, monumentos y escaleras de las tres cubiertas,
además de utilidades geométricas que se prueban fuera de Blender:

- perfiles redondeados de ventanas y marcos;
- peldaños de la escalera de caracol entre las cubiertas principal y superior;
- encaje de una caja de mobiliario en una sala con obstáculos (desplazamiento mínimo).

La traducción a coordenadas de mundo del modelo base y la generación de mallas se hacen en
ensamblar_interior_af1.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

import distribucion as dist

C = dist.Cubierta

# ---------------------------------------------------------------------------
# Cotas de diseño (m)
# ---------------------------------------------------------------------------
ESPESOR_TABIQUE = 0.08
ANCHO_PUERTA_SALA = 0.90
ALTO_PUERTA_SALA = 2.00
ANCHO_PUERTA_CABINA = 0.80
# Puerta de pasajeros: no menor que la salida de tipo A de CS 25.807 (1.07 x 1.83 m)
ANCHO_PUERTA_EXT = 1.07
ALTO_PUERTA_EXT = 1.93
HUELGO = 0.02                     # holgura entre mobiliario y paredes o entre muebles
ANTESALA_MEDICA = 2.2
RADIO_CARACOL = 0.60

CARA_LATERAL = dist.SEMIANCHO_CABINA_M                 # cara interior del revestimiento
R_SALAS = CARA_LATERAL - dist.ANCHO_PASILLO_M          # fachada exterior de las salas
Y_INT_SALAS = R_SALAS - ESPESOR_TABIQUE                # cara interior de la fachada

SALAS_CERRADAS = ("Despacho presidencial", "Sala de conferencias", "Suite médica", "Seguridad")
# Ninguna sala conserva el mobiliario del modelo VC-25A: su disposición no encaja en la nueva planta
SALAS_CON_MOBILIARIO_VC25A: tuple[str, ...] = ()


@dataclass(frozen=True)
class Puerta:
    """Hueco de paso en un tabique; centro medido a lo largo del tabique (y o s)."""

    centro: float
    ancho: float = ANCHO_PUERTA_SALA
    alto: float = ALTO_PUERTA_SALA


@dataclass(frozen=True)
class Tabique:
    """Tabique vertical recto.

    mamparo: plano s = s0 (= s1), de y0 a y1, o de lado a lado si completo;
    fachada: plano y = y0 (= y1, plano medio), de s0 a s1.
    """

    nombre: str
    cubierta: dist.Cubierta
    tipo: str
    s0: float
    s1: float
    y0: float = 0.0
    y1: float = 0.0
    puertas: tuple[Puerta, ...] = ()
    completo: bool = False
    alto_max: float | None = None        # altura sobre el suelo; None: hasta el techo


@dataclass(frozen=True)
class Caja:
    """Volumen en planta (monumento, escalera, trampilla o reserva de paso)."""

    nombre: str
    cubierta: dist.Cubierta
    tipo: str
    s0: float
    s1: float
    y0: float
    y1: float
    sala: str
    alto: float | None = None            # None: hasta el techo


def zona(nombre: str, cubierta: dist.Cubierta = C.PRINCIPAL) -> dist.Zona:
    return next(z for z in dist.zonas_de(cubierta) if z.nombre == nombre)


def doble_pasillo(s: float) -> bool:
    """La estación está en el tramo de doble pasillo continuo (entre las puertas 1 y 5)."""
    return dist.X_PASILLOS[0] <= s <= dist.X_PASILLOS[1]


# ---------------------------------------------------------------------------
# Límites físicos de cubierta (los fija la piel del fuselaje en el ensamblado)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Limites:
    """Estaciones útiles de cada cubierta tras comprobarlas contra la piel."""

    principal: tuple[float, float] = (2.0, 65.5)
    superior: tuple[float, float] = (4.5, 22.6)
    inferior_proa: tuple[float, float] = (6.5, 23.5)
    inferior_popa: tuple[float, float] = (38.5, 57.0)


# Escaleras de la cubierta inferior (recogidas): suben hasta una trampilla en el suelo
# principal, en las zonas libres de las puertas 1 y 4
LARGO_ESCALERA_INF = 2.95
ANCHO_ESCALERA_INF = 0.90


def escalera_inferior_proa(lim: Limites | None = None) -> tuple[float, float]:
    """(s_arranque, s_llegada): sube hacia proa hasta la zona libre de la puerta 1."""
    s_top = dist.PUERTAS_PRINCIPAL_M[0] - 0.20
    return s_top + LARGO_ESCALERA_INF, s_top


def escalera_inferior_popa() -> tuple[float, float]:
    """(s_arranque, s_llegada): sube hacia proa hasta la zona libre de la puerta 4."""
    s_top = zona("Granel: cargador y escalera trasera", C.INFERIOR).x0 + 0.10
    return s_top + LARGO_ESCALERA_INF, s_top


def trampillas() -> list[tuple[str, float, float]]:
    """(nombre, s0, s1) de las trampillas del suelo principal sobre las escaleras inferiores."""
    s1 = escalera_inferior_proa()[1]
    s4 = escalera_inferior_popa()[1]
    return [("MD_Hatch_P1", s1 - 0.30, s1 + 0.60),
            ("MD_Hatch_P4", s4 - 0.30, zona("Cocina central y aseos").x0 - HUELGO)]


def tabiques(lim: Limites = Limites()) -> list[Tabique]:
    t: list[Tabique] = []
    P = C.PRINCIPAL
    zp = {z.nombre: z for z in dist.zonas_de(P)}
    s_proa, s_popa = lim.principal

    # Cubierta principal: mamparos extremos y de la suite (de lado a lado)
    t.append(Tabique("MD_Bulkhead_Forward", P, "mamparo", s_proa, s_proa, completo=True))
    s_suite = zp["Suite presidencial"].x1
    t.append(Tabique("MD_Bulkhead_Suite", P, "mamparo", s_suite, s_suite, completo=True,
                     puertas=(Puerta(0.0),)))
    t.append(Tabique("MD_Bulkhead_Aft", P, "mamparo", s_popa, s_popa, completo=True))

    # Salas cerradas en el tramo de doble pasillo: mamparos entre fachadas y fachadas
    contiguas = {("Despacho presidencial", "Sala de conferencias"): Puerta(0.0),
                 ("Suite médica", "Seguridad"): None}
    hechos: set[float] = set()
    for nombre in SALAS_CERRADAS:
        z = zp[nombre]
        for s in (z.x0, z.x1):
            if any(abs(s - h) < 1e-6 for h in hechos):
                continue
            hechos.add(s)
            puertas = ()
            for (a, b), p in contiguas.items():
                if p is not None and abs(zp[a].x1 - s) < 1e-6 and abs(zp[b].x0 - s) < 1e-6:
                    puertas = (p,)
            t.append(Tabique(f"MD_Bulkhead_{s:.1f}", P, "mamparo", s, s, -R_SALAS, R_SALAS,
                             puertas=puertas))
        # Puertas de fachada: al centro de la sala (en la suite médica, al centro de la antesala)
        sc = 0.5 * (z.x0 + z.x1) if nombre != "Suite médica" else z.x0 + ANTESALA_MEDICA - 0.60
        for lado, tag in ((1, "L"), (-1, "R")):
            y = lado * (R_SALAS - ESPESOR_TABIQUE / 2)
            t.append(Tabique(f"MD_Facade_{nombre}_{tag}", P, "fachada", z.x0, z.x1, y, y,
                             puertas=(Puerta(sc),)))
    # Antesala de la suite médica
    s_ante = zp["Suite médica"].x0 + ANTESALA_MEDICA
    t.append(Tabique("MD_Partition_Medical", P, "mamparo", s_ante, s_ante, -Y_INT_SALAS, Y_INT_SALAS,
                     puertas=(Puerta(0.0),)))
    # Frente del estado mayor: tabique con puerta central (apoyo de los TCP de la puerta 2)
    s_em = zp["Estado mayor"].x0
    t.append(Tabique("MD_Partition_Staff", P, "mamparo", s_em, s_em, -R_SALAS, R_SALAS, puertas=(Puerta(0.0),)))
    # Separación de la prensa (sin paso a las zonas delanteras salvo por los pasillos)
    s_pr = zp["Prensa y acompañantes"].x0
    t.append(Tabique("MD_Partition_Press", P, "mamparo", s_pr, s_pr, -R_SALAS, R_SALAS))

    # Cubierta superior
    S = C.SUPERIOR
    zs = {z.nombre: z for z in dist.zonas_de(S)}
    s0u, s1u = lim.superior
    t.append(Tabique("UD_Glareshield_Bulkhead", S, "mamparo", s0u, s0u, completo=True, alto_max=0.95))
    t.append(Tabique("UD_Bulkhead_Cockpit", S, "mamparo", zs["Cabina de vuelo"].x1, zs["Cabina de vuelo"].x1,
                     completo=True, puertas=(Puerta(0.0, ANCHO_PUERTA_CABINA, 1.90),)))
    s_cr = zs["Descanso de tripulación de vuelo"].x1
    t.append(Tabique("UD_Bulkhead_Crew_Rest", S, "mamparo", s_cr, s_cr, completo=True,
                     puertas=(Puerta(0.0, ANCHO_PUERTA_CABINA, 1.90),)))
    t.append(Tabique("UD_Bulkhead_Aft", S, "mamparo", s1u, s1u, completo=True))

    # Cubierta inferior: compartimentos separados por mamparos de lado a lado
    I = C.INFERIOR
    a0, a1 = lim.inferior_proa
    b0, b1 = lim.inferior_popa
    s_c3 = escalera_inferior_proa(lim)[0] + 0.30
    t += [Tabique("LD_Bulkhead_Forward", I, "mamparo", a0, a0, completo=True),
          Tabique("LD_Bulkhead_Stair_C3", I, "mamparo", s_c3, s_c3, completo=True,
                  puertas=(Puerta(1.30, 0.80, 1.45),)),
          Tabique("LD_Bulkhead_Wingbox", I, "mamparo", a1, a1, completo=True),
          Tabique("LD_Bulkhead_Gear", I, "mamparo", b0, b0, completo=True),
          Tabique("LD_Bulkhead_Bulk", I, "mamparo", zona("Granel: cargador y escalera trasera", I).x0,
                  zona("Granel: cargador y escalera trasera", I).x0, completo=True,
                  puertas=(Puerta(1.30, 0.80, 1.45),)),
          Tabique("LD_Bulkhead_Aft", I, "mamparo", b1, b1, completo=True)]
    return t



def escalera_caracol() -> tuple[float, float, float]:
    """(s_centro, y_centro, radio) de la escalera entre las cubiertas principal y superior."""
    z = zona("Escalera y cocina delantera")
    return 0.5 * (z.x0 + z.x1), 0.95, RADIO_CARACOL


def cajas(lim: Limites = Limites()) -> list[Caja]:
    """Monumentos, huecos de escalera, trampillas y reservas de paso en planta."""
    P, S, I = C.PRINCIPAL, C.SUPERIOR, C.INFERIOR
    out: list[Caja] = []
    sc, yc, r = escalera_caracol()
    zfw = zona("Escalera y cocina delantera")
    out.append(Caja("MD_Spiral_Stair", P, "escalera", sc - r, sc + r, yc - r, yc + r, zfw.nombre))
    out.append(Caja("MD_Galley_Forward", P, "cocina", zfw.x0 + ESPESOR_TABIQUE / 2 + HUELGO, zfw.x1 - HUELGO, -R_SALAS + HUELGO, -0.30,
                    zfw.nombre))
    zc = zona("Cocina central y aseos")
    out.append(Caja("MD_Galley_Central", P, "cocina", zc.x0 + 0.02, zc.x1 - 0.02, -0.95, 0.95, zc.nombre))
    for lado, tag in ((1, "L"), (-1, "R")):
        y0, y1 = sorted((lado * 1.05, lado * (R_SALAS - HUELGO)))
        out.append(Caja(f"MD_Lavatory_Central_{tag}", P, "aseo", zc.x0 + 0.02, zc.x1 - 0.02, y0, y1, zc.nombre))
    zs = zona("Suite presidencial")
    out.append(Caja("MD_Lavatory_Suite", P, "aseo", zs.x1 - 1.55, zs.x1 - ESPESOR_TABIQUE / 2 - HUELGO,
                    0.55, 9.0, zs.nombre))
    out.append(Caja("MD_Wardrobe_Suite", P, "armario", zs.x1 - 1.05, zs.x1 - ESPESOR_TABIQUE / 2 - HUELGO,
                    -9.0, -0.55, zs.nombre, alto=2.0))
    za = zona("Cocina trasera y almacén")
    s_fin = lim.principal[1] - ESPESOR_TABIQUE - HUELGO
    out.append(Caja("MD_Galley_Aft", P, "cocina", s_fin - 1.0, s_fin, -1.40, 1.40, za.nombre))
    for lado, tag in ((1, "L"), (-1, "R")):
        y0, y1 = sorted((lado * 0.55, lado * 9.0))
        out.append(Caja(f"MD_Storage_Aft_{tag}", P, "armario", za.x0 + 0.05, za.x0 + 1.15, y0, y1, za.nombre,
                        alto=1.90))

    # Trampillas del suelo principal sobre las escaleras de la cubierta inferior
    for (nombre, s0, s1), pu in zip(trampillas(), ("Puerta 1", "Puerta 4")):
        out.append(Caja(nombre, P, "trampilla", s0, s1, -0.45, 0.45, pu))

    # Cubierta superior: hueco de la escalera
    out.append(Caja("UD_Stair_Well", S, "escalera", sc - r - 0.02, sc + r + 0.02, yc - r - 0.02, yc + r + 0.02,
                    "Escalera"))
    # Cubierta inferior: escaleras recogidas
    sa, sb = escalera_inferior_proa(lim)
    out.append(Caja("LD_Stair_Forward", I, "escalera", sb, sa, -ANCHO_ESCALERA_INF / 2, ANCHO_ESCALERA_INF / 2,
                    "Escalera integrada delantera"))
    sa, sb = escalera_inferior_popa()
    out.append(Caja("LD_Stair_Aft", I, "escalera", sb, sa, -ANCHO_ESCALERA_INF / 2, ANCHO_ESCALERA_INF / 2,
                    "Granel: cargador y escalera trasera"))
    return out


def reservas_de_paso(lim: Limites = Limites()) -> list[Caja]:
    """Áreas que el mobiliario debe dejar libres frente a las puertas (correderas) y accesos."""
    out: list[Caja] = []
    P = C.PRINCIPAL
    for t in tabiques(lim):
        if t.cubierta is not P:
            continue
        for pu in t.puertas:
            if t.tipo == "fachada":
                lado = 1 if t.y0 > 0 else -1
                ya, yb = sorted((lado * Y_INT_SALAS, lado * (Y_INT_SALAS - 0.90)))
                out.append(Caja(f"{t.nombre}_Swing", P, "paso", pu.centro - 0.55, pu.centro + 0.55, ya, yb, ""))
            else:
                out.append(Caja(f"{t.nombre}_Swing", P, "paso", t.s0 - 0.60, t.s0 + 0.60,
                                pu.centro - 0.55, pu.centro + 0.55, ""))
    return out


# ---------------------------------------------------------------------------
# Geometría auxiliar
# ---------------------------------------------------------------------------
def rect_redondeado(a: float, b: float, r: float, n: int = 6) -> np.ndarray:
    """Contorno (u, v) de un rectángulo a x b centrado con esquinas de radio r (sentido antihorario)."""
    r = min(r, a / 2, b / 2)
    centros = ((a / 2 - r, b / 2 - r), (-a / 2 + r, b / 2 - r), (-a / 2 + r, -b / 2 + r), (a / 2 - r, -b / 2 + r))
    pts = []
    for k, (cu, cv) in enumerate(centros):
        for t in np.linspace(0.0, math.pi / 2, n):
            ang = k * math.pi / 2 + t
            pts.append((cu + r * math.cos(ang), cv + r * math.sin(ang)))
    return np.array(pts)


@dataclass(frozen=True)
class Peldano:
    theta0: float     # rad
    theta1: float
    z_top: float      # cota de la huella sobre el suelo de partida


def peldanos_caracol(desnivel: float, n_contrahuellas: int, theta_ini: float,
                     barrido: float = 2 * math.pi, solape: float = math.radians(3.0)) -> list[Peldano]:
    """Huellas de una escalera de caracol de n contrahuellas; la última es el piso de llegada."""
    h = desnivel / n_contrahuellas
    paso = barrido / n_contrahuellas
    return [Peldano(theta_ini + i * paso, theta_ini + (i + 1) * paso + solape, (i + 1) * h)
            for i in range(n_contrahuellas - 1)]


def encajar(lo: np.ndarray, hi: np.ndarray, libre_lo: np.ndarray, libre_hi: np.ndarray,
            obstaculos: np.ndarray, paso: float = 0.05, max_desp: tuple[float, float] = (1.2, 0.8)
            ) -> np.ndarray | None:
    """Desplazamiento mínimo (dx, dy) que deja la caja [lo, hi] dentro del recinto libre y fuera
    de los obstáculos (array (n, 4): x0, x1, y0, y1). Devuelve None si no hay encaje."""
    lo, hi = np.asarray(lo, float)[:2], np.asarray(hi, float)[:2]
    if np.any(hi - lo > np.asarray(libre_hi) - np.asarray(libre_lo) + 1e-9):
        return None
    nx, ny = int(round(max_desp[0] / paso)), int(round(max_desp[1] / paso))
    dx, dy = np.meshgrid(np.arange(-nx, nx + 1) * paso, np.arange(-ny, ny + 1) * paso, indexing="ij")
    d = np.column_stack([dx.ravel(), dy.ravel()])
    # El encaje en el recinto se resuelve de forma exacta y se suma a la rejilla
    base = np.clip(0.0, libre_lo - lo, libre_hi - hi)
    d = d + base
    ok = np.all(lo + d >= libre_lo - 1e-9, axis=1) & np.all(hi + d <= libre_hi + 1e-9, axis=1)
    if len(obstaculos):
        ob = np.asarray(obstaculos, float)
        x0 = lo[0] + d[:, 0:1]
        x1 = hi[0] + d[:, 0:1]
        y0 = lo[1] + d[:, 1:2]
        y1 = hi[1] + d[:, 1:2]
        choca = (x0 < ob[:, 1]) & (x1 > ob[:, 0]) & (y0 < ob[:, 3]) & (y1 > ob[:, 2])
        ok &= ~choca.any(axis=1)
    if not ok.any():
        return None
    cand = d[ok]
    return cand[np.argmin(np.hypot(cand[:, 0], cand[:, 1]))]


def solape_planta(a: Caja | tuple, b: Caja | tuple, margen: float = 0.0) -> bool:
    """Solape estricto en planta de dos cajas (s0, s1, y0, y1)."""
    ta = (a.s0, a.s1, a.y0, a.y1) if isinstance(a, Caja) else a
    tb = (b.s0, b.s1, b.y0, b.y1) if isinstance(b, Caja) else b
    return (ta[0] < tb[1] - margen and tb[0] < ta[1] - margen
            and ta[2] < tb[3] - margen and tb[2] < ta[3] - margen)


def huella_tabique(t: Tabique, semiancho: float = CARA_LATERAL) -> tuple[float, float, float, float]:
    """Huella en planta (s0, s1, y0, y1) de un tabique."""
    e = ESPESOR_TABIQUE / 2
    if t.tipo == "mamparo":
        y0, y1 = (-semiancho, semiancho) if t.completo else (t.y0, t.y1)
        return t.s0 - e, t.s0 + e, y0, y1
    return t.s0 + e, t.s1 - e, t.y0 - e, t.y0 + e
