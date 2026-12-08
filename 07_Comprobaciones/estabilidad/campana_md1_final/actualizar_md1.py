"""Campaña MD-1 final: insumos originales ALAS, AVL y dinámica de avión rígido."""
from __future__ import annotations
import argparse, copy, csv, hashlib, json, math, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from flight import G, isa, condition, dynamics, coefficients
from geometry import slope_finite, lateral_trim
from study import evaluate
from report import publish
from modelo_avl import build_geometry, run_avl, standard_commands, body_to_stability, values

def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def save(p,obj):
    Path(p).write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
def tensor(row):
    t=row["inertia_cg_kg_m2"]
    return np.array([[t["ixx"],-t["pxy"],-t["pxz"]],[-t["pxy"],t["iyy"],-t["pyz"]],[-t["pxz"],-t["pyz"],t["izz"]]])
def shift(m,x):
    x=np.asarray(x)
    return m*((x@x)*np.eye(3)-np.outer(x,x))
def physical(t):
    eig=np.linalg.eigvalsh(t)
    if eig[0]<=0 or eig[2]>eig[0]+eig[1]+1e-7*eig[2]:
        raise ValueError("Tensor no físico.")
def mass_at(db,m):
    """Estados originales exactos; intermedios: primeros momentos de curva y segundos interpolados."""
    bal=db["feasibility"]["mass_balance"]
    states=sorted([r for r in bal["states"] if r["state"]!="operating empty"],key=lambda r:r["mass_kg"])
    for r in bal["states"]:
        if abs(m-r["mass_kg"])<1e-5:
            return np.array(r["cg_m"]),tensor(r),"Estado original ALAS: "+r["state"]
    dry=states[0]; mf=m-dry["mass_kg"]
    if not states[0]["mass_kg"]<=m<=states[-1]["mass_kg"]:
        raise ValueError("Masa fuera de los estados originales de ALAS.")
    curve=bal["fuel_cg_curve"]; weights=[r["fuel_kg"] for r in curve]
    moment=np.array([np.interp(mf,weights,[r["fuel_kg"]*r["cg_m"][i] for r in curve]) for i in range(3)])
    cg=(dry["mass_kg"]*np.array(dry["cg_m"])+moment)/m
    lo,hi=next((a,b) for a,b in zip(states,states[1:]) if a["mass_kg"]<=m<=b["mass_kg"])
    w=(m-lo["mass_kg"])/(hi["mass_kg"]-lo["mass_kg"])
    J=(1-w)*(tensor(lo)+shift(lo["mass_kg"],lo["cg_m"]))+w*(tensor(hi)+shift(hi["mass_kg"],hi["cg_m"]))
    t=J-shift(m,cg);physical(t)
    return cg,t,"CG: primer momento de curva ALAS; tensor: segundos momentos interpolados entre estados ALAS (aproximación)."

CORE={"CL_a":"CLa","CD_a":"CDa","Cm_a":"Cma","CL_q":"CLq","CD_q":"CDq","Cm_q":"Cmq",
"CY_b":"CYb","Cl_b":"Clb","Cn_b":"Cnb","CY_p":"CYp","Cl_p":"Clp","Cn_p":"Cnp","CY_r":"CYr","Cl_r":"Clr","Cn_r":"Cnr"}
def derivatives(st,ctrl,cl,db,mach,md,eps,cg):
    d={k:st[v] for k,v in CORE.items()}
    a=db["aerodynamics"];g=db["geometry"];s=g["reference_area_m2"];c=g["mean_aerodynamic_chord_m"]
    if mach>.75:
        p=a["trimmed_design_point"];k=a["k_factor"];c1=a["linear_lift_drag_coefficient"]
        cd=p["cd"]+c1*(cl-p["cl"])+k*(cl*cl-p["cl"]**2)
    else:
        p=a["clean_polar_low_speed"];k=p["k_factor"];c1=0.;cd=p["cd0"]+k*cl**2
    d.update(CL=cl,CD=cd,CD_a=(c1+2*k*cl)*d["CL_a"],**md)
    for suffix,name,prefixes,sgn in [("de","elevator",("CL","CD","Cm"),1),("da","aileron",("CY","Cl","Cn"),-1),("dr","rudder",("CY","Cl","Cn"),-1)]:
        idx=int(ctrl[name][1:])
        for prefix in prefixes:
            d[prefix+"_"+suffix]=sgn*math.degrees(st[f"{prefix}d{idx:02d}"])
    # Centro aerodinámico HTP integrado del modelo ALAS, no su CG estructural.
    lh=(68.15326298490892-cg[0])/c
    sh=g["h_stab_area_m2"]
    ah=slope_finite(21.0866**2/sh,37.3,mach,2*math.pi)
    clqh=2*.9*sh/s*ah*lh
    d["CL_adot"]=eps*clqh
    d["Cm_adot"]=-d["CL_adot"]*lh
    if d["Cm_de"]>=0 or d["Cl_da"]<=0 or d["Cn_dr"]>=0:
        raise ValueError("Signos de mandos incompatibles con el convenio del motor dinámico.")
    return {k:float(v) for k,v in d.items()}

