"""Tabulate the cruise runs and compare matched discretizations."""
import argparse
import csv
import json
from pathlib import Path
import re

from analyze import read_coefficients, write_csv


def load_optional(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def mesh_values(path):
    if not path.is_file():
        return {}
    report = path.read_text(errors="replace")
    patterns = dict(
        cells=r"^\s*cells:\s+(\d+)\s*$",
        wall_faces=r"^\s*aircraft\s+(\d+)\s+\d+\s+",
        max_nonorth_deg=r"Mesh non-orthogonality Max: (\S+)",
        max_skewness=r"Max skewness = (\S+)",
        min_volume_m3=r"Min volume = (\S+)\.",
        fluid_volume_m3=r"Total volume = (\S+)\.",
        concave_cells=r"Concave cells .*number of cells: (\d+)",
        low_weight_faces=r"Faces with small interpolation weight .*number of faces: (\d+)",
    )
    metrics = {}
    for key, pattern in patterns.items():
        value = re.search(pattern, report, re.MULTILINE)
        if value:
            metrics[key] = float(value[1])
    return metrics


def describe(case, result):
    info = json.loads((case / "case.json").read_text())
    check = load_optional(result / "acceptance.json")
    summary = load_optional(result / "summary.json")
    last = summary.get("last", {})
    loads = summary.get("last_loads_by_contribution") or {}
    fields = load_optional(result / "field_stats.json")
    layer_file = result / "layers/layer_coverage.csv"
    coverage = {}
    if layer_file.is_file():
        with layer_file.open(newline="") as file:
            coverage = next(row for row in csv.DictReader(file) if row["component"] == "total")
    mesh = mesh_values(case / "logs/checkMesh-full.log")
    checks = case / "logs/checkMesh.log"
    symmetry = case / "logs/symmetryFlux.log"
    flux = re.findall(r"sumMag\(midPlane\) of phi = (\S+)", symmetry.read_text(errors="replace")) if symmetry.exists() else []
    bounds = info["mesh"].get("domain_bounds_m")
    removed = None
    if bounds and "fluid_volume_m3" in mesh:
        (x0, y0, z0), (x1, y1, z1) = bounds
        removed = (x1-x0)*(y1-y0)*(z1-z0) - mesh["fluid_volume_m3"]
    row = dict(
        case=case.name, iteration=last.get("iteration"),
        cells=mesh.get("cells"), wall_faces=mesh.get("wall_faces"),
        max_nonorth_deg=mesh.get("max_nonorth_deg"), max_skewness=mesh.get("max_skewness"),
        min_volume_m3=mesh.get("min_volume_m3"), removed_solid_volume_m3=removed,
        concave_cells=mesh.get("concave_cells", 0) if mesh else None,
        low_weight_faces=mesh.get("low_weight_faces", 0) if mesh else None,
        standard_mesh_ok="Mesh OK" in checks.read_text(errors="replace") if checks.exists() else None,
        extended_mesh_ok=check.get("extended_mesh_ok"), converged=check.get("iteratively_converged"),
        symmetry_abs_mass_flux_kg_s=float(flux[-1]) if flux else None,
        relative_mass_imbalance=summary.get("net_flux_relative_to_inlet"),
        mass_imbalance_over_reference_streamtube=summary.get("net_flux_relative_to_reference_streamtube"),
        limiter_steps_last_100=summary.get("limiter_activations_last_100"),
        CL=last.get("Cl"), CD=last.get("Cd"), Cm=last.get("Cm"), L_over_D=last.get("L_over_D"),
        CD_pressure=None, CD_viscous=None,
        area_fraction_with_layers=coverage.get("area_fraction_with_layers"),
        area_fraction_with_five_layers=coverage.get("area_fraction_at_least_5"),
        area_fraction_yplus_30_to_100=fields.get("wall_y_plus", {}).get("area_fraction_30_to_100"),
    )
    denominator = info["isa"]["q"] * info["aircraft"]["area_m2"]
    for component in ("pressure", "viscous"):
        if component in loads:
            row[f"CD_{component}"] = loads[component]["D_N"] / denominator
    numerical_files = tuple((case / "system" / name).read_bytes()
                            for name in ("fvSchemes", "fvSolution", "fvConstraints"))
    return row, info, numerical_files


def comparison(first, second, a, b):
    _, meta_a, numerical_a = first
    _, meta_b, numerical_b = second
    if any(a[key] is None or b[key] is None for key in ("iteration", "CL", "CD", "Cm")):
        return None
    if numerical_a != numerical_b or any(
        meta_a[key] != meta_b[key] for key in ("geometry_sha256", "aircraft", "flight")
    ):
        return None
    mesh_a, mesh_b = meta_a["mesh"], meta_b["mesh"]
    keys = (mesh_a.keys() | mesh_b.keys()) - {"layer_grow", "layer_n_grow"}
    differences = [key for key in sorted(keys) if mesh_a.get(key) != mesh_b.get(key)]
    if mesh_a.get("layer_n_grow", 0) != mesh_b.get("layer_n_grow", 0):
        differences.append("layer_n_grow")
    return dict(baseline=a["case"], comparison=b["case"], changed_mesh_options=" ".join(differences),
                baseline_iteration=a["iteration"], comparison_iteration=b["iteration"],
                matched_iteration=a["iteration"] == b["iteration"],
                both_iteratively_converged=bool(a["converged"] and b["converged"]),
                both_extended_mesh_ok=bool(a["extended_mesh_ok"] and b["extended_mesh_ok"]),
                baseline_CL=a["CL"], comparison_CL=b["CL"], baseline_CD=a["CD"], comparison_CD=b["CD"],
                baseline_Cm=a["Cm"], comparison_Cm=b["Cm"],
                delta_CL=b["CL"]-a["CL"], delta_CD=b["CD"]-a["CD"], delta_Cm=b["Cm"]-a["Cm"],
                delta_drag_counts=1e4*(b["CD"]-a["CD"]),
                relative_delta_CD=(b["CD"]-a["CD"])/a["CD"] if a["CD"] else None)


def coefficients_at(case, row, iteration):
    if iteration is None or row["iteration"] == iteration:
        return row
    step = next((r for r in read_coefficients(case) if r["iteration"] == iteration), {})
    return {**row, "iteration": step.get("iteration"), "CL": step.get("Cl"), "CD": step.get("Cd"),
            "Cm": step.get("Cm"), "converged": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path, nargs="+", help="baseline first")
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--at", type=int, help="compare coefficients at a common iteration")
    args = parser.parse_args()
    data = [describe(case, args.results / case.name) for case in args.cases]
    write_csv(args.results / "campaign.csv", [row for row, _, _ in data])
    values = [coefficients_at(case, row[0], args.at) for case, row in zip(args.cases, data)]
    differences = [comparison(data[0], run, values[0], row) for run, row in zip(data[1:], values[1:])]
    write_csv(args.results / "sensitivity.csv", [row for row in differences if row is not None])
