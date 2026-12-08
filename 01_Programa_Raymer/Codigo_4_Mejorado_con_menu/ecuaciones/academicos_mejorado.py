"""Cálculos académicos adicionales, con entradas y dominio explícitos.

Una función disponible no significa un análisis cerrado para el avión.
CFD 3D, evacuación y FEM de célula completa requieren modelos externos.
"""
import csv
import math
from pathlib import Path
import numpy as np
from .atmosfera import G


def positivo(x,name):
    if not isinstance(x,(float,int)) or not math.isfinite(x) or x<=0:
        raise ValueError(name+' debe ser positivo y finito')
    return float(x)


def mac_multitramo(paneles):
    """Semiala: y0,y1,c0,c1,x_le0,x_le1 [m], simétrica respecto al eje."""
    rows=[];last=None
    for p in paneles:
        y0,y1,c0,c1=[float(p[k]) for k in ('y0','y1','c0','c1')]
        if y0<0 or y1<=y0 or min(c0,c1)<=0:raise ValueError('Panel alar fuera de dominio')
        if last is not None and abs(last-y0)>1e-8:raise ValueError('Paneles no consecutivos')
        dy=y1-y0;area=dy*(c0+c1);lam=c1/c0
        mac=2*c0*(1+lam+lam*lam)/(3*(1+lam))
        ymac=y0+dy*(1+2*lam)/(3*(1+lam))
        x0=p.get('x_le0',0.);x1=p.get('x_le1',x0)
        xmac=x0+(x1-x0)*(ymac-y0)/dy
        rows.append({'superficie_m2':area,'mac_m':mac,'y_mac_m':ymac,'x_lemac_m':xmac})
        last=y1
    s=sum(r['superficie_m2'] for r in rows)
    if not s:raise ValueError('Se necesita al menos un panel')
    return {'superficie_m2':s,'b_m':2*last,'ar':(2*last)**2/s,
        **{k:sum(r[k]*r['superficie_m2'] for r in rows)/s for k in ('mac_m','y_mac_m','x_lemac_m')},
        'paneles':rows,'fuente':'Tema2 pp13–19; Zara p37. Área bruta calculada, no sustituye automáticamente Sref del fabricante.'}


def pendiente_datcom(ar,mach,flecha_50_deg,eta_perfil=1.,s_expuesta_s=1.,factor_fuselaje=1.):
    if not 0<=mach<1 or not 0<eta_perfil<=1.2 or not 0<s_expuesta_s<=1 or factor_fuselaje<=0:
        raise ValueError('Dominio DATCOM subsónico/área expuesta inválido')
    positivo(ar,'AR');beta=math.sqrt(1-mach*mach)
    body=factor_fuselaje
    slope=2*math.pi*ar/(2+math.sqrt(4+(ar*beta/eta_perfil)**2*(1+math.tan(math.radians(flecha_50_deg))**2/beta**2)))
    return {'cl_alpha_por_rad':slope*s_expuesta_s*body,'factor_fuselaje':body,
            'fuente':'Tema2 p37, método DATCOM; válido antes de la divergencia de resistencia, que debe comprobarse aparte'}


def cargas_elipticas(masa_kg,b_m,factor_carga=1.,puntos=101):
    """Cargas brutas de sustentación. No resta peso de ala/motores/combustible."""
    positivo(masa_kg,'masa');positivo(b_m,'envergadura');positivo(factor_carga,'factor carga')
    if puntos<10:raise ValueError('Se requieren al menos10 puntos de carga')
    y=np.linspace(0,b_m/2,puntos);q=4*masa_kg*G*factor_carga/(math.pi*b_m)*np.sqrt(np.maximum(0,1-(2*y/b_m)**2))
    shear=[];moment=[]
    for i,x in enumerate(y):
        shear.append(float(np.trapezoid(q[i:],y[i:])))
        moment.append(float(np.trapezoid(q[i:]*(y[i:]-x),y[i:])))
    return {'y_m':y.tolist(),'sustentacion_n_m':q.tolist(),'cortante_n':shear,'momento_nm':moment,
        'cortante_raiz_analitico_n':masa_kg*G*factor_carga/2,
        'momento_raiz_analitico_nm':masa_kg*G*factor_carga*b_m/(3*math.pi),
        'nota':'Carga aerodinámica elíptica ideal, no carga estructural neta. Añadir masas distribuidas/puntuales antes de dimensionar largueros.'}