def verify_inputs(db,cfg,raw):
    geo=db["geometry"];head=[float(v) for v in raw.splitlines()[3].split()]
    expected=[geo["reference_area_m2"],geo["mean_aerodynamic_chord_m"],geo["reference_span_m"]]
    if not np.allclose(head,expected,rtol=1e-10,atol=1e-8):raise ValueError("Referencias AVL y ALAS distintas.")
    if abs(geo["reference_span_m"]-65)>1e-6 or abs(geo["reference_area_m2"]-519.683321872)>1e-6:
        raise ValueError("Esta campaña requiere MD1_ih30 final, no la compatibilidad ALAS 1.4.")
    if cfg["geometry"]["wing"]["root_airfoil"]!="rae2822" or cfg["geometry"]["empennage"]["hstab_root_twist_deg"]!=-3:
        raise ValueError("Perfil/reglaje distintos del avión final.")
    states={r["state"]:r for r in db["feasibility"]["mass_balance"]["states"]}
    for r in states.values():physical(tensor(r))
    if abs(states["zero fuel"]["mass_kg"]+db["feasibility"]["fuel_loading"]["analyzed_carried_fuel_kg"]-states["flown takeoff"]["mass_kg"])>1e-5:
        raise ValueError("Balance de masas de despegue no cierra.")
    return states

def ground(db,cfg,le):
    c=db["geometry"]["mean_aerodynamic_chord_m"]
    lg=cfg["landing_gear"];L=lg["reference_station_fuselage_length_m"]
    xn=L*lg["reference_nlg_x_fraction"];xm=L*sum(lg["reference_mlg_x_fractions"])/len(lg["reference_mlg_x_fractions"])
    fmin=cfg["mass_model"]["pct_load_nlg_min"]
    return dict(x_nlg_m=xn,x_mlg_efectivo_m=xm,criterio_minimo_morro=fmin,
                cg_trasero_pct_MAC=100*(xm-fmin*(xm-xn)-le)/c,
                supuesto="Reacción equivalente con carga igual entre las cuatro patas principales; no es modelo elástico del tren.",
                estados=[dict(estado=r["state"],masa_kg=r["mass_kg"],cg_pct_MAC=r["cg_pct_mac"],fraccion_morro=(xm-r["cg_m"][0])/(xm-xn)) for r in db["feasibility"]["mass_balance"]["states"]])

