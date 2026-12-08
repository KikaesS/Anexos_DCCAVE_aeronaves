"""Polares del 747-8I con asb.AeroBuildup: barrido en ángulo de ataque, trimado
con el estabilizador, ajuste parabólico y métricas de eficiencia.

La resistencia se descompone en inducida (modelo de AeroBuildup: envergadura
efectiva y factor de Oswald de Nita y Scholz) y de perfil por componente
(NeuralFoil en el ala y las colas, Jorgensen y fricción turbulenta en los
cuerpos, con estimación de onda transónica).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import aerosandbox as asb
import aerosandbox.numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq

from . import geometria_747 as geo

COMPONENTES: tuple[str, ...] = ("Ala", "Estabilizador", "Deriva", "Fuselaje", "Gondolas")


@dataclass
class Polar:
    """Polar discreta con su desglose de resistencia (coeficientes sobre s_ref)."""

    mach: float
    altitud: float
    s_ref: float
    alpha: np.ndarray
    CL: np.ndarray
    CD: np.ndarray
    CDi: np.ndarray
    CDp: dict[str, np.ndarray]
    Cm: np.ndarray
    incidencia_ht: np.ndarray
    reynolds_mac: float
    modo_cola: str = "carga_nula"

    @property
    def L_D(self) -> np.ndarray:
        return self.CL / self.CD


@dataclass
class AjusteParabolico:
    """CD = CD0 + K (CL - CL_min)²; con CL_min = 0 en el ajuste simétrico."""

    CD0: float          # valor en CL = 0
    K: float
    CL_min: float
    CD_min: float
    rms: float
    error_rel_max: float
    rango_CL: tuple[float, float]
    modo: str
    oswald: float = field(default=float("nan"))

    def evaluar(self, CL: np.ndarray) -> np.ndarray:
        return self.CD_min + self.K * (np.asarray(CL) - self.CL_min) ** 2


@dataclass
class Metricas:
    LD_max: float
    CL_LD_max: float
    alpha_LD_max: float
    LD_alcance: float          # 0.866 (L/D)max, rama de CL bajo
    CL_alcance: float


# ---------------------------------------------------------------------------
# Condiciones de vuelo
# ---------------------------------------------------------------------------

def punto_operacion(mach: float, altitud: float, alpha: np.ndarray | float) -> asb.OperatingPoint:
    atm = asb.Atmosphere(altitude=altitud)
    return asb.OperatingPoint(atmosphere=atm, velocity=mach * atm.speed_of_sound(), alpha=alpha)


def _fraccion_cubierta(cfg: geo.Configuracion747) -> dict[str, float]:
    """Fracción de la superficie en planta cubierta por el fuselaje (HIPÓTESIS H2)."""
    a = cfg.ala
    f_ala = 1 - geo.superficie_expuesta(a) / geo.superficie_bruta(a)
    c = cfg.cola
    semi = geo._semianchura_fuselaje(cfg.fuselaje, c.ht_x_ba_raiz + 0.5 * c.ht_cuerda_raiz)
    s_semi = (c.ht_cuerda_raiz + c.ht_cuerda_punta) / 2 * c.ht_semienvergadura
    c_semi = c.ht_cuerda_raiz + (c.ht_cuerda_punta - c.ht_cuerda_raiz) * semi / c.ht_semienvergadura
    f_ht = (c.ht_cuerda_raiz + c_semi) / 2 * semi / s_semi
    return {"Ala": float(f_ala), "Estabilizador": float(f_ht)}


def _evaluar(avion: asb.Airplane, op: asb.OperatingPoint, cfg: geo.Configuracion747,
             corregir_cubierta: bool) -> dict[str, np.ndarray]:
    """Ejecuta AeroBuildup y devuelve coeficientes por componente."""
    ab = asb.AeroBuildup(airplane=avion, op_point=op, xyz_ref=avion.xyz_ref)
    r = ab.run()
    qS = op.dynamic_pressure() * avion.s_ref
    fr = _fraccion_cubierta(cfg) if corregir_cubierta else {}
    cdp: dict[str, np.ndarray] = {k: 0.0 for k in COMPONENTES}
    for comp, ala in zip(r["wing_aero_components"], avion.wings):
        cdp[ala.name] = cdp[ala.name] + comp.D / qS * (1 - fr.get(ala.name, 0.0))
    for comp, fus in zip(r["fuselage_aero_components"], avion.fuselages):
        clave = "Fuselaje" if fus.name == "Fuselaje" else "Gondolas"
        cdp[clave] = cdp[clave] + comp.D / qS
    # Lo descontado en el tramo cubierto se resta del total de AeroBuildup.
    descuento = sum(
        comp.D / qS * fr.get(ala.name, 0.0)
        for comp, ala in zip(r["wing_aero_components"], avion.wings)
    )
    cdi = r["D_induced"] / qS
    return {
        "CL": np.asarray(r["CL"]),
        "CD": np.asarray(r["CD"] - descuento),
        "CDi": np.asarray(cdi),
        "CDp": {k: np.asarray(v) * np.ones_like(np.asarray(r["CL"])) for k, v in cdp.items()},
        "Cm": np.asarray(r["Cm"]),
    }


def _escalar(x: object) -> float:
    return float(np.ravel(np.asarray(x, dtype=float))[0])


def calcular_polar(
    mach: float,
    altitud: float,
    alphas: np.ndarray,
    cfg: geo.Configuracion747 | None = None,
    modo_cola: str = "carga_nula",
    incidencias_prueba: tuple[float, float] = (-6.0, 2.0),
    corregir_cubierta: bool = True,
) -> Polar:
    """Polar del avión completo.

    modo_cola:
        "carga_nula": incidencia del estabilizador igual a -alpha, de modo que su
            perfil simétrico no sustenta (polar sin resistencia de compensación).
        "trimada": Cm = 0 respecto al c.d.g., con la incidencia interpolada
            linealmente entre dos incidencias de prueba. AeroBuildup no modela la
            deflexión de la estela del ala en la cola, por lo que este modo solo
            se usa como sensibilidad.
        "fija": incidencia de DatosCola.
    """
    cfg = cfg or geo.Configuracion747()
    alphas = np.asarray(alphas, dtype=float)
    op = punto_operacion(mach, altitud, alphas)
    if modo_cola == "trimada":
        i1, i2 = incidencias_prueba
        cm1 = _evaluar(geo.construir_avion(cfg, incidencia_ht_deg=i1), op, cfg, corregir_cubierta)["Cm"]
        cm2 = _evaluar(geo.construir_avion(cfg, incidencia_ht_deg=i2), op, cfg, corregir_cubierta)["Cm"]
        inc = i1 - cm1 * (i2 - i1) / (cm2 - cm1)
    elif modo_cola == "carga_nula":
        inc = -alphas
    elif modo_cola == "fija":
        inc = np.full_like(alphas, cfg.cola.ht_incidencia_deg)
    else:
        raise ValueError(f"Modo de cola desconocido: {modo_cola}")

    filas = []
    for a, i in zip(alphas, inc):
        avion = geo.construir_avion(cfg, incidencia_ht_deg=float(i))
        filas.append(_evaluar(avion, punto_operacion(mach, altitud, float(a)), cfg, corregir_cubierta))

    def apilar(clave: str) -> np.ndarray:
        return np.array([_escalar(f[clave]) for f in filas])

    cdp = {k: np.array([_escalar(f["CDp"][k]) for f in filas]) for k in COMPONENTES}
    mac = geo.cuerda_media_aerodinamica(cfg.ala)[0]
    return Polar(
        mach=mach, altitud=altitud, s_ref=geo.superficie_bruta(cfg.ala), alpha=alphas,
        CL=apilar("CL"), CD=apilar("CD"), CDi=apilar("CDi"), CDp=cdp, Cm=apilar("Cm"),
        incidencia_ht=np.asarray(inc, dtype=float),
        reynolds_mac=float(op.reynolds(mac)) if np.ndim(op.reynolds(mac)) == 0 else float(op.reynolds(mac)[0]),
        modo_cola=modo_cola,
    )


# ---------------------------------------------------------------------------
# Ajuste y métricas
# ---------------------------------------------------------------------------

def ajustar_parabola(
    CL: np.ndarray,
    CD: np.ndarray,
    rango_CL: tuple[float, float] = (0.1, 0.6),
    modo: str = "simetrica",
    alargamiento: float | None = None,
) -> AjusteParabolico:
    """Mínimos cuadrados de la polar parabólica en el rango de CL indicado.

    modo = "simetrica": CD = CD0 + K CL².
    modo = "desplazada": CD = CD_min + K (CL - CL_min)².
    """
    CL = np.asarray(CL)
    CD = np.asarray(CD)
    m = (CL >= rango_CL[0]) & (CL <= rango_CL[1])
    x, y = CL[m], CD[m]
    if x.size < 4:
        raise ValueError("Menos de cuatro puntos en el rango de ajuste.")
    if modo == "simetrica":
        A = np.vstack([np.ones_like(x), x**2]).T
        (cd0, k), *_ = np.linalg.lstsq(A, y, rcond=None)
        cl_min, cd_min = 0.0, cd0
    elif modo == "desplazada":
        c2, c1, c0 = np.polyfit(x, y, 2)
        k = c2
        cl_min = -c1 / (2 * c2)
        cd_min = c0 - c2 * cl_min**2
        cd0 = c0
    else:
        raise ValueError(f"Modo de ajuste desconocido: {modo}")
    ajuste = AjusteParabolico(
        CD0=float(cd0), K=float(k), CL_min=float(cl_min), CD_min=float(cd_min),
        rms=0.0, error_rel_max=0.0, rango_CL=rango_CL, modo=modo,
    )
    res = y - ajuste.evaluar(x)
    ajuste.rms = float(np.sqrt(np.mean(res**2)))
    ajuste.error_rel_max = float(np.max(np.abs(res / y)))
    if alargamiento is not None:
        ajuste.oswald = oswald(ajuste.K, alargamiento)
    return ajuste


def oswald(K: float, alargamiento: float) -> float:
    return float(1 / (np.pi * alargamiento * K))


def metricas_polar(polar: Polar, factor_alcance: float = 0.866) -> Metricas:
    """(L/D)max y condición de alcance a partir de la polar discreta.

    Se interpola con splines cúbicos en alpha y se busca, en la rama de CL bajo,
    el punto con L/D = factor_alcance (L/D)max.
    """
    a = polar.alpha
    s_cl = CubicSpline(a, polar.CL)
    s_cd = CubicSpline(a, polar.CD)
    af = np.linspace(a[0], a[-1], 4001)
    ld = s_cl(af) / s_cd(af)
    validos = s_cl(af) > 0.02
    idx = int(np.argmax(np.where(validos, ld, -np.inf)))
    ld_max = float(ld[idx])
    a_opt = float(af[idx])
    objetivo = factor_alcance * ld_max
    f = lambda al: s_cl(al) / s_cd(al) - objetivo  # noqa: E731
    a_bajo = af[validos][0]
    if f(a_bajo) > 0:
        raise ValueError("El barrido no alcanza la rama de CL bajo de la condición de alcance.")
    a_alc = brentq(f, a_bajo, a_opt)
    return Metricas(
        LD_max=ld_max, CL_LD_max=float(s_cl(a_opt)), alpha_LD_max=a_opt,
        LD_alcance=float(objetivo), CL_alcance=float(s_cl(a_alc)),
    )


def metricas_parabolicas(ajuste: AjusteParabolico) -> dict[str, float]:
    """Expresiones cerradas de la polar parabólica simétrica (Raymer, cap. 17)."""
    ld_max = 1 / (2 * np.sqrt(ajuste.CD0 * ajuste.K))
    cl_opt = np.sqrt(ajuste.CD0 / ajuste.K)
    return {
        "LD_max": float(ld_max),
        "CL_LD_max": float(cl_opt),
        "CL_alcance": float(cl_opt / np.sqrt(3)),
        "LD_alcance": float(np.sqrt(3) / 2 * ld_max),
    }


def desglose_en_CL(polar: Polar, CL_objetivo: float) -> dict[str, float]:
    """Desglose de la resistencia interpolado en un CL de la rama monótona."""
    orden = np.argsort(polar.CL)
    cl = polar.CL[orden]
    out = {k: float(np.interp(CL_objetivo, cl, v[orden])) for k, v in polar.CDp.items()}
    out["Inducida"] = float(np.interp(CL_objetivo, cl, polar.CDi[orden]))
    out["Total"] = float(np.interp(CL_objetivo, cl, polar.CD[orden]))
    out["Incidencia_ht_deg"] = float(np.interp(CL_objetivo, cl, polar.incidencia_ht[orden]))
    out["alpha_deg"] = float(np.interp(CL_objetivo, cl, polar.alpha[orden]))
    return out


def pendiente_sustentacion(polar: Polar, rango_alpha: tuple[float, float] = (-2.0, 6.0)) -> tuple[float, float]:
    """CLα (1/rad) y ángulo de sustentación nula (°) por ajuste lineal."""
    m = (polar.alpha >= rango_alpha[0]) & (polar.alpha <= rango_alpha[1])
    p = np.polyfit(polar.alpha[m], polar.CL[m], 1)
    return float(p[0] * 180 / np.pi), float(-p[1] / p[0])


def cambiar_referencia(valor: float, s_origen: float, s_destino: float, tipo: str) -> float:
    """Convierte coeficientes entre superficies de referencia.

    tipo "coef" (CL, CD, CD0): multiplica por s_origen/s_destino; tipo "K": divide.
    """
    f = s_origen / s_destino
    if tipo == "coef":
        return valor * f
    if tipo == "K":
        return valor / f
    raise ValueError(tipo)


def ld_max_raymer(alargamiento: float, swet_sref: float, k_ld: float = 15.5) -> float:
    """(L/D)max = K_LD sqrt(A / (Swet/Sref)), K_LD = 15.5 para reactores civiles
    (Raymer, apartado 3.4)."""
    return float(k_ld * np.sqrt(alargamiento / swet_sref))


# ---------------------------------------------------------------------------
# Contraste con red de vórtices
# ---------------------------------------------------------------------------

def contraste_vlm(cfg: geo.Configuracion747 | None = None, mach: float = 0.25,
                  altitud: float = 0.0, alphas: tuple[float, float] = (0.0, 4.0),
                  resoluciones: tuple[tuple[int, int], ...] = ((12, 8), (16, 8))) -> dict[str, Any]:
    """CLα del ala aislada y del conjunto ala-colas con asb.VortexLatticeMethod.

    Solo se usa la sustentación. La resistencia inducida de campo cercano del VLM de
    AeroSandbox no converge con la malla en esta geometría (con 24 × 6 paneles la
    solución diverge), por lo que no se extrae de él el factor de Oswald.
    """
    cfg = cfg or geo.Configuracion747()
    s = geo.superficie_bruta(cfg.ala)
    mac = geo.cuerda_media_aerodinamica(cfg.ala)[0]
    ala_sola = asb.Airplane(wings=[geo.construir_ala(cfg.ala)], s_ref=s, c_ref=mac,
                            b_ref=cfg.ala.envergadura, xyz_ref=geo.centro_gravedad(cfg))
    conjunto = geo.construir_avion(cfg, incluir_fuselajes=False)

    def cla(avion: asb.Airplane, res: tuple[int, int]) -> float:
        cl = [float(asb.VortexLatticeMethod(
            airplane=avion, op_point=punto_operacion(mach, altitud, a),
            spanwise_resolution=res[0], chordwise_resolution=res[1]).run()["CL"]) for a in alphas]
        return float((cl[1] - cl[0]) / np.radians(alphas[1] - alphas[0]))

    salida: dict[str, Any] = {"mach": mach, "alphas_deg": list(alphas)}
    for res in resoluciones:
        salida[f"CL_alpha_ala_rad_{res[0]}x{res[1]}"] = cla(ala_sola, res)
    salida[f"CL_alpha_ala_colas_rad_{resoluciones[0][0]}x{resoluciones[0][1]}"] = cla(conjunto, resoluciones[0])
    return salida
