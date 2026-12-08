"""Export nontrimmed CAD components for nearest-surface classification only."""
import argparse
import hashlib
import json
from pathlib import Path

import openvsp_config
openvsp_config._IGNORE_IMPORTS = True
import openvsp as vsp

GROUPS = {
    "fuselaje": ("Fuselaje", "Carenado_ala_fuselaje"),
    "ala": ("Ala", "Carenado_flap"),
    "cola": ("Estabilizador_horizontal", "Deriva"),
    "gondolas": ("Gondola_",),
    "pilones": ("Pilon_",),
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("model", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
source = args.model.resolve()
output = args.output.resolve()
output.mkdir(parents=True)
report = {"source": source.name, "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
          "openvsp_version": vsp.GetVSPVersion(), "groups": {}}
for group, prefixes in GROUPS.items():
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(source))
    vsp.Update()
    selected = []
    for geom in vsp.FindGeoms():
        name = vsp.GetGeomName(geom)
        selected_flag = name.startswith(prefixes)
        vsp.SetSetFlag(geom, vsp.SET_FIRST_USER, selected_flag)
        if selected_flag:
            selected.append(name)
    if not selected:
        raise RuntimeError("No CAD components for "+group)
    path = output/(group+".stl")
    vsp.ExportFile(str(path), vsp.SET_FIRST_USER, vsp.EXPORT_STL)
    if not path.exists() or not path.stat().st_size:
        raise RuntimeError("Empty STL for "+group)
    report["groups"][group] = selected
(output/"manifest.json").write_text(json.dumps(report, indent=2)+"\n")
