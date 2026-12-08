"""Entrada de casos, criterios explícitos y búsqueda acotada de predimensionado."""
from __future__ import annotations

import copy
import math
from itertools import product
import numpy as np
from flight import EPS, G, coefficients, condition, dynamics, interval, num, optional, required, static
from geometry import (VARIABLES, airplane_coefficients, geometry, lateral_trim, mass_properties,
                      roll_authority, sideslip_trim, stick_free, trim_long)


def case_list(project):
    cases = project["cases"]
    if not isinstance(cases,list) or not cases or len(cases)>100:
        raise ValueError("cases requiere de 1 a 100 casos.")
    names=[x["id"] for x in cases]
    if any(not isinstance(n,str) or not n.strip() for n in names) or len(set(names))!=len(names):
        raise ValueError("Cada id de caso debe ser un texto único no vacío.")
    return cases


def get_load(project, case):
    plane = project["aircraft"]
    load = case.get("load", project.get("loads",{}).get(case.get("load_id")))
    if not isinstance(load,dict):
        raise ValueError("Indique load o load_id válido en cada caso.")
    if "components" in load:
        parts=copy.deepcopy(load["components"])
        if project["model"]=="geometry":
            geo=project["geometry"]
            for k, a, length, station in (("h","Sh_m2","lh_m","xac_MAC"),
                                            ("v","Sv_m2","lv_m","xac_v_MAC")):
                mass_density=optional(geo,"kg_m2_"+k,0,0)
                if mass_density:
                    ac=required(case,station) if k=="h" else required(geo,station)
                    parts.append(dict(m_kg=mass_density*required(geo,a), x_m=
                                      plane["LEMAC_m"]+ac*plane["c_m"]+required(geo,length),
                                      z_m=optional(geo,"zv_m") if k=="v" else 0))
        result=mass_properties(parts,plane)
    else:
        result=dict(load)
    # Sensibilidad paramétrica: cambia CG conservando el tensor suministrado.
    if "cg_override_mac" in case:
        result["cg_mac"]=required(case,"cg_override_mac",-1,2)
        result.pop("cg_xyz_m",None)
    return result


