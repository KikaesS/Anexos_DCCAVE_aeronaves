"""Verificación de masas, coordenadas de referencia y centrado del MD-1."""

import csv
from xml.etree import ElementTree

from comun_md1 import GEAR, STABILITY, read_json


def check_masses(case, db, area, mac):
    cpacs=ElementTree.fromstring(case.data("cpacs/optimized_aircraft.cpacs.xml"))
    ref=cpacs.find(".//aircraft/model/reference")
    assert ref is not None
    x_ref=float(ref.findtext("point/x"))
    assert abs(float(ref.findtext("area"))-area)<1e-8 and abs(float(ref.findtext("length"))-mac)<1e-8
    balance=db["feasibility"]["mass_balance"]
    ledger=balance["ledger_items"]
    weights=db["weights"]["component_masses_kg"]
    states={r["state"]:r for r in balance["states"]}
    cfggear=read_json(GEAR/"resultado.json")
    cargo=[r for r in ledger if r["group"]=="payload"]
    furniture=next(r for r in ledger if r["id"]=="furnishings")
    payload=sum(r["mass_kg"] for r in cargo)
    x_payload=sum(r["mass_kg"]*r["position_m"][0] for r in cargo)/payload
    systems_delta=18000*(24.29-furniture["position_m"][0])
    payload_delta=payload*(38.07-x_payload)
    correction=systems_delta+payload_delta
    assert abs(sum(weights.values())-db["weights"]["mtow_kg"])<1e-5
    zfw=states["zero fuel"]["mass_kg"]
    empty=states["operating empty"]["mass_kg"]
    assert abs(zfw-empty-payload)<1e-6
    state_rows=[]
    for key,s in states.items():
        moment=systems_delta if key=="operating empty" else correction
        shift=moment/s["mass_kg"]
        state_rows.append(dict(state=key,mass_kg=s["mass_kg"],cg_alas_m=s["cg_m"][0],
                               cg_corrected_m=s["cg_m"][0]+shift,shift_m=shift,
                               cg_alas_mac_pct=s["cg_pct_mac"],
                               cg_corrected_mac_pct=s["cg_pct_mac"]+100*shift/mac))
    with (GEAR/"estados_centrado.csv").open(encoding="utf-8-sig",newline="") as file:
        ground=list(csv.DictReader(file,delimiter=";"))
    nose_fit=[r for r in ground if r["fase"]=="aterrizaje" and r["grupo"]=="Diseño"][:3]
    nose_gradient=(float(nose_fit[2]["carga_morro_pct"])-float(nose_fit[1]["carga_morro_pct"]))/(
                     float(nose_fit[2]["x_cg_m"])-float(nose_fit[1]["x_cg_m"]))
    assert -4 < nose_gradient < -3
    ground_rows=[]
    for r in ground:
        m=float(r["masa_kg"])
        shift=correction/m
        nose=float(r["carga_morro_pct"])+shift*nose_gradient
        ground_rows.append(dict(phase=r["fase"],case=r["grupo"],origin=r["origen"],mass_kg=m,
                                x_alas_m=float(r["x_cg_m"]),x_corrected_m=float(r["x_cg_m"])+shift,
                                nose_alas_pct=float(r["carga_morro_pct"]),nose_corrected_pct=nose,
                                nose_min_pct=float(r["minimo_morro_pct"])))
    mtow=next(r for r in state_rows if r["state"]=="maximum fuel takeoff")
    forward_bound=max(r["x_limite_mtow_m"] for r in cfggear["rotacion_mtow_estimada"])
    neutral=read_json(STABILITY/"resultados/sensibilidad_neutro_ALAS.json")
    control=read_json(STABILITY/"resultados/control_longitudinal.json")
    return dict(zfw_kg=zfw,empty_kg=empty,payload_kg=payload,cpacs_ref_x_m=x_ref,
                payload_station_alas_m=x_payload,systems_station_alas_m=furniture["position_m"][0],
                payload_delta_kg_m=payload_delta,systems_delta_kg_m=systems_delta,net_delta_kg_m=correction,
                states=state_rows,nose_sensitivity_pp_per_m=nose_gradient,ground=ground_rows,
                mtow_rotation_forward_limit_m=forward_bound,
                mtow_forward_margin_alas_m=mtow["cg_alas_m"]-forward_bound,
                mtow_forward_margin_adjusted_m=mtow["cg_corrected_m"]-forward_bound,
                fuel_tank_capacity_kg=balance["usable_capacity_kg"],
                fuel_mtow_max_kg=db["weights"]["mtow_kg"]-zfw,
                stability_reference=neutral,rotation_reference_conditions=list(control))
