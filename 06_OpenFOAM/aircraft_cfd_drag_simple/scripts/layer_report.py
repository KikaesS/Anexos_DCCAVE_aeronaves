"""Measure actual layer coverage by wall area and CAD component."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from paraview import servermanager
from paraview.simple import MergeBlocks, OpenFOAMReader
from vtkmodules.util.numpy_support import numpy_to_vtk
from vtkmodules.vtkFiltersGeometry import vtkDataSetSurfaceFilter
from vtkmodules.vtkIOXML import vtkXMLPolyDataWriter

from region_loads import area_centers, save

def wall_values(path, patch, expected):
    raw = path.read_bytes()
    start = re.search(rb"(?m)^\s*"+re.escape(patch.encode("ascii"))+rb"\s*\{", raw)
    if not start:
        raise ValueError(f"No {patch} patch in {path}")
    value = re.search(rb"\bvalue\s+", raw[start.end():])
    offset = start.end()+value.end()
    uniform = re.match(rb"uniform\s+([^;]+);", raw[offset:])
    if uniform:
        return np.full(expected, float(uniform[1]))
    match = re.match(rb"nonuniform\s+List<scalar>\s+(\d+)\s*\(", raw[offset:])
    if not match or int(match[1]) != expected:
        raise ValueError("Wrong wall field size in "+str(path))
    offset += match.end()
    if re.search(rb"format\s+binary\s*;", raw[:start.start()]):
        arch = re.search(rb'arch\s+"(LSB|MSB);label=(?:32|64);scalar=(32|64)"', raw[:start.start()])
        dtype = ("<" if not arch or arch[1] == b"LSB" else ">") + ("f4" if arch and arch[2] == b"32" else "f8")
        size = np.dtype(dtype).itemsize
        if not raw[offset+expected*size:].lstrip().startswith(b")"):
            raise ValueError("Unsupported OpenFOAM binary scalar layout in "+str(path))
        return np.frombuffer(raw, dtype=dtype, count=expected, offset=offset).copy()
    return np.array(raw[offset:raw.index(b")", offset)].split(), dtype=float)


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("case", type=Path)
p.add_argument("--output", type=Path, required=True)
args = p.parse_args()
meta = json.loads((args.case/"case.json").read_text())
reader = OpenFOAMReader(FileName=str((args.case/"aircraft.foam").resolve()))
reader.SkipZeroTime = 0
args.output.mkdir(parents=True, exist_ok=True)
samples = {}
for patch in meta.get("wall_patches", ["aircraft"]):
    reader.MeshRegions = [next(n for n in reader.MeshRegions.Available if n.split("/")[-1] == patch)]
    reader.CellArrays = []
    wall = MergeBlocks(Input=reader)
    wall.UpdatePipeline(0)
    mesh = servermanager.Fetch(wall)
    _, areas = area_centers(mesh)
    area = np.linalg.norm(areas, axis=1)
    arrays = mesh.GetCellData()
    fields = {}
    for name in ("nSurfaceLayers", "thickness", "thicknessFraction"):
        fields[name] = wall_values(args.case/"0"/name, patch, len(area))
        vtk_field = numpy_to_vtk(fields[name], deep=True)
        vtk_field.SetName(name)
        arrays.AddArray(vtk_field)
    samples[patch] = (area, fields["nSurfaceLayers"], fields["thickness"])
    surface = vtkDataSetSurfaceFilter()
    surface.SetInputData(mesh)
    surface.Update()
    writer = vtkXMLPolyDataWriter()
    writer.SetFileName(str(args.output/f"layers_{patch}.vtp"))
    writer.SetInputConnection(surface.GetOutputPort())
    if not writer.Write():
        raise RuntimeError("Failed to write layer map")
samples["total"] = tuple(np.concatenate(values) for values in zip(*samples.values()))
rows = []
for patch, (area, count, thickness) in samples.items():
    a = float(area.sum())
    if a > 0:
        rows.append(dict(component=patch, half_area_m2=a,
                         area_fraction_with_layers=float(area[count > 0].sum()/a),
                         area_fraction_at_least_5=float(area[count >= 5].sum()/a),
                         area_weighted_layers=float(np.average(count, weights=area)),
                         area_weighted_stack_m=float(np.average(thickness, weights=area))))
save(args.output/"layer_coverage.csv", rows)

