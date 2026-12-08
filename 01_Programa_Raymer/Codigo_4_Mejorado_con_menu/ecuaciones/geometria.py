"""Ala trapezoidal, volúmenes de cola, cabina y volumen geométrico de fuel."""
import math
from .atmosfera import G
from .componentes import obtener_modelo, positivo


def ala(m0, ws, ar, taper):
    if min(m0,ws,ar,taper) <= 0 or taper > 1:
        raise ValueError("Geometría inválida: parámetros positivos y taper <= 1")
    s = m0*G/ws
    b = math.sqrt(ar*s)
    cr = 2*s/(b*(1+taper))
    ct = taper*cr
    mac = 2*cr*(1+taper+taper*taper)/(3*(1+taper))
    return {"superficie_m2":s,"envergadura_m":b,"cuerda_raiz_m":cr,"cuerda_punta_m":ct,"mac_m":mac}


def empenajes(s, b, mac, vh, vv, lh, lv):
    """SH=VH*S*MAC/lH; SV=VV*S*b/lV."""
    if min(s,b,mac,vh,vv,lh,lv) <= 0:
        raise ValueError("Parámetros de empenaje no positivos")
    return {"horizontal_m2": vh*s*mac/lh, "vertical_m2": vv*s*b/lv}


def volumen_combustible(wing, cfg):
    """V=2*eta*integral[A_tank(y)dy]+V_central.

    A_tank=K_seccion*(t/c)*c(y)², en eta_y del semiala. K_seccion y eta
    son hipótesis geométricas explícitas; no representan diseño de largueros.
    """
    f = cfg["combustible"]
    b2 = wing["envergadura_m"]/2
    y0,y1 = f["inicio_tanque_semiala"]*b2, f["fin_tanque_semiala"]*b2
    n=400
    dy=(y1-y0)/n
    volume=0
    for i in range(n):
        y=y0+(i+0.5)*dy
        chord=wing["cuerda_raiz_m"]+(wing["cuerda_punta_m"]-wing["cuerda_raiz_m"])*y/b2
        volume += f["factor_area_seccion"]*cfg["geometria"]["espesor_relativo"]*chord*chord*dy
    wing_volume=2*volume*f["utilizacion_volumen"]
    total=wing_volume+f["tanque_central_util_m3"]
    return {"alas_util_m3":wing_volume,"central_util_m3":f["tanque_central_util_m3"],
            "total_util_m3":total,"capacidad_kg":total*f["densidad_kg_m3"]}


def dimensionar(m0, punto, cfg, zonas, modelo_longitud):
    a,g=cfg["aerodinamica"],cfg["geometria"]
    wing=ala(m0,punto["ws_n_m2"],a["ar"],g["taper"])
    fixed=cfg.get('analisis',{}).get('modo')=='verificar_aeronave'
    if fixed:
        known=cfg['aeronave_fijada']
        s=positivo(known['superficie_alar_m2'],'Área fija')
        b=positivo(known['envergadura_m'],'Envergadura fija')
        wing=ala(m0,m0*G/s,b*b/s,g['taper'])
    cabin=sum(float(z["longitud_m"]) for z in zonas)
    positivo(cabin,"Longitud de cabina")
    if any(float(z["longitud_m"]) < 0 for z in zonas):
        raise ValueError("Longitudes de zonas no pueden ser negativas")
    fus=cabin+g["nariz_m"]+g["cono_cola_m"]
    from .raymer import contexto,resolver_parametro,seleccion
    selected_length=None
    if not fixed and seleccion(cfg,'geometria.longitud_fuselaje_m').get('modo','modelo_actual')!='modelo_actual':
        selected_length=resolver_parametro(cfg,'geometria.longitud_fuselaje_m',contexto(cfg,m0,point=punto))
    if selected_length is not None:
        if selected_length['metodo']=='manual' and selected_length['valor']<fus:
            raise ValueError('Longitud manual menor que cabina, nariz y cono requeridos')
        # La restricción de disposición de cabina prevalece sobre una tendencia histórica.
        selected_length['minimo_disposicion_cabina_m']=fus
        fus=max(fus,selected_length['valor'])
        cabin=fus-g['nariz_m']-g['cono_cola_m']
        selected_length['longitud_adoptada_m']=fus
    if fixed:
        fus=positivo(cfg['aeronave_fijada']['longitud_m'],'Longitud fija')
        cabin=fus-g['nariz_m']-g['cono_cola_m']
        positivo(cabin,'Cabina fija entre nariz y cono')
    # En prelayout puede adoptarse un brazo como fracción de Lf. Se recalcula
    # tras cerrar la longitud, antes de usar áreas/mojadas/pesos de las colas.
    lh,lv=g['brazo_horizontal_m'],g['brazo_vertical_m']
    for axis in ('h','v'):
        key='fraccion_longitud_fuselaje_brazo_'+axis
        if key in g:
            fraction=positivo(g[key],key)
            if fraction>1:raise ValueError(key+' debe estar en (0,1]')
            if axis=='h':lh=fraction*fus
            else:lv=fraction*fus
    tail=empenajes(wing['superficie_m2'],wing['envergadura_m'],wing['mac_m'],g['vh'],g['vv'],lh,lv)
    for key,cfg_key in [('horizontal_m2','superficie_horizontal_m2'),('vertical_m2','superficie_vertical_m2')]:
        if cfg_key in g:tail[key]=positivo(g[cfg_key],cfg_key)
    tail.update(brazo_horizontal_m=lh,brazo_vertical_m=lv)
    geometry={"masa_diseno_kg":m0,"ala":wing,"empenajes":tail,"fuselaje":{"longitud_cabina_m":cabin,"longitud_m":fus,
            "diametro_equivalente_m":g["diametro_m"],"longitud_regresion_m":modelo_longitud.evaluar(m0),
            "superficie_mojada_cilindro_m2":math.pi*g["diametro_m"]*cabin},
            "combustible":volumen_combustible(wing,cfg),
            "propulsion":{"empuje_total_neto_n":punto["tw"]*m0*G,
            "empuje_motor_neto_n":punto["tw"]*m0*G/cfg["propulsion"]["numero_motores"],
            "empuje_motor_sin_instalar_n":punto["tw"]*m0*G/cfg["propulsion"]["numero_motores"]/cfg["propulsion"]["eta_instalacion_sl"]}}
    if selected_length is not None:
        geometry['fuselaje']['estimacion_longitud']=selected_length
    if str(cfg.get('version_modelo','')).startswith('5'):
        from .propulsion import empuje_referencia_n
        total=empuje_referencia_n(cfg,m0,punto['tw'])
        geometry['propulsion'].update(empuje_total_neto_n=total,
            empuje_motor_neto_n=total/cfg['propulsion']['numero_motores'],
            empuje_motor_sin_instalar_n=total/cfg['propulsion']['numero_motores']/cfg['propulsion']['eta_instalacion_sl'],
            modo_empuje=cfg['propulsion'].get('modo_empuje','dimensionado'))
    return enriquecer(geometry,cfg)


