"""Derivadas AVL nuevas y balance lateral de un grado de libertad."""

from hashlib import sha256
from math import degrees, exp, radians, sqrt
import sys

from comun_md1 import G, STABILITY, atmosphere


def run_roll(case, config, db, field, result_dir):
    sys.path.insert(0,str(STABILITY))
    from modelo_avl import build_geometry, run_avl, standard_commands

    raw=case.data("avl/optimized_aircraft.avl").decode()
    geo=db["geometry"]
    area,span=geo["reference_area_m2"],geo["reference_span_m"]
    states={s["state"]:s for s in db["feasibility"]["mass_balance"]["states"]}
    take=states["maximum fuel takeoff"]
    arriving=states["flown landing"]
    landing_mass=db["characteristics"]["field_isa_sea_level"]["landing_mass_kg"]
    cl_ref=field["landing_ref_hot"]["clmax"]
    rho,sound,_=atmosphere(0,15)
    tow_speed=field["takeoff_ref_hot"]["v2_m_s"]
    approach_speed=1.23*sqrt(2*landing_mass*G/(rho*area*cl_ref))
    ix_tow=take["inertia_cg_kg_m2"]["ixx"]
    # Interpolación en masa de alabeo para MLW, conservando los estados exportados.
    delta=(landing_mass-arriving["mass_kg"])/(take["mass_kg"]-arriving["mass_kg"])
    ix_land=arriving["inertia_cg_kg_m2"]["ixx"]+delta*(ix_tow-arriving["inertia_cg_kg_m2"]["ixx"])
    results=[]
    for label,mass,speed,basecg,ix,flap,ih in (
            ("TO_10",take["mass_kg"],tow_speed,take["cg_m"],ix_tow,10,-4.3),
            ("TO_20",take["mass_kg"],tow_speed,take["cg_m"],ix_tow,20,-4.3),
            ("LDG_30",landing_mass,approach_speed,arriving["cg_m"],ix_land,30,-3.),
            ("LDG_40",landing_mass,approach_speed,arriving["cg_m"],ix_land,40,-3.)):
        q=.5*rho*speed**2
        cl=mass*G/(q*area)
        for panels,spacing in ((8,1.0),(12,.65)):
            geom,controls=build_geometry(raw,config,speed/sound,basecg,panels,spacing,
                                         flap=True, h_incidence=ih,leading_edge=True)
            aileron=controls["aileron"]
            for delta_deg in (0.,1.):
                cmd=standard_commands(controls,cl,flap_angle=flap)
                idx=cmd.index("X")
                cmd[idx:idx]=[f"{controls['slat']} {controls['slat']} 10",
                              f"{aileron} {aileron} {delta_deg:g}"]
                folder=result_dir/"avl"/f"{label}_{panels}x_{delta_deg:g}deg"
                st,ft=run_avl(folder,geom,cmd)
                assert abs(st["aileron"]-delta_deg)<1e-5 and abs(st["CLtot"]-cl)<2e-5
                assert abs(st["flap"]-flap)<1e-5 and abs(st["slat"]-10)<1e-5
                assert abs(st["Cmtot"])<2e-5
                if delta_deg==0:
                    st0=st
            deriv=st0[f"Cld{int(aileron[1:]):02d}"]*180/3.141592653589793
            measured=(st["Cl'tot"]-st0["Cl'tot"])/radians(1)
            assert abs(measured/deriv-1)<.06,(label,deriv,measured)
            assert st0["Clp"]<0
            tau=ix/(-q*area*span**2*st0["Clp"]/(2*speed))
            p_inf=-2*speed/span*deriv*radians(10)/st0["Clp"]
            def phi(time):
                return degrees(abs(p_inf)*(time-tau*(1-exp(-time/tau))))
            lo,hi=0.,60.
            for _ in range(42):
                mid=(lo+hi)/2
                if phi(mid)<30:
                    lo=mid
                else:
                    hi=mid
            results.append(dict(case=label,chordwise_panels=panels,span_spacing_m=spacing,
                                mass_kg=mass,speed_m_s=speed,ix_kg_m2=ix,flap_deg=flap,cl=cl,
                                aileron_sign_convention="AVL, abs used for response", cl_delta_a_per_rad=deriv,
                                cl_delta_a_fd_per_rad=measured, cl_p=st0["Clp"], roll_tau_s=tau,
                                p_steady_at_10deg_deg_s=degrees(abs(p_inf)), phi_after_4s_at_10deg_deg=phi(4),
                                time_to_30deg_at_10deg_s=(lo+hi)/2,
                                avl_total_panels=st0["Vortices"],
                                baseline_file_sha256=sha256((folder.parent/f"{label}_{panels}x_0deg"/"estabilidad.st").read_bytes()).hexdigest()))
    return results