def perfil_naca4(codigo,puntos=101):
    """Coordenadas de un perfil NACA4 especificado; no el perfil real del747."""
    code=str(codigo).zfill(4)
    if len(code)!=4 or not code.isdigit() or puntos<20:raise ValueError('Código NACA4/puntos inválidos')
    m=int(code[0])/100;p=int(code[1])/10;t=int(code[2:])/100
    if not 0<t<.4 or m and not 0<p<1:raise ValueError('Parámetros NACA4 inválidos')
    x=(1-np.cos(np.linspace(0,math.pi,puntos)))/2
    yt=5*t*(.2969*np.sqrt(x)-.1260*x-.3516*x*x+.2843*x**3-.1015*x**4)
    yc=np.zeros_like(x);slope=np.zeros_like(x)
    if m:
        left=x<p
        yc[left]=m/p**2*(2*p*x[left]-x[left]**2);yc[~left]=m/(1-p)**2*((1-2*p)+2*p*x[~left]-x[~left]**2)
        slope[left]=2*m/p**2*(p-x[left]);slope[~left]=2*m/(1-p)**2*(p-x[~left])
    theta=np.arctan(slope)
    return {'codigo':code,'x_superior':(x-yt*np.sin(theta)).tolist(),'y_superior':(yc+yt*np.cos(theta)).tolist(),
        'x_inferior':(x+yt*np.sin(theta)).tolist(),'y_inferior':(yc-yt*np.cos(theta)).tolist(),
        'nota':'Generación geométrica, sin polar viscosa, pérdida ni análisis CFD.'}


def aleron_datcom(cf_c,s_afectada_s,cl_alpha,cl_delta_perfil,kf,flecha_bisagra_deg,
                  y_medio_sobre_b,*,s_alerones_s=None,cl_p=None,delta_deg=10.,velocidad_m_s=None,b_m=None,huelgo=False):
    if not 0<cf_c<=1 or not 0<s_afectada_s<=1 or not 0<y_medio_sobre_b<.5:
        raise ValueError('Geometría de alerón inválida')
    positivo(cl_alpha,'CLalpha');positivo(cl_delta_perfil,'Cl_delta perfil');positivo(kf,'Kf')
    datcom=.9*kf*cl_delta_perfil*math.cos(math.radians(flecha_bisagra_deg))*s_afectada_s
    cap=(1.576*cf_c**3-3.458*cf_c**2+2.882*cf_c)*cl_alpha*s_afectada_s
    effective=min(datcom,cap)*(.85 if huelgo else 1.)
    # s_afectada_s es la SUMA de las dos superficies de ala afectadas.
    clda=effective*y_medio_sobre_b
    out={'dCL_ddelta_datcom_por_rad':datcom,'limite_hoerner_por_rad':cap,
         'cl_delta_aleron_por_rad':clda,'dCL_ddelta_efectivo_por_rad':effective,
         'CVA':(s_alerones_s*y_medio_sobre_b if s_alerones_s is not None else None),
         'fuente':'Tema3 pp4,13–16; s_afectada incluye ambas semialas; derivadas por radianes'}
    if cl_p is not None:
        if cl_p>=0:raise ValueError('El amortiguamiento Cl_p debe ser negativo')
        phat=-clda*math.radians(delta_deg)/cl_p
        out['p_adimensional']=phat
        if velocidad_m_s is not None and b_m is not None:
            out['p_rad_s']=phat*2*positivo(velocidad_m_s,'TAS')/positivo(b_m,'b')
            out['p_deg_s']=math.degrees(out['p_rad_s'])
    return out


