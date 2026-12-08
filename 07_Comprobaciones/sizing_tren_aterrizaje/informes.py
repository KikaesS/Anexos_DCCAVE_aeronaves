"""Exportación del cálculo con unidades explícitas y gráficos de planta."""
import csv
from html import escape
import json
from pathlib import Path
import tempfile


def guardar_texto(destino, texto):
    """Publica el archivo completo usando un temporal vecino."""
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=destino.parent, delete=False) as tmp:
        nombre = Path(tmp.name)
        try:
            tmp.write(texto)
        except BaseException:
            tmp.close()
            nombre.unlink(missing_ok=True)
            raise
    try:
        nombre.replace(destino)
    finally:
        nombre.unlink(missing_ok=True)


def guardar_csv(destino, filas):
    if not filas:
        guardar_texto(destino, "")
        return
    campos = list(dict.fromkeys(k for fila in filas for k in fila))
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="",
                                     dir=destino.parent, delete=False) as tmp:
        nombre = Path(tmp.name)
        try:
            writer = csv.DictWriter(tmp, campos, delimiter=";")
            writer.writeheader()
            writer.writerows(filas)
        except BaseException:
            tmp.close()
            nombre.unlink(missing_ok=True)
            raise
    try:
        nombre.replace(destino)
    finally:
        nombre.unlink(missing_ok=True)


def planta(r):
    ancho, alto = 860, 355
    patio = r["geometria"]["poligono"]
    contactos = [p for u in r["unidades"] for p in u["ruedas"]]
    xmin, xmax = min(x for x, y in contactos) - 3, max(x for x, y in contactos) + 4
    lateral = max(abs(y) for x, y in contactos) + 1.8
    escala = min((ancho-95)/(xmax-xmin), (alto-65)/(2*lateral))
    x0 = (ancho-escala*(xmax-xmin))/2
    y0 = alto/2
    def px(x):
        return x0 + (x-xmin)*escala

    def py(y):
        return y0 + y*escala

    puntos = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in patio)
    elementos = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" role="img" '
        'aria-label="Planta del tren con ruedas, polígono de apoyo y centros de gravedad">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<polygon points="{puntos}" fill="#eef7e6" stroke="#3d7d12" stroke-width="1.5"/>',
        f'<line x1="20" x2="{ancho-20}" y1="{y0}" y2="{y0}" stroke="#7f7f7f" stroke-dasharray="6 5"/>',
        '<g font-family="Times New Roman,serif" font-size="17" fill="#3a3a3a">',
    ]
    for u in r["unidades"]:
        for x, y in u["ruedas"]:
            elementos.append(f'<rect x="{px(x)-7:.1f}" y="{py(y)-4:.1f}" width="14" height="8" '
                             'rx="2" fill="#3a3a3a"/>')
        y = py(u["y_m"]) + (28 if u["y_m"] >= 0 else -20)
        elementos.append(f'<text x="{px(u["x_m"])+9:.1f}" y="{y:.1f}">{escape(u["nombre"])}</text>')
    for x, y in sorted({(c["x_cg_m"], c["y_cg_m"]) for c in r["casos_cg"]}):
        elementos.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="3.5" fill="#2f5d8a"/>')
    x1, x2, y = px(xmin+1), px(xmin+6), alto-25
    elementos.append(f'<path d="M{x1:.1f} {y-5}v5h{x2-x1:.1f}v-5" fill="none" stroke="#3a3a3a"/>')
    elementos.append(f'<text x="{x1:.1f}" y="{y-10}">5 m</text>')
    elementos.append('<circle cx="670" cy="330" r="4" fill="#2f5d8a"/><text x="680" y="335">Casos de CG</text>')
    elementos.append("</g></svg>")
    return "\n".join(elementos)


def numero(v, dec=3):
    if v is None:
        return "—"
    if isinstance(v, (float, int)):
        return f"{v:.{dec}f}".replace(".", ",")
    return str(v)


