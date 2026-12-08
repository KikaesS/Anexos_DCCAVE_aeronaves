"""Galería Raymer reproducible desde la API y CSV separados por edición.

Ejecutar desde cualquier carpeta: python herramientas/graficas_raymer.py.
Sólo escribe las gráficas y las páginas de referencia seleccionadas.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import io
import json
import math
from pathlib import Path
import re
import shutil
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from ecuaciones.raymer import cargar_catalogo, estimar

COLORS = ["#176b9a", "#d46b29", "#26816f", "#8159a5", "#bb485d", "#8a7827", "#556575"]
EDITION_COLORS = {"edicion_6": COLORS[0], "edicion_7": COLORS[1]}
BASE_INPUTS = dict(mtow_kg=200000., ar=9.5, tw=.30, ws_n_m2=6000.,
                   mach_max=.90, mach_crucero=.85, kvs=1., sweep_le_deg=0.,
                   sweep_deg=0., swet_s=6., e=.8)
LABELS = {
    "jet_transport": "Transporte a reacción", "military_cargo_bomber": "Carga militar / bombardero",
    "jet_trainer": "Entrenador a reacción", "homebuilt": "Construcción amateur",
    "general_aviation_single": "Aviación general monomotor", "general_aviation_twin": "Aviación general bimotor",
    "agricultural": "Agrícola", "twin_turboprop": "Transporte turbohélice", "flying_boat": "Hidroavión",
    "bomber": "Bombardero", "civil_transport": "Transporte civil", "military_cargo_high_upsweep": "Carga militar, gran upsweep",
    "air_force_fighter": "Caza terrestre", "navy_fighter": "Caza naval",
    "clean_supersonic_cruise": "Crucero supersónico limpio", "light_aircraft_single": "Avión ligero monomotor",
    "light_aircraft_twin": "Avión ligero bimotor", "propeller_seaplane": "Hidroavión de hélice",
    "flying_boat_hull": "Hidroavión de casco", "jet_seaplane": "Hidroavión a reacción",
    "prop_seaplane": "Hidroavión de hélice", "subsonic_conventional": "Convencional subsónico",
    "supersonic_conventional": "Convencional supersónico",
    "triple_slotted_flap_and_slat": "Triple ranura + slat", "double_slotted_flap_and_slat": "Doble ranura + slat",
    "double_slotted_flap": "Doble ranura", "fowler_flap": "Fowler", "slotted_flap": "Flap ranurado",
    "plain_flap": "Flap simple", "no_flap": "Sin flap",
}


def label(value):
    return LABELS.get(value, value.replace("_", " "))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def csv_text(rows):
    output = io.StringIO(newline="")
    fields = list(dict.fromkeys(k for row in rows for k in row))
    writer = csv.DictWriter(output, fieldnames=fields, delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def write_csv(path, rows):
    path.write_text(csv_text(rows), encoding="utf-8-sig")


def data_uri(path, mime="image/png"):
    return "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode("ascii")


class Gallery:
    def __init__(self, root, output):
        self.root = root
        self.data = root/"datos/raymer"
        self.output = output
        output.mkdir(parents=True, exist_ok=True)
        self.catalog = cargar_catalogo(root)
        self.figures = []
        self.diagnostics = []
        self.curves = []
        self.source_files = {}
        plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5,
            "axes.titlesize": 11, "axes.labelsize": 11, "figure.titlesize": 15,
            "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
            "grid.alpha": .20, "grid.linewidth": .7, "savefig.dpi": 180,
            "svg.fonttype": "none", "legend.frameon": False})

    def table(self, relative):
        path = self.data/relative
        self.source_files[relative] = sha(path)
        return read_csv(path)

    def answer(self, id, edition="edicion_6", cls="jet_transport", **inputs):
        values = dict(BASE_INPUTS)
        values.update(inputs)
        return estimar(id, values, edition, cls, self.catalog)

    def curve(self, figure, id, edition, cls, x, key, **inputs):
        result = [self.answer(id, edition, cls, **dict(inputs, **{key: float(v)})) for v in x]
        y = np.array([r["valor"] for r in result])
        self.curves.extend(dict(figura=figure,edicion=edition,clase=cls,
            variable_x=key,x=float(v),y=float(z),unidad_y=result[0]["unidad"],naturaleza="evaluacion_de_ley_publicada") for v,z in zip(x,y))
        first = result[len(result)//2]
        self.diagnostics.append(dict(figura=figure,id=id,edicion=edition,clase=cls,
            naturaleza="coeficientes_publicados_sin_reajuste",coeficientes=first.get("fila_coeficientes",{}),
            entradas_fijas={k:v for k,v in dict(BASE_INPUTS,**inputs).items() if k!=key},
            rango_x_visualizado=[float(min(x)),float(max(x))],rango_validado=False,
            fuente=first.get("fuente"),advertencias=first.get("advertencias",[])))
        return y

    def save(self, fig, name, title, caption, refs, category):
        fig.suptitle(title, fontweight="bold", x=.02, ha="left")
        footer = textwrap.fill(caption, 130) + "\n" + textwrap.fill("Fuente: "+"; ".join(r["texto"] for r in refs)+".",130)
        lines = len(footer.splitlines())
        bottom = max(.13, .045+lines*.029)
        fig.text(.02, .02, footer, fontsize=9, color="#455365", va="bottom", ha="left")
        fig.tight_layout(rect=(.01,bottom,.99,.92))
        png = self.output/(name+".png")
        svg = self.output/(name+".svg")
        fig.savefig(png, facecolor="white", metadata={"Description":caption})
        fig.savefig(svg, facecolor="white", metadata={"Description":caption})
        plt.close(fig)
        self.figures.append(dict(id=name,titulo=title,nota=caption,categoria=category,
                                  referencias=refs,png=png.name,svg=svg.name))
        for ref in refs:
            if ref.get("csv"):
                self.table(ref["csv"])

    def published(self):
        families = ["jet_transport","military_cargo_bomber"]
        for name,id,title,ylabel,refs,caption in [
            ("01_fraccion_vacio","fraccion_vacio_basica","Fracción de peso vacío: edición 6 y 7",r"$W_e/W_0$",[
                dict(texto="Ed.6, tabla 3.1, libro p.31 / PDF 61",csv="edicion_6/empty_fraction.csv"),
                dict(texto="Ed.7, tabla 3.1, libro p.33 / Cambios PDF 1",csv="edicion_7/tabla_3_1.csv")],
             "Leyes publicadas evaluadas sin nuevo ajuste; Kvs=1 (flecha fija). We excluye la tripulación. El intervalo dibujado es ilustrativo: las capturas no publican aquí límites de validación por masa."),
            ("02_vacio_refinado","fraccion_vacio_refinada","Peso vacío refinado: mismo estado, ediciones distintas",r"$W_e/W_0$",[
                dict(texto="Ed.6, tabla 6.1, libro p.148 / PDF 178",csv="edicion_6/empty_fraction_refined.csv"),
                dict(texto="Ed.7, tabla 6.1, libro p.154 / Cambios PDF 3",csv="edicion_7/tabla_6_1.csv")],
             "Condiciones fijas de comparación: AR=9.5, T/W0=0.30, W0/S=6000 N/m², Mmax=0.90 y Kvs=1. El motor convierte a lb y lb/ft². Son fórmulas distintas publicadas, sin calibrar ni sustituir Mmax por Mach de crucero."),
            ("04_longitud_fuselaje","longitud_fuselaje","Longitud preliminar del fuselaje: edición 6 y 7","Longitud [m]",[
                dict(texto="Ed.6, tabla 6.3, libro p.157 / PDF 187",csv="edicion_6/fuselage_length.csv"),
                dict(texto="Ed.7, tabla 6.3, libro p.163 / Cambios PDF 4",csv="edicion_7/tabla_6_3.csv")],
             "Leyes publicadas, sin ajuste propio; Mmax=0.90 (el exponente Mach de ambas familias de edición 7 es cero). En transportes prevalece el espacio exigido por la cabina; estas curvas son una preestimación, no una distribución interior.")]:
            fig,axes=plt.subplots(1,2,figsize=(10.8,5.4),sharey=True)
            for ax,cls in zip(axes,families):
                mass=np.geomspace(20000,500000,160)
                for edition in ("edicion_6","edicion_7"):
                    y=self.curve(name,id,edition,cls,mass,"mtow_kg")
                    ax.plot(mass/1000,y,color=EDITION_COLORS[edition],lw=2.4,
                            linestyle="-" if edition=="edicion_6" else "--",label=edition.replace("edicion_","Edición "))
                ax.set(xlabel="Masa al despegue [t]",title=label(cls),xscale="log")
                ax.set_xticks([20,50,100,200,500],["20","50","100","200","500"])
                ax.legend(loc="best")
            axes[0].set_ylabel(ylabel)
            self.save(fig,name,title,caption,refs,"Coeficientes publicados")

        name="03_empuje_peso_mach"
        fig,axes=plt.subplots(1,2,figsize=(10.8,5.4),sharey=True)
        for ax,cls in zip(axes,families):
            mach=np.linspace(.45,1.05,140)
            for edition in ("edicion_6","edicion_7"):
                ax.plot(mach,self.curve(name,"tw_referencia",edition,cls,mach,"mach_max"),
                        color=EDITION_COLORS[edition],lw=2.4,linestyle="-" if edition=="edicion_6" else "--",
                        label=edition.replace("edicion_","Edición "))
            ax.set(xlabel=r"Mach máximo $M_{max}$",title=label(cls))
            ax.legend()
        axes[0].set_ylabel(r"Empuje/peso al despegue $T/W_0$")
        self.save(fig,name,"Relación empuje/peso frente al Mach máximo",
            "Tendencias estadísticas publicadas, sin reajuste. Mmax es una entrada separada del Mach de crucero. No son un mapa de empuje disponible ni verifican restricciones de ascenso OEI. El intervalo de dibujo no establece un dominio validado.",[
                dict(texto="Ed.6, tabla 5.3, libro p.119 / PDF 149",csv="edicion_6/thrust_loading_mach.csv"),
                dict(texto="Ed.7, tabla 5.3, apunte V4 PDF 12 / p.9",csv="edicion_7/tabla_5_3.csv")],"Coeficientes publicados")

    def ranges_and_categories(self):
        name="05_alargamiento_tabla"
        rows=[r for r in self.table("edicion_6/aspect_ratio.csv") if r.get("valor") or r.get("valor_min")]
        fig,ax=plt.subplots(figsize=(10.5,6.0))
        for i,row in enumerate(rows):
            cls=row["aircraft_class"]
            if row.get("valor_min"):
                lo=self.answer("ar",cls=cls,posicion_rango=0)["valor"]
                hi=self.answer("ar",cls=cls,posicion_rango=1)["valor"]
                ax.plot([lo,hi],[i,i],lw=5,color=COLORS[1],solid_capstyle="butt")
                ax.plot([lo,hi],[i,i],"|",color=COLORS[1],ms=13)
                ax.annotate(f"{lo:g}–{hi:g}",(hi,i),xytext=(9,0),textcoords="offset points",va="center")
            else:
                value=self.answer("ar",cls=cls)["valor"]
                ax.scatter(value,i,s=55,color=COLORS[0],zorder=3)
                ax.annotate(f"{value:g}",(value,i),xytext=(9,0),textcoords="offset points",va="center")
        ax.set_yticks(range(len(rows)),[label(r["aircraft_class"]) for r in rows])
        ax.invert_yaxis()
        ax.set(xlabel="Alargamiento AR [–]",xlim=(5.5,11.2))
        self.save(fig,name,"Alargamiento: valores y rango tabulados",
            "Edición 6: puntos azules = valores típicos; segmento naranja = rango 7.5–10 para transporte a reacción. El eje vertical es categórico. No se ajusta OLS a los límites. Edición 7: no hay tabla equivalente disponible; AR=9.5 en el apunte es una elección del ejercicio.",[
                dict(texto="Ed.6, tabla 4.1, libro p.78 / PDF 108",csv="edicion_6/aspect_ratio.csv")],"Tabla y rango; sin ajuste")
        name="06_superficie_mojada"
        rows=self.table("edicion_6/wetted_ratio_graph.csv")
        fig,ax=plt.subplots(figsize=(10.5,6.5))
        y=np.array([float(r["y"]) for r in rows]);err=np.array([float(r["y_uncertainty"]) for r in rows])
        ax.errorbar(y,range(len(rows)),xerr=err,fmt="o",ms=6,color=COLORS[0],capsize=4)
        ax.set_yticks(range(len(rows)),[r["aircraft_name"] for r in rows]);ax.invert_yaxis()
        ax.set(xlabel=r"Superficie mojada / superficie de referencia $S_{wet}/S_{ref}$",xlim=(1.8,8.3))
        self.save(fig,name,"Superficie mojada: lecturas de la figura 3.6",
            "Edición 6: ordenadas aproximadas con incertidumbre de lectura ±0.1. Aeronaves en un eje categórico: no hay una variable X continua para ajustar una tendencia. No son mediciones primarias de fabricantes; no se rellena la edición 7 con estos puntos.",[
                dict(texto="Ed.6, figura 3.6, libro p.40 / PDF 70",csv="edicion_6/wetted_ratio_graph.csv")],"Lecturas de gráfico; sin ajuste")
        name="08_friccion_equivalente"
        rows=self.table("edicion_6/equivalent_skin_friction.csv")
        rows=sorted(rows,key=lambda r:float(r["valor"]))
        fig,ax=plt.subplots(figsize=(10.5,6.3))
        vals=[self.answer("cf_equivalente",cls=r["aircraft_class"])["valor"] for r in rows]
        ax.barh(range(len(rows)),np.array(vals)*1000,color=[COLORS[1] if r["aircraft_class"]=="civil_transport" else COLORS[0] for r in rows],height=.65)
        ax.set_yticks(range(len(rows)),[label(r["aircraft_class"]) for r in rows]);ax.invert_yaxis()
        for i,value in enumerate(vals):ax.text(value*1000+.06,i,f"{value:.4f}",va="center",fontsize=9)
        ax.set(xlabel=r"Coeficiente equivalente $C_{fe}$ [×10⁻³]",xlim=(0,max(vals)*1000+1))
        self.save(fig,name,"Fricción equivalente por clase de aeronave",
            "Tabla publicada de edición 6; no regresión. Cfe incluye efectos equivalentes de resistencia: Cfe·Swet/S es una alternativa al desglose por componentes, no un término para sumarle. En edición 7 sólo se cita 0.0026 en el apunte; la tabla completa no está disponible.",[
                dict(texto="Ed.6, tabla 12.3, libro p.417 / PDF 447",csv="edicion_6/equivalent_skin_friction.csv"),
                dict(texto="Apunte adaptado a 7, PDF 8 / p.5: cita secundaria de 0.0026",csv="edicion_7/valores_citados_no_tabla_completa.csv")],"Coeficientes tabulados")

    def oswald(self):
        name="07_oswald_flecha"
        fig,axes=plt.subplots(1,2,figsize=(10.8,5.8),sharey=True)
        for ax,edition,max_sweep in zip(axes,["edicion_6","edicion_7"],[60.,30.]):
            for color,ar in zip(COLORS,[8.,9.5,11.]):
                sweep=np.linspace(0,max_sweep,120)
                y=self.curve(name,"oswald",edition,"jet_transport",sweep,"sweep_le_deg",ar=ar)
                ax.plot(sweep,y,color=color,lw=2.3,label=f"AR={ar:g}")
            if edition=="edicion_7":
                ax.axvspan(30,60,color="#e2e6eb",alpha=.8)
                ax.text(45,.51,"Sin expresión\ndocumentada\nen esta fuente",ha="center",fontsize=10,color="#606b7b")
            ax.set(xlabel="Flecha del borde de ataque LE [°]",title=edition.replace("edicion_","Edición "),xlim=(0,60),ylim=(.05,.9))
            ax.legend(loc="lower left")
        axes[0].set_ylabel("Eficiencia de Oswald e [–]")
        self.save(fig,name,"Oswald: flecha LE y alcance de cada fuente",
            "Ed.6 interpola entre ala recta y la expresión barrida de 30° para LE<30°; usa la expresión barrida después. Apunte de ed.7 sólo documenta la fórmula de poca flecha: aquí se limita a LE≤30°. No se importa la expresión de 6 para completar 7 ni se recortan resultados imposibles.",[
                dict(texto="Ed.6, ecuaciones 12.48–12.49, libro p.444 / PDF 474",csv="edicion_6/oswald.csv"),
                dict(texto="Ed.7, fórmula del apunte V4, PDF 11 / p.8, ecuación 21",csv="edicion_7/formulas_catalogo.csv")],"Fórmulas y dominios separados")

    def fit_line(self, figure, id, cls, rows, xkey, **inputs):
        points=sorted(rows,key=lambda r:float(r["x"]))
        x=np.array([float(r["x"]) for r in points]);y=np.array([float(r["y"]) for r in points])
        mid=self.answer(id,cls=cls,**dict(inputs,**{xkey:float(np.mean(x))}))
        fit=mid["ajuste"]
        sample=np.linspace(min(x),max(x),160)
        smooth=np.array([self.answer(id,cls=cls,**dict(inputs,**{xkey:float(v)}))["valor"] for v in sample])
        pred=np.array([self.answer(id,cls=cls,**dict(inputs,**{xkey:float(v)}))["valor"] for v in x])
        residual=pred-y
        sst=float(sum((y-np.mean(y))**2))
        warnings=list(mid.get("advertencias",[]))
        uncertainty=mid.get("incertidumbre_lectura_y")
        if uncertainty is not None and float(max(abs(residual)))>uncertainty:
            warnings.append("El ajuste funcional no pasa por todas las barras de lectura; consultar residuo máximo. No tratar la barra como incertidumbre total del modelo.")
        self.diagnostics.append(dict(figura=figure,id=id,edicion="edicion_6",clase=cls,
            naturaleza="ajuste_propio_a_lecturas_de_curva",metodo=fit["tipo"],a=fit["a"],b=fit["b"],n=fit["n"],
            r2_transformada=fit["r2"],r2_en_y=1-float(sum(residual**2))/sst if sst else None,
            rmse_y=float(np.sqrt(np.mean(residual**2))),residuo_maximo_y=float(max(abs(residual))),
            rango_x=fit["rango_x"],incertidumbre_lectura_y=mid.get("incertidumbre_lectura_y"),
            entradas_fijas=inputs,advertencias=warnings,
            interpretacion="R² y RMSE reproducen lecturas de una curva; no son exactitud física ni validación independiente."))
        self.curves.extend(dict(figura=figure,edicion="edicion_6",clase=cls,variable_x=xkey,
            x=float(v),y=float(z),unidad_y=r.get("y_unit","adimensional"),naturaleza="lectura_digitalizada",incertidumbre_y=float(r["y_uncertainty"])) for v,z,r in zip(x,y,points))
        self.curves.extend(dict(figura=figure,edicion="edicion_6",clase=cls,variable_x=xkey,
            x=float(v),y=float(z),unidad_y=mid["unidad"],naturaleza="evaluacion_de_ajuste_propio") for v,z in zip(sample,smooth))
        return x,y,sample,smooth,fit

    def digitized(self):
        name="09_espesor_mach"
        rows=self.table("edicion_6/thickness_mach_graph.csv")
        fig,axes=plt.subplots(1,2,figsize=(10.8,5.7),sharey=True,gridspec_kw={"width_ratios":[1,1.3]})
        cls="subsonic_conventional";selected=[r for r in rows if r["aircraft_class"]==cls]
        x,y,sample,smooth,fit=self.fit_line(name,"espesor_grafica",cls,selected,"mach_max")
        axes[0].errorbar(x,y,yerr=[float(r["y_uncertainty"]) for r in selected],fmt="o",color=COLORS[0],capsize=4,label="Lecturas ±0.003")
        axes[0].plot(sample,smooth,color=COLORS[1],lw=2,label="Ajuste lineal propio")
        axes[0].set(title="Rama subsónica",xlabel="Mach máximo [–]",xlim=(-.03,1.0));axes[0].legend(loc="lower left",fontsize=9)
        selected=[r for r in rows if r["aircraft_class"]=="supersonic_conventional"]
        axes[1].errorbar([float(r["x"]) for r in selected],[float(r["y"]) for r in selected],
            yerr=[float(r["y_uncertainty"]) for r in selected],fmt="o",color=COLORS[2],capsize=4,label="Lecturas; sin ajuste")
        axes[1].set(title="Rama supersónica separada",xlabel="Mach máximo [–]",xlim=(.9,4.1));axes[1].legend(loc="upper right",fontsize=9)
        self.curves.extend(dict(figura=name,edicion="edicion_6",clase="supersonic_conventional",
            variable_x="mach_max",x=float(r["x"]),y=float(r["y"]),naturaleza="lectura_digitalizada_sin_ajuste",
            unidad_y=r.get("y_unit","adimensional"),incertidumbre_y=float(r["y_uncertainty"])) for r in selected)
        self.diagnostics.append(dict(figura=name,id="espesor_grafica",edicion="edicion_6",
            clase="supersonic_conventional",naturaleza="lecturas_sin_ajuste",n=len(selected),
            motivo="Rama no monótona separada de la subsónica; no se fuerza ajuste lineal ni se unen ambas ramas."))
        axes[0].set_ylabel("Espesor relativo t/c [–]")
        self.save(fig,name,"Espesor relativo y Mach: dos ramas distintas",
            "Sólo edición 6. Se ajustan las cinco lecturas subsónicas con una recta; las siete supersónicas se muestran sin ajuste y sin unirlas con la rama subsónica. Incertidumbre visual ±0.003, no intervalo de confianza. El factor opcional de perfil supercrítico no está incorporado.",[
                dict(texto="Ed.6, figura 4.14, libro p.71 / PDF 101",csv="edicion_6/thickness_mach_graph.csv")],"Lecturas y ajuste propio")
        name="10_taper_flecha"
        rows=self.table("edicion_6/taper_sweep_graph.csv");cls=rows[0]["aircraft_class"]
        x,y,sample,smooth,fit=self.fit_line(name,"taper_grafica",cls,rows,"sweep_deg")
        fig,ax=plt.subplots(figsize=(10.5,5.7))
        ax.errorbar(x,y,yerr=[float(r["y_uncertainty"]) for r in rows],fmt="o",color=COLORS[0],capsize=4,label="Lecturas ±0.02")
        ax.plot(sample,smooth,color=COLORS[1],lw=2.5,label="Ajuste exponencial propio")
        ax.axhline(.2,color="#6a7484",ls=":",lw=1.3,label="Cautela práctica: λ≈0.2")
        ax.set(xlabel="Flecha al cuarto de cuerda [°]",ylabel=r"Estrechamiento $\lambda=c_t/c_r$ [–]",xlim=(-2,62),ylim=(0,.51));ax.legend()
        self.save(fig,name,"Estrechamiento y flecha para ala sin torsión",
            "Sólo edición 6. Ajuste exponencial propio a siete lecturas de la curva de carga aproximadamente elíptica SIN torsión. No se ajusta a las marcas de aeronaves del fondo. Valores mucho menores de 0.2 requieren revisar torsión, pérdida y configuración; no son una recomendación universal de diseño.",[
                dict(texto="Ed.6, figura 4.24, libro p.84 / PDF 114",csv="edicion_6/taper_sweep_graph.csv")],"Lecturas y ajuste propio")
        name="11_clmax_flecha"
        rows=self.table("edicion_6/clmax_sweep_graph.csv")
        fig,ax=plt.subplots(figsize=(11.2,7.0))
        for color,cls in zip(COLORS,dict.fromkeys(r["aircraft_class"] for r in rows)):
            selected=[r for r in rows if r["aircraft_class"]==cls]
            x,y,sample,smooth,fit=self.fit_line(name,"clmax_grafica",cls,selected,"sweep_deg",ar=6.)
            ax.errorbar(x,y,yerr=[float(r["y_uncertainty"]) for r in selected],fmt="o",color=color,ms=4,capsize=2,lw=.8)
            ax.plot(sample,smooth,color=color,lw=2,label=label(cls))
        ax.set(xlabel="Flecha al cuarto de cuerda [°]",ylabel=r"$C_{Lmax}$ de aeronave [–]",xlim=(-2,62),ylim=(.5,3.6))
        ax.legend(ncol=2,loc="upper right",fontsize=9)
        self.save(fig,name,"CLmax y flecha: configuración y dominio AR=4–8",
            "Sólo edición 6: 49 lecturas (7 por configuración), barras ±0.03. Líneas = ajustes propios a+b·cos(Λ), no regresiones publicadas por Raymer. Fuente limitada a AR=4–8; aquí la API se consulta con AR=6. No aplicar como validación del VVIP con AR mayor de 8.",[
                dict(texto="Ed.6, figura 5.3, libro p.127 / PDF 157",csv="edicion_6/clmax_sweep_graph.csv")],"Lecturas y siete ajustes propios")

    def originals(self):
        # En la entrega instalada se conservan las copias; no se necesita el libro completo.
        target=self.data/"graficas_originales";target.mkdir(parents=True,exist_ok=True)
        work=self.root.parent/"raymer_revision"
        specs=[
            (work/"legacy/p0040_pdf0070.png","ed6_p040_pdf070_swet.png","Ed.6, figura 3.6, libro p.40 / PDF 70"),
            (work/"legacy/p0071_pdf0101.png","ed6_p071_pdf101_espesor.png","Ed.6, figura 4.14, libro p.71 / PDF 101"),
            (work/"legacy/p0084_pdf0114.png","ed6_p084_pdf114_taper.png","Ed.6, figura 4.24, libro p.84 / PDF 114"),
            (work/"legacy/p0127_pdf0157.png","ed6_p127_pdf157_clmax.png","Ed.6, figura 5.3, libro p.127 / PDF 157"),
            (work/"actualizado/renders/cambios-1.png","ed7_cambios_pdf1_tabla3_1.png","Atribuida a ed.7, Cambios PDF 1, libro pp.32–33"),
            (work/"actualizado/renders/cambios-3.png","ed7_cambios_pdf3_tablas6_1_6_2.png","Atribuida a ed.7, Cambios PDF 3, libro pp.154–155"),
            (work/"actualizado/renders/cambios-4.png","ed7_cambios_pdf4_tabla6_3.png","Atribuida a ed.7, Cambios PDF 4, libro pp.162–163"),
        ]
        originals=[]
        for source,name,caption in specs:
            path=target/name
            if source.exists():shutil.copy2(source,path)
            if path.exists():originals.append(dict(archivo=name,descripcion=caption,sha256=sha(path)))
        (target/"manifest.json").write_text(json.dumps(originals,ensure_ascii=False,indent=2),encoding="utf-8")
        return originals

    def render_html(self,originals):
        parts=['''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Raymer · Tablas, curvas y ediciones</title><style>
:root{color-scheme:light;font-family:system-ui,Segoe UI,sans-serif;color:#24354a;background:#edf2f7}body{margin:0}main{max-width:1150px;margin:36px auto;padding:0 22px}header{padding:28px 32px;background:#183f60;color:white;border-radius:16px}h1{font-size:30px;margin:0 0 12px}h2{font-size:22px;margin:0 0 10px}p{line-height:1.55}nav{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0}nav a,.pill{font-size:12px;background:#e4edf5;color:#254b6b;padding:6px 10px;border-radius:20px;text-decoration:none}article{background:white;border-radius:14px;padding:26px;margin:22px 0;box-shadow:0 2px 12px #162d4e08}figure{margin:10px 0}figure img{width:100%;height:auto}figcaption{color:#536579;line-height:1.5;font-size:14px}a{color:#146393}details{margin:16px 0;border-top:1px solid #dce4ec;padding-top:12px}summary{cursor:pointer;font-weight:600}table{border-collapse:collapse;font-size:12px;white-space:nowrap}td,th{padding:6px 8px;text-align:left;border-bottom:1px solid #dce4ec}.table-wrap{overflow:auto;max-height:360px;margin-top:12px}code{font-size:12px}small{color:#536579}footer{padding:22px;font-size:13px;line-height:1.6}.note{padding:14px 18px;background:#fff3df;border-radius:8px}ul{line-height:1.6}article:target{outline:2px solid #176b9a} @media(max-width:700px){main{padding:0 10px}header,article{padding:18px}h1{font-size:25px}}
</style><main><header><h1>Raymer: tablas y curvas con procedencia visible</h1><p>Comparación de las ediciones 6 (2018) y 7 (2024), sin completar una edición con otra. Las leyes publicadas, los rangos típicos y los ajustes a lecturas de figuras mantienen etiquetas distintas.</p></header>
<p class="note">Esta galería documenta métodos de dimensionamiento preliminar. No valida por sí sola una aeronave ni establece precisión física. R² de un ajuste a una figura mide cómo reproduce esas lecturas; no mide el error de predicción del avión.</p>''']
        figures=sorted(self.figures,key=lambda r:r["id"])
        parts.append('<nav>'+''.join(f'<a href="#{r["id"]}">{html.escape(r["id"].split("_",1)[1].replace("_"," "))}</a>' for r in figures)+'</nav>')
        for item in figures:
            parts.append(f'<article id="{item["id"]}"><span class="pill">{html.escape(item["categoria"])}</span><h2>{html.escape(item["titulo"])}</h2>')
            parts.append(f'<figure><img alt="{html.escape(item["titulo"])}" src="{data_uri(self.output/item["png"])}"><figcaption>{html.escape(item["nota"])}</figcaption></figure>')
            parts.append('<p><strong>Fuentes:</strong> '+'; '.join(html.escape(r["texto"]) for r in item["referencias"])+'.</p>')
            svg=self.output/item["svg"]
            parts.append(f'<a download="{svg.name}" href="{data_uri(svg,"image/svg+xml")}">Descargar figura vectorial SVG</a>')
            for ref in item["referencias"]:
                if not ref.get("csv"):continue
                path=self.data/ref["csv"];rows=read_csv(path);fields=list(rows[0])
                parts.append(f'<details><summary>Revisar CSV: {html.escape(ref["csv"])}</summary><p><a download="{path.name}" href="{data_uri(path,"text/csv")}">Descargar CSV original</a> · SHA-256 <code>{sha(path)}</code></p><div class="table-wrap"><table><thead><tr>')
                parts.extend('<th>'+html.escape(k)+'</th>' for k in fields)
                parts.append('</tr></thead><tbody>')
                for row in rows:parts.append('<tr>'+''.join('<td>'+html.escape(str(row.get(k,"")))+'</td>' for k in fields)+'</tr>')
                parts.append('</tbody></table></div></details>')
            parts.append('</article>')
        parts.append('<article><h2>Ajustes propios: parámetros y alcance</h2><p>Sólo se ajustan puntos leídos de las figuras: rama subsónica del espesor, curva de estrechamiento y siete configuraciones de CLmax. Ningún punto muestreado de una ley publicada se utiliza para un ajuste.</p><div class="table-wrap"><table><thead><tr><th>Curva</th><th>Método</th><th>n</th><th>a</th><th>b</th><th>R² en Y</th><th>RMSE Y</th><th>Residuo máximo</th><th>Lectura ±Y</th></tr></thead><tbody>')
        for row in self.diagnostics:
            if row["naturaleza"]!="ajuste_propio_a_lecturas_de_curva":continue
            parts.append('<tr>'+''.join('<td>'+html.escape(str(value))+'</td>' for value in [label(row["clase"]),row["metodo"],row["n"],f'{row["a"]:.6g}',f'{row["b"]:.6g}',f'{row["r2_en_y"]:.6f}',f'{row["rmse_y"]:.6g}',f'{row["residuo_maximo_y"]:.6g}',row["incertidumbre_lectura_y"]])+'</tr>')
        parts.append('</tbody></table></div><p>Lineal: y=a+b·x. Exponencial: y=a·exp(b·x), OLS en ln(y). Coseno: y=a+b·cos(x), con x en grados. Las barras de lectura no son intervalos de confianza y no se usaron como pesos estadísticos. Algunas aproximaciones funcionales dejan residuos mayores que esas barras: la incertidumbre de lectura no describe por sí sola el error del ajuste.</p>')
        for name,mime in [("ajustes.json","application/json"),("ajustes.csv","text/csv"),("curvas.csv","text/csv")]:
            parts.append(f'<p><a download="{name}" href="{data_uri(self.output/name,mime)}">Descargar {name}</a></p>')
        parts.append(f'</article><article><h2>Páginas originales seleccionadas</h2><p>Se conservan {len(originals)} capturas relevantes para revisar tablas y lecturas. Las capturas atribuidas a 7 no incluyen portada editorial; su atribución se apoya en el apunte V4 y el documento Cambios. V4 identifica una revisión del apunte, no una edición del libro.</p>')
        for item in originals:
            path=self.data/"graficas_originales"/item["archivo"]
            parts.append(f'<details><summary>{html.escape(item["descripcion"])}</summary><img style="width:100%;height:auto" alt="{html.escape(item["descripcion"])}" src="{data_uri(path)}"><p><code>{item["sha256"]}</code></p></details>')
        parts.append('</article><footer><strong>Convenciones esenciales:</strong> We excluye la tripulación del balance Raymer; no equivale automáticamente a OEW comercial. Kvs=1.04 sólo corresponde a flecha variable. Mmax y Mach de crucero son entradas distintas. AR geométrico y AR efectivo de winglets no son intercambiables. No duplicar reservas ni el factor 0.866.<p>Edición 7: <a href="https://aircraftdesign.com/aircraft-design-a-conceptual-approach/">identificación editorial en la página del autor</a>. La galería contiene imágenes, CSV y diagnósticos incorporados y funciona sin conexión.</p></footer></main></html>')
        (self.output/"galeria.html").write_text(''.join(parts),encoding="utf-8")

    def quality(self, originals):
        from PIL import Image
        from xml.etree import ElementTree
        content=(self.output/"galeria.html").read_text(encoding="utf-8")
        images=re.findall(r'<img[^>]+src="([^"]+)"',content)
        checks=[]
        checks.append(dict(prueba="once_figuras",correcta=len(self.figures)==11))
        checks.append(dict(prueba="nueve_ajustes_a_lecturas",correcta=sum(r["naturaleza"]=="ajuste_propio_a_lecturas_de_curva" for r in self.diagnostics)==9))
        checks.append(dict(prueba="imagenes_html_autocontenidas",correcta=len(images)==len(self.figures)+len(originals) and all(u.startswith("data:image/png;base64,") for u in images)))
        for i,uri in enumerate(images):
            with Image.open(io.BytesIO(base64.b64decode(uri.split(",",1)[1]))) as im:
                im.verify()
            checks.append(dict(prueba=f"png_incorporado_{i+1}",correcta=True))
        for figure in self.figures:
            ElementTree.parse(self.output/figure["svg"])
            checks.append(dict(prueba="svg_"+figure["id"],correcta=True))
        checks.append(dict(prueba="sin_script_o_estilo_remoto",correcta="<script" not in content.lower() and '<link ' not in content.lower()))
        checks.append(dict(prueba="hashes_csv",correcta=all(sha(self.data/name)==digest for name,digest in self.source_files.items())))
        result=dict(correcto=all(c["correcta"] for c in checks),comprobaciones=checks,
                    qa_visual="Requiere inspección manual después de cambiar datos o fórmulas; la comprobación automática sólo verifica integridad.",
                    alcance="Integridad de artefactos y legibilidad de figuras; no validación física.")
        (self.output/"qa_galeria.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        if not result["correcto"]:raise ValueError("La galería no pasó su comprobación de integridad")

    def run(self):
        self.published();self.ranges_and_categories();self.oswald();self.digitized()
        originals=self.originals()
        manifest=dict(version=1,fuente_catalogo_sha256=sha(self.data/"catalogo.json"),
            datos_sha256=self.source_files,condiciones_comparacion=BASE_INPUTS,
            politica="Sin herencia entre ediciones; sólo ajustes propios a lecturas reales de figuras, nunca a datos sintéticos de leyes.",
            figuras=sorted(self.figures,key=lambda r:r["id"]),series=self.diagnostics,originales=originals)
        (self.output/"ajustes.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
        rows=[{k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()} for row in self.diagnostics]
        write_csv(self.output/"ajustes.csv",rows);write_csv(self.output/"curvas.csv",self.curves)
        self.render_html(originals)
        self.quality(originals)
        state=dict(figuras=len(self.figures),ajustes_propios=sum(r["naturaleza"]=="ajuste_propio_a_lecturas_de_curva" for r in self.diagnostics),
            paginas_originales=len(originals),galeria_bytes=(self.output/"galeria.html").stat().st_size,
            outputs_sha256={p.name:sha(p) for p in self.output.iterdir() if p.is_file() and p.name not in ("manifest_graficas.json","qa_montaje.png")},
            alcance="Generación de gráficos y trazabilidad; no validación física.")
        (self.output/"manifest_graficas.json").write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({k:v for k,v in state.items() if k!="outputs_sha256"},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida",type=Path,default=ROOT/"datos/raymer/graficas")
    args=parser.parse_args()
    Gallery(ROOT,args.salida.resolve()).run()


if __name__=="__main__":main()
