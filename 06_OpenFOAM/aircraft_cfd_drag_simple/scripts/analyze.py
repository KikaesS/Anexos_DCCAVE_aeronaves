"""Extract OpenFOAM 10 coefficients, convergence indicators and empirical comparisons."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import statistics

FIELDS = ("Cm", "Cd", "Cl")
REFERENCE = {"TU Delft 2020": (0.027, 0.049), "OpenAP B748": (0.021, 0.047)}
REFERENCE_AREA_M2 = 554.0


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_coefficients(case):
    by_step = {}
    for file in (case/"postProcessing"/"coefficients").glob("*/forceCoeffs.dat"):
        for line in file.read_text().splitlines():
            columns = line.split()
            if not columns or line.lstrip().startswith("#"):
                continue
            step, cm, cd, cl, *_ = map(float, columns)
            by_step[step] = dict(iteration=step, Cm=cm, Cd=cd, Cl=cl, L_over_D=cl/cd if cd else None)
    return [by_step[step] for step in sorted(by_step)]


def diagnostics(log):
    rows = []
    for line in log.splitlines():
        match = re.fullmatch(r"Time = ([0-9.eE+-]+)s?", line.strip())
        if match:
            rows.append({"iteration": float(match[1])})
        if not rows:
            continue
        match = re.search(r"Solving for (\w+), Initial residual = ([^,]+), Final residual = ([^,]+)", line)
        if match:
            field, initial, final = match.groups()
            rows[-1][f"{field}_initial"] = float(initial)
            rows[-1][f"{field}_final"] = float(final)
        match = re.search(r"continuity errors : sum local = ([^,]+), global = ([^,]+), cumulative = (\S+)", line)
        if match:
            rows[-1].update(zip(("continuity_local", "continuity_global", "continuity_cumulative"),
                                map(float, match.groups())))
        if line.startswith("limitPressure:") or line.startswith("limitTemperature:"):
            rows[-1]["limiter_active"] = True
    rows = [row for row in rows if "p_initial" in row and "k_final" in row]
    for row in rows:
        row.setdefault("limiter_active", False)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    return [{key: row.get(key) for key in fields} for row in rows]


def samples(case, name, filename):
    data = {}
    for file in (case/"postProcessing"/name).glob("*/"+filename):
        for line in file.read_text().splitlines():
            fields = line.split()
            if fields and not line.lstrip().startswith("#"):
                data[float(fields[0])] = fields[1:]
    return data


def dimensional_loads(case, meta, iteration):
    rows = samples(case, "loads", "forces.dat")
    values = rows.get(iteration)
    if not values:
        return None
    values = list(map(float, re.sub(r"[()]", " ", " ".join(values)).split()))
    if len(values) != 12:
        raise ValueError("Unexpected OpenFOAM 10 force vector layout")
    alpha = math.radians(meta["flight"]["alpha_deg"])
    cos, sin = math.cos(alpha), math.sin(alpha)
    factor = meta.get("load_multiplier", 1)
    return {kind: dict(D_N=factor*(values[i]*cos + values[i+2]*sin),
                       L_N=factor*(-values[i]*sin + values[i+2]*cos),
                       My_Nm=factor*values[7+i])
            for i, kind in [(0, "pressure"), (3, "viscous")]}

def plot_svg(path, rows, target):
    width, height, panel = 780, 585, 170
    start, end = rows[0]["iteration"], rows[-1]["iteration"]
    output = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
              '<rect width="100%" height="100%" fill="white"/>',
              '<g font-family="sans-serif" font-size="14" fill="#203044">',
              '<text x="70" y="26" font-size="20">Crucero · historial de coeficientes</text>']
    for index, name in enumerate(("Cl", "Cd", "Cm")):
        top, bottom = 48 + index*panel, 175 + index*panel
        values = [row[name] for row in rows]
        low, high = min(values), max(values)
        if name == "Cl":
            low, high = min(low,target), max(high,target)
        span = max(high-low, 1e-5)
        low, high = low-0.05*span, high+0.05*span
        def y(value):
            return bottom-(value-low)/(high-low)*(bottom-top)
        output.append(f'<path d="M 70,{top} V {bottom} H 745" fill="none" stroke="#7d8c9a"/>')
        for j in range(4):
            value = low + (high-low)*j/3
            yy = y(value)
            output.append(f'<path d="M 70,{yy:.2f} H 745" stroke="#e1e7ee"/>')
            output.append(f'<text x="62" y="{yy+4:.2f}" text-anchor="end">{value:.3f}</text>')
        output.append(f'<text x="75" y="{top+14}">{name}</text>')
        if name == "Cl":
            yy = y(target)
            output.append(f'<path d="M 70,{yy:.2f} H 745" stroke="#b9571c" stroke-dasharray="6 4"/>')
            output.append(f'<text x="743" y="{yy-5:.2f}" text-anchor="end" fill="#994515">CL requerido</text>')
        points = " ".join(f'{70+675*(r["iteration"]-start)/max(1,end-start):.2f},{y(r[name]):.2f}' for r in rows)
        output.append(f'<polyline points="{points}" fill="none" stroke="#196e96" stroke-width="1.6"/>')
    output.append(f'<text x="70" y="548">{start:g}</text><text x="745" y="548" text-anchor="end">{end:g}</text>')
    output.append('<text x="408" y="567" text-anchor="middle">Iteración SIMPLE</text></g></svg>')
    path.write_text("\n".join(output), encoding="utf-8")


def reference_drag(mach, cl_cfd, area):
    scale = area / REFERENCE_AREA_M2
    cl = cl_cfd * scale
    sweep_cos = math.cos(math.radians(37.5))
    openap_mcrit = 0.95/sweep_cos - 0.094/sweep_cos**2 - 0.1*cl/sweep_cos**3 - 0.108
    mcrit = {"TU Delft 2020": 0.68, "OpenAP B748": openap_mcrit}
    for name, (cd0, k) in REFERENCE.items():
        base = cd0 + k*cl**2
        wave = 20*max(mach-mcrit[name], 0)**4
        for variant, wave_cd in (("base", 0), ("with_empirical_wave_term", wave)):
            yield dict(source=name, variant=variant, Mach=mach, CFD_CL=cl_cfd, CFD_area_m2=area,
                       polar_CL=cl, polar_area_m2=REFERENCE_AREA_M2,
                       polar_area_basis="OpenAP assumption" if name == "TU Delft 2020" else "OpenAP",
                       polar_base_CD=base, polar_wave_CD=wave_cd, reference_CD=(base+wave_cd)/scale)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare-b748", action="store_true", help="add the B748 empirical comparison")
    args = parser.parse_args()
    case, output = args.case, args.output
    meta = json.loads((case/"case.json").read_text())
    log = (case/"logs"/"solver.log").read_text(errors="replace")
    rows = read_coefficients(case)
    if not rows:
        parser.error("no forceCoeffs data")
    if not all(math.isfinite(row[key]) for row in rows for key in FIELDS):
        parser.error("non-finite force coefficients")
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output/"coefficients.csv", rows)
    residuals = diagnostics(log)
    write_csv(output/"residuals.csv", residuals)
    window = rows[-100:]
    mean = {key: statistics.mean(row[key] for row in window) for key in FIELDS}
    variation = {key: max(row[key] for row in window)-min(row[key] for row in window) for key in FIELDS}
    thresholds = {"Cl": 0.005, "Cd": 0.0005, "Cm": 0.002}
    final = rows[-1]
    q_area = meta["isa"]["q"]*meta["aircraft"]["area_m2"]
    boundary_names = ["farfield"] + (["inlet", "outlet"] if meta["flight"].get("split_farfield") else [])
    flux = [samples(case, patch+"MassFlux", "surfaceFieldValue.dat") for patch in boundary_names]
    complete_flux = all(final["iteration"] in series for series in flux)
    if complete_flux:
        net_flux = sum(float(series[final["iteration"]][0]) for series in flux)
    else:
        net_flux = None
    yplus = samples(case, "yPlus", "yPlus.dat")
    latest_yplus = max(yplus) if yplus else None
    if latest_yplus is not None:
        patch, ymin, ymax, ymean = yplus[latest_yplus]
        latest_yplus = dict(iteration=latest_yplus, patch=patch, min=float(ymin),
                            max=float(ymax), mean=float(ymean))
    inlet_flux = abs(float(flux[1][final["iteration"]][0])) if complete_flux and len(flux) > 1 else None
    simulated_area = meta.get("force_coeffs_area_m2", meta["aircraft"]["area_m2"])
    reference_mass_flux = meta["isa"]["rho"] * meta["isa"]["U"] * simulated_area
    contributions = dimensional_loads(case, meta, final["iteration"])
    summary = {
        "load_multiplier": meta.get("load_multiplier", 1),
        "force_coeffs_area_m2": simulated_area,
        "equivalent_full_aircraft": True,
        "zero_by_symmetry": ["Fy", "Mx", "Mz"] if meta.get("load_multiplier", 1) == 2 else [],

        "last_y_plus": latest_yplus,
        "last_loads_by_contribution": contributions,
        "net_domain_flux_kg_s": net_flux,
        "net_flux_relative_to_inlet": net_flux / inlet_flux if inlet_flux else None,
        "net_flux_relative_to_reference_streamtube": net_flux / reference_mass_flux if complete_flux else None,
        "limiter_activations_last_100": sum(row["limiter_active"] for row in residuals[-100:]),
        "last_iteration": final["iteration"], "window": len(window),
        "last": final, "window_mean": mean, "peak_to_peak": variation,
        "peak_to_peak_limits": thresholds, "solver_end": bool(re.search(r"(?m)^End\s*$", log)),
        "passes_coefficients_only": len(window) == 100 and all(variation[k] <= thresholds[k] for k in FIELDS),
        "last_residuals": residuals[-1] if residuals else None,
        "CL_required": meta["isa"]["CL_required"],
        "last_integrated": dict(L_N=final["Cl"]*q_area, D_N=final["Cd"]*q_area,
                                My_Nm=final["Cm"]*q_area*meta["aircraft"]["chord_m"]),
    }
    (output/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    if args.compare_b748:
        area = meta["aircraft"]["area_m2"]
        comparisons = list(reference_drag(meta["flight"]["mach"], final["Cl"], area))
        for row in comparisons:
            ref_cd = row["reference_CD"]
            row.update(CFD_CD=final["Cd"], delta_CD=final["Cd"]-ref_cd,
                       relative_delta=(final["Cd"]-ref_cd)/ref_cd)
        write_csv(output/"comparisons.csv", comparisons)
    plot_svg(output/"history.svg", rows, meta["isa"]["CL_required"])
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()