def tabla(encabezados, filas):
    head = "".join("<th scope='col'>" + escape(str(s)) + "</th>" for s in encabezados)
    body = []
    for fila in filas:
        body.append("<tr>" + "".join("<td>" + escape(str(col)) + "</td>" for col in fila) + "</tr>")
    return f'<div class="tabla"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def informe(r, dibujo):
    v = r["verificaciones"]
    ruedas = r["ruedas"]
    fallo = sum(x["estado"] == "revisar" and x["categoria"] == "principal" for x in v)
    pendientes = sum(x["estado"] == "pendiente" and x["categoria"] == "principal" for x in v)
    geo = r["geometria"]
    termico = r["frenos"]
    oleo = r["amortiguadores"]
    re = r["retraccion"]
    datos_ruedas = [
        [k.capitalize(), numero(m["minimo_con_margenes_n"]/1000, 1),
         m["candidato"]["id"] if m["candidato"] else "Sin candidato",
         m["candidato"]["medida"] if m["candidato"] else "",
         numero(m["huella"]["aproximada_m2"]) if m["huella"] else "—"]
        for k, m in ruedas.items()
    ]
    patas = [
        [u["nombre"], numero(u["x_m"]), numero(u["y_m"]), len(u["ruedas"]),
         numero(r["envolvente"][u["nombre"]]["max_estatico_n"]/1000, 1),
         numero(r["envolvente"][u["nombre"]]["max_tierra_n"]/1000, 1)]
        for u in r["unidades"]
    ]
    tabla_oleos = [
        [k.capitalize(), numero(m["carrera_m"]*1000, 0), numero(m["diametro_interior_m"]*1000, 0),
         numero(r["estructura"][k]["diametro_exterior_m"]*1000, 0),
         numero(m["axial_pico_diseno_n"]/1000, 1), r["estructura"][k]["caso_gobernante"]]
        for k, m in oleo.items()
    ]
    frenos = [
        [e["caso"], numero(e["masa_kg"]/1000, 1), numero(e["v_suelo_m_s"], 1), e["frenos_activos"],
         numero(e["energia_frenos_j"]/1e6, 1), numero(e["pico_por_freno_j"]/1e6, 2)]
        for e in termico["casos"]
    ]
    retraccion = [
        [e["pata"], e["bahia"], " × ".join(numero(x, 2) for x in e["stow_dim_m"]),
         numero(e["margen_bahia_m"]), numero(e["margen_obstaculos_m"])]
        for e in re["unidades"]
    ]
    geometria = [
        [e["pose"], e["punto"], numero(e["holgura_m"]), numero(e["minimo_m"]), numero(e["margen_m"])]
        for e in geo["holguras"]
    ]
    sustitutos = [m["modelo_geometrico"]["id"] for m in ruedas.values()
                  if m["modelo_geometrico"] and not m["candidato"]]
    nota_sustitutos = (
        "<p>Para la huella y la envolvente de una familia sin candidato se usó "
        + escape(", ".join(sustitutos)) + " como referencia geométrica provisional.</p>"
        if sustitutos else ""
    )
    texto_toma = ("Contacto con cabeceo de diseño prescrito" if
                  "cabeceo_toma_override_deg" in r["entradas"]["aerodinamica"] else
                  "Contacto al 90 % del C<sub>Lmáx</sub> con cabeceo")
    c_acap = [
        [x["magnitud"].replace("_", " ").capitalize(), numero(x["calculado_kg_equivalentes"], 0),
         numero(x["acap_kg_equivalentes"], 0), numero(x["diferencia_pct"], 2)]
        for x in r["contraste_acap"]
    ]
    benchmark = (
        '<section><h2>Contraste Boeing ACAP §7.3</h2>'
        '<p>Fuerzas expresadas como masa equivalente F/g. Para los grupos principales el cálculo agrega las cuatro patas y muestra su promedio.</p>' +
        tabla(["Magnitud", "Modelo [kg eq.]", "ACAP [kg eq.]", "Error [%]"], c_acap) + "</section>"
    ) if c_acap else ""
    enlaces = '<a href="resultado.json">JSON</a> · <a href="cargas_por_pata.csv">cargas por pata</a> · ' \
              '<a href="verificaciones.csv">verificaciones</a> · <a href="planta.svg">planta vectorial</a>'
    rotacion = r.get("rotacion_preliminar")
    nota_rotacion = ""
    if rotacion:
        filas_rotacion = [
            [etiqueta, numero(rotacion[f"min_margen_{clave}_nm"]/1e6, 2),
             numero(rotacion[f"max_margen_{clave}_nm"]/1e6, 2)]
            for etiqueta, clave in (("Inicio de rotación", "inicio"), ("Aceleración de 5 °/s²", "5_deg_s2"))
        ]
        nota_rotacion = (
            '<section><h2>Sensibilidad de rotación en despegue</h2>'
            '<p>Estimación condicionada por el pivote de bogie, coeficiente de momento, elevador '
            'y empuje. La autoridad real sigue pendiente.</p>' +
            tabla(["Criterio", "Margen mínimo [MN·m]", "Margen máximo [MN·m]"], filas_rotacion) +
            '<p><a href="rotacion_preliminar.csv">Ver las combinaciones y sus hipótesis</a></p></section>'
        )
        enlaces += (' · <a href="estados_centrado.csv">centrado</a> · '
                    '<a href="distribucion_masas.csv">estaciones de masa</a>')
    nota_trim = ""
    trim = r.get("limite_trim_aterrizaje")
    if trim:
        enlaces += ' · <a href="estados_centrado.csv">centrado y cargas de morro</a>'
        limite = trim["limite_calculado"]
        if limite is not None:
            nota_trim = (
                '<section><h2>Combustible de cola a masa máxima de aterrizaje</h2>'
                f'<p>Con el combustible restante situado lo más atrás posible, el '
                f'criterio de {numero(trim["criterio_morro_pct"], 1)} % sobre el morro '
                f'se alcanza con {numero(limite["combustible_cola_kg"], 0)} kg útiles '
                f'en cola y el CG a {numero(limite["x_cg_m"], 3)} m del morro. '
                'Límite teórico del modelo para este estado de carga.</p></section>'
            )
    mtow = r.get("rotacion_mtow_estimada")
    if mtow:
        margenes = [x["margen_cg_nativo_mtow_puntos_cma"] for x in mtow]
        nota_rotacion = (
            '<section><h2>Sensibilidad de rotación a MTOW</h2>'
            f'<p>El margen estimado del CG nominal varía entre {numero(min(margenes), 2)} '
            f'y {numero(max(margenes), 2)} puntos porcentuales de cuerda media aerodinámica. '
            'El balance se extrapola desde la masa de despegue de ruta y la '
            'comprobación directa a MTOW queda pendiente.</p>'
            '<p><a href="rotacion_mtow_estimada.csv">Combinaciones de empuje y momento</a></p></section>'
        )
    titulo = escape(r["nombre"])
    return f"""<!doctype html>
<html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titulo}</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:#eef3f3;color:#163136;font:16px/1.5 'Segoe UI',sans-serif}}
main{{max-width:1120px;margin:auto;padding:32px min(4vw,42px) 60px}} h1{{font-size:clamp(31px,5vw,53px);line-height:1.05;margin:6px 0 20px}}
h2{{font-size:23px;margin:0 0 12px}} section{{margin:18px 0;padding:22px;background:white;border:1px solid #d9e5e4;border-radius:12px}}
header{{background:#133e43;color:white;padding:24px;border-radius:12px}} p{{max-width:85ch;margin:.65em 0}}
nav{{padding:16px 3px}} a{{color:#075b5b}} .tabla{{overflow:auto}} table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
th,td{{text-align:left;padding:8px 11px;border-bottom:1px solid #dfe8e8;vertical-align:top}}
th{{white-space:nowrap;background:#eef5f4}} tbody tr:nth-child(even){{background:#f8fbfb}}
svg{{max-width:100%;height:auto}} .resumen{{display:flex;flex-wrap:wrap;gap:14px 25px;color:#d9eeee}}
</style>
<main>
<header><h1>{titulo}</h1><p>{escape(r["procedencia"])}</p>
<div class="resumen"><span>{numero(r["masa_raymer"]["total_kg"]/1000,2)} t · masa Raymer</span>
<span>{fallo} por revisar</span><span>{pendientes} pendientes de datos</span></div></header>
<nav aria-label="Datos descargables">{enlaces}</nav>
<section><h2>Configuración y cargas</h2><p>Batalla equivalente {numero(geo["paso_m"],2)} m ·
Vía entre centros {numero(geo["via_centros_m"],2)} m · Huella exterior {numero(geo["anchura_contactos_m"],2)} m</p>
{dibujo}{tabla(["Pata","x [m]","y [m]","Ruedas","Estática máx. [kN]","Tierra máx. [kN]"],patas)}</section>
<section><h2>Comprobaciones</h2><p>El margen positivo satisface el criterio del modelo. Las comprobaciones orientativas muestran los intervalos recomendados del Tema 7. Resultados de predimensionado.</p>
{tabla(["Criterio","Valor","Límite","Margen","Unidad","Estado","Tipo"],[[e["prueba"],numero(e["valor"]),numero(e["limite"]),numero(e["margen"]),e["unidad"],e["estado"],e["categoria"]] for e in v])}</section>
<section><h2>Neumáticos y huella</h2>{tabla(["Familia","Nominal necesario [kN]","Referencia","Medida","Huella P≈F/A [m²]"],datos_ruedas)}
{nota_sustitutos}
<p>Velocidad crítica en pista {numero(r["velocidades"]["v_critica_neumatico_m_s"],1)} m/s. El catálogo contiene la capacidad nominal a la presión declarada por el fabricante. Para una presión operativa distinta se requiere su curva carga-presión.</p>
<p>{escape(r["pavimento"]["descripcion"])}</p></section>
<section><h2>Frenos</h2>{tabla(["Caso","Masa [t]","V suelo [m/s]","Frenos activos","E total [MJ]","Pico unitario [MJ]"],frenos)}
<p>Sumidero térmico ideal por freno {numero(termico["masa_termica_min_kg"],1)} kg ·
Volumen mínimo {numero(termico["volumen_termico_min_m3"]*1000,1)} L.</p></section>
<section><h2>Amortiguadores y estructura tubular</h2>
{tabla(["Familia","Carrera [mm]","Alesaje [mm]","Diám. exterior [mm]","Pico axial [kN]","Caso estructural gobernante"],tabla_oleos)}</section>
<section><h2>Franjas de holgura</h2>
<p>{texto_toma} {numero(geo["pitch_toma_deg"],2)}°. Ángulo de contacto de cola con principal extendido {numero(geo["tailstrike_extendido_deg"],2)}°.</p>
{tabla(["Actitud","Punto","Altura [m]","Mínimo [m]","Margen [m]"],geometria)}</section>
{nota_trim}
{nota_rotacion}
<section><h2>Retracción</h2><p>Envolvente de neumáticos por giro de bisagra. La comprobación usa cajas alineadas a los ejes y trayectorias muestreadas.</p>
{tabla(["Pata","Bahía","Caja estibada [m]","Margen bahía [m]","Margen obstáculos [m]"],retraccion) if retraccion else '<p>Pendiente de entradas de bisagra y bahía.</p>'}</section>
{benchmark}
</main></html>"""


