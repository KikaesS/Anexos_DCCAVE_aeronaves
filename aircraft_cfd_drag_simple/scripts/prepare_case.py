"""Generate a fresh OpenFOAM Foundation 10 external-flow case from JSON inputs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
G = 9.80665
R = 287.05287
GAMMA = 1.4


def isa(altitude_ft, mach, mass, area, chord):
    h = altitude_ft * 0.3048
    if not 0 <= h <= 20000:
        raise ValueError("ISA implementation covers 0 to 20 km")
    t = 288.15 - 0.0065 * min(h, 11000)
    p = 101325 * (t / 288.15) ** (G / (0.0065 * R))
    p *= math.exp(-G * max(0, h - 11000) / (R * t))
    rho = p / (R * t)
    a = math.sqrt(GAMMA * R * t)
    u = mach * a
    mu = 1.458e-6 * t**1.5 / (t + 110.4)
    q = 0.5 * rho * u * u
    return dict(T=t, p=p, rho=rho, a=a, U=u, mu=mu, q=q,
                reynolds_reference_chord=rho*u*chord/mu, CL_required=mass*G/(q*area))


def vec(values):
    return "(" + " ".join(f"{x:.10g}" for x in values) + ")"


def load(kind, name):
    if Path(name).name != name:
        raise ValueError("Use a configuration name without directories")
    return json.loads((ROOT / "configs" / kind / (name + ".json")).read_text(encoding="utf-8-sig"))


def write(case, path, body, kind="dictionary"):
    target = case / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f"FoamFile\n{{\n    version 2.0;\n    format ascii;\n    class {kind};\n"
        f"    object {target.name};\n}}\n\n" + body.strip() + "\n", encoding="ascii")


def mesh_dicts(case, aircraft, mesh, split_farfield):
    (xmin, ymin, zmin), (xmax, ymax, zmax) = aircraft["bounds_m"]
    half = aircraft.get("half_model", False)
    length = xmax - xmin
    if "domain_bounds_m" in mesh:
        (x0, y0, z0), (x1, y1, z1) = mesh["domain_bounds_m"]
    else:
        front, aft, lateral, vertical = (factor*length for factor in mesh["domain_length_multiples"])
        x0, x1 = xmin-front, xmax+aft
        y0, y1 = (0 if half else ymin-lateral), ymax+lateral
        z0, z1 = zmin-vertical, zmax+vertical
    vertices = ((x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),
                (x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1))
    resolution = tuple(math.ceil(d/mesh["base_cell_m"]) for d in (x1-x0,y1-y0,z1-z0))
    upstream, downstream = "(0 4 7 3)", "(1 2 6 5)"
    faces = "(0 1 5 4) (3 7 6 2) (0 3 2 1) (4 5 6 7)"
    axial_patches = ""
    if half:
        faces = faces.replace("(0 1 5 4) ", "")
    symmetry_patch = "midPlane { type symmetryPlane; faces ((0 1 5 4)); }" if half else ""
    if split_farfield:
        axial_patches = (f"inlet {{ type patch; faces ({upstream}); }} "
                         f"outlet {{ type patch; faces ({downstream}); }}")
    else:
        faces = f"{upstream} {downstream} {faces}"
    write(case, "system/blockMeshDict", f"""
convertToMeters 1;
vertices ({' '.join(map(vec, vertices))});
blocks (hex (0 1 2 3 4 5 6 7) {vec(resolution)} simpleGrading (1 1 1));
edges ();
boundary (farfield {{ type patch; faces ({faces}); }} {axial_patches} {symmetry_patch});
mergePatchPairs ();""")
    layers = mesh["layers"]
    relative_layers = mesh.get("relative_layers", False)
    layer_outputs = "writeFlags (layerSets layerFields);" if mesh.get("layer_fields") else ""
    layer_sizes = (f'finalLayerThickness {mesh["final_layer_fraction"]};' if relative_layers else
                   f'firstLayerThickness {mesh.get("first_layer_m", 0.002)};')
    local_boxes = mesh.get("local_boxes", {})
    box_geometry = "\n".join(
        f"    {name} {{ type searchableBox; min {vec(box['min'])}; max {vec(box['max'])}; }}"
        for name, box in local_boxes.items()
    )
    box_levels = " ".join(
        f"{name} {{ mode inside; levels ((1E15 {box['level']})); }}"
        for name, box in local_boxes.items()
    )
    features = "()"
    if "feature_level" in mesh:
        features = f'({{ file "aircraft.eMesh"; level {mesh["feature_level"]}; }})'
        write(case, "system/surfaceFeaturesDict", """
