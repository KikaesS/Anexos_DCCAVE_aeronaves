"""Verify convergence on two complete, non-overlapping 100-iteration windows."""
import argparse
import json
import math
import re
import statistics
from pathlib import Path

from analyze import diagnostics, read_coefficients, samples

LIMITS = {"Cl": 0.005, "Cd": 0.00050, "Cm": 0.002}
MASS_LIMIT = 1e-5
WINDOW = 100


def evaluate(case, previous=None):
    meta = json.loads((case/"case.json").read_text())
    log = (case/"logs"/"solver.log").read_text(errors="replace")
    residuals = {r["iteration"]: r for r in diagnostics(log)}
    rows = {r["iteration"]: r for r in read_coefficients(case)}
    end = int(max(rows))
    start = meta.get("start_iteration", 0)
    patches = ("farfield", "inlet", "outlet")
    flow = [samples(case, name+"MassFlux", "surfaceFieldValue.dat") for name in patches]
    if previous is not None:
        prior = json.loads((previous/"case.json").read_text())
        prior_log = (previous/"logs"/"solver.log").read_text(errors="replace")
        if meta.get("restart_from") != previous.name or prior["iterations"] != start or not re.search(r"(?m)^End\s*$", prior_log):
            raise ValueError("The preceding run must be the completed, contiguous source of the restart")
        same_files = [
            "system/fvSchemes", "system/fvSolution", "system/fvConstraints",
            "constant/physicalProperties", "constant/momentumTransport",
            "constant/polyMesh/points", "constant/polyMesh/faces", "constant/polyMesh/owner",
            "constant/polyMesh/neighbour", "constant/polyMesh/boundary",
        ] + [str(start)+"/"+n for n in ("p", "U", "T", "k", "omega", "phi")]
        if any((case/f).read_bytes() != (previous/f).read_bytes() for f in same_files):
            raise ValueError("Mesh, numerical settings and checkpoint must match before joining runs")
        residuals.update({r["iteration"]: r for r in diagnostics(prior_log) if r["iteration"] <= start})
        rows.update({r["iteration"]: r for r in read_coefficients(previous) if r["iteration"] <= start})
        for patch, series in zip(patches, flow):
            series.update({i: v for i,v in samples(previous, patch+"MassFlux", "surfaceFieldValue.dat").items()
                           if i <= start})
        start = prior.get("start_iteration", 0)
    windows = []
    for first in (end-2*WINDOW+1, end-WINDOW+1):
        steps = list(range(first, first+WINDOW))
        item = dict(first=first, last=steps[-1], complete=False)
        if first > start and all(i in rows and i in residuals and all(i in f for f in flow) for i in steps):
            coefficients = {key: [rows[i][key] for i in steps] for key in LIMITS}
            if all(math.isfinite(x) for series in coefficients.values() for x in series):
                mean = {k: statistics.mean(v) for k,v in coefficients.items()}
                ranges = {k: max(v)-min(v) for k,v in coefficients.items()}
                fluxes = [[float(f[i][0]) for f in flow] for i in steps]
                imbalance = [abs(sum(row)/row[1]) if row[1] else float("inf") for row in fluxes]
                limiter_count = sum(residuals[i]["limiter_active"] for i in steps)
                item.update(complete=True, mean=mean, range=ranges,
                            max_mass_imbalance=max(imbalance) if math.isfinite(max(imbalance)) else None,
                            limiter_steps=limiter_count)
                item["passed"] = (all(ranges[k] <= LIMITS[k] for k in LIMITS)
                                  and limiter_count == 0 and max(imbalance) <= MASS_LIMIT)
        windows.append(item)
    drift = None
    if all(w["complete"] for w in windows):
        drift = {k: abs(windows[1]["mean"][k]-windows[0]["mean"][k]) for k in LIMITS}
    ended = bool(re.search(r"(?m)^End\s*$", log)) and end == meta["iterations"]
    extended = case/"logs"/"checkMesh-full.log"
    return dict(final_iteration=end, reached_requested_end=ended, limits=LIMITS,
                preceding_case=previous.name if previous is not None else None,
                mass_limit=MASS_LIMIT, windows=windows, mean_drift=drift,
                iteratively_converged=bool(ended and all(w.get("passed") for w in windows)
                                           and drift and all(drift[k] <= LIMITS[k] for k in LIMITS)),
                extended_mesh_ok=extended.is_file() and "Mesh OK" in extended.read_text(errors="replace"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--previous", type=Path, help="join only a byte-verified continuation of this case")
    args = p.parse_args()
    result = evaluate(args.case, args.previous)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))