def check_case(project, case, c, d, st, free, dyn, trims, lateral, roll, slips):
    cfg={**project.get("targets",{}),**case.get("targets",{})}
    names=set("""max_CL_imbalance sm_min Cn_b_min minus_Cl_b_min sm_max sm_free_min
        roll_acc_min_deg_s2 roll_rate_min_deg_s zeta_sp_min zeta_sp_max wn_sp_min wn_sp_max
        zeta_ph_min zeta_dr_min wn_dr_min roll_tau_max_s zeta_wn_dr_min spiral_double_min_s
        all_modes_stable""".split())
    if unknown:=sorted(cfg.keys()-names):
        raise ValueError("Criterios desconocidos: "+", ".join(unknown))
    if "all_modes_stable" in cfg and type(cfg["all_modes_stable"]) is not bool:
        raise ValueError("all_modes_stable debe ser true o false.")
    checks=[]
    def test(name,val,lim,norm,at_least=True, note=None):
        res = None if val is None else (val-lim)*(1 if at_least else -1)
        checks.append(dict(criterio=name, valor=val, limite=lim, sentido="min" if at_least else "max",
                           reserva=res, reserva_normalizada=(res/norm if res is not None else -1.),
                           cumple=bool(res is not None and res>=-1e-8), nota=note))
    if project["model"]=="derivatives":
        test("desequilibrio_CL_rel", abs(d["CL"]*c["Q"]*c["S"]/(c["m"]*G)-1),
             optional(cfg,"max_CL_imbalance",.05,0),.05,False,
             "Consistencia vertical de un trim aportado; no se recalculan mandos.")
    for name, val, key, floor, norm in (
        ("margen_MAC",st["margen_MAC"],"sm_min",0.,.05),
        ("Cn_beta",d["Cn_b"],"Cn_b_min",0.,.10),
        ("menos_Cl_beta",-d["Cl_b"],"minus_Cl_b_min",0.,.10)):
        test(name,val,max(2*EPS,optional(cfg,key,floor)),norm)
    if "sm_max" in cfg:
        test("margen_MAC_max",st["margen_MAC"],required(cfg,"sm_max"),.05,False)
    if "sm_free_min" in cfg:
        test("margen_mando_libre",None if free is None else free["margen_MAC"],
             required(cfg,"sm_free_min"),.05)
    for idx, tr in enumerate(trims):
        for k,value in tr["reservas"].items():
            test(f"trim[{idx+1}, n={tr['n']:g}] {k}",value,0.,10. if k.endswith("_deg") else .5)
    if case.get("oei") is not None:
        for k,value in lateral["reservas"].items():
            test("OEI "+k,value,0.,10. if k.endswith("_deg") else 1.)
    for r in slips:
        for k,value in r["reservas"].items():
            test(f"β={r['beta_deg']:g}° {k}",value,0.,10. if k.endswith("_deg") else 1.)
    for key,r,scale in (("roll_acc_min_deg_s2","alfa_p_min_deg_s2",10),
                          ("roll_rate_min_deg_s","p_cuasiestacionario_deg_s",10)):
        if key in cfg:
            test(key,roll[r] if roll is not None else None,required(cfg,key,0),scale)
    lat=dyn.get("lateral_con_yaw_damper",dyn["lateral"])
    modes=dyn["longitudinal"]["modos"]+lat["modos"]
    find={r["modo"]:r for r in modes}
    for n,mode,field,scale,sense in (
        ("zeta_sp_min","corto_periodo","zeta",.2,True),
        ("zeta_sp_max","corto_periodo","zeta",.2,False),
        ("wn_sp_min","corto_periodo","wn",.5,True),
        ("wn_sp_max","corto_periodo","wn",.5,False),
        ("zeta_ph_min","fugoide","zeta",.05,True),
        ("zeta_dr_min","balanceo_holandes","zeta",.1,True),
        ("wn_dr_min","balanceo_holandes","wn",.5,True),
        ("roll_tau_max_s","amortiguamiento_alabeo","tau_s",2.,False)):
        if n in cfg:
            row=find.get(mode)
            val=row[field] if row and (field!="tau_s" or row["estado"]=="estable") else None
            test(n,val,required(cfg,n,0),scale,sense)
    if "zeta_wn_dr_min" in cfg:
        row=find.get("balanceo_holandes")
        test("zeta_wn_dr_min", -row["sigma"] if row else None,required(cfg,"zeta_wn_dr_min",0),.1)
    if "spiral_double_min_s" in cfg:
        row=find.get("espiral")
        lim=required(cfg,"spiral_double_min_s",0)
        # Estabilidad o divergencia lenta: sigma <= ln(2)/tiempo.
        test("espiral_sigma_max",row["sigma"] if row else None,math.log(2)/max(lim,EPS),.05,False)
    if cfg.get("all_modes_stable",False):
        test("máxima parte real",max(r["sigma"] for r in modes),-2*EPS,.05,False)
    elif "spiral_double_min_s" in cfg:
        test("máxima parte real excepto espiral",max(r["sigma"] for r in modes if r["modo"]!="espiral"),
             -2*EPS,.05,False)
    return checks


def evaluate_case(project, case):
    c=condition(case,project["aircraft"],get_load(project,case))
    model=project["model"]
    free=None
    trims=[]
    g=None
    warnings=[]
    if model=="geometry":
        g=geometry(project,case,c)
        base=trim_long(c,project["geometry"],case,g)
        trims=[base]+[trim_long(c,project["geometry"],case,g,n) for n in case.get("trim_n",[])
                      if n!=1]
        d=airplane_coefficients(project,case,c,g,base)
        free=stick_free(c,d,g,case)
        if c["Mach"]>.75:
            warnings.append("Mach > 0,75: no se predicen ondas ni separación transónica; aportar derivados locales.")
        if not base["cumple"]:
            warnings.append("Trim fuera de límites: los modos son diagnóstico en un equilibrio formal.")
    elif model=="derivatives":
        d=coefficients(case["derivatives"])
        warnings.append("Equilibrio de referencia prescrito; no se deduce deflexión ni fuerzas de mando.")
        if abs(d["CL"]*c["Q"]*c["S"]/(c["m"]*G)-1)>.05:
            warnings.append("CL no reproduce el peso al 5 %: revise equilibrio de referencia.")
    else:
        raise ValueError("model debe ser geometry o derivatives.")
    st=static(c,d)
    gain=optional(project.get("geometry",{}),"yaw_gain_s",0,0,30)
    gain=optional(case,"yaw_gain_s",gain,0,30)
    sas=project.get("yaw_damper",{})
    dyn=dynamics(c,d,gain,optional(sas,"washout_s",4),optional(sas,"rudder_tau_s",.15))
    lat=None
    roll=None
    if case.get("oei") is not None and any(k not in case for k in ("beta_max_deg","da_deg","dr_deg")):
        raise ValueError("OEI requiere beta_max_deg, da_deg y dr_deg.")
    if "da_deg" in case:
        roll=roll_authority(case,np.array(dyn["lateral"]["A"]),np.array(dyn["lateral"]["B"]))
    if case.get("oei") is not None:
        lat=lateral_trim(c,d,case,case["oei"])
    slips=[sideslip_trim(c,d,case,beta) for beta in case.get("sideslip_deg",[])]
    checks=check_case(project,case,c,d,st,free,dyn,trims,lat,roll,slips)
    return dict(id=case["id"], fuente=case.get("source",project.get("source")),
                vuelo=c, geometria_local=g, derivadas=d, estatica=st, mando_libre=free,
                trim=trims, OEI=lat, resbalamiento=slips, control_alabeo=roll, dinamica=dyn, criterios=checks,
                avisos=warnings, cumple_criterios=all(x["cumple"] for x in checks))


