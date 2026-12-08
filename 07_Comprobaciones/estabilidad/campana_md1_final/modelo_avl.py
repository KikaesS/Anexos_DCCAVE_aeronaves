"""Utilidades AVL reutilizadas; ningún dato del avión anterior se carga."""
from bisect import bisect_left
import math, os, re, subprocess
from pathlib import Path
import numpy as np
AVL=Path(os.environ.get("ESTABILIDAD_AVL",r"C:\Users\<usuario>\Desktop\alas\externos\AVL\avl352.exe"))
NUMBER=r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eEdD][+-]?\d+)?"

def number_strings(values):
    return " ".join(f"{v:.10f}" for v in values)

def body_to_stability(t, alpha_deg):
    a = math.radians(alpha_deg)
    # Geometría (+popa,+derecha,+arriba) → estabilidad (+adelante,+derecha,+abajo).
    rot = np.array([[-math.cos(a),0,-math.sin(a)],[0,1,0],
                   [math.sin(a),0,-math.cos(a)]])
    return rot@t@rot.T

def build_geometry(raw, cfg, mach, cg, chord_panels, spacing, flap=False, h_incidence=None, *, leading_edge=False):
    surfaces = re.split(r"(?m)^SURFACE[ \t]*\n",raw.strip())
    header = surfaces[0].splitlines()
    if len(header) < 6:
        raise ValueError("Cabecera AVL incompleta.")
    header[1] = str(mach)
    header[4] = number_strings(cg)
    out = ["\n".join(header), "\n"]
    control = cfg["control_surfaces"]
    setup = {"Main Wing": (1, [("aileron",-1)]+([("flap",1)] if flap else [])+([("slat",1)] if leading_edge else [])),
             "Horizontal Stabilizer": (1,[("elevator",1)]),
             "Vertical Stabilizer": (2,[("rudder",1)])}
    order = []
    for surface in surfaces[1:]:
        head, *items = re.split(r"(?m)^SECTION[ \t]*\n",surface)
        lines = head.splitlines()
        name = lines[0].strip()
        loc, devices = setup[name]
        lines[1] = f"{chord_panels} 1.0"  # Nspan se indica en cada tramo
        out.extend(["SURFACE\n", "\n".join(lines), "\n"])
        sections = []
        for item in items:
            records = item.strip().splitlines()
            p = np.array([float(v) for v in records[0].split()[:5]])
            if name == "Horizontal Stabilizer" and h_incidence is not None:
                p[4] = h_incidence
            if not records[1].startswith("AIRFOIL"):
                raise ValueError("Se esperaba una sección con AIRFOIL en línea.")
            profile = np.array([[float(v) for v in row.split()] for row in records[2:] if row.strip()])
            sections.append((p, profile))
        stations = [p[loc] for p,_ in sections]
        start, end = stations[0],stations[-1]
        controls = {}
        for device, dup in devices:
            z = [start+(end-start)*control[f"{device}_span_{key}_frac"] for key in ("start","end")]
            fraction = control[f"{device}_chord_fraction"]
            hinge = -fraction if device == "slat" else 1-fraction
            controls[device] = (*z, hinge, dup)
        new_stations = sorted(set(stations)|{q for start,end,*_ in controls.values() for q in (start,end)})
        for i,q in enumerate(new_stations):
            j = bisect_left(stations,q)
            if j < len(stations) and stations[j] == q:
                p, profile = sections[j]
            else:
                l,r = sections[j-1],sections[j]
                w = (q-stations[j-1])/(stations[j]-stations[j-1])
                if l[1].shape != r[1].shape:
                    raise ValueError("Perfiles no compatibles para interpolar la bisagra.")
                p,profile = l[0]+w*(r[0]-l[0]), l[1]+w*(r[1]-l[1])
            length = new_stations[i+1]-q if i+1<len(new_stations) else 0.
            n = max(1,math.ceil(length/spacing))
            out.extend(["SECTION\n",number_strings(p)+f" {n} 0.0\n","AIRFOIL 0.0 1.0\n"])
            out.extend(number_strings(row)+"\n" for row in profile)
            for device,(lo,hi,hinge,dup) in controls.items():
                if lo-1e-8 <= q <= hi+1e-8:
                    out.append(f"CONTROL\n{device} 1.0 {hinge:.7f} 0 0 0 {dup}\n")
                    if device not in order:
                        order.append(device)
    return "".join(out), {name:f"D{i}" for i,name in enumerate(order,1)}

def values(raw):
    pat = rf"(?<![\w.])([a-zA-Z][a-zA-Z0-9_/'-]*)\s*=\s*({NUMBER})"
    result = {}
    for key,value in re.findall(pat,raw):
        # El indicador de espiral impreso al final repite Cnb junto al signo igual.
        result.setdefault(key,float(value.replace("D","E").replace("d","e")))
    return result

def run_avl(folder, geometry, commands):
    folder.mkdir(exist_ok=True,parents=True)
    file = folder/"plane.avl"
    command_text = "\n".join(commands)+"\n"
    if (folder/"estabilidad.st").exists():
        if file.read_text(encoding="ascii") != geometry or (folder/"sesion.txt").read_text(encoding="ascii") != command_text:
            raise ValueError(f"Ya existen resultados con un caso diferente en {folder}.")
        return tuple(values((folder/name).read_text(encoding="ascii",errors="replace"))
                     for name in ("estabilidad.st","fuerzas.ft"))
    file.write_text(geometry,encoding="ascii")
    (folder/"sesion.txt").write_text(command_text,encoding="ascii")
    env = {**os.environ,"TMP":str(folder),"TEMP":str(folder),"APPDATA":str(folder),
           "LOCALAPPDATA":str(folder),"USERPROFILE":str(folder)}
    p = subprocess.run([str(AVL),file.name],input=command_text,text=True,cwd=folder,
                       capture_output=True,timeout=180,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    (folder/"consola.txt").write_text(p.stdout+"\n"+p.stderr,encoding="utf-8")
    if p.returncode or not (folder/"estabilidad.st").is_file():
        raise RuntimeError(f"AVL no exportó las derivadas. {folder/'consola.txt'}")
    st = (folder/"estabilidad.st").read_text(encoding="ascii",errors="replace")
    ft = (folder/"fuerzas.ft").read_text(encoding="ascii",errors="replace")
    return values(st),values(ft)

def standard_commands(controls, cl, fixed=None, flap_angle=0.):
    de=controls["elevator"]
    cmd=["OPER",f"A C {cl:.12f}",f"{de} PM 0"]
    if fixed is not None:
        alpha, elevator = fixed
        cmd=["OPER",f"A A {alpha:.8f}",f"{de} {de} {elevator:.8f}"]
    if "flap" in controls:
        sym=controls["flap"]
        cmd.append(f"{sym} {sym} {flap_angle:.8f}")
    return cmd+["X","ST","estabilidad.st","FT","fuerzas.ft","SB","cuerpo.sb","","QUIT"]
