"""Vuelo rígido lineal en ejes de estabilidad, unidades SI."""
from __future__ import annotations

import math
import numpy as np

G = 9.80665
R = 287.05287
EPS = 1e-8
LONG = ("du/V", "dalpha_rad", "q_rad_s", "dtheta_rad")
LAT = ("beta_rad", "p_rad_s", "r_rad_s", "phi_rad")
LONG_KEYS = ("CL", "CD", "CL_a", "CD_a", "Cm_a", "CL_q", "Cm_q",
             "CL_adot", "Cm_adot", "CL_de", "Cm_de")
LAT_KEYS = ("CY_b", "Cl_b", "Cn_b", "Cl_p", "Cn_p", "Cl_r", "Cn_r",
            "Cl_da", "Cn_da", "CY_dr", "Cl_dr", "Cn_dr")
SUPPLEMENT = ("CL_M", "CD_M", "Cm_M", "CT_u", "Cm_u", "CD_de",
              "CD_q", "CD_adot", "CY_p", "CY_r", "CY_da")


def num(value, name, minimum=None, maximum=None):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{name}: se requiere un número finito.")
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        raise ValueError(f"{name}: {value} fuera de [{minimum}, {maximum}].")
    return float(value)


def optional(mapping, key, default=0., minimum=None, maximum=None):
    return num(mapping.get(key, default), key, minimum, maximum)


def required(mapping, key, lo=None, hi=None):
    if key not in mapping:
        raise ValueError(f"Falta el campo obligatorio {key}.")
    return num(mapping[key], key, lo, hi)


def interval(x, name):
    if not isinstance(x, list) or len(x) != 2:
        raise ValueError(f"{name}: se esperan dos extremos [mínimo, máximo].")
    lo, hi = (num(t, name) for t in x)
    if lo >= hi:
        raise ValueError(f"{name}: el mínimo debe ser menor que el máximo.")
    return lo, hi


def isa(h):
    """ISA hasta 20 km, altura geopotencial [m]."""
    h = num(h, "alt_m", -500, 20000)
    if h <= 11000:
        t = 288.15 - .0065*h
        p = 101325*(t/288.15)**(G/(.0065*R))
    else:
        t = 216.65
        p = 22632.04*math.exp(-G*(h-11000)/(R*t))
    return p/(R*t), math.sqrt(1.4*R*t)


def condition(spec, plane, load):
    s = required(plane, "S_m2", 1e-6)
    b = required(plane, "b_m", 1e-6)
    c = required(plane, "c_m", 1e-6)
    h = optional(spec, "alt_m", 0)
    rho_isa, a = isa(h)
    rho = optional(spec, "rho_kg_m3", rho_isa, 1e-6)
    if "V_m_s" in spec:
        v = required(spec, "V_m_s", 1)
        mach = optional(spec, "Mach", v/a, .01, 1.2)
        if "Mach" in spec and abs(v/a-mach) > .01:
            raise ValueError("Mach y V_m_s no concuerdan con la temperatura ISA.")
    else:
        mach = required(spec, "Mach", .01, 1.2)
        v = mach*a
    m = required(load, "m_kg", 1)
    ix, iy, iz = (required(load, k, 1) for k in ("Ix", "Iy", "Iz"))
    ixz = optional(load, "Ixz")
    principal = np.linalg.eigvalsh([[ix, 0, -ixz], [0, iy, 0], [-ixz, 0, iz]])
    if principal[0] <= 0 or principal[2] > principal[0]+principal[1]+1e-6*principal[2]:
        raise ValueError("Tensor de inercia no físico (positividad o desigualdad triangular).")
    cg = required(load, "cg_mac", -1, 2)
    return dict(S=s, b=b, c=c, V=v, Mach=mach, rho=rho, Q=.5*rho*v*v,
                h=h, m=m, Ix=ix, Iy=iy, Iz=iz, Ixz=ixz, cg=cg)


def coefficients(spec):
    d = {k: required(spec, k) for k in LONG_KEYS+LAT_KEYS}
    d.update({k: optional(spec, k) for k in SUPPLEMENT})
    if d["CL"] <= 0 or d["CD"] <= 0 or d["CL_a"] <= 0:
        raise ValueError("CL, CD y CL_a deben ser positivos en el punto de vuelo.")
    return d


def static(c, d):
    sm = -d["Cm_a"]/d["CL_a"]
    return {"margen_MAC": sm, "punto_neutro_MAC": c["cg"]+sm,
            "Cm_alpha": d["Cm_a"], "CL_alpha": d["CL_a"],
            "Cn_beta": d["Cn_b"], "Cl_beta": d["Cl_b"],
            "longitudinal_restaurador": sm > 0,
            "direccional_restaurador": d["Cn_b"] > 0,
            "lateral_restaurador": d["Cl_b"] < 0}