def evaluate(project):
    rows=[]
    for ca in case_list(project):
        try:
            rows.append(evaluate_case(project,ca))
        except (ValueError,KeyError,TypeError,np.linalg.LinAlgError) as e:
            raise ValueError(f"Caso {ca['id']}: {e}") from e
    return dict(nombre=project.get("name","Estudio"), modelo=project["model"],
                geometria=project.get("geometry"), casos=rows,
                cumple_criterios=all(x["cumple_criterios"] for x in rows))


def scissors(project, n_cg=37, n_area=55):
    """Curvas de área mínima por CG y fase: estabilidad y trim por separado.
    Barrido delimitado y refinado; si hay varios intervalos, conserva el primero.
    """
    if project["model"]!="geometry":
        return []
    cfg=project.get("scissors",{})
    if cfg.get("enabled", True) is False:
        return []
    cg0,cg1=interval(cfg.get("cg_MAC",[.05,.57]),"scissors.cg_MAC")
    sh=project["geometry"]["Sh_m2"]
    a0,a1=interval(cfg.get("Sh_m2",[max(1.,.12*sh),2.0*sh]),"scissors.Sh_m2")
    if a0<=0:
        raise ValueError("scissors.Sh_m2 debe ser positiva.")
    p={**project,"geometry":dict(project["geometry"])}
    design=p["geometry"]
    grids=np.linspace(a0,a1,num=n_area)
    result=[]
    for orig in case_list(project):
        case={**orig}
        targets={**p.get("targets",{}),**case.get("targets",{})}
        for cg in np.linspace(cg0,cg1,num=n_cg):
            case["cg_override_mac"]=float(cg)
            def at(area):
                design["Sh_m2"]=area
                c=condition(case,p["aircraft"],get_load(p,case))
                # El diagrama permite explorar el CG pero conserva las
                # demás variables del diseño y no impone la dinámica.
                geo=geometry(p,case,c)
                tr=trim_long(c,design,case,geo)
                d=airplane_coefficients(p,case,c,geo,tr)
                sm=static(c,d)["margen_MAC"]-optional(targets,"sm_min")-EPS
                if "sm_free_min" in targets:
                    fr=stick_free(c,d,geo,case)
                    sm=min(sm,fr["margen_MAC"]-targets["sm_free_min"] if fr else -1.)
                tr_ok=tr["cumple"] and all(trim_long(c,design,case,geo,n)["cumple"] for n in case.get("trim_n",[]))
                return sm>=0,tr_ok
            found=[None,None]
            prev=float(grids[0])
            for ii,area in enumerate(grids.tolist()):
                yes=at(area)
                for j in range(2):
                    if found[j] is None and yes[j]:
                        l,h=prev,area
                        if ii:
                            for _ in range(13):
                                m=(l+h)/2
                                if at(m)[j]:
                                    h=m
                                else:
                                    l=m
                        found[j]=h
                if all(x is not None for x in found):
                    break
                prev=area
            result.append(dict(caso=case["id"],cg_MAC=float(cg),Sh_estabilidad_m2=found[0],
                               Sh_control_m2=found[1],Sh_elegida_m2=sh))
    return result


def robustify(project):
    """Escenarios explícitos aplicados como incrementos o reemplazos de entradas."""
    out={**project,"cases":[dict(x) for x in case_list(project)],"uncertainty":[]}
    for entry in project.get("uncertainty",[]):
        label=entry["id"]
        for base in case_list(project):
            if entry.get("cases") is not None and base["id"] not in entry["cases"]:
                continue
            b=copy.deepcopy(base)
            b["id"]=base["id"]+" / "+label
            for k,v in entry.get("scale",{}).items():
                b[k]=required(b,k)*num(v,k)
            for k,v in entry.get("set",{}).items():
                if k=="id":
                    raise ValueError("Un escenario no puede cambiar id.")
                b[k]=v
            out["cases"].append(b)
    case_list(out)
    return out


