"""Extract upper and lower Cp curves away from the nacelles and tail."""
import argparse
import json
from pathlib import Path

import numpy as np
from paraview import servermanager
from paraview.simple import MergeBlocks, OpenFOAMReader
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkPlane
from vtkmodules.vtkFiltersCore import vtkCutter

from analyze import write_csv
from region_loads import area_centers


def sections(case, stations, time=None):
    meta = json.loads((case / "case.json").read_text())
    reader = OpenFOAMReader(FileName=str((case / "aircraft.foam").resolve()))
    reader.MeshRegions = [n for n in reader.MeshRegions.Available if n.split("/")[-1] == "aircraft"]
    reader.CellArrays = ["p"]
    time = max(reader.TimestepValues) if time is None else time
    if time <= 0 or time not in reader.TimestepValues:
        raise ValueError("No reconstructed pressure result")

    wall = MergeBlocks(Input=reader)
    wall.UpdatePipeline(time)
    grid = servermanager.Fetch(wall)
    _, area = area_centers(grid)
    nz = numpy_to_vtk(area[:, 2] / np.linalg.norm(area, axis=1), deep=True)
    nz.SetName("fluid_normal_z")
    grid.GetCellData().AddArray(nz)
    rows = []
    for y in stations:
        plane = vtkPlane()
        plane.SetOrigin(0, y, 0)
        plane.SetNormal(0, 1, 0)
        cutter = vtkCutter()
        cutter.SetInputData(grid)
        cutter.SetCutFunction(plane)
        cutter.Update()
        cut = cutter.GetOutput()
        if not cut.GetNumberOfCells():
            raise ValueError(f"No wing wall found at y={y:g} m")
        centers, _ = area_centers(cut)
        x_le, x_te = cut.GetBounds()[:2]
        p = vtk_to_numpy(cut.GetCellData().GetArray("p")).astype(float)
        cp = (p - meta["isa"]["p"]) / meta["isa"]["q"]
        normal = vtk_to_numpy(cut.GetCellData().GetArray("fluid_normal_z"))
        for i in np.argsort(centers[:, 0]):
            x, _, z = centers[i]
            side = "upper" if normal[i] < -0.2 else "lower" if normal[i] > 0.2 else "edge"
            rows.append(dict(iteration=time, y_m=y, side=side, x_m=x, z_m=z,
                             x_over_chord=(x-x_le)/(x_te-x_le), Cp=cp[i]))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stations", type=float, nargs="+", default=(25, 28, 31))
    args = parser.parse_args()
    if not all(24 <= y <= 33.5 for y in args.stations):
        parser.error("use span stations from 24 to 33.5 m to isolate the wing")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_csv(args.output, sections(args.case, args.stations))
