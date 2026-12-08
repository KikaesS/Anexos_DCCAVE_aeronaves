"""Modelos de pista seca y gradiente para prediseño, en unidades SI."""

from itertools import product
from math import cos, radians, sin, sqrt, tan

from comun_md1 import G, atmosphere

SCREEN_TO = 35 * 0.3048
SCREEN_LANDING = 50 * 0.3048


def landing(mass, area, density, clmax, braking_g, flare_m, delay_s):
    vs = sqrt(2 * mass * G / (density * area * clmax))
    vref, vtd = 1.23 * vs, 1.15 * vs
    angle = radians(3)
    radius = flare_m / (1 - cos(angle))
    air = (SCREEN_LANDING - flare_m) / tan(angle) + radius * sin(angle)
    transition = delay_s * vtd
    rollout = vtd ** 2 / (2 * G * braking_g)
    from_50ft = air + transition + rollout
    return dict(vs_m_s=vs, vref_m_s=vref, vtd_m_s=vtd, air_m=air,
                transition_m=transition, roll_m=rollout, unfactored_m=from_50ft,
                field_m=from_50ft / .60, margin_m=2200 - from_50ft / .60)


def climb(mass, area, density, sound, static, loss, n, speed, cd0, k,
          cd_extra=0, rating=1, lapse=.90):
    q_s = .5 * density * speed ** 2 * area
    weight = G * mass
    cl = weight / q_s
    drag = q_s * (cd0 + k * cl ** 2 + cd_extra)
    thrust = n * static * loss * rating * (1 - lapse * speed / sound)
    excess = (thrust - drag) / weight
    if abs(excess) >= 1:
        raise ValueError("Exceso de empuje fuera del dominio del modelo.")
    return dict(speed_m_s=speed, cl=cl, drag_n=drag, thrust_n=thrust,
                gradient=excess / sqrt(1 - excess ** 2))


