"""Traslada el dimensionado DCCAVE a estaciones y tanques de una ejecución ALAS."""
import argparse
from bisect import bisect_left
from copy import deepcopy
import json
from math import cos, radians, sin, sqrt
from pathlib import Path
import re

from datos_mandar_alas import cargar_caso, densidad_atmosferica, implantacion, rotacion
from dimensionado import G
from informes import exportar, guardar_csv, guardar_texto
from sizing import ROOT, desplazar, evaluar, leer_json, resolver_local, validar

OEW_MD1 = 190300.0
TRIPULACION = 3000.0
EQUIPOS_MISION = 18000.0
CARGA_PAGO = 12785.0
LLEGADA_HANEDA = 221200.0


def centro_cabina(layout, clase):
    elementos = [e for e in layout["layout"]["items"] if e["kind"] == clase and e["mass_kg"] > 0]
    masa = sum(e["mass_kg"] for e in elementos)
    if masa == 0:
        raise ValueError(f"ALAS no exportó un reparto utilizable para {clase}.")
    return [sum(e["mass_kg"]*e["geometry_m"]["center_"+eje] for e in elementos)/masa
            for eje in "xyz"]


def escalar_oew(referencia, layout, base, impl=None, dx_gear=0.0):
    """Normaliza grupos FLOPS a la OEW DCCAVE, explicitando equipos y tripulación."""
    datos = referencia["weights"]
    masa = datos["component_masses_kg"]
    xyz = datos["mass_coordinates_m"]
    grupos = [k for k in masa if k not in {"Fuel", "Payload", "Gear"}]
    objetivo = OEW_MD1 - TRIPULACION - EQUIPOS_MISION - base
    factor = objetivo / sum(masa[k] for k in grupos)
    if not 0 < factor:
        raise ValueError("La masa de equipos, tripulación y tren supera la OEW.")
    items = [(k, factor * masa[k], xyz[k], "ALAS/FLOPS, escalado a OEW de memoria")
             for k in grupos]
    x, y, z = xyz["Gear"]
    fuente = "masa Raymer del programa y estación ALAS"
    if dx_gear:
        fuente += " corregida por el traslado del tren principal"
    items.append(("Tren", base, [x+dx_gear, y, z], fuente))
    if impl is not None:
        items.extend(impl)
        return items, factor
    items.extend([
        ("Equipos de misión", EQUIPOS_MISION, xyz["Systems"],
         "masa memoria y centroide de sistemas ALAS como aproximación"),
        ("Tripulación", TRIPULACION, xyz["Furnishings"],
         "masa memoria y centroide de interiores ALAS como aproximación"),
        ("Pasajeros", 7255.0, centro_cabina(layout,"seat_row"),
         "masa memoria, centroide de filas de pasajeros de ALAS"),
        ("Equipaje", 3030.0, centro_cabina(layout,"bag"),
         "masa memoria, centroide de bodega de ALAS como aproximación"),
        ("Material y suministros", 2500.0, centro_cabina(layout,"bag"),
         "masa memoria, centroide de bodega de ALAS como aproximación"),
    ])
    return items, factor


def momentos(items):
    return [sum(masa * xyz[i] for _, masa, xyz, _ in items) for i in range(3)]


def momento_curva(curva, combustible):
    """Interpolación de primeros momentos de combustible, incluido el origen."""
    ix = bisect_left([p["fuel_kg"] for p in curva], combustible)
    if ix == len(curva):
        raise ValueError(f"La curva ALAS no cubre {combustible:.0f} kg de combustible.")
    a, b = curva[max(0, ix-1)], curva[ix]
    f = ((combustible-a["fuel_kg"])/(b["fuel_kg"]-a["fuel_kg"])
         if b["fuel_kg"] > a["fuel_kg"] else 0)
    return [(1-f)*a["fuel_kg"]*a["cg_m"][i] + f*b["fuel_kg"]*b["cg_m"][i] for i in range(3)]


