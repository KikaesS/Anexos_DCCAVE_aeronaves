"""MD2 sobre el MISMO avión de MD1: masa, combustible y contactos sucesivos.

Dos modelos: Breguet ideal del documento y polar con CAS/viraje. No modela
la cisterna, su autonomía, compatibilidad de receptáculo ni aceite/fatiga.
"""
import math
from .atmosfera import G,isa


def cas_a_tas(cas_m_s,h_m):
    atm=isa(h_m);sea=isa(0.)
    qc=sea['p_pa']*((1+.2*(cas_m_s/sea['a_m_s'])**2)**3.5-1)
    mach=math.sqrt(5*((1+qc/atm['p_pa'])**(2/7)-1))
    return mach*atm['a_m_s'],mach


def tas_a_cas(tas_m_s,h_m):
    atm=isa(h_m);sea=isa(0.);mach=tas_m_s/atm['a_m_s']
    qc=atm['p_pa']*((1+.2*mach*mach)**3.5-1)
    return sea['a_m_s']*math.sqrt(5*((1+qc/sea['p_pa'])**(2/7)-1))


def estado_orbita(masa,modelo,*,s,cd0,k,ct_h,emax,h_m,bank_deg,cas_min_kt,cas_max_kt,delta_cd0=0.):
    if min(masa,s,cd0,k,ct_h,emax)<=0 or not 0<=abs(bank_deg)<60:raise ValueError('Estado orbital inválido')
    n=1/math.cos(math.radians(bank_deg));atm=isa(h_m)
    if modelo=='documento':
        return {'consumo_kg_s':ct_h*masa/(emax*3600),'ld':emax,'mach':None,'cas_kt':None,
                'carga_n':1.,'radio_viraje_m':None,'nota':'Breguet ideal, sin penalizar virajes ni comprobar velocidad'}
    if modelo!='polar':raise ValueError('Modelo MD2 debe ser documento o polar')
    clopt=math.sqrt((cd0+delta_cd0)/k)
    vopt=math.sqrt(2*n*masa*G/(atm['rho_kg_m3']*s*clopt))
    casopt=tas_a_cas(vopt,h_m)/.5144444444444445
    if not 0<cas_min_kt<=cas_max_kt:raise ValueError('Banda CAS inválida')
    cas=min(cas_max_kt,max(cas_min_kt,casopt));v,mach=cas_a_tas(cas*.5144444444444445,h_m)
    if mach>=1:raise ValueError('Estado de órbita fuera del dominio subsónico')
    q=.5*atm['rho_kg_m3']*v*v;cl=n*masa*G/(q*s);drag=q*s*(cd0+delta_cd0+k*cl*cl)
    return {'consumo_kg_s':ct_h*drag/(3600*G),'ld':n*masa*G/drag,'mach':mach,'cas_kt':cas,
            'carga_n':n,'CL':cl,'empuje_requerido_n':drag,
            'radio_viraje_m':v*v/(G*math.tan(math.radians(abs(bank_deg)))) if bank_deg else None}


def integrar_orbita(m0,duracion_s,config,*,modelo='documento',paso_s=60.,tiempo_inicio_s=0.,guardar=True,masa_minima_kg=None):
    if min(m0,paso_s)<=0 or duracion_s<0:raise ValueError('Masa/paso/duración inválidos')
    n=max(1,math.ceil(duracion_s/paso_s));dt=duracion_s/n;m=m0;samples=[]
    if masa_minima_kg is not None and not 0<masa_minima_kg<=m0:
        raise ValueError('La masa mínima de órbita debe ser positiva y no superar la inicial')
    def rate(x):return -estado_orbita(x,modelo,**config)['consumo_kg_s']
    def step(x,delta):
        a=rate(x);b=rate(x+delta*a/2);c=rate(x+delta*b/2);d=rate(x+delta*c)
        return x+delta*(a+2*b+2*c+d)/6
    for i in range(n):
        t=tiempo_inicio_s+i*dt
        if guardar:samples.append({'t_s':t,'masa_kg':m,**estado_orbita(m,modelo,**config)})
        predicted=step(m,dt)
        if masa_minima_kg is not None and predicted<masa_minima_kg:
            lo=0.;hi=dt
            for _ in range(45):
                middle=(lo+hi)/2
                if step(m,middle)>masa_minima_kg:lo=middle
                else:hi=middle
            m=masa_minima_kg
            if guardar:samples.append({'t_s':t+hi,'masa_kg':m,'evento':'agotamiento combustible',**estado_orbita(m,modelo,**config)})
            return m,samples
        m=predicted
        if m<=0:raise ValueError('La integración orbital agotó toda la masa')
    if guardar:samples.append({'t_s':tiempo_inicio_s+duracion_s,'masa_kg':m,**estado_orbita(m,modelo,**config)})
    return m,samples


