"""Informe UTF-8, tablas CSV, trazabilidad JSON y visor HTML autocontenido."""
import base64
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path
import shutil


LIMITACIONES = [
    "El modelo es conceptual. No demuestra certificación, seguridad operacional ni viabilidad estructural.",
    "El OEW procede de un ajuste OLS log-log de análogos públicos de FAST, con media geométrica por subfamilia. No es GPR ni una tabla exacta de Raymer.",
    "Las variantes y familias históricas están relacionadas. R² y RMSE describen el ajuste en muestra y no prueban capacidad predictiva.",
    "La base histórica no ha sido auditada dato a dato contra cada fabricante. El benchmark 747-8 pertenece también al entrenamiento y no es validación independiente.",
    "CD=CD0+k*CL² omite resistencia de onda, interferencias y cambios de Reynolds. La flecha es geométrica y no modifica la polar.",
    "El mapa de motor es sintético, editable y relativo al empuje neto instalado SL; no representa un motor comercial concreto. TSFC se expresa en 1/h.",
    "Crucero, alternativo y espera integran la masa con RK4 a altitud y Mach constantes por tramo. Ascensos y descensos emplean fracciones asumidas.",
    "Los cambios de nivel consumen una fracción de combustible prescrita. No se comprueba el ascenso transitorio real entre niveles.",
    "La pista de despegue utiliza rodaje AEO integrado y una fase aérea aproximada. Omite accelerate-stop, campo compensado, V1 y transición detallada.",
    "La pista de aterrizaje usa frenada idealizada sin reversa, distancia aérea fija y factor de planificación explícito. No se verifican todas las condiciones Part 25.",
    "La temperatura de aeropuerto modifica densidad y reduce empuje con una corrección de densidad asumida. El mapa no modela flat rating o límites térmicos.",
    "Los volúmenes de cola sólo inicializan superficies. CG y punto neutro usan estaciones y derivadas supuestas; no hay trim, maniobras ni dinámica.",
    "El tanque integra una sección equivalente de espesor, y un volumen central prescrito. No incluye diseño de largueros, CG de transferencia ni gestión de combustible.",
    "El reparto de peso vacío por componentes es una asignación contable ilustrativa; no es el buildup FLOPS y no realimenta la masa.",
    "Payload incluye pasajeros y carga, excluye crew. Ocupantes no se convierten automáticamente a masa; el usuario debe hacer consistente el payload.",
    "OEW de los análogos incluye crew estándar y fuel inutilizable. Se deduce crew de referencia y se añade crew real. No se añade de nuevo fuel inutilizable.",
    "MTOW corresponde a soltar frenos. El taxi previo se suma a la masa y al combustible de rampa, sin volver a consumirlo en el balance de MTOW.",
    "Alternativo y espera son segmentos de reserva. La masa de aterrizaje normal se toma al destino, antes de consumir las reservas. La contingencia se añade como masa de fuel separada.",
    "La sensibilidad conserva W/S; los resultados de sensibilidad no demuestran cumplimiento de pistas, motores, volumen, envergadura ni estabilidad.",
    "El punto elegido es el W/S factible más cercano al objetivo, con márgenes. No se optimizan MTOW ni combustible."
]


def sane(obj):
    if isinstance(obj,dict): return {k:sane(v) for k,v in obj.items()}
    if isinstance(obj,list): return [sane(v) for v in obj]
    if isinstance(obj,float) and not math.isfinite(obj): return None
    return obj


