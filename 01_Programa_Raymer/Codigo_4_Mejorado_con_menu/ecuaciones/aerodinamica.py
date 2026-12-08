"""Polar legado o buildup geométrico con incremento de onda tabulado.

El buildup usa correlaciones de fricción/formas documentadas por OpenVSP;
mojadas, interferencias, CLmax y tabla transónica siguen siendo supuestos.
No ejecuta OpenVSP ni sustituye ensayos, DATCOM o CFD.
"""
import math
from .atmosfera import isa
from .componentes import obtener_modelo, positivo


def factor_inducido(ar, e):
    if ar <= 0 or not 0 < e <= 1:
        raise ValueError("AR positivo y eficiencia e en (0,1]")
    return 1 / (math.pi * ar * e)


def polar(cl, cd0, k):
    """CD=CD0+k*CL²; L/D=CL/CD."""
    cd = cd0 + k * cl**2
    return cd, cl / cd


def ld_max(cd0, k):
    """CL_opt=sqrt(CD0/k), (L/D)max=1/(2*sqrt(CD0*k))."""
    return 1 / (2 * math.sqrt(cd0 * k))


def carga_empuje(ws, q, cd0, k, beta, alpha, gradiente=0):
    """T_SL/W0 = [q*CD0/x + k*beta²*x/q + beta*G]/alpha.

    alpha incluye motores operativos una única vez. T_SL es empuje NETO
    instalado total a nivel del mar; beta es W_segmento/W0.
    """
    if min(ws, q, beta, alpha) <= 0:
        raise ValueError("x, q, beta y alpha deben ser positivos")
    return (q*cd0/ws + k*beta**2*ws/q + beta*gradiente) / alpha


def limite_perdida(rho, vs, clmax, beta):
    """W0/S <= 0.5*rho*Vs²*CLmax/beta."""
    return 0.5 * rho * vs**2 * clmax / beta


def coeficiente_friccion(reynolds):
    """Cf medio turbulento liso, log10, según documentación OpenVSP.

    Dominio conceptual Re>=1e5. Sin transición/laminaridad ni rugosidad.
    https://openvsp.org/wiki/doku.php?id=parasitedrag
    """
    if not math.isfinite(reynolds) or reynolds < 1e5:
        raise ValueError("Correlación Cf admite Reynolds >= 100000")
    return 0.455/math.log10(reynolds)**2.58


def interpolar_incremento(mach, tabla):
    """Interpolación lineal de delta-CD; extremos constantes y aviso explícito."""
    if not math.isfinite(mach) or mach < 0 or len(tabla) < 2:
        raise ValueError("Mach no negativo y al menos dos puntos de onda requeridos")
    for i,(x,y) in enumerate(tabla):
        if not (math.isfinite(x) and math.isfinite(y)) or min(x,y)<0 or (i and x<=tabla[i-1][0]):
            raise ValueError("Tabla de onda requiere Mach creciente y delta-CD no negativo finito")
    if mach < tabla[0][0]:
        return tabla[0][1], True
    if mach > tabla[-1][0]:
        return tabla[-1][1], True
    for (x0,y0),(x1,y1) in zip(tabla,tabla[1:]):
        if x0 <= mach <= x1:
            return y0+(y1-y0)*(mach-x0)/(x1-x0), False
    return tabla[-1][1], False


def hipersustentacion(cfg, modelo=None):
    """CLmax de área ponderada: estimación explícita que requiere calibración.

    Limpio=eta3D*clmax_perfil*cos(flecha). Incrementos=fracción de ala
    afectada*delta_clmax_perfil*eta_dispositivo*cos(flecha). No predice
    separación ni garantiza el comportamiento de un dispositivo real.
    """
    model=obtener_modelo(cfg,modelo)
    h=dict(model["hipersustentacion"])
    h.update(cfg.get("aerodinamica",{}).get("hipersustentacion",{}))
    sweep=cfg["geometria"]["flecha_cuarto_cuerda_deg"]
    if not 0 <= sweep < 75:
        raise ValueError("Hipersustentación admite flecha entre 0 y menos de 75 grados")
    cosine=math.cos(math.radians(sweep))
    for key in ["eficiencia_3d","fraccion_superficie_flap","fraccion_superficie_slat","eficiencia_flap","eficiencia_slat"]:
        if not 0 <= h[key] <= 1 or not math.isfinite(h[key]):
            raise ValueError(f"{key} debe estar entre cero y uno")
    clean=positivo(h["clmax_perfil_limpio"],"CLmax perfil")*h["eficiencia_3d"]*cosine
    slat=h["fraccion_superficie_slat"]*h["eficiencia_slat"]*h["delta_clmax_perfil_slat"]*cosine
    if not math.isfinite(slat) or slat < 0:
        raise ValueError("Incremento de slat no válido")
    result={"clmax_clean":positivo(clean,"CLmax limpio")}
    for phase in ["to","landing","approach"]:
        delta=h["delta_clmax_perfil_flap_"+phase]
        if not math.isfinite(delta) or delta < 0:
            raise ValueError("Incremento de flap no válido")
        result["clmax_"+phase]=clean+slat+h["fraccion_superficie_flap"]*h["eficiencia_flap"]*delta*cosine
    result["nota_clmax"]=h["procedencia"]
    return result