def integrar_contacto(mass,target,duration,config,modelo,*,rate_received=None,paso_s=30.):
    """Recepción CONTINUA y consumo simultáneo; limita masa al lleno.

    Sin caudal se calcula por disparo la tasa neta mínima necesaria. Con
    caudal declarado se simula su capacidad, sin crear combustible al final.
    """
    if min(mass,target,paso_s)<=0 or duration<0 or mass>target+.001:
        raise ValueError('Masa objetivo, inicial, duración o paso de contacto inválidos')
    if rate_received is not None and (not math.isfinite(rate_received) or rate_received<0):
        raise ValueError('Caudal de recepción debe ser finito y no negativo')
    if duration==0:return target,target-mass,0.,None
    def step(m,dt,rate):
        def f(x):return rate-estado_orbita(x,modelo,**config)['consumo_kg_s']
        a=f(m);b=f(m+a*dt/2);c=f(m+b*dt/2);d=f(m+c*dt)
        return m+dt*(a+2*b+2*c+d)/6
    def without_cap(rate):
        n=max(1,math.ceil(duration/paso_s));dt=duration/n;m=mass
        for _ in range(n):m=step(m,dt,rate)
        return m
    required=None
    if rate_received is None:
        lo=0.;hi=(target-mass)/duration+2*estado_orbita(target,modelo,**config)['consumo_kg_s']
        while without_cap(hi)<target:hi*=2
        for _ in range(50):
            mid=(lo+hi)/2
            if without_cap(mid)<target:lo=mid
            else:hi=mid
        rate_received=hi;required=hi
    n=max(1,math.ceil(duration/paso_s));dt=duration/n;m=mass;received=0.
    for _ in range(n):
        predicted=step(m,dt,rate_received)
        if predicted<=target:
            received+=rate_received*dt;m=predicted
        else:
            lo=0.;hi=dt
            for _ in range(35):
                middle=(lo+hi)/2
                if step(m,middle,rate_received)<target:lo=middle
                else:hi=middle
            received+=rate_received*hi
            # Una vez lleno, la válvula reduce el aporte al consumo.
            received+=estado_orbita(target,modelo,**config)['consumo_kg_s']*(dt-hi)
            m=target
    burned=mass+received-m
    return m,received,burned,required


