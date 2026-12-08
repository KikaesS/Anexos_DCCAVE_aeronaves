"""Geometría de referencia del Boeing 747-8I en el sistema del ACAP.

Lee la malla exportada por extraer_malla_blender.py, la lleva al sistema de
referencia del ACAP y extrae las secciones de cada componente. El resultado se
guarda en datos/geometria_747_8i.json, que consume generar_modelo_openvsp.py.

Sistema de referencia (unidades SI):
    x hacia atrás desde la punta del morro, y hacia la punta del ala derecha,
    z hacia arriba desde el plano del suelo en la actitud estática de la figura
    2.3.2 del ACAP [boeing_acap_7478_2026].

Fuentes y criterio:
    ACAP: Boeing D6-58326-3 rev. E [boeing_acap_7478_2026]. Cotas numéricas de
        las figuras 2.2.2 (p. 2-5), 2.3.2 (p. 2-7), 2.5.2 (p. 2-11) y 7.2 (p. 7-5).
    PLANO: lecturas sobre los rásteres de las figuras 2.2.2 y 2.3.2 (resolución
        0.106 m/px y 0.054 m/px).
    BLENDER: modelo 748.blend, escala uniforme 1/0.943. Se escala con la
        envergadura acotada (68.40 m) y se contrasta con el ACAP en validar().
    Correcciones aplicadas al BLENDER para casar con el ACAP:
        C1: sección del fuselaje y del carenado ala-fuselaje × 6.50/6.59
            (anchura acotada del fuselaje).
        C2: diedro constante: la línea media de las cuerdas pasa a ser una recta
            desde la raíz hasta la holgura M máxima en la punta (6.80 m). Pilones
            y carenados de flap se desplazan con el ala.
        C3: góndolas exterior e interior en las holguras N mínima (1.90 m) y P
            máxima (0.96 m), para evitar que el capó exterior atraviese el ala
            con C2. La base de los pilones baja con ellas.
        C4: morro suavizado hasta x = 15 m, sin los quiebros de techo y quilla
            de la malla (véase suavizar_morro).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.interpolate import make_smoothing_spline
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

RUTA = Path(__file__).resolve().parent
MALLA = RUTA / "datos" / "malla_blender.npz"
SALIDA = RUTA / "datos" / "geometria_747_8i.json"

# ---------------------------------------------------------------------------
# Cotas del ACAP [boeing_acap_7478_2026]
# ---------------------------------------------------------------------------
ACAP = {
    "envergadura": 68.40,            # 2-5
    "longitud_total": 76.25,         # 2-5
    "longitud_fuselaje": 74.22,      # 2-5, morro a cono de cola
    "anchura_fuselaje": 6.50,        # 2-5 y 2-11
    "envergadura_estabilizador": 21.99,  # 2-5
    "x_toma_interior": 27.25,        # 2-5
    "x_toma_exterior": 35.86,        # 2-5
    "y_gondola_interior": 11.93,     # 2-5
    "y_gondola_exterior": 21.18,     # 2-5
    "x_tren_morro": 7.74,            # 2-5
    "batalla_media": 29.66,          # 2-5, al punto medio entre trenes de ala y fuselaje
    "dx_tren_ala_fuselaje": 3.07,    # 2-5 y 7-5
    "dx_morro_tren_ala": 28.12,      # 7-5
    "via_tren_ala": 11.00,           # 7-5, entre ejes de bogie
    "via_tren_fuselaje": 3.84,       # 7-5
    "separacion_ruedas_principal": 1.19,  # 7-5, 46.8 in
    "paso_ejes_principal": 1.44,     # 7-5, 56.5 in
    "separacion_ruedas_morro": 0.91,  # 7-5, 36 in
    # Neumáticos (7-5), en pulgadas: diámetro x anchura R llanta
    "neumatico_morro_in": (50.0, 20.0, 22.0),
    "neumatico_principal_in": (52.0, 21.0, 22.0),
    # Holguras (2-7), mínimo y máximo
    "A_techo": (9.44, 9.84),
    "K_deriva": (18.97, 19.51),
    "M_punta_ala": (6.51, 6.80),
    "N_gondola_exterior": (1.90, 2.07),
    "P_gondola_interior": (0.73, 0.96),
}

# Objetos del Blender del lado derecho (y > 0 en el sistema del ACAP)
ALA_DERECHA = (
    "wing", "wingR1", "wingR2", "flapR1", "flapR2", "flapR3", "aileronR",
    "aileronR2", "slatR1", "slatR2", "slatR3", "spoilerR1", "spoilerR2",
    "spoilerR3", "spoilerR4", "spoilerR5", "spoilerR6",
)
MOTORES = {  # lado derecho: (capó y núcleo, inversor, fan)
    "interior": ("engine.003", "reverse3", "fan3"),
    "exterior": ("engine.002", "reverse4", "fan4"),
}
PILONES = {"interior": ("wing",), "exterior": ("wingR2",)}
CARENADOS_FLAP = ("fairingR1", "fairingR2")
TREN_DERECHO = (
    "rightGear1", "rightGear2", "rightPiston1", "rightPiston2", "rightStrut1",
    "rightStrut2", "rightStrut3", "rightStrut4", "rightSuspension1",
    "rightSuspension2", "rightBogie1", "rightBogie2", "rightDoor1", "rightDoor2",
    "rightDoor3", "rightTrap1", "rightTrap2", "rightTrap3", "rightTrap4",
)
TREN_MORRO = (
    "noseGear", "noseStrut1", "noseStrut2", "noseSuspension", "noseDoorL1",
    "noseDoorL2", "noseDoorR1", "noseDoorR2",
)
# Piezas que se desplazan con su pata para casar el bogie con el ACAP
PIEZAS_MOVILES = ("Gear", "Piston", "Strut", "Suspension", "Bogie", "nose")


@dataclass
class MallaBlender:
    """Malla del Blender en el sistema del ACAP."""

    datos: dict[str, np.ndarray]
    escala: float
    x_morro: float
    z_suelo: float

    @classmethod
    def cargar(cls, ruta: Path = MALLA) -> "MallaBlender":
        npz = np.load(ruta)
        datos = {k: npz[k] for k in npz.files}
        y_punta = max(np.abs(datos[f"{n}/v"][:, 1]).max() for n in ("wingL2", "wingR2"))
        escala = ACAP["envergadura"] / (2 * y_punta)
        x_morro = datos["fuselage/v"][:, 0].max()
        ruedas = [k for k in datos if "Wheel" in k and k.endswith("/v")]
        z_suelo = min(datos[k][:, 2].min() for k in ruedas)
        return cls(datos, escala, x_morro, z_suelo)

    def vertices(self, nombre: str) -> np.ndarray:
        v = self.datos[f"{nombre}/v"]
        return np.c_[(self.x_morro - v[:, 0]) * self.escala,
                     -v[:, 1] * self.escala,
                     (v[:, 2] - self.z_suelo) * self.escala]

    def triangulos(self, nombre: str) -> np.ndarray:
        return self.vertices(nombre)[self.datos[f"{nombre}/t"]]

    def cortar(self, nombres: tuple[str, ...] | str, eje: int, valor: float,
               pieza: int | None = None) -> np.ndarray:
        """Puntos de intersección de las aristas de los triángulos con un plano.

        pieza: índice de la componente conexa (véase piezas) a la que se limita
        el corte; None corta el objeto completo.
        """
        if isinstance(nombres, str):
            nombres = (nombres,)
        puntos = []
        for n in nombres:
            tri = self.triangulos(n)
            if pieza is not None:
                t = self.datos[f"{n}/t"]
                tri = tri[self.etiquetas(n)[t[:, 0]] == pieza]
            for i, j in ((0, 1), (1, 2), (2, 0)):
                a, b = tri[:, i], tri[:, j]
                fa, fb = a[:, eje] - valor, b[:, eje] - valor
                m = fa * fb < 0
                t_ = (fa[m] / (fa[m] - fb[m]))[:, None]
                puntos.append(a[m] + t_ * (b[m] - a[m]))
        return np.vstack(puntos) if puntos else np.zeros((0, 3))

    def etiquetas(self, nombre: str) -> np.ndarray:
        """Índice de componente conexa de cada vértice del objeto."""
        t = self.datos[f"{nombre}/t"]
        n = len(self.datos[f"{nombre}/v"])
        e = np.r_[t[:, [0, 1]], t[:, [1, 2]]]
        adj = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n))
        return connected_components(adj, directed=False)[1]

    def piezas(self, nombre: str) -> list[np.ndarray]:
        """Vértices de cada componente conexa del objeto, en orden de índice."""
        v = self.vertices(nombre)
        etiqueta = self.etiquetas(nombre)
        return [v[etiqueta == k] for k in np.unique(etiqueta)]


# ---------------------------------------------------------------------------
# Utilidades de secciones
# ---------------------------------------------------------------------------

def contorno_estrellado(p: np.ndarray, zc: float, n: int = 33) -> np.ndarray:
    """Semicontorno (y >= 0) de una sección simétrica, de la quilla al techo.

    Se toma el radio máximo por sector angular respecto a (0, zc), lo que descarta
    las caras interiores de la malla.
    """
    y, z = np.abs(p[:, 1]), p[:, 2]
    phi = np.arctan2(z - zc, y)
    r = np.hypot(y, z - zc)
    bordes = np.linspace(-np.pi / 2, np.pi / 2, n + 1)
    centros = 0.5 * (bordes[1:] + bordes[:-1])
    radios = np.full(n, np.nan)
    for k in range(n):
        m = (phi >= bordes[k]) & (phi <= bordes[k + 1])
        if m.any():
            radios[k] = r[m].max()
    # extremos exactos de quilla y techo; los sectores vacíos (mallas abiertas)
    # se interpolan entre los sectores con puntos y estos extremos
    phis = np.r_[-np.pi / 2, centros, np.pi / 2]
    radios = np.r_[zc - z.min(), radios, z.max() - zc]
    ok = ~np.isnan(radios)
    radios = np.interp(phis, phis[ok], radios[ok])
    zs = np.clip(zc + radios * np.sin(phis), z.min(), z.max())
    return np.c_[radios * np.cos(phis), zs]


def contorno_centrado_yz(p: np.ndarray, n: int = 33) -> np.ndarray:
    """Semicontorno de una sección simetrizada respecto a su plano medio y = yc.

    La coordenada lateral del resultado se mide desde yc.
    """
    yc = 0.5 * (p[:, 1].max() + p[:, 1].min())
    q = p - [0.0, yc, 0.0]
    zc = 0.5 * (p[:, 2].max() + p[:, 2].min())
    return contorno_estrellado(q, zc, n)


def ajuste_circunferencia(p: np.ndarray) -> tuple[float, float, float]:
    """Centro (y, z) y radio por mínimos cuadrados algebraicos en el plano yz."""
    a = np.c_[2 * p[:, 1], 2 * p[:, 2], np.ones(len(p))]
    b = (p[:, 1:] ** 2).sum(1)
    c = np.linalg.lstsq(a, b, rcond=None)[0]
    return float(c[0]), float(c[1]), float(np.sqrt(c[2] + c[0] ** 2 + c[1] ** 2))


def corte_perfil(puntos: np.ndarray) -> dict:
    """Borde de ataque, borde de salida y espesor de un corte de superficie."""
    i, j = puntos[:, 0].argmin(), puntos[:, 0].argmax()
    cuerda = puntos[j, 0] - puntos[i, 0]
    xs = np.linspace(puntos[i, 0], puntos[j, 0], 25)
    esp = 0.0
    for a, b in zip(xs[:-1], xs[1:]):
        m = (puntos[:, 0] >= a) & (puntos[:, 0] < b)
        if m.sum() > 1:
            esp = max(esp, float(np.ptp(puntos[m, 2])))
    return {
        "x_ba": float(puntos[i, 0]), "z_ba": float(puntos[i, 2]),
        "x_bs": float(puntos[j, 0]), "z_bs": float(puntos[j, 2]),
        "cuerda": float(cuerda),
        "incidencia_deg": float(np.degrees(np.arctan2(puntos[i, 2] - puntos[j, 2], cuerda))),
        "espesor_relativo": esp / cuerda,
    }


# ---------------------------------------------------------------------------
# Componentes
# ---------------------------------------------------------------------------

def fuselaje(m: MallaBlender) -> dict:
    """Secciones del fuselaje con la corrección C1."""
    # Separación uniforme: el mallado cúbico de OpenVSP sobrepasa las secciones
    # cuando la separación entre estaciones cambia bruscamente.
    estaciones = np.r_[0.15, 0.4, 0.8, 1.3, 2.0, 2.8, 3.7, 4.6, 5.5, 6.5,
                       np.arange(7.5, 73.0, 1.5), 73.3, 73.9]
    p = m.cortar("fuselage", 0, 40.0)
    anchura_bl = 2 * np.abs(p[:, 1]).max()
    z_eje = float(p[np.argmax(np.abs(p[:, 1])), 2])
    k = ACAP["anchura_fuselaje"] / anchura_bl
    v = m.vertices("fuselage")
    secciones = []
    for x in estaciones:
        p = m.cortar("fuselage", 0, float(x))
        zc = 0.5 * (p[:, 2].max() + p[:, 2].min())
        c = contorno_estrellado(p, zc)
        c = np.c_[k * c[:, 0], z_eje + k * (c[:, 1] - z_eje)]
        secciones.append({"x": float(x), "semicontorno": c.round(4).tolist()})
    suavizar_morro(secciones)
    morro = v[v[:, 0].argmin()]
    cola = v[v[:, 0].argmax()]
    return {
        "factor_seccion": k, "anchura_blender": float(anchura_bl), "z_eje": z_eje,
        "punta_morro": [0.0, float(z_eje + k * (morro[2] - z_eje))],
        "punta_cola": [float(cola[0]), float(z_eje + k * (cola[2] - z_eje))],
        "secciones": secciones,
    }


def suavizar_morro(secciones: list[dict], x_fin: float = 15.0, rampa: float = 4.0,
                   lam: float = 0.03) -> None:
    """C4: elimina los quiebros de la malla en el techo y la quilla del morro.

    Cada punto del contorno se ajusta a lo largo de x con un spline de suavizado
    en la variable sqrt(x), que regulariza la tangente vertical de la punta. El
    resultado se mezcla con la malla en la rampa final, para conservar intacto
    el tramo posterior a x_fin.
    """
    tramo = [s for s in secciones if s["x"] <= x_fin]
    x = np.array([s["x"] for s in tramo])
    c = np.array([s["semicontorno"] for s in tramo])
    peso = np.clip((x_fin - x) / rampa, 0.0, 1.0)[:, None, None]
    ajuste = c.copy()
    for j in range(c.shape[1]):
        for k in range(c.shape[2]):
            if np.ptp(c[:, j, k]) > 1.0e-9:
                ajuste[:, j, k] = make_smoothing_spline(np.sqrt(x), c[:, j, k], lam=lam)(np.sqrt(x))
    nuevo = peso * ajuste + (1.0 - peso) * c
    # El ajuste no rebasa el techo ni la quilla de la malla (cota A del ACAP).
    nuevo[..., 1] = np.clip(nuevo[..., 1], c[..., 1].min(), c[..., 1].max())
    for s, n in zip(tramo, nuevo):
        s["semicontorno"] = n.round(4).tolist()


def carenado_ala_fuselaje(m: MallaBlender, k: float, z_eje: float) -> dict:
    v = m.vertices("wingbox")
    x0, x1 = v[:, 0].min(), v[:, 0].max()
    secciones = []
    for x in np.linspace(x0 + 0.3, x1 - 0.3, 26):
        p = m.cortar("wingbox", 0, float(x))
        c = contorno_centrado_yz(p)
        c = np.c_[k * c[:, 0], z_eje + k * (c[:, 1] - z_eje)]
        secciones.append({"x": float(x), "semicontorno": c.round(4).tolist()})
    return {"x_ini": float(x0), "x_fin": float(x1), "secciones": secciones}


def _semiala(m: MallaBlender, objetos: tuple[str, ...], estaciones: list[float],
             eje: int = 1) -> list[dict]:
    salida = []
    for s in estaciones:
        p = m.cortar(objetos, eje, s)
        if eje == 1:
            p = p[p[:, 1] > 0] if len(p) else p
        d = corte_perfil(p)
        d["estacion"] = float(s)
        salida.append(d)
    return salida


def ala(m: MallaBlender) -> dict:
    """Planta, diedro e incidencia del Blender con la corrección C2.

    Las estaciones evitan los pilones (y = 12.0 y 21.2 m). La raíz (y = 0) se
    obtiene prolongando los bordes rectos del tramo interior, como la cuerda de
    raíz del PLANO (16.70 m).
    """
    estaciones = [4.0, 6.0, 8.0, 10.0, 12.6, 14.08, 17.0, 20.0, 23.0, 26.0, 29.0,
                  31.0, 32.0, 32.8, 33.5, 34.0]
    secc = _semiala(m, ALA_DERECHA, estaciones)
    # raíz por extrapolación lineal de 4 a 10 m
    ys = np.array([s["estacion"] for s in secc[:4]])
    raiz = {"estacion": 0.0}
    for clave in ("x_ba", "z_ba", "x_bs", "z_bs"):
        a, b = np.polyfit(ys, [s[clave] for s in secc[:4]], 1)
        raiz[clave] = float(b)
    raiz["cuerda"] = raiz["x_bs"] - raiz["x_ba"]
    raiz["incidencia_deg"] = float(np.degrees(np.arctan2(raiz["z_ba"] - raiz["z_bs"], raiz["cuerda"])))
    raiz["espesor_relativo"] = secc[0]["espesor_relativo"]
    secc = [raiz] + secc
    # punta: última sección real del modelo
    v = np.vstack([m.vertices(o) for o in ALA_DERECHA])
    y_punta = float(v[:, 1].max())
    p = m.cortar(ALA_DERECHA, 1, y_punta - 0.02)
    d = corte_perfil(p)
    d["estacion"] = y_punta
    secc.append(d)
    # C2: diedro constante entre la raíz y la holgura M máxima
    m_max = ACAP["M_punta_ala"][1]
    z_punta_bl = 0.5 * (secc[-1]["z_ba"] + secc[-1]["z_bs"])
    z_raiz = 0.5 * (secc[0]["z_ba"] + secc[0]["z_bs"])
    pendiente = (m_max - z_raiz) / y_punta
    for s in secc:
        s["dz_diedro"] = z_raiz + pendiente * s["estacion"] - 0.5 * (s["z_ba"] + s["z_bs"])
        s["z_ba"] += s["dz_diedro"]
        s["z_bs"] += s["dz_diedro"]
    return {"secciones": secc, "z_punta_blender": z_punta_bl,
            "diedro_deg": float(np.degrees(np.arctan(pendiente)))}


def bajar_gondolas(gond: dict, pilones: dict) -> None:
    """C3: sitúa las góndolas en las holguras N mínima y P máxima del ACAP."""
    objetivo = {"exterior": ACAP["N_gondola_exterior"][0], "interior": ACAP["P_gondola_interior"][1]}
    for k, z in objetivo.items():
        dz = z - gond[k]["z_inferior"]
        gond[k]["eje_z"] += dz
        gond[k]["z_inferior"] = z
        for s in pilones[k]["secciones"]:
            s["z_inf"] += dz


def desplazar_con_el_ala(alas: dict, pilones: dict, carenados: list[dict]) -> None:
    """Aplica a pilones y carenados de flap el desplazamiento vertical de C2."""
    y = [s["estacion"] for s in alas["secciones"]]
    dz = [s["dz_diedro"] for s in alas["secciones"]]
    for p in pilones.values():
        for s in p["secciones"]:
            # Las secciones delanteras, muy bajas, no pueden invertirse.
            s["z_sup"] = max(s["z_sup"] + float(np.interp(s["y"], y, dz)), s["z_inf"] + 0.02)
    for c in carenados:
        for s in c["secciones"]:
            d = float(np.interp(s["y"], y, dz))
            s["semicontorno"] = [[a, round(b + d, 4)] for a, b in s["semicontorno"]]


def estabilizador(m: MallaBlender) -> dict:
    objetos = ("hstab", "elevatorR")
    estaciones = [0.6, 2.0, 4.0, 6.0, 8.0, 9.5, 10.6]
    secc = _semiala(m, objetos, estaciones)
    ys = np.array([s["estacion"] for s in secc[:3]])
    raiz = {"estacion": 0.0}
    for clave in ("x_ba", "z_ba", "x_bs", "z_bs"):
        a, b = np.polyfit(ys, [s[clave] for s in secc[:3]], 1)
        raiz[clave] = float(b)
    raiz["cuerda"] = raiz["x_bs"] - raiz["x_ba"]
    v = np.vstack([m.vertices(o) for o in objetos])
    y_punta = float(v[:, 1].max())
    d = corte_perfil(m.cortar(objetos, 1, y_punta - 0.02))
    d["estacion"] = y_punta
    return {"secciones": [raiz] + secc + [d]}


def deriva(m: MallaBlender) -> dict:
    objetos = ("vstab", "rudder")
    v = np.vstack([m.vertices(o) for o in objetos])
    z0, z1 = float(v[:, 2].min()), float(v[:, 2].max())
    secc = []
    for z in np.r_[z0 + 0.05, np.linspace(z0 + 1.0, z1 - 0.6, 6), z1 - 0.03]:
        p = m.cortar(objetos, 2, float(z))
        i, j = p[:, 0].argmin(), p[:, 0].argmax()
        secc.append({"estacion": float(z), "x_ba": float(p[i, 0]), "x_bs": float(p[j, 0]),
                     "cuerda": float(p[j, 0] - p[i, 0]),
                     "espesor_relativo": float(2 * np.abs(p[:, 1]).max() / (p[j, 0] - p[i, 0]))})
    return {"secciones": secc}


def gondola(m: MallaBlender, capo: str, inversor: str, fan: str) -> dict:
    """Capó de fan (cuerpo de revolución de flujo pasante) y cuerpo central.

    Piezas del objeto del motor: la de menor x es el capó de fan (superficies
    exterior e interior hasta x ≈ 30 m), la de mayor x el capó del núcleo con el
    cono de escape; el resto (una pieza de 18 vértices sobre el capó) se descarta.
    El inversor prolonga el capó hasta la tobera de fan. En el Blender la cara
    interior del inversor coincide con el capó del núcleo (no hay conducto
    secundario modelado); se conserva tal cual.
    """
    pz = m.piezas(capo)
    i_capo = int(np.argmin([q[:, 0].min() for q in pz]))
    i_nucleo = int(np.argmax([q[:, 0].max() for q in pz]))
    p_capo, p_nucleo = pz[i_capo], pz[i_nucleo]
    x_labio = float(p_capo[:, 0].min())
    yc, zc, _ = ajuste_circunferencia(m.cortar(capo, 0, x_labio + 0.02, i_capo))
    eje = np.array([yc, zc])
    v_inv = m.vertices(inversor)
    x_inv = float(v_inv[:, 0].min())
    x_tobera = float(v_inv[:, 0].max())

    def radios(p: np.ndarray) -> np.ndarray:
        return np.hypot(p[:, 1] - eje[0], p[:, 2] - eje[1])

    # perfil del capó: exterior e interior por estación
    xs = np.linspace(x_labio + 0.01, x_tobera - 0.01, 26)
    r_ext, r_int = [], []
    for x in xs:
        if x < x_inv:
            r = radios(m.cortar(capo, 0, float(x), i_capo))
        else:
            r = radios(m.cortar(inversor, 0, float(x)))
        r_ext.append(float(r.max()))
        # cara interior solo donde la pieza tiene dos superficies
        r_int.append(float(r.min()) if np.ptp(r) > 0.15 else np.nan)
    r_int = np.array(r_int)
    ok = ~np.isnan(r_int)
    r_int = np.interp(xs, xs[ok], r_int[ok])
    # cuerpo central: cono del fan + capó del núcleo y cono de escape
    pz_fan = m.piezas(fan)
    i_cono = int(np.argmax([len(q) for q in pz_fan]))
    v_cono = pz_fan[i_cono]
    x_cono = float(v_cono[:, 0].min())
    x_fin = float(p_nucleo[:, 0].max())
    x_cono_fin = float(v_cono[:, 0].max())
    x_nucleo_ini = float(p_nucleo[:, 0].min())
    xs_c = np.linspace(x_cono, x_fin, 30)
    r_c = []
    for x in xs_c:
        if x <= x_cono_fin:
            q = m.cortar(fan, 0, float(x), i_cono)
        elif x >= x_nucleo_ini:
            q = m.cortar(capo, 0, float(x), i_nucleo)
        else:
            q = np.zeros((0, 3))
        r_c.append(float(radios(q).max()) if len(q) else np.nan)
    r_c = np.array(r_c)
    r_c[0], r_c[-1] = 0.0, 0.0
    ok = ~np.isnan(r_c)
    # entre el cono del fan y el núcleo (interior al conducto): unión lineal
    r_c = np.interp(xs_c, xs_c[ok], r_c[ok])
    r_labio = 0.5 * (r_ext[0] + r_int[0])
    return {
        "eje_y": yc, "eje_z": zc, "x_labio": x_labio, "x_tobera": x_tobera,
        "r_labio": float(r_labio), "x": xs.tolist(), "r_ext": r_ext, "r_int": r_int.tolist(),
        "cuerpo_x": xs_c.tolist(), "cuerpo_r": r_c.tolist(),
        "z_inferior": float(zc - max(r_ext)),
    }


def pilon(m: MallaBlender, objetos: tuple[str, ...], gond: dict) -> dict:
    """Secciones rectangulares del pilón entre el capó y el intradós del ala."""
    yc = gond["eje_y"]
    v = np.vstack([m.vertices(o) for o in objetos])
    franja = v[np.abs(v[:, 1] - yc) < 0.45]
    debajo = franja[franja[:, 2] < _z_intrados(m, yc, franja[:, 0]) - 0.05]
    x0, x1 = float(debajo[:, 0].min()), float(debajo[:, 0].max())
    secciones = []
    for x in np.linspace(x0 + 0.05, x1 - 0.05, 16):
        p = m.cortar(objetos, 0, float(x))
        p = p[np.abs(p[:, 1] - yc) < 0.45]
        z_ala = float(_z_intrados(m, yc, np.array([x]))[0])
        p = p[p[:, 2] < z_ala - 0.02]
        if len(p) < 2:
            continue
        secciones.append({
            "x": float(x), "y": float(0.5 * (p[:, 1].max() + p[:, 1].min())),
            "anchura": float(max(np.ptp(p[:, 1]), 0.10)),
            # se prolonga 0.30 m dentro del ala y 0.15 m dentro del capó
            "z_sup": min(z_ala + 0.30, float(p[:, 2].max()) + 0.30) if x < _x_ba_ala(m, yc) else z_ala + 0.30,
            "z_inf": float(p[:, 2].min()) - 0.15,
        })
    return {"secciones": secciones}


def _x_ba_ala(m: MallaBlender, y: float) -> float:
    p = m.cortar(ALA_DERECHA, 1, y + 0.9)
    return float(p[:, 0].min())


def _z_intrados(m: MallaBlender, y: float, xs: np.ndarray) -> np.ndarray:
    """Cota del intradós del ala junto al pilón; +inf delante del borde de ataque."""
    p = m.cortar(ALA_DERECHA, 1, y + 0.9)
    x_ba, x_bs = p[:, 0].min(), p[:, 0].max()
    bins = np.linspace(x_ba, x_bs, 30)
    zc, zi = [], []
    for a, b in zip(bins[:-1], bins[1:]):
        q = p[(p[:, 0] >= a) & (p[:, 0] < b)]
        if len(q):
            zc.append(0.5 * (a + b))
            zi.append(q[:, 2].min())
    z = np.interp(xs, zc, zi)
    return np.where(xs < x_ba, np.inf, z)


def carenados_flap(m: MallaBlender) -> list[dict]:
    salida = []
    for nombre in CARENADOS_FLAP:
        for k, pieza in enumerate(m.piezas(nombre)):
            x0, x1 = pieza[:, 0].min(), pieza[:, 0].max()
            secc = []
            for x in np.linspace(x0 + 0.05, x1 - 0.05, 10):
                p = m.cortar(nombre, 0, float(x), k)
                if len(p) < 3:
                    continue
                c = contorno_centrado_yz(p, n=17)
                secc.append({"x": float(x), "y": float(0.5 * (p[:, 1].max() + p[:, 1].min())),
                             "semicontorno": c.round(4).tolist()})
            salida.append({"x_ini": float(x0), "x_fin": float(x1), "secciones": secc})
    salida.sort(key=lambda c: c["secciones"][0]["y"])
    return salida


def pieza_prismatica(v: np.ndarray, espesor_min: float = 0.04) -> dict:
    """Caja o cilindro orientado por componentes principales."""
    c = v.mean(0)
    _, _, vt = np.linalg.svd(v - c, full_matrices=False)
    ejes = vt.copy()
    if np.linalg.det(ejes) < 0:
        ejes[2] *= -1
    loc = (v - c) @ ejes.T
    lo, hi = loc.min(0), loc.max(0)
    centro = c + ((lo + hi) / 2) @ ejes
    dims = np.maximum(hi - lo, espesor_min)
    cilindro = len(v) >= 12 and min(dims[1], dims[2]) / max(dims[1], dims[2]) > 0.75
    return {"centro": centro.tolist(), "ejes": ejes.tolist(), "dims": dims.tolist(),
            "cilindro": bool(cilindro)}


def tren(m: MallaBlender) -> dict:
    """Patas y compuertas del Blender desplazadas a los bogies del ACAP."""
    x_ala = ACAP["x_tren_morro"] + ACAP["dx_morro_tren_ala"]
    x_fus = x_ala + ACAP["dx_tren_ala_fuselaje"]
    objetivo = {
        "ala": np.array([x_ala, ACAP["via_tren_ala"] / 2]),
        "fuselaje": np.array([x_fus, ACAP["via_tren_fuselaje"] / 2]),
        "morro": np.array([ACAP["x_tren_morro"], 0.0]),
    }
    centros_bl = {
        "ala": np.vstack([m.vertices(n) for n in ("rightWheelF1", "rightWheelB1")]),
        "fuselaje": np.vstack([m.vertices(n) for n in ("rightWheelF2", "rightWheelB2")]),
        "morro": m.vertices("noseWheel"),
    }
    desplazamiento = {}
    for k, v in centros_bl.items():
        c = 0.5 * (v.min(0) + v.max(0))[:2]
        d = objetivo[k] - c
        desplazamiento[k] = [float(d[0]), float(d[1]) if k != "morro" else 0.0]

    piezas = []
    for nombre, simetrica in [(n, True) for n in TREN_DERECHO] + [(n, False) for n in TREN_MORRO]:
        for v in m.piezas(nombre):
            if nombre.startswith("nose"):
                pata = "morro"
            else:
                pata = "ala" if v[:, 1].mean() > 3.5 else "fuselaje"
            if any(clave in nombre for clave in PIEZAS_MOVILES):
                dx, dy = desplazamiento[pata]
                v = v + [dx, dy, 0.0]
            d = pieza_prismatica(v)
            d.update({"nombre": nombre, "pata": pata, "simetrica": simetrica})
            piezas.append(d)
    return {"desplazamiento_blender_a_acap": desplazamiento, "piezas": piezas}


# ---------------------------------------------------------------------------
# Validación frente al ACAP
# ---------------------------------------------------------------------------

def validar(m: MallaBlender, geo: dict) -> list[dict]:
    """Comparación de magnitudes del modelo con las cotas del ACAP."""
    def fila(nombre: str, modelo: float, acap, fuente: str) -> dict:
        lo, hi = (acap, acap) if np.isscalar(acap) else acap
        dev = 0.0 if lo <= modelo <= hi else min(abs(modelo - lo), abs(modelo - hi))
        return {"magnitud": nombre, "modelo": round(float(modelo), 3),
                "acap": acap, "desviacion": round(float(dev), 3), "fuente": fuente}

    fus = geo["fuselaje"]
    techo = max(max(z for _, z in s["semicontorno"]) for s in fus["secciones"])
    vt = np.vstack([m.vertices(o) for o in ("vstab", "rudder")])
    ht = np.vstack([m.vertices(o) for o in ("hstab",)])
    gi, ge = geo["gondolas"]["interior"], geo["gondolas"]["exterior"]
    punta = geo["ala"]["secciones"][-1]
    return [
        fila("Envergadura (m)", 2 * punta["estacion"], ACAP["envergadura"], "2-5 (calibración)"),
        fila("Longitud del fuselaje (m)", fus["punta_cola"][0], ACAP["longitud_fuselaje"], "2-5"),
        fila("Longitud total (m)", vt[:, 0].max(), ACAP["longitud_total"], "2-5"),
        fila("Anchura del fuselaje (m)", 2 * max(y for y, _ in fus["secciones"][30]["semicontorno"]),
             ACAP["anchura_fuselaje"], "2-5"),
        fila("Envergadura del estabilizador (m)", np.ptp(ht[:, 1]), ACAP["envergadura_estabilizador"], "2-5"),
        fila("Toma del motor interior, x (m)", gi["x_labio"], ACAP["x_toma_interior"], "2-5"),
        fila("Toma del motor exterior, x (m)", ge["x_labio"], ACAP["x_toma_exterior"], "2-5"),
        fila("Eje de la góndola interior, y (m)", gi["eje_y"], ACAP["y_gondola_interior"], "2-5"),
        fila("Eje de la góndola exterior, y (m)", ge["eje_y"], ACAP["y_gondola_exterior"], "2-5"),
        fila("Holgura A, techo (m)", techo, ACAP["A_techo"], "2-7"),
        fila("Holgura K, deriva (m)", vt[:, 2].max(), ACAP["K_deriva"], "2-7"),
        fila("Holgura M, punta del ala (m)", 0.5 * (punta["z_ba"] + punta["z_bs"]), ACAP["M_punta_ala"], "2-7"),
        fila("Holgura N, góndola exterior (m)", ge["z_inferior"], ACAP["N_gondola_exterior"], "2-7"),
        fila("Holgura P, góndola interior (m)", gi["z_inferior"], ACAP["P_gondola_interior"], "2-7"),
    ]


def main() -> None:
    m = MallaBlender.cargar()
    fus = fuselaje(m)
    gond = {k: gondola(m, *v) for k, v in MOTORES.items()}
    semiala = ala(m)
    pilones = {k: pilon(m, PILONES[k], gond[k]) for k in MOTORES}
    carenados = carenados_flap(m)
    bajar_gondolas(gond, pilones)
    desplazar_con_el_ala(semiala, pilones, carenados)
    geo = {
        "sistema": "x atrás desde el morro, y a la derecha, z arriba desde el suelo (m)",
        "escala_blender": m.escala,
        "fuselaje": fus,
        "carenado_ala_fuselaje": carenado_ala_fuselaje(m, fus["factor_seccion"], fus["z_eje"]),
        "ala": semiala,
        "estabilizador": estabilizador(m),
        "deriva": deriva(m),
        "gondolas": gond,
        "pilones": pilones,
        "carenados_flap": carenados,
        "tren": tren(m),
        "acap": ACAP,
    }
    geo["validacion"] = validar(m, geo)
    SALIDA.write_text(json.dumps(geo, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Escala Blender -> ACAP: {m.escala:.5f}")
    print(f"{'Magnitud':40s} {'Modelo':>8s} {'ACAP':>16s} {'Desv.':>6s}")
    for f in geo["validacion"]:
        print(f"{f['magnitud']:40s} {f['modelo']:8.3f} {str(f['acap']):>16s} {f['desviacion']:6.3f}")


if __name__ == "__main__":
    main()
