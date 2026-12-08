"""Check candidate compression locations above the outboard wing."""
import argparse
from pathlib import Path

import numpy as np
from paraview import servermanager
from paraview.simple import MergeBlocks, OpenFOAMReader
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator

from analyze import write_csv
from wing_sections import sections


def sample(case, stations, times):
    reader = OpenFOAMReader(FileName=str((case / "aircraft.foam").resolve()))
    reader.MeshRegions = ["internalMesh"]
    reader.CellArrays = ["Ma"]
    volume = MergeBlocks(Input=reader)
    profiles, candidates = [], []
    for time in times or [max(reader.TimestepValues)]:
        wall = sections(case, stations, time)
        volume.UpdatePipeline(time)
        grid = servermanager.Fetch(volume)
        mach = vtk_to_numpy(grid.GetCellData().GetArray("Ma"))
        locator = vtkStaticCellLocator()
        locator.SetDataSet(grid)
        locator.BuildLocator()
        for y in stations:
            upper = sorted((r for r in wall if r["y_m"] == y and r["side"] == "upper"),
                           key=lambda r: r["x_over_chord"])
            if len(upper) < 6:
                continue
            xi = np.linspace(max(0.12, upper[0]["x_over_chord"]),
                             min(0.90, upper[-1]["x_over_chord"]), 120)
            s = [r["x_over_chord"] for r in upper]
            x, z, cp = (np.interp(xi, s, [r[k] for r in upper]) for k in ("x_m", "z_m", "Cp"))
            for offset in (0.15, 0.30):
                indices = np.array([locator.FindCell((xx, y, zz+offset)) for xx, zz in zip(x, z)])
                values = np.where(indices >= 0, mach[indices], np.nan)
                profiles.extend(dict(iteration=time, y_m=y, z_offset_m=offset, x_over_chord=float(si),
                                     Mach=float(ma) if np.isfinite(ma) else None, wall_Cp=float(pp))
                                for si, ma, pp in zip(xi, values, cp))
                evidence = []
                for i in range(4, len(xi)-4):
                    before = np.median(values[i-4:i])
                    after = np.median(values[i:i+4])
                    rise = np.median(cp[i:i+4])-np.median(cp[i-4:i])
                    if before >= 1.02 and after <= 0.98 and rise >= 0.05:
                        evidence.append((rise, i, before, after))
                row = dict(iteration=time, y_m=y, z_offset_m=offset, candidate=bool(evidence),
                           x_over_chord=None, x_m=None, Mach_before=None, Mach_after=None, wall_Cp_rise=None)
                if evidence:
                    rise, i, before, after = max(evidence)
                    row.update(x_over_chord=float(xi[i]), x_m=float(x[i]), Mach_before=float(before),
                               Mach_after=float(after), wall_Cp_rise=float(rise))
                candidates.append(row)
    return profiles, candidates


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--times", type=float, nargs="+")
    args = parser.parse_args()
    profiles, candidates = sample(args.case, (17.5, 25, 28, 31), args.times)
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "near_wing_mach.csv", profiles)
    write_csv(args.output / "compression_candidates.csv", candidates)