def simular_md2(result,cfg,*,modelo='documento',paso_s=60.,omitir_contacto=None):
    opt=cfg.get('zara',{}).get('md2',{})
    m0=result['m0_kg'];dry=result['OEW_modelo_kg']+result['payload_kg']
    hours=opt.get('duracion_h',72.);interval=opt.get('intervalo_contactos_h',12.)
    duration=opt.get('duracion_contacto_s',0.);tclimb=opt.get('tiempo_ascenso_s',1800.)
    if hours<=0 or interval<=0 or duration<0 or duration>=interval*3600 or not 0<=tclimb<interval*3600:
        raise ValueError('Duraciones/intervalos MD2 inválidos')
    full=m0-dry;capacity=result.get('capacidad_combustible_kg',full)
    if full<=0:raise ValueError('MD2 requiere masa de combustible inicial positiva')
    config={'s':result['S_m2'],'cd0':result['cd0_base_limpia'],'k':result['k'],
        'ct_h':opt.get('tsfc_espera_h_inv',result.get('tsfc_espera_h_inv',.4)),
        'emax':result['ld_max'],'h_m':opt.get('altitud_orbita_m',9144.),
        'bank_deg':opt.get('bank_deg',20.),'cas_min_kt':opt.get('cas_min_kt',230.),
        'cas_max_kt':opt.get('cas_max_kt',260.)}
    ncontacts=max(0,math.ceil(hours/interval)-1)
    contact_times=[i*interval*3600 for i in range(1,ncontacts+1)]
    horizon=hours*3600;contact_times=[x for x in contact_times if x<horizon]
    if omitir_contacto is not None and omitir_contacto not in range(1,len(contact_times)+1):
        raise ValueError('El contacto omitido no existe en el programa MD2')
    # El primer tramo ya perdió el combustible de calentamiento/TO y ascenso.
    # Su duración declarada sí se cuenta dentro de las72h.
    start=opt.get('fraccion_start',.970);climb=opt.get('fraccion_ascenso',.985)
    m=m0*start*climb;t=tclimb;burn=m0-m;samples=[{'t_s':0.,'masa_kg':m0,'fase':'despegue'}]
    if m<dry:raise ValueError('El combustible MD2 no cubre las fracciones iniciales de calentamiento y ascenso')
    samples.append({'t_s':t,'masa_kg':m,'fase':'fin ascenso'})
    contacts=[];legs=[];fuel_received=0.;failure=None
    for index,until in enumerate(contact_times+[horizon],1):
        before=m;m,segment=integrar_orbita(m,until-t,config,modelo=modelo,paso_s=paso_s,tiempo_inicio_s=t,masa_minima_kg=dry)
        samples.extend({'fase':'órbita',**x} for x in segment);burn+=before-m;t=segment[-1]['t_s']
        reserve_leg,_=integrar_orbita(m,1800.,config,modelo=modelo,paso_s=paso_s,guardar=False)
        legs.append({'numero':index,'t_fin_s':t,'masa_entrada_orbita_kg':before,'masa_fin_kg':m,
            'margen_tras_30min_kg':reserve_leg-dry})
        if t<until-1e-6:
            failure={'causa':'combustible agotado antes del siguiente contacto/fin',
                't_s':t,'hito_previsto_s':until,'combustible_kg':0.};break
        if until==horizon:break
        if omitir_contacto==index:
            contacts.append({'numero':index,'t_s':t,'omitido':True,'transferido_kg':0.});continue
        pre=m
        contact_config={**config,'delta_cd0':opt.get('delta_cd0_contacto',0.)}
        eta=opt.get('eficiencia_transferencia',1.)
        if not 0<eta<=1:raise ValueError('Eficiencia de transferencia fuera de(0,1]')
        flow=opt.get('caudal_cisterna_kg_s')
        if flow is not None and (flow<=0 or duration<=0):raise ValueError('Caudal requiere duración de contacto positiva y tasa positiva')
        m,delivered,consumed,required_rate=integrar_contacto(m,m0,duration,contact_config,modelo,
            rate_received=flow*eta if flow is not None else None,paso_s=min(30.,paso_s))
        needed=m0-pre+consumed;fuel_received+=delivered;burn+=consumed
        contacts.append({'numero':index,'t_s':t,'duracion_s':duration,'masa_antes_kg':pre,
            'consumido_contacto_kg':consumed,'transferido_kg':delivered,'extraido_cisterna_kg':delivered/eta,
            'necesario_para_lleno_kg':needed,'masa_despues_kg':m,'regresa_a_lleno':abs(m-m0)<.01,
            'caudal_minimo_kg_s':required_rate/eta if required_rate is not None else None,
            'capacidad_transferencia_verificada':(delivered>=needed-.01) if flow is not None else None})
        samples.append({'t_s':t,'masa_kg':pre,'fase':'inicio contacto'})
        t+=duration;samples.append({'t_s':t,'masa_kg':m,'fase':'fin contacto'})
    reserve_end,_=integrar_orbita(m,1800.,config,modelo=modelo,paso_s=paso_s,guardar=False)
    critical_end,_=integrar_orbita(m0,(interval+.5)*3600,config,modelo=modelo,paso_s=paso_s,guardar=False)
    residue=m0+fuel_received-burn-m
    contact_ok=all(c.get('regresa_a_lleno',True) for c in contacts)
    min_reserve=min(r['margen_tras_30min_kg'] for r in legs)
    return {'modelo':modelo,'duracion_programada_h':hours,'duracion_simulada_h':t/3600,
        'm0_avion_fijo_kg':m0,'masa_seca_kg':dry,'fuel_salida_kg':full,
        'combustible_recibido_kg':fuel_received,'combustible_consumido_kg':burn,'combustible_final_kg':m-dry,
        'combustible_reserva_30min_kg':m-reserve_end,'margen_reserva_kg':reserve_end-dry,
        'margen_tramo_critico_12_5h_kg':critical_end-dry,'tramo_critico_cumple':critical_end>=dry,
        'capacidad_tanque_cumple':full<=capacity,'balance_masas_residuo_kg':residue,
        'contactos':contacts,'tramos_verificados':legs,'margen_min_todos_tramos_kg':min_reserve,
        'tramo_controlante':min(legs,key=lambda r:r['margen_tras_30min_kg'])['numero'],'estados':samples,'fallo':failure,
        'cumple_balance_y_combustible':failure is None and min_reserve>=0 and critical_end>=dry and full<=capacity and contact_ok and abs(residue)<.01,
        'capacidad_transferencia_verificada':all(c.get('capacidad_transferencia_verificada') is True for c in contacts),
        'configuracion_orbita':config,'nota':'Los contactos sin caudal son transferencias requeridas idealizadas, no una demostración de capacidad del cisterna. CAS≈IAS sólo al despreciar errores de instrumento/posición; conversión compresible ISA aplicada.',
        'pendiente':['Deck real de motor en órbita/contacto','Aceite, consumibles, relevo y fatiga de tripulación','Cisterna, receptáculo, compatibilidad y dispersión de rendezvous']}
