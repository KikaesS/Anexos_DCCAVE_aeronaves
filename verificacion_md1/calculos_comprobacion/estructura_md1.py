"""Auditoría de cargas y flecha con los BDF y F06 del caso final."""

from math import dist, pi, sqrt

from comun_md1 import trapz


def mesh_rows(text):
    cards=[]
    current=None
    for line in text.splitlines():
        tag=line[:8].strip()
        if not tag or line.startswith("$"):
            continue
        if tag.endswith("*") and tag!="*":
            current=[tag[:-1]]
            cards.append(current)
        elif tag!="*":
            current=None
        if current is not None:
            line=line.ljust(72)
            current.extend(line[i:i+16].strip() for i in range(8,72,16))
    return cards


def triangle(a,b,c):
    u=[y-x for x,y in zip(a,b)]
    v=[y-x for x,y in zip(a,c)]
    cross=[u[i]*v[j]-u[j]*v[i] for i,j in ((1,2),(2,0),(0,1))]
    return sqrt(sum(q*q for q in cross))/2


def independent_mesh(text):
    cards=mesh_rows(text)
    nodes={int(f[1]):tuple(float(f[i]) for i in (3,4,5)) for f in cards if f[0]=="GRID"}
    density={int(f[1]):float(f[5]) for f in cards if f[0]=="MAT1"}
    shell_mu={int(f[1]):density[int(f[2])]*float(f[3]) for f in cards if f[0]=="PSHELL"}
    def unit_mass(f):
        assert f[4]=="BAR"
        dim=[float(x) for x in f[5:] if x]
        assert len(dim)==2, f
        return density[int(f[2])]*dim[0]*dim[1]
    bars={int(f[1]):unit_mass(f) for f in cards if f[0]=="PBARL"}
    inventory=dict(shell=[],bar=[],point=[])
    for f in cards:
        if f[0] in ("CTRIA3","CQUAD4"):
            shape=[nodes[int(x)] for x in f[3:6 if f[0]=="CTRIA3" else 7]]
            a,b,c=shape[:3]
            tris=[(a,b,c)]
            if len(shape)==4:
                tris.append((a,c,shape[3]))
            for vertices in tris:
                mass=triangle(*vertices)*shell_mu[int(f[2])]
                inventory["shell"].append((mass,sum(v[1] for v in vertices)/3))
        elif f[0]=="CBAR":
            a,b=[nodes[int(x)] for x in f[3:5]]
            inventory["bar"].append((dist(a,b)*bars[int(f[2])],(a[1]+b[1])/2))
        elif f[0]=="CONM2":
            assert int(f[3])==0 and abs(float(f[6] or 0))<1e-12
            inventory["point"].append((float(f[4]),nodes[int(f[2])][1]))
    by_type={key:dict(mass_kg=sum(v for v,_ in items),moment_kg_m=sum(v*y for v,y in items))
             for key,items in inventory.items()}
    return nodes,by_type


def f06_totals(text, token):
    start=text.index(token)
    after=text[start:].splitlines()[:36]
    totals=[]
    for line in after:
        if line.strip().startswith("TOTALS"):
            totals.append(list(map(float,line.split()[1:7])))
    assert len(totals)>=3,(token,totals)
    return totals[:3]


def beam_deflection(series, moment, reference):
    ys=moment["x"]
    ei=series["y"][:len(ys)]
    assert ys==series["x"][:len(ys)] and min(ei)>0 and ys==reference["x"]
    w=[(ys[-1]-y)*m/(k*1000) for y,m,k in zip(ys,moment["y"],ei)]
    return trapz(ys,w)


