"""Lector mínimo de modelos MMD en formato PMX 2.0/2.1, independiente de Blender.

Lee la geometría (vértices, UV, caras), los materiales con su textura, los huesos y los pesos de
cada vértice; no lee morfos ni sólidos rígidos. Permite aplicar una pose VPD por cinemática directa
y piel lineal (las cadenas IK quedan en reposo y los pesos SDEF se tratan como BDEF2). Se convierte al sistema de Blender: el PMX es levógiro con y vertical,
y Blender dextrógiro con z vertical, de modo que (x, y, z)_PMX → (x, z, y) y se invierte el sentido
de las caras. El frente del modelo queda hacia −y, como en los glTF.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class MaterialPMX:
    nombre: str
    difuso: tuple[float, float, float, float]
    textura: Path | None
    n_caras: int


@dataclass
class HuesoPMX:
    nombre: str
    posicion: np.ndarray                       # cabeza en reposo, sistema de Blender
    padre: int
    otorgado: tuple[int, float, bool, bool] | None = None   # (fuente, peso, rota, traslada)


@dataclass
class ModeloPMX:
    nombre: str
    comentario: str
    vertices: np.ndarray                       # (n, 3), sistema de Blender
    uv: np.ndarray                             # (n, 2), v hacia arriba (convención de Blender)
    caras: np.ndarray                          # (m, 3), índices de vértice
    materiales: list[MaterialPMX] = field(default_factory=list)
    huesos: list[HuesoPMX] = field(default_factory=list)
    pesos_indice: np.ndarray | None = None     # (n, 4) huesos de cada vértice (−1: ninguno)
    pesos: np.ndarray | None = None            # (n, 4) pesos normalizados

    def caras_de_material(self) -> np.ndarray:
        """Índice de material de cada cara."""
        return np.repeat(np.arange(len(self.materiales)), [m.n_caras for m in self.materiales])


class _Lector:
    def __init__(self, datos: bytes) -> None:
        self.b, self.p = datos, 0

    def leer(self, fmt: str):
        r = struct.unpack_from("<" + fmt, self.b, self.p)
        self.p += struct.calcsize("<" + fmt)
        return r if len(r) > 1 else r[0]

    def saltar(self, n: int) -> None:
        self.p += n

    def texto(self, codif: str) -> str:
        n = self.leer("i")
        s = self.b[self.p:self.p + n].decode(codif)
        self.p += n
        return s

    def indice(self, tam: int, sin_signo: bool = False) -> int:
        return self.leer({1: "B", 2: "H", 4: "i"}[tam] if sin_signo else {1: "b", 2: "h", 4: "i"}[tam])


def leer_pmx(ruta: str | Path) -> ModeloPMX:
    """Lee un fichero PMX y devuelve la malla estática en el sistema de Blender."""
    ruta = Path(ruta)
    r = _Lector(ruta.read_bytes())
    if r.b[:4] != b"PMX ":
        raise ValueError(f"{ruta.name}: no es un PMX")
    r.saltar(8)                                               # firma y versión
    g = list(r.b[r.p + 1:r.p + 1 + r.b[r.p]])
    r.saltar(1 + r.b[r.p])
    codif = "utf-16-le" if g[0] == 0 else "utf-8"
    n_uv_extra, t_vert, t_tex, t_mat, t_hueso = g[1], g[2], g[3], g[4], g[5]
    nombre, _, comentario, _ = (r.texto(codif) for _ in range(4))

    n = r.leer("i")
    V, UV = np.empty((n, 3)), np.empty((n, 2))
    I_p, W_p = np.full((n, 4), -1, np.int64), np.zeros((n, 4))
    for i in range(n):
        V[i] = r.leer("3f")
        r.saltar(12)                                          # normal
        UV[i] = r.leer("2f")
        r.saltar(16 * n_uv_extra)
        tipo = r.leer("B")
        if tipo == 0:                                         # BDEF1
            I_p[i, 0], W_p[i, 0] = r.indice(t_hueso), 1.0
        elif tipo in (1, 3):                                  # BDEF2 y SDEF (sin los parámetros esféricos)
            I_p[i, :2] = r.indice(t_hueso), r.indice(t_hueso)
            w = r.leer("f")
            W_p[i, :2] = w, 1.0 - w
            if tipo == 3:
                r.saltar(36)
        else:                                                 # BDEF4 y QDEF
            I_p[i] = [r.indice(t_hueso) for _ in range(4)]
            W_p[i] = r.leer("4f")
        r.saltar(4)                                           # escala de contorno

    m = r.leer("i")
    F = np.array([r.indice(t_vert, sin_signo=t_vert < 4) for _ in range(m)], dtype=np.int64).reshape(-1, 3)

    texturas = [r.texto(codif) for _ in range(r.leer("i"))]
    materiales = []
    for _ in range(r.leer("i")):
        nom = r.texto(codif)
        r.texto(codif)
        difuso = r.leer("4f")
        r.saltar(12 + 4 + 12 + 1 + 16 + 4)                    # especular, potencia, ambiente, opciones, contorno
        i_tex = r.indice(t_tex)
        r.indice(t_tex)                                       # esfera
        r.saltar(1)
        if r.leer("B") == 0:                                  # sombreado toon propio
            r.indice(t_tex)
        else:
            r.saltar(1)
        r.texto(codif)                                        # memoria
        n_ind = r.leer("i")
        tex = ruta.parent / texturas[i_tex].replace("\\", "/") if 0 <= i_tex < len(texturas) else None
        materiales.append(MaterialPMX(nom, tuple(difuso), tex, n_ind // 3))
    if sum(mt.n_caras for mt in materiales) != len(F):
        raise ValueError(f"{ruta.name}: las caras de los materiales no suman {len(F)}")

    huesos = []
    for _ in range(r.leer("i") if r.p < len(r.b) else 0):
        nom = r.texto(codif)
        r.texto(codif)
        pos = np.array(r.leer("3f"))[[0, 2, 1]]
        padre = r.indice(t_hueso)
        r.saltar(4)                                           # capa de deformación
        flags = r.leer("H")
        if flags & 0x0001:
            r.indice(t_hueso)
        else:
            r.saltar(12)
        otorgado = None
        if flags & 0x0300:
            otorgado = (r.indice(t_hueso), r.leer("f"), bool(flags & 0x0100), bool(flags & 0x0200))
        if flags & 0x0400:
            r.saltar(12)
        if flags & 0x0800:
            r.saltar(24)
        if flags & 0x2000:
            r.saltar(4)
        if flags & 0x0020:                                    # IK
            r.indice(t_hueso)
            r.saltar(8)
            for _ in range(r.leer("i")):
                r.indice(t_hueso)
                if r.leer("B"):
                    r.saltar(24)
        huesos.append(HuesoPMX(nom, pos, padre, otorgado))

    W_p = np.where(I_p >= 0, W_p, 0.0)
    W_p /= np.maximum(W_p.sum(1, keepdims=True), 1e-12)
    return ModeloPMX(nombre, comentario, V[:, [0, 2, 1]].copy(), np.column_stack((UV[:, 0], 1.0 - UV[:, 1])),
                     F[:, ::-1].copy(), materiales, huesos, I_p, W_p)


# --- Poses VPD -------------------------------------------------------------------
_S = np.array(((1.0, 0, 0), (0, 0, 1.0), (0, 1.0, 0)))        # cambio PMX ↔ Blender (simétrico, S·S = I)


def leer_vpd(ruta: str | Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Pose VPD (texto Shift-JIS): {hueso: (traslación (3), cuaternio (x, y, z, w))} en el sistema PMX."""
    texto = Path(ruta).read_bytes().decode("shift_jis", errors="replace")
    pose = {}
    for m_ in re.finditer(r"Bone\d+\{(.+?)\s*\n\s*([-\d.eE]+),([-\d.eE]+),([-\d.eE]+);[^\n]*\n"
                          r"\s*([-\d.eE]+),([-\d.eE]+),([-\d.eE]+),([-\d.eE]+);", texto):
        v = [float(x) for x in m_.groups()[1:]]
        pose[m_.group(1).strip()] = (np.array(v[:3]), np.array(v[3:]))
    return pose


