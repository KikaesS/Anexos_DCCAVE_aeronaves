"""Comprobaciones estáticas muy simplificadas, sin trim ni dinámica."""
import math
from .atmosfera import isa


def centro_gravedad(masas_y_x):
    """xCG=sum(m_i*x_i)/sum(m_i)."""
    total=sum(m for m,x in masas_y_x)
    if total<=0 or any(m<0 for m,x in masas_y_x):
        raise ValueError("Masas inválidas para el centro de gravedad")
    return sum(m*x for m,x in masas_y_x)/total


def comprobar(cfg, geometry, pesos, mission, m0, punto, mapa):
    if cfg.get('control',{}).get('activo',False):
        from .control import evaluar
        integrated=evaluar(cfg,geometry,pesos,mission,m0,punto)
        # Mantener la precomprobación de timón OEI como verificación adicional.
        legacy_cfg={**cfg,'control':{'activo':False}}
        old=comprobar(legacy_cfg,geometry,pesos,mission,m0,punto,mapa)
        integrated.update({k:old[k] for k in ('sv_oei_min_aprox_m2','sv_instalada_m2')})
        return integrated
    st=cfg["estabilidad"]
    g=cfg["geometria"]
    lf=geometry["fuselaje"]["longitud_m"]
    wing=geometry["ala"]
    mac=wing["mac_m"]
    le=st["x_lemac_fraccion_lf"]*lf
    xnp=st["xac_wf_mac"]+st["eta_h"]*(st["a_h_por_rad"]/st["a_wf_por_rad"])*(1-st["downwash_derivada"])*g["vh"]+st["correccion_fuselaje_mac"]
    parts=[(pesos["vacio_sin_crew_kg"],st["x_vacio_fraccion_lf"]*lf),
           (pesos["crew_real_kg"],st["x_crew_fraccion_lf"]*lf),
           (pesos["interior_adicional_kg"],st["x_vvip_fraccion_lf"]*lf),
           (pesos["sistemas_adicionales_kg"],st["x_sistemas_fraccion_lf"]*lf),
           (pesos["redundancia_adicional_kg"],st["x_redundancia_fraccion_lf"]*lf)]
    fuel0=mission["combustible_vuelo_kg"]
    fuel_landing=mission.get('combustible_destino_kg',fuel0-mission["trip_kg"])
    cases=[]
    for payload_name,payload_x in [("nominal",st["x_payload_fraccion_lf"]),("delantero",st["x_payload_delantero_fraccion_lf"]),("trasero",st["x_payload_trasero_fraccion_lf"])]:
        for fuel_name,fuel in [("despegue",fuel0),("destino",fuel_landing),("sin fuel util",0)]:
            cg=centro_gravedad(parts+[(pesos["payload_kg"],payload_x*lf),(fuel,le+st["x_fuel_fraccion_mac"]*mac)])
            cgmac=(cg-le)/mac
            cases.append({"caso":payload_name+" / "+fuel_name,"x_cg_m":cg,"x_cg_mac":cgmac,"margen_estatico":xnp-cgmac})
    ap=cfg["aeropuerto"]
    atm=isa(ap["altitud_m"],ap["delta_isa_k"])
    v=ap["factor_v2_vs"]*math.sqrt(2*punto["ws_n_m2"]/(atm["rho_kg_m3"]*cfg["aerodinamica"]["clmax_to"]))
    q=0.5*atm["rho_kg_m3"]*v*v
    alpha,_=mapa.evaluar(ap["altitud_m"],v/atm["a_m_s"])
    alpha*=min(1.0,atm["rho_kg_m3"]/isa(ap["altitud_m"])["rho_kg_m3"])
    # Empuje de UN motor crítico, sin multiplicar por (N-1)/N.
    lost_thrust=geometry["propulsion"]["empuje_motor_neto_n"]*alpha
    y=st["y_motor_fraccion_semienvergadura"]*wing["envergadura_m"]/2
    lv=geometry['empenajes'].get('brazo_vertical_m',g['brazo_vertical_m'])
    sv_req=lost_thrust*y/(q*lv*abs(st["cy_delta_r_por_rad"])*math.radians(st["delta_r_max_deg"]))
    return {"x_np_mac":xnp,"casos_cg":cases,"margen_estatico_min":min(r["margen_estatico"] for r in cases),
            "sv_oei_min_aprox_m2":sv_req,"sv_instalada_m2":geometry["empenajes"]["vertical_m2"],
            "nota":"CG por estaciones supuestas, fuel en una estación equivalente; punto neutro lineal sin trim. OEI omite sideslip y motor parado."}
