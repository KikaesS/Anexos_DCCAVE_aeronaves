"""Genera el libro final, calcula los escenarios con Excel y dibuja las figuras del capítulo 18.

Salidas:
    08_Economia/modelo/Modelo_Economico_MadeInHeaven.xlsx
    08_Economia/resultados/economia/resultados.json
    01_Memoria/figuras/18_economia/*.svg

Uso:
    python 08_Economia/codigo/economia/resultados.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(_RP("02_Codigo") / "figuras"))
import estilo  # noqa: E402
import excel_com  # noqa: E402
import modelo_excel  # noqa: E402

RES = modelo_excel.RAIZ / "03_Resultados" / "economia" / "resultados.json"

NOMBRES = [
    "prog_total", "prog_av", "rec_av", "interior_av", "area_cabina", "nre_flota", "conting_flota",
    "repuestos_flota", "motores_flota", "form_flota", "celula", "c_estructura", "c_mando", "c_hemp",
    "c_autoprot", "c_energia", "c_embarque", "c_pintura", "interior_m2",
    "consumo_h", "p_comb_t", "cpfh_comb", "cpfh_sost", "cpfh_total", "horas_flota", "personal_total",
    "os_comb", "os_sost", "os_trip", "os_mec", "os_form", "os_seguro", "os_viajes", "os_anual",
    "md1_total", "md1_directo", "md2_total", "md2_comb", "tasas_civil",
    "lcc_const", "lcc_va", "peso_os", "af_os",
]

CASOS = {
    "Nominal": ("Nominal", "Estado (exento)", "Autoseguro federal"),
    "Bajo": ("Bajo", "Estado (exento)", "Autoseguro federal"),
    "Alto": ("Alto", "Estado (exento)", "Autoseguro federal"),
    "Nominal civil": ("Nominal", "Civil equivalente", "Equivalente comercial"),
}


def calcular(ruta: Path) -> dict:
    """Recorre los casos con Excel y devuelve los valores de los nombres definidos."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    xl = win32com.client.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    salida: dict = {}
    try:
        wb = xl.Workbooks.Open(str(ruta.resolve()))
        lee = lambda n: wb.Names(n).RefersToRange.Value  # noqa: E731
        for caso, (esc, reg, seg) in CASOS.items():
            wb.Names("escenario").RefersToRange.Value = esc
            wb.Names("regimen").RefersToRange.Value = reg
            wb.Names("seguro").RefersToRange.Value = seg
            xl.CalculateFull()
            salida[caso] = {n: lee(n) for n in NOMBRES}
            if caso == "Nominal":
                sens = wb.Worksheets("Sensibilidad")
                salida["tornado"] = [(sens.Cells(r, 2).Value, sens.Cells(r, 3).Value, sens.Cells(r, 4).Value)
                                     for r in range(7, 18)]
                salida["tasa_desc"] = [(sens.Cells(r, 6).Value, sens.Cells(r, 7).Value) for r in range(7, 13)]
                cv = wb.Worksheets("Ciclo de vida")
                salida["flujos"] = [[cv.Cells(r, c).Value for c in (3, 5, 6, 7, 8, 13)]
                                    for r in range(12, 48)]
        # Deja el libro en el caso nominal
        wb.Names("escenario").RefersToRange.Value = "Nominal"
        wb.Names("regimen").RefersToRange.Value = "Estado (exento)"
        wb.Names("seguro").RefersToRange.Value = "Autoseguro federal"
        xl.CalculateFull()
        wb.Save()
        wb.Close(SaveChanges=False)
    finally:
        xl.Quit()
        pythoncom.CoUninitialize()
    return salida


# --------------------------------------------------------------------------- figuras

