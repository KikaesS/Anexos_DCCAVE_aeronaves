"""Informe del ensayo 747: lee resultados guardados, no recalibra ni ejecuta misión."""
from __future__ import annotations
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def leer(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def n(value, digits=2):
    if value is None:
        return "no disponible"
    return f"{value:,.{digits}f}".replace(",", "@").replace(".", ",").replace("@", ".")


def tabla(headers, rows):
    md = "| " + " | ".join(headers) + " |\n| " + " | ".join("---" for _ in headers) + " |\n"
    md += "".join("| " + " | ".join(str(v) for v in row) + " |\n" for row in rows)
    web = "<div class='table-wrap'><table><thead><tr>" + "".join("<th>" + html.escape(h) + "</th>" for h in headers) + "</tr></thead><tbody>"
    web += "".join("<tr>" + "".join("<td>" + html.escape(str(v)) + "</td>" for v in row) + "</tr>" for row in rows)
    return md, web + "</tbody></table></div>"


def figuras(result, field, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": .18, "figure.facecolor": "white",
                         "savefig.dpi": 160})
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    def save(fig, stem, caption):
        path = out/(stem+".png")
        fig.savefig(path, bbox_inches="tight")
        fig.savefig(out/(stem+".svg"), bbox_inches="tight")
        plt.close(fig)
        paths.append((path, caption))
    navy, bronze, red = "#284b63", "#b07b48", "#a34e47"
    ref = result["referencia"]
    cap = result["capacidad_geometrica_predicha_kg"]/result["capacidad_publicada_kg"]
    vol = result["volumen_geometrico_predicho_m3"]/ref["volumen_combustible_m3"]
    field_rows = [r for r in field["resultados"] if r["pasos"] == max(x["pasos"] for x in field["resultados"])
                  and r["referencia_min_m"] is not None]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.5), layout="constrained")
    bars = axes[0].bar(["Capacidad [kg]", "Volumen [m³]"], [cap, vol], color=[navy, bronze], width=.55)
    axes[0].axhline(1, ls="--", color="#697780", label="Referencia publicada")
    for bar, value in zip(bars, [cap, vol]):
        axes[0].annotate(f"+{100*(value-1):.2f}%", (bar.get_x()+bar.get_width()/2, value),
                         xytext=(0, 6), textcoords="offset points", ha="center")
    axes[0].set(ylabel="Modelo / referencia", title="Tanques: masa y volumen", ylim=(0, 1.2))
    axes[0].legend(frameon=False, fontsize=8)
    names = {"campo_compensado_conceptual": "Campo compensado", "pista_aterrizaje_factorizada": "Aterrizaje seco"}
    for i, r in enumerate(field_rows):
        lo, hi = r["referencia_min_m"], r["referencia_max_m"]
        axes[1].plot([lo, hi], [i, i], lw=8, color=bronze, solid_capstyle="butt", label="Intervalo visual Boeing" if i == 0 else None)
        axes[1].scatter([r["modelo_m"]], [i], c=navy, s=55, zorder=5, label="Modelo (640 pasos)" if i == 0 else None)
        axes[1].annotate(f'{r["modelo_m"]:.0f} m', (r["modelo_m"], i), xytext=(0, 13), textcoords="offset points", ha="center", fontsize=9)
    axes[1].set_yticks(range(len(field_rows)), [names.get(r["ensayo"], r["ensayo"]) for r in field_rows])
    axes[1].set(xlabel="Longitud [m]", title="Pistas: comparación parcial", ylim=(-.5, len(field_rows)-.5))
    axes[1].legend(frameon=False, fontsize=8, loc="lower right")
    save(fig, "01_tanques_y_campo", "Los intervalos de pista son lecturas visuales. No permiten atribuir un error porcentual exacto ni igualar todas las configuraciones.")

    base = sorted([r for r in result["casos"] if r["perfil"] == "escalonado_320_380" and r["reservas"] == "declaradas"],
                  key=lambda r: r["alcance_objetivo_nmi"])
    fig, ax = plt.subplots(figsize=(10, 4.2), layout="constrained")
    labels = [f'{r["alcance_objetivo_nmi"]:,.0f}'.replace(",", ".") for r in base]
    vals = [r["margen_reserva_kg"]/1000 for r in base]
    bars = ax.bar(labels, vals, width=.55, color=red)
    ax.axhline(0, color="#697780", lw=1)
    for bar, value in zip(bars, vals):
        ax.annotate(f"{value:.2f} t", (bar.get_x()+bar.get_width()/2, value),
                    xytext=(0, -16), textcoords="offset points", ha="center", color=red)
    ax.set(xlabel="Distancia de transporte [nmi]", ylabel="Margen frente a reserva final exigida [t]",
           title="El ensayo no satisface las reservas declaradas", ylim=(min(vals)-2, 1))
    save(fig, "02_margenes_mision", "Perfil escalonado; Mach 0,85. Las reservas del ensayo son propias. Estos saldos no son errores de consumo respecto a una misión Boeing idéntica.")

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), layout="constrained")
    tsfc = result["sensibilidad_tsfc"]
    axes[0].plot([r["factor_tsfc"] for r in tsfc], [r["margen_reserva_kg"]/1000 for r in tsfc], "o-", color=navy)
    axes[0].set(xlabel="Factor de TSFC sintética", ylabel="Margen de reserva [t]", title="Consumo específico")
    idle = result["sensibilidad_idle"]
    axes[1].plot([100*r["fraccion_idle_peso_referencia"] for r in idle],
                 [r["margen_reserva_kg"]/1000 for r in idle], "o-", color=bronze)
    axes[1].set(xlabel="Idle / peso de referencia [%]", ylabel="Margen de reserva [t]", title="Empuje idle supuesto")
    for ax in axes[:2]:
        ax.axhline(0, color="#697780", ls="--")
    climbs = result["sensibilidad_ascenso"]
    axes[2].plot([r["ascenso_s"]/60 for r in climbs], [r["max_ratio_empuje_requerido_disponible"] for r in climbs],
                 "o-", color=navy, label="Envolvente sintética TO")
    axes[2].plot([r["ascenso_s"]/60 for r in climbs], [r["max_ratio_empuje_con_proxy_continuo"] for r in climbs],
                 "s--", color=red, label="Proxy continuo SL")
    axes[2].axhline(1, color="#697780", ls=":")
    axes[2].set(xlabel="Tiempo de ascenso [min]", ylabel="Máximo empuje requerido / disponible", title="Perfil y límite de motor")
    axes[2].legend(frameon=False, fontsize=8)
    save(fig, "03_sensibilidades", "Sensibilidades de 7.000 nmi. Un margen de fuel positivo no demuestra factibilidad: también se exigen empuje, CLmax y ausencia de resistencia adicional sin dimensionar.")
    return paths