surfaces ("aircraft.stl");
includedAngle 150;
geometricTestOnly yes;
subsetFeatures { openEdges no; nonManifoldEdges no; }
writeObj no;""")
    wake_min, wake_max = mesh.get("wake_bounds_m", (
        (xmin+0.35*length, (0 if half else ymin-2), zmin-2),
        (xmax+0.8*length, ymax+2, zmax+2)))
    location = mesh.get("location_in_mesh", (xmin-0.5*length, y0+0.11*(y1-y0), (z0+z1)/2))
    write(case, "system/snappyHexMeshDict", f"""
castellatedMesh true;
snap true;
addLayers {'true' if layers else 'false'};
{layer_outputs}
geometry
{{
    aircraft.stl {{ type triSurfaceMesh; name aircraft; }}
{box_geometry}
    wake
    {{
        type searchableBox;
        min {vec(wake_min)};
        max {vec(wake_max)};
    }}
}}
castellatedMeshControls
{{
    maxLocalCells {mesh["max_cells"]};
    maxGlobalCells {mesh["max_cells"]};
    minRefinementCells 0;
    nCellsBetweenLevels 3;
    features {features};
    refinementSurfaces
    {{
        aircraft {{ level {vec(mesh["body_levels"])}; patchInfo {{ type wall; }} }}
    }}
    resolveFeatureAngle {mesh.get("resolve_feature_angle", 35)};
    refinementRegions {{ wake {{ mode inside; levels ((1E15 {mesh["wake_level"]})); }} {box_levels} }}
    locationInMesh {vec(location)};
    allowFreeStandingZoneFaces true;
}}
snapControls
{{
    nSmoothPatch {mesh.get("smooth_patch", 5)};
    tolerance {mesh.get("snap_tolerance", 1.35)};
    nSolveIter {mesh.get("snap_solve_iterations", 60)};
    nRelaxIter 8;
    nFeatureSnapIter {mesh.get("feature_snap_iterations", 6)};
    implicitFeatureSnap {"false" if "feature_level" in mesh else "true"};
    explicitFeatureSnap {"true" if "feature_level" in mesh else "false"};
    multiRegionFeatureSnap false;
}}
addLayersControls
{{
    relativeSizes {"true" if relative_layers else "false"};
    layers {{ "aircraft.*" {{ nSurfaceLayers {layers}; }} }}
    expansionRatio {mesh.get("layer_expansion", 1.22)};
    {layer_sizes}
    minThickness {mesh.get("min_layer_fraction", 0.1) if relative_layers else mesh.get("min_layer_m", 0.0005)};
    nGrow {mesh.get("layer_n_grow", 0)};
    featureAngle {mesh.get("layer_feature_angle", 60)};
    nRelaxIter 5;
    nSmoothSurfaceNormals 1;
    nSmoothNormals 3;
    nSmoothThickness 10;
    maxFaceThicknessRatio 0.5;
    maxThicknessToMedialRatio {mesh.get("layer_medial_ratio", 0.3)};
    minMedialAxisAngle 90;
    nBufferCellsNoExtrude {mesh.get("layer_buffer", 0)};
    nLayerIter {mesh.get("layer_iterations", 45)};
    nRelaxedIter {mesh.get("layer_iterations", 45)};
}}
meshQualityControls
{{
    maxNonOrtho 65;
    maxBoundarySkewness {mesh.get("max_boundary_skew", 3.9)};
    maxInternalSkewness 4;
    maxConcave 80;
    minVol 1e-13;
    minTetQuality {mesh.get("min_tet_quality", 1e-12)};
    minArea -1;
    minTwist 0.02;
    minDeterminant {mesh.get("min_determinant", 0.001)};
    minFaceWeight {mesh.get("min_face_weight", 0.02)};
    minVolRatio {mesh.get("min_vol_ratio", 0.01)};
    minTriangleTwist -1;
    nSmoothScale 4;
    errorReduction 0.75;
}}
mergeTolerance 1e-7;""")


def field(case, name, dims, value, far, wall, kind="volScalarField", axial=None, half=False):
    ends = ""
    if axial:
        inlet, outlet = axial
        ends = f"inlet {{ {inlet} }}\n    outlet {{ {outlet} }}"
    symmetry = "midPlane { type symmetryPlane; }" if half else ""
    write(case, "0/" + name, f"""
