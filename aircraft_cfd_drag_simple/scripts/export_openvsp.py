"""Export the intersected exterior of a VSP model without modifying the input."""
import argparse
import hashlib
import json
from pathlib import Path

import openvsp_config

openvsp_config._IGNORE_IMPORTS = True
import openvsp as vsp

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("model", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
model, output = args.model.resolve(), args.output.resolve()
if output.suffix.lower() != ".stl" or output.exists():
    parser.error("use a new .stl output path")
vsp.ClearVSPModel()
vsp.ReadVSPFile(str(model))
vsp.Update()
objects = [(item, vsp.GetGeomName(item), vsp.GetGeomTypeName(item)) for item in vsp.FindGeoms()]
if not objects:
    raise RuntimeError("Empty OpenVSP model")
mesh = vsp.ComputeCompGeom(vsp.SET_ALL, False, 0)
if not mesh or mesh not in vsp.FindGeoms():
    raise RuntimeError("CompGeom did not produce a trimmed mesh")
for item in vsp.FindGeoms():
    vsp.SetSetFlag(item, vsp.SET_FIRST_USER, item == mesh)
vsp.ExportFile(str(output), vsp.SET_FIRST_USER, vsp.EXPORT_STL)
if not output.is_file() or not output.stat().st_size:
    raise RuntimeError("STL export failed")
output.with_suffix(".json").write_text(json.dumps({
    "model": model.name,
    "source_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
    "stl_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    "tool": vsp.GetVSPVersion(),
    "operation": "CompGeom full-aircraft trimmed mesh exported as STL",
    "components": [{"name": name, "type": kind} for _, name, kind in objects],
}, indent=2) + "\n")