def momento_extremo(tanques, combustible, atras):
    """Llena por orden de estación para acotar x. Empareja depósitos izquierdo y derecho."""
    grupos = {}
    for t in tanques:
        nombre = t["id"].removesuffix("_left").removesuffix("_right")
        grupos.setdefault(nombre, []).append(t)
    def estacion(par):
        return sum(t["usable_capacity_kg"] * t["centroid_m"][0] for t in par) / sum(
            t["usable_capacity_kg"] for t in par)
    faltante = combustible
    m = [0.0, 0.0, 0.0]
    for par in sorted(grupos.values(), key=estacion, reverse=atras):
        capacidad = sum(t["usable_capacity_kg"] for t in par)
        cargado = min(faltante, capacidad)
        fraccion = cargado / capacidad
        for t in par:
            for i, x in enumerate(t["centroid_m"]):
                m[i] += fraccion * t["usable_capacity_kg"] * x
        faltante -= cargado
    if faltante > 1e-6:
        raise ValueError(f"Los tanques geométricos ALAS no admiten {combustible:.0f} kg.")
    return m


def envolvente(cfg, datos, items, z_eje):
    fijo = sum(m for _, m, _, _ in items)
    mf = momentos(items)
    curva, tanques = datos["fuel_cg_curve"], datos["tanks"]
    filas = []
    for fase, masa in (*cfg["masas_kg"].items(), ("Haneda nominal", LLEGADA_HANEDA)):
        combustible = masa - fijo
        if combustible < 0:
            raise ValueError(f"La masa de {fase} quedó por debajo de la masa sin combustible.")
        ms = (
            ("Curva de combustible ALAS", momento_curva(curva, combustible)),
            ("Llenado límite delantero", momento_extremo(tanques, combustible, False)),
            ("Llenado límite trasero", momento_extremo(tanques, combustible, True)),
        )
        for id_, mm in ms:
            x, y, z = [(a+b)/masa for a, b in zip(mf, mm)]
            filas.append(dict(fase=fase, caso=id_, masa_kg=masa, combustible_kg=combustible,
                              x_cg_m=x, y_cg_m=y, z_cg_suelo_m=z+z_eje))
    return filas


def geometria_cad(cad, ala, b):
    """Puntos de contorno CAD, con escala explícita del ala y soportes del 747."""
    acap = cad["acap"]
    puntos = []
    def registrar(id_, tipo, x, y, z):
        puntos.append(dict(id=id_, tipo=tipo, xyz_m=[x,y,z]))

    for s in cad["fuselaje"]["secciones"]:
        x = s["x"]
        if x >= 50:
            # Con alabeo, la parte baja de la sección puede estar fuera del eje.
            for giro in (-5, 0, 5):
                p = min(((z*cos(radians(giro))+y*signo*sin(radians(giro)), y*signo, z)
                         for y,z in s["semicontorno"] for signo in (-1,1)))
                _, y, z = p
                registrar(f"Cola x={x:.2f} m, sección {giro:+}°", "cola", x,y,z)
    x, z = cad["fuselaje"]["punta_cola"]
    registrar("Extremo de fuselaje", "cola", x, 0, z)

    sy = b / acap["envergadura"]
    original = cad["ala"]["secciones"]
    raiz = original[0]["x_ba"]
    cuerda_ref = original[0]["cuerda"]
    sc = ala["root_chord_m"] / cuerda_ref
    for s in original[-4:]:
        x_le = raiz + (s["x_ba"]-raiz)*sy
        x_te = x_le + (s["x_bs"]-s["x_ba"])*sc
        for signo, lado in ((-1,"I"),(1,"D")):
            y = signo*s["estacion"]*sy
            espesor = s["cuerda"]*sc*s["espesor_relativo"]
            registrar(f"Ala {lado}, borde de ataque a y={abs(y):.2f} m", "ala", x_le,y,s["z_ba"])
            registrar(f"Ala {lado}, borde de salida a y={abs(y):.2f} m", "ala", x_te,y,s["z_bs"])
            registrar(f"Ala {lado}, intradós aproximado a y={abs(y):.2f} m", "ala",
                      x_le+0.35*(x_te-x_le),y,0.65*s["z_ba"]+0.35*s["z_bs"]-espesor/2)
    # Góndolas del CAD de referencia. Sus anclajes conservan el emplazamiento
    # longitudinal y vertical del CAD y se escalan en envergadura con el ala.
    for familia, g in cad["gondolas"].items():
        for signo,lado in ((-1,"I"),(1,"D")):
            perfil = list(zip(g["x"],g["r_ext"]))+list(zip(g["cuerpo_x"],g["cuerpo_r"]))
            for i,(x,r) in enumerate(perfil):
                for giro in (-5,0,5):
                    registrar(f"Góndola {familia} {lado}, sección {i}, sector {giro:+}°", "motor",
                              x, signo*g["eje_y"]*sy+r*sin(radians(giro)),
                              g["eje_z"]-r*cos(radians(giro)))
    return puntos


