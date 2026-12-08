"""Export reflected wall and Mach slice datasets without an OpenGL context."""
import argparse
import json
from pathlib import Path

from paraview.simple import (Calculator, CellDatatoPointData, ExtractSurface, GetAnimationScene,
                             MergeBlocks, OpenFOAMReader, Reflect, SaveData, Slice, StreamTracer)

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("case", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--time", type=float)
p.add_argument("--stations", nargs="+", type=float, default=(10, 25),
               help="spanwise positions of the Mach slices in meters")
p.add_argument("--streamlines", action="store_true")
args = p.parse_args()
meta = json.loads((args.case/"case.json").read_text())
reader = OpenFOAMReader(FileName=str((args.case/"aircraft.foam").resolve()))
time = max(reader.TimestepValues) if args.time is None else args.time
if time not in reader.TimestepValues or time <= 0:
    p.error("select a reconstructed nonzero iteration")
GetAnimationScene().UpdateAnimationUsingDataTimeSteps()
GetAnimationScene().AnimationTime = time
args.output.mkdir(parents=True, exist_ok=True)

walls = meta.get("wall_patches", ["aircraft"])
reader.MeshRegions = [name for name in reader.MeshRegions.Available if name.split("/")[-1] in walls]
reader.CellArrays = [n for n in ("p", "T", "U", "yPlus", "wallShearStress") if n in reader.CellArrays.Available]
geometry = reader
if meta.get("load_multiplier", 1) == 2:
    geometry = Reflect(Input=reader)
    geometry.Plane = "Y"
    geometry.Center = 0
    geometry.CopyInput = 1
    geometry.FlipAllInputArrays = 1
cp = Calculator(Input=geometry)
cp.AttributeType = "Cell Data"
cp.ResultArrayName = "Cp"
cp.Function = f"(p-{meta['isa']['p']:.10g})/{meta['isa']['q']:.10g}"
wall_surface = ExtractSurface(Input=MergeBlocks(Input=cp))
wall_surface.UpdatePipeline(time)
SaveData(str(args.output/"pared_avion_completo.vtp"), proxy=wall_surface)

reader.MeshRegions = ["internalMesh"]
reader.CellArrays = [n for n in ("Ma", "p", "U", "rho", "T") if n in reader.CellArrays.Available]
for station in args.stations:
    section = Slice(Input=reader)
    section.SliceType = "Plane"
    section.SliceType.Origin = [0, station, 0]
    section.SliceType.Normal = [0, 1, 0]
    surface = ExtractSurface(Input=MergeBlocks(Input=section))
    surface.UpdatePipeline(time)
    SaveData(str(args.output/f"corte_y{station:g}.vtp"), proxy=surface)
if args.streamlines:
    bounds = meta["aircraft"]["bounds_m"]
    (xmin, ymin, zmin), (xmax, ymax, zmax) = bounds
    length = xmax-xmin
    points = CellDatatoPointData(Input=MergeBlocks(Input=reader))
    lines = StreamTracer(Input=points, SeedType="Line")
    lines.Vectors = ["POINTS", "U"]
    lines.IntegrationDirection = "FORWARD"
    lines.MaximumStreamlineLength = 1.8*length
    y0 = 0 if meta.get("load_multiplier", 1) == 2 else ymin
    lines.SeedType.Point1 = [xmin-0.2*length, y0+0.02*(ymax-y0), zmin+0.2*(zmax-zmin)]
    lines.SeedType.Point2 = [xmin-0.2*length, ymax*1.1, zmin+0.2*(zmax-zmin)]
    lines.SeedType.Resolution = 40
    lines.UpdatePipeline(time)
    SaveData(str(args.output/"lineas_corriente.vtp"), proxy=lines)