def exportar(r, carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    guardar_texto(carpeta/"resultado.json", json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False))
    guardar_csv(carpeta/"verificaciones.csv", r["verificaciones"])
    cargas = []
    for fila in r["cargas"]:
        base = {k: v for k, v in fila.items() if k != "cargas"}
        for nombre, f in fila["cargas"].items():
            cargas.append(dict(base, pata=nombre, **f))
        if not fila["equilibrio"]:
            cargas.append(dict(base, pata="Sin equilibrio"))
    guardar_csv(carpeta/"cargas_por_pata.csv", cargas)
    guardar_csv(carpeta/"holguras.csv", r["geometria"]["holguras"])
    guardar_csv(carpeta/"frenos.csv", r["frenos"]["casos"])
    guardar_csv(carpeta/"impactos.csv", r["amortiguadores"]["principal"]["impacto"])
    if r["retraccion"]["trayectoria"]:
        guardar_csv(carpeta/"trayectorias.csv", r["retraccion"]["trayectoria"])
    if r["contraste_acap"]:
        guardar_csv(carpeta/"contraste_acap.csv", r["contraste_acap"])
    dibujo = planta(r)
    guardar_texto(carpeta/"planta.svg", dibujo)
    guardar_texto(carpeta/"informe.html", informe(r, dibujo))
