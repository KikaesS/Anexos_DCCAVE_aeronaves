"""Genera la figura masa-CG de la MD-1 a partir del caso final y de ALAS."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator

ROOT = Path(__file__).resolve().parent
CASE = ROOT / "resultados" / "md1_final"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--salida", type=Path, default=CASE, help="Carpeta de las figuras SVG y PNG")
salida = parser.parse_args().salida

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";"))

alas = ROOT / "integracion_alas" / "md1_ih30"
db = read_json(alas / "design_database.json")
env = read_json(alas / "cg_envelope.json")
res = read_json(CASE / "resultado.json")
estados = read_csv(CASE / "estados_centrado.csv")
nativos = {s["state"]: s for s in db["feasibility"]["mass_balance"]["states"]}
mac = db["geometry"]["mean_aerodynamic_chord_m"]
ruta = nativos["flown takeoff"]
le = ruta["cg_m"][0] - ruta["cg_pct_mac"]*mac/100
def cma(x):
    return (float(x)-le)*100/mac

rojo, verde, azul, gris = "#a63d2f", "#3d7d12", "#2f5d8a", "#3a3a3a"
plt.rcParams.update({
    "font.family": "Times New Roman", "font.size": 10, "text.color": gris,
    "axes.labelcolor": gris, "axes.edgecolor": gris, "axes.linewidth": 0.6,
    "xtick.color": gris, "ytick.color": gris,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "grid.color": "#d9d9d9", "grid.linewidth": 0.5, "svg.fonttype": "path",
})
fig, (ax, axr) = plt.subplots(1, 2, figsize=(11.1, 5.3), gridspec_kw={"width_ratios": (1.7, 1)})
fig.subplots_adjust(left=.075, right=.973, bottom=.25, top=.78, wspace=.24)
fig.suptitle("MD-1  |  Masa, centrado y restricciones del tren", x=.075, ha="left", y=.96,
             fontsize=13, fontweight="bold")
fig.text(.075,.894,"Configuración final MD1_ih30 · Estados nativos de ALAS y cálculos del tren", fontsize=9.5, color=gris)

def ejes(a):
    a.spines[["top","right"]].set_visible(False)
    a.tick_params(color=gris)
    a.xaxis.set_major_locator(MultipleLocator(5))
    a.grid(axis="x")
    a.set_axisbelow(True)
    a.set_xlabel("CG longitudinal (% CMA)", labelpad=7)

ejes(ax)
ejes(axr)
ax.set_xlim(10, 45)
ax.set_ylim(205, 349)
ax.yaxis.set_major_locator(MultipleLocator(20))
ax.grid(axis="y")
ax.set_ylabel("Masa (t)")
ax.set_title("Estados de masa y restricciones", loc="left", fontweight="semibold", pad=11)
axr.set_title("Rotación estimada a 337,3 t", loc="left", fontweight="semibold", pad=11)

for fase, etiqueta in (("despegue","MTOW"),("aterrizaje","MLW")):
    ff = [e for e in estados if e["grupo"]=="Diseño" and e["fase"]==fase and e["origen"].startswith("Límite geométrico")]
    xmin, xmax = sorted(cma(e["x_cg_m"]) for e in ff)
    masa = float(ff[0]["masa_kg"])/1000
    ax.hlines(masa,xmin,xmax,color=rojo,lw=1.5,zorder=3)
    ax.plot([xmin,xmax],[masa,masa],linestyle="none",marker="|",markersize=7,color=rojo,zorder=3)
    ax.annotate(etiqueta,(xmax,masa),xytext=(-3,6),textcoords="offset points",
                ha="right",color=rojo,fontsize=8.2)

limite = res["limite_trim_aterrizaje"]["limite_calculado"]
ax.axvline(cma(limite["x_cg_m"]),color=gris,lw=1.5,ls=(0,(4,3)),zorder=2)
ax.plot(cma(limite["x_cg_m"]),res["limite_trim_aterrizaje"]["masa_aterrizaje_kg"]/1000,
        marker="s",color=gris,ms=4,zorder=5)
ax.annotate("Morro 5 %", (cma(limite["x_cg_m"]),280), xytext=(5,2),
            textcoords="offset points",color=gris,fontsize=8.1)
serie = next(s for p in env["panels"] for s in p["series"] if s["name"]=="rotation CG limit")
pts=[(x,y/1000) for x,y in zip(serie["x"],serie["y"]) if y>=218490]
ax.plot(*zip(*pts),color=azul,lw=1.4,ls=(0,(4,2)),zorder=4)

for state,label,off in (
    ("maximum fuel takeoff","Despegue a MTOW",(5,8)),
    ("flown takeoff","Despegue KADW",(-7,7)),
    ("flown landing","Llegada RJTT",(6,-3)),
):
    p=nativos[state]
    x, y = p["cg_pct_mac"], p["mass_kg"]/1000
    ax.plot(x,y,"o",ms=6.4,color=verde,zorder=6)
    ax.annotate(label,(x,y),xytext=off,textcoords="offset points",ha="right" if off[0]<0 else "left",fontsize=8.2,color=verde)
a_vacio=next(e for e in estados if e["grupo"]=="Diseño" and "depósito de cola vacío" in e["origen"])
ax.plot(cma(a_vacio["x_cg_m"]),float(a_vacio["masa_kg"])/1000,"D",mfc="white",mec=verde,ms=5.4,zorder=5)
ax.annotate("Cola vacía", (cma(a_vacio["x_cg_m"]),float(a_vacio["masa_kg"])/1000),
            xytext=(-7,7), ha="right",textcoords="offset points",fontsize=8.1,color=verde)

rot = res["rotacion_mtow_estimada"]
axr.set_xlim(19.5, 30.5)
axr.set_ylim(.33, 2.77)
axr.set_yticks([])
axr.spines["left"].set_visible(False)
axr.xaxis.set_major_locator(MultipleLocator(2))
cg = nativos["maximum fuel takeoff"]["cg_pct_mac"]
axr.axvline(cg,color=verde,ls=(0,(3,2)),lw=1.35)
axr.annotate("CG nominal\n27,00 %", (cg,2.63), xytext=(7,0), va="top",textcoords="offset points",color=verde,fontsize=8.6)
for y, label, rows in (
    (1.75,"Empuje y momento variables",rot),
    (.91,"Momento constante",[x for x in rot if x["delta_cm"]==0]),
):
    lo=min(x["limite_mtow_pct_cma"] for x in rows)
    hi=max(x["limite_mtow_pct_cma"] for x in rows)
    axr.hlines(y,lo,hi,color=azul,lw=2)
    axr.plot([lo,hi],[y,y],ls="none",marker="|",ms=9,color=azul)
    axr.text(19.65,y+.22,label,color=azul,fontsize=8.4)
    rango=f"{lo:.2f} a {hi:.2f}".replace(".",",")
    axr.text(19.65,y-.25,rango+" % de la CMA",fontsize=8.1,color=gris)

fig.legend(handles=[
    Line2D([],[],ls="none",marker="o",color=verde,label="Estado directo de ALAS"),
    Line2D([],[],lw=1.5,color=rojo,label="Extremos geométricos de combustible"),
    Line2D([],[],ls="--",color=azul,label="Límite de rotación ALAS (despegue)"),
], loc="lower left", bbox_to_anchor=(.076,.107), ncol=3, frameon=False,
   borderaxespad=0, fontsize=8.3)
fig.text(.075,.074,"El tramo del modelo ALAS llega hasta 322,0 t. El panel derecho extrapola el límite a MTOW.",
         fontsize=8.4,color=gris)
fig.text(.075,.039,"CMA = cuerda media aerodinámica. Los extremos de llenado requieren cotejo con la política operativa.",
         fontsize=8.4,color=gris)
salida.mkdir(parents=True, exist_ok=True)
fig.savefig(salida / "masa_cg_md1_final.svg", metadata={"Title": "MD-1. Masa, centrado y restricciones del tren", "Date": None})
fig.savefig(salida / "masa_cg_md1_final.png", dpi=210)