def aeroelasticidad_aleron(q,s,b,kt_nm_rad,cl_p,cl_da,cl_theta,ratio_xp_yp,ratio_xa_ya,ratio_xt_yt,delta_deg):
    for value,name in ((q,'q'),(s,'S'),(b,'b'),(kt_nm_rad,'Kt')):positivo(value,name)
    if cl_p>=0 or cl_theta>=0:raise ValueError('Convención del apunte requiere Clp<0 y Cltheta<0')
    f=q*s*b/2;delta=math.radians(delta_deg)
    matrix=np.array([[cl_p,cl_theta],[-f*cl_p*ratio_xp_yp,kt_nm_rad-f*cl_theta*ratio_xt_yt]])
    rhs=np.array([-cl_da*delta,f*cl_da*ratio_xa_ya*delta])
    scale=np.max(np.abs(matrix),axis=1)
    normalized=matrix/scale[:,None]
    if np.linalg.cond(normalized)>1e12:raise ValueError('Sistema aeroelástico singular/cerca de divergencia')
    phat,theta=np.linalg.solve(normalized,rhs/scale)
    def boundary(ratio):
        den=s*b*cl_theta*(ratio-ratio_xt_yt)
        value=-2*kt_nm_rad/den if den else None
        return value if value is not None and value>0 else None
    return {'p_adimensional':float(phat),'theta_deg':math.degrees(theta),
            'q_inversion_pa':boundary(ratio_xa_ya),'q_divergencia_pa':boundary(ratio_xp_yp),
            'residuo_max':float(np.max(np.abs(matrix@np.array([phat,theta])-rhs))),
            'fuente':'Tema3 pp21–23, ecuaciones1.25–1.28; Kt en N·m/rad, NO kNm/grado'}


def scissors(x_cg,cl,cm0,xa,aw,ah,eta_h,downwash,lh_mac,clh_min,clh_max,
             margen_estatico=.05,ch_alpha=None,ch_delta=None,cl_delta_e=None):
    if not 0<=downwash<1 or min(aw,ah,eta_h,lh_mac)<=0 or clh_min>=0 or clh_max<=0:
        raise ValueError('Derivadas/cola fuera de dominio en scissors')
    free=None
    if all(v is not None for v in (ch_alpha,ch_delta,cl_delta_e)):
        if ch_delta==0:raise ValueError('CH_delta no puede ser cero')
        free=ah-cl_delta_e*ch_alpha/ch_delta
        if free<=0:raise ValueError('Pendiente a mando libre no positiva')
    rows=[]
    for x in x_cg:
        moment=cm0+(x-xa)*cl
        lim=clh_min if moment<0 else clh_max
        control=max(0.,moment/(eta_h*lh_mac*lim))
        fixed=max(0.,(x+margen_estatico-xa)*aw/(eta_h*ah*(1-downwash)*lh_mac))
        floating=max(0.,(x+margen_estatico-xa)*aw/(eta_h*free*(1-downwash)*lh_mac)) if free else None
        rows.append({'xcg_mac':x,'sh_s_control':control,'sh_s_estabilidad_fijo':fixed,
            'sh_s_estabilidad_libre':floating,'sh_s_requerido':max(control,fixed,floating or 0.)})
    return {'curvas':rows,'CLalpha_H_libre_por_rad':free,
            'fuente':'Tema4 pp39–54: punto neutro, margen estático, trim y scissors. Geometría/derivadas lineales prescritas; no fuerzas reales en la palanca.'}


def derivadas_vtp(sv_s,lv_b,zv_b,a_v,eta_v,sidewash,tau_r):
    if min(sv_s,lv_b,a_v,eta_v,tau_r)<=0 or not 0<=sidewash<1:raise ValueError('Entradas VTP inválidas')
    cyb=-eta_v*a_v*sv_s*(1-sidewash);cyd=eta_v*a_v*sv_s*tau_r
    return {'cy_beta':cyb,'cn_beta':-lv_b*cyb,'cl_beta':zv_b*cyb,
        'cy_delta_r':cyd,'cn_delta_r':-lv_b*cyd,'cl_delta_r':zv_b*cyd,
        'convencion':'Ejes cuerpo X delante,Y derecha,Z abajo; zv_b positivo por encima del CG. Delta_r positivo produce fuerza +Y.',
        'fuente':'Tema5 pp24–31; aproximación de contribución de la cola, no incluye fuselaje/ala'}


def trim_lateral(derivadas,masa_kg,q,s,b,momento_motor_nm=0.,phi_deg=0.,cy_externo=0.,cl_externo=0.):
    """Resuelve beta, delta_a, delta_r para un banco FIJADO; tres ecuaciones."""
    if min(masa_kg,q,s,b)<=0:raise ValueError('Estado de trim lateral inválido')
    keys=[['cy_beta','cy_delta_a','cy_delta_r'],['cl_beta','cl_delta_a','cl_delta_r'],['cn_beta','cn_delta_a','cn_delta_r']]
    matrix=np.array([[derivadas[k] for k in row] for row in keys],dtype=float)
    rhs=-np.array([masa_kg*G*math.sin(math.radians(phi_deg))/(q*s)+cy_externo,
                   cl_externo,momento_motor_nm/(q*s*b)])
    if np.linalg.cond(matrix)>1e10:raise ValueError('Derivadas no permiten equilibrio lateral único')
    answer=np.linalg.solve(matrix,rhs)
    return dict(zip(('beta_deg','delta_a_deg','delta_r_deg'),map(math.degrees,answer)),
                residuo_max=float(np.max(np.abs(matrix@answer-rhs))),
                fuente='Tema5 pp33–41; equilibrio lineal, no demostración VMC ni viento cruzado certificado')


