"""Equilibrio de apoyos, holguras y cinemática. Convención x atrás, y derecha, z arriba."""
from itertools import combinations, product
from math import atan2, cos, degrees, hypot, radians, sin, sqrt


def apoyos(g):
    """Contacto medio de cada pata y centros de los contactos individuales."""
    unidades = []
    for grupo in g["grupos"]:
        lados = [(1, "")] if grupo["y_m"] == 0 else [(1, " D"), (-1, " I")]
        for signo, sufijo in lados:
            x = grupo["x_m"]
            y = signo * grupo["y_m"]
            ruedas = [
                (x + dx, y + dy)
                for dx, dy in product(grupo["ejes_x_m"], grupo["ruedas_y_m"])
            ]
            unidades.append(dict(grupo, nombre=grupo["id"] + sufijo, y_m=y, ruedas=ruedas,
                                 signo=signo))
    return unidades


def resolver_3(matriz, vector):
    """Eliminación con pivoteo parcial para una matriz 3 × 3."""
    filas = [row[:] + [rhs] for row, rhs in zip(matriz, vector)]
    for i in range(3):
        pivote = max(range(i, 3), key=lambda j: abs(filas[j][i]))
        if abs(filas[pivote][i]) < 1e-12:
            raise ValueError("Los apoyos activos no permiten cerrar el equilibrio.")
        filas[i], filas[pivote] = filas[pivote], filas[i]
        filas[i] = [v / filas[i][i] for v in filas[i]]
        for j in range(3):
            if j != i:
                factor = filas[j][i]
                filas[j] = [v - factor * w for v, w in zip(filas[j], filas[i])]
    return [row[-1] for row in filas]


def reacciones(unidades, peso, x, y, altura=0, nx=0, ny=0, nz=1):
    """Resortes verticales unilaterales sobre pista plana. nx positivo al frenar."""
    escala = max(1, max(hypot(u["x_m"] - x, u["y_m"] - y) for u in unidades))
    vectores = [(1, (u["x_m"] - x) / escala, (u["y_m"] - y) / escala)
                for u in unidades]
    objetivo = [nz, -nx * altura / escala, ny * altura / escala]
    # Con varios apoyos redundantes, si se descarga una pata se prueban los
    # subconjuntos y se exige que el plano tampoco penetre bajo patas inactivas.
    todos = tuple(range(len(unidades)))
    mascaras = [todos]
    for n in range(len(unidades) - 1, 2, -1):
        mascaras.extend(combinations(todos, n))
    for activos in mascaras:
        matriz = [[sum(unidades[k]["rigidez_rel"] * vectores[k][i] * vectores[k][j]
                       for k in activos) for j in range(3)] for i in range(3)]
        try:
            plano = resolver_3(matriz, objetivo)
        except ValueError:
            continue
        cargas = [sum(a * b for a, b in zip(v, plano)) * u["rigidez_rel"]
                  for v, u in zip(vectores, unidades)]
        if all(c >= -1e-8 if i in activos else c <= 1e-8 for i, c in enumerate(cargas)):
            return {u["nombre"]: peso * max(0, c) for u, c in zip(unidades, cargas)}
    return None


def casco(puntos):
    def cruz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def cadena(p):
        salida = []
        for q in p:
            while len(salida) >= 2 and cruz(salida[-2], salida[-1], q) <= 0:
                salida.pop()
            salida.append(q)
        return salida[:-1]

    orden = sorted(set(puntos))
    return cadena(orden) + cadena(reversed(orden))


def distancia_interior(poligono, x, y):
    return min(((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]))
               / hypot(b[0] - a[0], b[1] - a[1])
               for a, b in zip(poligono, poligono[1:] + poligono[:1]))