def json_write(path,obj):
    Path(path).write_text(json.dumps(sane(obj),ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")


def csv_write(path,rows):
    if not rows: return
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with Path(path).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fields,delimiter=";")
        w.writeheader();w.writerows(rows)


def texto(result,cfg,tables,audit,sens,sources):
    r=result;w=r["pesos"];m=r["mision"];g=r["geometria"];point=r["punto_diseno"]
    lines=[]
    def title(t): lines.extend(["",t.upper(),"="*len(t)])
    title("Resultados del dimensionamiento conceptual VVIP")
    lines.append("Ejecución UTC: "+datetime.now(timezone.utc).isoformat(timespec="seconds"))
    lines.append("Caso: "+cfg["nombre"])
    lines.append(f"Resultado: MTOW {r['mtow_kg']/1000:.3f} t y fuel de vuelo {m['combustible_vuelo_kg']/1000:.3f} t.")
    lines.append("El resultado corresponde a hipótesis conceptuales y requiere calibración antes de decisiones de diseño.")
    title("Entradas principales y convenciones")
    lines.extend([f"Alcance de crucero requerido: {cfg['mision']['alcance_nmi']:g} nmi = {cfg['mision']['alcance_nmi']*1.852:.1f} km; distancia de ascenso/descenso no acreditada.",
                  f"Mach: {cfg['mision']['mach_crucero']}; perfiles de altitud en datos/segmentos_mision.csv.",
                  f"Ocupantes: {cfg['masas']['ocupantes_totales']}; tripulantes: {cfg['masas']['tripulantes']}; payload explícito {w['payload_kg']:.1f} kg.",
                  f"Alternativo {cfg['mision']['alternativo_nmi']:g} nmi; espera {cfg['mision']['espera_min']:g} min; contingencia {100*cfg['mision']['contingencia_fraccion_trip']:.1f}% de fuel trip.",
                  "SI interno: masa kg, peso/empuje N, distancia m, tiempo s. W0=m0*g; W/S en N/m²; TSFC normalizada en 1/h.",
                  "T_SL es empuje neto instalado total. alpha=T_disponible/T_SL; beta=W_segmento/W0. OEI se aplica sólo una vez.",
                  "OEW convencional incluye crew de referencia e inutilizable; las masas adicionales VVIP se añaden por separado."])
    title("Ecuaciones y regresiones utilizadas")
    lines.extend(["Regresión: y = a*(MTOW/x_ref)^b; ajuste de ln(y) frente a ln(MTOW/x_ref).",
                  "Balance: MTOW = OEW_conv - crew_ref + crew_real + deltas_VVIP + payload + fuel_vuelo.",
                  "Breguet: Wf/Wi = exp(-R*cT/[3600*V*(L/D)]); espera exp(-t*cT/[3600*(L/D)]).",
                  "Misión integrada: dm/dt = -cT*D/(3600*g), con D=q*S*(CD0+k*CL²) y CL=m*g/(q*S).",
                  "k=1/(pi*e*AR); T_SL/W0=[q*CD0/x+k*beta²*x/q+beta*G]/alpha.",
                  "Pérdida: x<=0.5*rho*Vs²*CLmax/beta; S=m0*g/x; b=sqrt(AR*S).",
                  "c_root=2*S/[b*(1+taper)]; MAC=2*c_root*(1+taper+taper²)/[3*(1+taper)].",
                  "SH=VH*S*MAC/lH; SV=VV*S*b/lV; xCG=sum(m*x)/sum(m)."])
    for name,a in audit.items():
        mod=a["modelo"]
        lines.append(f"\n{name}: a={mod['a']:.10g}; b={mod['b']:.10g}; x_ref={mod['x_ref']:.0f} kg.")
        lines.append(f"n={mod['n']} subfamilias; R² en log={mod['r2_log']}; RMSE en unidad y={mod['rmse']}.")
        lines.append(f"Rango de MTOW de ajuste [{mod['x_min']:.0f}, {mod['x_max']:.0f}] kg. Fuente: {mod['fuente']}.")
        lines.append("Activos excluidos por datos incompletos: "+(", ".join(a["excluidos_por_dato_incompleto"]) or "ninguno"))
        if name=="oew":
            lines.append(f"Fracción equivalente: OEW/MTOW = {mod['a']/mod['x_ref']:.10g}*(MTOW/{mod['x_ref']:g})**({mod['b']-1:.10g}).")
    title("Masas y combustible")
    values={"MTOW al soltar frenos":r["mtow_kg"],"OEW convencional de regresión":w["oew_convencional_kg"],
            "Crew de referencia deducido":w["crew_referencia_deducido_kg"],"Vacío convencional sin crew":w["vacio_sin_crew_kg"],
            "Crew real añadido":w["crew_real_kg"],"Interior VVIP adicional":w["interior_adicional_kg"],
            "Sistemas adicionales":w["sistemas_adicionales_kg"],"Redundancia adicional":w["redundancia_adicional_kg"],
            "OEW VVIP incluido crew":w["oew_vvip_kg"],"Payload":w["payload_kg"],"Fuel trip":m["trip_kg"],
            "Fuel segmentos reserva":m["reserva_segmentos_kg"],"Fuel contingencia":m["contingencia_kg"],
            "Fuel vuelo total":m["combustible_vuelo_kg"],"Fuel rampa incluido taxi previo":m["combustible_rampa_kg"],
            "Masa rampa":m["masa_rampa_kg"],"Masa aterrizaje destino normal":m["masa_destino_kg"],
            "Masa final tras reservas":m["masa_final_reservas_kg"]}
    for name,value in values.items(): lines.append(f"{name:44s} {value:13.3f} kg")
    lines.append(f"Fracción de fuel de vuelo: {m['fraccion_combustible']:.6f}.")
    lines.append(f"Iteraciones: {len(r['historial'])}; residuo de balance: {r['residuo_masa_kg']:.6f} kg ({r['residuo_masa_kg']/r['mtow_kg']:.3e} relativo).")
    title("Punto de diseño y actuaciones")
    lines.extend([f"W0/S={point['ws_n_m2']:.1f} N/m² = {point['ws_n_m2']/9.80665:.1f} kg/m².",
                  f"T_SL/W0={point['tw']:.6f}; curva más exigente: {point['restriccion_gobernante']}.",
                  f"Suelo mínimo T/W prescrito: {cfg['seleccion']['tw_min']}; márgenes T/W {cfg['seleccion']['margen_tw']:.1%}, W/S {cfg['seleccion']['margen_ws']:.1%}.",
                  point["criterio"],
                  f"TO AEO: suelo {r['despegue']['suelo_m']:.1f} m; total aproximado {r['despegue']['total_m']:.1f} m.",
                  f"Landing: suelo {r['aterrizaje']['suelo_m']:.1f} m; distancia con factor {r['aterrizaje']['total_m']:.1f} m.",
                  f"beta de aterrizaje de diseño: {r['diagrama']['beta_landing']:.4f}; usa el mayor entre destino normal y beta mínima prescrita.",
                  f"Gradientes OEI utilizados: {r['diagrama']['gradientes_oei']}; fuente: {tables['fuente_gradientes']}."])
    for name,value in r["diagrama"]["limites_ws_max"].items(): lines.append(f"Límite W/S {name}: {value:.2f} N/m².")
    title("Geometría y motores")
    for group in ["ala","empenajes","fuselaje","combustible","propulsion"]:
        lines.append(group.upper())
        for name,value in g[group].items(): lines.append(f"  {name}: {value:.5f}")
    lines.append("La longitud del fuselaje se obtiene de zonas, nariz y cono. La regresión de longitud sólo ofrece un contraste.")
    title("Comprobaciones conceptuales implementadas")
    for ch in r["comprobaciones"]:
        lines.append(f"{'SATISFACE' if ch['cumple'] else 'NO SATISFACE':12s} {ch['comprobacion']}: valor {ch['valor']:.5f}; límite {ch['limite']:.5f} [{ch['unidad']}].")
    lines.append("Estas comprobaciones no equivalen a una declaración de aeronave viable o certificable.")
    title("Centro de gravedad y estabilidad simplificada")
    st=r["estabilidad"]
    lines.append(f"Punto neutro: {st['x_np_mac']:.5f} MAC; margen estático mínimo de casos: {st['margen_estatico_min']:.5f} MAC.")
    for row in st["casos_cg"]: lines.append(f"{row['caso']:30s} CG {row['x_cg_m']:8.3f} m / {row['x_cg_mac']:8.5f} MAC; SM {row['margen_estatico']:8.5f}.")
    lines.append(st["nota"])
    title("Comparación de escala con Boeing 747 8")
    b=tables["benchmark_747_8"]
    for label,actual,reference in [("MTOW kg",r["mtow_kg"],b["mtow_kg"]),("OEW VVIP / OEW convencional kg",w["oew_vvip_kg"],b["oew_kg"]),("Longitud m",g["fuselaje"]["longitud_m"],b["longitud_m"]),("Envergadura m",g["ala"]["envergadura_m"],b["envergadura_m"]),("Fuel requerido / capacidad kg",m["combustible_vuelo_kg"],b["combustible_util_kg"])]:
        lines.append(f"{label}: concepto={actual:.3f}; referencia={reference:.3f}; diferencia={(actual/reference-1)*100:+.2f}%.")
    lines.append(b["fuente"])
    lines.append("La comparación refleja escala y convenciones distintas. No es back-sizing ni validación independiente.")
    title("Sensibilidad a W S fijo")
    if not sens: lines.append("Desactivada en esta ejecución.")
    for row in sens:
        lines.append(f"{row['parametro']}={row['valor']}: MTOW={row['mtow_kg']}; fuel={row['combustible_kg']}; {row['estado']}.")
    title("Advertencias del caso")
    lines.extend("- "+s for s in r["advertencias"])
    if r["mtow_kg"]>1.15*b["mtow_kg"]:
        lines.append("- La combinación de misión y masas produce un concepto considerablemente más pesado que el 747-8; revisa requisitos y calibración si buscas esa escala.")
    title("Alcance de implementación y limitaciones")
    lines.extend(f"{i}. {s}" for i,s in enumerate(LIMITACIONES,1))
    title("Fuentes y disponibilidad de PDF")
    for s in sources:
        lines.append(f"{s['id']}: {s['titulo']}\n  {s.get('url_pdf') or s['url']}\n  Estado: {s.get('estado','sin comprobar')}; {s.get('archivo','')}\n  Uso: {s['uso']}")
    title("Reproducibilidad y edición")
    lines.extend(["datos/requisitos.json: requisitos y parámetros de las hipótesis.","datos/analogos.csv: datos históricos, grupo y activo para excluir/añadir observaciones.",
                  "datos/tablas.json: modo de ajuste o coeficientes prescritos y gradientes OEI.","datos/mapa_motor.csv: alpha y TSFC; malla completa h-M.",
                  "datos/segmentos_mision.csv, zonas_cabina.csv, reparto_vacio.csv: tablas editables.",
                  "ecuaciones/: definiciones de fórmulas; motor_calculo/solver.py: orden de cálculo e iteración.",
                  "La carpeta entradas_utilizadas copia las entradas de esta ejecución. manifest_ejecucion.json guarda hashes SHA-256.",
                  "El JSON de resultados usa null para restricciones no finitas; el CSV puede mostrar inf cuando una restricción no tiene solución en el rango."])
    return "\n".join(lines)+"\n"


def exportar(result,cfg,tables,audit,sens,root,out,images,sources):
    root,out=Path(root),Path(out)
    report=texto(result,cfg,tables,audit,sens,sources)
    (out/"resultados.txt").write_text(report,encoding="utf-8-sig")
    json_write(out/"resultados.json",result)
    json_write(out/"regresiones_ajustadas.json",audit)
    csv_write(out/"mision.csv",result["mision"]["segmentos"])
    csv_write(out/"iteraciones.csv",result["historial"])
    csv_write(out/"sensibilidad.csv",sens)
    csv_write(out/"comprobaciones.csv",result["comprobaciones"])
    csv_write(out/"cg.csv",result["estabilidad"]["casos_cg"])
    csv_write(out/"reparto_vacio_ilustrativo.csv",result["reparto_vacio"])
    rows=[]
    d=result["diagrama"]
    for i,x in enumerate(d["ws_n_m2"]):
        rows.append({"ws_n_m2":x,**{key:val[i] for key,val in d["curvas_tw"].items()},"envolvente_tw":d["envolvente_tw"][i]})
    csv_write(out/"restricciones.csv",rows)
    for name,a in audit.items(): csv_write(out/("datos_ajuste_"+name+".csv"),a["datos"])
    snapshot=out/"entradas_utilizadas";snapshot.mkdir(exist_ok=True)
    json_write(snapshot/"requisitos.json",cfg)
    for p in (root/"datos").iterdir():
        if p.is_file() and p.name!="requisitos.json": shutil.copy2(p,snapshot/p.name)
    hashes={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for directory in ["ecuaciones","motor_calculo","datos"] for p in (root/directory).rglob("*") if p.is_file() and p.suffix in {".py",".csv",".json"}}
    hashes["main.py"]=hashlib.sha256((root/"main.py").read_bytes()).hexdigest()
    hashes["config_utilizada"]=hashlib.sha256((snapshot/"requisitos.json").read_bytes()).hexdigest()
    json_write(out/"manifest_ejecucion.json",{"fecha_utc":datetime.now(timezone.utc).isoformat(),"sha256":hashes,
               "convencion":"SI; MTOW al soltar frenos; T_SL neto instalado; TSFC normalizada 1/h","version_modelo":"1.0"})
    figures=[]
    for img in images:
        data=base64.b64encode(Path(img).read_bytes()).decode("ascii")
        figures.append('<figure><img alt="'+html.escape(Path(img).stem)+'" src="data:image/png;base64,'+data+'"></figure>')
    page='''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Resultados del dimensionamiento conceptual VVIP</title><style>
body{font:16px/1.65 system-ui,sans-serif;color:#203447;background:#f2f4f6;margin:0}
main{max-width:1120px;margin:auto;padding:40px 28px;background:white}h1{font-size:32px;line-height:1.2;color:#102d48}
p{max-width:850px}figure{margin:28px 0 48px}img{width:100%;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,Consolas,monospace;border-top:1px solid #ccd5dd;padding-top:24px}
@media print{body{background:white}main{padding:0}figure{break-inside:avoid}pre{font-size:10px}}
</style><main><h1>Dimensionamiento conceptual de una aeronave VVIP</h1>'''
    page+=f"<p>MTOW <strong>{result['mtow_kg']/1000:.1f} t</strong> · Combustible de vuelo <strong>{result['mision']['combustible_vuelo_kg']/1000:.1f} t</strong> · W/S {result['punto_diseno']['ws_n_m2']:.0f} N/m² · T/W {result['punto_diseno']['tw']:.3f}.</p>"
    page+="<p>Modelo conceptual con hipótesis editables. Revisa las advertencias, el rango de regresión y las limitaciones antes de interpretar los resultados.</p>"
    page+=''.join(figures)+"<h2>Informe completo</h2><pre>"+html.escape(report)+"</pre></main></html>"
    (out/"informe.html").write_text(page,encoding="utf-8")
