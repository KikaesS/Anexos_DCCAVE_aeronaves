"""Mapeo geométrico del interior del VC-25A sobre el fuselaje del 747-8I.

Módulo sin dependencia de Blender. Define:

- las escalas de los dos modelos (base 747-8I y assets del interior del VC-25A);
- la transformación de estaciones del documento de distribución a estaciones del
  modelo base, anclada en las puertas reales del fuselaje;
- la tabla de bloques: cada tramo longitudinal de los assets se asigna a una zona
  de la distribución (04_Modelo_CAD/codigo/cabina/distribucion.py) con un factor de
  estiramiento longitudinal propio;
- el emparejamiento de ventanas del fuselaje para encajar los módulos de pared lateral.

Convenios. Estación s: distancia longitudinal desde la proa (m), creciente hacia
popa. Coordenadas de mundo del modelo base: x hacia proa, y hacia el ala izquierda,
z hacia arriba. Coordenadas de los assets: x hacia popa, proa en x = -66.71.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "cabina"))
import distribucion as dist  # noqa: E402

# ---------------------------------------------------------------------------
# Escalas y referencias medidas
# ---------------------------------------------------------------------------
PASO_VENTANA_REAL_M = 0.508      # 20 in, paso de ventanas del 747
PASO_VENTANA_BASE = 0.4864       # medido en la textura del modelo base
PASO_VENTANA_ASSET = 0.55        # medido en el panel "Air Force One window set"

K_BASE = PASO_VENTANA_REAL_M / PASO_VENTANA_BASE      # base -> escala real
S_ASSET = PASO_VENTANA_REAL_M / PASO_VENTANA_ASSET    # assets -> escala real

X_PROA_BASE = 32.492             # punta del radomo del modelo base (sin escalar)
X_COLA_BASE = -37.488            # extremo del cono de cola del modelo base (sin escalar)
L_FUSELAJE_ACAP_M = 74.22        # longitud del fuselaje del ACAP, del morro al cono de cola

# Escala longitudinal: la piel del modelo base, escalada con K_BASE, mide 73.09 m; en x se estira
# hasta la longitud del ACAP (factor 1.0155) para acercar las puertas a sus estaciones. La anchura
# y la altura conservan K_BASE (6.50 m de anchura del ACAP).
K_X = L_FUSELAJE_ACAP_M / (X_PROA_BASE - X_COLA_BASE)
X_PROA_MUNDO = X_PROA_BASE * K_X
PUERTAS_BASE_X = (23.59, 11.04, -0.245, -11.0, -25.05)  # centros de puerta (sin escalar)

# Salida de la cubierta superior, pintada en texture_0.jpg en ambos costados (sin geometría propia).
# Bordes medidos en la piel estirada (s = 14.54/14.57 y 15.75/15.81 m) y guardados en estaciones del
# modelo base escalado en x (s / K_X) para que sigan a la piel si cambia el estirado.
PUERTA_SUP_S_BASE_EXT = (13.709, 14.907)   # bordes exteriores del trazo
PUERTA_SUP_S_BASE_INT = (13.738, 14.850)   # bordes interiores del trazo
PUERTA_SUP_UMBRAL_M = (-0.08, 0.00)        # banda del umbral sobre el suelo superior
PUERTA_SUP_DINTEL_M = (1.95, 2.01)         # banda del dintel sobre el suelo superior

ASSET_X_PROA = -66.71            # punta de la cubierta principal en los assets
ASSET_Y_CENTRO = 25.43           # plano de simetría de los assets
ASSET_Z_SUELO = 5.22             # suelo de la cubierta principal en los assets
ASSET_Z_VENTANA = 1.005          # centro de ventana sobre el suelo (assets)


def estaciones_puertas_base() -> np.ndarray:
    """Estaciones reales de las puertas del modelo base (m desde la proa)."""
    return (X_PROA_BASE - np.asarray(PUERTAS_BASE_X)) * K_X


def puerta_superior() -> dict:
    """Cotas de la salida de la cubierta superior (s en m desde la punta del morro; z sobre el suelo superior)."""
    e0, e1 = (round(s * K_X, 3) for s in PUERTA_SUP_S_BASE_EXT)
    i0, i1 = (round(s * K_X, 3) for s in PUERTA_SUP_S_BASE_INT)
    return {"lados": ["babor", "estribor"], "s_borde_delantero": e0, "s_borde_trasero": e1,
            "s_borde_delantero_interior": i0, "s_borde_trasero_interior": i1,
            "s_centro": round(0.5 * (e0 + e1), 3), "anchura": round(e1 - e0, 3),
            "anchura_interior": round(i1 - i0, 3),
            "umbral_sobre_suelo_superior": list(PUERTA_SUP_UMBRAL_M),
            "dintel_sobre_suelo_superior": list(PUERTA_SUP_DINTEL_M),
            "fuente": "texture_0.jpg proyectada sobre la piel; sin geometría propia"}


def doc_a_base(s_doc: float | np.ndarray) -> np.ndarray:
    """Estación del documento -> estación del modelo base, lineal a tramos por puertas."""
    sd = np.array((0.0, *dist.PUERTAS_PRINCIPAL_M))
    sb = np.array((0.0, *estaciones_puertas_base()))
    s = np.asarray(s_doc, dtype=float)
    out = np.interp(s, sd, sb)
    pend = (sb[-1] - sb[-2]) / (sd[-1] - sd[-2])
    return np.where(s > sd[-1], sb[-1] + (s - sd[-1]) * pend, out)


def base_a_doc(s_base: float | np.ndarray) -> np.ndarray:
    """Inversa de doc_a_base."""
    sd = np.array((0.0, *dist.PUERTAS_PRINCIPAL_M))
    sb = np.array((0.0, *estaciones_puertas_base()))
    s = np.asarray(s_base, dtype=float)
    out = np.interp(s, sb, sd)
    pend = (sd[-1] - sd[-2]) / (sb[-1] - sb[-2])
    return np.where(s > sb[-1], sd[-1] + (s - sb[-1]) * pend, out)


def x_mundo(s_base: float | np.ndarray) -> np.ndarray:
    """Estación del modelo base (real) -> coordenada x de mundo (base escalada)."""
    return X_PROA_MUNDO - np.asarray(s_base, dtype=float)


# ---------------------------------------------------------------------------
# Bloques de assets -> zonas del documento
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Bloque:
    """Tramo [a0, a1] de los assets (x de assets) que ocupa [t0, t1] (estación base)."""

    nombre: str           # zona del VC-25A de origen
    a0: float
    a1: float
    t0: float
    t1: float

    @property
    def k(self) -> float:
        """Estiramiento longitudinal respecto de la escala nominal S_ASSET."""
        return (self.t1 - self.t0) / ((self.a1 - self.a0) * S_ASSET)

    def estacion(self, x_asset: float | np.ndarray) -> np.ndarray:
        """x de assets -> estación base."""
        f = (np.asarray(x_asset, dtype=float) - self.a0) / (self.a1 - self.a0)
        return self.t0 + f * (self.t1 - self.t0)

    def contiene(self, x_asset: float) -> bool:
        return self.a0 <= x_asset < self.a1


def _zona(nombre: str) -> dist.Zona:
    return next(z for z in dist.ZONAS if z.nombre == nombre and z.cubierta == dist.Cubierta.PRINCIPAL)


def bloques() -> list[Bloque]:
    """Asignación de tramos del VC-25A a la distribución propuesta (orden de proa a popa)."""
    g = lambda s: float(doc_a_base(s))  # noqa: E731
    suite_fin = (-58.2 - ASSET_X_PROA) * S_ASSET      # la suite conserva su escala
    t_desp = g(_zona("Despacho presidencial").x1)
    t_conf = g(_zona("Sala de conferencias").x1)
    t_esc = g(_zona("Estado mayor").x0)
    t_em_a = t_esc + (-42.2 + 45.6) * S_ASSET          # salón sénior sin estirar
    t_em = g(_zona("Estado mayor").x1)
    t_med = g(_zona("Suite médica").x1)
    t_seg = g(_zona("Seguridad").x1)
    t_pre = g(_zona("Prensa y acompañantes").x1)
    t_fin = g(_zona("Cocina trasera y almacén").x1)
    return [
        Bloque("Suite", -66.71, -58.2, 0.0, suite_fin),
        Bloque("Despacho", -58.2, -53.4, suite_fin, t_desp),
        Bloque("Conferencias", -42.2, -36.1, t_desp, t_conf),
        Bloque("Escalera y cocina", -49.5, -45.6, t_conf, t_esc),
        Bloque("Salón sénior", -45.6, -42.2, t_esc, t_em_a),
        Bloque("Personal", -36.1, -27.9, t_em_a, t_em),
        Bloque("Médica", -53.4, -49.5, t_em, t_med),
        Bloque("Invitados y seguridad", -27.9, -21.4, t_med, t_seg),
        Bloque("Prensa", -21.4, -13.3, t_seg, t_pre),
        Bloque("Cola", -13.3, -7.57, t_pre, t_fin),
    ]


def bloque_de(x_asset: float, tabla: list[Bloque] | None = None) -> Bloque | None:
    for b in tabla or bloques():
        if b.contiene(x_asset):
            return b
    return None


def zona_doc(s_base: float, cubierta: dist.Cubierta) -> dist.Zona | None:
    """Zona del documento que contiene la estación base dada."""
    s = float(base_a_doc(s_base))
    for z in dist.zonas_de(cubierta):
        if z.x0 <= s < z.x1:
            return z
    return None


def cortes_asset(tabla: list[Bloque] | None = None) -> list[float]:
    """Planos x de assets donde cortar la envolvente: límites de bloque y de zona."""
    tabla = tabla or bloques()
    cortes = set()
    for b in tabla:
        cortes.update((b.a0, b.a1))
        for z in dist.zonas_de(dist.Cubierta.PRINCIPAL):
            for sd in (z.x0, z.x1):
                t = float(doc_a_base(sd))
                if b.t0 < t < b.t1:
                    cortes.add(b.a0 + (t - b.t0) / (b.t1 - b.t0) * (b.a1 - b.a0))
    limites = {x for b in tabla for x in (b.a0, b.a1)}
    unicos: list[float] = []
    for c in sorted(cortes):
        if unicos and c - unicos[-1] <= 1e-3:
            if c in limites:          # prevalece el límite exacto del bloque
                unicos[-1] = c
            continue
        unicos.append(c)
    return unicos


# ---------------------------------------------------------------------------
# Doble pasillo lateral (RF-09)
# ---------------------------------------------------------------------------
Y_PASILLO_ASSET = 23.35          # fachada de babor de las salas del VC-25A (assets)
W_LAT_MUNDO = (ASSET_Y_CENTRO - 22.09) * S_ASSET   # cara exterior del panel lateral


def y_pasillo_mundo() -> float:
    """Fachada de babor de las salas del VC-25A en coordenadas de mundo (y > 0)."""
    return -(Y_PASILLO_ASSET - ASSET_Y_CENTRO) * S_ASSET


def mapa_doble_pasillo(y: float | np.ndarray, r: float, w_lat: float = W_LAT_MUNDO) -> np.ndarray:
    """Recoloca transversalmente la cabina del VC-25A (un pasillo a babor) en dos pasillos.

    Las salas, que ocupan [-w_lat, y_ai], pasan a [-r, r]; el pasillo de babor,
    [y_ai, w_lat], pasa a [r, w_lat]. La función es continua y monótona.
    """
    y_ai = y_pasillo_mundo()
    y = np.asarray(y, dtype=float)
    babor = r + (y - y_ai) / (w_lat - y_ai) * (w_lat - r)
    salas = r + (y - y_ai) * (2.0 * r) / (y_ai + w_lat)
    return np.where(y >= y_ai, babor, salas)


def peso_doble_pasillo(s_base: float | np.ndarray) -> np.ndarray:
    """1 entre las puertas 1 y 5; rampa lineal a lo largo de las dos zonas libres de puerta."""
    p = dist.PUERTAS_PRINCIPAL_M
    h = dist.ZONA_LIBRE_PUERTA_M / 2
    a0, a1 = doc_a_base(p[0] - h), doc_a_base(p[0] + h)
    b0, b1 = doc_a_base(p[-1] - h), doc_a_base(p[-1] + h)
    s = np.asarray(s_base, dtype=float)
    return np.clip(np.minimum((s - a0) / (a1 - a0), (b1 - s) / (b1 - b0)), 0.0, 1.0)


def semiancho_salas(cara_interior_lateral: float) -> float:
    """Fachada exterior de las salas para dejar el pasillo libre del documento."""
    return cara_interior_lateral - dist.ANCHO_PASILLO_M


# ---------------------------------------------------------------------------
# Ventanas
# ---------------------------------------------------------------------------
def pares_ventanas(x_ventanas: np.ndarray, paso: float, tol: float = 0.15) -> np.ndarray:
    """Centros de pares de ventanas consecutivas (sin cruzar huecos de puerta).

    Los tramos se recorren desde proa; si un tramo tiene un número impar de
    ventanas, la última queda sin módulo.
    """
    x = np.sort(np.asarray(x_ventanas, dtype=float))[::-1]
    tramos, actual = [], [x[0]]
    for xi in x[1:]:
        if abs((actual[-1] - xi) - paso) <= tol:
            actual.append(xi)
        else:
            tramos.append(actual)
            actual = [xi]
    tramos.append(actual)
    centros = [0.5 * (t[i] + t[i + 1]) for t in tramos for i in range(0, len(t) - 1, 2)]
    return np.array(centros)


def ventanas_sueltas(x_ventanas: np.ndarray, paso: float, tol: float = 0.15) -> np.ndarray:
    """Ventanas que pares_ventanas deja sin pareja (última de un tramo impar)."""
    x = np.sort(np.asarray(x_ventanas, dtype=float))[::-1]
    tramos, actual = [], [x[0]]
    for xi in x[1:]:
        if abs((actual[-1] - xi) - paso) <= tol:
            actual.append(xi)
        else:
            tramos.append(actual)
            actual = [xi]
    tramos.append(actual)
    return np.array([t[-1] for t in tramos if len(t) % 2 == 1])


def ajustar_a_pares(x_objetivo: np.ndarray, pares: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Asigna cada módulo al par libre más cercano. Devuelve índices y desplazamientos.

    Un índice -1 indica que no quedó par libre a menos de un paso de módulo.
    """
    libres = np.ones(len(pares), dtype=bool)
    idx = np.full(len(x_objetivo), -1)
    orden = np.argsort([np.min(np.abs(pares - xo)) for xo in x_objetivo])
    for i in orden:
        d = np.where(libres, np.abs(pares - x_objetivo[i]), np.inf)
        j = int(np.argmin(d))
        if np.isfinite(d[j]) and d[j] < 2 * PASO_VENTANA_REAL_M:
            idx[i] = j
            libres[j] = False
    desp = np.where(idx >= 0, pares[np.clip(idx, 0, None)] - x_objetivo, 0.0)
    return idx, desp
