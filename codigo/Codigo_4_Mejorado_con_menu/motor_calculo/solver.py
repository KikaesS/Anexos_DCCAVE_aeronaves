"""Bucle jerárquico masa, misión, matching chart y geometría."""
from copy import deepcopy
import csv
import json
import math
from pathlib import Path
from ecuaciones import regresiones, pesos
from ecuaciones.mision import calcular_mision
from ecuaciones.propulsion import MapaMotor
from ecuaciones.actuaciones import Restricciones, despegue, aterrizaje
from ecuaciones.geometria import dimensionar
from ecuaciones.estabilidad import comprobar


def csv_tabla(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f,delimiter=";"))


def validar(cfg, segmentos):
    def finite(obj):
        if isinstance(obj,dict):
            for v in obj.values(): finite(v)
        elif isinstance(obj,list):
            for v in obj: finite(v)
        elif isinstance(obj,(int,float)) and not math.isfinite(obj):
            raise ValueError("Las entradas numéricas deben ser finitas")
    finite(cfg)
    positive={"alcance":cfg["mision"]["alcance_nmi"],"Mach":cfg["mision"]["mach_crucero"],
              "AR":cfg["aerodinamica"]["ar"],"CD0":cfg["aerodinamica"]["cd0"],
              "semilla":cfg["solver"]["semilla_mtow_kg"],"paso W/S":cfg["seleccion"]["paso_ws_n_m2"],
              "paso misión":cfg["mision"]["paso_integracion_s"],"pista TO":cfg["aeropuerto"]["pista_to_m"],
              "pista landing":cfg["aeropuerto"]["pista_landing_m"],"envergadura":cfg["geometria"]["envergadura_max_m"]}
    for name,v in positive.items():
        if v<=0: raise ValueError(f"{name} debe ser positivo")
    for key in ["payload_kg","interior_vvip_adicional_kg","sistemas_adicionales_kg","redundancia_adicional_kg","crew_incluido_oew_referencia_kg"]:
        if cfg["masas"][key]<0: raise ValueError(f"{key} debe ser no negativo")
    for section,keys in {
        "masas":["masa_por_tripulante_kg","factor_tecnologia_oew"],
        "aerodinamica":["cd0_to","cd0_landing","cd0_approach","clmax_clean","clmax_to","clmax_landing","clmax_approach"],
        "geometria":["vh","vv","brazo_horizontal_m","brazo_vertical_m","diametro_m","espesor_relativo"],
        "combustible":["factor_area_seccion"],
        "aeropuerto":["mu_frenada","factor_pista_landing","factor_vlof_vs","factor_v2_vs","factor_vtd_vs","factor_vga_vs"],
        "estabilidad":["a_wf_por_rad","cy_delta_r_por_rad","delta_r_max_deg"]
    }.items():
        for key in keys:
            if cfg[section][key]<=0: raise ValueError(f"{section}.{key} debe ser positivo")
    for key in ["alternativo_nmi","espera_min","taxi_previo_kg"]:
        if cfg["mision"][key]<0: raise ValueError(f"{key} no puede ser negativo")
    for key in ["margen_ws","margen_tw"]:
        if cfg["seleccion"][key]<0: raise ValueError(f"{key} no puede ser negativo")
    if not 0<cfg["aerodinamica"]["e"]<=1: raise ValueError("e debe estar en (0,1]")
    if not 0<cfg["geometria"]["taper"]<=1: raise ValueError("taper debe estar en (0,1]")
    if cfg["seleccion"]["tw_min"]<0 or cfg["seleccion"]["tw_max"]<=cfg["seleccion"]["tw_min"]:
        raise ValueError("Rango de T/W inválido")
    if not 0<cfg["aeropuerto"]["beta_landing_diseno"]<=1: raise ValueError("beta_landing debe estar en (0,1]")
    if cfg["masas"]["tripulantes"] < 0 or cfg["masas"]["tripulantes"]>cfg["masas"]["ocupantes_totales"]:
        raise ValueError("Número de tripulantes inválido")
    if cfg["propulsion"]["numero_motores"] not in (2,3,4): raise ValueError("Se admiten 2, 3 o 4 motores")
    if not 0<cfg["propulsion"]["eta_instalacion_sl"]<=1: raise ValueError("eta de instalación fuera de (0,1]")
    if not 0<cfg["solver"]["relajacion"]<=1 or cfg["solver"]["tolerancia_relativa"]<=0:
        raise ValueError("Relajación/tolerancia inválidas")
    f=cfg["combustible"]
    if not 0<=f["inicio_tanque_semiala"]<f["fin_tanque_semiala"]<=1: raise ValueError("Límites de tanque inválidos")
    if not 0<f["utilizacion_volumen"]<=1 or f["densidad_kg_m3"]<=0 or f["tanque_central_util_m3"]<0:
        raise ValueError("Volumen/densidad de combustible inválidos")
    seen_reserve=False
    for s in segmentos:
        if s["grupo"] not in {"mision","reserva"}: raise ValueError("Grupo de misión debe ser mision o reserva")
        if s["grupo"]=="reserva": seen_reserve=True
        elif seen_reserve: raise ValueError("Los segmentos de reserva deben ir después de la misión")
    if not segmentos or segmentos[0]["tipo"]!="fraccion":
        raise ValueError("El primer segmento debe ser la fracción de despegue")