def buildup(geometry, cfg, h_m, mach, modelo=None):
    """CD0=sum(Cf*FF*Q*Swet)/S + excrescencias + delta_CD_onda.

    FF ala/colas: Hoerner 1+2*t/c+60*(t/c)^4. FF fuselaje: Schemensky
    1+60/FR^3+0.0025*FR. FF nacela: 1+0.35/FR. Fuente primaria del
    procedimiento: OpenVSP wiki. No se copian algoritmos de OpenVSP.
    Tabla de onda, parámetros CLmax, Q y geometría auxiliar son supuestos.
    """
    if not math.isfinite(mach) or not 0 <= mach < 1:
        raise ValueError("Buildup conceptual admite Mach entre 0 y menos de 1")
    model=obtener_modelo(cfg,modelo)
    spec=dict(model["resistencia"])
    spec.update(cfg.get("aerodinamica",{}).get("buildup",{}))
    if "superficies_detalle" not in geometry or "nacelas" not in geometry:
        from .geometria import enriquecer
        enriquecer(geometry,cfg,model)
    atm=isa(h_m)
    visc=spec["viscosidad"]
    t=atm["T_k"]
    mu=positivo(visc["mu_ref_pa_s"],"Viscosidad de referencia")*(t/positivo(visc["t_ref_k"],"Temperatura referencia"))**1.5
    mu*=(visc["t_ref_k"]+visc["sutherland_k"])/(t+visc["sutherland_k"])
    speed=max(mach,0.05)*atm["a_m_s"]
    area=positivo(geometry["ala"]["superficie_m2"],"Área de referencia")
    rows=[]
    warnings=[]
    if mach<0.05:
        warnings.append("Cf usa Mach 0.05 mínimo cerca de reposo; las fuerzas siguen usando la velocidad real.")
    from .raymer import resolver_parametro,contexto
    source_forms={}
    def selected_form(name,default,inputs):
        answer=resolver_parametro(cfg,'aerodinamica.factor_forma_'+name,
            {**contexto(cfg,geometry=geometry),**inputs,'mach_estado':max(mach,.05)}) if cfg.get('_opciones_estimacion',{}).get('activo') else None
        if answer is None: return default
        source_forms[name]=answer
        warnings.extend(answer.get('advertencias',[]))
        return answer['valor']

    def component(name,wet,length,form,q):
        for value,label in [(wet,"Mojada"),(length,"Longitud característica"),(form,"Forma"),(q,"Interferencia")]:
            positivo(value,label+" "+name)
        re=atm["rho_kg_m3"]*speed*length/mu
        if re < 1e5:
            warnings.append(name+": Cf evaluado en Re mínimo 1e5, fuera del dominio nominal.")
        cf=coeficiente_friccion(max(re,1e5))
        cd=cf*form*q*wet/area
        rows.append({"grupo":name,"reynolds":re,"cf":cf,"factor_forma":form,
                     "factor_interferencia":q,"superficie_mojada_m2":wet,"cd0":cd})

    wing=geometry["ala"]
    tc=positivo(cfg["geometria"]["espesor_relativo"],"t/c ala")
    wing_form=selected_form('ala',1+2*tc+60*tc**4,{'espesor_relativo':tc})
    component("Ala",wing["superficie_mojada_m2"],wing["mac_m"],wing_form,spec["factor_interferencia_ala"])
    for name in ["horizontal","vertical"]:
        detail=geometry["superficies_detalle"][name]
        tail_tc=positivo(detail["espesor_relativo"],"t/c cola")
        component("Cola "+name,detail["superficie_mojada_m2"],detail["mac_m"],
                  1+2*tail_tc+60*tail_tc**4,spec["factor_interferencia_cola"])
    fus=geometry["fuselaje"]
    fr=positivo(fus["longitud_m"],"Longitud fuselaje")/positivo(fus["diametro_equivalente_m"],"Diámetro fuselaje")
    component("Fuselaje",fus["superficie_mojada_m2"],fus["longitud_m"],selected_form('fuselaje',1+60/fr**3+0.0025*fr,{'finura':fr}),spec["factor_interferencia_fuselaje"])
    nac=geometry["nacelas"]
    fr_n=nac["longitud_m"]/nac["diametro_m"]
    component("Nacelas",nac["superficie_mojada_total_m2"],nac["longitud_m"],selected_form('nacela',1+0.35/fr_n,{'finura':fr_n}),spec["factor_interferencia_nacelas"])
    factor=positivo(spec["factor_calibracion_parasita"],"Calibración parásita")
    parasite=sum(r["cd0"] for r in rows)*factor
    wave=spec["onda"]
    sweep=cfg["geometria"]["flecha_cuarto_cuerda_deg"]
    cosine=math.cos(math.radians(sweep))
    cosine_ref=math.cos(math.radians(model["referencia"]["flecha_deg"]))
    mach_eq=mach*cosine/cosine_ref*(1+wave["coef_espesor"]*(tc/model["referencia"]["espesor_relativo"]-1))
    delta,clamped=interpolar_incremento(mach_eq,wave["tabla_mach_delta_cd"])
    if clamped:
        warnings.append("Mach equivalente de onda fuera de tabla: se conserva el extremo; no es extrapolación validada.")
    exc=spec["cd_excrescencias"]
    if not math.isfinite(exc) or exc<0:
        raise ValueError("CD de excrescencias debe ser no negativo finito")
    cd0=parasite+exc+delta
    result={"cd0":cd0,"k":factor_inducido(cfg["aerodinamica"]["ar"],cfg["aerodinamica"]["e"]),
            "cd0_parasita":parasite,"cd_excrescencias":exc,"delta_cd_onda":delta,"mach_equivalente_onda":mach_eq,
            "desglose_resistencia":rows,"advertencias":warnings,
            "metodo":"buildup geométrico conceptual; onda hipotética tabulada"}
    for phase,config in [("to","despegue"),("landing","aterrizaje"),("approach","aproximacion")]:
        increment=spec["incremento_cd_"+config]
        if not math.isfinite(increment) or increment<0:
            raise ValueError("Incremento CD de configuración no negativo requerido")
        result["cd0_"+phase]=cd0+increment
    result.update(hipersustentacion(cfg,model))
    if source_forms: result['estimaciones_factores_forma']=source_forms
    return result