def crear(base=HERE, salida=None):
    base = Path(base)
    out = Path(salida or base)
    out.mkdir(parents=True, exist_ok=True)
    mission_file = base/"resultados/reproduccion_747.json"
    if not mission_file.exists():
        mission_file = base/"resultados/reproduccion747.json"
    field_file = base/"resultados/ensayo_campo_747.json"
    manifest_file = base/"referencias/manifest_referencias.json"
    result, field, manifest = leer(mission_file), leer(field_file), leer(manifest_file)
    images = figuras(result, field, out/"graficos")
    ref = result["referencia"]
    baseline = sorted([r for r in result["casos"] if r["perfil"] == "escalonado_320_380" and r["reservas"] == "declaradas"],
                      key=lambda r: r["alcance_objetivo_nmi"])
    mid = min(baseline, key=lambda r: abs(r["alcance_objetivo_nmi"]-7000))
    conv = {r["paso_s"]: r for r in result["convergencia"]}
    delta = abs(conv[60.]["consumo_total_kg"]-conv[30.]["consumo_total_kg"])
    idle = {r["fraccion_idle_peso_referencia"]: r for r in result["sensibilidad_idle"]}
    idle_improvement = idle[.01]["margen_reserva_kg"]-idle[.04]["margen_reserva_kg"]
    n_mission = sum(len(result[k]) for k in ["casos", "convergencia", "sensibilidad_tsfc", "sensibilidad_ascenso", "sensibilidad_reservas", "sensibilidad_idle"])
    tests_file = base/"resultados/pruebas_adaptador.txt"
    tests_text = tests_file.read_text(encoding="utf-8-sig", errors="replace") if tests_file.exists() else ""
    tests_passed = bool(re.search(r"Ran\s+7\s+tests", tests_text) and re.search(r"(?m)^OK\s*$", tests_text))
    preservation_file = base/"resultados/preservacion_codigo4.json"
    preservation = leer(preservation_file) if preservation_file.exists() else None
    pieces = []
    def section(title, paragraphs, table=None):
        md = "## "+title+"\n\n"+"\n\n".join(paragraphs)+"\n\n"
        web = "<section><h2>"+html.escape(title)+"</h2>"+"".join("<p>"+html.escape(p)+"</p>" for p in paragraphs)
        if table:
            tmd, thtml = tabla(*table)
            md += tmd+"\n"
            web += thtml
        pieces.append((md, web+"</section>"))

    intro = "El ensayo reproduce algunas relaciones y magnitudes del Boeing 747-8I, pero sus predicciones de combustible, empuje y pista todavía no sustentan una reproducción física suficiente. El resultado es PARCIAL."
    section("Qué se ha comprobado", [
        "MTOW, OEW, dimensiones principales y límites publicados se introducen como datos. No se predicen de forma independiente. El avión permanece fijado: no se agranda el ala o el motor para hacer pasar los casos.",
        "El ancla de componentes devuelve "+n(result["componentes_ancla_oew_kg"]/1000, 3)+" t de OEW porque ese valor forma parte de su referencia: es un cierre circular como validación. Con rating EASA y eficiencia de instalación supuesta, el buildup devuelve "+n(result["componentes_con_rating_easa_eta_supuesta_oew_kg"]/1000, 3)+" t. La misión utiliza el OEW publicado."])
    tank_rows = [
        ["Capacidad de combustible", n(result["capacidad_geometrica_predicha_kg"]/1000, 3)+" t",
         n(result["capacidad_publicada_kg"]/1000, 3)+" t", "+"+n(100*(result["capacidad_geometrica_predicha_kg"]/result["capacidad_publicada_kg"]-1))+"%"],
        ["Volumen útil", n(result["volumen_geometrico_predicho_m3"], 3)+" m³", n(ref["volumen_combustible_m3"], 3)+" m³",
         "+"+n(100*(result["volumen_geometrico_predicho_m3"]/ref["volumen_combustible_m3"]-1))+"%"]]
    section("Tanques y pistas", [
        "La masa calculada emplea una densidad supuesta de 800 kg/m³. El dato de volumen y el dato de masa publicados no tienen exactamente esa conversión; por ello sus diferencias relativas son distintas.",
        "Las longitudes de pista del modelo quedan por debajo de los intervalos visuales Boeing. La comparación es parcial: no se reproducen explícitamente flaps 20/30, CG, sistemas o todas las condiciones certificadas. La curva de despegue presenta además una discrepancia editorial 747-8F/747-8. No se calcula un error porcentual exacto de pista."],
        (["Magnitud", "Modelo", "Referencia", "Diferencia"], tank_rows))
    max_steps = max(r["pasos"] for r in field["resultados"])
    runway_rows = [r for r in field["resultados"] if r["pasos"] == max_steps and r["referencia_min_m"] is not None]
    tmd, thtml = tabla(["Pista", "Modelo", "Intervalo visual Boeing", "Condición"], [
        ["Campo compensado", n(runway_rows[0]["modelo_m"])+" m",
         n(runway_rows[0]["referencia_min_m"], 0)+"–"+n(runway_rows[0]["referencia_max_m"], 0)+" m", "MTOW, SL, ISA, seco"],
        ["Aterrizaje", n(runway_rows[1]["modelo_m"])+" m",
         n(runway_rows[1]["referencia_min_m"], 0)+"–"+n(runway_rows[1]["referencia_max_m"], 0)+" m", "MLW, SL, seco"]])
    pieces.append((tmd+"\n", thtml))

    section("Misión: déficit bajo las hipótesis declaradas", [
        "Se contrastan tres lecturas aproximadas de payload/range. El margen es el combustible final diagnóstico menos la reserva final exigida; no es un error de consumo contra una misión Boeing idéntica. Las reglas exactas de reserva del gráfico no están publicadas.",
        "El ensayo usa alternativo de 250 nmi, espera de 30 min, contingencia del 3% del consumo principal y 1.000 kg finales. La distancia incluye ascenso, crucero, cambios de nivel y descenso; las reservas quedan fuera de la distancia de transporte.",
        "Boeing publica Mach 0,855 y escalones de 2.000 ft; el mapa heredado termina en Mach 0,85. Se conserva ese límite y se declara la diferencia. Las lecturas gráficas tienen incertidumbre visual orientativa ±2.000 lb de ZFW y ±75 nmi.",
        "Tras agotar combustible, el cálculo continúa únicamente para cuantificar el déficit. Es una continuación matemática diagnóstica; esos estados no representan un vuelo físicamente realizable."],
        (["Transporte", "Payload fijado", "Fuel inicial", "Margen de reserva"], [
            [n(r["alcance_objetivo_nmi"], 0)+" nmi", n(r["payload_kg"]/1000, 2)+" t",
             n(r["combustible_inicial_kg"]/1000, 2)+" t", n(r["margen_reserva_kg"]/1000, 2)+" t"] for r in baseline]))

    section("Las hipótesis de motor y descenso dominan el resultado", [
        "El ascenso prescrito de 25 min alcanza una relación empuje requerido/disponible de "+n(mid["max_ratio_empuje_requerido_disponible"], 3)+
        ". La envolvente sintética se escala al rating de despegue, cuyo uso EASA normal está limitado a 5 min. Esa comparación es optimista; el proxy de máximo continuo SL eleva la relación a "+n(mid["max_ratio_empuje_con_proxy_continuo"], 3)+". El proxy tampoco es un deck de ascenso o crucero.",
        "No se ha obtenido TSFC absoluto de crucero ni deck GEnx público primario verificable. La eficiencia de instalación 0,97 es una hipótesis. La polar, CLmax y geometría auxiliar —incluida S=554 m² sin fuente primaria verificada— requieren contraste propio.",
        "Idle=0,04×peso de referencia impone "+n(idle[.04]["empuje_idle_n"]/1000, 1)+" kN: es una hipótesis fuerte sin validar. Reducirla a 0,01 mejora el margen de combustible en aproximadamente "+n(idle_improvement/1000, 2)+" t. Esta sensibilidad señala una prioridad de revisión; no autoriza a ajustar el coeficiente sólo para acertar la referencia."])

    integrity = (str(preservation["archivos_intactos"])+"/"+str(preservation["archivos_comprobados"])+" archivos de núcleo/datos comprobados intactos."
                 if preservation else "La comprobación documental de preservación no está disponible.")
    section("Verificación numérica y siguiente paso", [
        f"Se han registrado {n_mission} ejecuciones diagnósticas de misión, incluidas repeticiones, y {len(field['resultados'])} resultados de campo. "+
        ("Las 7 pruebas del adaptador pasan según el registro guardado." if tests_passed else "Las 7 pruebas del adaptador se verifican aparte; no consta aquí un registro final aprobado.")+
        " Refinar de 60 a 30 s cambia el consumo en "+n(delta, 2)+" kg; esa variación no explica déficits del orden de 9 t. La convergencia demuestra consistencia numérica, no exactitud física.",
        integrity+" Se añaden ensayos e informes sin modificar el núcleo ni los datos VVIP. No se han calibrado coeficientes para hacer pasar el 747.",
        "Continuar por motor/idle y perfiles de ascenso, polares/hipersustentación y geometría útil de tanques; después repetir los contrastes con reservas y configuración realmente comparables. El ensayo todavía no justifica usar el modelo como predicción física validada del VVIP."])

    boeing = next(s for s in manifest["fuentes"] if s["id"] == "B747_ACAP_2026")
    easa = next(s for s in manifest["fuentes"] if s["id"] == "EASA_GENX_2026")
    ge = next(s for s in manifest["fuentes"] if s["id"] == "GE_GENX_DATASHEET")
    source_md = ("## Fuentes y trazabilidad\n\n"+
        "[Boeing ACAP Rev E, enero 2026]("+boeing["url"]+"): PDF 14 / 2-3, masas y fuel; PDF 16 / 2-5, dimensiones; PDF 35 / 3-3, payload/range; PDF 40 / 3-8 y PDF 44 / 3-12, pistas.\n\n"+
        "[EASA IM.E.102, issue 12]("+easa["url"]+"): PDF 9, ratings; PDF 17, condiciones y límite temporal. "+
        "[GE GEnx datasheet]("+ge["url"]+"): PDF 2, características generales; sin TSFC absoluto de crucero.\n\n"+
        "El manifest de referencias conserva las discrepancias entre tablas, conversiones y gráfico. Los JSON de ensayo registran hashes de ecuaciones/datos; este informe lee esos resultados y no ejecuta otra simulación.\n")
    source_web = "<section><h2>Fuentes y trazabilidad</h2><p><a href='"+html.escape(boeing["url"])+"'>Boeing ACAP Rev E · enero 2026</a>: PDF 14 / 2-3, masas y fuel; PDF 16 / 2-5, dimensiones; PDF 35 / 3-3, payload/range; PDF 40 / 3-8 y PDF 44 / 3-12, pistas.</p><p><a href='"+html.escape(easa["url"])+"'>EASA IM.E.102 · issue 12</a>: PDF 9, ratings; PDF 17, condiciones y límite temporal. <a href='"+html.escape(ge["url"])+"'>GE GEnx datasheet</a>: PDF 2, características; sin TSFC absoluto de crucero.</p><p>El manifest conserva discrepancias de la fuente. Los JSON registran hashes de ecuaciones y datos. Este informe lee los resultados guardados y no ejecuta otra simulación.</p></section>"
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [mission_file, field_file, manifest_file]}
    md = "# Reproducción del Boeing 747-8I: parcial\n\n"+intro+"\n\n"+"".join(p[0] for p in pieces)+source_md
    (out/"resumen_reproduccion_747.md").write_text(md, encoding="utf-8-sig")
    figure_html = []
    for path, caption in images:
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        figure_html.append("<figure><img src='data:image/png;base64,"+data+"' alt='"+html.escape(path.stem)+"'><figcaption>"+html.escape(caption)+"</figcaption></figure>")
    page = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ensayo 747-8I · Reproducción parcial</title><style>
