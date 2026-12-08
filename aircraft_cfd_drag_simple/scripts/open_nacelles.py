"""Derive a flow-through diagnostic CAD by relieving the centerbody overlap."""
import argparse
import json
from pathlib import Path

import numpy as np
import openvsp_config

openvsp_config._IGNORE_IMPORTS = True
import openvsp as vsp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("geometry_data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--gap", type=float, default=0.35)
    args = parser.parse_args()
    if args.output.exists() or args.output.suffix.lower() != ".vsp3" or args.gap <= 0:
        parser.error("provide a new .vsp3 path and a positive nominal radial gap")
    source = json.loads(args.geometry_data.read_text(encoding="utf-8"))["gondolas"]
    vsp.ReadVSPFile(str(args.model.resolve()))
    components = {vsp.GetGeomName(g): g for g in vsp.FindGeoms()}
    edits = {}
    for engine in ("interior", "exterior"):
        g = source[engine]
        surface = vsp.GetXSecSurf(components[f"Gondola_{engine}_nucleo"], 0)
        radius = np.array(g["cuerpo_r"])
        axial = np.array(g["cuerpo_x"])
        upper = np.interp(axial, g["x"], g["r_int"])-args.gap
        # Ease back to the original radius for the first two meters after the lip of the exhaust.
        upper += np.maximum(axial-g["x_tobera"], 0)*0.30
        limited = np.minimum(radius, upper)
        if len(axial) != vsp.GetNumXSec(surface) or min(limited) < 0:
            raise ValueError("Model stations or requested gap do not match the source geometry")
        for i, r in enumerate(radius):
            section = vsp.GetXSec(surface, i)
            if not np.isclose(vsp.GetXSecWidth(section), 2*r, atol=1e-5):
                raise ValueError(f"Unexpected centerbody diameter at {engine} station {i}")
            if limited[i] < r:
                vsp.SetXSecWidthHeight(section, 2*limited[i], 2*limited[i])
        edits[engine] = [
            {"x_m": float(x), "original_radius_m": float(old), "new_radius_m": float(new)}
            for x, old, new in zip(axial, radius, limited) if new < old
        ]
    vsp.Update()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    vsp.WriteVSPFile(str(args.output.resolve()), vsp.SET_ALL)
    if not args.output.is_file():
        raise RuntimeError("OpenVSP did not write the derived model")
    args.output.with_suffix(".edits.json").write_text(json.dumps(
        {"nominal_radial_gap_m": args.gap, "centerbody_edits": edits}, indent=2)+"\n")


if __name__ == "__main__":
    main()