def geometria(cfg, unidades, casos, oleo):
    g = cfg["geometria"]
    a = cfg["aerodinamica"]
    principal = [u for u in unidades if u["clase"] == "principal"]
    frente = [u for u in unidades if u["clase"] == "morro"]
    ruedas_principales = [p for u in principal for p in u["ruedas"]]
    punta_apoyo = max(x for x, _ in ruedas_principales)
    pivote_anterior = min(u["x_m"] for u in principal)
    poligono = casco([p for u in unidades for p in u["ruedas"]])
    h = g["altura_cg_m"]
    holguras = []
    cola = [p for p in g["puntos"] if p["tipo"] == "cola"]
    angulo_90cl = a["alpha_cero_deg"] + 0.90 * a["clmax_landing"] / a["pendiente_cl_deg"]
    cabeceo_td = a.get("cabeceo_toma_override_deg", angulo_90cl + a["gamma_contacto_deg"])
    cambios = {}
    for clase, modelo in oleo.items():
        carrera = modelo["carrera_m"] * cos(radians(g["inclinacion_pata_deg"]))
        cambios[clase] = (carrera * g["fraccion_compresion_estatica"],
                         carrera * (1 - g["fraccion_compresion_estatica"]) +
                         g["compresion_extra_neumatico_m"])
    alzado_n, bajada_n = cambios["morro"]
    alzado_m, bajada_m = cambios["principal"]
    x_n = min(u["x_m"] for u in frente)
    pitch_freno = -degrees(atan2(alzado_m + bajada_n, punta_apoyo - x_n))
    z_colas = [p["xyz_m"][2] for p in cola]
    if not z_colas or not ruedas_principales:
        raise ValueError("La geometría requiere al menos un punto de cola y apoyos principales.")
    theta_est = min(degrees(atan2(p["xyz_m"][2], p["xyz_m"][0] - punta_apoyo)) for p in cola)
    theta_ext = min(degrees(atan2(p["xyz_m"][2] + alzado_m, p["xyz_m"][0] - punta_apoyo))
                    for p in cola)

    def z_rotado(p, pitch, roll):
        x, y, z = p
        t, r = radians(pitch), radians(roll)
        return (-x * sin(t) + z * cos(t)) * cos(r) + y * sin(r)

    poses = [
        ("Rotación, tren principal estático", a["cabeceo_rotacion_deg"], 0,
         [(x, y, 0) for x, y in ruedas_principales]),
        ("Toma, alabeo +5° y compresión", cabeceo_td, 5,
         [(x, y, bajada_m) for x, y in ruedas_principales]),
        ("Toma, alabeo −5° y compresión", cabeceo_td, -5,
         [(x, y, bajada_m) for x, y in ruedas_principales]),
        ("Frenada, morro comprimido y principal extendido", pitch_freno, 0,
         [(x_n, 0, bajada_n), (punta_apoyo, 0, -alzado_m)]),
    ]
    for nombre, pitch, roll, contactos in poses:
        suelo = min(z_rotado(p, pitch, roll) for p in contactos)
        for p in g["puntos"]:
            minimo = g["holguras_min_m"][p["tipo"]]
            real = z_rotado(p["xyz_m"], pitch, roll) - suelo
            holguras.append(dict(pose=nombre, punto=p["id"], tipo=p["tipo"], cabeceo_deg=pitch,
                                 alabeo_deg=roll, holgura_m=real, minimo_m=minimo,
                                 margen_m=real - minimo))

    estabilidad = []
    for c in casos:
        x, y = c["x_cg_m"], c["y_cg_m"]
        d = distancia_interior(poligono, x, y)
        # En giro se excluye la arista trasera: cabeceo evaluado por separado.
        lados = [(p, q) for p, q in zip(poligono, poligono[1:] + poligono[:1:])
                 if p[0] != q[0] or p[0] not in (x_n, punta_apoyo)]
        d_lat = min(((q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0]))
                    / hypot(q[0] - p[0], q[1] - p[1]) for p, q in lados)
        tipback = degrees(atan2(punta_apoyo - x, h + alzado_m))
        giro = g["aceleracion_giro_g"]
        estabilidad.append(dict(caso=c["id"], apoyo_interior_m=d,
                                overturn_deg=degrees(atan2(h, d_lat)),
                                aceleracion_vuelco_g=d_lat / h, tipback_deg=tipback,
                                margen_giro_m=min(distancia_interior(poligono, x, y + s * h * giro)
                                                  for s in (-1, 1))))

    momentos = []
    for c in casos:
        if c["fase"] == "despegue":
            for apoyo in (pivote_anterior, punta_apoyo):
                # Resultante del ala aproximada por el CG. El momento neto
                # disponible es una entrada de rotación con el tren apoyado.
                brazo = apoyo - c["x_cg_m"]
                necesario = c["masa_kg"] * 9.80665 * (1 - a["lift_fraccion_rotacion"]) * brazo
                momentos.append(dict(caso=c["id"], pivote_m=apoyo, necesario_nm=necesario))
    return dict(paso_m=sum(u["x_m"] for u in principal) / len(principal) - x_n,
                via_centros_m=2 * max(abs(u["y_m"]) for u in principal),
                anchura_contactos_m=2 * max(abs(y) for x, y in ruedas_principales),
                poligono=poligono, alpha_90_cl_deg=angulo_90cl, pitch_toma_deg=cabeceo_td,
                tailstrike_estatico_deg=theta_est, tailstrike_extendido_deg=theta_ext,
                tipback_min_requerido_deg=max(theta_ext, g["tipback_min_deg"]),
                pitch_frenada_deg=pitch_freno, holguras=holguras, estabilidad=estabilidad,
                momento_necesario=max(momentos, key=lambda rec: rec["necesario_nm"]),
                momento_disponible_nm=a["momento_rotacion_disponible_nm"])


