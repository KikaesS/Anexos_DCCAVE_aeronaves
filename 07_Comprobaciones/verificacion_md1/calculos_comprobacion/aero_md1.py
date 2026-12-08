"""Geometría, hipersustentación y resistencia del MD-1."""

import csv
from itertools import pairwise, product
from math import atan2, cos, degrees, log10, pi, radians, sqrt
import re

from comun_md1 import ROOT, atmosphere, interp, trapz


def sections(raw, name="Main Wing"):
    # Secciones y abscisas del modelo de línea sustentadora.
    surfaces = re.split(r"(?m)^SURFACE\s*\n", raw)
    surface = next(s for s in surfaces[1:] if s.splitlines()[0].strip() == name)
    blocks = re.split(r"(?m)^SECTION[ \t]*\n", surface)[1:]
    return [tuple(map(float, block.splitlines()[0].split()[:5])) for block in blocks]


def strip_integrals(stations, a, b):
    """Integración exacta de c, c² e y*c entre estaciones lineales."""
    result = [0., 0., 0.]
    for (x0,y0,_,c0,_),(x1,y1,_,c1,_) in pairwise(stations):
        lo, hi = max(y0,a), min(y1,b)
        if hi <= lo:
            continue
        d = hi - lo
        c = c0 + (c1-c0) * (lo-y0)/(y1-y0)
        e = c0 + (c1-c0) * (hi-y0)/(y1-y0)
        result[0] += d * (c+e) / 2
        result[1] += d * (c*c+c*e+e*e) / 3
        result[2] += d * (lo*(c+e)/2 + d*(c+2*e)/6)
    return result


def polygon_area(x, y):
    return abs(sum(a*d-b*c for (a,b),(c,d) in pairwise(list(zip(x,y))+[(x[0],y[0])]))) / 2


def swept_geometry_point(stations, y, fraction):
    ys = [s[1] for s in stations]
    xs = [s[0]+fraction*s[3] for s in stations]
    return interp(ys, xs, y)


def geometry(case, config):
    raw = case.data("avl/optimized_aircraft.avl").decode("utf-8")
    wing = sections(raw)
    half = wing[-1][1]
    area_half, sq_chord, first = strip_integrals(wing, wing[0][1], half)
    controls = []
    ctrl = config["control_surfaces"]
    series = [s for panel in case.plot("control_surfaces") for s in panel["series"]]
    for name in ("slat","flap","aileron","spoiler","elevator","rudder"):
        pieces = [s for s in series if s["name"].split(" ")[0].lower()==name]
        assert len(pieces) == (1 if name=="rudder" else 2)
        chord_fraction = ctrl[f"{name}_chord_fraction"]
        start, end = [ctrl[f"{name}_span_{key}_frac"] for key in ("start","end")]
        p = pieces[0]
        coord = p["y"] if name=="rudder" else p["x"]
        polygon = sum(polygon_area(s["x"],s["y"]) for s in pieces)
        projected_span = max(coord)-min(coord)
        row = dict(surface=name, chord_fraction=chord_fraction, start_fraction=start,
                   end_fraction=end, projected_span_per_side_m=projected_span, area_polygon_m2=polygon)
        if name in ("slat","flap","aileron","spoiler"):
            a,b = start*half,end*half
            active,_,arm = strip_integrals(wing,a,b)
            hinge = chord_fraction if name=="slat" else 1-chord_fraction
            dx = swept_geometry_point(wing,b,hinge)-swept_geometry_point(wing,a,hinge)
            row.update(wing_strip_area_m2=2*active, area_fraction=active/area_half,
                       area_integrated_m2=2*active*chord_fraction, effective_arm_m=arm/active,
                       hinge_sweep_deg=degrees(atan2(dx,b-a)))
        controls.append(row)
    return dict(wing=wing, area_from_sections_m2=2*area_half, span_from_sections_m=2*half,
                cma_from_sections_m=sq_chord/area_half, controls=controls)


def lift_limit(geo):
    lookup = {r["surface"]:r for r in geo["controls"]}
    flap, slat = lookup["flap"],lookup["slat"]
    wing = geo["wing"]
    slat_ratio = slat["area_fraction"]
    slat_ratio_exposed = strip_integrals(wing,.10*wing[-1][1],.95*wing[-1][1])[0] / (geo["area_from_sections_m2"]/2)
    from math import atan2
    half = wing[-1][1]
    sweep25 = atan2(swept_geometry_point(wing,.906433*half,.25)
                   -swept_geometry_point(wing,.10*half,.25),.806433*half)
    cases = []
    for cl_section, slat_delta, flap_factor, extension, takeoff_ratio in product(
            (1.65,1.80,1.90),(.25,.30,.45),(1.5,1.6,1.9),(1.05,1.15,1.25),(.6,.7,.8)):
        clean = .9*cl_section*cos(sweep25)
        lead = .9*slat_delta*slat_ratio_exposed*cos(radians(slat["hinge_sweep_deg"]))
        trail = .9*flap_factor*extension*flap["area_fraction"]*cos(radians(flap["hinge_sweep_deg"]))
        cases.append(dict(cl_section=cl_section, slat_increment_2d=slat_delta,
                          flap_scale_2d=flap_factor, extended_chord_ratio=extension,
                          takeoff_fraction=takeoff_ratio, clean=clean, slat_increment=lead,
                          flap_increment_landing=trail, takeoff=clean+lead+takeoff_ratio*trail,
                          landing=clean+lead+trail))
    nominal = next(row for row in cases if tuple(row[k] for k in
                   ("cl_section","slat_increment_2d","flap_scale_2d","extended_chord_ratio","takeoff_fraction"))
                   == (1.80,.30,1.6,1.15,.7))
    ranges = {k:[min(v[k] for v in cases),nominal[k],max(v[k] for v in cases)]
              for k in ("clean","takeoff","landing")}
    return dict(ranges=ranges, nominal=nominal, cases=cases,
                slat_fraction_export=slat_ratio, slat_projected_exposed_fraction=slat_ratio_exposed)