def enriquecer(geometry,cfg,modelo=None):
    """Añade geometría auxiliar para resistencia y masas sin sustituir CAD.

    Ala/colas: superficie mojada = factor*S; fuselaje: cilindro y conos;
    nacelas: cilindros cuyas dimensiones escalan con el empuje por motor.
    Todas estas aproximaciones y referencias son editables en el JSON.
    """
    model=obtener_modelo(cfg,modelo)
    aux=model["geometria_auxiliar"]
    g=cfg["geometria"]
    wing,fus=geometry["ala"],geometry["fuselaje"]
    d=positivo(fus["diametro_equivalente_m"],"Diámetro de fuselaje")
    radius=d/2
    nose,tail=g["nariz_m"],g["cono_cola_m"]
    if min(nose,tail) < 0:
        raise ValueError("Nariz y cono de cola no pueden tener longitud negativa")
    wet_body=math.pi*d*fus["longitud_cabina_m"]
    wet_body+=math.pi*radius*(math.hypot(nose,radius)+math.hypot(tail,radius))
    wing.update({"ar":wing["envergadura_m"]**2/wing["superficie_m2"],
                 "espesor_relativo":g["espesor_relativo"],
                 "flecha_cuarto_cuerda_deg":g["flecha_cuarto_cuerda_deg"],
                 "superficie_mojada_m2":wing["superficie_m2"]*aux["factor_superficie_mojada_ala"],
                 "x_lemac_m":g.get("x_lemac_m",cfg["estabilidad"]["x_lemac_fraccion_lf"]*fus["longitud_m"])})
    fus.update({"superficie_mojada_m2":wet_body,"volumen_cilindro_cabina_m3":math.pi*radius**2*fus["longitud_cabina_m"],
                "superficie_piso_cabina_aprox_m2":d*fus["longitud_cabina_m"]})
    details={}
    for name,area_key in [("horizontal","horizontal_m2"),("vertical","vertical_m2")]:
        area=geometry["empenajes"][area_key]
        ar=positivo(g.get("ar_"+name,aux["ar_"+name]),"AR cola "+name)
        taper=g.get("taper_"+name,aux["taper_"+name])
        shape=ala(area/G,1.0,ar,taper)
        shape.update({"ar":ar,"espesor_relativo":g.get("espesor_cola",aux["espesor_cola"]),
                      "superficie_mojada_m2":aux["factor_superficie_mojada_cola"]*area})
        details[name]=shape
    geometry["superficies_detalle"]=details
    thrust=positivo(geometry["propulsion"]["empuje_motor_neto_n"],"Empuje por motor")
    ratio=thrust/positivo(model["referencia"]["empuje_motor_neto_n"],"Empuje referencia")
    diameter=g.get("diametro_nacela_m",aux["nacela_diametro_ref_m"]*ratio**aux["exponente_diametro_empuje"])
    length=g.get("longitud_nacela_m",aux["nacela_longitud_ref_m"]*ratio**aux["exponente_longitud_empuje"])
    positivo(diameter,"Diámetro nacela");positivo(length,"Longitud nacela")
    count=cfg["propulsion"]["numero_motores"]
    if count not in (2,3,4):
        raise ValueError("Arquitectura admite 2, 3 o 4 motores")
    geometry["nacelas"]={"diametro_m":diameter,"longitud_m":length,"numero":count,
                         "superficie_mojada_total_m2":count*math.pi*diameter*length}
    geometry["combustible"]["longitud_central_cilindro_equivalente_m"]=cfg["combustible"]["tanque_central_util_m3"]/(math.pi*radius**2)
    geometry["nota_geometria_auxiliar"]="Mojadas, nacelas y cono equivalentes; no CAD, no disposición estructural ni comprobación de interferencias del tanque central."
    return geometry
