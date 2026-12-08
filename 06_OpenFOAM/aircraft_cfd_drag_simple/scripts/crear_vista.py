# -*- coding: utf-8 -*-
"""Save a ParaView layout for an existing reconstructed OpenFOAM case."""
import json
import math
import os
import sys

from paraview import servermanager
from paraview.simple import (
    ColorBy, CreateView, GetActiveViewOrCreate,
    GetAnimationScene, GetLayout, OpenFOAMReader, SaveScreenshot, SaveState, SetActiveSource,
    SetActiveView, Show, Slice, Text,
)


case, state_path, station = sys.argv[1:4]
station = float(station)
requested_field = sys.argv[4] if len(sys.argv) > 4 else None
with open(os.path.join(case, "case.json")) as handle:
    meta = json.load(handle)
wall_min, wall_max = meta["aircraft"]["bounds_m"]
length = wall_max[0] - wall_min[0]

reader = OpenFOAMReader(
    registrationName="Volumen fluido", FileName=os.path.join(case, "aircraft.foam"))
reader.CaseType = "Reconstructed Case"
reader.MeshRegions = ["internalMesh"]
available = reader.CellArrays.Available
labels = dict(Ma="Mach", U="Velocidad [m/s]", p="Presión [Pa]", T="Temperatura [K]",
              rho="Densidad [kg/m³]", k="Energía cinética turbulenta", omega="Frecuencia específica")
field = requested_field or next((name for name in ("Ma", "U") if name in available), None)
if field not in available or field not in labels:
    raise ValueError("Campo no disponible. Elige entre " +
                     ", ".join(name for name in labels if name in available))
legend = labels[field]
reader.CellArrays = [name for name in labels if name in available]

# Match ParaView times to reconstructed pressure files on disk.
saved = []
for name in os.listdir(case):
    if os.path.isfile(os.path.join(case, name, "p")):
        try:
            value = float(name)
        except ValueError:
            continue
        if value > 0 and not (math.isinf(value) or math.isnan(value)):
            saved.append(value)
times = [t for t in reader.TimestepValues if t in saved]
if not times:
    raise ValueError("El caso no tiene campos reconstruidos posteriores a 0.")
time = max(times)
scene = GetAnimationScene()
scene.UpdateAnimationUsingDataTimeSteps()
scene.AnimationTime = time
reader.UpdatePipeline(time)
xmin, xmax, ymin, ymax, zmin, zmax = reader.GetDataInformation().GetBounds()
if not ymin < station < ymax:
    raise ValueError("El corte debe estar dentro del intervalo Y ({:.3f}, {:.3f}) m.".format(ymin, ymax))

cut = Slice(registrationName="Corte editable en Y", Input=reader)
cut.SliceType = "Plane"
cut.SliceType.Origin = [0, station, 0]
cut.SliceType.Normal = [0, 1, 0]
cut.Triangulatetheslice = 0
cut.UpdatePipeline(time)

overview = GetActiveViewOrCreate("RenderView")
layout = GetLayout(overview)
layout.SplitHorizontal(0, 0.48)
layout.SplitVertical(2, 0.5)
view_options = {"detachedFromLayout": True} if servermanager.vtkSMProxyManager.GetVersionMajor() < 6 else {}
mesh = CreateView("RenderView", **view_options)
flow = CreateView("RenderView", **view_options)
layout.AssignView(5, mesh)
layout.AssignView(6, flow)

detail_x = wall_min[0] + 0.46 * length
detail_z = wall_min[2] + 0.28 * (wall_max[2] - wall_min[2])
for view, x, z, scale, title in (
    (overview, (xmin + xmax) / 2, (zmin + zmax) / 2,
     max(0.65 * (xmax - xmin), 0.55 * (zmax - zmin)), "Malla del dominio"),
    (mesh, detail_x, detail_z, 0.15 * length, "Detalle de la malla"),
    (flow, detail_x, detail_z, 0.15 * length, legend + " en el corte"),
):
    view.ViewTime = time
    view.CameraParallelProjection = 1
    if hasattr(view, "UseColorPaletteForBackground"):
        view.UseColorPaletteForBackground = 0
    view.Background = [0.10, 0.15, 0.22]
    display = Show(cut, view)
    if view == flow:
        display.Representation = "Surface"
        ColorBy(display, ("CELLS", field))
        display.RescaleTransferFunctionToDataRange(True, False)
        display.SetScalarBarVisibility(view, True)
    else:
        display.Representation = "Surface With Edges"
        display.ColorArrayName = ["CELLS", ""]
        display.DiffuseColor = [0.78, 0.85, 0.92]
        display.EdgeColor = [0.10, 0.18, 0.28]
    view.CameraPosition = [x, station - 1.2 * (xmax - xmin), z]
    view.CameraFocalPoint = [x, station, z]
    view.CameraViewUp = [0, 0, 1]
    view.CameraParallelScale = scale
    label = Text(registrationName=title)
    label.Text = title
    heading = Show(label, view)
    locations = heading.GetProperty("WindowLocation").Available
    if "Upper Center" in locations:
        heading.WindowLocation = "Upper Center"
    heading.Color = [0.94, 0.96, 1.0]
    heading.FontSize = 12

SetActiveView(mesh)
SetActiveSource(cut)
SaveState(state_path)
if len(sys.argv) > 5:
    SaveScreenshot(sys.argv[5], layout, ImageResolution=[1680, 960])
print("Campo reconstruido {:g}. Corte Y = {:g} m. Campo de color {}.".format(time, station, field))
