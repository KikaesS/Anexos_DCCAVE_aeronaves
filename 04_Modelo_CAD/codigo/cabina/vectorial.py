"""Dibujo vectorial de plantas y secciones a partir de la geometría exportada de Blender.

render_propuesta_blender.py exporta en geometria.npz los triángulos y las aristas vivas
de la piel, los muros y el mobiliario en coordenadas de mundo. Este módulo proyecta esa
geometría sobre el plano de cada vista ortogonal y obtiene, por objeto:

- el contorno (unión de los triángulos proyectados, como polígono de shapely);
- las aristas vivas visibles desde la cámara (cara contigua orientada hacia ella);
- la línea de corte con el plano de la vista.

La ocultación entre objetos se resuelve por orden de pintor: los objetos se devuelven del
más lejano al más cercano y se dibujan con relleno opaco. Es una aproximación de dibujo
arquitectónico, suficiente a las escalas de las láminas (1:100 a 1:300).

Convenio de mundo: x hacia proa, y hacia babor, z hacia arriba. Estación s = x_proa - x.
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely

from piezas_lamina import PATRON_OMITIR, omitir
from shapely.geometry import MultiPolygon, Polygon

RAIZ = _RP("")
RENDER = RAIZ / "03_Resultados" / "cabina" / "propuesta" / "render"

LONG_ARISTA_MIN = 0.03        # m; aristas más cortas no se aprecian a la escala de lámina
AREA_TRI_MIN = 1e-7           # m²; triángulos de canto (degenerados en la proyección)
TOL_SIMPLIFICAR = 0.012       # m; detalle menor que 0.05 mm en lámina
HUECO_MIN = 0.02              # m²; huecos interiores menores se rellenan
PIEZA_MIN = 0.004             # m²; fragmentos sueltos menores se descartan
CIERRE_MUEBLE = 0.03          # m; une las partes de un mueble en una sola silueta
CIERRE_ESCALERA = 0.15        # m; une los peldaños de escalas y escaleras
RECTANGULARIDAD_CONJUNTO = 0.60  # para piezas de varias partes
RECTANGULARIDAD = 0.80        # silueta / rectángulo envolvente para dibujar el rectángulo
ESCALON_PANEL = 0.08          # m; escalones de panel que se alisan en planta
CIERRE_MURO = 0.2             # m; une los tramos de panel lateral entre ventanas
TOL_MUEBLE = 0.02             # m; simplificación de la silueta de los muebles
ESBELTEZ_POCHE = 0.08         # m; área/perímetro máximo de una sección de muro


@dataclass(frozen=True)
class Vista:
    """Vista ortogonal: ejes de imagen (derecha, arriba), dirección de mirada y corte.

    Las coordenadas de vista son u = derecha·p + u0 y v = arriba·p + v0. La profundidad
    es w = mirada·p; se dibuja lo que queda más allá del plano de corte (w > w_corte) y
    más acá de w_max.
    """

    nombre: str
    derecha: tuple[float, float, float]
    arriba: tuple[float, float, float]
    mirada: tuple[float, float, float]
    w_corte: float
    w_max: float = np.inf
    u0: float = 0.0
    v0: float = 0.0
    limites: tuple[float, float, float, float] = (-np.inf, np.inf, -np.inf, np.inf)
    cubiertas: tuple[str, ...] = ("piel", "superior", "principal", "inferior")
    excluir_cat: tuple[str, ...] = ()


@dataclass
class ObjetoVista:
    nombre: str
    cat: str
    cubierta: str
    profundidad: float
    contorno: Polygon | MultiPolygon | None
    aristas: np.ndarray                      # (k, 2, 2)
    corte: np.ndarray = field(default_factory=lambda: np.zeros((0, 2, 2)))


@lru_cache(maxsize=1)
def geometria() -> tuple[dict[str, np.ndarray], list[dict], float]:
    g = np.load(RENDER / "geometria.npz")
    meta = json.loads((RENDER / "geometria.json").read_text(encoding="utf-8"))
    datos = {k: g[k] for k in g.files}
    return datos, meta["objetos"], float(meta["x_proa_mundo"])


def _base(v: Vista) -> np.ndarray:
    return np.array([v.derecha, v.arriba, v.mirada], dtype=float)


def _interseccion_plano(p: np.ndarray, w: np.ndarray, w0: float) -> np.ndarray:
    """Segmentos de corte de los triángulos p (m, 3, 3) cuya profundidad w (m, 3) cruza w0."""
    dt = w - w0
    cruza = (dt.min(axis=1) < 0) & (dt.max(axis=1) > 0)
    p, dt = p[cruza], dt[cruza]
    if len(p) == 0:
        return np.zeros((0, 2, 3))
    puntos, mascaras = [], []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        da, db = dt[:, a], dt[:, b]
        m = (da * db) < 0
        t = np.where(m, da / np.where(m, da - db, 1.0), 0.0)
        puntos.append(p[:, a] + t[:, None] * (p[:, b] - p[:, a]))
        mascaras.append(m)
    pts = np.stack(puntos, axis=1)            # (m, 3, 3)
    msk = np.stack(mascaras, axis=1)          # (m, 3)
    orden = np.argsort(~msk, axis=1, kind="stable")[:, :2]
    ok = msk.sum(axis=1) >= 2
    seg = np.take_along_axis(pts, orden[:, :, None], axis=1)
    return seg[ok]


def recortar_triangulos(q: np.ndarray, w0: float) -> tuple[np.ndarray, np.ndarray]:
    """Parte de los triángulos q (m, 3, 3) en (u, v, w) que queda más allá de w = w0.

    Los triángulos que cruzan el plano se recortan: con un vértice más allá queda un
    triángulo y con dos, un cuadrilátero partido en dos triángulos. Devuelve los
    triángulos resultantes y el índice del triángulo original de cada uno.
    """
    detras = q[..., 2] > w0
    n = detras.sum(axis=1)
    enteros = np.flatnonzero(n == 3)
    salida, origen = [q[enteros]], [enteros]

    def punto(a, b):
        t = (w0 - a[:, 2]) / np.where(b[:, 2] != a[:, 2], b[:, 2] - a[:, 2], 1.0)
        return a + t[:, None] * (b - a)

    # Un vértice más allá: A es ese vértice
    i1 = np.flatnonzero(n == 1)
    if len(i1):
        k = np.argmax(detras[i1], axis=1)
        a = q[i1, k]
        b = q[i1, (k + 1) % 3]
        c = q[i1, (k + 2) % 3]
        salida.append(np.stack([a, punto(a, b), punto(a, c)], axis=1))
        origen.append(i1)
    # Dos vértices más allá: C es el que queda delante
    i2 = np.flatnonzero(n == 2)
    if len(i2):
        k = np.argmin(detras[i2], axis=1)
        c = q[i2, k]
        a = q[i2, (k + 1) % 3]
        b = q[i2, (k + 2) % 3]
        pb, pa = punto(b, c), punto(a, c)
        salida += [np.stack([a, b, pb], axis=1), np.stack([a, pb, pa], axis=1)]
        origen += [i2, i2]
    return np.concatenate(salida), np.concatenate(origen)


def _contorno(tri_uv: np.ndarray, frente: np.ndarray | None = None
              ) -> Polygon | MultiPolygon | None:
    a = tri_uv if frente is None or not frente.any() else tri_uv[frente]
    area = 0.5 * np.abs((a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1])
                        - (a[:, 2, 0] - a[:, 0, 0]) * (a[:, 1, 1] - a[:, 0, 1]))
    a = a[area > AREA_TRI_MIN]
    if len(a) == 0:
        return None
    anillos = np.concatenate([a, a[:, :1]], axis=1)
    polys = shapely.polygons(anillos)
    union = shapely.union_all(polys, grid_size=1e-4)
    union = union.buffer(0.003, join_style="mitre").buffer(-0.003, join_style="mitre")
    union = _limpiar(union.simplify(TOL_SIMPLIFICAR))
    return None if union is None or union.is_empty else union


SILUETA = ("mueble", "escalera", "puerta")


def silueta(geom, cierre: float = CIERRE_MUEBLE, rectangulos: bool = True
            ) -> Polygon | MultiPolygon | None:
    """Contorno exterior único de una pieza: partes unidas, sin huecos ni líneas internas."""
    g = geom.buffer(cierre, join_style="mitre").buffer(-cierre, join_style="mitre")
    partes = [Polygon(p.exterior) for p in shapely.get_parts(g)
              if isinstance(p, Polygon) and p.area >= PIEZA_MIN]
    if not partes:
        return None
    if not rectangulos:
        return _limpiar(shapely.union_all(partes).simplify(TOL_MUEBLE))
    todo = shapely.union_all(partes)
    rect = todo.minimum_rotated_rectangle
    if todo.area >= RECTANGULARIDAD_CONJUNTO * rect.area:
        return _limpiar(rect)      # pieza compuesta (cocinas, bastidores): un solo bloque
    resultado = []
    for p in partes:
        # Piezas casi rectangulares (monumentos, camas, mesas): su rectángulo envolvente
        r = p.minimum_rotated_rectangle
        resultado.append(r if p.area >= RECTANGULARIDAD * r.area else p)
    return _limpiar(shapely.union_all(resultado).simplify(TOL_MUEBLE))


def es_planta(v: "Vista") -> bool:
    return tuple(v.mirada) == (0, 0, -1)


def contorno_cerrado(segmentos: np.ndarray, hueco: float = 0.3
                     ) -> Polygon | MultiPolygon | None:
    """Recinto encerrado por los segmentos de corte (sección completa de la piel).

    Los tramos se engrosan hueco (m) para salvar las juntas entre el fuselaje y las
    puertas y los huecos de ventana. Si el contorno sigue abierto, devuelve None.
    """
    if len(segmentos) == 0:
        return None
    banda = shapely.union_all(shapely.linestrings(segmentos)).buffer(hueco)
    recintos = []
    for p in shapely.get_parts(banda):
        if not isinstance(p, Polygon) or not p.interiors:
            continue
        interior = max((Polygon(h) for h in p.interiors), key=lambda h: h.area)
        lleno = Polygon(p.exterior)
        # Contorno cerrado: el hueco interior ocupa casi todo el recinto
        if interior.area > 0.5 * lleno.area and lleno.area > 1.0:
            recintos.append(lleno.buffer(-hueco, join_style="mitre"))
    if not recintos:
        return None
    # Apertura ligera: quita los resaltes de las juntas entre fuselaje y puertas
    u = shapely.union_all(recintos)
    u = u.buffer(-0.2, join_style="mitre").buffer(0.2, join_style="mitre")
    # Cierre: quita las muescas hacia dentro que dejan las juntas de las puertas
    u = u.buffer(0.15, join_style="mitre").buffer(-0.15, join_style="mitre")
    return sin_huecos(u)


def envolvente_longitudinal(geom, paso: float = 0.1) -> Polygon | None:
    """Silueta llena entre los extremos laterales de geom en cada estación u.

    Rellena los recortes de la piel (pozos y puertas del tren, ventanas) que, vistos en
    planta, dejarían huecos blancos dentro del contorno del fuselaje.
    """
    if geom is None or geom.is_empty:
        return None
    u0, _, u1, _ = geom.bounds
    arriba, abajo = [], []
    for u in np.arange(u0, u1 + paso, paso):
        corte = geom.intersection(shapely.LineString([(u, -100), (u, 100)]))
        if corte.is_empty:
            continue
        _, v0, _, v1 = corte.bounds
        arriba.append((u, v1))
        abajo.append((u, v0))
    if len(arriba) < 2:
        return None
    return Polygon(arriba + abajo[::-1]).buffer(0)


def interior_corte(segmentos: np.ndarray, hueco: float = 0.6
                   ) -> Polygon | None:
    """Recinto interior que encierran los segmentos de corte, salvando huecos de puerta."""
    if len(segmentos) == 0:
        return None
    banda = shapely.union_all(shapely.linestrings(segmentos)).buffer(hueco)
    huecos = [Polygon(h) for p in shapely.get_parts(banda) if isinstance(p, Polygon)
              for h in p.interiors]
    if not huecos:
        return None
    interior = max(huecos, key=lambda h: h.area).buffer(hueco, join_style="mitre")
    # Apertura: quita los entrantes de las puertas de salida (hasta 1.2 m de ancho).
    # Cierre: quita los escalones entre tramos de panel lateral.
    interior = interior.buffer(-0.6, join_style="mitre").buffer(0.6, join_style="mitre")
    interior = interior.buffer(0.2, join_style="mitre").buffer(-0.2, join_style="mitre")
    # Simplificación: los paneles del CAD bajan en escalones de hasta 7 cm al estrecharse
    # el fuselaje; el contorno de lámina sigue la línea media sin escalones
    interior = interior.simplify(ESCALON_PANEL)
    partes = [q for q in shapely.get_parts(interior) if isinstance(q, Polygon)]
    return max(partes, key=lambda q: q.area) if partes else None


def poche_piel(segmentos: np.ndarray, grosor: float = 0.04
               ) -> Polygon | MultiPolygon | None:
    """Corte de la piel como una banda de grosor constante sobre su contorno exterior.

    Sustituye al poché por piezas, que dobla la línea donde el fuselaje y las puertas de
    carga o del tren se solapan.
    """
    recinto = contorno_cerrado(segmentos)
    if recinto is None:
        return None
    anillos = shapely.union_all([p.exterior for p in shapely.get_parts(recinto)])
    return anillos.buffer(0.5 * grosor, join_style="mitre")


def sin_huecos(geom) -> Polygon | MultiPolygon | None:
    partes = [Polygon(p.exterior) for p in shapely.get_parts(geom) if isinstance(p, Polygon)]
    return shapely.union_all(partes) if partes else None


def _limpiar(geom):
    """Contorno de lámina: sin huecos pequeños ni fragmentos sueltos."""
    partes = []
    for p in shapely.get_parts(geom):
        if not isinstance(p, Polygon) or p.area < PIEZA_MIN:
            continue
        huecos = [h for h in p.interiors if Polygon(h).area >= HUECO_MIN]
        partes.append(Polygon(p.exterior, huecos))
    if not partes:
        return None
    return partes[0] if len(partes) == 1 else MultiPolygon(partes)


def proyectar(v: Vista, con_contorno: bool = True) -> list[ObjetoVista]:
    """Objetos visibles en la vista, ordenados del más lejano al más cercano."""
    g, objetos, _ = geometria()
    B = _base(v)
    off = np.array([v.u0, v.v0, 0.0])
    tri_all = g["tri"].astype(float)
    ari_all = g["ari"].astype(float)
    umin, umax, vmin, vmax = v.limites

    # Filtro global de triángulos por profundidad y encuadre
    q = tri_all @ B.T + off                     # (N, 3, 3): u, v, w
    w = q[..., 2]
    vis = (w.max(axis=1) > v.w_corte) & (w.min(axis=1) < v.w_max)
    vis &= (q[..., 0].max(axis=1) > umin) & (q[..., 0].min(axis=1) < umax)
    vis &= (q[..., 1].max(axis=1) > vmin) & (q[..., 1].min(axis=1) < vmax)

    qa = ari_all @ B.T + off                    # (M, 2, 3)
    na = g["ari_n"].astype(float) @ B[2]        # (M, 2): normal · mirada
    frente = (na < -1e-3).any(axis=1)

    resultado: list[ObjetoVista] = []
    tri_obj, ari_obj = g["tri_obj"], g["ari_obj"]
    orden_t = np.argsort(tri_obj, kind="stable")
    cortes_t = np.searchsorted(tri_obj[orden_t], np.arange(len(objetos) + 1))
    orden_a = np.argsort(ari_obj, kind="stable")
    cortes_a = np.searchsorted(ari_obj[orden_a], np.arange(len(objetos) + 1))

    for i, ob in enumerate(objetos):
        if (ob["cubierta"] not in v.cubiertas or ob["cat"] in v.excluir_cat
                or omitir(ob["nombre"])):
            continue
        it = orden_t[cortes_t[i]:cortes_t[i + 1]]
        it = it[vis[it]]
        if len(it) == 0:
            continue
        qt = q[it]
        # Corte con el plano de la vista
        corte = _interseccion_plano(qt, qt[..., 2], v.w_corte)[..., :2]
        # Contorno de lo que queda más allá del plano
        n_w = np.cross(qt[:, 1] - qt[:, 0], qt[:, 2] - qt[:, 0])[:, 2]
        # Base de vista dextrógira: cara hacia la cámara si su normal tiene w < 0
        sentido = np.sign(np.linalg.det(B))
        # La piel se ve desde dentro (caras de espaldas): se usan todos sus triángulos
        frente_t = None if ob["cat"] == "piel" else sentido * n_w < 0
        # Solo la parte de cada triángulo más allá del plano: sin escalones en el contorno
        qc, ic = recortar_triangulos(qt, v.w_corte)
        contorno = (_contorno(qc[..., :2], None if frente_t is None else frente_t[ic])
                    if con_contorno else None)
        if es_planta(v) and ob["cat"] == "muro" and "Sidewall" in ob["nombre"]:
            contorno = None        # en planta, el panel lateral se representa por su corte
        if contorno is not None and ob["cat"] in SILUETA:
            # Escalas y escaleras: peldaños unidos en una sola pieza
            escalera = ob["cat"] == "escalera"
            contorno = silueta(contorno, CIERRE_ESCALERA if escalera else CIERRE_MUEBLE,
                               rectangulos=not escalera)
        elif contorno is not None and ob["cat"] == "muro":
            # Huecos y tramos entre ventanas: no son distribución
            contorno = sin_huecos(contorno.buffer(CIERRE_MURO, join_style="mitre")
                                  .buffer(-CIERRE_MURO, join_style="mitre"))
        prof = float(np.clip(qt[..., 2], v.w_corte, None).min())
        # Aristas vivas visibles, recortadas por el plano de corte
        ia = orden_a[cortes_a[i]:cortes_a[i + 1]]
        ia = ia[frente[ia]]
        e = qa[ia]
        if len(e):
            we = e[..., 2]
            dentro = (we.max(axis=1) > v.w_corte) & (we.min(axis=1) < v.w_max)
            e = e[dentro]
            we = e[..., 2]
            delante = we < v.w_corte
            parcial = delante.any(axis=1)
            if parcial.any():
                a, b = e[parcial, 0], e[parcial, 1]
                t = (v.w_corte - a[:, 2]) / np.where(b[:, 2] != a[:, 2], b[:, 2] - a[:, 2], 1.0)
                pc = a + t[:, None] * (b - a)
                fa = delante[parcial, 0]
                e[parcial, 0] = np.where(fa[:, None], pc, a)
                e[parcial, 1] = np.where(fa[:, None], b, pc)
            e = e[..., :2]
            largo = np.linalg.norm(e[:, 1] - e[:, 0], axis=1)
            e = e[largo >= LONG_ARISTA_MIN]
        else:
            e = np.zeros((0, 2, 2))
        resultado.append(ObjetoVista(ob["nombre"], ob["cat"], ob["cubierta"], prof,
                                     contorno, e, corte))
    resultado = unir_piel(resultado)
    resultado.sort(key=lambda o: -o.profundidad)
    return resultado


def unir_piel(obs: list[ObjetoVista]) -> list[ObjetoVista]:
    """Funde las piezas de la piel (fuselaje y puertas de carga y del tren) en una sola.

    El fuselaje del modelo tiene recortados los huecos de las puertas, que son objetos
    aparte. Dibujadas por separado, dejan muescas y costuras en el contorno exterior.
    """
    piel = [o for o in obs if o.cat == "piel"]
    if len(piel) < 2:
        return obs
    contornos = [o.contorno for o in piel if o.contorno is not None]
    contorno = None
    if contornos:
        u = shapely.union_all(contornos, grid_size=1e-4)
        # Cierre y apertura: sin muescas ni resaltes en las juntas con las puertas
        u = u.buffer(0.2, join_style="mitre").buffer(-0.2, join_style="mitre")
        u = u.buffer(-0.2, join_style="mitre").buffer(0.2, join_style="mitre")
        contorno = _limpiar(u)
    cortes = [o.corte for o in piel if len(o.corte)]
    corte = np.concatenate(cortes) if cortes else np.zeros((0, 2, 2))
    aristas = [o.aristas for o in piel if len(o.aristas)]
    unida = ObjetoVista("piel", "piel", "piel", max(o.profundidad for o in piel), contorno,
                        np.concatenate(aristas) if aristas else np.zeros((0, 2, 2)), corte)
    return [o for o in obs if o.cat != "piel"] + [unida]


def proyectar_cache(v: Vista) -> list[ObjetoVista]:
    """proyectar() con caché en disco, invalidada si cambia geometria.npz o la vista."""
    import hashlib
    import pickle

    firma = hashlib.sha1(repr((v, (RENDER / "geometria.npz").stat().st_mtime_ns,
                               LONG_ARISTA_MIN, TOL_SIMPLIFICAR, HUECO_MIN,
                               PIEZA_MIN, CIERRE_MUEBLE, TOL_MUEBLE, CIERRE_MURO,
                               PATRON_OMITIR.pattern, "piel unida 2", "recorte", "escaleras sin rectangulo", RECTANGULARIDAD, RECTANGULARIDAD_CONJUNTO, CIERRE_ESCALERA)).encode()).hexdigest()[:12]
    ruta = RENDER / "cache" / f"{v.nombre}_{firma}.pkl"
    if ruta.exists():
        return pickle.loads(ruta.read_bytes())
    obs = proyectar(v)
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_bytes(pickle.dumps(obs))
    return obs


def poligonos_corte(segmentos: np.ndarray, cierre: float = 0.0
                    ) -> Polygon | MultiPolygon | None:
    """Une los segmentos de corte en polígonos cerrados (poché de muros).

    cierre: cierre morfológico (m) que une tramos separados por huecos menores que el
    doble de su valor, como las ventanas cortadas en planta.
    """
    if len(segmentos) == 0:
        return None
    lineas = shapely.linestrings(segmentos)
    red = shapely.union_all(lineas, grid_size=1e-4)
    polys = shapely.polygonize(shapely.get_parts(red))
    # Solo secciones delgadas (muros, paneles): descarta los recintos que encierran
    partes = [p for p in shapely.get_parts(polys)
              if p.area > 1e-5 and p.area / max(p.length, 1e-9) < ESBELTEZ_POCHE]
    if cierre > 0:
        # Tramos abiertos del corte (paneles, piel): banda alrededor de cada tramo
        partes.append(shapely.union_all(lineas).buffer(0.015))
    if not partes:
        return None
    u = shapely.union_all(partes)
    if cierre > 0:
        # La erosión recorta los extremos de los tramos abiertos: se conserva el original
        # Las esquinas redondeadas de la banda impiden el puente en ingletes: se simplifican
        base = u.simplify(0.02)
        u = u.union(base.buffer(cierre, join_style="mitre")
                    .buffer(-cierre, join_style="mitre"))
    # La unión puede dejar restos lineales (GeometryCollection): solo polígonos
    poligonos = [p for p in shapely.get_parts(u) if isinstance(p, Polygon) and not p.is_empty]
    if not poligonos:
        return None
    return poligonos[0] if len(poligonos) == 1 else MultiPolygon(poligonos)


# ---------------------------------------------------------------------------
# Vistas de las láminas
# ---------------------------------------------------------------------------
Z_CORTE = {"superior": 4.20, "principal": 1.75, "inferior": -0.45}


def vista_planta(cub: str) -> Vista:
    _, _, xp = geometria()
    return Vista(f"planta_{cub}", derecha=(-1, 0, 0), arriba=(0, -1, 0), mirada=(0, 0, -1),
                 w_corte=-Z_CORTE[cub], u0=xp, cubiertas=("piel", cub),
                 excluir_cat=("techo",))


def vista_longitudinal(y_corte: float = 0.05) -> Vista:
    _, _, xp = geometria()
    return Vista("seccion_longitudinal", derecha=(-1, 0, 0), arriba=(0, 0, 1),
                 mirada=(0, -1, 0), w_corte=-y_corte, u0=xp)


def vista_transversal(nombre: str, x_corte: float, fondo: float = 3.0) -> Vista:
    return Vista(nombre, derecha=(0, 1, 0), arriba=(0, 0, 1), mirada=(-1, 0, 0),
                 w_corte=-x_corte, w_max=-x_corte + fondo)