def halton(i, base):
    f=1.
    out=0.
    while i:
        i,v=divmod(i,base)
        f/=base
        out+=v*f
    return out


def size(project):
    if project.get("model")!="geometry":
        raise ValueError("Dimensionar requiere model=geometry.")
    p=robustify(project)
    s=p["sizing"]
    evaluate(p)  # validar entradas y geometría de partida antes de buscar
    bounds=s["bounds"]
    if not bounds or any(k not in VARIABLES for k in bounds):
        raise ValueError("Incluya al menos una variable de diseño admitida en sizing.bounds.")
    keys=list(bounds)
    lo,hi=np.array([interval(bounds[k],k) for k in keys]).T
    base=p["geometry"]
    x0=np.clip((np.array([required(base,k) for k in keys])-lo)/(hi-lo),0,1)
    budget=int(optional(s,"budget",320,20,12000))
    # Coste adimensional: referencia geométrica original; pesos editables.
    w=s.get("weights",{})
    def cost(g):
        terms={k:g[k]/base[k] for k in ("Sh_m2","Sv_m2","lh_m","lv_m",
                                        "elev_chord","rud_chord","ail_chord","ail_span")}
        for ar in ("AR_h","AR_v"):
            if ar in base:
                terms[ar]=g[ar]/base[ar]
        terms["yaw_gain_s"]=g.get("yaw_gain_s",0.)/2.
        terms["ih_deg"]=abs(g["ih_deg"])/5.
        defaults=dict(Sh_m2=1.,Sv_m2=1.,lh_m=.12,lv_m=.12,elev_chord=.12,
                      rud_chord=.12,ail_chord=.10,ail_span=.10,yaw_gain_s=.1,ih_deg=.04,AR_h=.12,AR_v=.12)
        return sum(required({**defaults,**w},k,0)*r for k,r in terms.items())
    cache={}
    history=[]
    best=None
    def trial(x):
        nonlocal best
        x=np.asarray(x).clip(0,1)
        key=tuple(x.round(10))
        if key in cache or len(cache)>=budget:
            return cache.get(key)
        design={**base,**dict(zip(keys,(lo+x*(hi-lo)).tolist()))}
        try:
            r=evaluate({**p,"geometry":design})
            fail=[(z["reserva_normalizada"],case["id"],z["criterio"])
                  for case in r["casos"] for z in case["criterios"] if not z["cumple"]]
            infeas=sum(v*v for v,*_ in fail)
            worst=sorted(fail)[:7]
            valid=r["cumple_criterios"]
        except (ValueError,KeyError,TypeError,np.linalg.LinAlgError) as e:
            infeas, worst, valid=1e8,[(None,"modelo",str(e))],False
        f=cost(design)
        score=(0,f) if valid else (1,infeas,f)
        cache[key]=(score,x,design,worst)
        if best is None or score<best[0]:
            best=cache[key]
            history.append(dict(evaluacion=len(cache),factible=valid,coste=f,violacion=infeas,geometria=design))
        return cache[key]
    trial(x0)
    primes=(2,3,5,7,11,13,17,19,23,29,31,37)
    for i in range(1,max(8,budget*32//100)):
        trial([halton(i,k) for k in primes[:len(keys)]])
    starts=sorted(cache.values(),key=lambda r:r[0])[:min(5,max(2,budget//80))]
    for index,origin in enumerate(starts):
        budget_end=len(cache)+(budget-len(cache))//(len(starts)-index)
        x=origin[1]
        r=origin
        step=.21
        while len(cache)<budget_end and step>.0015:
            improved=False
            for i,j in product(range(len(keys)),(-1,1)):
                n=x.copy()
                n[i]+=step*j
                result=trial(n)
                if result and result[0]<r[0]:
                    r=result
                    x=r[1]
                    improved=True
                if len(cache)>=budget_end:
                    break
            if not improved:
                step*=.5
    score,x,geo,worst=best
    ret=dict(estado="factible_en_escenarios" if score[0]==0 else "sin_factible_encontrado",
             evaluaciones=len(cache), presupuesto=budget, coste=cost(geo), geometria=geo,
             restricciones_incumplidas=worst, historial=history,
             nota="Búsqueda Halton y por coordenadas; no certifica óptimo global ni infactibilidad.")
    return ret,{**p,"geometry":geo}
