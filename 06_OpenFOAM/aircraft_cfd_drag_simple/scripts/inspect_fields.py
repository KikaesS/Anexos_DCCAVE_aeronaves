"""Summarize a reconstructed flow field with ParaView's OpenFOAM reader."""
import argparse
import json
from pathlib import Path

import numpy as np
from paraview import servermanager
from paraview.simple import CellCenters, CellSize, MergeBlocks, OpenFOAMReader
from vtkmodules.util.numpy_support import vtk_to_numpy

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("case", type=Path)
p.add_argument("--output", type=Path, required=True)
p.add_argument("--time", type=float, help="reconstructed iteration")
args = p.parse_args()
meta = json.loads((args.case/"case.json").read_text())
reader = OpenFOAMReader(FileName=str((args.case/"aircraft.foam").resolve()))
reader.MeshRegions = ["internalMesh"]
time = max(reader.TimestepValues) if args.time is None else args.time
if time not in reader.TimestepValues:
    p.error("requested iteration is not reconstructed")
if time <= 0:
    p.error("no reconstructed result found")
reader.CellArrays = [n for n in ("p", "T", "Ma", "U", "rho") if n in reader.CellArrays.Available]
centers = CellCenters(Input=MergeBlocks(Input=reader))
centers.UpdatePipeline(time)
data = servermanager.Fetch(centers)
positions = vtk_to_numpy(data.GetPoints().GetData())
fields = {}
for name in reader.CellArrays:
    values = vtk_to_numpy(data.GetPointData().GetArray(name))
    if values.ndim > 1:
        values = np.linalg.norm(values, axis=1)
    i, j = np.argmin(values), np.argmax(values)
    stats = dict(min=float(values[i]), min_at=positions[i].tolist(), max=float(values[j]),
                 max_at=positions[j].tolist(), mean=float(np.mean(values)))
    if name == "p":
        pmin, pmax = meta.get("pressure_floor_factor", 0.25)*meta["isa"]["p"], 2.5*meta["isa"]["p"]
        stats["cells_at_floor"] = int(np.count_nonzero(values <= pmin*(1+1e-7)))
        stats["cells_at_ceiling"] = int(np.count_nonzero(values >= pmax*(1-1e-7)))
    fields[name] = stats
result = dict(iteration=time, cells=len(positions), fields=fields)
if meta.get("load_multiplier", 1) == 2:
    symmetry = meta.get("symmetry_patch", "midPlane")
    plane = next(name for name in reader.MeshRegions.Available if name.split("/")[-1] == symmetry)
    reader.MeshRegions = [plane]
    reader.CellArrays = []
    plane_data = MergeBlocks(Input=reader)
    plane_data.UpdatePipeline(time)
    patch = servermanager.Fetch(plane_data)
    y = vtk_to_numpy(patch.GetPoints().GetData())[:, 1]
    result["symmetry_plane"] = dict(faces=patch.GetNumberOfCells(),
                                    max_abs_y_m=float(np.max(np.abs(y))))
if "yPlus" in reader.CellArrays.Available:
    walls = meta.get("wall_patches", ["aircraft"])
    reader.MeshRegions = [name for name in reader.MeshRegions.Available if name.split("/")[-1] in walls]
    reader.CellArrays = ["yPlus"]
    wall_sizes = CellSize(Input=MergeBlocks(Input=reader))
    wall_sizes.UpdatePipeline(time)
    wall_data = servermanager.Fetch(wall_sizes).GetCellData()
    area = vtk_to_numpy(wall_data.GetArray("Area"))
    yplus = vtk_to_numpy(wall_data.GetArray("yPlus"))
    order = np.argsort(yplus)
    area_cdf = np.cumsum(area[order])/np.sum(area)
    result["wall_y_plus"] = dict(
        min=float(yplus.min()),
        max=float(yplus.max()),
        area_weighted_mean=float(np.average(yplus, weights=area)),
        area_weighted_median=float(yplus[order[np.searchsorted(area_cdf, 0.5)]]),
        area_fraction_30_to_100=float(np.sum(area[(yplus >= 30) & (yplus <= 100)])/np.sum(area)),
        area_fraction_below_300=float(np.sum(area[yplus < 300])/np.sum(area)),
        area_fraction_above_1000=float(np.sum(area[yplus > 1000])/np.sum(area)),
    )
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(result, indent=2)+"\n")