def takeoff(mass, area, density, sound, static, clmax, hot_factor, braking_g, lapse,
            *, steps=400, lof_factor=1.13):
    weight = mass * G
    vs = sqrt(2 * weight / (density * area * clmax))
    vr, vlof, v2 = (factor * vs for factor in (1.10, lof_factor, 1.20))
    cd0, cd_gear, cd_oei, k = .031, .018, .008, .052
    # La rodadura emplea un coeficiente de 0,02 en pista seca.
    # Durante la rotación se interpola la sustentación hasta L=W.
    def ground_a(v, n):
        q_s = .5 * density * v ** 2 * area
        cl_floor = .65
        frac = max(0., (v - vr) / (vlof - vr))
        cl = cl_floor + frac * (clmax / lof_factor ** 2 - cl_floor)
        normal = max(0., weight - q_s * cl)
        drag = q_s * (cd0 + cd_gear + (cd_oei if n == 3 else 0.) + .70 * k * cl ** 2)
        thrust = n * static * hot_factor * (1 - lapse * v / sound)
        return (thrust - drag - .02 * normal) / mass

    speeds = sorted({i * vlof / steps for i in range(steps + 1)} | {vr})
    ground_tables = {n: [ground_a(v, n) for v in speeds] for n in (3, 4)}
    if min(ground_tables[3]) <= 0:
        raise ValueError("La carrera OEI presenta aceleración no positiva.")
    from bisect import bisect_right

    def distances(n):
        acceleration = ground_tables[n]
        fn = [v / a for v, a in zip(speeds, acceleration)]
        s = [0.]
        for a, b, x, y in zip(fn, fn[1:], speeds, speeds[1:]):
            s.append(s[-1] + (a + b) * (y - x) * .5)
        return fn, s

    tables = {n: distances(n) for n in (3, 4)}

    def distance(n, v):
        fn, s = tables[n]
        if v >= vlof:
            return s[-1]
        i = bisect_right(speeds, v) - 1
        dv = v - speeds[i]
        slope = (fn[i + 1] - fn[i]) / (speeds[i + 1] - speeds[i])
        return s[i] + dv * (fn[i] + .5 * dv * slope)

    def air(n):
        values = [
            climb(mass, area, density, sound, static, hot_factor, n, speed,
                  cd0 + cd_gear, k, cd_oei if n == 3 else 0., lapse=lapse)["gradient"]
            for speed in (vlof, v2)
        ]
        if min(values) <= 0:
            raise ValueError("Sin gradiente positivo hasta 35 ft.")
        excess = min(x / sqrt(1 + x ** 2) for x in values)
        energy_height = SCREEN_TO + (v2 ** 2 - vlof ** 2) / (2 * G)
        return energy_height / excess

    air_aeo, air_oei = air(4), air(3)
    aeo = 1.15 * (distance(4, vlof) + air_aeo)

    def branch(vef):
        v1 = vef
        for _ in range(20):
            a = ground_a(v1, 3)
            v1 += .05 * ground_a(v1 + .025 * a, 3)
        if v1 > vr:
            return None
        common = distance(4, vef) + distance(3, v1) - distance(3, vef)
        go = common + distance(3, vlof) - distance(3, v1) + air_oei
        budget_stop = 2 * v1 + v1 ** 2 / (2 * braking_g * G)
        return dict(vef_m_s=vef, v1_m_s=v1, go_m=go,
                    stop_oei_m=common + budget_stop, stop_aeo_m=distance(4, v1) + budget_stop)

    def imbalance(row):
        return row["go_m"] - max(row["stop_oei_m"], row["stop_aeo_m"])

    # Sin VMCG medida, se explora 0,80 VR <= VEF <= VR, imponiendo V1 <= VR.
    lo, hi = .80 * vr, vr
    candidates = [row for i in range(121) if (row := branch(lo + (hi - lo) * i / 120))]
    if not candidates:
        raise ValueError("No hay VEF admisible dentro del intervalo explorado.")
    chosen = min(candidates, key=lambda row: max(row["go_m"], row["stop_oei_m"], row["stop_aeo_m"]))
    for a, b in zip(candidates, candidates[1:]):
        if imbalance(a) >= 0 >= imbalance(b):
            lo, hi = a["vef_m_s"], b["vef_m_s"]
            for _ in range(36):
                mid = (lo + hi) / 2
                candidate = branch(mid)
                if imbalance(candidate) > 0:
                    lo = mid
                else:
                    hi = mid
            chosen = branch((lo + hi) / 2)
            break
    stop = max(chosen["stop_oei_m"], chosen["stop_aeo_m"])
    field = max(aeo, chosen["go_m"], stop)
    grad2 = climb(mass, area, density, sound, static, hot_factor, 3, v2,
                  cd0, k, cd_oei, lapse=lapse)["gradient"]
    return dict(**chosen, stop_m=stop, aeo_115_m=aeo, air_aeo_m=air_aeo, air_oei_m=air_oei,
                field_m=field, margin_m=2900 - field, balance_residual_m=chosen["go_m"]-stop,
                vr_m_s=vr, vlof_m_s=vlof, v2_m_s=v2, grad2=grad2,
                brake_energy_bound_mj=.5 * mass * chosen["v1_m_s"] ** 2 / 1e6)


def benchmark_747(static):
    """Ajusta solo VLOF/VS con la curva ISA del gráfico de 747-8 del ACAP."""
    rho,sound,_=atmosphere(0)
    def simulate(mass,factor):
        return takeoff(mass,554.,rho,sound,static,2.23,1.,.35,.90,lof_factor=factor)
    lo,hi=1.13,1.20
    calibration=3094.
    assert simulate(447695,lo)["field_m"]>calibration>simulate(447695,hi)["field_m"]
    for _ in range(38):
        mid=(lo+hi)/2
        if simulate(447695,mid)["field_m"]>calibration:
            lo=mid
        else:
            hi=mid
    factor=(lo+hi)/2
    benchmark=simulate(400000,factor)["field_m"]
    return dict(lof_factor=factor, calibrated_mass_kg=447695, target_m=calibration,
                calculation_m=simulate(447695,factor)["field_m"],
                heldout_mass_kg=400000, heldout_graph_m_approx=2500., heldout_calculation_m=benchmark)


