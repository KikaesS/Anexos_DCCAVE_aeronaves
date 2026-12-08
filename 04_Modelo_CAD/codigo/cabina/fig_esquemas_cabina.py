"""Esquemas de la distribución de cabina propuesta (borrador, fuera de la memoria).

Genera en 04_Modelo_CAD/resultados/cabina/:
- esquema_cubiertas.svg / .png: planta de las cubiertas superior, principal e inferior;
- seccion_estado_mayor.svg / .png: sección transversal en el área de estado mayor;
- zonas_cabina.csv: zonas, superficies, plazas, usos en MD-1 y MD-2 y requisitos.

Uso:
    python 04_Modelo_CAD/codigo/cabina/fig_esquemas_cabina.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Ellipse, Patch, Polygon, Rectangle  # noqa: E402

sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import distribucion as d  # noqa: E402
from estilo import GRIS, GRIS_CLARO, GRIS_OSCURO, PROJECT_ROOT, aplicar_estilo  # noqa: E402

SALIDA = PROJECT_ROOT / "03_Resultados" / "cabina"
X_RECEPTACULO_M = 3.5  # estación del receptáculo UARRSI, m desde el morro

# Contorno del contenedor AKE del informe de montaje del CAD; valores de reserva iguales
INFORME_CAD = PROJECT_ROOT / "07_CAD" / "interior" / "informe_montaje_af1.json"
AKE = {"base_m": 1.562, "anchura_m": 2.007, "altura_m": 1.626,
       "altura_chaflan_m_hipotesis": 0.66}
if INFORME_CAD.exists():
    AKE.update(json.loads(INFORME_CAD.read_text(encoding="utf-8"))
               .get("contenedores_bodega_trasera", {}))

COLORES = {
    d.Area.EJECUTIVA: "#9fd27a",
    d.Area.CONFERENCIAS: "#cde9b5",
    d.Area.ESTADO_MAYOR: "#7fb3d5",
    d.Area.COMUNICACIONES: "#a9cce3",
    d.Area.MEDICA: "#f5b7b1",
    d.Area.SEGURIDAD: "#f9e79f",
    d.Area.PRENSA: "#d7bde2",
    d.Area.DESCANSO: "#fad7a0",
    d.Area.VUELO: "#bfbfbf",
    d.Area.SERVICIO: "#e5e5e5",
    d.Area.PUERTA: "#ffffff",
    d.Area.EQUIPOS: "#85c1a9",
    d.Area.CARGA: "#d5dbdb",
    d.Area.NO_UTIL: "#f2f2f2",
}

ETIQUETAS_CORTAS = {
    "Suite presidencial": "Suite\npresidencial",
    "Despacho presidencial": "Despacho",
    "Sala de conferencias": "Conferencias",
    "Escalera y cocina delantera": "Esc.\ncoc.",
    "Estado mayor": "Estado mayor",
    "Suite médica": "Suite\nmédica",
    "Seguridad": "Seguridad\n(USSS)",
    "Cocina central y aseos": "Coc.\naseos",
    "Descanso de relevo": "Descanso\nde relevo",
    "Prensa y acompañantes": "Prensa",
    "Cocina trasera y almacén": "Coc.\nalmacén",
    "Cabina de vuelo": "Vuelo",
    "Descanso de tripulación de vuelo": "Lit.",
    "Centro de comunicaciones": "Centro de comunicaciones",
    "Escalera": "Esc.",
    "Escalera integrada delantera": "Escalera\nintegrada",
    "Bodega delantera: equipos C3": "Equipos C3 y aviónica\n(protección HEMP)",
    "Caja central del ala": "Caja central\ndel ala",
    "Pozos del tren principal": "Tren\nprincipal",
    "Bodega trasera: equipaje y 72 h": "Equipaje y\nsuministros 72 h",
    "Granel: cargador y escalera trasera": "Cargador de equipaje\ny escalera trasera",
}


def _contorno(cubierta: d.Cubierta) -> np.ndarray:
    x0, x1 = d.LIMITES_CUBIERTA[cubierta]
    x = np.linspace(x0, x1, 300)
    h = d.semiancho(cubierta, x)
    if cubierta is d.Cubierta.PRINCIPAL:
        h[0] = 0.0
    sup = np.column_stack([x, h])
    inf = np.column_stack([x[::-1], -h[::-1]])
    return np.vstack([sup, inf])


def _texto_zona(z: d.Zona) -> str:
    t = ETIQUETAS_CORTAS.get(z.nombre, z.nombre)
    if z.area is d.Area.PUERTA:
        return ""
    extra = []
    if z.total_plazas:
        extra.append(f"{z.total_plazas} pl.")
    if z.literas:
        extra.append(f"{z.literas} lit.")
    return t + ("\n" + ", ".join(extra) if extra else "")


def _dibujar_cubierta(ax: plt.Axes, cubierta: d.Cubierta, titulo: str) -> None:
    poly = Polygon(_contorno(cubierta), closed=True, fc="none", ec=GRIS_OSCURO, lw=0.9, zorder=5)
    ax.add_patch(poly)
    hmax = 3.4
    for z in d.zonas_de(cubierta):
        r = Rectangle((z.x0, -hmax), z.longitud, 2 * hmax, fc=COLORES[z.area],
                      ec=GRIS, lw=0.4, zorder=1)
        r.set_clip_path(poly)
        ax.add_patch(r)
        xm = 0.5 * (z.x0 + z.x1)
        fs = 6.0 if z.longitud > 2.0 else 5.0
        ax.text(xm, 0.0, _texto_zona(z), ha="center", va="center", fontsize=fs,
                color="black", zorder=6, linespacing=1.05)

    if cubierta is d.Cubierta.PRINCIPAL:
        # Doble pasillo lateral continuo entre la puerta 1 y la puerta 5
        x = np.linspace(*d.X_PASILLOS, 300)
        h = d.semiancho(cubierta, x)
        for s in (1, -1):
            banda = np.vstack([np.column_stack([x, s * h]),
                               np.column_stack([x[::-1], s * (h[::-1] - d.ANCHO_PASILLO_M)])])
            p = Polygon(banda, closed=True, fc="#fbfbfb", ec=GRIS, lw=0.3, hatch="....",
                        zorder=3)
            ax.add_patch(p)
        for i, xd in enumerate(d.PUERTAS_PRINCIPAL_M):
            yd = float(d.semiancho(cubierta, xd))
            for s in (1, -1):
                ax.add_patch(Rectangle((xd - 0.53, s * yd - (0.12 if s > 0 else -0.12) - 0.06),
                                       1.07, 0.12, fc=GRIS_OSCURO, ec="none", zorder=7))
            ax.text(xd, -3.75, f"P{i + 1}\n{xd:.1f} m", ha="center", va="top", fontsize=5.5,
                    color=GRIS_OSCURO)
        # Módulo de literas sobre la cabina trasera (proyección)
        ax.add_patch(Rectangle((48.5, -1.6), 5.8, 3.2, fc="none", ec=GRIS_OSCURO, lw=0.7,
                               ls=(0, (3, 2)), zorder=6))
        ax.text(51.4, 1.75, "Módulo de 12 literas sobre techo", ha="center", va="bottom",
                fontsize=5.0, color=GRIS_OSCURO, zorder=8)

    if cubierta is d.Cubierta.SUPERIOR:
        # Receptáculo en la joroba del morro, por delante de la cabina de vuelo (misma
        # posición que verificacion_md2/md2_final.py, como en el E-4B y el VC-25A).
        ax.add_patch(Rectangle((X_RECEPTACULO_M - 0.4, -0.35), 0.8, 0.7, fc="none",
                               ec="#b03a2e", lw=0.8, ls=(0, (2, 1.5)), zorder=7))
        ax.text(X_RECEPTACULO_M, 2.0, "Receptáculo UARRSI (techo)", ha="center", va="bottom",
                fontsize=5.0, color="#b03a2e")

    ax.text(-0.5, 0.0, titulo, ha="right", va="center", fontsize=8, rotation=90)
    ax.set_xlim(-1.5, 67.5)
    ax.set_ylim(-4.3, 4.0)
    ax.set_aspect("equal")
    ax.axis("off")


def figura_cubiertas() -> plt.Figure:
    fig, axs = plt.subplots(3, 1, figsize=(16, 5.4), gridspec_kw={"hspace": 0.0})
    fig.subplots_adjust(top=0.94, bottom=0.08, left=0.02, right=0.99)
    _dibujar_cubierta(axs[0], d.Cubierta.SUPERIOR, "Superior")
    _dibujar_cubierta(axs[1], d.Cubierta.PRINCIPAL, "Principal")
    _dibujar_cubierta(axs[2], d.Cubierta.INFERIOR, "Inferior")

    # Escala longitudinal
    ax = axs[2]
    for xm in range(0, 70, 10):
        ax.plot([xm, xm], [-3.9, -3.7], color=GRIS_OSCURO, lw=0.6)
        ax.text(xm, -4.0, f"{xm}", ha="center", va="top", fontsize=6)
    ax.plot([0, 66], [-3.8, -3.8], color=GRIS_OSCURO, lw=0.6)
    ax.text(67.0, -4.0, "x (m)", ha="left", va="top", fontsize=6)

    areas = [a for a in COLORES if a not in (d.Area.PUERTA,)]
    handles = [Patch(fc=COLORES[a], ec=GRIS, lw=0.4, label=a.value) for a in areas]
    handles.append(Patch(fc="#fbfbfb", ec=GRIS, hatch="....", lw=0.4,
                         label=f"Pasillo lateral ({d.ANCHO_PASILLO_M:.2f} m)"))
    fig.legend(handles=handles, loc="lower center", ncol=8, fontsize=6.5,
               bbox_to_anchor=(0.5, 0.0))
    pg = d.plazas_por_grupo()
    resumen = "  ·  ".join(f"{k}: {v}/{d.OCUPACION_REQUERIDA[k]}" for k, v in pg.items())
    fig.text(0.5, 0.97,f"Plazas certificadas {sum(pg.values())}/{d.OCUPACION_TOTAL}  ·  "
             + resumen, ha="center", fontsize=7.5, color=GRIS_OSCURO)
    return fig


def figura_seccion() -> plt.Figure:
    """Sección esquemática en x = 29 m (estado mayor), mirando hacia popa."""
    fig, ax = plt.subplots(figsize=(5.2, 5.6))
    a_ext, b_ext = d.ANCHO_EXTERIOR_M / 2, 3.65
    a_int, b_int = a_ext - 0.13, b_ext - 0.13
    ax.add_patch(Ellipse((0, 0), 2 * a_ext, 2 * b_ext, fc="none", ec=GRIS_OSCURO, lw=1.0))
    ax.add_patch(Ellipse((0, 0), 2 * a_int, 2 * b_int, fc="none", ec=GRIS, lw=0.5))

    def y_suelo(semiancho: float) -> float:
        return -b_int * np.sqrt(1 - (semiancho / a_int) ** 2)

    # El suelo llega a la piel interior; la anchura útil la limita el panel lateral
    sw = d.SEMIANCHO_SUELO_M
    yf = y_suelo(sw)
    ax.plot([-sw, sw], [yf, yf], color=GRIS_OSCURO, lw=1.2)
    for s in (1, -1):
        ax.plot([s * d.SEMIANCHO_CABINA_M] * 2, [yf, yf + 2.0], color=GRIS_OSCURO, lw=1.0)
    ax.plot([-2.6, 2.6], [yf + d.ALTURA_LIBRE_M] * 2, color=GRIS, lw=0.6, ls="--")
    # Pasillos laterales
    for s in (1, -1):
        x0 = s * d.SEMIANCHO_CABINA_M - (d.ANCHO_PASILLO_M if s > 0 else 0)
        ax.add_patch(Rectangle((x0, yf), d.ANCHO_PASILLO_M, 2.0, fc="#fbfbfb", ec=GRIS,
                               hatch="....", lw=0.4))
    # Mamparos de pasillo y consolas espalda con espalda
    for s in (1, -1):
        xm = s * (d.SEMIANCHO_CABINA_M - d.ANCHO_PASILLO_M)
        ax.plot([xm, xm], [yf, yf + 1.9], color=GRIS_OSCURO, lw=0.8)
        ax.add_patch(Rectangle((s * 1.95 - 0.35, yf), 0.7, 1.2, fc=COLORES[d.Area.ESTADO_MAYOR],
                               ec=GRIS_OSCURO, lw=0.5))
        ax.add_patch(Rectangle((s * 0.95 - 0.25, yf), 0.5, 0.95, fc="white",
                               ec=GRIS_OSCURO, lw=0.5))
    ax.add_patch(Rectangle((-0.2, yf), 0.4, 1.6, fc=GRIS_CLARO, ec=GRIS_OSCURO, lw=0.5))
    ax.text(0, yf + 1.75, "Pantallas", ha="center", fontsize=6)
    ax.text(1.95, yf + 1.3, "Consola", ha="center", fontsize=6)
    ax.text(-1.95, yf + 1.3, "Consola", ha="center", fontsize=6)
    # Cubierta inferior: contenedor AKE (LD-3), con las cotas del CAD: base 1.562 m,
    # anchura total 2.007 m, altura 1.626 m; chaflán de 0.66 m (hipótesis del CAD)
    yb = -b_int + 0.25
    base, ancho, alto, chaflan = AKE["base_m"], AKE["anchura_m"], AKE["altura_m"], \
        AKE["altura_chaflan_m_hipotesis"]
    x0 = -0.5 * base
    ld = np.array([[x0, yb], [x0 + base, yb], [x0 + ancho, yb + chaflan],
                   [x0 + ancho, yb + alto], [x0, yb + alto]])
    ax.add_patch(Polygon(ld, closed=True, fc=COLORES[d.Area.EQUIPOS], ec=GRIS_OSCURO, lw=0.5))
    ax.text(x0 + 0.5 * ancho, yb + 0.5 * alto, "AKE", ha="center", va="center", fontsize=6)

    # Cotas
    def cota_h(x0, x1, y, txt):
        ax.annotate("", (x0, y), (x1, y), arrowprops=dict(arrowstyle="<->", lw=0.5))
        ax.text(0.5 * (x0 + x1), y + 0.06, txt, ha="center", va="bottom", fontsize=6)

    cota_h(-a_ext, a_ext, -b_ext - 0.35, f"{d.ANCHO_EXTERIOR_M:.2f} m (exterior)")
    cota_h(-d.SEMIANCHO_CABINA_M, d.SEMIANCHO_CABINA_M, yf - 0.40,
           f"{2 * d.SEMIANCHO_CABINA_M:.2f} m útiles entre paneles (RF-09: ≥ 5.5 m)")
    cota_h(d.SEMIANCHO_CABINA_M - d.ANCHO_PASILLO_M, d.SEMIANCHO_CABINA_M, yf + 2.05,
           f"{d.ANCHO_PASILLO_M:.2f}")
    cota_h(-d.SEMIANCHO_CABINA_M, -d.SEMIANCHO_CABINA_M + d.ANCHO_PASILLO_M, yf + 2.05,
           f"{d.ANCHO_PASILLO_M:.2f}")
    ax.annotate("", (-1.45, yf), (-1.45, yf + d.ALTURA_LIBRE_M),
                arrowprops=dict(arrowstyle="<->", lw=0.5))
    ax.text(-1.40, yf + d.ALTURA_LIBRE_M + 0.08, f"{d.ALTURA_LIBRE_M:.2f} m (ACAP)", fontsize=6)

    ax.set_xlim(-3.9, 3.9)
    ax.set_ylim(-4.4, 4.0)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Sección en x = 29 m (estado mayor), mirando a popa", fontsize=8)
    return fig


def escribir_csv(ruta: Path) -> None:
    with ruta.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Cubierta", "Zona", "Área RF-09", "x0 (m)", "x1 (m)", "Superficie (m2)",
                    "Plazas", "Grupos", "Literas", "Uso MD-1", "Uso MD-2", "Requisitos"])
        for z in d.ZONAS:
            grupos = ", ".join(f"{k}: {v}" for k, v in z.plazas.items())
            w.writerow([z.cubierta.value, z.nombre, z.area.value, f"{z.x0:.1f}", f"{z.x1:.1f}",
                        f"{d.superficie(z):.1f}", z.total_plazas, grupos, z.literas,
                        z.uso_md1, z.uso_md2, ", ".join(z.requisitos)])


def main() -> None:
    aplicar_estilo()
    SALIDA.mkdir(parents=True, exist_ok=True)
    for nombre, fig in (("esquema_cubiertas", figura_cubiertas()),
                        ("seccion_estado_mayor", figura_seccion())):
        for ext in ("svg", "png"):
            fig.savefig(SALIDA / f"{nombre}.{ext}", dpi=250)
        plt.close(fig)
    escribir_csv(SALIDA / "zonas_cabina.csv")
    print(f"Esquemas escritos en {SALIDA}")


if __name__ == "__main__":
    main()