def structural(case, halfspan):
    nodes,masses=independent_mesh(case.data("structures/wing_mesh.bdf").decode())
    mass=sum(v["mass_kg"] for v in masses.values())
    first=sum(v["moment_kg_m"] for v in masses.values())
    load=case.data("structures/sol101/wing_sol101.bdf").decode().splitlines()
    static=case.data("structures/sol101/wing_sol101.f06").decode(errors="replace")
    f06app=f06_totals(static,"OLOAD    RESULTANT")
    f06spc=f06_totals(static,"SPCFORCE RESULTANT")
    tables=[]
    for i,(app,react) in enumerate(zip(f06app,f06spc),1):
        gravity=next(s for s in load if s.startswith(f"GRAV,{100+i},")).split(",")
        assert float(gravity[4])==float(gravity[5])==0.
        applied_gravity=-float(gravity[3])*float(gravity[6])
        forces=[]
        for line in load:
            if not line.startswith(f"FORCE,{200+i},"):
                continue
            _,_,grid,coord,value,dx,dy,dz=line.split(",")
            assert int(coord)==0 and abs(float(dx))+abs(float(dy))<1e-9
            forces.append((float(value)*float(dz),nodes[int(grid)][1]))
        total=sum(f for f,_ in forces)
        moment=sum(f*y for f,y in forces)
        net_f=total-applied_gravity*mass
        net_m=moment-applied_gravity*first
        assert abs(app[2]+react[2]) < 10 and abs(app[3]+react[3]) < 100
        assert abs(net_f-app[2]) < 10 and abs(net_m-app[3]) < 100
        tables.append(dict(subcase=i, n=applied_gravity/9.80665, aero_vertical_n=total,
                           aero_moment_nm=moment,inertial_force_n=applied_gravity*mass,
                           inertial_moment_nm=applied_gravity*first,net_vertical_n=net_f,
                           net_moment_nm=net_m,applied_f06_vertical_n=app[2],applied_f06_moment_nm=app[3],
                           reaction_f06_vertical_n=react[2],reaction_f06_moment_nm=react[3],
                           f06_residual_vertical_n=app[2]+react[2],f06_residual_moment_nm=app[3]+react[3],
                           difference_vertical_pct=100*(net_f/app[2]-1),difference_moment_pct=100*(net_m/app[3]-1)))
    displacements={}
    active=False
    for line in static.splitlines():
        if "SUBCASE 2" in line:
            if displacements:
                break
        if "D I S P L A C E M E N T   V E C T O R" in line:
            active=True
        if active:
            parts=line.split()
            if (len(parts)==8 and parts[0].isdigit() and parts[1]=="G"
                    and int(parts[0]) in nodes):
                displacements[int(parts[0])]=float(parts[4])
    ytip=max(pos[1] for pos in nodes.values())
    tip_values=[dz for gid,dz in displacements.items() if nodes[gid][1]>ytip-.23]
    assert tip_values and "END OF JOB" in static
    s=case.plot("structures_loads")
    reference=next(r for r in s[2]["series"] if r["name"]=="pull-up analytical")
    moment=s[1]["series"][0]
    deflection=beam_deflection(s[0]["series"][0],moment,reference)
    assert 0 < deflection < halfspan
    modal=case.data("structures/sol103/wing_sol103.f06").decode(errors="replace")
    eigen=modal.split("R E A L   E I G E N V A L U E S",1)[1]
    frequencies=[]
    for line in eigen.split("AFTER AUGMENTATION",1)[0].splitlines()[:30]:
        p=line.split()
        if len(p)==7 and p[0].isdigit() and p[1].isdigit():
            if int(p[0])!=len(frequencies)+1:
                break
            value=float(p[4])
            assert abs(sqrt(float(p[2]))/(2*pi)-value)<3e-5
            frequencies.append(value)
    assert len(frequencies)>=2 and "END OF JOB" in modal
    return dict(deck_mass_by_type=masses,deck_total_mass_kg=mass,deck_first_moment_kg_m=first,
                sol101=tables,beam_deflection_m=deflection,alas_beam_deflection_m=reference["y"][-1],
                alas_root_moment_nm=moment["y"][0]*1e6,sol101_tip_min_m=min(tip_values),
                sol101_tip_max_m=max(tip_values),sol101_tip_nodes=len(tip_values),sol101_y_tip_m=ytip,
                relative_beam_deflection=deflection/halfspan,sol103_frequencies_hz=frequencies)
