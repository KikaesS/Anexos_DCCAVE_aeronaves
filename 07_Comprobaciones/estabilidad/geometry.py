"""Estimación por componentes y verificación de control para diseño preliminar."""
from __future__ import annotations

import math
import numpy as np
from flight import (G, LAT_KEYS, SUPPLEMENT, coefficients, condition, interval,
                    num, optional, required, static)

RAD = math.pi/180
VARIABLES = ("Sh_m2", "Sv_m2", "lh_m", "lv_m", "elev_chord", "rud_chord",
             "ail_chord", "ail_span", "ih_deg", "yaw_gain_s", "AR_h", "AR_v")


def mass_properties(parts, plane):
    """x de estación aumenta hacia popa, y derecha, z hacia arriba.
    Inercias propias ya orientadas según ejes de estabilidad del caso.
    La geometría de estaciones también se suministra en ese sistema de ejes.
    """
    if not isinstance(parts, list) or not parts:
        raise ValueError("componentes: aporte una lista de componentes de masa.")
    rows = []
    for part in parts:
        m = required(part, "m_kg", 0)
        xyz = [required(part, "x_m"), optional(part, "y_m"), optional(part, "z_m")]
        I = [optional(part, t, 0, 0) for t in ("Ix", "Iy", "Iz")]
        ixz = optional(part, "Ixz")
        eig = np.linalg.eigvalsh([[I[0],0,-ixz],[0,I[1],0],[-ixz,0,I[2]]])
        if eig[0] < 0 or eig[2] > eig[0]+eig[1]+1e-6*eig[2]:
            raise ValueError("Tensor propio de un componente no físico.")
        rows.append((m, np.array(xyz), np.array(I), ixz))
    total = sum(row[0] for row in rows)
    if total < 1:
        raise ValueError("Masa total de componentes insuficiente.")
    cg = sum(m*xyz for m,xyz,*_ in rows)/total
    if abs(cg[1]) > 1e-4:
        raise ValueError("El modelo simétrico exige yCG=0.")
    I = np.zeros(3)
    cross = xy = yz = 0.
    for m, xyz, j, ixz in rows:
        # x_cuerpo=-x_estación y z_cuerpo=-z_estación; x*z conserva signo.
        x,y,z = xyz-cg
        I += j+m*np.array((y*y+z*z,x*x+z*z,x*x+y*y))
        cross += ixz+m*x*z
        xy += m*x*y
        yz += m*y*z
    if max(abs(xy), abs(yz)) > 1e-6*max(I):
        raise ValueError("La distribución de masas no es simétrica (Ixy o Iyz).")
    return dict(m_kg=total, cg_mac=float((cg[0]-required(plane,"LEMAC_m"))/required(plane,"c_m",1e-6)),
                Ix=float(I[0]), Iy=float(I[1]), Iz=float(I[2]), Ixz=float(cross),
                cg_xyz_m=cg.tolist())


def slope_finite(ar, sweep, mach, a0):
    """Goethert / Caughey (2.24), régimen subcrítico."""
    cos = math.cos(num(sweep,"sweep_deg",0,70)*RAD)
    t = math.pi*num(ar,"AR",.3,30)
    return t/(1+math.sqrt(1+(t/(num(a0,"a0",.1,15)*cos))**2*(1-mach*mach*cos*cos)))


def planform(area, ar, taper):
    b=math.sqrt(area*ar)
    root=2*area/(b*(1+taper))
    return {"envergadura_o_altura_m":b,"cuerda_raiz_m":root,"cuerda_punta_m":taper*root,
            "MAC_m":2*root/3*(1+taper+taper*taper)/(1+taper),"AR":ar}