def matrices(c, d):
    """E xdot = F x + H delta; V horizontal en el estado de referencia."""
    v = c["V"]
    qS = c["Q"]*c["S"]
    k = qS/(c["m"]*v)
    kM = qS*c["c"]/c["Iy"]
    hc, hb = c["c"]/(2*v), c["b"]/(2*v)
    ma = c["Mach"]
    E = np.eye(4)
    E[0, 1] = k*d["CD_adot"]*hc
    E[1, 1] += k*d["CL_adot"]*hc
    E[2, 1] = -kM*d["Cm_adot"]*hc
    F = np.array([
        [k*(-2*d["CD"]-ma*d["CD_M"]+d["CT_u"]), k*(d["CL"]-d["CD_a"]),
         -k*d["CD_q"]*hc, -G/v],
        [k*(-2*d["CL"]-ma*d["CL_M"]), -k*(d["CL_a"]+d["CD"]),
         1-k*d["CL_q"]*hc, 0],
        [kM*(ma*d["Cm_M"]+d["Cm_u"]), kM*d["Cm_a"], kM*d["Cm_q"]*hc, 0],
        [0, 0, 1, 0],
    ])
    H = np.array([[-k*d["CD_de"]], [-k*d["CL_de"]], [kM*d["Cm_de"]], [0.]])
    if np.linalg.cond(E) > 1e8 or E[1, 1] <= 0:
        raise ValueError("Modelo longitudinal descriptor singular o no físico.")
    long = np.linalg.solve(E, np.column_stack((F, H)))
    A, B = long[:, :4], long[:, 4:]
    J = np.array([[c["Ix"], -c["Ixz"]], [-c["Ixz"], c["Iz"]]])
    moment = qS*c["b"]*np.array([
        [d["Cl_b"], d["Cl_p"]*hb, d["Cl_r"]*hb, 0, d["Cl_da"], d["Cl_dr"]],
        [d["Cn_b"], d["Cn_p"]*hb, d["Cn_r"]*hb, 0, d["Cn_da"], d["Cn_dr"]]])
    lateral = np.vstack((
        [k*d["CY_b"], k*d["CY_p"]*hb, k*d["CY_r"]*hb-1, G/v, k*d["CY_da"], k*d["CY_dr"]],
        np.linalg.solve(J, moment), [0, 1, 0, 0, 0, 0]))
    return A, B, lateral[:, :4], lateral[:, 4:], E, F, H


def yaw_feedback(A, B, gain, wash, actuator):
    """δr añade gain*(r−z) tras actuador; ż=(r−z)/wash."""
    if not gain:
        return A, B
    k = num(gain, "yaw_gain_s", 0, 30)
    tw = num(wash, "washout_s", .02, 100)
    ta = num(actuator, "rudder_tau_s", .01, 20)
    C = np.zeros((6, 6))
    C[:4, :4] = A
    C[:4, 5] = B[:, 1]
    C[4, 2], C[4, 4] = 1/tw, -1/tw
    C[5, 2], C[5, 4], C[5, 5] = k/ta, -k/ta, -1/ta
    D = np.vstack((B, np.zeros((2, 2))))
    return C, D


def modal(A, axis, v, c, b):
    # Comparar formas en estados adimensionales; el orden y tipo son indicios,
    # no etiquetas forzadas si el patrón clásico no aparece.
    values, vec = np.linalg.eig(A)
    scale = np.asarray([1, 1, c/(2*v), 1] if axis == "long" else
                       [1, b/(2*v), b/(2*v), 1]+([b/(2*v), 1] if len(A)==6 else []))
    ii = [i for i, z in enumerate(values) if z.imag >= -EPS]
    groups = []
    for i in sorted(ii, key=lambda j: (abs(values[j].imag) <= EPS, abs(values[j]))):
        z = values[i]
        sig = float(z.real)
        im = float(max(0., z.imag))
        qn = abs(z)
        shape = np.abs(scale*vec[:, i])
        shape /= shape.max()
        groups.append(dict(modo="sin_clasificar", sigma=sig, wd=im,
                           wn=float(qn), zeta=float(-sig/qn) if qn > EPS and im > EPS else None,
                           periodo_s=2*math.pi/im if im > EPS else None,
                           tau_s=1/abs(sig) if abs(sig)>EPS else None,
                           mitad_s=math.log(2)/(-sig) if sig < -EPS else None,
                           duplicacion_s=math.log(2)/sig if sig > EPS else None,
                           estado="estable" if sig < -EPS else ("divergente" if sig > EPS else "marginal"),
                           multiplicidad=2 if im > EPS else 1,
                           forma_relativa=shape.tolist()))
    pairs = [r for r in groups if r["wd"] > EPS]
    real = [r for r in groups if r["wd"] <= EPS]
    if axis == "long" and len(pairs) == 2 and pairs[1]["wn"] > 1.25*pairs[0]["wn"]:
        pairs[0]["modo"], pairs[1]["modo"] = "fugoide", "corto_periodo"
    if axis == "long" and len(pairs)==1 and len(real)==2 and pairs[0]["wn"]>4*max(r["wn"] for r in real):
        pairs[0]["modo"] = "corto_periodo"
        for r in real:
            r["modo"] = "rama_lenta_aperiodica"
    if axis == "lat" and len(pairs) == 1:
        pairs[0]["modo"] = "balanceo_holandes"
        if len(A) == 6 and len(real) == 4:
            # Selección simultánea: máxima presencia del estado interno del
            # filtro/actuador; luego validar separación de las raíces de célula.
            for j, label in ((5, "actuador_rudder"), (4, "filtro_washout")):
                pick = max(real, key=lambda r: (r["forma_relativa"][j],
                                               abs(r["sigma"]) if j==5 else 0))
                pick["modo"] = label
                real.remove(pick)
        if len(real) == 2 and abs(real[1]["sigma"]) > 1.25*abs(real[0]["sigma"]):
            real[0]["modo"], real[1]["modo"] = "espiral", "amortiguamiento_alabeo"
    return groups


