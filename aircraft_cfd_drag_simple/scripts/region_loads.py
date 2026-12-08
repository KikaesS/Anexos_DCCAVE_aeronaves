"""Postprocess the actual wall faces, grouping them by nearest original CAD surface."""
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np
from paraview import servermanager
from paraview.simple import MergeBlocks, OpenFOAMReader
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonCore import reference
from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator, vtkPlane
from vtkmodules.vtkFiltersCore import vtkCutter
from vtkmodules.vtkIOGeometry import vtkSTLReader

from analyze import dimensional_loads


def area_centers(grid):
    points = vtk_to_numpy(grid.GetPoints().GetData()).astype(float)
    centers, area_vectors = [], []
    for index in range(grid.GetNumberOfCells()):
        indices = grid.GetCell(index).GetPointIds()
        coordinates = points[[indices.GetId(j) for j in range(indices.GetNumberOfIds())]]
        center = coordinates.mean(axis=0)
        vectors = coordinates-center
        centers.append(center)
        area_vectors.append(0.5*np.cross(vectors, np.roll(vectors, -1, axis=0)).sum(axis=0))
    return np.array(centers), np.array(area_vectors)


def nearest_regions(points, paths):
    distances = np.empty((len(points), len(paths)))
    for j, path in enumerate(paths):
        reader = vtkSTLReader()
        reader.SetFileName(str(path))
        reader.Update()
        locator = vtkStaticCellLocator()
        locator.SetDataSet(reader.GetOutput())
        locator.BuildLocator()
        closest, cell, sub, distance2 = [0.0]*3, reference(0), reference(0), reference(0.0)
        for i, point in enumerate(points):
            locator.FindClosestPoint(point, closest, cell, sub, distance2)
            distances[i,j] = float(distance2)
    index = distances.argmin(axis=1)
    return index, np.sqrt(distances.min(axis=1))


def weighted_quantile(values, weights, probability):
    order = np.argsort(values)
    cdf = np.cumsum(weights[order])/weights.sum()
    return float(values[order[np.searchsorted(cdf, probability)]])


def save(path, rows):
    if rows:
        with path.open("w", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("--components", required=True, type=Path)
    p.add_argument("--time", type=float)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    case = args.case
    meta = json.loads((case/"case.json").read_text())
    reader = OpenFOAMReader(FileName=str((case/"aircraft.foam").resolve()))
    time = max(reader.TimestepValues) if args.time is None else args.time
    if time <= 0 or time not in reader.TimestepValues:
        p.error("select a reconstructed nonzero iteration")
    reader.MeshRegions = [next(n for n in reader.MeshRegions.Available if n.split("/")[-1] == "aircraft")]
    reader.CellArrays = ["p", "T", "wallShearStress", "yPlus"]
    wall = MergeBlocks(Input=reader)
    wall.UpdatePipeline(time)
    grid = servermanager.Fetch(wall)
    centers, area_vectors = area_centers(grid)
    area = np.linalg.norm(area_vectors, axis=1)
    data = grid.GetCellData()
    pressure = vtk_to_numpy(data.GetArray("p")).astype(float)
    shear = vtk_to_numpy(data.GetArray("wallShearStress")).astype(float)
    yplus = vtk_to_numpy(data.GetArray("yPlus"))
    temperature = vtk_to_numpy(data.GetArray("T")).astype(float)
    density = pressure/(287.05287*temperature)
    viscosity = 1.458e-6*temperature**1.5/(temperature+110.4)
    friction_velocity = np.sqrt(np.linalg.norm(shear, axis=1)/density)
    # The center of a prismatic first cell is approximately halfway through the layer.
    height_target = np.divide(200*viscosity/density, friction_velocity,
                              out=np.full(len(area), np.nan), where=friction_velocity > 1e-9)
    paths = sorted(args.components.glob("*.stl"))
    if not paths:
        p.error("no component STLs")
    region, distance = nearest_regions(centers, paths)
    angle = math.radians(meta["flight"]["alpha_deg"])
    direction = np.array([math.cos(angle), 0, math.sin(angle)])
    factor = meta["load_multiplier"]
    p_ref, q = meta["isa"]["p"], meta["isa"]["q"]
    pressure_drag = factor*(pressure-p_ref)*(area_vectors @ direction)
    viscous_drag = -factor*area*(shear @ direction)
    rows = []
    for i, path in enumerate(paths):
        mask = region == i
        total_area = area[mask].sum()
        target_mask = mask & np.isfinite(height_target)
        if total_area > 0:
            rows.append(dict(component=path.stem, faces=int(mask.sum()), half_area_m2=float(total_area),
                             pressure_drag_full_N=float(pressure_drag[mask].sum()),
                             viscous_drag_full_N=float(viscous_drag[mask].sum()),
                             y_plus_area_mean=float(np.average(yplus[mask], weights=area[mask])),
                             area_fraction_y_plus_above_1000=float(area[mask & (yplus > 1000)].sum()/total_area),
                             first_layer_y100_p50_m=weighted_quantile(height_target[target_mask], area[target_mask], 0.5) if target_mask.any() else None,
                             classification_distance_p95_m=float(np.percentile(distance[mask], 95))))
    exact = dimensional_loads(case, meta, time)
    if exact is None:
        raise RuntimeError("No forces.dat record at requested iteration")
    errors = {key: float(values.sum())-exact[key]["D_N"]
              for key, values in (("pressure", pressure_drag), ("viscous", viscous_drag))}
    check = all(abs(errors[k]) <= max(20, abs(exact[k]["D_N"])*0.015) for k in errors)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/"integration_check.json").write_text(json.dumps(
        dict(iteration=time, difference_vs_openfoam_N=errors, accepted=check), indent=2)+"\n")
    if not check:
        raise RuntimeError("Regional integration does not match OpenFOAM totals: "+str(errors))
    save(args.output/"wall_loads.csv", rows)
    wing = next((i for i, path in enumerate(paths) if path.stem == "ala"), None)
    if wing is not None:
        lift = np.array([-math.sin(angle), 0, math.cos(angle)])
        half_lift = (pressure-p_ref)*(area_vectors @ lift)
        span = meta["aircraft"]["bounds_m"][1][1]
        edges = np.linspace(0, span, 25)
        spanwise = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            mask = (region == wing) & (lo <= centers[:, 1]) & (centers[:, 1] < hi)
            spanwise.append(dict(y_min_m=float(lo), y_max_m=float(hi),
                                 pressure_lift_half_N=float(half_lift[mask].sum()),
                                 pressure_drag_half_N=float(pressure_drag[mask].sum()/factor)))
        save(args.output/"wing_span_pressure_load.csv", spanwise)
    # Use cut line cells, retaining the pressure from their original wall faces.
    cuts = []
    for station in (8, 16, 25, 31):
        plane = vtkPlane()
        plane.SetOrigin(0, station, 0)
        plane.SetNormal(0, 1, 0)
        cutter = vtkCutter()
        cutter.SetInputData(grid)
        cutter.SetCutFunction(plane)
        cutter.Update()
        section = cutter.GetOutput()
        cut_centers, _ = area_centers(section)
        pressures = vtk_to_numpy(section.GetCellData().GetArray("p"))
        for pt, value in zip(cut_centers, pressures):
            cuts.append(dict(y_m=station, x_m=float(pt[0]), z_m=float(pt[2]),
                             Cp=(float(value)-p_ref)/q))
    save(args.output/"wall_cp_sections.csv", sorted(cuts, key=lambda r: (r["y_m"], r["x_m"], r["z_m"])))


if __name__ == "__main__":
    main()


