"""Salidas reproducibles: CSV interoperable, JSON y figuras SVG sin dependencias extra."""
from __future__ import annotations

import csv
import html
import json
import math
from pathlib import Path

from flight import response
from study import case_list, evaluate_case

COLORS=("#087f85","#d87034","#414b8f","#a03668","#46793e","#275f99",
        "#805438","#6e6100","#7b59a3","#204e48")
def esc(x): return html.escape(str(x),quote=True)


def fmt(x):
    if x is None:
        return "—"
    if isinstance(x,bool):
        return "Sí" if x else "No"
    if isinstance(x,(int,float)):
        return f"{x:.5g}"
    return str(x)


def json_file(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")


def csv_file(path, rows, headers=None):
    rows=list(rows)
    if headers is None:
        headers=list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=headers)
        w.writeheader()
        w.writerows(rows)


def svg_chart(title, xlabel, ylabel, series, points=False):
    all_xy=[(x,y) for _,data,_,_ in series for x,y in data if y is not None]
    if not all_xy:
        return ""
    xs,ys=zip(*all_xy)
    mn,mx=min(xs),max(xs)
    low,high=min(ys),max(ys)
    dx=max(.00001,mx-mn); dy=max(.00001,high-low)
    mn-=.07*dx ; mx+=.07*dx ; low-=.09*dy ; high+=.09*dy
    W=940; left=104; right=W-40; top=63; bottom=379
    height=440+21*((len(series)+2)//3)
    def X(x): return left+(x-mn)/(mx-mn)*(right-left)
    def Y(y): return bottom-(y-low)/(high-low)*(bottom-top)
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" aria-label="{esc(title)}">',
       f'<rect width="{W}" height="{height}" rx="13" fill="#fff"/>',
       '<g font-family="Arial, sans-serif" fill="#183147">',
       f'<text x="{left}" y="30" font-size="23" font-weight="700">{esc(title)}</text>']
    for i in range(6):
        x=mn+i*(mx-mn)/5
        y=low+i*(high-low)/5
        s.extend([f'<path d="M{X(x):.2f},{top} V{bottom} M{left},{Y(y):.2f} H{right}" stroke="#dce6eb" fill="none"/>',
                  f'<text x="{X(x):.2f}" y="{bottom+18}" text-anchor="middle" font-size="12">{x:.4g}</text>',
                  f'<text x="{left-12}" y="{Y(y)+4:.2f}" text-anchor="end" font-size="12">{y:.4g}</text>'])
    if mn<0<mx:
        s.append(f'<path d="M{X(0):.2f},{top} V{bottom}" stroke="#8ca1af" stroke-dasharray="4 5"/>')
    if low<0<high:
        s.append(f'<path d="M{left},{Y(0):.2f} H{right}" stroke="#8ca1af" stroke-dasharray="4 5"/>')
    s.extend([f'<path d="M{left},{top} V{bottom} H{right}" stroke="#183147" fill="none"/>',
              f'<text x="{(left+right)/2}" y="{bottom+43}" text-anchor="middle" font-size="15">{esc(xlabel)}</text>',
              f'<text x="25" y="{(top+bottom)/2}" transform="rotate(-90 25 {(top+bottom)/2})" text-anchor="middle" font-size="15">{esc(ylabel)}</text>'])
    for j,(name,data,color,dash) in enumerate(series):
        if points:
            for x,y in data:
                if y is not None:
                    s.append(f'<circle cx="{X(x):.3f}" cy="{Y(y):.3f}" r="4.4" fill="{color}" stroke="white" stroke-width=".9"><title>{esc(name)}: {x:.5g}, {y:.5g}</title></circle>')
        else:
            path=[]; new=True
            for x,y in data:
                if y is None:
                    new=True
                else:
                    path.append(f'{"M" if new else "L"}{X(x):.2f},{Y(y):.2f}')
                    new=False
            s.append(f'<path d="{" ".join(path)}" stroke="{color}" fill="none" stroke-width="2.4" stroke-dasharray="{dash}"/>')
        x,y=left+(j%3)*268,440+(j//3)*21
        short=name if len(name)<=37 else name[:34]+"…"
        s.append(f'<path d="M{x},{y-4} h19" stroke="{color}" stroke-width="3" stroke-dasharray="{dash}"/>'
                 f'<text x="{x+25}" y="{y}" font-size="12"><title>{esc(name)}</title>{esc(short)}</text>')
    return "\n".join(s+["</g></svg>"])


def table(headers, rows):
    return "<table><thead><tr>"+"".join(f"<th>{esc(k)}</th>" for k in headers)+"</tr></thead><tbody>"+\
           "".join("<tr>"+"".join(f"<td>{esc(fmt(v))}</td>" for v in row)+"</tr>" for row in rows)+"</tbody></table>"


def show_modes(case):
    for name,block in case["dinamica"].items():
        for mode in block["modos"]:
            yield {"caso":case["id"],"bloque":name,**{k:v for k,v in mode.items() if k!="forma_relativa"}}


def summarize_case(c):
    o=c["OEI"] or {}
    t=c["trim"][0] if c["trim"] else {}
    return {"caso":c["id"],"criterios_ok":c["cumple_criterios"],
            "estabilidad_long_ok":c["dinamica"]["longitudinal"]["estable_asintotico"],
            "estabilidad_lat_ok":c["dinamica"]["lateral"]["estable_asintotico"],
            "estabilidad_lat_SAS_ok":c["dinamica"].get("lateral_con_yaw_damper",{}).get("estable_asintotico"),
            "masa_kg":c["vuelo"]["m"],"CG_MAC":c["vuelo"]["cg"],"Mach":c["vuelo"]["Mach"],
            "V_m_s":c["vuelo"]["V"],"SM_MAC":c["estatica"]["margen_MAC"],
            "NP_MAC":c["estatica"]["punto_neutro_MAC"],"Cn_beta":c["estatica"]["Cn_beta"],
            "Cl_beta":c["estatica"]["Cl_beta"],"de_trim_deg":t.get("de_deg"),
            "rudder_OEI_deg":o.get("dr_deg"),"bank_OEI_deg":o.get("bank_deg")}


def publish(out: Path, project, result, scissors):
    json_file(out/"entrada_resuelta.json",project)
    json_file(out/"resultados.json",result)
    cr=result["casos"]
    summary=list(map(summarize_case,cr))
    csv_file(out/"resumen.csv",summary)
    modes=[r for c in cr for r in show_modes(c)]
    csv_file(out/"modos.csv",modes)
    csv_file(out/"criterios.csv",({"caso":c["id"],**r} for c in cr for r in c["criterios"]))
    csv_file(out/"derivadas.csv",({"caso":c["id"],**c["derivadas"]} for c in cr))
    trim=[{"caso":c["id"],**{k:v for k,v in t.items() if k!="reservas"}} for c in cr for t in c["trim"]]
    if trim:
        csv_file(out/"trim.csv",trim)
    oei=[{"caso":c["id"],**{k:v for k,v in c["OEI"].items() if k not in ("reservas","residuo_CY_Cl_Cn")}}
         for c in cr if c["OEI"]]
    if oei:
        csv_file(out/"equilibrio_OEI.csv",oei)
    slips=[{"caso":c["id"],**{k:v for k,v in s.items() if k!="reservas"}}
           for c in cr for s in c["resbalamiento"]]
    if slips:
        csv_file(out/"resbalamiento.csv",slips)
    plots=[]
    def graph(slug,title,x,y,series,points=False):
        sv=svg_chart(title,x,y,series,points)
        if sv:
            (out/(slug+".svg")).write_text(sv,encoding="utf-8")
            plots.append((slug,title))
    for block in ("longitudinal","lateral","lateral_con_yaw_damper"):
        ss=[]
        for i,c in enumerate(cr):
            a=c["dinamica"].get(block)
            if not a:
                continue
            xy=[]
            for r in a["modos"]:
                for factor in ([-1,1] if r["multiplicidad"]==2 else [1]):
                    xy.append((r["sigma"],r["wd"]*factor))
            ss.append((c["id"],xy,COLORS[i%len(COLORS)],""))
        graph("polos_"+block,"Polos · "+block.replace("_"," "),"Re λ [1/s]","Im λ [rad/s]",ss,True)
    if scissors:
        csv_file(out/"tijera.csv",scissors)
        # Envolvente máxima de mínimos: las fases se desglosan en el CSV.
        groups={}
        for r in scissors:
            groups.setdefault(r["cg_MAC"],[]).append(r)
        def envelope(key):
            def max_if_available(vs):
                return max(vs) if all(v is not None for v in vs) else None
            return [(100*x,max_if_available([r[key] for r in rows])) for x,rows in sorted(groups.items())]
        xx=list(groups)
        graph("tijera","Tijera · envolvente de casos analizados","CG [% MAC]","Área HTP [m²]",
              [("Mínimo por estabilidad",envelope("Sh_estabilidad_m2"),COLORS[0],""),
               ("Mínimo por control",envelope("Sh_control_m2"),COLORS[1],""),
               ("Área analizada",[(100*x,project["geometry"]["Sh_m2"]) for x in sorted(xx)],COLORS[2],"6 5")])
    if "dimensionado" in result:
        opt=result["dimensionado"]
        csv_file(out/"busqueda.csv",({k:v for k,v in h.items() if k!="geometria"} for h in opt["historial"]))
        h=[(r["evaluacion"],r["coste"]) for r in opt["historial"] if r["factible"]]
        graph("busqueda","Incumbentes factibles","Evaluaciones","Coste adimensional",[("Coste",h,COLORS[0],"")])
    indexed={c["id"]:c for c in cr}
    for i,r in enumerate(project.get("responses",[]),1):
        try:
            block=indexed[r["case"]]["dinamica"][r["axis"]]
            rows=list(response(block,r["duration_s"],r["dt_s"],r.get("initial"),r.get("pulses",[])))
        except (KeyError,TypeError,ValueError) as e:
            raise ValueError(f"Respuesta {i}: {e}") from e
        hdr=("t_s",*block["estados"])
        csv_file(out/f"respuesta_{i:02d}.csv",(dict(zip(hdr,row)) for row in rows),hdr)
        names={"du/V":"ΔV/V [%]","dalpha_rad":"Δα [°]","q_rad_s":"q [°/s]","dtheta_rad":"Δθ [°]",
               "beta_rad":"β [°]","p_rad_s":"p [°/s]","r_rad_s":"r [°/s]","phi_rad":"φ [°]",
               "r_filtrada_rad_s":"r filtrada [°/s]","dr_actuador_rad":"δr SAS [°]"}
        graph(f"respuesta_{i:02d}",f"Respuesta {i} · {r['axis'].replace('_',' ')}","Tiempo [s]",
              "Unidades según leyenda",[(names.get(k,k),[(row[0],row[j+1]*(100 if k=="du/V" else 180/math.pi))
                                                        for row in rows],COLORS[j],"")
                                        for j,k in enumerate(block["estados"])])
    html_report(out,result,summary,modes,plots)


def html_report(out,result,summary,modes,plots):
    ok=result["cumple_criterios"]
    pp=["<!doctype html><html lang='es'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>Estabilidad de la aeronave</title><style>"
        "body{margin:0;background:#edf3f5;color:#142e42;font:16px/1.55 system-ui,sans-serif}"
        "main{max-width:1150px;margin:0 auto;padding:2.2rem 1.2rem 4rem}header,section{background:white;border-radius:16px;padding:1.35rem 1.8rem;margin-bottom:1rem}"
        "h1{font-size:clamp(1.8rem,4vw,2.6rem);line-height:1.1;margin:.5rem 0}h2{margin:.25em 0}.badge{background:#d8eeed;color:#0c5659;border-radius:100px;padding:.3rem .8rem;font-weight:700}"
        ".bad{background:#ffebe1;color:#902c20}table{border-collapse:collapse;font-size:.86rem;text-align:left;width:100%}th,td{padding:.44em .55em;border-bottom:1px solid #dce6ec;vertical-align:top}"
        "th{background:#f3f7f8}img{display:block;width:100%;max-width:960px;height:auto}a{color:#006e74}"
        "details{border-top:1px solid #dce6eb;padding:.65rem 0}summary{cursor:pointer;font-weight:650}.scroll{overflow:auto}.meta{color:#3b6273;font-size:.9rem;letter-spacing:.05em}"
        "code{overflow-wrap:anywhere}</style><main>",
        f"<header><div class='meta'>MECÁNICA DE VUELO · {esc(result['modelo'].upper())}</div><h1>{esc(result['nombre'])}</h1>",
        f"<p><span class='badge {'bad' if not ok else ''}'>{'Criterios satisfechos' if ok else 'Hay criterios incumplidos'}</span> · {len(summary)} casos</p>",
        "<p>Modelo lineal de vuelo. Las reservas son criterios de proyecto y no acreditan certificación.</p>",
        "<p><a href='resultados.json'>Matrices y resultados JSON</a> · <a href='criterios.csv'>Criterios CSV</a> · "
        "<a href='modos.csv'>Modos CSV</a> · <a href='entrada_resuelta.json'>Entrada reproducible</a></p></header>",
        "<section><h2>Resumen por condición</h2><div class='scroll'>",
        table(list(summary[0]),[list(r.values()) for r in summary]),"</div></section>"]
    if result.get("geometria"):
        pp.append("<section><h2>Geometría evaluada</h2>")
        if result.get("dimensionado"):
            o=result["dimensionado"]
            pp.append(f"<p>{esc(o['estado'].replace('_',' '))} · {o['evaluaciones']} evaluaciones · coste {o['coste']:.5f}.</p>")
        pp.extend([table(["Parámetro","Valor"],list(result["geometria"].items())),"</section>"])
    pp.append("<section><h2>Detalle de casos</h2>")
    for c in result["casos"]:
        pp.append(f"<details><summary>{esc(c['id'])} · {'cumple' if c['cumple_criterios'] else 'revisar'}</summary>")
        if c["fuente"]:
            pp.append(f"<p>{esc(c['fuente'])}</p>")
        if c["avisos"]:
            pp.append("<ul>"+"".join(f"<li>{esc(w)}</li>" for w in c["avisos"])+"</ul>")
        pp.append(table(["Bloque","Modo","σ [1/s]","ωd [rad/s]","ζ","T [s]","Estado"],
                        [[r[k] for k in ("bloque","modo","sigma","wd","zeta","periodo_s","estado")]
                         for r in modes if r["caso"]==c["id"]]))
        if c.get("OEI") and c["OEI"]["soluble"]:
            pp.append("<h3>Equilibrio lateral OEI</h3>"+table(["φ [°]","β [°]","δa [°]","δr [°]"],
                            [[c["OEI"][k] for k in ("bank_deg","beta_deg","da_deg","dr_deg")]]))
        pp.append("<h3>Criterios y reservas</h3>"+table(["Criterio","Valor","Límite","Sentido","Reserva","Cumple"],
                    [[r[k] for k in ("criterio","valor","limite","sentido","reserva","cumple")] for r in c["criterios"]]))
        pp.append("</details>")
    pp.append("</section>")
    for stem,title in plots:
        pp.append(f"<section><img loading='lazy' src='{stem}.svg' alt='{esc(title)}'></section>")
    pp.append("</main></html>")
    (out/"informe.html").write_text("\n".join(pp)+"\n",encoding="utf-8")