# INSTRUCCIONES DE ENTRADA: editar datos/, no las ecuaciones, para definir
# un caso. Consulte datos/LEEME_DATOS.txt para columnas, unidades y prioridad.
def cargar(root, config_path=None, configuracion=None, etapa=None):
    root=Path(root)
    cfg=deepcopy(configuracion) if configuracion is not None else json.loads(Path(config_path or root/"datos/requisitos.json").read_text(encoding="utf-8-sig"))
    if etapa is not None:cfg.setdefault('analisis',{})['etapa']=etapa
    if cfg.get('analisis',{}).get('etapa')=='first_order' and cfg.get('carga_entradas',{}).get('perfil')=='componentes':
        raise ValueError('El perfil componentes requiere initial_sizing o integrado; first_order utiliza una ley global de vacío')
    if cfg.get('carpeta_base_datos') is not None:
        if config_path is None:raise ValueError('carpeta_base_datos requiere un archivo de configuración con ubicación conocida')
        root=(Path(config_path).resolve().parent/cfg['carpeta_base_datos']).resolve()
        # Un snapshot puede ejecutarse con el main del programa conservando
        # los CSV y tablas que acompañan a su propio requisitos.json.
        defaults={('propulsion','archivo_mapa_motor'):'datos/mapa_motor.csv',
            ('mision','archivo_segmentos'):'datos/segmentos_mision.csv',
            ('geometria','archivo_zonas_cabina'):'datos/zonas_cabina.csv',
            ('masas','archivo_reparto_vacio'):'datos/reparto_vacio.csv'}
        for section,key in [*defaults,('masas','archivo_payload'),('masas','archivo_inventario_vvip'),('estimaciones','archivo')]:
            value=cfg.get(section,{}).get(key,defaults.get((section,key)))
            if value:cfg.setdefault(section,{})[key]=str((root/value).resolve())
        if cfg.get('archivo_modelo_componentes'):cfg['archivo_modelo_componentes']=str((root/cfg['archivo_modelo_componentes']).resolve())
    tables=json.loads((root/"datos/tablas.json").read_text(encoding="utf-8-sig"))
    analogos=regresiones.leer_analogos(root/"datos/analogos.csv")
    models,audit=regresiones.preparar(analogos,tables)
    segmentos=csv_tabla(root/cfg.get('mision',{}).get('archivo_segmentos','datos/segmentos_mision.csv'))
    zonas=csv_tabla(root/cfg.get('geometria',{}).get('archivo_zonas_cabina','datos/zonas_cabina.csv'))
    reparto=csv_tabla(root/cfg.get('masas',{}).get('archivo_reparto_vacio','datos/reparto_vacio.csv'))
    # Si se indica CSV de carga, su suma sustituye payload_kg del JSON.
    if cfg['masas'].get('archivo_payload'):
        cargo=csv_tabla(root/cfg['masas']['archivo_payload'])
        for row in cargo:
            if float(row['cantidad'])<0 or float(row['masa_unitaria_kg'])<0:
                raise ValueError('Cantidad o masa de payload negativa')
        cfg['masas']['payload_kg']=sum(float(r['cantidad'])*float(r['masa_unitaria_kg']) for r in cargo)
        if cfg['masas']['payload_kg']>0:
            cfg['masas']['x_payload_nominal_fraccion_lf']=sum(float(r['cantidad'])*float(r['masa_unitaria_kg'])*float(r['x_fraccion_lf']) for r in cargo)/cfg['masas']['payload_kg']
        cfg['_payload_detalle']=cargo
    # El inventario sustituye los tres incrementos de masa VVIP del JSON.
    if cfg['masas'].get('archivo_inventario_vvip'):
        inventory=csv_tabla(root/cfg['masas']['archivo_inventario_vvip'])
        for key in ['interior_vvip_adicional_kg','sistemas_adicionales_kg','redundancia_adicional_kg']:
            subset=[r for r in inventory if r['partida']==key]
            if any(float(r['masa_kg'])<0 for r in subset): raise ValueError('Masa de inventario VVIP negativa')
            cfg['masas'][key]=sum(float(r['masa_kg']) for r in subset)
        cfg['_inventario_vvip']=inventory
    # Si hay contactos, el sistema receptor se añade a los sistemas. No lo
    # duplique en el inventario; la marca evita sumarlo otra vez al recargar.
    if any(s['tipo']=='reabastecimiento' for s in segmentos):
        if cfg['masas'].get('archivo_inventario_vvip') or not cfg['masas'].get('sistema_reabastecimiento_incluido',False):
            cfg['masas']['sistemas_adicionales_kg']+=cfg.get('reabastecimiento',{}).get('masa_sistema_kg',0.)
        cfg['masas']['sistema_reabastecimiento_incluido']=True
    if cfg.get('masas',{}).get('metodo_oew')=='componentes' or cfg.get('aerodinamica',{}).get('metodo')=='buildup':
        cfg['_modelo_componentes']=json.loads((root/cfg.get('archivo_modelo_componentes','datos/modelo_componentes.json')).read_text(encoding='utf-8'))
    from ecuaciones.raymer import preparar_configuracion
    # Los selectores se aplican después de las masas de los CSV. Los campos
    # numéricos base siguen siendo obligatorios; no los borre al usar Raymer.
    preparar_configuracion(cfg,root)
    from ecuaciones.catalogo_motor import aplicar_catalogo_motor
    aplicar_catalogo_motor(cfg,root)
    if str(cfg.get('version_modelo','')).startswith('5') and cfg.get('analisis',{}).get('etapa') not in ('first_order','initial_sizing'):
        from ecuaciones.plan_mision import preparar_alcance
        preparar_alcance(cfg,segmentos)
    if cfg.get('analisis',{}).get('etapa')!='first_order':validar(cfg,segmentos)
    if cfg.get('analisis',{}).get('etapa','integrado')=='integrado' and cfg.get('mision',{}).get('reserva_tiempo_fraccion',0.)>0:
        if not any(s.get('tipo')=='reserva_tiempo' for s in segmentos):
            raise ValueError('La reserva por tiempo integrada necesita una fila tipo=reserva_tiempo en el CSV; no se transforma silenciosamente en porcentaje de combustible')
    return cfg,tables,models,audit,segmentos,zonas,reparto