def trasladar_huella(grupos, ac):
    x_a = ac["x_tren_morro"] + ac["dx_morro_tren_ala"]
    por_grupo = {
        "Morro": (ac["x_tren_morro"], 0, 0, ac["separacion_ruedas_morro"]),
        "Ala": (x_a, ac["via_tren_ala"]/2, ac["paso_ejes_principal"], ac["separacion_ruedas_principal"]),
        "Fuselaje": (x_a+ac["dx_tren_ala_fuselaje"], ac["via_tren_fuselaje"]/2,
                     ac["paso_ejes_principal"], ac["separacion_ruedas_principal"]),
    }
    for u in grupos:
        x,y,dx,dy = por_grupo[u["id"]]
        u.update(x_m=x, y_m=y, ejes_x_m=[-dx/2, dx/2] if dx else [0],
                 ruedas_y_m=[-dy/2, dy/2])


def parametros_alas(config):
    """Lee solo las magnitudes escalares de performance del YAML efectivo ALAS."""
    bloque = re.search(r"(?m)^performance:\s*\n((?:[ \t]+[^\n]*\n)+)", config.read_text(encoding="utf8"))
    if not bloque:
        raise ValueError("No se encontró performance en la configuración efectiva de ALAS.")
    p = dict(re.findall(r"(?m)^  ([a-z0-9_]+): ([0-9]+(?:\.[0-9]+)?)\s*$", bloque[1]))
    return {key:float(p[key]) for key in ("cl_max_to", "cl_max_land", "vmc_vstall_factor",
                                         "vr_vmc_factor", "vr_vstall_factor", "v1_vr_factor",
                                         "vtd_vstall_land_factor")}