dimensions [{dims}];
internalField uniform {value};
boundaryField
{{
    farfield {{ {far} }}
    aircraft {{ {wall} }}
    {ends}
    {symmetry}
}}""", kind)


def solver_dicts(case, aircraft, cond, flow, iterations, processes):
    angle = math.radians(cond["alpha_deg"])
    drag = (math.cos(angle), 0, math.sin(angle))
    lift = (-math.sin(angle), 0, math.cos(angle))
    velocity = vec(flow["U"] * x for x in drag)
    pressure, temp = f"{flow['p']:.10g}", f"{flow['T']:.10g}"
    k = 1.5 * (cond["turbulence_intensity"] * flow["U"]) ** 2
    omega = math.sqrt(k) / (0.09**0.25 * cond["turbulence_length_m"])
    split = cond.get("split_farfield", False)
    half = aircraft.get("half_model", False)
    area_simulated = aircraft["area_m2"] * (0.5 if half else 1)
    def write_field(*args, **kwargs):
        field(case, *args, half=half, **kwargs)

    def axial(inlet, outlet):
        return (inlet, outlet) if split else None

    write_field("U", "0 1 -1 0 0 0 0", velocity,
          f"type freestreamVelocity; freestreamValue uniform {velocity}; value uniform {velocity};",
          " type noSlip;", "volVectorField",
          axial(f"type fixedValue; value uniform {velocity};",
                f"type pressureInletOutletVelocity; value uniform {velocity};"))
    write_field("p", "1 -1 -2 0 0 0 0", pressure,
          f"type freestreamPressure; freestreamValue uniform {pressure}; value uniform {pressure};",
          "type zeroGradient;", axial=axial("type zeroGradient;",
                    f"type fixedValue; value uniform {pressure};"))
    write_field("T", "0 0 0 1 0 0 0", temp,
          f"type inletOutlet; inletValue uniform {temp}; value uniform {temp};", "type zeroGradient;",
          axial=axial(f"type fixedValue; value uniform {temp};", "type zeroGradient;"))
    for name, dims, value, wall in [
        ("k", "0 2 -2 0 0 0 0", k, "kqRWallFunction"),
        ("omega", "0 0 -1 0 0 0 0", omega, "omegaWallFunction"),
    ]:
        write_field(name, dims, f"{value:.10g}",
              f"type inletOutlet; inletValue uniform {value:.10g}; value uniform {value:.10g};",
              f"type {wall}; value uniform {value:.10g};",
              axial=axial(f"type fixedValue; value uniform {value:.10g};", "type zeroGradient;"))
    write_field("nut", "0 2 -1 0 0 0 0", "0", "type calculated; value uniform 0;",
          "type nutkWallFunction; value uniform 0;",
          axial=axial("type calculated; value uniform 0;", "type calculated; value uniform 0;"))
    write_field("alphat", "1 -1 -1 0 0 0 0", "0", "type calculated; value uniform 0;",
          "type compressible::alphatWallFunction; Prt 0.85; value uniform 0;",
          axial=axial("type calculated; value uniform 0;", "type calculated; value uniform 0;"))
    write(case, "constant/physicalProperties", """
thermoType
{
    type hePsiThermo;
    mixture pureMixture;
    transport sutherland;
    thermo hConst;
    equationOfState perfectGas;
    specie specie;
    energy sensibleEnthalpy;
}
mixture
{
    specie { molWeight 28.96546; }
    thermodynamics { Cp 1004.685; Hf 0; }
    transport { As 1.458e-6; Ts 110.4; }
}""")
    write(case, "constant/momentumTransport", """
simulationType RAS;
RAS { model kOmegaSST; turbulence on; printCoeffs on; }""")
    write(case, "system/fvSchemes", """
ddtSchemes { default steadyState; }
gradSchemes { default cellLimited Gauss linear 1; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss upwind;
    div(phi,h) bounded Gauss upwind;
    div(phi,K) bounded Gauss upwind;
    div(phi,k) bounded Gauss upwind;
    div(phi,omega) bounded Gauss upwind;
    div(phid,p) Gauss upwind;
    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear limited 0.5; }
interpolationSchemes { default linear; }
snGradSchemes { default limited 0.5; }
wallDist { method meshWave; }""")
    transonic = cond.get("pressure_mode", "compressible") == "transonic"
    write(case, "system/fvSolution", f"""
solvers
{{
    p {{ solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.03; maxIter 120; }}
    "(U|h|k|omega)" {{ solver PBiCGStab; preconditioner DILU; tolerance 1e-8; relTol 0.1; }}
}}
SIMPLE {{ nNonOrthogonalCorrectors 0; transonic {"yes" if transonic else "no"}; }}
relaxationFactors
{{
    fields {{ p {0.2 if split else 0.15}; rho {0.025 if transonic else 0.08}; }}
    equations {{ {"p 0.7;" if transonic else ""} U {0.4 if transonic else 0.6}; h 0.55; k 0.4; omega 0.4; }}
}}""")
    if cond.get("robust_start", True):
        write(case, "system/fvConstraints", f"""