def parametros_estado(cfg, h_m, mach, geometry=None):
    """Adaptador estable para misión/actuaciones; no modifica cfg.

    Metodo 'prescrito' (default legado) conserva las entradas de Codigo_3.
    Metodo 'buildup' requiere geometry o cfg['_geometria_actual']. El caller
    debe actualizar esa geometría dentro de cada iteración del cierre.
    """
    a=cfg["aerodinamica"]
    from .raymer import aplicar_polar
    method=a.get("metodo","prescrito")
    if method == "prescrito":
        result={**{key:a[key] for key in ["cd0","cd0_to","cd0_landing","cd0_approach","clmax_clean","clmax_to","clmax_landing","clmax_approach"]},
                "k":factor_inducido(a["ar"],a["e"]),"metodo":"prescrito legado"}
        if not str(cfg.get('version_modelo','')).startswith('5'):
            return aplicar_polar(result,cfg,geometry if geometry is not None else cfg.get('_geometria_actual'))
    elif method != "buildup":
        raise ValueError(f"Método aerodinámico desconocido: {method}")
    geom=geometry if geometry is not None else cfg.get("_geometria_actual")
    if geom is None and method=='buildup':
        raise ValueError("Buildup requiere geometría actual")
    if method=='buildup':result=buildup(geom,cfg,h_m,mach)
    result=aplicar_polar(result,cfg,geom,h_m=h_m,mach=mach,configuracion='clean')
    delta=cfg.get('reabastecimiento',{}).get('delta_cd0_receptor',0.)
    if not math.isfinite(delta) or delta<0: raise ValueError('Incremento de drag receptor inválido')
    for name in ('cd0','cd0_to','cd0_landing','cd0_approach'): result[name]+=delta
    result['delta_cd0_receptor']=delta
    scenario=cfg.get('_factor_cd0_escenario',1.)
    if not math.isfinite(scenario) or scenario<=0:raise ValueError('Factor de perturbación CD0 no positivo')
    if scenario!=1.:
        for name in ('cd0','cd0_to','cd0_landing','cd0_approach'):result[name]*=scenario
        result['factor_cd0_escenario']=scenario
    if str(cfg.get('version_modelo','')).startswith('5'):
        declared=a.get('e_configuracion',{})
        for phase in ('to','landing','approach'):
            e=declared.get(phase)
            result['k_'+phase]=result['k'] if e is None else factor_inducido(a['ar'],e)
        result['nota_oswald_configuracion']='Sin e de fase explícito se hereda el limpio; la transferencia a flaps/tren no está validada.'
        result['delta_cd_tren_to']=a.get('delta_cd_tren_to',0.)
        from .raymer import diagnosticar_raymer
        result['diagnostico_raymer']=diagnosticar_raymer(cfg,geom,result,h_m=h_m,mach=mach)
        result['ld_max_efectivo_limpio']=result['diagnostico_raymer']['polar_efectiva']['ld_max_limpio']
    return result
