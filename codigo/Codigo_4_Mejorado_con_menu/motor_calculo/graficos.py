"""Gráficos reproducibles PNG y SVG. Backend Agg para ejecución sin ventanas."""
import math
from pathlib import Path
import textwrap


def generar(result,cfg,audit,models,sens,tables,out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Ellipse
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,
                         "axes.spines.right":False,"axes.titleweight":"bold","figure.facecolor":"white",
                         "axes.grid":True,"grid.alpha":0.2,"savefig.dpi":180})
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    paths=[]
    def save(fig,name):
        fig.savefig(out/(name+".png"),bbox_inches="tight")
        fig.savefig(out/(name+".svg"),bbox_inches="tight")
        plt.close(fig)
        paths.append(out/(name+".png"))
    d=result["diagrama"];p=result["punto_diseno"]
    fig,ax=plt.subplots(figsize=(11,6.8),layout="constrained")
    x=d["ws_n_m2"]
    labels={"crucero_y_reservas":"Vuelo nivelado y reservas","ascenso_aeo":"Ascenso AEO",
            "ascenso_oei_2_segmento":"OEI segundo segmento","oei_final_to":"OEI final TO",
            "techo_roc":"Techo y ROC","go_around_oei":"Aproximación OEI","despegue_pista":"Pista TO aproximada"}
    for key,vals in d["curvas_tw"].items():
        ax.plot(x,[v if math.isfinite(v) else float("nan") for v in vals],label=labels[key],lw=1.5)
    env=[max(cfg["seleccion"]["tw_min"],v*(1+cfg["seleccion"]["margen_tw"])) for v in d["envolvente_tw"]]
    xmax=min(d["limites_ws_max"].values())/(1+cfg["seleccion"]["margen_ws"])
    xmin=d["limite_ws_min_envergadura"]
    ax.fill_between(x,env,cfg["seleccion"]["tw_max"],where=[xmin<=v<=xmax for v in x],color="#5db896",alpha=.15,label="Región de actuaciones con márgenes")
    ax.axvline(xmax,color="#ad4343",ls="--",label="Pérdida o aterrizaje con margen")
    ax.axvline(xmin,color="#79529c",ls=":",label="Envergadura máxima")
    ax.scatter([p["ws_n_m2"]],[p["tw"]],marker="*",s=190,c="#152f52",zorder=6,label="Punto seleccionado")
    ax.annotate(f"  {p['ws_n_m2']:.0f} N/m²\n  T/W = {p['tw']:.3f}",(p["ws_n_m2"],p["tw"]),xytext=(10,8),textcoords="offset points")
    ax.set(xlabel="Carga alar W₀/S [N/m²]",ylabel="Empuje neto instalado TSL/W₀",title="Diagrama de restricciones del concepto VVIP",
           ylim=(0,cfg["seleccion"]["tw_max"]+.015),xlim=(min(x),max(x)))
    ax.legend(loc="upper center",bbox_to_anchor=(.5,-.13),ncol=3,fontsize=8,frameon=False)
    save(fig,"01_diagrama_restricciones")
    fig,axs=plt.subplots(1,2,figsize=(11,4.2),layout="constrained")
    hist=result["historial"]
    axs[0].plot([r["iteracion"] for r in hist],[r["mtow_kg"]/1000 for r in hist],color="#1b536a",lw=2)
    axs[0].set(xlabel="Iteración",ylabel="MTOW [t]",title="Convergencia de masa")
    axs[1].semilogy([r["iteracion"] for r in hist],[max(abs(r["residuo_relativo"]),1e-15) for r in hist],color="#a15932")
    axs[1].axhline(cfg["solver"]["tolerancia_relativa"],ls="--",color="gray")
    axs[1].set(xlabel="Iteración",ylabel="Residuo relativo absoluto",title="Cierre del balance de masa")
    save(fig,"02_convergencia")
    fig,axs=plt.subplots(1,2,figsize=(12,4.7),layout="constrained")
    for ax,name,unit in zip(axs,["oew","longitud"],["OEW convencional [t]","Longitud [m]"]):
        data=audit[name]["datos"];model=models[name]
        scale=1000 if name=="oew" else 1
        ax.scatter([r["x"]/1000 for r in data],[r["y"]/scale for r in data],s=28,c="#346a80",label="Subfamilias de la tabla")
        lower=min((r["x"] for r in data),default=result["mtow_kg"]*.5)*.95
        upper=max(result["mtow_kg"],max((r["x"] for r in data),default=result["mtow_kg"]))*1.06
        xx=[lower+(upper-lower)*i/199 for i in range(200)]
        ax.plot([v/1000 for v in xx],[model.evaluar(v)/scale if model.x_min<=v<=model.x_max or not model.n else float("nan") for v in xx],c="#142d4c",label="Ajuste potencial")
        ax.plot([v/1000 for v in xx],[model.evaluar(v)/scale if model.n and not model.x_min<=v<=model.x_max else float("nan") for v in xx],c="#b35e36",ls="--",label="Extrapolación")
        ax.scatter([result["mtow_kg"]/1000],[model.evaluar(result["mtow_kg"])/scale],marker="*",s=140,color="#b35e36")
        r2=f"{model.r2_log:.3f}" if model.r2_log is not None else "sin ajuste"
        ax.set(xlabel="MTOW [t]",ylabel=unit,title=f"{name.upper()}   n={model.n}   R² log={r2}")
        ax.legend(fontsize=8,frameon=False)
    save(fig,"03_regresiones")
    log=result["mision"]["segmentos"]
    fig,axs=plt.subplots(2,1,figsize=(12,8),layout="constrained",height_ratios=[1,1.3])
    axs[0].plot(range(len(log)+1),[log[0]["masa_inicio_kg"]/1000]+[r["masa_fin_kg"]/1000 for r in log],marker="o",color="#17536d")
    axs[0].set(ylabel="Masa [t]",title="Misión y reservas modeladas por separado")
    axs[0].set_xticks([])
    axs[1].bar(range(len(log)),[r["combustible_kg"]/1000 for r in log],color=["#275c7c" if r["grupo"]=="mision" else "#bc7847" for r in log])
    axs[1].set_xticks(range(len(log)),[textwrap.fill(r["segmento"],18) for r in log],rotation=40,ha="right",fontsize=8)
    axs[1].set(ylabel="Combustible consumido [t]",title="Consumo por segmento; contingencia y taxi se contabilizan aparte")
    save(fig,"04_mision_combustible")
    w=result["pesos"];mission=result["mision"]
    names=["Vacío convencional sin crew","Crew real","Interior VVIP adicional","Sistemas adicionales","Redundancia adicional","Payload","Fuel de vuelo"]
    vals=[w["vacio_sin_crew_kg"],w["crew_real_kg"],w["interior_adicional_kg"],w["sistemas_adicionales_kg"],w["redundancia_adicional_kg"],w["payload_kg"],mission["combustible_vuelo_kg"]]
    fig,ax=plt.subplots(figsize=(10,5),layout="constrained")
    bars=ax.barh(names, [v/1000 for v in vals],color=["#294d69"]*5+["#55997e","#bb7847"])
    ax.bar_label(bars,fmt="%.1f t",padding=4)
    ax.invert_yaxis();ax.set(xlabel="Masa [t]",title=f"Desglose de MTOW   {result['mtow_kg']/1000:.1f} t",xlim=(0,max(vals)/1000*1.2))
    save(fig,"05_balance_masas")
    geo=result["geometria"];wing=geo["ala"];lf=geo["fuselaje"]["longitud_m"];b=wing["envergadura_m"]
    fig,ax=plt.subplots(figsize=(8,9),layout="constrained")
    ax.add_patch(Ellipse((0,-lf/2),cfg["geometria"]["diametro_m"],lf,facecolor="#e5e9ee",edgecolor="#324b60",lw=1.5))
    sweep=math.tan(math.radians(cfg["geometria"]["flecha_cuarto_cuerda_deg"]))
    taper=cfg["geometria"]["taper"]
    y_mac=b*(1+2*taper)/(6*(1+taper))
    # Situar la MAC en la misma estación que emplea el cálculo de CG.
    root_x=cfg["estabilidad"]["x_lemac_fraccion_lf"]*lf+wing["mac_m"]/4-wing["cuerda_raiz_m"]/4-sweep*y_mac
    tip_x=root_x+sweep*b/2+(wing["cuerda_raiz_m"]-wing["cuerda_punta_m"])/4
    for sign in [-1,1]:
        ax.add_patch(Polygon([(0,-root_x),(sign*b/2,-tip_x),(sign*b/2,-tip_x-wing["cuerda_punta_m"]),(0,-root_x-wing["cuerda_raiz_m"])],facecolor="#b8cfdd",edgecolor="#324b60"))
        # Empenaje horizontal esquemático con área y alargamiento supuesto
        sh=geo["empenajes"]["horizontal_m2"]
        bh=math.sqrt(4*sh);ch=sh/bh
        ax.add_patch(Polygon([(0,-lf*.82),(sign*bh/2,-lf*.85),(sign*bh/2,-lf*.85-ch),(0,-lf*.82-ch)],facecolor="#b8cfdd",edgecolor="#324b60"))
    ax.set(xlim=(-b/2-6,b/2+6),ylim=(-lf-3,3),aspect="equal",xlabel="Distancia lateral [m]",ylabel="Coordenada longitudinal −x desde nariz [m]",
           title="Planta conceptual del ala y fuselaje\nEmpenaje horizontal esquemático; sin layout de motores")
    save(fig,"06_planta_conceptual")
    if sens:
        fig,axs=plt.subplots(1,3,figsize=(12,4),layout="constrained")
        for ax,key,label,scale in zip(axs,["alcance_nmi","interior_vvip_adicional_kg","factor_tsfc"],["Alcance [nmi]","Interior adicional [t]","Factor TSFC"],[1,1000,1]):
            ss=[r for r in sens if r["parametro"]==key and r["mtow_kg"] is not None]
            ax.plot([r["valor"]/scale for r in ss],[r["mtow_kg"]/1000 for r in ss],"o-",c="#285b76",label="MTOW")
            ax.plot([r["valor"]/scale for r in ss],[r["combustible_kg"]/1000 for r in ss],"s--",c="#b27043",label="Combustible")
            ax.set(xlabel=label,ylabel="Masa [t]")
            ax.legend(fontsize=8,frameon=False)
        fig.suptitle("Sensibilidad a W/S fijo; actuaciones de cada caso pendientes")
        save(fig,"07_sensibilidad")
    st=result["estabilidad"]
    fig,ax=plt.subplots(figsize=(10,5.2),layout="constrained")
    cg=st["casos_cg"]
    ax.scatter([r["x_cg_mac"]*100 for r in cg],range(len(cg)),c="#295b79",s=45)
    ax.axvline(st["x_np_mac"]*100,color="#ac623e",label="Punto neutro aproximado")
    ax.axvline((st["x_np_mac"]-cfg["estabilidad"]["margen_estatico_min"])*100,color="#ac623e",ls="--",label="CG trasero por SM mínimo")
    ax.set_yticks(range(len(cg)),[r["caso"] for r in cg])
    ax.set(xlabel="Posición [% MAC desde borde de ataque de MAC]",title="Precomprobación de CG y margen estático")
    ax.legend(fontsize=8,frameon=False)
    save(fig,"08_centro_gravedad")
    bench=tables["benchmark_747_8"]
    names=["MTOW","OEW VVIP","Envergadura","Longitud","Fuel de vuelo"]
    actual=[result["mtow_kg"],w["oew_vvip_kg"],wing["envergadura_m"],lf,mission["combustible_vuelo_kg"]]
    reference=[bench["mtow_kg"],bench["oew_kg"],bench["envergadura_m"],bench["longitud_m"],bench["combustible_util_kg"]]
    fig,ax=plt.subplots(figsize=(10,4),layout="constrained")
    bars=ax.bar(names,[v/r for v,r in zip(actual,reference)],color="#315d79")
    ax.bar_label(bars,fmt="%.2f",padding=3)
    ax.axhline(1,ls="--",c="#ad653e",label="747-8 de referencia")
    ax.set(ylabel="Concepto / dato de referencia",title="Comparación de escala con Boeing 747-8\nFuel requerido frente a capacidad publicada; misiones diferentes",ylim=(0,max(v/r for v,r in zip(actual,reference))*1.2))
    ax.legend(frameon=False)
    save(fig,"09_comparacion_escala")
    return paths