limitPressure
{{
    type limitPressure;
    min {cond.get("pressure_floor_factor", 0.25)*flow["p"]:.10g};
    max {2.5*flow["p"]:.10g};
}}
limitTemperature
{{
    type limitTemperature;
    selectionMode all;
    min 130;
    max 400;
}}""")
    common = f"""libs ("libforces.so"); patches (aircraft); pRef {pressure};
        CofR {vec(aircraft['moment_center_m'])}; writeControl timeStep; writeInterval 1;"""
    patches = ("farfield", "inlet", "outlet") if split else ("farfield",)
    mass_monitors = "".join(f"""
    {patch}MassFlux
    {{
        type surfaceFieldValue; libs ("libfieldFunctionObjects.so");
        writeFields false; writeControl timeStep; writeInterval 1;
        regionType patch; name {patch}; operation sum; fields (phi);
    }}
""" for patch in patches)
    write(case, "system/controlDict", f"""
application rhoSimpleFoam;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {iterations};
deltaT 1;
writeControl timeStep;
writeInterval {math.gcd(iterations, 50)};
purgeWrite 2;
writeFormat binary;
writePrecision 10;
runTimeModifiable true;
functions
{{
    coefficients
    {{
        type forceCoeffs; {common}
        rhoInf {flow["rho"]:.10g}; magUInf {flow["U"]:.10g};
        liftDir {vec(lift)}; dragDir {vec(drag)}; pitchAxis (0 1 0);
        lRef {aircraft["chord_m"]}; Aref {area_simulated:.10g};
    }}
    loads {{ type forces; {common} }}
{mass_monitors}    Mach {{ type MachNo; libs ("libfieldFunctionObjects.so"); writeControl writeTime; }}
    yPlus {{ type yPlus; libs ("libfieldFunctionObjects.so"); writeControl writeTime; }}
    wallShearStress
    {{
        type wallShearStress; libs ("libfieldFunctionObjects.so");
        patches (aircraft); writeControl writeTime;
    }}
}}""")
    if half:
        write(case, "system/symmetryFluxDict", """
functions
{
    symmetryFlux
    {
        type surfaceFieldValue;
        libs ("libfieldFunctionObjects.so");
        writeFields false;
        regionType patch;
        name midPlane;
        operation sumMag;
        fields (phi);
    }
}""")
    write(case, "system/decomposeParDict", f"numberOfSubdomains {processes};\nmethod scotch;")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aircraft", default="b747_8i_half")
    parser.add_argument("--condition", default="cruise_mk2")
    parser.add_argument("--mesh", default="media_cfd")
    parser.add_argument("--alpha", type=float)
    parser.add_argument("--pressure-mode", choices=("transonic", "compressible"), default="compressible")
    parser.add_argument("--iterations", type=int, default=200)
    parser.add_argument("--processes", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    aircraft = load("aircraft", args.aircraft)
    cond = load("flight_conditions", args.condition)
    mesh = load("mesh", args.mesh)
    if args.alpha is not None:
        cond["alpha_deg"] = args.alpha
    cond["pressure_mode"] = args.pressure_mode
    geom = ROOT / aircraft["geometry"]
    if not geom.is_file() or geom.suffix.lower() != ".stl":
        parser.error("aircraft geometry must be an existing STL")
    if min(aircraft["area_m2"], aircraft["chord_m"], cond["mass_kg"], cond["mach"]) <= 0:
        parser.error("reference dimensions, mass and Mach must be positive")
    if args.iterations < 1 or args.processes < 1:
        parser.error("iterations and process count must be positive")
    if any(b <= a for a,b in zip(*aircraft["bounds_m"])):
        parser.error("invalid bounds")
    half = aircraft.get("half_model", False)
    if half and (aircraft["moment_center_m"][1] != 0 or
                 not aircraft["bounds_m"][0][1] < 0 < aircraft["bounds_m"][1][1]):
        parser.error("half model requires a full STL across y=0 and a moment center on that plane")
    flow = isa(cond["altitude_ft"], cond["mach"], cond["mass_kg"],
               aircraft["area_m2"], aircraft["chord_m"])
    case = args.output
    case.mkdir(parents=True)
    (case/"constant"/"triSurface").mkdir(parents=True)
    shutil.copyfile(geom, case/"constant"/"triSurface"/"aircraft.stl")
    mesh_dicts(case, aircraft, mesh, cond.get("split_farfield", False))
    solver_dicts(case, aircraft, cond, flow, args.iterations, args.processes)
    info = dict(aircraft=aircraft, flight=cond, mesh=mesh, isa=flow, processes=args.processes,
                iterations=args.iterations, load_multiplier=2 if half else 1,
                transonic=args.pressure_mode == "transonic",
                force_coeffs_area_m2=aircraft["area_m2"]*(0.5 if half else 1),
                pressure_floor_factor=cond.get("pressure_floor_factor", 0.25),
                geometry_sha256=hashlib.sha256(geom.read_bytes()).hexdigest())
    (case/"case.json").write_text(json.dumps(info, indent=2)+"\n", encoding="ascii")
    (case/"aircraft.foam").touch()
    print(json.dumps(flow, indent=2))


if __name__ == "__main__":
    main()












