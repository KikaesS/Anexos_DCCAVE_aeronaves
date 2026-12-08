"""Reintegración de la misión de transporte nominal y de sus reservas."""

from itertools import pairwise, product
from math import exp, sqrt
from statistics import median

from comun_md1 import G, atmosphere, trapz

NM = 1852.
MACH_LIMIT = .85
REQUIRED_DISTANCE = 5980 * NM
SCENARIOS = {
    "favorable": dict(parasite_scale=.95,cd_allowance=.0005,induced_scale=.95,wave_key="cd_wave_low",tsfc=.48),
    "central": dict(parasite_scale=1.,cd_allowance=.0015,induced_scale=1.,wave_key="cd_wave",tsfc=.50),
    "tsfc_exportada": dict(parasite_scale=1.,cd_allowance=.0015,induced_scale=1.,wave_key="cd_wave",tsfc=.5545),
    "prudente": dict(parasite_scale=1.05,cd_allowance=.0025,induced_scale=1.05,wave_key="cd_wave_high",tsfc=.55),
}


def principal(case, mass_zfw):
    records=[]
    mp = case.plot("mission_profile")
    force = case.plot("mission_aero_forces")[2]["series"][0]
    t = mp[0]["series"][0]["x"]
    ranges = case.plot("mission_flight_path")[0]["series"][0]
    mach = case.plot("mission_velocities")[1]["series"][0]
    h = mp[0]["series"][0]["y"]
    m = mp[1]["series"][0]["y"]
    tas = mp[2]["series"][0]["y"]
    assert list(t)==ranges["x"]==mach["x"]==force["x"]==mp[1]["series"][0]["x"]
    for i in range(len(t)):
        records.append(dict(time_s=t[i]*60, altitude_m=h[i]*.3048,mass_kg=m[i]*1000,
                            distance_m=ranges["y"][i]*NM,mach=mach["y"][i],
                            tas_m_s=tas[i]*NM/3600,thrust_n=force["y"][i]*1000))
    legs=[]
    for level_ft in (31000,33000,35000):
        points = [row for row in records if abs(row["altitude_m"] - level_ft*.3048)<.001
                  and row["mach"]>.80]
        if len(points)<3:
            raise ValueError(f"Faltan muestras en crucero a {level_ft} ft.")
        first,last=points[0],points[-1]
        legs.append(dict(level_ft=level_ft, altitude_m=first["altitude_m"], first=first,last=last,
                         dist_m=last["distance_m"]-first["distance_m"],
                         dt_s=last["time_s"]-first["time_s"], mach_alas=median(p["mach"] for p in points),
                         fuel_alas_kg=first["mass_kg"]-last["mass_kg"]))
    portions=[]
    for i, (a,b) in enumerate(zip([records[0]]+[leg["last"] for leg in legs],
                                  [leg["first"] for leg in legs]+[records[-1]])):
        portions.append(dict(name=("ascenso inicial","primer escalón","segundo escalón","descenso y llegada")[i],
                             fuel_kg=a["mass_kg"]-b["mass_kg"],
                             dist_m=b["distance_m"]-a["distance_m"], time_s=b["time_s"]-a["time_s"]))
    assert all(r["fuel_kg"]>=0 and r["dist_m"]>=0 and r["time_s"]>=0 for r in portions)
    before,after=records[0],records[-1]
    for key, check in (("distance_m","dist_m"),("time_s","dt_s")):
        total=sum(l[check] for l in legs)+sum(p["dist_m" if key=="distance_m" else "time_s"] for p in portions)
        assert abs(total - (after[key]-before[key])) < 1e-6
    trip_fuel=before["mass_kg"]-after["mass_kg"]
    assert abs(trip_fuel - sum(l["fuel_alas_kg"] for l in legs)-sum(p["fuel_kg"] for p in portions))<1e-6
    # Consumo del tramo de crucero con empuje y TSFC de ALAS, integrador aparte.
    tsfc={round(x,9):y for s in mp[3]["series"] for x,y in zip(s["x"],s["y"])}
    for leg in legs:
        points=[r for r in records if leg["first"]["time_s"] <= r["time_s"] <= leg["last"]["time_s"]]
        available=[r for r in points if round(r["time_s"]/60,9) in tsfc]
        assert len(available)==len(points)
        values=[tsfc[round(r["time_s"]/60,9)] for r in points]
        flows=[r["thrust_n"]*c/(G*3600) for c,r in zip(values,points)]
        leg["tsfc_kg_kgf_h"]=median(values)
        leg["fuel_quadrature_kg"]=trapz([r["time_s"] for r in points],flows)
        leg["quadrature_vs_alas_pct"]=100*(leg["fuel_quadrature_kg"]/leg["fuel_alas_kg"]-1)
    return dict(legs=legs,noncruise=portions,records=records,distance_m=after["distance_m"],
                time_s=after["time_s"],takeoff_kg=before["mass_kg"],landing_kg=after["mass_kg"],
                trip_kg=trip_fuel,reserve_kg=after["mass_kg"]-mass_zfw)