def geometry(project, point, c):
    geo = project["geometry"]
    for key in VARIABLES:
        if key not in ("yaw_gain_s","AR_h","AR_v") or key in geo:
            required(geo, key)
    arw=c["b"]**2/c["S"]
    arh=optional(geo,"AR_h",4.5,.3,15)
    arv=optional(geo,"AR_v",1.75,.3,15)
    def slope(key, suffix, ar):
        if key in point:
            return required(point,key,.01,20)
        if c["Mach"]>.75:
            raise ValueError(f"Indique {key} explícitamente por encima de Mach 0,75.")
        return slope_finite(ar,optional(geo,"sweep_"+suffix+"_deg"),
                            c["Mach"],optional(geo,"a0_"+suffix,2*math.pi))
    aw,ah,av=slope("a_w","w",arw),slope("a_h","h",arh),slope("a_v","v",arv)
    eta = required(point,"eta_h",.05,1.5)
    etv = required(point,"eta_v",.05,1.5)
    diw=optional(point,"downwash_kappa",1.65,1,2)
    e=optional(point,"e_w",.82,.3,1)
    eps = optional(point,"deps_da",diw*aw/(math.pi*e*arw),0,.99)
    sidewash=optional(point,"dsigma_db",0,-.8,1.5)
    sh = required(geo,"Sh_m2",.01)
    sv = required(geo,"Sv_m2",.01)
    lh = required(geo,"lh_m",.01)
    lv = required(geo,"lv_m",.01)
    zh = required(geo,"zv_m",0)
    xw = required(point,"xac_MAC",-1,2)
    xv0 = required(geo,"xac_v_MAC",-1,2)
    dh = lh+(xw-c["cg"])*c["c"]
    dv = lv+(xv0-c["cg"])*c["c"]
    if min(dh,dv) <= .01:
        raise ValueError("Centro aerodinámico de cola debe estar detrás del CG.")
    re = required(geo,"elev_chord",.01,.95)
    rr = required(geo,"rud_chord",.01,.95)
    ra = required(geo,"ail_chord",.01,.95)
    la = required(geo,"ail_span",.01,.95)
    y1 = required(geo,"ail_start",0,.98)
    y2 = y1+la
    taper = required(geo,"wing_taper",.05,1)
    if y2 > 1:
        raise ValueError("El alerón excede la semienvergadura.")
    # Aproximación de flap plano delgado: 1-(theta-sen theta)/pi,
    # theta=acos(2f−1); factores de corrección prescritos por configuración.
    def eff(f, key):
        t = math.acos(2*f-1)
        return optional(point,key,.8,.05,1.2)*(1-(t-math.sin(t))/math.pi)
    te, tr, ta = eff(re,"factor_e"), eff(rr,"factor_r"), eff(ra,"factor_a")
    fs_h = optional(geo,"elev_span_fraction",.85,.1,1)
    fs_v = optional(geo,"rud_span_fraction",.85,.1,1)
    te *= fs_h
    tr *= fs_v
    cr = 2*c["S"]/(c["b"]*(1+taper))
    dy_area = cr*c["b"]/2*((y2-y1)-(1-taper)*(y2*y2-y1*y1)/2)
    int_yc = cr*c["b"]**2/4*((y2*y2-y1*y1)/2-(1-taper)*(y2**3-y1**3)/3)
    cla = 2*aw*ta*int_yc/(c["S"]*c["b"])
    return dict(aw=aw, ah=ah, av=av, eta=eta, etv=etv, eps=eps, dh=dh, dv=dv,
                zh=zh, sh=sh, sv=sv, xw=xw, te=te, tr=tr, cla=cla, sidewash=sidewash,
                planta_h=planform(sh,arh,optional(geo,"taper_h",.35,.05,1)),
                planta_v=planform(sv,arv,optional(geo,"taper_v",.32,.05,1)),
                Se=sh*re*fs_h, Sr=sv*rr*fs_v, Sa=2*dy_area*ra,
                VH=sh*lh/(c["S"]*c["c"]), VV=sv*lv/(c["S"]*c["b"]))


