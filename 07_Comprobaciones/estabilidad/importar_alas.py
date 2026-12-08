"""Extract traceable inputs from an ALAS design run before defining a flight case."""
from __future__ import annotations

import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from flight import G, isa, required

MODE = re.compile(
    r"(Phugoid|Short period|Roll subsidence|Dutch roll|Spiral) \| "
    r"(n/a|\d+(?:\.\d+)?s) \| (-?\d+(?:\.\d+)?) \| (Stable|Unstable)"
)


def polar_input(path: Path, altitude: float, mach: float, alpha: float):
    root = ET.parse(path).getroot()
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    model = root.find("./vehicles/aircraft/model")
    if model is None:
        raise ValueError("El CPACS no contiene un modelo de aeronave.")
    reference = {
        key: float(model.findtext(f"reference/{route}"))
        for key, route in (("S_m2", "area"), ("c_m", "length"),
                           ("x_m", "point/x"), ("y_m", "point/y"), ("z_m", "point/z"))
        if model.findtext(f"reference/{route}") is not None
    }
    matches = []
    tags = ("altitude", "machNumber", "angleOfSideslip", "angleOfAttack", "cl", "cd", "cms")
    for polar in model.findall(".//aeroMap"):
        if polar.get("uID") != "alas-aero-polar":
            continue
        table = polar.find("aeroPerformanceMap")
        if table is None or any(table.findtext(tag) is None for tag in tags):
            continue
        columns = [[float(v) for v in table.findtext(tag).split(";")] for tag in tags]
        if len({len(col) for col in columns}) != 1 or any(
            not math.isfinite(v) for column in columns for v in column
        ):
            raise ValueError("Vectores de la polar CPACS incompatibles o no finitos.")
        for h, m, beta, a, cl, cd, cm in zip(*columns):
            if abs(h-altitude) < .1 and abs(m-mach) < .0001 and abs(beta) < 1e-8:
                matches.append((a, cl, cd, cm))
    distinct = sorted(set(matches))
    if len({row[0] for row in distinct}) != len(distinct):
        raise ValueError("La polar repite un ángulo con coeficientes distintos.")
    lower = [row for row in distinct if row[0] < alpha]
    upper = [row for row in distinct if row[0] > alpha]
    if not lower or not upper:
        return reference, None
    l, u = lower[-1], upper[0]
    delta = math.radians(u[0]-l[0])
    derivatives = {key: (u[i]-l[i])/delta for i, key in enumerate(("CL_a", "CD_a", "Cm_a"), 1)}
    cl_a = derivatives["CL_a"]
    return reference, {
        "source": "CPACS alas-aero-polar, secante que encierra el alpha del punto de diseño",
        "basis": "polar exportada a beta=0; referencia de momento del CPACS; por radián",
        "alpha_ref_deg": alpha, "alpha_interval_deg": [l[0], u[0]],
        "derivatives": derivatives,
        "static_margin_from_polar_MAC": -derivatives["Cm_a"]/cl_a if cl_a > 0 else None,
    }


def display_modes(path: Path):
    if not path.is_file():
        return None
    root = ET.parse(path).getroot()
    modes = []
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] != "text":
            continue
        match = MODE.fullmatch("".join(element.itertext()).strip())
        if match is None:
            continue
        name, period, zeta, state = match.groups()
        modes.append({"mode": name, "Tn_2pi_over_wn_s": None if period == "n/a" else float(period[:-1]),
                      "zeta": float(zeta), "stable": state == "Stable"})
    return {
        "source": str(path),
        "basis": "Tabla redondeada de la figura ALAS; Tn es 2π/|λ|, también para raíces reales.",
        "modes": modes,
    }


def import_alas(path: Path, db: dict, cpacs: Path | None = None):
    directory = path.parent
    aero, geo, weights = (db[key] for key in ("aerodynamics", "geometry", "weights"))
    balance = (db.get("feasibility") or {}).get("mass_balance") or {}
    altitude = required(aero, "cruise_altitude_m")
    mach = required(aero, "cruise_mach", .01, 1.2)
    ref = {k: required(geo, source, 1e-6) for k, source in (
        ("S_m2", "reference_area_m2"), ("b_m", "reference_span_m"),
        ("c_m", "mean_aerodynamic_chord_m")
    )}
    cpacs_metadata = db.get("cpacs") or {}
    if cpacs is None and cpacs_metadata.get("path"):
        candidate = (directory/cpacs_metadata["path"]).resolve()
        if directory.resolve() in candidate.parents and candidate.is_file():
            cpacs = candidate
    polar_ref, slopes = None, None
    design = aero.get("design_point") or {}
    if cpacs is not None:
        polar_ref, slopes = polar_input(cpacs, altitude, mach, required(design, "alpha_deg"))
    trim = aero.get("trimmed_design_point") or {}
    rho, sound_speed = isa(altitude)
    v = mach*sound_speed
    mass_from_lift = None
    if "cl" in trim:
        s = polar_ref.get("S_m2", ref["S_m2"]) if polar_ref else ref["S_m2"]
        mass_from_lift = required(trim, "cl", 0)*.5*rho*v*v*s/G
    mode_file = directory/"plots"/"dynamic_modes.svg"
    return {
        "source": {"database": str(path.resolve()), "cpacs": str(cpacs.resolve()) if cpacs else None},
        "aircraft_reference_ALAS": ref,
        "moment_reference_CPACS": polar_ref,
        "tail_areas_m2": {k: geo[k] for k in ("h_stab_area_m2", "v_stab_area_m2") if k in geo},
        "cruise": {"alt_m": altitude, "Mach": mach, "V_ISA_m_s": v, "rho_ISA_kg_m3": rho,
                   "design_point": design, "trimmed_design_point": trim,
                   "cruise_force_equilibrium": (db.get("feasibility") or {}).get("cruise_equilibrium"),
                   "mass_implied_by_CL_trim_for_level_flight_kg": mass_from_lift,
                   "reported_static_margin_MAC": aero.get("static_margin"),
                   "static_slopes_CPACS": slopes},
        "mass": {"analysis_basis_kg": weights.get("analysis_mass_basis_kg"),
                 "analysis_cg_m": weights.get("physical_cg_m"),
                 "states": balance.get("states", []), "tanks": balance.get("tanks", []),
                 "basis": "Estados e inercias estimados por ALAS en ejes de geometría; pxz=∫xz dm."},
        "displayed_dynamic_modes": display_modes(mode_file),
        "analysis_ready": False,
        "pending_for_full_dynamic_analysis": [
            "Fijar un equilibrio con masa, CG, IAS/TAS o Mach y trim coherentes para cada fase.",
            "Pasar inercias a ejes de estabilidad y resolver las hipótesis de simetría del modelo.",
            "Aportar derivadas de resbalamiento, tasas, α punto y mandos al mismo CG y Mach.",
        ],
    }