def burn_backward(m_end, time_s, q_area, tsfc, cd, *, dt_max=120):
    """Reconstruye masa al inicio de un tramo a velocidad y altitud fijas."""
    n=max(1,int(time_s/dt_max)+1)
    dt=time_s/n
    def flow(m):
        return tsfc*q_area*cd(m*G/q_area)/(G*3600)
    m=m_end
    for _ in range(n):
        a=flow(m)
        b=flow(m+dt*a/2)
        c=flow(m+dt*b/2)
        d=flow(m+dt*c)
        m+=dt*(a+2*b+2*c+d)/6
    return m


def integrate(route, polar, area, zfw, mtow, mlw, capacity, scenario, *,
              mach=.85, distance=REQUIRED_DISTANCE, dt_max=120):
    rows=route["legs"]
    noncruise=route["noncruise"]
    nominal_cruise_dist=sum(l["dist_m"] for l in rows)
    scale=(distance-sum(p["dist_m"] for p in noncruise))/nominal_cruise_dist
    if scale <= 0:
        raise ValueError("La distancia es menor que la de los tramos no integrados.")
    def conditions(altitude, speed_mach):
        density,sound,_=atmosphere(altitude)
        v=sound*speed_mach
        return v,.5*density*v*v*area
    speeds=[conditions(l["altitude_m"],mach) for l in rows]
    durations=[l["dist_m"]*scale/v for l,(v,_) in zip(rows,speeds)]
    time=sum(durations)+sum(r["time_s"] for r in noncruise)
    c=scenario["tsfc"]

    def cruise_burn(end, duration, altitude, q_area):
        return burn_backward(end,duration,q_area,c,
                             lambda cl:polar.cd(mach,cl,altitude,scenario),dt_max=dt_max)

    # Reservas sumadas en el orden inverso al vuelo hipotético desde destino.
    low_cd0=.017*scenario["parasite_scale"]+.001
    low_k=.052*scenario["induced_scale"]
    def low_speed_cd(cl):
        return low_cd0+low_k*cl**2
    hold_mass=zfw*exp(.9*c*2*sqrt(low_cd0*low_k)*.5)
    v_alt,q_alt=conditions(10000*.3048,.45)
    alt_mass=burn_backward(hold_mass,33*NM/v_alt,q_alt,.95*c,low_speed_cd,dt_max=dt_max)+250
    arrival=cruise_burn(alt_mass,.10*time,rows[-1]["altitude_m"],speeds[-1][1])
    assert arrival > alt_mass > hold_mass > zfw

    mass=arrival+noncruise[-1]["fuel_kg"]
    phases=[]
    for i in reversed(range(len(rows))):
        before=cruise_burn(mass,durations[i],rows[i]["altitude_m"],speeds[i][1])
        phases.append(dict(level_ft=rows[i]["level_ft"],distance_nmi=rows[i]["dist_m"]*scale/NM,
                           duration_h=durations[i]/3600,fuel_kg=before-mass,
                           start_kg=before,end_kg=mass,cl_initial=before*G/speeds[i][1],
                           cl_final=mass*G/speeds[i][1]))
        mass=before+noncruise[i]["fuel_kg"]
    return dict(mach=mach,distance_nmi=distance/NM,time_h=time/3600,nocruise_fuel_kg=sum(
                r["fuel_kg"] for r in noncruise),takeoff_kg=mass,trip_kg=mass-arrival,
                loaded_fuel_kg=mass-zfw,landing_kg=arrival,landing_margin_kg=mlw-arrival,
                reserve_kg=arrival-zfw,hold_kg=hold_mass-zfw,alternate_kg=alt_mass-hold_mass,
                contingency_kg=arrival-alt_mass,mtow_margin_kg=mtow-mass,
                tank_margin_kg=capacity-(mass-zfw),phases=list(reversed(phases)))


def verify_mission(case, polar, area, zfw, mtow, mlw, capacity):
    route=principal(case,zfw)
    results=[]
    for (name,scenario),mach in product(SCENARIOS.items(),(.82,.85)):
        results.append(dict(scenario=name,**scenario,**integrate(route,polar,area,zfw,mtow,mlw,capacity,scenario,mach=mach)))
    normal=next(r for r in results if r["scenario"]=="central" and r["mach"]==MACH_LIMIT)
    check=integrate(route,polar,area,zfw,mtow,mlw,capacity,SCENARIOS["central"],dt_max=60)
    assert abs(normal["takeoff_kg"]-check["takeoff_kg"])<.1
    threshold={}
    for mach in (.82,.85):
        lo,hi=.35,.70
        for _ in range(36):
            mid=(lo+hi)/2
            scen={**SCENARIOS["central"],"tsfc":mid}
            row=integrate(route,polar,area,zfw,mtow,mlw,capacity,scen,mach=mach)
            if row["mtow_margin_kg"] > 0:
                lo=mid
            else:
                hi=mid
        threshold[str(mach)]=(lo+hi)/2
    return dict(alas=route,independent=results,max_tsfc_for_mtow=threshold,
                integration_refinement_kg=abs(normal["takeoff_kg"]-check["takeoff_kg"]))