def trim_viento_cruzado(derivadas,masa_kg,q,s,b,tas_m_s,viento_desde_derecha_m_s,
                       momento_motor_nm=0.,limite_banco_deg=5.,limite_aleron_deg=20.,limite_timon_deg=25.):
    """Aproximación estacionaria con eje longitudinal alineado con la pista.

    Ejes cuerpo y signos como trim_lateral. Resuelve sin(phi),delta_a,delta_r
    para beta=-asin(viento/TAS). No simula transición de crab ni toma.
    """
    if min(masa_kg,q,s,b,tas_m_s)<=0 or abs(viento_desde_derecha_m_s)>=tas_m_s:
        raise ValueError('Estado/viento cruzado fuera de dominio')
    beta=-math.asin(viento_desde_derecha_m_s/tas_m_s)
    matrix=np.array([[masa_kg*G/(q*s),derivadas['cy_delta_a'],derivadas['cy_delta_r']],
        [0.,derivadas['cl_delta_a'],derivadas['cl_delta_r']],
        [0.,derivadas['cn_delta_a'],derivadas['cn_delta_r']]])
    rhs=-np.array([derivadas['cy_beta']*beta,derivadas['cl_beta']*beta,
        derivadas['cn_beta']*beta+momento_motor_nm/(q*s*b)])
    if np.linalg.cond(matrix)>1e10:raise ValueError('Equilibrio de viento cruzado singular')
    sinphi,da,dr=np.linalg.solve(matrix,rhs)
    if abs(sinphi)>1:raise ValueError('No existe banco real para el equilibrio requerido')
    phi=math.degrees(math.asin(sinphi));da=math.degrees(da);dr=math.degrees(dr)
    return {'beta_deg':math.degrees(beta),'phi_deg':phi,'delta_a_deg':da,'delta_r_deg':dr,
        'cumple_limites_declarados':abs(phi)<=limite_banco_deg and abs(da)<=limite_aleron_deg and abs(dr)<=limite_timon_deg,
        'residuo_max':float(np.max(np.abs(matrix@np.array([sinphi,math.radians(da),math.radians(dr)])-rhs))),
        'fuente':'Tema5 p41; equilibrio lineal de fuerzas y momentos, beta geométrico con eje alineado con pista',
        'nota':'Requiere derivadas del avión y límites de mando reales. No es viento cruzado demostrado ni certificación.'}


def cabina_lopa(npax,asientos_fila,ancho_asiento_m,paso_m,pasillos,ancho_pasillo_m,
                longitud_servicios_m,holgura_lateral_m=.1,cubiertas=1):
    if any(type(x) is not int or x<=0 for x in (npax,asientos_fila,cubiertas)) or pasillos<0:
        raise ValueError('Número de plazas, filas/cubiertas o pasillos inválido')
    for x in (ancho_asiento_m,paso_m,ancho_pasillo_m):positivo(x,'Dimensión de cabina')
    if min(longitud_servicios_m,holgura_lateral_m)<0:raise ValueError('Holguras no negativas')
    filas=math.ceil(npax/(asientos_fila*cubiertas))
    width=asientos_fila*ancho_asiento_m+pasillos*ancho_pasillo_m+2*holgura_lateral_m
    length=filas*paso_m+longitud_servicios_m
    return {'filas_por_cubierta':filas,'plazas_disponibles':filas*asientos_fila*cubiertas,
        'ancho_util_requerido_m':width,'longitud_util_requerida_m':length,'area_util_m2':width*length*cubiertas,
        'fuente':'Tema6: geometría LOPA y áreas de servicio; cubiertas idénticas simplificadas',
        'pendiente':['Distribución real de áreas VVIP/descanso, accesibilidad y circulación','Puertas, capacidad de salida y demostración de evacuación','Sección estructural, bodegas y sistemas']}