def velocidades_alas(cfg, p):
    a = cfg["aerodinamica"]
    m = cfg["masas_kg"]
    rho, superficie = a["densidad_kg_m3"], a["superficie_m2"]
    rho_to = a.get("densidad_despegue_kg_m3", rho)
    vsto = sqrt(2*m["despegue"]*G/(rho_to*superficie*p["cl_max_to"]))
    vmc = p["vmc_vstall_factor"]*vsto
    vr = max(p["vr_vmc_factor"]*vmc, p["vr_vstall_factor"]*vsto)
    v1 = max(p["v1_vr_factor"]*vr, vmc)
    vtd = p["vtd_vstall_land_factor"]*sqrt(2*m["aterrizaje"]*G/(rho*superficie*p["cl_max_land"]))
    frenos = cfg["frenos"]
    pesada = max(m["aterrizaje"], frenos["fraccion_aterrizaje_pesado"]*m["despegue"])
    vpesada = vtd*sqrt(pesada/m["aterrizaje"])
    a.update(clmax_to=p["cl_max_to"], clmax_landing=p["cl_max_land"],
             v_rto_tas_m_s=v1, v_toma_tas_m_s=vtd, v_despegue_tas_m_s=vr,
             cabeceo_toma_override_deg=10.2)
    frenos["toma_pesada_m_s"] = vpesada
    return dict(vs_to_m_s=vsto, vmc_m_s=vmc, vr_m_s=vr, v1_m_s=v1,
                vtd_m_s=vtd, vtd_pesada_m_s=vpesada)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geometria", required=True, type=Path)
    parser.add_argument("--alas", type=Path, default=ROOT/"integracion_alas"/"md1_alas"/"design_database.json")
    parser.add_argument("--config-alas", type=Path, default=ROOT/"integracion_alas"/"md1_alas"/"config_efectiva.yml")
    parser.add_argument("--payload-alas", type=Path,
                        default=ROOT/"integracion_alas"/"md1_alas"/"payload_layout.json")
    parser.add_argument("--elevar-celula-m", type=float, default=0,
                        help="Sensibilidad de altura uniforme de toda la célula sobre sus ruedas")
    parser.add_argument("--salida", type=Path)
    parser.add_argument("--caso-zip", type=Path, help="Archivo Mandar_Creador_ALAS.zip")
    parser.add_argument("--factor-crecimiento", type=float)
    parser.add_argument("--desplazar-principal-m", type=float, default=0)
    args = parser.parse_args()
    if not 0 <= args.elevar_celula_m <= 1:
        parser.error("--elevar-celula-m debe estar entre 0 y 1 m")
    cfg = leer_json(ROOT/"datos"/"md1.json")
    catalogo = leer_json(ROOT/"datos"/"catalogo.json")
    ref, cad = leer_json(args.alas), leer_json(args.geometria)
    layout = leer_json(args.payload_alas)
    a, g = cfg["aerodinamica"], cfg["geometria"]
    caso = cargar_caso(args.caso_zip) if args.caso_zip else None
    impl = implantacion(caso) if caso else None
    if args.factor_crecimiento is not None:
        cfg["ruedas"]["factor_crecimiento"] = args.factor_crecimiento
    wings = ref["geometry"]
    a["superficie_m2"] = wings["reference_area_m2"]
    g["envergadura_m"] = wings["reference_span_m"]
    g["longitud_fuselaje_m"] = wings["fuselage_length_m"]
    g["puntos"] = geometria_cad(cad, wings, g["envergadura_m"])
    trasladar_huella(g["grupos"], cad["acap"])
    cfg["nombre"] = "MD-1 · centrado ALAS 1.4.0 y contorno CAD derivado del 747-8I"
    cfg["procedencia"] = ("Masas de diseño de la memoria DCCAVE. Estaciones y capacidades de tanques "
        "estimadas con ALAS 1.4.0 sobre un derivado del 747-8I. Masas FLOPS normalizadas a la OEW "
        "DCCAVE. Huella del CAD/ACAP, contorno de referencia y ala adaptada. CG lateral extremo e "
        "inclinaciones de tierra son hipótesis. Las bahías requieren CAD interior.")
    altura = args.elevar_celula_m
    if altura:
        for p in g["puntos"]:
            p["xyz_m"][2] += altura
        for pata in g["grupos"]:
            pata["longitud_pata_m"] += altura / cos(radians(g["inclinacion_pata_deg"]))
        cfg["nombre"] += f" · sensibilidad +{altura:.2f} m"
        cfg["procedencia"] += " Célula elevada uniformemente como sensibilidad geométrica."
    dx = args.desplazar_principal_m
    if not -2 <= dx <= 2:
        parser.error("--desplazar-principal-m debe estar entre -2 y 2 m")
    if dx:
        cfg = desplazar(cfg, dx)
        a, g = cfg["aerodinamica"], cfg["geometria"]
    cfg["retraccion"].update(grupos={}, obstaculos=[])
    p = parametros_alas(args.config_alas)
    if caso:
        kadw = caso["andrew"]
        a["densidad_despegue_kg_m3"] = densidad_atmosferica(kadw["altitude_m"], kadw["isa_delta_c"])
        # Coeficientes de diseño de la MD-1, capítulo 9 de la memoria.
        p.update(cl_max_to=2.23, cl_max_land=2.66)
        for k in ("vmc_vstall_factor", "vr_vmc_factor", "vr_vstall_factor",
                  "v1_vr_factor", "vtd_vstall_land_factor"):
            p[k] = caso["config"]["performance"][k]
        cfg["nombre"] = "MD-1 · implantación de cabina y equipos del ZIP" + (
            f" · célula elevada {altura:.2f} m" if altura else "")
        cfg["procedencia"] = (
            "Masas, ala e hipersustentación de la memoria DCCAVE. Cabina y equipos del ZIP, "
            "tanques y estructura estimados con ALAS sobre la MD-1. Huella y contorno del CAD de "
            "referencia. Despegue en Andrews a 85,04 m e ISA +15 °C. Mando y alojamientos pendientes."
        )
        cfg["fuente_zip"] = {"archivo": str(args.caso_zip.resolve()), "elevacion_m": altura,
                            "icao_despegue": kadw["icao"], "altitud_m": kadw["altitude_m"],
                            "isa_delta_c": kadw["isa_delta_c"]}
    if dx:
        cfg["nombre"] += f" · principal desplazado {dx:+.2f} m"
        cfg["procedencia"] += " Estaciones principales desplazadas como sensibilidad."
        if caso:
            cfg["fuente_zip"]["desplazamiento_principal_m"] = dx
    velocidades = velocidades_alas(cfg, p)
    modelo = ref["feasibility"]["mass_balance"]
    z_eje_cad = cad["fuselaje"]["z_eje"]
    h_ref = z_eje_cad + altura
    masa_raymer = 12300.0
    fraccion_principal = 0.9
    # Raymer no depende del CG. Se vuelve a insertar la masa y se traduce
    # el centroide del tren en proporción a la masa de las patas desplazadas.
    for _ in range(3):
        items, factor = escalar_oew(ref, layout, masa_raymer, impl, fraccion_principal*dx)
        estados = envolvente(cfg, modelo, items, h_ref)
        for fase in cfg["masas_kg"]:
            extremo = [s["x_cg_m"] for s in estados if s["fase"] == fase]
            cfg["centrado"][fase] = [min(extremo),max(extremo)]
        g["altura_cg_m"] = max(s["z_cg_suelo_m"] for s in estados)
        nominal = next(s for s in estados if s["fase"] == "Haneda nominal" and
                       s["caso"] == "Curva de combustible ALAS")
        cfg["casos_adicionales"] = [dict(id="Llegada Haneda nominal (ALAS)", fase="aterrizaje",
            masa_kg=LLEGADA_HANEDA, x_cg_m=nominal["x_cg_m"], y_cg_m=nominal["y_cg_m"])]
        validar(cfg, catalogo)
        resultado = evaluar(cfg, catalogo)
        nueva = resultado["masa_raymer"]["total_kg"]
        nueva_fraccion = resultado["masa_raymer"]["principal_kg"] / nueva
        if abs(nueva-masa_raymer) < 0.01 and abs((nueva_fraccion-fraccion_principal)*dx) < 1e-5:
            break
        masa_raymer, fraccion_principal = nueva, nueva_fraccion
    else:
        raise ValueError("No convergió el cierre de masa y centrado del tren.")

    sufijo = f"_elevado_{altura:g}m" if altura else ""
    base = "md1_zip" if caso else "md1_alas"
    if args.factor_crecimiento is not None:
        sufijo += f"_crecimiento_{args.factor_crecimiento:g}"
    if dx:
        sufijo += f"_x_{dx:+g}m"
    out = resolver_local(args.salida or f"resultados/{base}{sufijo}")
    if caso:
        filas_rotacion = rotacion(cfg, modelo, caso, cad, estados, resultado)
        resultado["rotacion_preliminar"] = {
            "estado": "estimación condicionada",
            "min_margen_inicio_nm": min(x["margen_inicio_nm"] for x in filas_rotacion),
            "max_margen_inicio_nm": max(x["margen_inicio_nm"] for x in filas_rotacion),
            "min_margen_5_deg_s2_nm": min(x["margen_5_deg_s2_nm"] for x in filas_rotacion),
            "max_margen_5_deg_s2_nm": max(x["margen_5_deg_s2_nm"] for x in filas_rotacion),
        }
    exportar(resultado,out)
    if caso:
        guardar_csv(out/"rotacion_preliminar.csv", filas_rotacion)
    entrada = json.dumps(cfg,ensure_ascii=False,indent=2)
    guardar_texto(out/"entrada_dimensionado.json", entrada)
    if not altura and not dx and args.factor_crecimiento is None:
        guardar_texto(resolver_local(f"datos/{base}.json"), entrada)
    guardar_csv(out/"distribucion_masas.csv",[
        dict(componente=n,masa_kg=m,x_m=p[0],y_m=p[1],z_suelo_m=p[2]+h_ref,procedencia=s)
        for n,m,p,s in items])
    guardar_csv(out/"estados_centrado.csv", estados)
    guardar_csv(out/"tanques_alas.csv",[
        dict(id=t["id"],capacidad_util_kg=t["usable_capacity_kg"],prioridad=t["burn_priority"],
             x_m=t["centroid_m"][0],y_m=t["centroid_m"][1],z_suelo_m=t["centroid_m"][2]+h_ref)
        for t in modelo["tanks"]])
    trazas = dict(geometria_fuente=str(args.geometria.resolve()), salida_alas=str(args.alas.resolve()),
        config_alas=str(args.config_alas.resolve()), carga_alas=str(args.payload_alas.resolve()),
        z_eje_cad_m=z_eje_cad, incremento_altura_m=altura,
        factor_escalado_componentes_oew=factor, velocidades_segun_factores_alas=velocidades,
        oew_modelo_alas_kg=next(s["mass_kg"] for s in modelo["states"] if s["state"]=="operating empty"),
        carga_modelo_alas_kg=ref["weights"]["component_masses_kg"]["Payload"],
        masa_zfw_modelo_alas_kg=ref["feasibility"]["fuel_loading"]["zero_fuel_mass_kg"],
        masa_analizada_modelo_alas_kg=wings["analysis_loaded_takeoff_mass_kg"],
        combustible_util_alas_kg=modelo["usable_capacity_kg"], oew_memoria_kg=OEW_MD1,
        zfw_memoria_kg=OEW_MD1+CARGA_PAGO, masa_tren_kg=nueva,
        incertidumbres=["Pasajeros y bodega en estaciones de la cabina conceptual ALAS. Estaciones de equipos de misión y tripulación aproximadas.",
        "Extremos de llenado son cotas físicas de depósitos simétricos, pendientes de reglas operativas.",
        "Cotas externas CAD de referencia. Extremos laterales de CG e inclinaciones en tierra de ejemplo.",
        "Se usan factores de velocidad ALAS e ISA a nivel de mar. El momento de rotación queda pendiente."])
    if caso:
        trazas["fuente_zip"] = cfg["fuente_zip"]
        trazas["incertidumbres"] = [
            "Tripulación de relevo y puertas asignada según el recuento RF-02. "
            "Cota Z de blindaje y distribución por área de los equipos presidenciales estimadas.",
            "El orden de consumo de tanques y los CG laterales extremos requieren definición operativa.",
            "El plano exterior del 747 se usa como contorno de referencia. Pozos y anclajes pendientes.",
            "Rotación calculada por sensibilidad. Faltan C_m con flaps, autoridad real del elevador "
            "y empuje instalado para confirmar el margen."
        ]
    guardar_texto(out/"trazabilidad_alas.json",json.dumps(trazas,ensure_ascii=False,indent=2))
    print(f"Integración ALAS completada. Masa de tren {nueva/1000:.2f} t.")
    print(out/"informe.html")


if __name__ == "__main__":
    main()