def malla(cfg):
    s=cfg["seleccion"]
    if s["ws_max_n_m2"]<s["ws_min_n_m2"] or s["ws_min_n_m2"]<=0:
        raise ValueError("Rango W/S inválido")
    if not s["ws_min_n_m2"]<=s["ws_objetivo_n_m2"]<=s["ws_max_n_m2"]:
        raise ValueError("W/S objetivo debe estar dentro de la malla")
    n=int((s["ws_max_n_m2"]-s["ws_min_n_m2"])/s["paso_ws_n_m2"])
    if n>2000: raise ValueError("Malla excesiva: aumenta el paso W/S")
    return sorted(set([s["ws_min_n_m2"]+i*s["paso_ws_n_m2"] for i in range(n+1)]+[s["ws_objetivo_n_m2"],s["ws_max_n_m2"]]))


def resolver(cfg,tables,models,segmentos,zonas,reparto,root,progress=None):
    stage=cfg.get('analisis',{}).get('etapa','integrado')
    if stage not in ('first_order','initial_sizing','integrado'):
        raise ValueError('Etapa debe ser first_order, initial_sizing o integrado')
    if stage=='first_order':
        if cfg.get('analisis',{}).get('modo')=='verificar_aeronave':
            raise ValueError('First-order dimensiona un balance; verificar aeronave requiere etapa integrada')
        from ecuaciones.first_order import first_order
        return first_order(root,cfg,segmentos)
    if stage=='initial_sizing':
        if cfg.get('analisis',{}).get('modo')=='verificar_aeronave':
            raise ValueError('Initial sizing dimensiona un balance; para verificar una aeronave fija use etapa=integrado')
        if any(s.get('tipo')=='reabastecimiento' for s in segmentos):
            raise ValueError('Initial sizing MD1 no admite AAR: use el modelo MD2 de avión fijo o la etapa integrada')
        from ecuaciones.initial_sizing_mejorado import initial_sizing
        return initial_sizing(root,cfg,models,zonas)
    if str(cfg.get('version_modelo','')).startswith('5'):
        from .integrado5 import resolver5
        return resolver5(cfg,tables,models,segmentos,zonas,reparto,root,progress)
    if cfg.get('mision',{}).get('metodo')=='integrada':
        from .integrado import resolver_integrado
        return resolver_integrado(cfg,tables,models,segmentos,zonas,reparto,root,progress)
    mapa=MapaMotor(Path(root)/"datos/mapa_motor.csv",cfg["propulsion"]["factor_tsfc"])
    restr=Restricciones(cfg,mapa,tables)
    xs=malla(cfg)
    m0=cfg["solver"]["semilla_mtow_kg"]
    ws=cfg["seleccion"]["ws_objetivo_n_m2"]
    hist=[]
    for iteration in range(1,cfg["solver"]["max_iteraciones"]+1):
        mission=calcular_mision(m0,ws,cfg,segmentos,mapa)
        diagram=restr.curvas(m0,mission,xs)
        point=restr.seleccionar(diagram)
        new_ws=point["ws_n_m2"]
        if new_ws!=ws:
            mission=calcular_mision(m0,new_ws,cfg,segmentos,mapa)
        weight=pesos.masas(m0,cfg,models["oew"])
        target=weight["oew_vvip_kg"]+weight["payload_kg"]+mission["combustible_vuelo_kg"]
        residual=(target-m0)/m0
        hist.append({"iteracion":iteration,"mtow_kg":m0,"mtow_balance_kg":target,"residuo_relativo":residual,
                     "ws_n_m2":new_ws,"tw":point["tw"]})
        if progress and (iteration==1 or iteration%10==0): progress(f"Iteración {iteration}: MTOW {m0/1000:.1f} t, residuo {residual:+.3e}")
        if abs(residual)<cfg["solver"]["tolerancia_relativa"] and ws==new_ws:
            break
        ws=new_ws
        m0+=cfg["solver"]["relajacion"]*(target-m0)
        if not math.isfinite(m0) or m0>2e6:
            raise ValueError("MTOW divergente o superior a 2000 t; revisa las hipótesis de vacío/misión")
    else:
        raise RuntimeError("El bucle MTOW no ha convergido; no se publican resultados como válidos")
    # Todos los resultados finales se recomputan al MISMO m0 y W/S, evitando
    # que el informe mezcle estado anterior y siguiente de la iteración.
    mission=calcular_mision(m0,ws,cfg,segmentos,mapa)
    weight=pesos.masas(m0,cfg,models["oew"])
    diagram=restr.curvas(m0,mission,xs)
    point=restr.seleccionar(diagram)
    if point["ws_n_m2"]!=ws:
        raise RuntimeError("El punto W/S no es estable al cerrar el bucle")
    geometry=dimensionar(m0,point,cfg,zonas,models["longitud"])
    stability=comprobar(cfg,geometry,weight,mission,m0,point,mapa)
    to=despegue(ws,point["tw"],cfg,mapa,320)
    landing=aterrizaje(ws,diagram["beta_landing"],cfg,400)
    closure=weight["oew_vvip_kg"]+weight["payload_kg"]+mission["combustible_vuelo_kg"]-m0
    checks=[
        {"comprobacion":"Cierre de masa","cumple":abs(closure)/m0<cfg["solver"]["tolerancia_relativa"],"valor":closure,"limite":cfg["solver"]["tolerancia_relativa"]*m0,"unidad":"kg de residuo"},
        {"comprobacion":"Envergadura","cumple":geometry["ala"]["envergadura_m"]<=cfg["geometria"]["envergadura_max_m"],"valor":geometry["ala"]["envergadura_m"],"limite":cfg["geometria"]["envergadura_max_m"],"unidad":"m máximo"},
        {"comprobacion":"Volumen de combustible","cumple":geometry["combustible"]["capacidad_kg"]>=mission["combustible_rampa_kg"],"valor":mission["combustible_rampa_kg"],"limite":geometry["combustible"]["capacidad_kg"],"unidad":"kg requeridos rampa / capacidad"},
        {"comprobacion":"Pista TO aproximada AEO","cumple":to["total_m"]<=cfg["aeropuerto"]["pista_to_m"]*1.001,"valor":to["total_m"],"limite":cfg["aeropuerto"]["pista_to_m"],"unidad":"m máximo"},
        {"comprobacion":"Pista landing aproximada","cumple":landing["total_m"]<=cfg["aeropuerto"]["pista_landing_m"],"valor":landing["total_m"],"limite":cfg["aeropuerto"]["pista_landing_m"],"unidad":"m máximo"},
        {"comprobacion":"Margen estático mínimo simplificado","cumple":stability["margen_estatico_min"]>=cfg["estabilidad"]["margen_estatico_min"],"valor":stability["margen_estatico_min"],"limite":cfg["estabilidad"]["margen_estatico_min"],"unidad":"fracción MAC mínima"},
        {"comprobacion":"Cola vertical OEI simplificada","cumple":stability["sv_instalada_m2"]>=stability["sv_oei_min_aprox_m2"],"valor":stability["sv_instalada_m2"],"limite":stability["sv_oei_min_aprox_m2"],"unidad":"m² mínimo"}
    ]
    warnings=[]
    for name,model in models.items():
        if model.n and not model.x_min<=m0<=model.x_max: warnings.append(f"Regresión {name}: extrapolación fuera de [{model.x_min:.0f}, {model.x_max:.0f}] kg.")
    for ch in checks:
        if not ch["cumple"]: warnings.append("No satisface la comprobación conceptual: "+ch["comprobacion"])
    warnings.extend(["Mapa de motor, polar, fracciones de ascenso y estaciones de CG son hipótesis editables.",
                     "La región factible W/S-T/W cubre restricciones de actuaciones; volumen y estabilidad se verifican después.",
                     "No se ha implementado el buildup FLOPS, trim, dinámica, estructura detallada ni campo compensado."])
    if cfg["propulsion"]["numero_motores"]!=4:
        warnings.append("Cambiar número de motores modifica empuje y OEI; no recalibra el OEW ni el drag de nacelas por arquitectura.")
    return {"mtow_kg":m0,"punto_diseno":point,"pesos":weight,"mision":mission,"geometria":geometry,
            "estabilidad":stability,"diagrama":diagram,"despegue":to,"aterrizaje":landing,"historial":hist,
            "residuo_masa_kg":closure,"comprobaciones":checks,"advertencias":warnings,
            "reparto_vacio":pesos.repartir_vacio(weight,reparto),"factible_comprobaciones_implementadas":all(x["cumple"] for x in checks)}