def tren_estatico(masa_kg,x_cg,z_cg,x_nose,x_main,via_m,x_cola=None,h_cola=None):
    if min(masa_kg,z_cg,via_m)<=0 or not x_nose<x_cg<x_main:raise ValueError('CG debe quedar entre tren delantero y principal')
    fn=(x_main-x_cg)/(x_main-x_nose);weight=masa_kg*G
    # Polígono triangular de apoyo: distancia perpendicular a cada borde.
    points=[(x_nose,0.),(x_main,via_m/2),(x_main,-via_m/2)]
    distances=[]
    for p1,p2 in zip(points,points[1:]+points[:1]):
        dx,dy=p2[0]-p1[0],p2[1]-p1[1]
        distances.append(abs(dx*(0-p1[1])-dy*(x_cg-p1[0]))/math.hypot(dx,dy))
    return {'fraccion_morro':fn,'reaccion_morro_n':fn*weight,'reaccion_principal_n':(1-fn)*weight,
        'angulo_vuelco_min_deg':math.degrees(math.atan(min(distances)/z_cg)),
        'angulo_tipback_deg':math.degrees(math.atan((x_main-x_cg)/z_cg)),
        'angulo_contacto_cola_deg':math.degrees(math.atan(h_cola/(x_cola-x_main))) if x_cola is not None and h_cola is not None and x_cola>x_main else None,
        'fuente':'Estática de cargas y polígono de apoyo; Memoria_trabajo_aeronaves, apartado tren; no dimensiona amortiguadores/frenos'}


def lifting_line(s,b,taper,alpha_deg,alpha0_deg=0.,torsion_punta_deg=0.,mach=0.,n=20,eliptica=False):
    """Prandtl por colocación; subsónico bajo, sin onda ni viscosidad."""
    if not 0<=mach<=.7 or not 6<=n<=100 or min(s,b,taper)<=0:raise ValueError('Lifting line: M<=.7,6<=N<=100 y geometría positiva')
    theta=np.arange(1,n+1)*math.pi/(n+1);eta=np.abs(np.cos(theta));ar=b*b/s
    chord=(4*s/(math.pi*b)*np.sin(theta) if eliptica else 2*s/(b*(1+taper))*(1-(1-taper)*eta))
    a0=2*math.pi/math.sqrt(1-mach*mach)
    harmonic=np.arange(1,n+1)
    matrix=np.sin(theta[:,None]*harmonic[None,:])*(harmonic[None,:]/np.sin(theta[:,None])+4*b/(a0*chord[:,None]))
    rhs=np.radians(alpha_deg-alpha0_deg+torsion_punta_deg*eta)
    coeff=np.linalg.solve(matrix,rhs)
    cl=math.pi*ar*coeff[0];cdi=math.pi*ar*np.sum(harmonic*coeff**2)
    return {'CL':float(cl),'CDi':float(cdi),'e_inducido':float(cl*cl/(math.pi*ar*cdi)) if cdi else None,
        'coeficientes_fourier':coeff.tolist(),'y_m':(b/2*np.cos(theta)).tolist(),
        'gamma_sobre_V_m':(2*b*(np.sin(theta[:,None]*harmonic[None,:])@coeff)).tolist(),
        'fuente':'Línea sustentadora lineal de Prandtl; método potencial de bajo orden, NO CFD ni polar transónica del 747'}


