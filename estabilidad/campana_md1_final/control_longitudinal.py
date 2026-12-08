"""Control longitudinal preliminar de la MD-1 final en rotación y aproximación."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
from itertools import pairwise, product
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from actualizar_md1 import G, ROOT, read, save, verify_inputs
from modelo_avl import build_geometry, run_avl, standard_commands


DATA = ROOT / "datos"
GEAR = ROOT.parents[1] / "sizing_tren_aterrizaje" / "resultados" / "md1_final"
OUTPUT = ROOT / "resultados" / "control_longitudinal.json"
ELEVATOR_LIMIT_DEG = 25.0
ROTATION_ACCEL_DEG_S2 = 5.0
LEADING_EDGE_DEG = 10.0
LANDING_PATH_DEG = 3.0
ROTATION_ELEVATOR_TEST_DEG = (0.0, -15.0, -ELEVATOR_LIMIT_DEG)


def cg_correction(balance):
    """Primer momento para sustituir solo las estaciones longitudinales del CAD."""
    ledger = balance["ledger_items"]
    payload = [row for row in ledger if row["group"] == "payload"]
    furniture = next(row for row in ledger if row["id"] == "furnishings")
    payload_mass = sum(row["mass_kg"] for row in payload)
    x_payload = sum(row["mass_kg"] * row["position_m"][0] for row in payload) / payload_mass
    items = [
        ("equipos de misión", 18000.0, furniture["position_m"][0], 24.29),
        ("carga de pago", payload_mass, x_payload, 38.07),
    ]
    return [
        dict(partida=name, masa_kg=mass, x_alas_m=old, x_cad_m=new,
             delta_primer_momento_kg_m=mass * (new - old))
        for name, mass, old, new in items
    ]


def gear_cases(path, correction, reference_z):
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))

    def select(phase, group, origin):
        return next(r for r in rows if (r["fase"], r["grupo"], r["origen"])
                    == (phase, group, origin))

    direct = "Estado directo de ALAS"
    forward = "Límite geométrico delantero"
    height = float(select("despegue", "Diseño", direct)["z_cg_suelo_m"])
    ground_z = reference_z - height

    def load(phase, group, origin, corrected):
        row = select(phase, group, origin)
        mass = float(row["masa_kg"])
        shift = correction / mass if corrected else 0.0
        return dict(masa_kg=mass, x_cg_m=float(row["x_cg_m"]) + shift,
                    delta_x_cg_m=shift, z_cg_m=float(row["z_cg_suelo_m"]) + ground_z,
                    origen=origin)

    return (
        ground_z,
        {
            "MTOW ALAS": load("despegue", "Diseño", direct, False),
            "MTOW con corrección CAD": load("despegue", "Diseño", direct, True),
            "MTOW delantero con corrección CAD": load("despegue", "Diseño", forward, True),
        },
        {
            "Llegada de ruta con corrección CAD": load("aterrizaje", "Llegada Haneda", direct, True),
            "MLW con corrección CAD": load("aterrizaje", "Diseño", "Interpolación de la curva de tanques ALAS", True),
            "MLW delantero con corrección CAD": load("aterrizaje", "Diseño", forward, True),
        },
    )


def avl_case(folder, raw, cfg, speed, sound, cg, flap, incidence, *, cl=0.0,
             control=None, ground=None):
    geometry, controls = build_geometry(raw, cfg, speed / sound, cg, 10, 0.70,
                                        flap=True, h_incidence=incidence, leading_edge=True)
    if ground is not None:
        lines = geometry.splitlines()
        lines[2] = f"0 1 {ground:.10f}"
        geometry = "\n".join(lines) + "\n"
    fixed = (0.0, control) if ground is not None else None
    commands = standard_commands(controls, cl, fixed=fixed, flap_angle=flap)
    slat = controls["slat"]
    commands.insert(commands.index("X"), f"{slat} {slat} {LEADING_EDGE_DEG}")
    st, _ = run_avl(folder, geometry, commands)
    if abs(st["flap"] - flap) > 1e-5 or abs(st["slat"] - LEADING_EDGE_DEG) > 1e-5:
        raise ValueError("AVL no aplicó el reglaje hipersustentado solicitado.")
    if control is not None and abs(st["elevator"] - control) > 1e-5:
        raise ValueError("AVL no aplicó la deflexión de elevador solicitada.")
    if ground is None and abs(st["CLtot"] - cl) > 2e-5:
        raise ValueError("AVL no cerró la sustentación en aproximación.")
    if ground is None and control is None and abs(st["Cmtot"]) > 1e-5:
        raise ValueError("AVL no cerró el momento en aproximación.")
    if ground is not None and abs(st["Alpha"]) > 1e-5:
        raise ValueError("AVL modificó la actitud prescrita en pista.")
    return dict(alpha_deg=st["Alpha"], elevador_deg=st["elevator"], CL=st["CLtot"],
                Cm=st["Cmtot"], CX=st["CXtot"], CZ=st["CZtot"], paneles=int(st["Vortices"]))


def rotation_balance(sample, load, qp_area, chord, ref, pivot, ground_z, inertia,
                     friction, pitch_accel, thrust, thrust_z):
    """Momentos sobre el CG en la pérdida inicial de reacción del morro."""
    x_cg = load["x_cg_m"]
    z_cg = load["z_cg_m"]
    arm = pivot - x_cg
    wheel_height = z_cg - ground_z
    mass = load["masa_kg"]
    lift = qp_area * sample["CL"]
    main_reaction = mass * (G + arm * pitch_accel) - lift
    cm_at_cg = sample["Cm"] + ((z_cg - ref[2]) * sample["CX"]
                               - (x_cg - ref[0]) * sample["CZ"]) / chord
    aero_moment = qp_area * chord * cm_at_cg
    thrust_moment = thrust * (z_cg - thrust_z)
    required = inertia * pitch_accel + main_reaction * (arm + friction * wheel_height)
    return dict(elevador_deg=sample["elevador_deg"], CL=sample["CL"], Cm_cg=cm_at_cg,
                reaccion_principal_n=main_reaction, momento_aero_nm=aero_moment,
                momento_empuje_nm=thrust_moment, momento_necesario_nm=required,
                saldo_nm=aero_moment + thrust_moment - required)


def rotation_interpolation(samples):
    """Interpola solo dentro del recorrido ensayado y con contacto principal."""
    if any(row["reaccion_principal_n"] <= 0 for row in samples):
        return None
    if samples[0]["saldo_nm"] >= 0:
        return 0.0
    for a, b in pairwise(samples):
        if a["saldo_nm"] < 0 <= b["saldo_nm"]:
            ratio = -a["saldo_nm"] / (b["saldo_nm"] - a["saldo_nm"])
            return a["elevador_deg"] + ratio * (b["elevador_deg"] - a["elevador_deg"])
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=OUTPUT)
    args = parser.parse_args()
    sources = {
        "base_alas": DATA / "design_database.json",
        "configuracion": DATA / "MD1_configuracion_final_ALAS.json",
        "geometria_avl": DATA / "avl_linear_cruise" / "avl" / "optimized_aircraft.avl",
        "centrados_tren": GEAR / "estados_centrado.csv",
        "entradas_tren": GEAR / "entrada_dimensionado.json",
        "resultados_tren": GEAR / "resultado.json",
    }
    db = read(sources["base_alas"])
    cfg = read(sources["configuracion"])
    raw = sources["geometria_avl"].read_text(encoding="ascii")
    states = verify_inputs(db, cfg, raw)
    gear = read(sources["entradas_tren"])
    gear_output = read(sources["resultados_tren"])
    geo = db["geometry"]
    s, chord = geo["reference_area_m2"], geo["mean_aerodynamic_chord_m"]
    aero = gear["aerodinamica"]
    rho = aero["densidad_despegue_kg_m3"]
    if not math.isclose(aero["superficie_m2"], s, abs_tol=1e-7):
        raise ValueError("El tren y ALAS usan referencias alares distintas.")
    # Velocidad del sonido a partir de la presión ISA a nivel del mar y la densidad del caso.
    sound = math.sqrt(1.4 * 101325.0 / rho)
    incidence = -cfg["landing_gear"]["takeoff_stabilizer_nose_up_deg"]
    inertia = states["maximum fuel takeoff"]["inertia_cg_kg_m2"]["iyy"]
    ref = states["maximum fuel takeoff"]["cg_m"]
    corrections = cg_correction(db["feasibility"]["mass_balance"])
    ground_z, rotation, approach = gear_cases(
        sources["centrados_tren"],
        sum(row["delta_primer_momento_kg_m"] for row in corrections),
        ref[2],
    )
    if not math.isclose(approach["Llegada de ruta con corrección CAD"]["z_cg_m"],
                        states["flown landing"]["cg_m"][2], abs_tol=1e-6):
        raise ValueError("El datum vertical del tren difiere entre despegue y llegada.")
    main_legs = [row for row in gear["geometria"]["grupos"] if row["clase"] == "principal"]
    pivots = {
        "resultante de patas principales": sum(row["x_m"] for row in main_legs) / len(main_legs),
        "último eje del tren de fuselaje": max(point[0] for point in gear_output["geometria"]["poligono"]),
    }
    engine = cfg["geometry"]["engine"]
    max_thrust = len(engine["z_per_engine_m"]) * engine["thrust_kn"] * 1000.0
    thrust_z = sum(engine["z_per_engine_m"]) / len(engine["z_per_engine_m"])
    mu = cfg["landing_gear"]["rotation_rolling_friction_coefficient"]
    pitch_accel = math.radians(ROTATION_ACCEL_DEG_S2)
    speed_r = aero["v_despegue_tas_m_s"]
    q_s = 0.5 * rho * speed_r**2 * s
    flap_to = (10.0, 20.0)
    flap_land = (30.0, cfg["mass_model"]["flap_deflection_angle_deg"])
    vref_factor = cfg["performance"]["vapp_vstall_land_factor"]

    with TemporaryDirectory(prefix="md1_control_longitudinal_") as temp:
        scratch = Path(temp)

        def rotation_sample(job):
            flap, elevator = job
            folder = scratch / f"rot_{flap}_{elevator}"
            return flap, avl_case(folder, raw, cfg, speed_r, sound, ref, flap, incidence,
                                  control=elevator, ground=ground_z)

        def approach_sample(job):
            (name, load), flap = job
            speed = vref_factor * math.sqrt(2 * load["masa_kg"] * G / (rho * s * aero["clmax_landing"]))
            cl = load["masa_kg"] * G * math.cos(math.radians(LANDING_PATH_DEG)) / (0.5 * rho * speed**2 * s)
            cg = (load["x_cg_m"], 0.0, load["z_cg_m"])
            folder = scratch / f"approach_{flap}_{list(approach).index(name)}"
            trim = avl_case(folder, raw, cfg, speed, sound, cg, flap, -3.0, cl=cl)
            elevator = trim["elevador_deg"]
            return dict(caso=name, **load, TAS_m_s=speed, flaps_deg=flap, ih_deg=-3.0,
                        CL_objetivo=cl, **trim, margen_recorrido_supuesto_deg=ELEVATOR_LIMIT_DEG - abs(elevator))

        with ThreadPoolExecutor(max_workers=2) as pool:
            rot = list(pool.map(rotation_sample, product(flap_to, ROTATION_ELEVATOR_TEST_DEG)))
            land = list(pool.map(approach_sample, product(approach.items(), flap_land)))

        # Comprueba el traslado de momentos frente a una nueva solución AVL en el CG delantero.
        forward = rotation["MTOW delantero con corrección CAD"]
        cg_forward = (forward["x_cg_m"], 0.0, forward["z_cg_m"])
        direct = avl_case(scratch / "verificacion_traslado", raw, cfg, speed_r, sound, cg_forward,
                          flap_to[-1], incidence, control=-15.0, ground=ground_z)
        sample = next(v for f, v in rot if f == flap_to[-1] and v["elevador_deg"] == -15.0)
        translated = rotation_balance(sample, forward, q_s, chord, ref, pivots["resultante de patas principales"],
                                      ground_z, inertia, mu, pitch_accel, 0.0, thrust_z)
        error = abs(direct["Cm"] - translated["Cm_cg"])
        if error > 3e-5:
            raise ValueError(f"El transporte de momento difiere de la corrida directa en {error:.3g}.")

    ground_results = []
    for (name, load), (support, pivot), flap, thrust_frac in product(
            rotation.items(), pivots.items(), flap_to, (0.0, 0.8)):
        samples = [rotation_balance(sample, load, q_s, chord, ref, pivot, ground_z,
                                    inertia, mu, pitch_accel, thrust_frac * max_thrust, thrust_z)
                   for f, sample in rot if f == flap]
        required = rotation_interpolation(samples)
        ground_results.append(dict(caso=name, **load, pivote=support, x_pivote_m=pivot,
                                   flaps_deg=flap, fraccion_empuje_estatico=thrust_frac,
                                   elevador_requerido_deg=required,
                                   margen_recorrido_supuesto_deg=None if required is None
                                   else ELEVATOR_LIMIT_DEG - abs(required), puntos=samples))

    save(args.salida, dict(
        caso="MD1_ih30", alcance="AVL potencial y equilibrio preliminar de cabeceo.",
        referencias=dict(S_m2=s, CMA_m=chord, rho_kg_m3=rho, recorrido_elevador_supuesto_deg=ELEVATOR_LIMIT_DEG,
                        mando_borde_ataque_deg=LEADING_EDGE_DEG),
        correccion_momento_cg=corrections,
        rotacion=dict(TAS_m_s=speed_r, ih_deg=incidence, theta_inicial_deg=0.0, aceleracion_deg_s2=ROTATION_ACCEL_DEG_S2,
                      Iy_kg_m2=inertia, z_suelo_m=ground_z, x_pivotes_m=pivots, mu=mu,
                      empuje_estatico_total_n=max_thrust, z_empuje_m=thrust_z,
                      error_traslado_Cm=error, casos=ground_results),
        aproximacion=dict(senda_descendente_deg=LANDING_PATH_DEG, factor_Vref=vref_factor, casos=land),
        procedencia={key: dict(archivo=path.relative_to(ROOT.parents[1]).as_posix(),
                                sha256=sha256(path.read_bytes()).hexdigest())
                     for key, path in sources.items()},
    ))
    print(args.salida)


if __name__ == "__main__":
    main()