def rodar(v, eje, angulo):
    """Rotación de Rodrigues. El eje recibido es unitario."""
    ax, ay, az = eje
    x, y, z = v
    coseno, seno = cos(angulo), sin(angulo)
    cruz = (ay*z - az*y, az*x - ax*z, ax*y - ay*x)
    producto = sum(a * b for a, b in zip(eje, v))
    return tuple(coseno * p + seno * q + (1 - coseno) * producto * a
                 for p, q, a in zip(v, cruz, eje))


def envolver(cajas):
    return ([min(c[0][i] for c in cajas) for i in range(3)],
            [max(c[1][i] for c in cajas) for i in range(3)])


def separacion(a, b):
    """Separación firmada sobre el eje más favorable entre dos AABB."""
    return max(max(lo_a - hi_b, lo_b - hi_a)
               for lo_a, hi_a, lo_b, hi_b in zip(a[0], a[1], b[0], b[1]))


def retraccion(cfg, unidades, modelos):
    ajustes = cfg["retraccion"]
    series = {}
    fichas = []
    for u in unidades:
        datos = ajustes["grupos"].get(u["id"])
        t = modelos[u["clase"]]
        if datos is None or t is None:
            continue
        signo = u["signo"]
        pivote = (u["x_m"] + datos["bisagra_dx_m"], u["y_m"] + signo * datos["bisagra_dy_m"],
                  datos["bisagra_z_m"])
        axis = datos["eje"]
        modulo = sqrt(sum(v*v for v in axis))
        eje = tuple(v / modulo for v in axis)
        angulo = datos["angulo_deg"] * (signo if datos["espejar_angulo"] else 1)
        d, w = t["dia_max_m"] * 1.03, t["ancho_max_m"] * 1.04
        holgura = 0.05 * w + ajustes["extra_fuselaje_m"]
        radio, semiancho = d / 2, w / 2
        inicial = [(x, y, datos["centro_rueda_libre_z_m"]) for x, y in u["ruedas"]]
        caja_por_paso = []
        ruta = []
        for i in range(ajustes["pasos"] + 1):
            fraccion = i / ajustes["pasos"]
            rad = radians(angulo * fraccion)
            eje_rueda = rodar((0, 1, 0), eje, rad)
            ext = [radio * sqrt(max(0, 1-v*v)) + semiancho * abs(v) + holgura for v in eje_rueda]
            centros = []
            cajas = []
            for origen in inicial:
                giro = rodar(tuple(v - p for v, p in zip(origen, pivote)), eje, rad)
                centro = [v + p for v, p in zip(giro, pivote)]
                centros.append(centro)
                cajas.append(([v - e for v, e in zip(centro, ext)],
                               [v + e for v, e in zip(centro, ext)]))
            caja_por_paso.append(cajas)
            ruta.append(dict(pata=u["nombre"], fraccion=fraccion,
                             x_m=sum(c[0] for c in centros)/len(centros),
                             y_m=sum(c[1] for c in centros)/len(centros),
                             z_m=sum(c[2] for c in centros)/len(centros)))
        stow = envolver(caja_por_paso[-1])
        sweep = envolver([c for fila in caja_por_paso for c in fila])
        bay = datos.get("caja_bahia_m")
        margen = None
        if bay:
            centro, dimension = bay
            centro = [centro[0], signo * centro[1], centro[2]]
            lo = [c - w/2 for c, w in zip(centro, dimension)]
            hi = [c + w/2 for c, w in zip(centro, dimension)]
            margen = min(min(a - b for a, b in zip(stow[0], lo)),
                         min(b - a for a, b in zip(stow[1], hi)))
        obstaculos = ajustes["obstaculos"]
        obst = min((separacion(c, [o["min_m"], o["max_m"]])
                    for o in obstaculos for paso in caja_por_paso for c in paso), default=None)
        fichas.append(dict(pata=u["nombre"], bahia=datos["ubicacion"],
                           stow_dim_m=[b - a for a, b in zip(*stow)], stow_caja_m=stow,
                           barrido_caja_m=sweep, margen_bahia_m=margen,
                           margen_obstaculos_m=obst))
        series[u["nombre"]] = (caja_por_paso, ruta)
    pares = []
    for a, b in combinations(series, 2):
        minimo = min(separacion(c, d) for pa, pb in zip(series[a][0], series[b][0])
                     for c in pa for d in pb)
        pares.append(dict(patas=a + " / " + b, margen_m=minimo))
    return dict(unidades=fichas, interferencias_pares=pares,
                trayectoria=[p for _, ruta in series.values() for p in ruta])
