"""Preparar tablas, contraste, figuras y memoria de la campaña MD-1 final."""
from pathlib import Path
import json,math,os,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parent
os.environ["MPLCONFIGDIR"]=str(ROOT/"memoria/mpl")
os.environ["TMP"]=os.environ["TEMP"]=str(ROOT/"memoria")
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from actualizar_md1 import read,save,physical,tensor,body_to_stability,mass_at
sys.path.insert(0,str(ROOT.parent))
from flight import condition,dynamics,coefficients
from study import evaluate
from report import publish

def marker(color):
    p=read(ROOT/"datos/plots/stability_side_view.json")
    ss=[s for a in p["panels"] for s in a["series"] if s.get("color")==color and len(s.get("x",[]))==2]
    if len(ss)!=1 or abs(ss[0]["x"][0]-ss[0]["x"][1])>1e-10:raise ValueError("Marcador de referencia ALAS ambiguo.")
    return ss[0]["x"][0]


def generar_figuras(resumen, limite_cg_pct, destino):
    gris, verde, azul = "#3a3a3a", "#3d7d12", "#2f5d8a"
    style = {
        "font.family": "Times New Roman", "font.size": 10, "svg.fonttype": "path",
        "text.color": gris, "axes.labelcolor": gris, "axes.edgecolor": gris,
        "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
        "axes.axisbelow": True, "xtick.color": gris, "ytick.color": gris,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "grid.color": "#d9d9d9", "grid.linewidth": 0.5, "legend.frameon": False,
    }
    ramas = {
        "Fugoide": "longitudinal", "Corto período": "longitudinal",
        "Convergencia en balance": "lateral", "Balanceo holandés": "lateral", "Espiral": "lateral",
    }
    with plt.rc_context(style):
        fig, ejes = plt.subplots(1, 2, figsize=(8.3, 3.1), layout="constrained")
        for ax, rama in zip(ejes, ("longitudinal", "lateral")):
            modos_alas = [m for m in resumen["modos_ALAS"] if ramas[m["modo"]] == rama]
            modos_avl = resumen["nominal"]["dinamica"][rama]["modos"]
            alas = [(m["polo_real_1_s"], m["polo_imag_1_s"]) for m in modos_alas]
            avl = [(m["sigma"], m["wd"]) for m in modos_avl]
            for etiqueta, polos, color, simbolo in (("ALAS", alas, verde, "o"), ("AVL", avl, azul, "x")):
                conjugados = [(real, -imag) for real, imag in polos if imag]
                ax.scatter(*zip(*(polos + conjugados)), color=color, marker=simbolo,
                           label=etiqueta, s=28)
            ax.axvline(0, color="#7f7f7f", lw=0.7)
            ax.axhline(0, color="#7f7f7f", lw=0.7)
            ax.set(xlabel="Re λ [1/s]", ylabel="Im λ [rad/s]", title=rama.capitalize())
            ax.grid()
            ax.legend()
        fig.savefig(destino / "comparacion_polos.svg", metadata={"Date": None})
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(7.8, 2.8), layout="constrained")
        rows = resumen["curvas_carga"]
        ax.plot([v["cg_pct_MAC"] for v in rows], [v["masa_kg"] / 1000 for v in rows],
                "o-", color=verde, ms=3, lw=1.4, label="Llenado hasta MTOW")
        ax.axvline(limite_cg_pct, color=azul, ls="--", lw=1.1, label="Límite SM 5% con Xnp fijo")
        ax.set(xlabel="CG [% MAC de ALAS]", ylabel="Masa [t]")
        ax.grid()
        ax.legend()
        fig.savefig(destino / "centrado.svg", metadata={"Date": None})
        plt.close(fig)