body{margin:0;background:#eef1f4;color:#253847;font:16px/1.65 system-ui,-apple-system,"Segoe UI",sans-serif}main{max-width:1100px;margin:auto;background:white;padding:48px 40px}header{border-bottom:1px solid #cad4dc;padding-bottom:24px}.eyebrow{font-size:12px;letter-spacing:.12em;color:#627582;text-transform:uppercase}h1{font-size:36px;line-height:1.2;max-width:800px;color:#203e55;margin:12px 0 20px}.verdict{background:#fff4e8;border-left:4px solid #b67e46;padding:18px 22px;max-width:900px}.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin:26px 0 5px}.metrics div{border-top:2px solid #526f82;padding-top:9px;font-size:13px;color:#526774}.metrics strong{font-size:23px;display:block;color:#213f55}h2{font-size:23px;line-height:1.3;margin:32px 0 16px}p{max-width:960px}table{width:100%;border-collapse:collapse;font-size:14px;margin:18px 0 26px}th{background:#e9eff3;text-align:left;color:#2b4659}td,th{padding:12px 14px;border-bottom:1px solid #dce4e9}td:not(:first-child){font-variant-numeric:tabular-nums}.table-wrap{overflow:auto}a{color:#225b80}figure{margin:32px 0 42px}img{width:100%;height:auto}figcaption{font-size:13px;color:#657581;margin-top:8px}footer{border-top:1px solid #d5dfe5;margin-top:35px;padding-top:20px;font-size:12px;color:#637480}details{overflow-wrap:anywhere}pre{white-space:pre-wrap;font-size:11px}@media(max-width:700px){main{padding:28px 20px}h1{font-size:28px}.metrics{grid-template-columns:1fr;gap:10px}td,th{padding:9px}}@media print{main{padding:0}body{background:white}figure,table{break-inside:avoid}h2{break-after:avoid}}
</style><main><header><div class="eyebrow">Contraste de una aeronave conocida</div><h1>Boeing 747-8I<br>Reproducción parcial</h1>"""
    page += "<div class='verdict'>"+html.escape(intro)+"</div><div class='metrics'><div>Alcance de transporte contrastado<strong>6.500–7.500 nmi</strong></div><div>Margen de reserva del ensayo<strong>−8,56 a −9,56 t</strong></div><div>Verificación de integración<strong>Δ "+n(delta, 2)+" kg</strong></div></div></header>"
    for index, (_, web) in enumerate(pieces):
        page += web
        if index == 2:
            page += figure_html[0]
        elif index == 3:
            page += figure_html[1]
        elif index == 4:
            page += figure_html[2]
    page += source_web+"<footer>Generado "+datetime.now(timezone.utc).isoformat(timespec="seconds")+" · Evidencia de cálculo conceptual, pendiente de validación física.<details><summary>Hashes de resultados leídos</summary><pre>"+html.escape(json.dumps(hashes, ensure_ascii=False, indent=2))+"</pre></details></footer></main></html>"
    (out/"informe_reproduccion_747.html").write_text(page, encoding="utf-8")
    print(json.dumps({"informe": str(out/"informe_reproduccion_747.html"), "resumen": str(out/"resumen_reproduccion_747.md"),
                      "figuras": len(images), "ejecuciones_mision": n_mission, "registros_campo": len(field["resultados"]),
                      "pruebas_adaptador_aprobadas": tests_passed}, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--salida", type=Path, default=HERE)
    args = p.parse_args()
    crear(HERE, args.salida)


if __name__ == "__main__":
    main()