def viga_fem(longitud_m,ei_n_m2,carga_n_m=0.,carga_punta_n=0.,elementos=20,masa_lineal_kg_m=None):
    """FEM1D Euler–Bernoulli, empotrada-libre, EI constante, unidades SI."""
    length=positivo(longitud_m,'longitud');ei=positivo(ei_n_m2,'EI')
    if not 2<=elementos<=200:raise ValueError('Elementos debe estar entre2y200')
    le=length/elementos;size=2*(elementos+1);K=np.zeros((size,size));F=np.zeros(size);M=np.zeros_like(K)
    local=ei/le**3*np.array([[12,6*le,-12,6*le],[6*le,4*le*le,-6*le,2*le*le],[-12,-6*le,12,-6*le],[6*le,2*le*le,-6*le,4*le*le]])
    force=carga_n_m*le/2*np.array([1,le/6,1,-le/6])
    mass=(masa_lineal_kg_m or 1.)*le/420*np.array([[156,22*le,54,-13*le],[22*le,4*le*le,13*le,-3*le*le],[54,13*le,156,-22*le],[-13*le,-3*le*le,-22*le,4*le*le]])
    for i in range(elementos):
        ids=np.arange(2*i,2*i+4);K[np.ix_(ids,ids)]+=local;F[ids]+=force;M[np.ix_(ids,ids)]+=mass
    F[-2]+=carga_punta_n;d=np.zeros(size);d[2:]=np.linalg.solve(K[2:,2:],F[2:])
    reaction=K@d-F;frequencies=[]
    if masa_lineal_kg_m is not None:
        positivo(masa_lineal_kg_m,'masa lineal')
        values=np.linalg.eigvals(np.linalg.solve(M[2:,2:],K[2:,2:])).real
        frequencies=(np.sqrt(np.sort(values[values>0]))/(2*math.pi))[:6].tolist()
    return {'x_m':np.linspace(0,length,elementos+1).tolist(),'flecha_m':d[::2].tolist(),
        'giro_rad':d[1::2].tolist(),'cortante_raiz_n':float(reaction[0]),'momento_raiz_nm':float(reaction[1]),
        'frecuencias_hz':frequencies,'fuente':'FEM1D de viga lineal; no sustituye FEM de célula ni verifica pandeo/fatiga/compuestos'}


def modos_lineales(matrix):
    A=np.asarray(matrix,dtype=float)
    if A.ndim!=2 or A.shape[0]!=A.shape[1] or not np.all(np.isfinite(A)):raise ValueError('Matriz A debe ser cuadrada y finita')
    modes=[]
    for value in np.linalg.eigvals(A):
        wn=abs(value)
        modes.append({'real_s_inv':float(value.real),'imaginaria_rad_s':float(value.imag),
            'frecuencia_natural_rad_s':float(wn),'amortiguamiento':float(-value.real/wn) if wn else None,
            'estable':bool(value.real<0)})
    return {'modos':modes,'todos_estables':all(m['estable'] for m in modes),
            'nota':'Derivadas/matriz y significado de estados son entradas; no asigna nombres phugoid/Dutch-roll sin identificar el modelo'}


def balance_sistemas(cargas,capacidad_generador_kw,numero_generadores,horas,masa_agua_persona_dia_kg=0.,personas=0):
    demand=sum(positivo(r['potencia_kw'],'potencia')*r.get('simultaneidad',1.) for r in cargas)
    heat=sum(r['potencia_kw']*r.get('simultaneidad',1.)*r.get('fraccion_calor',1.) for r in cargas)
    if any(not 0<=r.get('simultaneidad',1.)<=1 or not 0<=r.get('fraccion_calor',1.)<=1 for r in cargas):raise ValueError('Factores de sistemas fuera de [0,1]')
    if type(numero_generadores) is not int or numero_generadores<1 or horas<0:raise ValueError('Generadores/horas inválidos')
    positivo(capacidad_generador_kw,'capacidad de generador')
    return {'demanda_kw':demand,'calor_a_extraer_kw':heat,'energia_mision_kwh':demand*horas,
        'margen_n_1_kw':(numero_generadores-1)*capacidad_generador_kw-demand,
        'agua_kg':masa_agua_persona_dia_kg*personas*horas/24,
        'nota':'Balance estacionario con simultaneidades declaradas; no demuestra compatibilidad electromagnética ni capacidad de enfriamiento'}


def costes_partidas(partidas,numero_aviones):
    if type(numero_aviones) is not int or numero_aviones<=0:raise ValueError('Número de aeronaves debe ser entero positivo')
    if any(r['coste_unitario']<0 or r.get('cantidad',1)<0 for r in partidas):raise ValueError('Costes y cantidades no negativos')
    recurring=sum(r['coste_unitario']*r.get('cantidad',1) for r in partidas if r.get('tipo','recurrente')=='recurrente')
    development=sum(r['coste_unitario']*r.get('cantidad',1) for r in partidas if r.get('tipo')=='desarrollo')
    return {'recurrente_por_avion':recurring,'desarrollo':development,'programa':development+numero_aviones*recurring,
        'medio_por_avion':recurring+development/numero_aviones,
        'nota':'Moneda/año base deben declararse en las entradas. No se han inventado coeficientes DAPCA ni aplicado precios actuales.'}