def sensibilidad(cfg,models,segmentos,root,ws):
    """Cierre de masa/combustible a W/S fijo. No recalcula restricciones."""
    result=[]
    for key,values in [("alcance_nmi",cfg["sensibilidad"]["alcances_nmi"]),("interior_vvip_adicional_kg",cfg["sensibilidad"]["interiores_kg"]),("factor_tsfc",cfg["sensibilidad"]["factores_tsfc"])]:
        for value in values:
            c=deepcopy(cfg)
            section="mision" if key=="alcance_nmi" else "masas" if key=="interior_vvip_adicional_kg" else "propulsion"
            c[section][key]=value
            mapa=MapaMotor(Path(root)/"datos/mapa_motor.csv",c["propulsion"]["factor_tsfc"])
            m=c["solver"]["semilla_mtow_kg"]
            row={"parametro":key,"valor":value,"ws_fijo_n_m2":ws}
            try:
                for _ in range(c["solver"]["max_iteraciones"]):
                    mission=calcular_mision(m,ws,c,segmentos,mapa)
                    w=pesos.masas(m,c,models["oew"])
                    new=w["oew_vvip_kg"]+w["payload_kg"]+mission["combustible_vuelo_kg"]
                    if abs(new-m)/m<c["solver"]["tolerancia_relativa"]: break
                    m+=c["solver"]["relajacion"]*(new-m)
                    if m>2e6: raise ValueError("MTOW >2000 t")
                else: raise RuntimeError("Sin convergencia")
                row.update(mtow_kg=m,combustible_kg=mission["combustible_vuelo_kg"],estado="convergido a W/S fijo, actuaciones no verificadas")
            except (ValueError,RuntimeError) as e:
                row.update(mtow_kg=None,combustible_kg=None,estado=str(e))
            result.append(row)
    return result