def trim_long(c, geo, point, g, n=1.):
    n = num(n, "factor de carga de trimado", .2, 5)
    # Sustentación de ala-fuselaje y cola; el Cm0 se refiere a xac del ala-fuselaje.
    qS = c["Q"]*c["S"]
    ct = n*c["m"]*G/qS
    cm0 = required(point,"Cm0") + optional(point,"Cm0_prop")
    cl0 = required(point,"CL0_w")
    k = g["eta"]*g["sh"]/c["S"]
    xw = g["xw"]
    lh_ac = g["dh"]+(c["cg"]-xw)*c["c"]
    chl = (cm0+(c["cg"]-xw)*ct)/(k*lh_ac/c["c"])
    clw = ct-k*chl
    alpha = (clw-cl0)/g["aw"]
    inc = (required(geo,"ih_deg",-20,20)+optional(point,"ih_offset_deg",0,-20,20))*RAD
    eps0 = optional(point,"eps0_deg",0,-20,30)*RAD
    de = (chl/g["ah"]-(1-g["eps"])*alpha-inc+eps0)/g["te"]
    cm = cm0+(c["cg"]-xw)*clw-k*g["dh"]/c["c"]*chl
    e_min,e_max = interval(point["de_deg"], "de_deg")
    w_min,w_max = interval(point["CL_w"], "CL_w")
    h_min,h_max = interval(point["CL_h"], "CL_h")
    a_min,a_max = interval(point["alpha_deg"], "alpha_deg")
    cd = (required(point,"CD0",.001)+required(point,"k_w",0)*clw**2
          + k*required(point,"k_h",0)*chl**2+optional(point,"k_de",0,0)*de**2)
    checks = {
        "elevador_inferior_deg": math.degrees(de)-e_min, "elevador_superior_deg": e_max-math.degrees(de),
        "CL_ala_inferior": clw-w_min, "CL_ala_superior": w_max-clw,
        "CL_cola_inferior": chl-h_min, "CL_cola_superior": h_max-chl,
        "alpha_inferior_deg": math.degrees(alpha)-a_min, "alpha_superior_deg": a_max-math.degrees(alpha)}
    t_req = qS*cd
    if "T_max_N" in point:
        checks["reserva_empuje_fraccion"] = required(point,"T_max_N",1)/t_req-1
    return dict(n=n, CL=ct, CL_ala=clw, CL_cola=chl, alpha_deg=math.degrees(alpha),
                de_deg=math.degrees(de), ih_deg=math.degrees(inc),
                CD=cd, T_requerido_N=t_req, residuo_CL=clw+k*chl-ct, residuo_Cm=cm,
                reservas=checks, cumple=all(x >= -1e-9 for x in checks.values()))


def airplane_coefficients(project, point, c, g, trim):
    geo = project["geometry"]
    x = c["cg"]-g["xw"]
    dc = g["dh"]/c["c"]
    k = g["eta"]*g["sh"]/c["S"]
    kv = g["etv"]*g["sv"]/c["S"]
    wa, ha = g["aw"], g["ah"]*(1-g["eps"])
    hq = 2*g["ah"]*dc
    hadot = hq*g["eps"] # retraso convectivo del downwash
    he = g["ah"]*g["te"]
    cdw = 2*required(point,"k_w",0)*trim["CL_ala"]
    cdh = 2*required(point,"k_h",0)*k*trim["CL_cola"]
    d = dict(CL=trim["CL"], CD=trim["CD"], CL_a=wa+k*ha, CD_a=cdw*wa+cdh*ha,
             Cm_a=x*wa-k*dc*ha, CL_q=k*hq, Cm_q=optional(point,"Cm_q_w")-dc*k*hq,
             CL_adot=k*hadot, Cm_adot=-dc*k*hadot, CL_de=k*he, Cm_de=-dc*k*he,
             CD_de=cdh*he+2*optional(point,"k_de")*trim["de_deg"]*RAD,
             CD_q=cdh*hq, CD_adot=cdh*hadot)
    b = c["b"]
    zl, ll = g["zh"]/b, g["dv"]/b
    y = -kv*g["av"]
    r = -y*g["tr"]
    base = point["lateral_wb"]
    for var, fy in (("b",y*(1+g["sidewash"])), ("p",2*zl*y), ("r",-2*ll*y), ("dr",r)):
        for prefix, factor in (("CY",1),("Cl",zl),("Cn",-ll)):
            key = prefix+"_"+var
            d[key] = optional(base,key)+factor*fy
    d.update(CY_da=optional(base,"CY_da"),Cl_da=g["cla"],
             Cn_da=g["cla"]*optional(point,"yaw_per_ail",-.1))
    for key in ("CL_M","CD_M","Cm_M","CT_u","Cm_u"):
        d[key] = optional(point,key)
    return coefficients(d)