def importar_polar(path,referencia_area_m2):
    """Importa CFD/ensayo: columnas CL;CD y área explícita. Ajuste propio."""
    positivo(referencia_area_m2,'Sref')
    with Path(path).open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f,delimiter=';'))
    x=np.array([float(r['CL'])**2 for r in rows]);y=np.array([float(r['CD']) for r in rows])
    if len(rows)<3 or not np.all(np.isfinite(x+y)) or np.ptp(x)==0:raise ValueError('Se requieren al menos3 puntos de polar distintos y finitos')
    k,cd0=np.linalg.lstsq(np.column_stack([x,np.ones(len(x))]),y,rcond=None)[0]
    if min(k,cd0)<=0:raise ValueError('Polar importada no admite ajuste parabólico físico')
    prediction=cd0+k*x
    return {'cd0':float(cd0),'k':float(k),'Sref_m2':referencia_area_m2,
        'rmse_CD':float(np.sqrt(np.mean((y-prediction)**2))),'CL_min':min(float(r['CL']) for r in rows),'CL_max':max(float(r['CL']) for r in rows),
        'fuente':str(Path(path).resolve()),'nota':'Importación y ajuste propios a CFD/ensayo; no ejecución de un solver CFD'}


def evaluar_academicos(cfg,result,root=None):
    opts=cfg.get('academicos',{});out={}
    references=dict(result)
    references.setdefault('m0_kg',result.get('mtow_kg'))
    for name,field in [('S_m2','superficie_m2'),('b_m','envergadura_m')]:
        references.setdefault(name,result.get('geometria',{}).get('ala',{}).get(field))
    functions={'ala_multitramo':(mac_multitramo,'Tema2 pp13–19'),
        'pendiente_ala':(pendiente_datcom,'Tema2 p37'),'aleron':(aleron_datcom,'Tema3 pp4,13–16'),
        'aeroelasticidad':(aeroelasticidad_aleron,'Tema3 pp21–23'),'scissors':(scissors,'Tema4 pp39–54'),
        'vtp':(derivadas_vtp,'Tema5 pp24–31'),'trim_lateral':(trim_lateral,'Tema5 pp33–41'),
        'viento_cruzado':(trim_viento_cruzado,'Tema5 p41'),
        'cabina':(cabina_lopa,'Tema6'),'tren':(tren_estatico,'Memoria: tren'),
        'lifting_line':(lifting_line,'Memoria: aerodinámica3D, aproximación de bajo orden'),
        'perfil_naca4':(perfil_naca4,'Memoria: definición de perfil; alternativa geométrica explícita'),
        'cargas_ala':(cargas_elipticas,'Tema2: cargas del ala; idealización elíptica'),
        'estructura_1d':(viga_fem,'Memoria: estructura, idealización1D'),'dinamica':(modos_lineales,'Memoria: estabilidad dinámica'),
        'sistemas':(balance_sistemas,'Zara: balances de misión'),'costes':(costes_partidas,'Memoria: costes')}
    for key,(fn,source) in functions.items():
        if key not in opts:
            out[key]={'estado':'pendiente_datos','fuente':source,'funcion':fn.__name__}
            continue
        try:
            def bind(value):
                if isinstance(value,str) and value.startswith('@'):
                    current=references
                    for part in value[1:].split('.'):current=current[part]
                    return current
                if isinstance(value,dict):return {k:bind(v) for k,v in value.items()}
                if isinstance(value,list):return [bind(x) for x in value]
                return value
            data=bind(opts[key])
            answer=fn(data) if key in ('ala_multitramo','dinamica') else fn(**data)
            out[key]={'estado':'calculado','fuente':source,'resultado':answer,'entradas':data}
        except (ValueError,TypeError,KeyError,np.linalg.LinAlgError) as exc:
            out[key]={'estado':'entrada_invalida','fuente':source,'error':str(exc)}
    if opts.get('polar_externa'):
        try:
            spec=opts['polar_externa'];p=Path(spec['archivo'])
            if not p.is_absolute():p=Path(root)/p
            out['polar_externa']={'estado':'calculado','resultado':importar_polar(p,spec['Sref_m2'])}
        except (OSError,ValueError,TypeError,KeyError) as exc:
            out['polar_externa']={'estado':'entrada_invalida','error':str(exc)}
    else:out['polar_externa']={'estado':'pendiente_datos','nota':'CFD3D/ensayo requiere archivo externo y condiciones de referencia.'}
    out['certificacion']={'estado':'fuera_alcance','nota':'Los cálculos no demuestran certificación, evacuación, EMC, seguridad de sistemas ni resistencia última de la célula completa.'}
    return out