def run_field(area, mtow, mlw, thrust, aero_cl, alas_cl_to, alas_cl_l):
    land_cases, take_cases, climbs = [], [], []
    benchmark=benchmark_747(thrust)
    lof=benchmark["lof_factor"]
    lof_set=(1.13,lof,1.20)
    for dt in (0, 15):
        rho, sound, _ = atmosphere(0, dt)
        for cl, brake, flare, delay in product(
                sorted({1.9, 2.0, alas_cl_l, *aero_cl["landing"]}), (.29, .34, .39),
                (3., 5., 7.), (1., 2., 3.)):
            land_cases.append(dict(delta_isa_c=dt, clmax=cl, brake_g=brake,
                                   flare_height_m=flare, delay_s=delay,
                                   **landing(mlw, area, rho, cl, brake, flare, delay)))
        for cl, hot, brake, lapse, factor in product(
                sorted({alas_cl_to, *aero_cl["takeoff"]}),
                (1.,) if dt == 0 else (.90, .95, 1.), (.30, .35, .40), (.75, .90, 1.05), lof_set):
            take_cases.append(dict(delta_isa_c=dt, clmax=cl, hot_factor=hot,
                                   brake_g=brake, mach_lapse=lapse, lof_factor=factor,
                                   **takeoff(mtow, area, rho, sound, thrust, cl, hot, brake, lapse,lof_factor=factor)))
        for cl, hot, rating in product(
                sorted({alas_cl_l, *aero_cl["landing"]}),
                (1.,) if dt == 0 else (.90, .95, 1.), (.72, .85, .95)):
            for mode, n, clmax, factor, cd0, extra, target in (
                ("approach_OEI", 3, .90 * cl, 1.30, .047, .008, .027),
                ("landing_AEO", 4, cl, 1.23, .083, 0., .032),
            ):
                speed = factor * sqrt(2 * mlw * G / (rho * area * clmax))
                row = climb(mlw, area, rho, sound, thrust, hot, n, speed, cd0, .058, extra, rating)
                climbs.append(dict(delta_isa_c=dt, mode=mode, clmax_landing=cl,
                                   clmax_mode=clmax, hot_factor=hot, thrust_rating=rating,
                                   requirement=target, margin=row["gradient"]-target, **row))
    rho, sound, _ = atmosphere(0, 15)
    args = (mtow, area, rho, sound, thrust, alas_cl_to, .95, .35, .90)
    check = [takeoff(*args, steps=n,lof_factor=lof)["field_m"] for n in (200, 400, 800)]
    assert max(check) - min(check) < .5, check
    ref_l = next(r for r in land_cases if (r["delta_isa_c"], r["clmax"], r["brake_g"],
                                          r["flare_height_m"], r["delay_s"]) == (15, alas_cl_l, .34, 5., 2.))
    ref_t = takeoff(*args,lof_factor=lof)
    target = 2200 * .60
    base = ref_l["air_m"] + ref_l["transition_m"]
    required_g = ref_l["vtd_m_s"] ** 2 / (2 * G * (target - base))
    lo, hi = 1.0, 4.0
    for _ in range(50):
        mid = (lo + hi) * .5
        if landing(mlw, area, rho, mid, .34, 5., 2.)["field_m"] > 2200:
            lo = mid
        else:
            hi = mid
    return dict(landing_cases=land_cases, takeoff_cases=take_cases, climb_cases=climbs,
                benchmark_747=benchmark, numerical_grid_check_m=check, landing_ref_hot=ref_l, takeoff_ref_hot=ref_t,
                landing_required_brake_g_at_cl_ref=required_g, landing_required_cl_at_brake_ref=(lo+hi)/2)
