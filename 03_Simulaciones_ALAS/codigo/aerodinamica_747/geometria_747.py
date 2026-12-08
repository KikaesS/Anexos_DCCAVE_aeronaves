"""Geometría del Boeing 747-8I para AeroSandbox.

Ejes: x hacia atrás desde el morro, y hacia la punta derecha, z hacia arriba desde
el eje del fuselaje. Unidades SI.

Origen de los datos (claves de referencias.bib):
    boeing_acap_7478_2026: cotas de la figura 2.2.2 (p. 2-5), holguras de la 2.3.2
        (p. 2-7) y Mach de crucero (p. 1-3).
    PLANO: lecturas sobre la figura 2.2.2 del ACAP a 300 ppp (±0.2 m), las mismas
        de la configuración ALAS configs/b747_8i_calibrado.yaml.
    jenkinson1999_datos: contraste de cola y espesor medio del 747-400.
    easa_tcds_genx_2026: envolvente del GEnx-2B (longitud 4.699 m, anchura 3.200 m).
Los valores sin fuente primaria se marcan como HIPÓTESIS y se recogen en
HIPOTESIS al final del módulo.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import aerosandbox as asb
import aerosandbox.numpy as np

from .transonico_747 import PerfilSupercritico


@dataclass(frozen=True)
class SeccionFuselaje:
    """Sección de fuselaje o góndola: estación x, anchura, altura y centro z (m)."""

    x: float
    anchura: float
    altura: float
    z: float = 0.0


@dataclass(frozen=True)
class DatosAla:
    """Planta del ala de doble trapecio medida en el ACAP."""

    envergadura: float = 68.40            # ACAP 2-5
    cuerda_raiz: float = 16.70            # PLANO, plano de simetría
    cuerda_quiebro: float = 8.97          # PLANO
    cuerda_punta: float = 3.03            # PLANO, prolongando los bordes rectos
    y_quiebro: float = 14.08              # PLANO, quiebro del borde de salida
    y_costado: float = 3.25               # ACAP 2-5, semianchura del fuselaje
    x_ba_raiz: float = 21.43              # PLANO
    # El PLANO da 42.7° por dentro y 41.2° por fuera. Como en el modelo ALAS y en
    # la tabla del capítulo 8, se adopta la recta que une la raíz (21.43 m) con la
    # punta acotada en el ACAP (51.94 m): atan(30.51 / 34.20) = 41.73°.
    flecha_ba_interior_deg: float = 41.73
    flecha_ba_exterior_deg: float = 41.73
    # HIPÓTESIS H3: plano de cuerdas en la raíz 2.0 m bajo el eje (ala baja).
    z_raiz: float = -2.0
    # Punta: holgura M de 6.51-6.80 m (ACAP 2-7) menos 5.2 m de altura del eje
    # sobre el suelo (HIPÓTESIS H4).
    z_punta: float = 1.45
    # HIPÓTESIS H5: torsión geométrica respecto al eje del fuselaje.
    torsion_raiz_deg: float = 4.0
    torsion_quiebro_deg: float = 1.5
    torsion_punta_deg: float = -2.0
    # Calado común que se suma a la torsión. Se ajusta para que el avión dé
    # CL = 0.27 con alpha = 0 a M = 0.80 y 20 000 ft, como el 747-100 de
    # Heffley y Jewell (NASA CR-2144, tabla IX-3, condición 7). Compensa la mayor
    # curvatura de los SC(2)-07 frente a los perfiles BAC del avión real.
    calado_deg: float = -6.3
    # HIPÓTESIS H6: perfiles NASA SC(2) con espesor decreciente (12 %, 10 %, 8 %).
    perfil_raiz: str = "sc20712"
    perfil_quiebro: str = "sc20710"
    perfil_punta_a: str = "sc20610"
    perfil_punta_b: str = "sc20606"
    mezcla_punta: float = 0.5             # 50 % de cada uno: t/c ≈ 8 %
    # "korn": onda de Korn y Lock (transonico_747); "neuralfoil": modelo nativo.
    modelo_onda: str = "korn"

    @property
    def semienvergadura(self) -> float:
        return self.envergadura / 2

    def x_ba(self, y: float) -> float:
        """Borde de ataque con dos flechas y quiebro en y_quiebro."""
        t_in = np.tand(self.flecha_ba_interior_deg)
        t_out = np.tand(self.flecha_ba_exterior_deg)
        if y <= self.y_quiebro:
            return self.x_ba_raiz + y * t_in
        return self.x_ba_raiz + self.y_quiebro * t_in + (y - self.y_quiebro) * t_out

    def cuerda(self, y: float) -> float:
        """Cuerda lineal por tramos entre raíz, quiebro y punta."""
        if y <= self.y_quiebro:
            f = y / self.y_quiebro
            return self.cuerda_raiz + f * (self.cuerda_quiebro - self.cuerda_raiz)
        f = (y - self.y_quiebro) / (self.semienvergadura - self.y_quiebro)
        return self.cuerda_quiebro + f * (self.cuerda_punta - self.cuerda_quiebro)

    def z(self, y: float) -> float:
        """Diedro constante entre raíz y punta."""
        return self.z_raiz + (self.z_punta - self.z_raiz) * y / self.semienvergadura

    def torsion(self, y: float) -> float:
        if y <= self.y_quiebro:
            f = y / self.y_quiebro
            t = self.torsion_raiz_deg + f * (self.torsion_quiebro_deg - self.torsion_raiz_deg)
        else:
            f = (y - self.y_quiebro) / (self.semienvergadura - self.y_quiebro)
            t = self.torsion_quiebro_deg + f * (self.torsion_punta_deg - self.torsion_quiebro_deg)
        return t + self.calado_deg


@dataclass(frozen=True)
class DatosCola:
    """Estabilizador y deriva leídos en el PLANO (ACAP 2-5)."""

    # Estabilizador: borde de ataque en el plano de simetría a 62.55 m.
    ht_x_ba_raiz: float = 62.55
    ht_z_raiz: float = 2.7                # HIPÓTESIS H7
    ht_cuerda_raiz: float = 10.10
    ht_cuerda_punta: float = 2.65
    ht_dx_punta: float = 10.34
    ht_semienvergadura: float = 10.995    # envergadura 21.99 m, ACAP 2-5
    ht_dz_punta: float = 0.8              # HIPÓTESIS H7
    ht_incidencia_deg: float = -2.0       # valor inicial; se recalcula al trimar
    # Deriva
    vt_x_ba_raiz: float = 61.0
    vt_z_raiz: float = 4.15
    vt_cuerda_raiz: float = 11.55
    vt_cuerda_punta: float = 4.10
    vt_dx_punta: float = 11.0
    vt_altura: float = 9.22
    perfil: str = "naca0010"              # HIPÓTESIS H8


@dataclass(frozen=True)
class DatosGondola:
    """Góndolas del GEnx-2B67."""

    y: tuple[float, float] = (11.93, 21.18)        # ACAP 2-5
    x_toma: tuple[float, float] = (27.25, 35.86)   # ACAP 2-5
    # Centro de la góndola: holguras P (0.73-0.96 m, interior) y N (1.90-2.07 m,
    # exterior) del ACAP 2-7 más el radio, menos 5.2 m del eje (HIPÓTESIS H4).
    z: tuple[float, float] = (-2.65, -1.51)
    longitud: float = 6.0                          # PLANO (±0.3 m)
    diametro_max: float = 3.4                      # PLANO; TCDS: 3.20 m sin góndola
    # HIPÓTESIS H9: perfil adimensional (x/L, r/r_max) de góndola de flujo pasante.
    perfil: tuple[tuple[float, float], ...] = (
        (0.00, 0.86), (0.08, 0.96), (0.25, 1.00), (0.52, 0.97),
        (0.70, 0.78), (0.86, 0.52), (1.00, 0.22),
    )


# HIPÓTESIS H10: secciones del fuselaje a partir de la vista lateral del PLANO:
# 6.50 m de anchura (ACAP 2-5), 6.8 m de quilla a techo y 7.85 m sobre la
# joroba de la cubierta superior hasta x ≈ 27 m, quilla ascendente desde x = 50 m
# y cono de cola con la punta 3.0 m sobre el eje.
SECCIONES_FUSELAJE: tuple[SeccionFuselaje, ...] = (
    SeccionFuselaje(0.00, 0.10, 0.10, -0.90),
    SeccionFuselaje(0.60, 2.10, 2.50, -0.75),
    SeccionFuselaje(1.80, 3.60, 4.30, -0.45),
    SeccionFuselaje(3.50, 4.80, 5.90, -0.10),
    SeccionFuselaje(6.00, 5.80, 7.10, 0.20),
    SeccionFuselaje(9.00, 6.35, 7.70, 0.45),
    SeccionFuselaje(12.0, 6.50, 7.85, 0.525),
    SeccionFuselaje(26.0, 6.50, 7.85, 0.525),
    SeccionFuselaje(31.0, 6.50, 6.80, 0.0),
    SeccionFuselaje(50.0, 6.50, 6.80, 0.0),
    SeccionFuselaje(57.0, 6.20, 6.00, 0.40),
    SeccionFuselaje(63.0, 4.90, 4.50, 1.20),
    SeccionFuselaje(69.0, 2.90, 2.70, 2.10),
    SeccionFuselaje(74.22, 0.60, 0.60, 3.00),
)

# Longitud de la nariz hasta la sección constante (12.0 m) entre su diámetro
# equivalente sqrt(6.50 · 7.85): relación de finura para el Mach crítico.
FINURA_NARIZ: float = 12.0 / float(np.sqrt(6.50 * 7.85))


@dataclass(frozen=True)
class Configuracion747:
    """Agrupa todos los datos del modelo."""

    ala: DatosAla = field(default_factory=DatosAla)
    cola: DatosCola = field(default_factory=DatosCola)
    gondola: DatosGondola = field(default_factory=DatosGondola)
    fuselaje: tuple[SeccionFuselaje, ...] = SECCIONES_FUSELAJE
    # Superficie de referencia publicada por Boeing (5960 ft²); véase
    # superficie_trapecio_boeing() para su reconstrucción geométrica.
    s_ref_boeing: float = 554.0
    # HIPÓTESIS H11: centro de gravedad de crucero al 25 % de la MAC.
    fraccion_cg_mac: float = 0.25


# ---------------------------------------------------------------------------
# Magnitudes de planta
# ---------------------------------------------------------------------------

def estaciones_ala(ala: DatosAla) -> list[float]:
    """Estaciones y de las secciones del ala (raíz, costado, quiebro, punta)."""
    y_ext = ala.y_quiebro + 0.5 * (ala.semienvergadura - ala.y_quiebro)
    return [0.0, ala.y_costado, ala.y_quiebro, y_ext, ala.semienvergadura]


def superficie_bruta(ala: DatosAla) -> float:
    """Superficie de doble trapecio prolongada hasta el plano de simetría (m²)."""
    s_in = (ala.cuerda_raiz + ala.cuerda_quiebro) / 2 * ala.y_quiebro
    s_out = (ala.cuerda_quiebro + ala.cuerda_punta) / 2 * (ala.semienvergadura - ala.y_quiebro)
    return 2 * (s_in + s_out)


def superficie_expuesta(ala: DatosAla) -> float:
    """Superficie en planta fuera del fuselaje (m²)."""
    s_cubierta = (ala.cuerda_raiz + ala.cuerda(ala.y_costado)) / 2 * ala.y_costado
    return superficie_bruta(ala) - 2 * s_cubierta


def superficie_trapecio_boeing(ala: DatosAla) -> float:
    """Trapecio básico: bordes rectos exteriores prolongados hasta el plano de simetría.

    Es la definición de superficie de referencia que Boeing aplica al 747
    (Scholz, notas de diseño de ala, fig. 7.4).
    """
    t_out = np.tand(ala.flecha_ba_exterior_deg)
    x_ba_q = ala.x_ba(ala.y_quiebro)
    x_bs_q = x_ba_q + ala.cuerda_quiebro
    x_ba_p = ala.x_ba(ala.semienvergadura)
    x_bs_p = x_ba_p + ala.cuerda_punta
    pendiente_bs = (x_bs_p - x_bs_q) / (ala.semienvergadura - ala.y_quiebro)
    x_ba_0 = x_ba_q - ala.y_quiebro * t_out
    x_bs_0 = x_bs_q - ala.y_quiebro * pendiente_bs
    c0 = x_bs_0 - x_ba_0
    return float((c0 + ala.cuerda_punta) * ala.semienvergadura)


def cuerda_media_aerodinamica(ala: DatosAla) -> tuple[float, float, float]:
    """MAC de los dos tramos ponderada por superficie: (MAC, y_MAC, x_BA_MAC)."""
    tramos = [
        (0.0, ala.y_quiebro, ala.cuerda_raiz, ala.cuerda_quiebro),
        (ala.y_quiebro, ala.semienvergadura, ala.cuerda_quiebro, ala.cuerda_punta),
    ]
    s_tot = mac_s = y_s = x_s = 0.0
    for y0, y1, c0, c1 in tramos:
        lam = c1 / c0
        s = (c0 + c1) / 2 * (y1 - y0)
        mac = 2 / 3 * c0 * (1 + lam + lam**2) / (1 + lam)
        y_mac = y0 + (y1 - y0) / 3 * (1 + 2 * lam) / (1 + lam)
        s_tot += s
        mac_s += mac * s
        y_s += y_mac * s
        x_s += ala.x_ba(y_mac) * s
    return mac_s / s_tot, y_s / s_tot, x_s / s_tot


def flecha_cuarto_cuerda(ala: DatosAla) -> tuple[float, float]:
    """Flecha en el 25 % de la cuerda de los tramos interior y exterior (°)."""
    def flecha(y0: float, y1: float) -> float:
        x0 = ala.x_ba(y0) + 0.25 * ala.cuerda(y0)
        x1 = ala.x_ba(y1) + 0.25 * ala.cuerda(y1)
        return float(np.degrees(np.arctan((x1 - x0) / (y1 - y0))))
    return flecha(0.0, ala.y_quiebro), flecha(ala.y_quiebro, ala.semienvergadura)


# ---------------------------------------------------------------------------
# Construcción del asb.Airplane
# ---------------------------------------------------------------------------

def _perfil_ala(ala: DatosAla, y: float) -> asb.Airfoil:
    """Perfil de cada estación; la punta mezcla dos SC(2) para t/c ≈ 8 %."""
    if y < ala.y_quiebro - 1e-6:
        return asb.Airfoil(ala.perfil_raiz)
    if y < ala.semienvergadura - 1e-6:
        return asb.Airfoil(ala.perfil_quiebro)
    a = asb.Airfoil(ala.perfil_punta_a)
    b = asb.Airfoil(ala.perfil_punta_b)
    return a.blend_with_another_airfoil(b, blend_fraction=ala.mezcla_punta)


def _perfil_intermedio(ala: DatosAla) -> asb.Airfoil:
    """Estación exterior intermedia: mezcla del perfil del quiebro y el de punta."""
    quiebro = asb.Airfoil(ala.perfil_quiebro)
    punta = _perfil_ala(ala, ala.semienvergadura)
    return quiebro.blend_with_another_airfoil(punta, blend_fraction=0.5)


def construir_ala(ala: DatosAla) -> asb.Wing:
    """Ala desde el plano de simetría, para que la sustentación incluya el arrastre
    de sustentación del fuselaje y la envergadura efectiva sea la geométrica."""
    xsecs = []
    ys = estaciones_ala(ala)
    fl_in, fl_out = flecha_cuarto_cuerda(ala)
    flechas = [fl_in, fl_in, 0.5 * (fl_in + fl_out), fl_out, fl_out]
    for i, y in enumerate(ys):
        perfil = _perfil_intermedio(ala) if i == 3 else _perfil_ala(ala, y)
        if ala.modelo_onda == "korn":
            perfil = PerfilSupercritico(perfil, flecha_deg=flechas[i])
        elif ala.modelo_onda != "neuralfoil":
            raise ValueError(f"Modelo de onda desconocido: {ala.modelo_onda}")
        xsecs.append(
            asb.WingXSec(
                xyz_le=[ala.x_ba(y), y, ala.z(y)],
                chord=ala.cuerda(y),
                twist=ala.torsion(y),
                airfoil=perfil,
            )
        )
    return asb.Wing(name="Ala", symmetric=True, xsecs=xsecs)


def construir_estabilizador(cola: DatosCola, incidencia_deg: float | None = None) -> asb.Wing:
    inc = cola.ht_incidencia_deg if incidencia_deg is None else incidencia_deg
    perfil = asb.Airfoil(cola.perfil)
    return asb.Wing(
        name="Estabilizador",
        symmetric=True,
        xsecs=[
            asb.WingXSec(
                xyz_le=[cola.ht_x_ba_raiz, 0.0, cola.ht_z_raiz],
                chord=cola.ht_cuerda_raiz, twist=inc, airfoil=perfil,
            ),
            asb.WingXSec(
                xyz_le=[cola.ht_x_ba_raiz + cola.ht_dx_punta, cola.ht_semienvergadura,
                        cola.ht_z_raiz + cola.ht_dz_punta],
                chord=cola.ht_cuerda_punta, twist=inc, airfoil=perfil,
            ),
        ],
    )


def construir_deriva(cola: DatosCola) -> asb.Wing:
    perfil = asb.Airfoil(cola.perfil)
    return asb.Wing(
        name="Deriva",
        symmetric=False,
        xsecs=[
            asb.WingXSec(xyz_le=[cola.vt_x_ba_raiz, 0.0, cola.vt_z_raiz],
                         chord=cola.vt_cuerda_raiz, airfoil=perfil),
            asb.WingXSec(xyz_le=[cola.vt_x_ba_raiz + cola.vt_dx_punta, 0.0,
                                 cola.vt_z_raiz + cola.vt_altura],
                         chord=cola.vt_cuerda_punta, airfoil=perfil),
        ],
    )


def construir_fuselaje(secciones: tuple[SeccionFuselaje, ...]) -> asb.Fuselage:
    return asb.Fuselage(
        name="Fuselaje",
        xsecs=[
            asb.FuselageXSec(xyz_c=[s.x, 0.0, s.z], width=s.anchura, height=s.altura, shape=2.0)
            for s in secciones
        ],
        analysis_specific_options={
            asb.AeroBuildup: dict(nose_fineness_ratio=FINURA_NARIZ, E_wave_drag=2.5),
        },
    )


def construir_gondolas(g: DatosGondola) -> list[asb.Fuselage]:
    """Cuatro góndolas como cuerpos axilsimétricos.

    Se anula la resistencia de onda de cuerpo (E_wave_drag = 0): el modelo de
    Sears-Haack parte del volumen de un cuerpo cerrado y no representa una góndola
    de flujo pasante con labio diseñado (HIPÓTESIS H9).
    """
    r_max = g.diametro_max / 2
    gondolas = []
    for y, x0, z in zip(g.y, g.x_toma, g.z):
        for signo in (1.0, -1.0):
            gondolas.append(
                asb.Fuselage(
                    name=f"Gondola_y{signo * y:+.2f}",
                    xsecs=[
                        asb.FuselageXSec(xyz_c=[x0 + xi * g.longitud, signo * y, z],
                                         radius=ri * r_max)
                        for xi, ri in g.perfil
                    ],
                    analysis_specific_options={
                        asb.AeroBuildup: dict(nose_fineness_ratio=3.0, E_wave_drag=0.0),
                    },
                )
            )
    return gondolas


def centro_gravedad(cfg: Configuracion747) -> list[float]:
    mac, _, x_mac = cuerda_media_aerodinamica(cfg.ala)
    return [x_mac + cfg.fraccion_cg_mac * mac, 0.0, 0.0]


def construir_avion(
    cfg: Configuracion747 | None = None,
    s_ref: float | None = None,
    incidencia_ht_deg: float | None = None,
    incluir_fuselajes: bool = True,
) -> asb.Airplane:
    """Devuelve el asb.Airplane del 747-8I.

    s_ref: superficie de referencia; por defecto, la bruta de doble trapecio.
    incluir_fuselajes: False para el VLM, que solo admite superficies sustentadoras.
    """
    cfg = cfg or Configuracion747()
    mac, _, _ = cuerda_media_aerodinamica(cfg.ala)
    fuselajes = []
    if incluir_fuselajes:
        fuselajes = [construir_fuselaje(cfg.fuselaje)] + construir_gondolas(cfg.gondola)
    return asb.Airplane(
        name="Boeing 747-8I",
        xyz_ref=centro_gravedad(cfg),
        wings=[
            construir_ala(cfg.ala),
            construir_estabilizador(cfg.cola, incidencia_ht_deg),
            construir_deriva(cfg.cola),
        ],
        fuselages=fuselajes,
        s_ref=superficie_bruta(cfg.ala) if s_ref is None else s_ref,
        c_ref=mac,
        b_ref=cfg.ala.envergadura,
    )


# ---------------------------------------------------------------------------
# Superficies mojadas
# ---------------------------------------------------------------------------

def superficies_mojadas(avion: asb.Airplane, cfg: Configuracion747 | None = None) -> dict[str, float]:
    """Superficie mojada por componente (m²), sin la parte del ala y del
    estabilizador cubierta por el fuselaje."""
    cfg = cfg or Configuracion747()
    sw: dict[str, float] = {}
    for ala in avion.wings:
        secc = ala.area(type="wetted", _sectional=True)
        factor = 2.0 if ala.symmetric else 1.0
        if ala.name == "Ala":
            # Tramo 0 (y = 0 a y_costado) cubierto por el fuselaje.
            sw[ala.name] = factor * float(sum(secc[1:]))
        elif ala.name == "Estabilizador":
            # Se descuenta la franja dentro del cono de cola, de anchura igual a
            # la semianchura local del fuselaje (HIPÓTESIS H10).
            c = cfg.cola
            semi = _semianchura_fuselaje(cfg.fuselaje, c.ht_x_ba_raiz + 0.5 * c.ht_cuerda_raiz)
            s_semi = (c.ht_cuerda_raiz + c.ht_cuerda_punta) / 2 * c.ht_semienvergadura
            c_semi = c.ht_cuerda_raiz + (c.ht_cuerda_punta - c.ht_cuerda_raiz) * semi / c.ht_semienvergadura
            fraccion = (c.ht_cuerda_raiz + c_semi) / 2 * semi / s_semi
            sw[ala.name] = factor * float(sum(secc)) * (1 - fraccion)
        else:
            sw[ala.name] = factor * float(sum(secc))
    sw["Fuselaje"] = float(avion.fuselages[0].area_wetted()) if avion.fuselages else 0.0
    sw["Gondolas"] = float(sum(f.area_wetted() for f in avion.fuselages[1:]))
    sw["Total"] = float(sum(v for k, v in sw.items()))
    return sw


def _semianchura_fuselaje(secciones: tuple[SeccionFuselaje, ...], x: float) -> float:
    xs = [s.x for s in secciones]
    ws = [s.anchura / 2 for s in secciones]
    return float(np.interp(x, xs, ws))


# ---------------------------------------------------------------------------
# Lista de hipótesis (se vuelca en el JSON de resultados)
# ---------------------------------------------------------------------------

HIPOTESIS: dict[str, str] = {
    "H1": "Superficie de referencia bruta de doble trapecio (602.9 m²) para el modelo; "
          "los coeficientes se dan también con los 554 m² de Boeing (trapecio básico).",
    "H2": "Ala desde el plano de simetría: la sustentación del tramo cubierto representa "
          "el arrastre de sustentación del fuselaje; su resistencia de perfil se descuenta "
          "en proporción a la superficie cubierta.",
    "H3": "Plano de cuerdas del ala en la raíz 2.0 m bajo el eje del fuselaje (ala baja).",
    "H4": "Eje del fuselaje a 5.2 m del suelo (cota A del ACAP 2-7 menos la semialtura de la "
          "joroba); fija la cota z de la punta y de las góndolas a partir de las holguras M, N y P.",
    "H5": "Torsión geométrica +4.0° (raíz), +1.5° (quiebro), -2.0° (punta), como en el modelo ALAS "
          "(no hay distribución publicada), más un calado común de -6.3° ajustado para CL = 0.27 con "
          "alpha = 0 a M = 0.80 y 20 000 ft (747-100, NASA CR-2144, tabla IX-3).",
    "H6": "Perfiles NASA SC(2): 0712 en raíz y costado, 0710 en el quiebro y mezcla 0610/0606 "
          "(t/c ≈ 8 %) en la punta; espesor medio de un 10 %, algo superior al 9.4 % del 747-400 "
          "por los perfiles nuevos del 747-8 (ACAP 1-3). Onda de Korn y Lock con κ_A = 0.95.",
    "H7": "Estabilizador con raíz 2.7 m sobre el eje y 0.8 m de subida en la punta.",
    "H8": "Perfil NACA 0010 en estabilizador y deriva.",
    "H9": "Góndola de flujo pasante con perfil adimensional supuesto y sin resistencia de onda de cuerpo; "
          "sin pilones.",
    "H10": "Secciones superelípticas (exponente 2) del fuselaje leídas en la vista lateral; sin carenado "
           "ala-fuselaje.",
    "H11": "Centro de gravedad al 25 % de la MAC para el trimado con el estabilizador.",
    "H12": "Avión rígido, superficie lisa y transición libre según NeuralFoil; sin resistencia de "
           "excrecencias ni de interferencia.",
}
