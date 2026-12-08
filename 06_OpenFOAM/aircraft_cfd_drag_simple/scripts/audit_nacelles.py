"""Measure mesh occupancy and axial mass flux in the CAD nacelle bores."""
import argparse
import csv
import math
from pathlib import Path

import numpy as np
from paraview import servermanager
from paraview.simple import MergeBlocks, OpenFOAMReader
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonCore import vtkIdList, vtkPoints
from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator
from vtkmodules.vtkFiltersCore import vtkCleanPolyData, vtkPolyDataConnectivityFilter
from vtkmodules.vtkFiltersModeling import vtkSelectEnclosedPoints
from vtkmodules.vtkFiltersGeneral import vtkOBBTree
from vtkmodules.vtkIOGeometry import vtkSTLReader


# Centers and lip positions of the starboard cowl STL, in the CAD frame.
ENGINES = {"interior": (27.138, 12.029, 2.6915),
           "exterior": (35.834, 21.155, 3.6315)}
STATIONS = (0.35, 0.8, 1.5, 2.5, 3.5, 4.5, 5.0)
RADIUS = 1.76
N_ANGLES = 180
N_RADIAL = 90


def section_samples(cad, x, y, z):
    """Integrate the cavity up to the first intersection with the cowl."""
    points, ids = vtkPoints(), vtkIdList()
    start = np.array([x, y, z])
    radii = RADIUS*(np.arange(N_RADIAL)+0.5)/N_RADIAL
    weights = (2*math.pi/N_ANGLES)*(RADIUS/N_RADIAL)*radii
    for angle in 2*math.pi*np.arange(N_ANGLES)/N_ANGLES:
        direction = np.array([0, math.cos(angle), math.sin(angle)])
        points.Reset()
        ids.Reset()
        cad.IntersectWithLine(start, start+RADIUS*direction, points, ids)
        hits = sorted((np.array(points.GetPoint(i))-start) @ direction
                      for i in range(points.GetNumberOfPoints()))
        if not hits:
            continue
        for radius, area in zip(radii, weights):
            if radius < hits[0]:
                yield start+radius*direction, area


def cowl_locators(surface):
    connectivity = vtkPolyDataConnectivityFilter()
    connectivity.SetInputData(surface)
    connectivity.SetExtractionModeToAllRegions()
    connectivity.Update()
    count = connectivity.GetNumberOfExtractedRegions()
    connectivity.SetExtractionModeToSpecifiedRegions()
    result = {}
    for i in range(count):
        connectivity.InitializeSpecifiedRegionList()
        connectivity.AddSpecifiedRegion(i)
        clean = vtkCleanPolyData()
        clean.SetInputConnection(connectivity.GetOutputPort())
        clean.Update()
        part = clean.GetOutput()
        xmin, _, ymin, ymax, _, _ = part.GetBounds()
        for name, (lip, y, _) in ENGINES.items():
            if abs(xmin-lip) < 0.05 and ymin < y < ymax:
                tree = vtkOBBTree()
                tree.SetDataSet(part)
                tree.BuildLocator()
                result[name] = tree
    if result.keys() != ENGINES.keys():
        raise ValueError("Could not identify both starboard cowls in the component STL")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, nargs="?")
    parser.add_argument("--cad", required=True, type=Path)
    parser.add_argument("--wall-stl", required=True, type=Path,
                        help="closed, merged STL actually used to generate the OpenFOAM mesh")
    parser.add_argument("--time", type=float)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    stl = vtkSTLReader()
    stl.SetFileName(str(args.cad.resolve()))
    stl.Update()
    cowls = cowl_locators(stl.GetOutput())
    wall_stl = vtkSTLReader()
    wall_stl.SetFileName(str(args.wall_stl.resolve()))
    wall_stl.Update()
    solid = vtkSelectEnclosedPoints()
    solid.SetTolerance(1e-7)
    solid.Initialize(wall_stl.GetOutput())

    locator = None
    if args.case is not None:
        reader = OpenFOAMReader(FileName=str((args.case/"aircraft.foam").resolve()))
        if args.time not in reader.TimestepValues:
            parser.error("select a reconstructed iteration with --time")
        reader.MeshRegions = ["internalMesh"]
        reader.CellArrays = ["U", "p", "T"]
        flow = MergeBlocks(Input=reader)
        flow.UpdatePipeline(args.time)
        mesh = servermanager.Fetch(flow)
        data = mesh.GetCellData()
        if args.time:
            ux = vtk_to_numpy(data.GetArray("U"))[:, 0]
            density = vtk_to_numpy(data.GetArray("p"))/(287.05*vtk_to_numpy(data.GetArray("T")))
        locator = vtkStaticCellLocator()
        locator.SetDataSet(mesh)
        locator.BuildLocator()

    rows = []
    for name, (lip, y, z) in ENGINES.items():
        for station in STATIONS:
            total = exterior_area = mesh_area = reversed_area = flux = velocity_integral = 0.0
            for point, area in section_samples(cowls[name], lip+station, y, z):
                total += area
                if solid.IsInsideSurface(point):
                    continue
                exterior_area += area
                if locator is None:
                    continue
                cell = locator.FindCell(point)
                if cell >= 0:
                    mesh_area += area
                    if args.time:
                        velocity_integral += ux[cell]*area
                        flux += density[cell]*ux[cell]*area
                        if ux[cell] < 0:
                            reversed_area += area
            if total <= 0:
                raise RuntimeError(f"No CAD bore samples for {name} at {station}")
            rows.append(dict(engine=name, x_m=lip+station, x_from_lip_m=station,
                             cowl_cavity_m2=total, open_merged_stl_m2=exterior_area,
                             fluid_in_bore_m2=mesh_area if locator is not None else None,
                             fluid_fraction=mesh_area/exterior_area if locator is not None and exterior_area else None,
                             axial_flux_kg_s=flux if args.time else None,
                             mean_ux_m_s=velocity_integral/mesh_area if mesh_area and args.time else None,
                             reversed_fraction=reversed_area/mesh_area if mesh_area and args.time else None))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