def generate():
    db=read(ROOT/"datos/design_database.json");p=read(ROOT/"caso_md1_final.json")
    r=read(ROOT/"resultados/resultados.json");ev=read(ROOT/"resultados/evidencia.json")
    np_alas=marker("#8e44ad");xref=marker("#2980b9");xht=marker("#27ae60")
    geo=db["geometry"];c=geo["mean_aerodynamic_chord_m"];le=p["aircraft"]["LEMAC_m"]
    bal=db["feasibility"]["mass_balance"]
    dry=next(s for s in bal["states"] if s["state"]=="zero fuel")
    maxfuel=geo["takeoff_carried_usable_fuel_kg"]
    fuelpoints=sorted(set([0.,maxfuel]+[v["fuel_kg"] for v in bal["fuel_cg_curve"] if v["fuel_kg"]<maxfuel]))
    rows=[]
    for f in fuelpoints:
        m=dry["mass_kg"]+f;cg,t,method=mass_at(db,m)
        rows.append(dict(fuel_kg=f,masa_kg=m,cg_m=float(cg[0]),cg_pct_MAC=100*(cg[0]-le)/c,
                         margen_ALAS_np_constante=(np_alas-cg[0])/c,
                         nota="Estimación local con Xnp ALAS fijo, no nueva aerodinámica por punto."))
    nom=next(v for v in r["casos"] if v["id"]=="crucero_diseno")
    def mode(case,label):
        return next(m for block in case["dinamica"].values() for m in block["modos"] if m["modo"]==label)
    cases=[v for v in r["casos"] if v["id"] in ["crucero_grueso","crucero_diseno","crucero_fino"]]
    conv=[dict(id=v["id"],CL_a=v["derivadas"]["CL_a"],margen=v["estatica"]["margen_MAC"],
               zeta_SP=mode(v,"corto_periodo")["zeta"],zeta_DR=mode(v,"balanceo_holandes")["zeta"]) for v in cases]
    searches=[]
    # Con dos parejas complejas no se fuerza la etiqueta Dutch roll.
    # Exigir el mínimo de TODAS las parejas laterales es más conservador.
    for tw in [4.,8.]:
        sweep=[]
        for gain in np.linspace(0.,4.,81):
            checks=[]
            for ca in p["cases"]:
                co=condition(ca,p["aircraft"],ca["load"])
                dy=dynamics(co,coefficients(ca["derivatives"]),float(gain),tw,.15)
                bl=dy.get("lateral_con_yaw_damper",dy["lateral"])
                zs=[m["zeta"] for m in bl["modos"] if m["zeta"] is not None]
                zmin=min(zs,default=1.)
                checks.append(dict(caso=ca["id"],estable=bl["estable_asintotico"],
                                   zeta_min_oscilatoria=zmin,modos=bl["modos"]))
            feasible=all(q["estable"] and q["zeta_min_oscilatoria"]>=.15 for q in checks)
            sweep.append(dict(ganancia_s=float(gain),washout_s=tw,cumple_objetivo=feasible,
                     min_zeta_oscilatoria=min(q["zeta_min_oscilatoria"] for q in checks),casos=checks))
        searches.append(dict(washout_s=tw,barrido=sweep))
    valid=[q for search in searches for q in search["barrido"] if q["cumple_objetivo"]]
    yaw=dict(objetivo="Polos laterales estables y zeta>=0.15 para TODAS las parejas oscilatorias en todos los puntos y sensibilidades. Objetivo académico.",
             elegido=valid[0] if valid else None,actuador_tau_s=.15,busquedas=searches)
    save(ROOT/"resultados/amortiguador_robusto.json",yaw)
    if yaw["elegido"] is not None:
        augmented=json.loads(json.dumps(p))
        augmented["name"]="MD-1 final con amortiguador lineal predimensionado"
        augmented["yaw_damper"]={"washout_s":yaw["elegido"]["washout_s"],"rudder_tau_s":.15}
        for ca in augmented["cases"]:ca["yaw_gain_s"]=yaw["elegido"]["ganancia_s"]
        output=ROOT/"resultados/aumentado";output.mkdir(exist_ok=True)
        ar=evaluate(augmented)
        if not ar["cumple_criterios"]:raise ValueError("El candidato aumentado incumple los criterios declarados.")
        save(ROOT/"caso_md1_aumentado.json",augmented)
        publish(output,augmented,ar,[])
    # Sensibilidad separada al punto neutro original: solo modifica la pendiente estática.
    ca=json.loads(json.dumps(p["cases"][0]));ca["id"]="sensibilidad_neutro_ALAS"
    cg=le+ca["load"]["cg_mac"]*c
    ca["derivatives"]["Cm_a"]=-ca["derivatives"]["CL_a"]*(np_alas-cg)/c
    alt={**p,"name":"Sensibilidad aislada a Xnp ALAS; no derivadas completas de ALAS","cases":[ca]}
    rr=evaluate(alt)
    save(ROOT/"resultados/sensibilidad_neutro_ALAS.json",dict(entrada=alt,resultado=rr,
         nota="Se conserva el resto de derivados AVL: estudio de sensibilidad, no reconstrucción del modelo ALAS."))
    desc=nom["dinamica"]["longitudinal"]["descriptor"]
    A=np.asarray(nom["dinamica"]["longitudinal"]["A"]);B=np.asarray(nom["dinamica"]["longitudinal"]["B"])
    E,F,H=(np.asarray(desc[k]) for k in ["E","F","H"])
    check=read(ROOT/"resultados/verificacion.json")
    check["residuo_EA_menos_F"]=float(np.max(np.abs(E@A-F)))
    check["residuo_EB_menos_H"]=float(np.max(np.abs(E@B-H)))
    for st in bal["states"]:
        _,t,_=mass_at(db,st["mass_kg"])
        if not np.allclose(t,tensor(st),rtol=0,atol=1e-8):raise ValueError("La recuperación de estados originales no es exacta.")
    for angle in [-10.,0.,15.]:
        t=tensor(dry);tt=body_to_stability(t,angle);physical(tt)
        if not np.allclose(np.linalg.eigvalsh(t),np.linalg.eigvalsh(tt),rtol=1e-12):raise ValueError("Rotación inercial incorrecta.")
    base=ROOT/"avl/crucero_diseno";test=ROOT/"avl/verificacion_elevador"
    if (test/"estabilidad.st").exists():
        from modelo_avl import values
        st=values((base/"estabilidad.st").read_text());ss=values((test/"estabilidad.st").read_text())
        measured=(ss["Cmtot"]-st["Cmtot"])/.25
        check["elevador_derivada_por_grado_fd"]=measured
        check["elevador_error_relativo_fd"]=abs(measured/st["Cmd02"]-1)
    check["estados_originales_recuperados_exactamente"]=True
    check["rotacion_tensor_conserva_autovalores"]=True
    if max(check["residuo_EA_menos_F"],check["residuo_EB_menos_H"])>1e-10:raise ValueError("Descriptor dinámico inconsistente.")
    save(ROOT/"resultados/verificacion.json",check)
    summary=dict(fecha="24/11/2026",np_ALAS_m=np_alas,x_ref_ALAS_m=xref,x_ac_HTP_m=xht,
                 margen_ref_ALAS=(np_alas-xref)/c,
                 min_margen_curva_fuel=float(min(v["margen_ALAS_np_constante"] for v in rows)),
                 max_cg_curva_pct_MAC=float(max(v["cg_pct_MAC"] for v in rows)),
                 curvas_carga=rows,convergencia=conv,nominal=nom,
                 modos_ALAS=read(ROOT/"datos/origen_modos_dinamicos.json")["modos"],
                 masas=bal["states"],elegido_yaw=yaw["elegido"],
                 neutro_ALAS_sensibilidad=rr["casos"][0],verificacion=check)
    save(ROOT/"resultados/resumen_revision.json",summary)
    generar_figuras(summary, 100 * ((np_alas - le) / c - .05), ROOT / "memoria")
    typst=shutil.which("typst")
    if typst:
        env={**os.environ,"XDG_CACHE_HOME":str(ROOT/"memoria/cache")}
        cp=subprocess.run([typst,"compile","--root",str(ROOT),str(ROOT/"Memoria_MD1_Final.typ"),str(ROOT/"Memoria_MD1_Final.pdf")],capture_output=True,text=True,encoding="utf-8",env=env)
        if cp.returncode:raise RuntimeError(cp.stderr)
    else:print("Typst no está disponible; la fuente de memoria se conserva para compilar.")
    print("Resumen, comprobaciones, figuras y memoria actualizados.")
if __name__=="__main__":generate()

