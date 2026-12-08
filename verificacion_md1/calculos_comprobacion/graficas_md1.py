"""Figuras de comprobación que se insertan en la memoria Typst."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np

from campo_md1 import landing
from comun_md1 import atmosphere


GREEN = "#3d7d12"
BLUE = "#2f5d8a"
RED = "#a63d2f"
DARK = "#3a3a3a"
GRID = "#d9d9d9"
STYLE = {
    "font.family": "Times New Roman",
    "font.size": 10,
    "mathtext.fontset": "stix",
    "svg.fonttype": "path",
    "text.color": DARK,
    "axes.labelcolor": DARK,
    "axes.edgecolor": DARK,
    "axes.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.axisbelow": True,
    "xtick.color": DARK,
    "ytick.color": DARK,
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "grid.color": GRID,
    "grid.linewidth": 0.5,
    "legend.frameon": False,
}

@plt.rc_context(STYLE)
def make_plots(data, directory):
    fig,ax=plt.subplots(figsize=(5.6,3.55),layout="constrained")
    cl=np.linspace(1.85,2.55,91)
    brake=np.linspace(.26,.42,81)
    rho,_,_=atmosphere(0,15)
    ref=data["reference"]
    matrix=np.array([[landing(ref["mlw_kg"],ref["area_m2"],rho,c,b,5.,2.)["field_m"]
                      for c in cl] for b in brake])
    distance_colors = LinearSegmentedColormap.from_list(
        "distancia", ["#eef7e6", "#b9d8a3", "#79a959", "#3d7d12", "#27510c"]
    )
    surface=ax.contourf(cl,brake,matrix,levels=np.arange(1500,3000,150),cmap=distance_colors,extend="both")
    line=ax.contour(cl,brake,matrix,levels=[2200],colors=DARK,linewidths=1.2)
    ax.clabel(line,fmt={2200:"2200 m"})
    ax.scatter([2.13],[.34],marker="o",color=DARK,edgecolors="white",linewidths=.8,zorder=4)
    ax.set(xlabel=r"$C_{L,\mathrm{max}}$ en aterrizaje",ylabel=r"Desaceleración neta ($g$)")
    fig.colorbar(surface,ax=ax,label="Distancia factorizada (m)")
    fig.savefig(directory/"campo_aterrizaje.svg",metadata={"Date":None})
    plt.close(fig)

    rows=[r for r in data["mission"]["independent"] if r["mach"]==.85]
    fig,ax=plt.subplots(figsize=(7.1,3.15),layout="constrained")
    labels=["Favorable","Nominal","TSFC de ALAS","Desfavorable"]
    masses=[r["takeoff_kg"]/1000 for r in rows]
    ax.barh(labels,masses,color=[GREEN,BLUE,RED,RED],height=.53)
    mtow=ref["mtow_kg"]/1000
    ax.axvline(mtow,ls="--",color=DARK,lw=1.1,label=f"MTOW {mtow:.1f} t")
    for y,m in enumerate(masses):
        ax.text(m+.9,y,f"{m:.1f} t",va="center")
    ax.set(xlim=(300,max(masses)+12),xlabel="Masa requerida al despegue (t)")
    ax.invert_yaxis()
    ax.grid(axis="x")
    ax.legend(loc="upper right")
    fig.savefig(directory/"masa_mision.svg",metadata={"Date":None})
    plt.close(fig)