def _matriz(q) -> np.ndarray:
    x, y, z, w = np.asarray(q, float) / np.linalg.norm(q)
    return np.array(((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
                     (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
                     (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y))))


def _potencia(q, t: float) -> np.ndarray:
    """q^t: interpolación esférica entre la identidad y q."""
    q = np.asarray(q, float) / np.linalg.norm(q)
    if q[3] < 0:
        q = -q
    ang = 2 * np.arccos(np.clip(q[3], -1, 1))
    s = np.sin(ang / 2)
    if s < 1e-9:
        return np.array((0.0, 0.0, 0.0, 1.0))
    eje = q[:3] / s
    return np.r_[eje * np.sin(t * ang / 2), np.cos(t * ang / 2)]


def posar(mod: ModeloPMX, pose: dict[str, tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Vértices (sistema de Blender) con la pose aplicada: cada hueso gira alrededor de su cabeza en
    reposo y se traslada; la transformación se compone con la del padre y la piel es lineal."""
    nh = len(mod.huesos)
    local_R = [np.eye(3)] * nh
    local_t = [np.zeros(3)] * nh
    for i, h in enumerate(mod.huesos):
        if h.nombre in pose:
            t, q = pose[h.nombre]
            local_R[i], local_t[i] = _S @ _matriz(q) @ _S, _S @ t
    for i, h in enumerate(mod.huesos):                        # rotación y traslación otorgadas
        if h.otorgado and 0 <= h.otorgado[0] < nh:
            src, w, rota, traslada = h.otorgado
            nom_src = mod.huesos[src].nombre
            if nom_src in pose:
                t, q = pose[nom_src]
                if rota:
                    local_R[i] = local_R[i] @ (_S @ _matriz(_potencia(q, w)) @ _S)
                if traslada:
                    local_t[i] = local_t[i] + w * (_S @ t)
    G_R: list = [None] * nh
    G_T: list = [None] * nh

    def glob(i: int):
        if G_R[i] is None:
            h = mod.huesos[i]
            R_l, T_l = local_R[i], h.posicion + local_t[i] - local_R[i] @ h.posicion
            if 0 <= h.padre < nh and h.padre != i:
                R_p, T_p = glob(h.padre)
                G_R[i], G_T[i] = R_p @ R_l, R_p @ T_l + T_p
            else:
                G_R[i], G_T[i] = R_l, T_l
        return G_R[i], G_T[i]

    for i in range(nh):
        glob(i)
    R_all, T_all = np.array(G_R), np.array(G_T)
    out = np.zeros_like(mod.vertices)
    for k in range(4):
        idx = mod.pesos_indice[:, k]
        ok = idx >= 0
        Ri, Ti = R_all[idx[ok]], T_all[idx[ok]]
        out[ok] += mod.pesos[ok, k, None] * (np.einsum("nij,nj->ni", Ri, mod.vertices[ok]) + Ti)
    return out