def wetted_components():
    with (ROOT/"areas_mojadas.csv").open(encoding="utf-8-sig",newline="") as file:
        table = {row[0]: row[1:] for row in csv.reader(file) if row}
    names = table["Comp_Name"]
    areas = list(map(float, table["Wet_Area"]))
    assert len(names) == len(areas) == 9 and abs(sum(areas)-float(table["Total_Wet_Area"][0])) < 1e-5
    return list(zip(names, areas))


def parasite(components, reference_area, altitude, mach):
    rho,a,t = atmosphere(altitude)
    viscosity = 1.458e-6 * t**1.5/(t+110.4)
    rows = []
    for name, wet in components:
        if name == "Fuselage":
            length, ff, q = 74.22, 1+60/(74.22/6.5)**3+(74.22/6.5)/400, 1.
        elif name.startswith("Nacelle"):
            length, ff, q = 7.478, 1+.35/(7.478/3.4662), 1.25
        else:
            length, tc, sweep, q = {
                "Main Wing": (9.81465,.121,39.1,1.02),
                "Horizontal Stabilizer": (6.81,.12,35.,1.04),
                "Vertical Stabilizer": (8.99,.12,44.,1.07),
                "Dorsal Fin (outside the lattice)": (5.,.12,48.,1.10),
            }[name]
            ff = (1+.6/.30*tc+100*tc**4)*(1.34*mach**.18*cos(radians(sweep))**.28)
        reynolds = rho*mach*a*length/viscosity
        cf = .455/(log10(reynolds)**2.58*(1+.144*mach**2)**.65)
        rows.append(dict(component=name, wetted_area_m2=wet, length_m=length, reynolds=reynolds,
                         cf=cf, form_factor=ff, interference=q, cd=cf*ff*q*wet/reference_area))
    return rows


class Polar:
    def __init__(self, case, geo, reference_area):
        self.area = reference_area
        self.wing = geo["wing"]
        self.components = wetted_components()
        data = case.plot("vspaero_polar")[1]["series"]
        native = next(s for s in data if s["name"]=="Induced drag")
        self.induced = sorted(zip(native["x"],native["y"]))
        self.cl_native,self.cd_native = zip(*self.induced)
        tail = self.induced[-4:]
        xs = [cl**2 for cl,_ in tail]
        ys = [cd for _,cd in tail]
        xm,ym = sum(xs)/len(xs),sum(ys)/len(ys)
        self.k_extension = sum((x-xm)*(y-ym) for x,y in zip(xs,ys))/sum((x-xm)**2 for x in xs)
        assert self.k_extension>0
        self.strips=[]
        for start,end in pairwise(self.wing):
            x0,y0,_,c0,_=start
            x1,y1,_,c1,_=end
            chord=.5*(c0+c1)
            dy=y1-y0
            if dy <= 0:
                continue
            y=.5*(y0+y1)
            sweep_cos=dy/sqrt(dy**2+(x1-x0+.5*(c1-c0))**2)
            self.strips.append((chord,y,sweep_cos,2*chord*dy/reference_area))
        self.cache={}

    def components_at(self, mach, cl, altitude):
        # El calentamiento de misión se ignora y se interpolan solo CL nativos.
        key=(mach,altitude)
        cd_body = self.cache.get(key)
        if cd_body is None:
            cd_body = sum(row["cd"] for row in parasite(self.components,self.area,altitude,mach))
            self.cache[key] = cd_body
        extrapolated = cl>self.cl_native[-1]
        if extrapolated:
            if cl>.85:
                raise ValueError(f"CL {cl} fuera del intervalo de extensión adoptado.")
            induced = self.cd_native[-1]+self.k_extension*(cl**2-self.cl_native[-1]**2)
        else:
            induced = interp(self.cl_native,self.cd_native,cl)
        half_span=self.wing[-1][1]
        # Reparto elíptico para c_l de cada tira y aproximación Korn–Lock.
        def wave(tc, ka):
            total=0.
            for c,y,sweep,weight in self.strips:
                cl_local=2*self.area*cl/(pi*half_span*c)*sqrt(1-(y/half_span)**2)
                mdd=ka/sweep-tc/sweep**2-abs(cl_local)/(10*sweep**3)
                mcrit=mdd-(.1/80)**(1/3)
                total+=20*max(mach-mcrit,0.)**4*weight
            return total
        extras=.0015  # Pilones ausentes de la exportación, juntas y margen de forma.
        nominal_wave = wave(.121,.95)
        native = cd_body+extras+induced+nominal_wave
        return dict(cd_parasite_components=cd_body, cd_allowance=extras, cd_induced=induced,
                    cd_wave=nominal_wave, cd_wave_low=wave(.115,.96),cd_wave_high=wave(.130,.93),
                    cd=native, ld=cl/native, induced_extrapolated=extrapolated)

    def cd(self, mach, cl, altitude, scenario):
        p = self.components_at(mach,cl,altitude)
        return (p["cd_parasite_components"]*scenario["parasite_scale"]+scenario["cd_allowance"]
                +p["cd_induced"]*scenario["induced_scale"]+p[scenario["wave_key"]])