def dynamics(c, d, gain=0., wash=4., actuator=.15):
    A, B, L, U, E, F, H = matrices(c, d)
    Lc, Uc = yaw_feedback(L, U, gain, wash, actuator)
    def describe(a, b, axis, states, inputs):
        modes = modal(a, axis, c["V"], c["c"], c["b"])
        return {"estados": states, "mandos_rad": inputs, "A": a.tolist(), "B": b.tolist(),
                "modos": modes, "estable_asintotico": all(r["estado"] == "estable" for r in modes)}
    out = {"longitudinal": describe(A, B, "long", LONG, ("elevador",)),
           "lateral": describe(L, U, "lat", LAT, ("aleron", "timón"))}
    out["longitudinal"]["descriptor"] = {"E": E.tolist(), "F": F.tolist(), "H": H.tolist()}
    if gain:
        out["lateral_con_yaw_damper"] = describe(
            Lc, Uc, "lat", LAT+("r_filtrada_rad_s", "dr_actuador_rad"), ("aleron", "timón"))
    return out


def expm(M):
    # Escalado y cuadrado con serie de Taylor: se aplica a matrices pequeñas.
    n = np.linalg.norm(M, np.inf)
    s = max(0, math.ceil(math.log2(n/.5))) if n else 0
    D = M/(2.**s)
    out = term = np.eye(len(M))
    for j in range(1, 32):
        term = term@D/j
        out = out+term
        if np.linalg.norm(term, np.inf) < 2e-16:
            break
    for _ in range(s):
        out = out@out
    return out


def response(block, duration, dt, initial=None, pulses=()):
    """Integración ZOH exacta por intervalos de muestra; no aplica saturación."""
    a, b = np.asarray(block["A"]), np.asarray(block["B"])
    n, m = b.shape
    duration = num(duration, "duracion_s", .001, 10000)
    dt = num(dt, "dt_s", .0001, duration)
    steps = math.ceil(duration/dt)
    if steps > 20000:
        raise ValueError("Demasiados pasos de respuesta (> 20000).")
    dt = duration/steps
    initial = [0.]*n if initial is None else initial
    if len(initial) != n or not all(type(x) in (int, float) and math.isfinite(x) for x in initial):
        raise ValueError("El vector inicial no coincide con la dimensión del bloque.")
    u_all = []
    for start, end, column, degrees in pulses:
        if not (0 <= start < end <= duration and 0 <= column < m and type(column) is int):
            raise ValueError("Pulso: intervalo o columna de mando inválidos.")
        u_all.append((start, end, column, math.radians(num(degrees, "pulso_deg"))))
    M = np.zeros((n+m, n+m))
    M[:n, :n], M[:n, n:] = a, b
    T = expm(M*dt)
    x = np.array(initial, dtype=float)
    for j in range(steps+1):
        t = j*dt
        yield [t, *x.tolist()]
        if j == steps:
            break
        edges = sorted({t, (j+1)*dt} | {x for p in u_all for x in p[:2] if t<x<(j+1)*dt})
        for l, r in zip(edges, edges[1:]):
            u = np.zeros(m)
            for start, end, column, rad in u_all:
                if start <= (l+r)/2 < end:
                    u[column] += rad
            step = T if len(edges)==2 else expm(M*(r-l))
            x = step[:n,:n]@x + step[:n,n:]@u
        if not np.all(np.isfinite(x)):
            raise ValueError("La respuesta desbordó; reduzca el horizonte o revise el modelo.")
