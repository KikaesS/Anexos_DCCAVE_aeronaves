"""Campaña reproducible de comprobación del MD-1. Python 3.10 o posterior."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import shutil
import subprocess

from aero_md1 import Polar, geometry, lift_limit, parasite
from alabeo_md1 import run_roll
from campo_md1 import run_field
from comun_md1 import ARCHIVE, CASE, G, ROOT, Case, atmosphere, interp, save_csv, save_json
from estructura_md1 import structural
from masas_md1 import check_masses
from mision_md1 import SCENARIOS, verify_mission

OUTPUT=ROOT/"resultados_md1"


def extract_wet_areas(archive, executable):
    with TemporaryDirectory(prefix="md1_vsp_") as tmp:
        directory=Path(tmp)
        (directory/"md1.vsp3").write_bytes(archive.read(CASE+"openvsp/optimized_aircraft.vsp3"))
        shutil.copy(ROOT/"comp_geom.vspscript",directory)
        p=subprocess.run([str(executable),"-script","comp_geom.vspscript"],cwd=directory,
                         check=True,capture_output=True,text=True,timeout=180)
        csv=directory/"areas_mojadas.csv"
        if not csv.is_file():
            raise RuntimeError(p.stdout+p.stderr)
        shutil.copy(csv, ROOT/"areas_mojadas.csv")


def thrust_at(case, altitude_m, mach):
    panel=case.plot("propulsion_altitude_sweep")[0]["series"][0]
    lines={}
    for altitude_km,mach_point,thrust_kn in zip(panel["x"],panel["y"],panel["z"]):
        lines.setdefault(mach_point,[]).append((altitude_km,thrust_kn))
    mach_grid=sorted(lines)
    from bisect import bisect_right
    idx=bisect_right(mach_grid,mach)
    points=mach_grid[idx-1:idx+1]
    summary=[]
    for mach_point in points:
        alt,t=zip(*sorted((a,v) for a,v in lines[mach_point] if v is not None))
        if not alt[0]<=altitude_m/1000<=alt[-1]:
            return None
        summary.append(interp(alt,t,altitude_m/1000))
    return interp(points,summary,mach)*1000


def ceilings(case, polar, area, mtow, mass_departure):
    output=[]
    for label,mass in (("MTOW",mtow),("inicio_crucero_ruta_ALAS",mass_departure)):
        for level in (31000,33000,35000,37000,39000,41000):
            h=level*.3048
            rho,a,_=atmosphere(h)
            mach=.85
            v=a*mach
            q=.5*rho*v*v
            cl=mass*G/(q*area)
            cd=polar.cd(mach,cl,h,SCENARIOS["central"])
            drag=q*area*cd
            per_engine=thrust_at(case,h,mach)
            thrust=None if per_engine is None else 4*per_engine
            vertical=None if thrust is None else (thrust-drag)*v/(mass*G)
            target=300*.3048/60
            required=drag+mass*G*target/v
            output.append(dict(state=label,flight_level_ft=level,mass_kg=mass,mach=mach,
                               cl=cl,cd=cd,drag_n=drag,reference_export_thrust_n=thrust,
                               induced_extrapolated=cl>polar.cl_native[-1],
                               required_thrust_for_300ft_min_n=required,
                               reference_thrust_margin_n=None if thrust is None else thrust-required,
                               reference_row_rc_m_s=vertical,reference_row_rc_ft_min=None if vertical is None else vertical*60/.3048,
                               target_rc_m_s=target))
    return output


def summarize_field(field, db):
    reference=db["characteristics"]["field_isa_sea_level"]
    cto,cl=field["takeoff_ref_hot"]["clmax"],field["landing_ref_hot"]["clmax"]
    nominal_l_isa=next(x for x in field["landing_cases"] if
                      (x["delta_isa_c"],x["clmax"],x["brake_g"],x["flare_height_m"],x["delay_s"])
                       ==(0,cl,.34,5.,2.))
    nominal_t_isa=next(x for x in field["takeoff_cases"] if
                      (x["delta_isa_c"],x["clmax"],x["hot_factor"],x["brake_g"],x["mach_lapse"],x["lof_factor"])
                       ==(0,cto,1.,.35,.90,field["benchmark_747"]["lof_factor"]))
    hot_l=[x for x in field["landing_cases"] if x["delta_isa_c"]==15]
    hot_t=[x for x in field["takeoff_cases"] if x["delta_isa_c"]==15]
    def bounds(rows,key,limit):
        return dict(count=len(rows),best=min(rows,key=lambda r:r[key]),
                    worst=max(rows,key=lambda r:r[key]),above_limit=sum(r[key]>limit for r in rows))
    gradients={}
    for k in ("approach_OEI","landing_AEO"):
        selected=[x for x in field["climb_cases"] if x["mode"]==k and x["delta_isa_c"]==15]
        gradients[k]=dict(low=min(r["gradient"] for r in selected),
                          high=max(r["gradient"] for r in selected),target=selected[0]["requirement"])
    gradients["takeoff_OEI"]=dict(low=min(r["grad2"] for r in hot_t),
                                   high=max(r["grad2"] for r in hot_t),target=.03)
    return dict(alas_isa=reference,own_isa_landing=nominal_l_isa,own_isa_takeoff=nominal_t_isa,
                hot_landing=bounds(hot_l,"field_m",2200),hot_takeoff=bounds(hot_t,"field_m",2900),
                gradients=gradients)


def typst_values(data, destination):
    """Solo datos formateados para las tablas Typst. El texto se mantiene a mano."""
    def fmt(value,n=2):
        # Punto decimal; espacio fino de miles solo desde cinco cifras (normas de la memoria)
        texto=format(abs(value),f",.{n}f")
        entera,punto,decimales=texto.partition(".")
        cifras=entera.replace(",","")
        entera=cifras if len(cifras)<=4 else entera.replace(","," ")
        return ("-" if value<0 else "")+entera+punto+decimales
    def quoted(values):
        return "(" + ", ".join('"' + s + '"' for s in values) + ",)"
    def emit_rows(items):
        return "(\n" + "".join("  "+quoted(r)+",\n" for r in items) + ")\n"
    g, m, field, fs, p, t, mission, roll = [data[k] for k in
        ("geometry","masses","field","field_summary","polar_design","structure","mission","roll")]
    table={}
    table["areas_control"]=[[s["surface"],fmt(100*s["chord_fraction"],0),
                             fmt(100*s["start_fraction"],0)+"–"+fmt(100*s["end_fraction"],0),
                             fmt(s["projected_span_per_side_m"]),fmt(s["area_polygon_m2"])]
                            for s in g["controls"]]
    table["cg_contraste"]=[[name,fmt(r["mass_kg"]/1000,3),fmt(r["cg_alas_m"],3),
                             fmt(r["cg_corrected_m"],3),fmt(r["shift_m"]*1000,0)]
                             for name,r in zip(("OEW","ZFW","Despegue de ruta","Llegada de ruta","MTOW"),m["states"])]
    table["polar_contraste"]=[[fmt(r["cl"],3),fmt(r["alas_cd"],5),fmt(r["cd_parasite_components"],5),
                               fmt(r["cd_allowance"],5),fmt(r["cd_induced"],5),fmt(r["cd_wave"],5),
                               fmt(r["cd"],5),fmt(r["ld"],2)] for r in p]
    table["campo_contraste"]=[
        ["ALAS, ISA",fmt(fs["alas_isa"]["tofl_m"],0),fmt(fs["alas_isa"]["lfl_m"],0)],
        ["Modelo propio, ISA",fmt(fs["own_isa_takeoff"]["field_m"],0),
         fmt(fs["own_isa_landing"]["field_m"],0)],
        ["Modelo propio, ISA+15 °C",fmt(field["takeoff_ref_hot"]["field_m"],0),
         fmt(field["landing_ref_hot"]["field_m"],0)],
        ["Intervalo barrido, ISA+15 °C",
         "–".join(fmt(fs["hot_takeoff"][x]["field_m"],0) for x in ("best","worst")),
         "–".join(fmt(fs["hot_landing"][x]["field_m"],0) for x in ("best","worst"))],
        ["Límite de proyecto","2 900","2 200"],
    ]
    table["gradientes_contraste"]=[[nombre,fmt(100*fs["gradients"][key]["low"]),
                                     fmt(100*fs["gradients"][key]["high"]),
                                     fmt(100*fs["gradients"][key]["target"])]
                                     for nombre,key in (("Segundo segmento OEI","takeoff_OEI"),
                                                        ("Aproximación OEI","approach_OEI"),
                                                        ("Aterrizaje AEO","landing_AEO"))]
    table["mision_contraste"]=[[{"favorable":"Favorable","central":"Nominal",
                                  "prudente":"Desfavorable","tsfc_exportada":"Con TSFC del caso ALAS"}[r["scenario"]],
                               fmt(r["mach"]),fmt(r["time_h"]),fmt(r["takeoff_kg"]/1000),
                               fmt(r["trip_kg"]/1000),fmt(r["reserve_kg"]/1000),
                               fmt(r["mtow_margin_kg"]/1000)] for r in mission["independent"]]
    table["alabeo_contraste"]=[[r["case"].replace("TO_","Despegue ").replace("LDG_","Aproximación ")+"°",
                               fmt(r["cl"],3),fmt(abs(r["cl_delta_a_per_rad"]),3),fmt(r["cl_p"],3),
                               fmt(r["roll_tau_s"],2),fmt(r["time_to_30deg_at_10deg_s"],2)]
                               for r in roll if r["chordwise_panels"]==12]
    table["estructura_contraste"]=[[name,fmt(r["n"]),fmt(r["aero_vertical_n"]/1e6,3),
                                   fmt(r["inertial_force_n"]/1e6,3),fmt(r["net_moment_nm"]/1e6,3),
                                   fmt(r["applied_f06_moment_nm"]/1e6,3)]
                                    for name,r in zip(("Maniobra positiva","Maniobra negativa","1 g"),t["sol101"])]
    scalars=dict(
      margen_cg_original_mm=fmt(m["mtow_forward_margin_alas_m"]*1000,0),
      margen_cg_corregido_mm=fmt(m["mtow_forward_margin_adjusted_m"]*1000,0),
      momento_cg_kg_m=fmt(m["net_delta_kg_m"],0),
      area_mojada_m2=fmt(sum(dict_row["wetted_area_m2"] for dict_row in data["parasite_components"]),0),
      cl_landing_lim=fmt(field["landing_required_cl_at_brake_ref"],3),
      frenado_lim=fmt(field["landing_required_brake_g_at_cl_ref"],3),
      vref_hot=fmt(field["landing_ref_hot"]["vref_m_s"],2),
      takeoff_lof_factor=fmt(field["benchmark_747"]["lof_factor"],4),
      benchmark_747_400t_m=fmt(field["benchmark_747"]["heldout_calculation_m"],0),
      field_takeoff_upper_m=fmt(fs["hot_takeoff"]["worst"]["field_m"],0),
      v1_hot=fmt(field["takeoff_ref_hot"]["v1_m_s"],2),
      v2_hot=fmt(field["takeoff_ref_hot"]["v2_m_s"],2),
      field_landing_raw=fmt(field["landing_ref_hot"]["unfactored_m"],0),
      tsfc_limit=fmt(mission["max_tsfc_for_mtow"]["0.85"],4),
      flecha_viga=fmt(t["beam_deflection_m"],3),
      flecha_sol101_min=fmt(t["sol101_tip_min_m"],3),
      flecha_sol101_max=fmt(t["sol101_tip_max_m"],3),
      techo_referencia_310_mtow=fmt(data["ceiling"][0]["reference_row_rc_ft_min"],0),
      techo_referencia_350_mtow=fmt(data["ceiling"][2]["reference_row_rc_ft_min"],0),
      empuje_350_mtow_req_motor_kn=fmt(data["ceiling"][2]["required_thrust_for_300ft_min_n"]/4000,1),
      empuje_350_ref_motor_kn=fmt(data["ceiling"][2]["reference_export_thrust_n"]/4000,1),
    )
    source=["// Generado por verificar_md1.py con la opción --publicar.\n"]
    for name, rows in table.items():
        source.append("#let "+name+" = "+emit_rows(rows))
    for name, value in scalars.items():
        source.append('#let '+name+' = "'+value+'"\n')
    destination.write_text("".join(source),encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openvsp",type=Path,help="Ruta a vspscript.exe para recalcular Comp Geom")
    parser.add_argument("--publicar",action="store_true",help="Actualiza los datos y las figuras de Typst")
    args=parser.parse_args()
    OUTPUT.mkdir(exist_ok=True)
    with ZipFile(ARCHIVE) as raw:
        case=Case(raw)
        if args.openvsp:
            extract_wet_areas(raw,args.openvsp.resolve())
        cfg=case.json("MD1_configuracion_final_ALAS.json",root=True)
        db=case.json("design_database.json")
        assert db["geometry"]["reference_area_m2"]>0
        area=db["geometry"]["reference_area_m2"]
        chord=db["geometry"]["mean_aerodynamic_chord_m"]
        span=db["geometry"]["reference_span_m"]
        mtow=db["weights"]["mtow_kg"]
        mlw=db["characteristics"]["field_isa_sea_level"]["landing_mass_kg"]
        thrust=cfg["geometry"]["engine"]["turbofan"]["rated_thrust_kn"]*1000
        data={"case":"MD1_ih30","reference":{"area_m2":area,"span_m":span,"mac_m":chord,
                                              "mtow_kg":mtow,"mlw_kg":mlw,"static_n_per_engine":thrust}}
        geo=geometry(case,cfg)
        for k,ref in (("area_from_sections_m2",area),("span_from_sections_m",span),("cma_from_sections_m",chord)):
            assert abs(geo[k]-ref)<1e-8
        for surface in geo["controls"]:
            if "area_integrated_m2" in surface:
                assert abs(surface["area_integrated_m2"]-surface["area_polygon_m2"])<1e-6
        data["geometry"]=geo
        lifts=lift_limit(geo)
        data["lift"]=lifts
        m=check_masses(case,db,area,chord)
        data["masses"]=m
        polar=Polar(case,geo,area)
        des=db["aerodynamics"]["trimmed_design_point"]
        base=db["aerodynamics"]["cruise_polar"]["points"]
        pairs=sorted((r[0],r[1]) for r in base)
        xs,ys=zip(*pairs)
        cp=[]
        for cl in (.32,.38,des["cl"],.47,.49):
            cp.append(dict(cl=cl,alas_cd=interp(xs,ys,cl),
                           **polar.components_at(.85,cl,10668)))
        data["polar_design"]=cp
        data["parasite_components"]=parasite(polar.components,area,10668,.85)
        field=run_field(area,mtow,mlw,thrust,lifts["ranges"],cfg["performance"]["cl_max_to"],cfg["performance"]["cl_max_land"])
        field["takeoff_ref_hot"]["clmax"]=cfg["performance"]["cl_max_to"]
        data["field"]=field
        data["field_summary"]=summarize_field(field,db)
        data["structure"]=structural(case,span/2)
        md2_landing=(203100+44200)*.995
        data["md2_mass_consistency"]=dict(zfw_kg=203100.,fuel_after_hold_kg=44200.,
          landing_fraction=.995,estimated_landing_kg=md2_landing,mlw_kg=mlw,excess_kg=md2_landing-mlw)
        mission=verify_mission(case,polar,area,m["zfw_kg"],mtow,mlw,m["fuel_tank_capacity_kg"])
        data["mission"]=mission
        data["ceiling"]=ceilings(case,polar,area,mtow,mission["alas"]["legs"][0]["first"]["mass_kg"])
        data["roll"]=run_roll(case,cfg,db,field,OUTPUT)
        for key,rows in (("geometria_mandos",geo["controls"]),("centrado",m["states"]),("tren_centrado",m["ground"]),
                         ("hipersustentacion",lifts["cases"]),("pista_aterrizaje",field["landing_cases"]),
                         ("pista_despegue",field["takeoff_cases"]),("gradientes",field["climb_cases"]),
                         ("crucero_polar",cp),("cd0_componentes",data["parasite_components"]),
                         ("empuje_techo",data["ceiling"]),("estructura_sol101",data["structure"]["sol101"]),
                         ("mision_trayectoria_original",mission["alas"]["records"]),
                         ("mision_balance",[{k:v for k,v in r.items() if k!="phases"} for r in mission["independent"]]),
                         ("alabeo",data["roll"])):
            save_csv(OUTPUT/(key+".csv"),rows)
        data["provenance"]=dict(archive=ARCHIVE.name,archive_size_bytes=ARCHIVE.stat().st_size,
                                members_sha256=case.digests,
                                wetted_geometry_csv_sha256=sha256((ROOT/"areas_mojadas.csv").read_bytes()).hexdigest())
        save_json(OUTPUT/"comprobacion_md1.json",data)
    if args.publicar:
        from graficas_md1 import make_plots
        figures=ROOT.parent/"figuras/15_comprobacion_md1"
        figures.mkdir(exist_ok=True)
        make_plots(data,figures)
        typst_values(data,ROOT.parent/"capitulos/datos_contraste_md1.typ")
    print("Comprobaciones exportadas a",OUTPUT)


if __name__=="__main__":
    main()