def run():
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument("--verificar",action="store_true",help="comprobar solo los insumos")
    args=pa.parse_args()
    db=read(ROOT/"datos/design_database.json");cfg=read(ROOT/"datos/MD1_configuracion_final_ALAS.json")
    raw=(ROOT/"datos/avl_linear_cruise/avl/optimized_aircraft.avl").read_text(encoding="ascii")
    states=verify_inputs(db,cfg,raw)
    if args.verificar:
        print("MD1_ih30: referencias geométricas, perfiles, tensores y balance de combustible coherentes.");return
    geo=db["geometry"];s,b,c=geo["reference_area_m2"],geo["reference_span_m"],geo["mean_aerodynamic_chord_m"]
    le=states["zero fuel"]["cg_m"][0]-.01*c*states["zero fuel"]["cg_pct_mac"]
    p=dict(name="MD-1 final / ALAS MD1_ih30 / estimación independiente AVL",model="derivatives",
           aircraft=dict(S_m2=s,b_m=b,c_m=c,LEMAC_m=le),targets=dict(sm_min=.05,all_modes_stable=True),cases=[])
    ev=dict(estado="Modelo de anteproyecto rígido; no validación transónica ni certificación.",
            referencias=dict(S_m2=s,b_m=b,c_m=c,LEMAC_m=le),
            base_ALAS=dict(modos=read(ROOT/"datos/origen_modos_dinamicos.json"),static_margin_reference=db["aerodynamics"]["static_margin"],
                           x_neutro_m=38.75501978872782,
                           margen_TOW_ruta=(38.75501978872782-states["flown takeoff"]["cg_m"][0])/c,
                           findings=db["feasibility"]["findings"]),
            casos=[],ground=ground(db,cfg,le),incertidumbres=["Derivadas AVL de superficies sustentadoras: fuselaje y góndolas no incluidos.",
                "M 0.85: modelo potencial lineal; no ondas de choque ni separación.",
                "Retardo de estela epsilon_alpha=0.37; sensibilidad 0.25-0.55.",
                "Inercias intermedias interpoladas; sensibilidad +/-20%.",
                "Topes supuestos: elevador +/-25 grados, alerón +/-20, timón +/-30, beta +/-5.",
                "Baja velocidad limpia; no valida configuración hipersustentada ni VMC certificada.",
                "Sin modelo propulsivo de derivadas en velocidad: CT_u=Cm_u=0."])
    # Estados de carga reales donde existen; crucero de diseño y final de misión limpio.
    specs=[("crucero_diseno",geo["cruise_point_mid_cruise_mass_kg"],.85,10668,10,.70),
           ("crucero_grueso",geo["cruise_point_mid_cruise_mass_kg"],.85,10668,8,1.05),
           ("crucero_fino",geo["cruise_point_mid_cruise_mass_kg"],.85,10668,12,.50),
           ("crucero_MTOW",states["maximum fuel takeoff"]["mass_kg"],.85,10668,10,.70),
           ("crucero_llegada",states["flown landing"]["mass_kg"],.85,10668,10,.70),
           ("baja_limpia_TOW_ruta",states["flown takeoff"]["mass_kg"],.3,0,10,.70),
           ("baja_limpia_llegada",states["flown landing"]["mass_kg"],.3,0,10,.70)]
    for tag,m,mach,h,nch,spacing in specs:
        rho,sound=isa(h);q=.5*rho*(sound*mach)**2;cl=m*G/(q*s)
        cg,t,method=mass_at(db,m)
        geometry,ctrl=build_geometry(raw,cfg,mach,cg,nch,spacing,h_incidence=-3.)
        st,ft=run_avl(ROOT/"avl"/tag,geometry,standard_commands(ctrl,cl))
        if abs(st["CLtot"]-cl)>2e-5 or abs(st["Cmtot"])>1e-5:raise ValueError("Trim AVL sin cerrar.")
        # Derivadas Mach a alfa y mandos fijos. No añadir dos veces el término de q.
        other=[]
        for suffix,mm in [("menos",mach-.01),("mas",mach+.01)]:
            ge,ct=build_geometry(raw,cfg,mm,cg,nch,spacing,h_incidence=-3.)
            ss,_=run_avl(ROOT/"avl"/(tag+"_M_"+suffix),ge,standard_commands(ct,cl,fixed=(st["Alpha"],st["elevator"])))
            other.append(ss)
        md={dst:(other[1][src]-other[0][src])/.02 for dst,src in [("CL_M","CLtot"),("CD_M","CDind"),("Cm_M","Cmtot")]}
        ts=body_to_stability(t,st["Alpha"]);physical(ts)
        load=dict(m_kg=m,cg_mac=float((cg[0]-le)/c),Ix=float(ts[0,0]),Iy=float(ts[1,1]),Iz=float(ts[2,2]),Ixz=float(-ts[0,2]))
        ds=derivatives(st,ctrl,cl,db,mach,md,.37,cg)
        case=dict(id=tag,alt_m=h,Mach=mach,load=load,derivatives=ds,
                  source="Geometría y masas del caso MD1_ih30, nuevos derivados AVL. "+method)
        p["cases"].append(case)
        ev["casos"].append(dict(id=tag,masa_kg=m,cg_m=cg.tolist(),metodo_inercial=method,
                           alpha_deg=st["Alpha"],elevator_deg=st["elevator"],ih_deg=-3.,
                           CL=st["CLtot"],Cm_residuo=st["Cmtot"],paneles=st["Vortices"],Xnp_AVL_m=st["Xnp"],
                           margen_AVL=-st["Cma"]/st["CLa"],trim_dentro_tope_supuesto=abs(st["elevator"])<=25))
        print(tag,"SM",round(-st["Cma"]/st["CLa"],4),"alpha",st["Alpha"],"de",st["elevator"],flush=True)
        if tag=="crucero_diseno":
            for label,eps in [("estela_baja",.25),("estela_alta",.55)]:
                v=copy.deepcopy(case);v["id"]=label
                v["derivatives"]=derivatives(st,ctrl,cl,db,mach,md,eps,cg);p["cases"].append(v)
            for label,factor in [("inercia_menos20",.8),("inercia_mas20",1.2)]:
                v=copy.deepcopy(case);v["id"]=label
                for key in ["Ix","Iy","Iz","Ixz"]:v["load"][key]*=factor
                p["cases"].append(v)
    results=evaluate(p)
    save(ROOT/"caso_md1_final.json",p);save(ROOT/"resultados/evidencia.json",ev)
    publish(ROOT/"resultados",p,results,[])
    # Perturbación independiente que fija las unidades de las derivadas de mando.
    pilot=ROOT/"avl/crucero_diseno"
    pst=values((pilot/"estabilidad.st").read_text())
    ctl={"aileron":"D1","elevator":"D2","rudder":"D3"}
    run_avl(ROOT/"avl/verificacion_elevador",(pilot/"plane.avl").read_text(),
            standard_commands(ctl,pst["CLtot"],fixed=(pst["Alpha"],pst["elevator"]+.25)))
    # OEI: equilibrio lateral al variar V, limpio, masa/cg de despacho exactos.
    base=next(q for q in p["cases"] if q["id"]=="baja_limpia_TOW_ruta")
    oei=[]
    for v in [90.,100.,110.,120.]:
        rho,a=isa(0);mach=v/a;mass=base["load"]["m_kg"];cg,t,method=mass_at(db,mass);cl=mass*G/(.5*rho*v*v*s)
        ge,ct=build_geometry(raw,cfg,mach,cg,10,.70,h_incidence=-3.)
        st,_=run_avl(ROOT/"avl"/f"OEI_{int(v)}",ge,standard_commands(ct,cl))
        ds=derivatives(st,ct,cl,db,mach,{},.37,cg)
        cond=condition(dict(alt_m=0,V_m_s=v),p["aircraft"],base["load"])
        # Empuje estático nominal: cota de momento, sin mapear pérdida de empuje con velocidad.
        ext=dict(thrust_lost_N=299800.,drag_dead_N=0.,y_engine_m=20.1272,bank_range_deg=[-5,5])
        limits=dict(beta_max_deg=5.,da_deg=[-20.,20.],dr_deg=[-30.,30.])
        for eff in [1.,.7]:
            dd=dict(ds)
            for key in ["CY_dr","Cl_dr","Cn_dr"]:dd[key]*=eff
            tr=lateral_trim(cond,dd,limits,ext)
            oei.append(dict(TAS_m_s=v,eficacia_timon=eff,CL=cl,alpha_deg=st["Alpha"],**tr))
    save(ROOT/"resultados/control_OEI_limpio.json",dict(estado="Exploración académica de equilibrio lateral limpio. No VMC ni ascenso OEI.",hipotesis=ev["incertidumbres"],casos=oei))
    # Ganancia mínima de una malla: objetivo local zeta_DR >= .15 y todos los polos laterales estables.
    base=p["cases"][0];cond=condition(base,p["aircraft"],base["load"]);sweep=[]
    for gain in np.linspace(0,4,81):
        dy=dynamics(cond,coefficients(base["derivatives"]),float(gain),4,.15)
        block=dy.get("lateral_con_yaw_damper",dy["lateral"])
        dr=next((m for m in block["modos"] if m["modo"]=="balanceo_holandes"),None)
        sweep.append(dict(ganancia_s=float(gain),estable=block["estable_asintotico"],zeta_DR=None if dr is None else dr["zeta"],modos=block["modos"]))
    valid=[v for v in sweep if v["estable"] and v["zeta_DR"] is not None and v["zeta_DR"]>=.15]
    save(ROOT/"resultados/amortiguador.json",dict(objetivo="zeta_DR >=0.15: objetivo de estudio, no requisito reglamentario.",washout_s=4.,actuador_tau_s=.15,
         nominal_elegido=valid[0] if valid else None,barrido=sweep))
    checks=dict(casos=len(results["casos"]),todos_trim_cerrados=all(abs(v["Cm_residuo"])<=1e-5 for v in ev["casos"]),
                max_error_CL_peso=max(abs(r["derivadas"]["CL"]*r["vuelo"]["Q"]*s/(r["vuelo"]["m"]*G)-1) for r in results["casos"]),
                elementos_fuente="SHA256 en datos/trazabilidad.json",pruebas_matematicas="verificar.py en raíz")
    save(ROOT/"resultados/verificacion.json",checks)
    print("Campaña final escrita:",ROOT/"resultados/informe.html")
if __name__=="__main__":run()