def stick_free(c, d, g, spec):
    if "hinge" not in spec:
        return None
    hinge = spec["hinge"]
    ch_d = required(hinge,"Ch_de",None,-1e-5)
    float_per_alpha = -required(hinge,"Ch_a")*(1-g["eps"])/ch_d
    cla = d["CL_a"]+d["CL_de"]*float_per_alpha
    if cla <= EPS_LOCAL:
        raise ValueError("El modelo de bisagra da CL_alpha libre no positiva.")
    cm = d["Cm_a"]+d["Cm_de"]*float_per_alpha
    ret = static(c, {**d,"CL_a":cla,"Cm_a":cm})
    return {**ret,"de_por_alpha":float_per_alpha,
            "nota":"Flotación ideal cuasiestática. No implica fuerzas de mando ni dinámica libre."}


EPS_LOCAL=1e-8


def lateral_trim(c, d, point, oei=None):
    """Trim recto a p=r=0; phi prescrita o elegida en una malla. OEI sólo lateral."""
    oei = oei or {}
    thrust = optional(oei,"thrust_lost_N",0,0)
    drag = optional(oei,"drag_dead_N",0,0)
    y = optional(oei,"y_engine_m")
    qS = c["Q"]*c["S"]
    bias = np.array([optional(oei,"Y_N")/qS,
                     optional(oei,"L_Nm")/(qS*c["b"]),
                     ((thrust+drag)*y+optional(oei,"N_Nm"))/(qS*c["b"])])
    A = np.array([[d["CY_b"],d["CY_da"],d["CY_dr"]],
                  [d["Cl_b"],d["Cl_da"],d["Cl_dr"]],
                  [d["Cn_b"],d["Cn_da"],d["Cn_dr"]]])
    if np.linalg.cond(A)>1e8:
        return {"soluble":False,"cumple":False,"motivo":"Balance lateral singular.",
                "reservas":{"trim_lateral_singular":-1.}}
    bm = required(point,"beta_max_deg",.01,20)
    amin,amax = interval(point["da_deg"], "da_deg")
    rmin,rmax = interval(point["dr_deg"], "dr_deg")
    if "bank_range_deg" in oei:
        lo,hi=interval(oei["bank_range_deg"], "bank_range_deg")
        if not (-10<=lo<hi<=10):
            raise ValueError("bank_range_deg debe quedar entre -10 y 10 grados.")
        # Las tres variables son afines en sin(phi). Se evalúan los extremos
        # y cruces de las seis rectas de reserva normalizada: máximo global 1D.
        X = -np.linalg.solve(A,bias)/RAD
        Y = -np.linalg.solve(A,[c["m"]*G/qS,0,0])/RAD
        affine = [(X[0]+bm,Y[0],bm),(bm-X[0],-Y[0],bm),
                  (X[1]-amin,Y[1],amax-amin),(amax-X[1],-Y[1],amax-amin),
                  (X[2]-rmin,Y[2],rmax-rmin),(rmax-X[2],-Y[2],rmax-rmin)]
        norm=[(u/w,v/w) for u,v,w in affine]
        L,H=math.sin(lo*RAD),math.sin(hi*RAD)
        candidates=[L,H]
        candidates.extend((u2-u1)/(v1-v2) for i,(u1,v1) in enumerate(norm)
                          for u2,v2 in norm[i+1:] if abs(v1-v2)>1e-10 and L<=(u2-u1)/(v1-v2)<=H)
        banks=[math.asin(t)/RAD for t in candidates]
    else:
        banks=[optional(oei,"bank_deg",0,-10,10)]
    best=None
    for bank in banks:
        ext = bias+np.array([c["m"]*G*math.sin(bank*RAD)/qS,0,0])
        x = np.linalg.solve(A,-ext)
        beta,da,dr=x/RAD
        raw = [beta+bm,bm-beta,da-amin,amax-da,dr-rmin,rmax-dr]
        score = min(np.array(raw)/[bm,bm,amax-amin,amax-amin,rmax-rmin,rmax-rmin])
        if best is None or score>best[0]:
            best = score, dict(soluble=True,cumple=bool(min(raw)>=-1e-9),bank_deg=bank,beta_deg=beta,
                               da_deg=da,dr_deg=dr,Cn_externo=bias[2],
                               residuo_CY_Cl_Cn=(A@x+ext).tolist(),
                               reservas=dict(zip(["beta_min_deg","beta_max_deg","da_min_deg",
                                                  "da_max_deg","dr_min_deg","dr_max_deg"],raw)))
    return best[1]


