"""Predimensionado conceptual de un tren triciclo con bogies múltiples."""
import argparse
from copy import deepcopy
from itertools import product
import json
from math import isfinite
from pathlib import Path
import sys

from dimensionado import (G, amortiguadores, casos_carga, envolvente_por_pata, estructura,
                           frenos, masa_raymer, pavimento, seleccionar_ruedas, velocidades)
from geometria import apoyos, geometria, retraccion
from informes import exportar, guardar_csv

ROOT = Path(__file__).resolve().parent
CASOS = {"md1-final": "md1_final.json", "md1": "md1.json", "747": "boeing_747_8i.json"}


def leer_json(path):
    def constante(value):
        raise ValueError("Constante JSON no admitida: " + value)
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=constante)


def resolver_local(path):
    """Resuelve las salidas dentro del directorio del programa."""
    path = Path(path)
    resuelto = (ROOT / path).resolve()
    if not resuelto.is_relative_to(ROOT):
        raise ValueError("La salida debe estar dentro de la carpeta del programa.")
    return resuelto


def validar(c, catalogo):
    def positivos(datos, claves):
        for k in claves.split():
            n = datos[k]
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not isfinite(n) or n <= 0:
                raise ValueError(f"{k} debe ser un número positivo y finito.")

    def fracciones(datos, claves):
        for k in claves.split():
            if not 0 <= datos[k] <= 1:
                raise ValueError(f"{k} debe estar entre 0 y 1.")

    if not isinstance(c, dict) or not isinstance(catalogo, list):
        raise ValueError("Se requiere un objeto JSON de caso y una lista JSON de neumáticos.")
    m = c["masas_kg"]
    positivos(m, "rampa despegue aterrizaje")
    if not m["rampa"] >= m["despegue"] >= m["aterrizaje"]:
        raise ValueError("Debe cumplirse rampa ≥ despegue ≥ aterrizaje.")
    g = c["geometria"]
    positivos(g, "longitud_fuselaje_m envergadura_m altura_cg_m tipback_min_deg overturn_max_deg")
    fracciones(g, "fraccion_compresion_estatica fraccion_morro_min fraccion_morro_max")
    if not 0 <= g["inclinacion_pata_deg"] <= 10:
        raise ValueError("inclinacion_pata_deg debe estar entre 0° y 10° hacia atrás.")
    if not 0 < g["fraccion_morro_min"] < g["fraccion_morro_max"] < 1:
        raise ValueError("Intervalo de fracción en morro no válido.")
    if len(g["grupos"]) < 2 or len(g["grupos"]) > 5:
        raise ValueError("Se necesitan de dos a cinco grupos de patas.")
    ids = [u["id"] for u in g["grupos"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Cada grupo de patas requiere un ID único.")
    for u in g["grupos"]:
        positivos(u, "x_m rigidez_rel longitud_pata_m")
        if not 0 <= u["y_m"] < g["envergadura_m"]/2:
            raise ValueError("y_m define la distancia positiva al eje para grupos simétricos.")
        if not u["ejes_x_m"] or not u["ruedas_y_m"] or u["clase"] not in ("morro", "principal"):
            raise ValueError(f"Geometría de ruedas incompleta o clase inválida en {u['id']}.")
        for k in ("ejes_x_m", "ruedas_y_m"):
            v = u[k]
            if len(set(v)) != len(v) or abs(sum(v)) > 1e-8:
                raise ValueError(f"{k} de {u['id']} debe tener offsets únicos de media cero.")

    morro = [u for u in g["grupos"] if u["clase"] == "morro"]
    principales = [u for u in g["grupos"] if u["clase"] == "principal"]
    if len(morro) != 1 or morro[0]["y_m"] != 0 or morro[0]["frenada"]:
        raise ValueError("Se requiere una pata de morro centrada y sin freno.")
    if not principales or min(u["x_m"] for u in principales) <= morro[0]["x_m"]:
        raise ValueError("Los principales deben situarse detrás del morro.")
    if not any(u["y_m"] > 0 for u in principales):
        raise ValueError("Se requiere separación lateral de las patas principales.")
    if not all(u["frenada"] for u in principales):
        raise ValueError("Este modelo de reparto supone frenado en todas las patas principales.")
    if not any(p["tipo"] == "cola" for p in g["puntos"]):
        raise ValueError("Introduzca al menos un punto de cola a comprobar.")
    for p in g["puntos"]:
        if len(p["xyz_m"]) != 3 or p["tipo"] not in g["holguras_min_m"]:
            raise ValueError("Punto de holgura no válido.")
    cen = c["centrado"]
    for fase in (*m, "y_extremos_m"):
        if len(cen[fase]) != 2 or cen[fase][0] > cen[fase][1]:
            raise ValueError(f"Se requieren extremos ordenados de CG para {fase}.")

    a = c["aerodinamica"]
    positivos(a, "densidad_kg_m3 superficie_m2 clmax_landing clmax_to pendiente_cl_deg factor_v_toma factor_v_rto factor_v_despegue")
    if "densidad_despegue_kg_m3" in a:
        positivos(a, "densidad_despegue_kg_m3")
    fracciones(a, "lift_fraccion_rotacion")
    for k in ("v_toma_tas_m_s", "v_rto_tas_m_s", "v_despegue_tas_m_s"):
        if a[k] is not None:
            positivos(a, k)
    b = c["frenos"]
    positivos(b, "cp_j_kg_k delta_t_k densidad_material_kg_m3 largo_stack_m toma_pesada_m_s factor_desigualdad utilizacion_termica")
    fracciones(b, "credito_aterrizaje credito_aterrizaje_pesado credito_rto fraccion_aterrizaje_pesado utilizacion_termica fraccion_volumen_stack fraccion_radio_interior")
    if type(b["frenos_inoperativos"]) is not int or b["frenos_inoperativos"] < 0:
        raise ValueError("frenos_inoperativos debe ser un entero no negativo.")
    o = c["amortiguadores"]
    positivos(o, "eficiencia_oleo eficiencia_rueda factor_reaccion_limite factor_reaccion_reserva carrera_min_m presion_tema7_psi presion_pico_psi exponente_gas relacion_carrera_morro factor_asimetria_local")
    fracciones(o, "eficiencia_oleo eficiencia_rueda lift_limite lift_reserva")
    if not o["relacion_gas_comp_est"] > 1 or g["fraccion_compresion_estatica"] >= 1:
        raise ValueError("Se requiere presión comprimida superior y carrera disponible tras estática.")
    e = c["estructura"]
    positivos(e, "factor_ultimo modulo_young_pa admisible_ultimo_pa fraccion_brazo_libre factor_longitud_pandeo paso_pared_m")
    if type(e["incrementos_pared"]) is not int or not 0 <= e["incrementos_pared"] <= 500:
        raise ValueError("incrementos_pared debe estar entre 0 y 500.")
    r = c["retraccion"]
    if type(r["pasos"]) is not int or not 8 <= r["pasos"] <= 720:
        raise ValueError("pasos de retracción debe ser un entero entre 8 y 720.")
    if not set(r["grupos"]) <= set(ids):
        raise ValueError("Hay grupos de retracción que no aparecen en la geometría.")
    for grupo in r["grupos"].values():
        eje = grupo["eje"]
        if len(eje) != 3 or sum(v*v for v in eje) == 0:
            raise ValueError("El eje de giro de retracción requiere un vector 3D no nulo.")
        caja = grupo.get("caja_bahia_m")
        if caja and (len(caja) != 2 or any(len(fila) != 3 for fila in caja)
                     or any(d <= 0 for d in caja[1])):
            raise ValueError("La bahía requiere centro XYZ y tres dimensiones positivas.")
    if len({j["id"] for j in catalogo}) != len(catalogo):
        raise ValueError("El catálogo contiene referencias duplicadas.")
    for t in catalogo:
        positivos(t, "carga_lb velocidad_mph presion_psi diametro_max_in ancho_max_in radio_cargado_in diametro_nominal_in llanta_in")
        if t["radio_cargado_in"] >= t["diametro_nominal_in"]/2:
            raise ValueError(f"Radio cargado fuera de rango en {t['id']}.")
    reg = c["ruedas"]
    positivos(reg, "factor_crecimiento factor_superficie")
    if "crecimiento_objetivo" in reg:
        positivos(reg, "crecimiento_objetivo")
    for clase in ("morro", "principal"):
        try:
            faltantes = set(reg[clase]["candidatos"]) - {j["id"] for j in catalogo}
        except TypeError as exc:
            raise ValueError("Indique una lista de referencias de neumáticos.") from exc
        if faltantes or not reg[clase]["candidatos"]:
            raise ValueError(f"Candidatos de {clase} vacíos o ausentes del catálogo: {sorted(faltantes)}.")
        if reg[clase]["presion_operativa_psi"] is not None:
            positivos(reg[clase], "presion_operativa_psi")


def construir_casos(c):
    casos = []
    centro = c["centrado"]
    for fase in ("rampa", "despegue", "aterrizaje"):
        for (extremo, x), y in product(zip(("CG delantero", "CG trasero"), centro[fase]),
                                      sorted(set(centro["y_extremos_m"]))):
            nombre = f"{fase.capitalize()} / {extremo}" + (f" / y={y:+.2f} m" if y else "")
            casos.append(dict(id=nombre, fase=fase, masa_kg=c["masas_kg"][fase],
                              x_cg_m=x, y_cg_m=y))
    for caso in c.get("casos_adicionales", []):
        if caso["fase"] not in c["masas_kg"] or not 0 < caso["masa_kg"] <= c["masas_kg"][caso["fase"]]:
            raise ValueError(f"Masa o fase inválida en {caso['id']}.")
        casos.append(caso)
    if len({x["id"] for x in casos}) != len(casos):
        raise ValueError("Los casos de carga deben tener un ID único.")
    return casos


def contrastar(c, unidades, cargas):
    if not c.get("contraste_acap_kg"):
        return []
    nombre = next(u["nombre"] for u in unidades if u["clase"] == "morro")
    principales = [u["nombre"] for u in unidades if u["clase"] == "principal"]
    rampa = [r for r in cargas if r["caso"].startswith("Rampa /") and r["equilibrio"]]

    def morro(tipo):
        return max(r["cargas"][nombre]["vertical_n"]/G for r in rampa if r["tipo"] == tipo)

    def principal(tipo, clave):
        return max(sum(r["cargas"][n][clave] for n in principales)/len(principales)/G
                   for r in rampa if r["tipo"] == tipo)

    tipo_sostenido = "Frenado sostenido 10 ft/s² (ACAP)"
    reales = dict(morro_estatico=morro("Estática"), morro_frenando=morro(tipo_sostenido),
                  principal_estatico_por_pata=principal("Estática", "vertical_n"),
                  arrastre_sostenido_por_pata=principal(tipo_sostenido, "longitudinal_n"),
                  arrastre_instantaneo_por_pata=principal("Frenado instantáneo (vertical estática)",
                                                         "longitudinal_n"))
    filas = []
    for k, calculado in reales.items():
        publicado = c["contraste_acap_kg"][k]
        filas.append(dict(magnitud=k, calculado_kg_equivalentes=calculado,
                          acap_kg_equivalentes=publicado,
                          diferencia_pct=100*(calculado/publicado-1)))
    return filas


def evaluar(c, catalogo):
    unidades = apoyos(c["geometria"])
    masas = c["masas_kg"]
    casos = construir_casos(c)
    cargas = casos_carga(c, unidades, casos)
    if any(not r["equilibrio"] and r["tipo"] == "Estática" for r in cargas):
        fallos = [r["caso"] for r in cargas if not r["equilibrio"] and r["tipo"] == "Estática"]
        raise ValueError("Los casos estáticos quedan fuera de los apoyos: " + ", ".join(fallos))
    env = envolvente_por_pata(unidades, cargas)
    v = velocidades(c, masas)
    b = frenos(c, unidades, masas, v)
    ruedas = seleccionar_ruedas(c, unidades, cargas, catalogo, v, b)
    o = amortiguadores(c, unidades, masas, env, ruedas)
    geo = geometria(c, unidades, casos, o)
    es = estructura(c, unidades, cargas, o)
    retr = retraccion(c, unidades, {k: r["modelo_geometrico"] for k, r in ruedas.items()})
    p = pavimento(c, ruedas, masas)
    peso = masa_raymer(c, unidades, masas, v)
    contraste = contrastar(c, unidades, cargas)
    r = dict(nombre=c["nombre"], procedencia=c["procedencia"], entradas=c, unidades=unidades,
             casos_cg=casos, cargas=cargas, envolvente=env, velocidades=v, ruedas=ruedas, frenos=b,
             amortiguadores=o, geometria=geo, estructura=es, retraccion=retr,
             masa_raymer=peso, pavimento=p, contraste_acap=contraste)
    r["verificaciones"] = verificaciones(r)
    return r


def verificaciones(r):
    c = r["entradas"]
    g = c["geometria"]
    geom = r["geometria"]
    morro = next(u["nombre"] for u in r["unidades"] if u["clase"] == "morro")
    estaticas = [x for x in r["cargas"] if x["tipo"] == "Estática"]
    fracciones = [x["cargas"][morro]["vertical_n"]/(G*x["masa_kg"]) for x in estaticas]
    filas = []

    def poner(prueba, valor, limite, margen, unidad, categoria="principal"):
        estado = "pendiente" if margen is None else ("cumple" if margen >= -1e-8 else "revisar")
        filas.append(dict(prueba=prueba, valor=valor, limite=limite, margen=margen, unidad=unidad,
                          estado=estado, categoria=categoria))

    fmin, fmax = min(fracciones), max(fracciones)
    poner("Carga de morro mínima", fmin*100, g["fraccion_morro_min"]*100,
          (fmin-g["fraccion_morro_min"])*100, "% del peso")
    poner("Carga de morro máxima", fmax*100, g["fraccion_morro_max"]*100,
          (g["fraccion_morro_max"]-fmax)*100, "% del peso")
    low, high = g["fraccion_morro_objetivo"]
    poner("Extremo inferior preferente morro", fmin*100, low*100, (fmin-low)*100, "%", "orientativo")
    poner("Extremo superior preferente morro", fmax*100, high*100, (high-fmax)*100, "%", "orientativo")
    est = geom["estabilidad"]
    over, tip = max(x["overturn_deg"] for x in est), min(x["tipback_deg"] for x in est)
    poner("Overturn lateral", over, g["overturn_max_deg"], g["overturn_max_deg"]-over, "°")
    poner("Tipback longitudinal", tip, geom["tipback_min_requerido_deg"],
          tip-geom["tipback_min_requerido_deg"], "°")
    apoyo = min(x["margen_giro_m"] for x in est)
    poner("Margen del apoyo en giro", apoyo, 0, apoyo, "m")
    fallos = sum(not x["equilibrio"] for x in r["cargas"])
    poner("Casos sin equilibrio vertical", fallos, 0, -fallos, "casos")
    for tipo in sorted({h["tipo"] for h in geom["holguras"]}):
        peor = min((h for h in geom["holguras"] if h["tipo"] == tipo), key=lambda h: h["margen_m"])
        poner("Holgura " + tipo, peor["holgura_m"], peor["minimo_m"], peor["margen_m"], "m")
    mom = geom["momento_disponible_nm"]
    requerido = geom["momento_necesario"]["necesario_nm"] / 1e6
    poner("Momento de rotación disponible", mom/1e6 if mom is not None else None, requerido,
          mom/1e6-requerido if mom is not None else None, "MN·m")
    for clase, datos in r["ruedas"].items():
        t = datos["candidato"]
        poner("Neumático " + clase + " apto en catálogo", int(t is not None), 1, 0 if t else -1, "sí=1")
        objetivo = c["ruedas"].get("crecimiento_objetivo")
        if objetivo is not None:
            valor = datos["factor_crecimiento_nominal_maximo"]
            poner("Reserva de crecimiento preferente " + clase,
                  100 * (valor - 1) if valor is not None else None, 100 * (objetivo - 1),
                  100 * (valor - objetivo) if valor is not None else None, "%", "orientativo")
        if t and t["presion_inferior_nominal"]:
            poner("Capacidad de carga a presión operativa " + clase, None, None, None, "")
    for clase, datos in r["amortiguadores"].items():
        p = datos["p_gas_comprimido_pa"]/1e6
        pmax = datos["p_limite_pa"]/1e6
        poner("Presión gas comprimido " + clase, p, pmax, pmax-p, "MPa")
        s = r["estructura"][clase]["utilizacion_max"]
        poner("Utilización resistente " + clase, s, 1, 1-s, "adimensional")
    for f in r["amortiguadores"]["principal"]["impacto"]:
        e = f["capacidad_aproximada_j"]/1e6
        req = f["energia_total_j"]/1e6
        poner(f["caso"], e, req, e-req, "MJ")
    req = r["frenos"]["energia_requerida_por_freno_j"]/1e6
    cap = r["frenos"]["energia_freno_catalogo_j"]
    poner("Capacidad declarada de cada freno", cap/1e6 if cap is not None else None, req,
          cap/1e6-req if cap is not None else None, "MJ")
    ret = r["retraccion"]
    fichas = {e["pata"]: e for e in ret["unidades"]}
    for u in r["unidades"]:
        f = fichas.get(u["nombre"], {})
        m = f.get("margen_bahia_m")
        poner("Alojamiento " + u["nombre"], m, 0, m, "m")
    m = min((x["margen_m"] for x in ret["interferencias_pares"]), default=None)
    poner("Separación entre trenes durante la retracción", m, 0, m, "m")
    m = min((x["margen_obstaculos_m"] for x in ret["unidades"]
             if x["margen_obstaculos_m"] is not None), default=None)
    poner("Separación respecto a obstáculos introducidos", m, 0, m, "m")
    p = r["pavimento"]
    poner("Pavimento ACR/PCR", p["acr"], p["pcr"], p["margen_acr_pcr"], "")
    poner("Presión publicada del pavimento", None if p["margen_presion_mpa"] is None else
          p["presion_limite_mpa"]-p["margen_presion_mpa"], p["presion_limite_mpa"],
          p["margen_presion_mpa"], "MPa")
    return filas


def desplazar(c, delta):
    c = deepcopy(c)
    for g in c["geometria"]["grupos"]:
        if g["clase"] == "principal":
            g["x_m"] += delta
    if delta:
        c.pop("contraste_acap_kg", None)
        c["pavimento"]["acr_aplicable"] = None
    return c


def explorar(cfg, catalogo, valores):
    inicio, fin, paso = valores
    if not all(isfinite(x) for x in valores) or not 0 < paso or fin < inicio:
        raise ValueError("Exploración: indique MIN ≤ MAX y PASO positivo.")
    n = int((fin-inicio)/paso + 1e-9) + 1
    if n > 201:
        raise ValueError("El barrido admite hasta 201 posiciones.")
    filas = []
    for i in range(n):
        dx = round(inicio+i*paso, 10)
        c = desplazar(cfg, dx)
        try:
            validar(c, catalogo)
            r = evaluar(c, catalogo)
        except ValueError as exc:
            filas.append(dict(dx_m=dx, revisiones=None, pendientes=None, masa_tren_kg=None,
                              fraccion_morro_min_pct=None, pruebas_por_revisar=str(exc)))
            continue
        v = r["verificaciones"]
        fallan = [x["prueba"] for x in v if x["estado"] == "revisar" and x["categoria"] == "principal"]
        filas.append(dict(dx_m=dx, revisiones=len(fallan),
                          pendientes=sum(x["estado"] == "pendiente" for x in v),
                          masa_tren_kg=r["masa_raymer"]["total_kg"],
                          fraccion_morro_min_pct=v[0]["valor"],
                          pruebas_por_revisar=" | ".join(fallan)))
    return filas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    origen = parser.add_mutually_exclusive_group()
    origen.add_argument("--caso", choices=CASOS, default="md1-final")
    origen.add_argument("--entrada", type=Path, help="JSON de entrada propio")
    parser.add_argument("--catalogo", type=Path, default=ROOT/"datos"/"catalogo.json")
    parser.add_argument("--salida", type=Path, help="Subcarpeta de resultados dentro del programa")
    parser.add_argument("--desplazar-principal", type=float, default=0, metavar="DX_M")
    parser.add_argument("--factor-crecimiento", type=float, metavar="FACTOR",
                        help="Sobrescribe el margen de crecimiento para la selección de neumáticos")
    parser.add_argument("--explorar", type=float, nargs=3, metavar=("MIN", "MAX", "PASO"),
                        help="Genera un barrido de posiciones longitudinales en CSV")
    args = parser.parse_args()
    try:
        entrada = args.entrada or ROOT/"datos"/CASOS[args.caso]
        c = leer_json(entrada)
        cat = leer_json(args.catalogo)
        if not isfinite(args.desplazar_principal):
            raise ValueError("El desplazamiento debe ser finito.")
        c = desplazar(c, args.desplazar_principal)
        if args.factor_crecimiento is not None:
            c["ruedas"]["factor_crecimiento"] = args.factor_crecimiento
        validar(c, cat)
        nombre = entrada.stem if args.entrada else args.caso
        carpeta = resolver_local(args.salida or Path("resultados")/nombre)
        resultado = evaluar(c, cat)
        barrido = explorar(c, cat, args.explorar) if args.explorar else None
        exportar(resultado, carpeta)
        if barrido is not None:
            guardar_csv(carpeta/"barrido_posicion.csv", barrido)
        verificaciones_principales = [v for v in resultado["verificaciones"] if v["categoria"] == "principal"]
        print(resultado["nombre"])
        for estado in ("cumple", "revisar", "pendiente"):
            print(f"  {estado.capitalize()}: {sum(v['estado'] == estado for v in verificaciones_principales)}")
        print(f"  Masa estimada del tren: {resultado['masa_raymer']['total_kg']/1000:.2f} t")
        print("  Informe: " + str(carpeta/"informe.html"))
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        print(f"Error de entrada o cálculo: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