def fig_lcc(r: dict, destino: Path) -> None:
    flujos = [f for f in r["flujos"] if f[0]]
    anios = [f[0] for f in flujos]
    des = [f[1] or 0 for f in flujos]
    adq = [f[2] or 0 for f in flujos]
    os_ = [f[3] or 0 for f in flujos]
    ret = [f[4] or 0 for f in flujos]
    acum = [f[5] for f in flujos]
    fig, a1 = plt.subplots(figsize=(estilo.ANCHO_TEXTO_IN, 2.6))
    a1.bar(anios, des, color=estilo.VERDE_OSCURO, label="Desarrollo", width=0.8)
    a1.bar(anios, adq, bottom=des, color=estilo.VERDE, label="Adquisición", width=0.8)
    base = [d + a for d, a in zip(des, adq)]
    a1.bar(anios, os_, bottom=base, color=estilo.VERDE_CLARO, label="O&S", width=0.8)
    base = [b + o for b, o in zip(base, os_)]
    a1.bar(anios, ret, bottom=base, color=estilo.GRIS, label="Retirada", width=0.8)
    a1.set_ylabel("Flujo anual (M USD)")
    a1.set_ylim(0, max(d + a for d, a in zip(des, adq)) * 1.6)
    a1.spines[["top", "right"]].set_visible(False)
    ax2 = a1.twinx()
    ax2.plot(anios, [a / 1000 for a in acum], color=estilo.GRIS_OSCURO, lw=1.2,
             label="VA acumulado")
    ax2.set_ylabel("Valor actual acumulado (10³ M USD)")
    ax2.spines[["top"]].set_visible(False)
    # Margen superior de un 60 %, igual que en las barras: la curva queda bajo la leyenda
    ax2.set_ylim(0, max(acum) / 1000 * 1.6)
    h1, l1 = a1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper right", ncol=2, fontsize=7.5,
               columnspacing=1.0, handlelength=1.5)
    fig.tight_layout()
    fig.savefig(destino)
    plt.close(fig)


def fig_tornado(r: dict, destino: Path) -> None:
    datos_t = sorted(r["tornado"], key=lambda t: abs(t[2] - t[1]))
    etq = [t[0] for t in datos_t]
    bajo = [t[1] for t in datos_t]
    alto = [t[2] for t in datos_t]
    fig, ax = plt.subplots(figsize=(estilo.ANCHO_TEXTO_IN, 3.0))
    ax.barh(etq, bajo, color=estilo.GRIS_CLARO, edgecolor=estilo.GRIS, lw=0.5, label="Valor bajo", height=0.65)
    ax.barh(etq, alto, color=estilo.VERDE, label="Valor alto", height=0.65)
    ax.axvline(0, color=estilo.GRIS_OSCURO, lw=0.6)
    ax.set_xlabel(f"Variación del LCC en valor actual (M USD); nominal: {r['Nominal']['lcc_va']:,.0f} M USD"
                  .replace(",", " "))
    ax.legend(loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    fig.savefig(destino)
    plt.close(fig)


def main() -> None:
    ruta = modelo_excel.construir()
    excel_com.recalcular(ruta)
    errs = excel_com.errores(ruta)
    if errs:
        raise SystemExit(f"Errores de fórmula: {errs[:10]}")
    r = calcular(ruta)
    RES.parent.mkdir(parents=True, exist_ok=True)
    RES.write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    figuras = {"ciclo_vida.svg": fig_lcc, "tornado.svg": fig_tornado}
    estilo.aplicar_estilo()
    for nombre, fig in figuras.items():
        fig(r, estilo.ruta_salida("18_economia", nombre))
    # Copias con texto editable en 04_Editables
    import exportar_editables
    editables = estilo.PROJECT_ROOT / "04_Editables" / "18_economia"
    editables.mkdir(parents=True, exist_ok=True)
    plt.rcParams["svg.fonttype"] = "none"
    for nombre, fig in figuras.items():
        fig(r, editables / nombre)
        exportar_editables.limpiar_svg(editables / nombre)
    estilo.aplicar_estilo()
    print(ruta)
    print(RES)


if __name__ == "__main__":
    main()