def sideslip_trim(c, d, spec, beta_deg):
    """Resbalamiento rectilíneo impuesto, sin momentos externos ni giro."""
    beta_deg=num(beta_deg,"sideslip_deg",-20,20)
    beta=beta_deg*RAD
    ar=np.array([[d["Cl_da"],d["Cl_dr"]],[d["Cn_da"],d["Cn_dr"]]])
    if np.linalg.cond(ar)>1e8:
        return {"beta_deg":beta_deg,"soluble":False,"reservas":{"mandos_singulares":-1.}}
    da,dr=np.linalg.solve(ar,-beta*np.array([d["Cl_b"],d["Cn_b"]]))
    cy=d["CY_b"]*beta+d["CY_da"]*da+d["CY_dr"]*dr
    sinbank=-cy*c["Q"]*c["S"]/(c["m"]*G)
    if abs(sinbank)>1:
        return {"beta_deg":beta_deg,"soluble":False,"reservas":{"fuerza_lateral_imposible":-1.}}
    bank=math.asin(sinbank)/RAD
    a0,a1=interval(spec["da_deg"],"da_deg")
    r0,r1=interval(spec["dr_deg"],"dr_deg")
    da,dr=da/RAD,dr/RAD
    lim=optional(spec,"bank_abs_max_deg",5,0,15)
    return dict(beta_deg=beta_deg,soluble=True,bank_deg=bank,da_deg=da,dr_deg=dr,
                reservas=dict(bank_deg=lim-abs(bank),da_min_deg=da-a0,da_max_deg=a1-da,
                              dr_min_deg=dr-r0,dr_max_deg=r1-dr))


def roll_authority(spec, A_lat, B_lat):
    lo,hi=interval(spec["da_deg"], "da_deg")
    # Respuesta inicial (con Ixz) y régimen p_dot=0 ficticio a beta=r=0.
    initial=max(0., min(-lo,hi))*abs(B_lat[1,0])
    steady=initial/(-A_lat[1,1]) if A_lat[1,1]<-EPS_LOCAL else None
    return dict(alfa_p_min_deg_s2=initial, p_cuasiestacionario_deg_s=steady,
                nota="Autoridad inicial bilateral y p con beta,r fijados a cero; no es tiempo de maniobra.")
