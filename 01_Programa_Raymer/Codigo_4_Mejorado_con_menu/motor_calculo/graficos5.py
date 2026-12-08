"""Diagnóstico visual de Código 5. Ausencia de evidencia nunca equivale a cero.

API: generar5(result,cfg,audit,models,sens,tables,out) -> list[Path PNG].
No ejecuta el solver ni infiere un engine deck; consume resultados documentados.
"""
import hashlib
import json
import math
from pathlib import Path
import textwrap


BLUE='#245d80'
ORANGE='#bf7533'
RED='#b34f51'
GREEN='#367b69'
GRAY='#747f8d'


def numeric(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def number(value):
    return float(value) if numeric(value) else float('nan')


def rows(value):
    if isinstance(value,list):return [r for r in value if isinstance(r,dict)]
    if isinstance(value,dict):return rows(value.get('filas',value.get('casos',[])))
    return []


def title(key):
    return str(key).replace('_',' ')


def generar5(result,cfg,audit,models,sens,tables,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    diag=result.get('diagnostico5',{})
    if not isinstance(diag,dict):diag={}
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,
        'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,
        'grid.alpha':.18,'figure.facecolor':'white','savefig.dpi':165,'svg.fonttype':'none'})
    paths=[];manifest=[]

    def missing(ax,message='NO DISPONIBLE: no se calculó esta evidencia.'):
        ax.text(.5,.5,textwrap.fill(message,58),transform=ax.transAxes,ha='center',va='center',
            fontsize=11,color=GRAY,bbox={'facecolor':'#f0f3f7','edgecolor':'none','pad':12})
        ax.set_xticks([]);ax.set_yticks([])

    def save(fig,name,heading,note):
        fig.suptitle(heading,x=.02,ha='left',fontsize=14,fontweight='bold')
        wrapped=textwrap.fill(note,132)
        bottom=max(.13,.045+.028*len(wrapped.splitlines()))
        fig.text(.02,.02,wrapped,fontsize=9,color='#4d6071',va='bottom')
        fig.tight_layout(rect=(.01,bottom,.99,.91))
        png=out/(name+'.png');svg=out/(name+'.svg')
        fig.savefig(png,facecolor='white');fig.savefig(svg,facecolor='white');plt.close(fig)
        paths.append(png)
        manifest.append({'id':name,'titulo':heading,'nota':note,'png':png.name,'svg':svg.name,
                         'sha256_png':hashlib.sha256(png.read_bytes()).hexdigest()})

    # La malla completa es evidencia distinta del punto único usado en el cierre.
    d=diag.get('matching') or result.get('diagrama',{})
    d=d if isinstance(d,dict) else {}
    x=d.get('ws_n_m2',[]);x=x if isinstance(x,list) else []
    curves=d.get('curvas_tw',{})
    curves=curves if isinstance(curves,dict) else {}
    point=result.get('punto_diseno',{})
    fig,ax=plt.subplots(figsize=(11.5,6.6))
    valid_x=[v for v in x if numeric(v)]
    if valid_x:
        for key,vals in curves.items():
            if isinstance(vals,list) and len(vals)==len(x):
                ax.plot([number(v) for v in x],[number(v) for v in vals],lw=1.5,
                    marker='o' if len(x)==1 else None,label=title(key))
        env=d.get('envolvente_tw',[])
        if isinstance(env,list) and len(env)==len(x):
            margin=cfg.get('seleccion',{}).get('margen_tw',0.)
            lower=cfg.get('seleccion',{}).get('tw_min',0.)
            top=cfg.get('seleccion',{}).get('tw_max')
            e=[max(lower,v*(1+margin)) if numeric(v) else float('nan') for v in env]
            ax.plot(x,e,'k--',lw=2,label='Envolvente con margen configurado')
            lo=d.get('limite_ws_min_envergadura',min(valid_x));hi=d.get('limite_ws_max_con_margen',max(valid_x))
            if numeric(top) and len(x)>1:
                ax.fill_between(x,e,top,where=[numeric(v) and lo<=v<=hi and numeric(z) and z<=top for v,z in zip(x,e)],
                    color=GREEN,alpha=.12,label='Región de restricciones dibujadas')
        for label,value in (d.get('limites_ws_max') or {}).items():
            if numeric(value):ax.axvline(value,color=GRAY,lw=.9,ls=':',label='Límite '+title(label))
        if numeric(point.get('ws_n_m2')) and numeric(point.get('tw')):
            ax.scatter([point['ws_n_m2']],[point['tw']],marker='*',s=165,color=RED,zorder=8,label='Punto del cierre')
        if len(valid_x)==1:
            pad=max(100.,abs(valid_x[0])*.05);ax.set_xlim(valid_x[0]-pad,valid_x[0]+pad)
            ax.text(.02,.98,'Sólo un W/S evaluado: no es una curva de matching completa.',transform=ax.transAxes,va='top',color=RED,fontsize=9)
        ax.set(xlabel='W₀/S [N/m²]',ylabel='T_SL / W₀ neto instalado [–]')
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.14),ncol=3,fontsize=7.5)
    else:missing(ax,'NO DISPONIBLE: falta una malla de restricciones. No se reconstruye una curva desde el punto seleccionado.')
    if valid_x:
        pad=max(100.,.025*(max(valid_x)-min(valid_x)))
        ax.set_xlim(min(valid_x)-pad,max(valid_x)+pad)
    save(fig,'01_matching_completo','Restricciones de actuaciones y selección del caso',
        'Las curvas se leen del diagnóstico del cierre; no se generan interpolando un único punto. La región sombreada sólo representa estas restricciones y márgenes, no una certificación ni una optimización global.')

    req=rows(diag.get('razones_empuje'))
    fig,ax=plt.subplots(figsize=(11,max(5,.37*len(req)+2)))
    if req and any(numeric(r.get('tw_requerido')) for r in req):
        y=list(range(len(req)));labels=[textwrap.fill(title(r.get('restriccion','Sin nombre')),32) for r in req]
        ax.barh(y,[number(r.get('tw_requerido')) for r in req],height=.65,color=BLUE,label='T/W requerido')
        ax.scatter([number(r.get('tw_con_margen')) for r in req],y,color=ORANGE,marker='|',s=180,label='Con margen')
        ax.scatter([number(r.get('tw_disponible')) for r in req],y,color=GREEN,marker='D',s=35,label='T/W seleccionado/disponible')
        ax.set_yticks(y,labels);ax.invert_yaxis();ax.set_xlabel('T/W de referencia [–]')
        for i,row in enumerate(req):
            if row.get('gobernante'):ax.get_yticklabels()[i].set_color(RED)
        ax.legend(loc='best',fontsize=9)
    else:missing(ax)
    save(fig,'02_razones_empuje','Qué condición gobierna el empuje de referencia',
        'Comparar demanda, margen y selección por restricción. El nombre gobernante no demuestra por sí solo disponibilidad de empuje durante toda la trayectoria; revisar también los estados de motor.')

    motor=rows(diag.get('margenes_motor'));cruise=rows(diag.get('crucero_motor'))
    fig,axes=plt.subplots(2,1,figsize=(11,7),sharex=True)
    if motor and any(numeric(r.get('tiempo_s')) and (numeric(r.get('ratio')) or numeric(r.get('margen_n'))) for r in motor):
        groups=list(dict.fromkeys(str(r.get('rating','rating no documentado')) for r in motor))
        colors=[BLUE,ORANGE,GREEN,GRAY,RED]
        for color,group in zip(colors,groups):
            group_rows=[r for r in motor if str(r.get('rating','rating no documentado'))==group]
            axes[0].scatter([number(r.get('tiempo_s'))/3600 for r in group_rows],[number(r.get('ratio')) for r in group_rows],s=9,color=color,label=group)
            axes[1].scatter([number(r.get('tiempo_s'))/3600 for r in group_rows],[number(r.get('margen_n'))/1000 for r in group_rows],s=9,color=color)
        axes[0].axhline(1,color=RED,ls='--',label='Requerido = disponible')
        axes[1].axhline(0,color=RED,ls='--');axes[0].legend(fontsize=8)
        axes[0].set_ylabel('T requerido / T disponible [–]');axes[1].set_ylabel('Disponible − requerido [kN]')
        axes[1].set_xlabel('Tiempo desde inicio [h]')
    else:
        for ax in axes:missing(ax,'NO DISPONIBLE: faltan estados con empuje requerido y disponible, rating y motores operativos.')
    save(fig,'03_margenes_motor','Márgenes del motor por estados de vuelo',
        'Ratio >1 o margen <0 identifica insuficiencia en el rating/motores operativos declarados. Un límite de rating o motor no documentado no debe interpretarse como margen acreditado. No se ha obtenido un deck real por generar esta figura.')

    fig,axes=plt.subplots(1,2,figsize=(11,5.3))
    if cruise:
        tx=[number(r.get('tiempo_s'))/3600 for r in cruise]
        throttle=[number(r.get('throttle',r.get('ratio'))) for r in cruise]
        axes[0].scatter(tx,throttle,s=12,color=BLUE);axes[0].axhline(1,color=RED,ls='--')
        axes[0].set(xlabel='Tiempo [h]',ylabel='Demanda / disponible [–]',title='Utilización del empuje declarado')
        axes[1].scatter(tx,[number(r.get('tsfc_h_inv')) for r in cruise],s=12,color=ORANGE)
        axes[1].set(xlabel='Tiempo [h]',ylabel='TSFC normalizada [1/h]',title='TSFC usada por el cálculo')
        if not any(numeric(r.get('tsfc_h_inv')) for r in cruise):missing(axes[1],'NO DISPONIBLE: la tabla de crucero no contiene TSFC.')
    else:
        for ax in axes:missing(ax,'NO DISPONIBLE: no se documentó el diagnóstico de crucero.')
    save(fig,'04_crucero_motor','Crucero: utilización del motor y consumo específico',
        'La demanda/disponibilidad no es una posición física de palanca salvo que el modelo la defina así. La TSFC trazada es la usada; un mapa sintético independiente del rating o throttle no queda validado por este gráfico.')

    mission=result.get('mision',{});states=rows(mission.get('estados_trayectoria'));logs=rows(mission.get('segmentos'))
    fig,axes=plt.subplots(2,1,figsize=(11,7.1),sharex=True)
    if states:
        time=[number(r.get('tiempo_s'))/3600 for r in states]
        mass=[number(r.get('masa_kg'))/1000 for r in states]
        dry=mission.get('masa_seca_kg')
        fuel=[number(r.get('combustible_kg',r.get('masa_kg')-dry if numeric(r.get('masa_kg')) and numeric(dry) else None))/1000 for r in states]
    elif logs:
        time=[0.];mass=[number(logs[0].get('masa_inicio_kg'))/1000]
        fuel=[number(mission.get('combustible_inicial_kg',mission.get('combustible_vuelo_kg')))/1000];elapsed=0.
        for row in logs:
            elapsed+=row.get('duracion_s',0.) if numeric(row.get('duracion_s',0.)) else 0.
            time.append(elapsed/3600);mass.append(number(row.get('masa_fin_kg'))/1000);fuel.append(number(row.get('combustible_fin_kg'))/1000)
    else:time=[];mass=[];fuel=[]
    if time:
        axes[0].plot(time,mass,color=BLUE);axes[1].plot(time,fuel,color=ORANGE,label='Combustible a bordo')
        final=mission.get('reserva_final_exigida_kg')
        if numeric(final):axes[1].axhline(final/1000,color=GRAY,ls='--',label='Reserva final + contingencia')
        capacity=result.get('geometria',{}).get('combustible',{}).get('capacidad_kg')
        if numeric(capacity):axes[1].axhline(capacity/1000,color=RED,ls=':',label='Capacidad geométrica')
        events=rows(mission.get('eventos_reabastecimiento'))
        for event in events:
            start=event.get('tiempo_inicio_s');duration=event.get('duracion_s')
            if numeric(start) and numeric(duration):
                event_color=GREEN if event.get('contacto_exitoso') is True else RED if event.get('contacto_exitoso') is False else GRAY
                for ax in axes:ax.axvspan(start/3600,(start+duration)/3600,color=event_color,alpha=.18)
                event_label=('Éxito' if event.get('contacto_exitoso') is True else 'Fallo' if event.get('contacto_exitoso') is False else 'Estado no disponible')
                if numeric(event.get('neto_kg')):event_label+=f" · {event['neto_kg']/1000:.1f} t netas"
                axes[1].text((start+duration/2)/3600,.97,event_label,transform=axes[1].get_xaxis_transform(),rotation=90,ha='center',va='top',fontsize=7,color=event_color)
        elapsed=0.;reserve_start=None
        for row in logs:
            if row.get('grupo')=='reserva' and reserve_start is None:reserve_start=elapsed/3600
            elapsed+=row.get('duracion_s',0.) if numeric(row.get('duracion_s',0.)) else 0.
        if reserve_start is not None:
            for ax in axes:ax.axvspan(reserve_start,max(time),color=GRAY,alpha=.10)
        axes[0].set_ylabel('Masa total [t]');axes[1].set_ylabel('Combustible [t]');axes[1].set_xlabel('Tiempo de misión y reservas [h]');axes[1].legend(fontsize=8)
        summary=[]
        for key,label in [('combustible_inicial_kg','Inicial'),('combustible_recibido_kg','Recibido neto'),('combustible_consumido_kg','Consumido'),('combustible_final_kg','Final')]:
            if numeric(mission.get(key)):summary.append(f"{label} {mission[key]/1000:.2f} t")
        if summary:axes[0].set_title(' · '.join(summary),fontsize=9)
        if not any(numeric(v) for v in mass):missing(axes[0],'NO DISPONIBLE: falta masa en los estados.')
        if not any(numeric(v) for v in fuel):missing(axes[1],'NO DISPONIBLE: falta combustible a bordo en los estados.')
    else:
        for ax in axes:missing(ax)
    save(fig,'05_masa_combustible','Masa, combustible, contactos y reservas',
        'Inicial + recibido neto − consumido − final debe cerrar. El combustible recibido no se suma al MTOW inicial; un contacto fallido puede consumir sin transferir. Sombreado gris: segmentos de reserva; contactos verdes/rojos según éxito documentado.')

    components=rows(result.get('pesos',{}).get('componentes',result.get('reparto_vacio')))
    fig,ax=plt.subplots(figsize=(11,max(5,.30*len(components)+2)))
    if components:
        y=list(range(len(components)));vals=[number(r.get('masa_kg'))/1000 for r in components]
        bars=ax.barh(y,vals,color=[ORANGE if r.get('categoria') in ('crew','delta_vvip') else BLUE for r in components])
        ax.set_yticks(y,[textwrap.fill(title(r.get('grupo','Sin nombre')),34) for r in components]);ax.invert_yaxis();ax.bar_label(bars,fmt='%.2f',padding=3,fontsize=8)
        ax.set_xlabel('Masa [t]')
    else:missing(ax)
    save(fig,'06_componentes','Partidas de masa y convención del peso vacío',
        'Las partidas son las del método seleccionado. We sin crew, OEW con crew y aumentos de configuración deben distinguirse. Un reparto escalado desde un ancla o un OEW introducido manualmente no valida masas por componentes ni estaciones de CG.')

    cap=rows(diag.get('capacidad_tanques'))
    fig,ax=plt.subplots(figsize=(11,max(5,.4*len(cap)+2)))
    usable=[r for r in cap if numeric(r.get('valor')) and numeric(r.get('limite')) and r['limite']>0]
    if usable:
        ratios=[r['valor']/r['limite'] for r in usable];y=list(range(len(usable)))
        ax.barh(y,ratios,color=[GREEN if r.get('cumple') is True else RED if r.get('cumple') is False else GRAY for r in usable])
        ax.axvline(1,color=RED,ls='--');ax.set_yticks(y,[textwrap.fill(str(r.get('magnitud','Sin nombre')),38) for r in usable]);ax.invert_yaxis()
        ax.set_xlabel('Valor / límite declarado [–]')
        for i,r in enumerate(usable):ax.annotate(f"{r['valor']:.3g} / {r['limite']:.3g} {r.get('unidad','')}",(ratios[i],i),xytext=(5,0),textcoords='offset points',va='center',fontsize=8)
        ax.set_xlim(0,max(ratios+[1])*1.40)
    else:missing(ax,'NO DISPONIBLE: no hay comparaciones de capacidad con valor y límite positivos documentados.')
    save(fig,'07_capacidades','Capacidad de combustible, tanques y límites',
        'Rojo indica incumplimiento declarado; gris, evaluación no documentada. El sentido de cada límite y su origen están en la tabla CSV. Capacidad geométrica no equivale automáticamente a combustible utilizable ni a un tanque estructural certificado.')

    stability=result.get('estabilidad',{});cg=rows(stability.get('casos_cg'));trim=rows(stability.get('trim'))
    fig,axes=plt.subplots(1,2,figsize=(11.5,5.8))
    if cg:
        axes[0].scatter([number(r.get('x_cg_mac'))*100 for r in cg],[number(r.get('masa_kg'))/1000 for r in cg],s=9,color=BLUE,alpha=.6)
        np_mac=stability.get('x_np_mac');minimum=cfg.get('estabilidad',{}).get('margen_estatico_min')
        if numeric(np_mac):axes[0].axvline(np_mac*100,color=ORANGE,label='Punto neutro')
        if numeric(np_mac) and numeric(minimum):axes[0].axvline((np_mac-minimum)*100,color=RED,ls='--',label='CG trasero por SM mínimo')
        axes[0].set(xlabel='CG [% MAC]',ylabel='Masa del estado [t]');axes[0].legend(fontsize=8)
    else:missing(axes[0],'NO DISPONIBLE: no se documentaron casos de CG.')
    if trim:
        phases=list(dict.fromkeys(r.get('fase','Sin fase') for r in trim))
        maxima=[max([abs(r['elevador_deg']) for r in trim if r.get('fase','Sin fase')==p and numeric(r.get('elevador_deg'))],default=float('nan')) for p in phases]
        axes[1].bar(phases,maxima,color=[RED if any(r.get('cumple') is False for r in trim if r.get('fase','Sin fase')==p) else BLUE for p in phases])
        limit=cfg.get('control',{}).get('elevador_max_deg')
        if numeric(limit):axes[1].axhline(limit,color=RED,ls='--',label='Límite configurado')
        axes[1].set_ylabel('Máximo |δ elevador| [°]');axes[1].tick_params(axis='x',rotation=25)
    else:missing(axes[1],'NO DISPONIBLE: no se documentó trim.')
    save(fig,'08_cg_trim','CG y autoridad de trim calculada',
        'Resultados del equilibrio lineal y las estaciones configuradas; no sustituyen inercias, estabilidad dinámica, ensayos ni control no lineal. Un bloque ausente no significa que todos sus casos cumplan.')

    hist=rows(result.get('historial'))
    fig,axes=plt.subplots(1,2,figsize=(11,5.4))
    if hist:
        iterations=[r.get('iteracion',i+1) for i,r in enumerate(hist)]
        axes[0].plot(iterations,[number(r.get('mtow_kg'))/1000 for r in hist],'o-',ms=3,color=BLUE)
        axes[0].set(xlabel='Iteración',ylabel='MTOW [t]')
        residues=[max(abs(r['residuo_relativo']),1e-16) if numeric(r.get('residuo_relativo')) else float('nan') for r in hist]
        axes[1].semilogy(iterations,residues,'o-',ms=3,color=ORANGE)
        tol=cfg.get('solver',{}).get('tolerancia_relativa')
        if numeric(tol) and tol>0:axes[1].axhline(tol,ls='--',color=RED,label='Tolerancia');axes[1].legend(fontsize=8)
        axes[1].set(xlabel='Iteración',ylabel='Residuo relativo absoluto')
    else:
        for ax in axes:missing(ax,'NO APLICA: se verifica una aeronave fijada, sin iterar MTOW.' if result.get('modo_analisis')=='verificar_aeronave' else 'NO DISPONIBLE: no se calculó esta evidencia.')
    save(fig,'09_convergencia','Convergencia del cierre numérico',
        'Convergencia y factibilidad son preguntas distintas. Reducir el residuo no valida pesos, polar, motor, campo ni reservas. La sensibilidad a discretización sólo existe si se ha ejecutado y documentado por separado.')

    sensitivity=rows(sens) or rows(diag.get('incertidumbre'))
    params=list(dict.fromkeys(r.get('parametro','caso') for r in sensitivity))
    fig,axes=plt.subplots(1,max(1,len(params)),figsize=(max(9,3.8*len(params)),5.5),squeeze=False)
    if params:
        for ax,param in zip(axes[0],params):
            selected=[r for r in sensitivity if r.get('parametro','caso')==param]
            values=[r.get('valor') for r in selected]
            if not all(numeric(v) for v in values):missing(ax,'NO DISPONIBLE: el esquema de incertidumbre no contiene valores numéricos por parámetro. Consultar la tabla.');continue
            scale=1000. if str(param).endswith('_kg') else 1.
            for key,label,color in [('mtow_kg','MTOW',BLUE),('combustible_kg','Fuel inicial',ORANGE),('combustible_recibido_kg','Fuel recibido',GREEN)]:
                good=sorted([r for r in selected if numeric(r.get(key))],key=lambda r:r['valor'])
                if good:ax.plot([r['valor']/scale for r in good],[r[key]/1000 for r in good],'o--',ms=4,label=label,color=color)
            for row in selected:
                if row.get('factible') is not True:
                    ax.axvline(row['valor']/scale,color=RED,ls=':',lw=.9)
                    ax.text(row['valor']/scale,.03,'No cumple / sin cierre',transform=ax.get_xaxis_transform(),rotation=90,va='bottom',fontsize=7,color=RED)
            ax.set(xlabel=title(param)+(' [t]' if scale==1000 else ''),ylabel='Masa [t]');ax.legend(fontsize=8)
    else:missing(axes[0,0],'NO DISPONIBLE: sensibilidad e incertidumbre no ejecutadas. No se fabrica una banda de confianza.')
    save(fig,'10_sensibilidad','Sensibilidad y alternativas de las hipótesis',
        'Son casos calculados, no una distribución probabilística ni intervalos de confianza. Las marcas rojas identifican casos no factibles o sin cierre. Revisar si cada caso fue redimensionado y si las opciones realmente cambiaron la entrada efectiva.')

    payload=rows(diag.get('payload_range'))
    fig,ax=plt.subplots(figsize=(11,5.3))
    usable=[r for r in payload if numeric(r.get('alcance_nmi',r.get('range_nmi'))) and numeric(r.get('payload_kg'))]
    if usable:
        for row in usable:
            ax.scatter(row.get('alcance_nmi',row.get('range_nmi')),row['payload_kg']/1000,
                marker='o' if row.get('factible') is True else 'x',s=55,color=BLUE if row.get('factible') is True else RED)
        ax.set(xlabel='Alcance declarado del caso [nmi]',ylabel='Payload [t]')
    else:missing(ax,'NO DISPONIBLE: no se ejecutó una matriz de payload y alcance. El punto nominal no define una envolvente payload-range.')
    save(fig,'11_payload_range','Casos calculados de carga útil y alcance',
        'Se muestran sólo casos documentados, sin inventar una envolvente entre ellos. Comparar alcances totales o de crucero con la misma convención, reservas, carga, Mach y política de redimensionamiento. No es una curva certificada.')

    oei=rows(diag.get('oei_ruta'))
    fig,axes=plt.subplots(1,2,figsize=(11,5.5))
    if oei:
        h=[number(r.get('altitud_m'))/1000 for r in oei]
        axes[0].scatter(h,[number(r.get('gradiente_neto'))*100 for r in oei],s=20,color=BLUE,label='Gradiente neto documentado')
        axes[0].axhline(0,color=RED,ls='--');axes[0].set(xlabel='Altitud [km]',ylabel='Gradiente neto [%]');axes[0].legend(fontsize=8)
        axes[1].scatter(h,[number(r.get('roc_m_s')) for r in oei],s=20,color=ORANGE)
        axes[1].axhline(0,color=RED,ls='--');axes[1].set(xlabel='Altitud [km]',ylabel='ROC OEI [m/s]')
    else:
        for ax in axes:missing(ax,'NO DISPONIBLE: sin evaluación OEI en ruta/techo. El segundo segmento no cubre por sí solo el vuelo en ruta.')
    save(fig,'12_oei_ruta','Motor inoperativo: ruta y techo evaluados',
        'Resultados para Mach, beta, rating y número de motores operativos de cada fila. Si cambian entre puntos no forman una única trayectoria. Un techo OEI calculado requiere un mapa y criterios de corrección neta justificados.')

    comparison=rows(diag.get('comparacion_747'))
    fig,ax=plt.subplots(figsize=(11,max(5,.40*len(comparison)+2)))
    usable=[r for r in comparison if numeric(r.get('diferencia_pct'))]
    if usable:
        ax.barh(range(len(usable)),[r['diferencia_pct'] for r in usable],color=[GRAY if any(s in str(r.get('rol','')).lower() for s in ['entrada','ancla','manual','fijad']) else BLUE for r in usable])
        ax.axvline(0,color=GRAY,lw=1);ax.set_yticks(range(len(usable)),[textwrap.fill(str(r.get('magnitud','Sin nombre'))+' · '+str(r.get('rol','rol no documentado')),44) for r in usable]);ax.invert_yaxis()
        ax.set_xlabel('Diferencia porcentual declarada modelo/referencia [%]')
    else:missing(ax,'NO DISPONIBLE: no hay porcentajes comparables documentados. Consultar la tabla de intervalos y condiciones; no se convierten intervalos en porcentajes exactos.')
    save(fig,'13_comparacion_747','Contraste con 747: separar entradas y predicciones',
        'Gris: magnitud fijada o anclada, no validación independiente. No se calcula un porcentaje a partir de intervalos o condiciones desconocidas. Las reglas Boeing de reservas, rating y alcance deben ser compatibles antes de interpretar un error.')
    drift=rows(diag.get('drift_down'))
    fig,axes=plt.subplots(1,2,figsize=(11,5.5))
    if drift:
        time=[number(r.get('tiempo_s'))/60 for r in drift]
        axes[0].plot(time,[number(r.get('altitud_m'))/1000 for r in drift],'o-',ms=3,color=BLUE)
        axes[1].plot(time,[number(r.get('mach')) for r in drift],'o-',ms=3,color=ORANGE)
        axes[0].set(xlabel='Tiempo desde fallo [min]',ylabel='Altitud [km]')
        axes[1].set(xlabel='Tiempo desde fallo [min]',ylabel='Mach de máximo ROC en rejilla')
        if len(drift)==1:axes[0].text(.05,.06,'El punto inicial ya permite vuelo nivelado según estas hipótesis.',transform=axes[0].transAxes,fontsize=8)
    else:
        for ax in axes:missing(ax)
    save(fig,'14_drift_down','Descenso con un motor inoperativo: aproximación cuasiestacionaria',
        'El cálculo usa MCT, arrastre de motor parado y consumo. No simula transitorio ni obstáculos. El techo bruto y el gradiente neto son magnitudes distintas; un punto inicial nivelado no exige descenso en este modelo.')

    convergence=rows(diag.get('convergencia_sensibilidad'))
    fig,axes=plt.subplots(1,2,figsize=(11,5.4))
    if convergence:
        ordered=sorted(convergence,key=lambda r:r.get('paso_s',0))
        step=[number(r.get('paso_s')) for r in ordered]
        axes[0].plot(step,[number(r.get('consumo_kg'))/1000 for r in ordered],'o-',color=BLUE)
        axes[1].plot(step,[number(r.get('diferencia_consumo_pct')) for r in ordered],'o-',color=ORANGE)
        axes[0].set(xlabel='Paso máximo de integración [s]',ylabel='Combustible consumido [t]')
        axes[0].ticklabel_format(axis='y',style='plain',useOffset=False)
        axes[1].set(xlabel='Paso máximo de integración [s]',ylabel='Diferencia respecto al cálculo nominal [%]')
    else:
        for ax in axes:missing(ax,'NO DISPONIBLE: activar --analisis-adicionales para refinar el paso temporal.')
    save(fig,'15_refinamiento_temporal','Estabilidad numérica frente al paso de integración',
        'Se conserva avión y combustible inicial. Si existe un objetivo de alcance al destino, se recalcula su descomposición cinemática con cada paso. Cercanía numérica no implica exactitud de la polar ni del mapa motor.')

    aero=result.get('polar_crucero_final',{});k=aero.get('k');cd0=aero.get('cd0')
    fig,axes=plt.subplots(1,2,figsize=(11,5.5))
    if numeric(k) and numeric(cd0) and min(k,cd0)>0:
        maximum=aero.get('clmax_clean',cfg.get('aerodinamica',{}).get('clmax_clean',1.4))
        cl=[maximum*i/100 for i in range(101)];cd=[cd0+k*x*x for x in cl]
        axes[0].plot(cd,cl,color=BLUE,label='CD0 + k CL²');axes[0].set(xlabel='CD [–]',ylabel='CL [–]')
        axes[1].plot(cl,[x/y for x,y in zip(cl,cd)],color=ORANGE)
        best=math.sqrt(cd0/k);ld=1/(2*math.sqrt(cd0*k))
        if best<=maximum:axes[1].scatter([best],[ld],color=GREEN,label=f'L/D máximo de la parábola={ld:.2f}');axes[1].legend(fontsize=8)
        axes[1].set(xlabel='CL [–]',ylabel='L/D de la polar limpia [–]')
    else:
        for ax in axes:missing(ax)
    save(fig,'16_polar_efectiva','Polar limpia efectiva y eficiencia aerodinámica',
        'Parábola local a11000m y Mach de referencia del caso; no polar medida ni curva de pérdida. CD0 incluye el receptor y la ruta de cálculo seleccionada. L/D máximo sólo es aplicable si su CL queda dentro del dominio modelado.')

    drag=rows(aero.get('desglose_resistencia'))
    fig,ax=plt.subplots(figsize=(11,5.5))
    if drag:
        ax.barh(range(len(drag)),[number(r.get('cd0')) for r in drag],color=BLUE)
        ax.set_yticks(range(len(drag)),[str(r.get('grupo','Partida')) for r in drag]);ax.invert_yaxis();ax.set_xlabel('Contribución CD0 del desglose de base [–]')
        ax.set_title('Base geométrica conservada como diagnóstico; puede ser sustituida por la ruta histórica',fontsize=9)
    else:missing(ax,'NO APLICA: la polar elegida no ofrece un desglose geométrico por componentes.')
    save(fig,'17_desglose_resistencia','Resistencia parásita por componentes y método aplicado',
        'Este desglose pertenece al buildup base. En una ruta Cfe o L/D histórica no se suma al CD0 seleccionado. Onda, excrescencias y receptor se identifican por separado en polar_crucero_final del JSON.')

    field=result.get('campo_compensado',{})
    fig,ax=plt.subplots(figsize=(11,5.2))
    branches=[('Accelerate-go OEI',field.get('accelerate_go_m')),('Stop OEI',field.get('accelerate_stop_oei_m')),('Stop AEO',field.get('accelerate_stop_aeo_m')),('1.15 TO AEO',field.get('despegue_aeo_115_m'))]
    if any(numeric(v) for _,v in branches):
        ax.barh(range(len(branches)),[number(v) for _,v in branches],color=BLUE)
        ax.set_yticks(range(len(branches)),[n for n,_ in branches]);ax.invert_yaxis()
        ax.axvline(cfg['aeropuerto']['pista_to_m'],color=RED,ls='--',label='Pista disponible');ax.set_xlabel('Distancia conceptual [m]');ax.legend(fontsize=8)
        ax.set_title(f"VEF={number(field.get('vef_m_s')):.1f}m/s · V1={number(field.get('v1_m_s')):.1f}m/s · V2={number(field.get('v2_m_s')):.1f}m/s",fontsize=9)
    else:missing(ax)
    save(fig,'18_campo_compensado','Ramas del campo compensado y distancia gobernante',
        'Incluye reacción acelerada, mayor stop AEO/OEI, margen de2s y1.15AEO. VEF/V1 son conceptuales: faltan VMCG, VMU, VR, energía de frenos y respuesta transitoria de motor; no proporciona prestaciones certificadas.')
    climb=rows(diag.get('perfil_ascenso'))
    fig,axes=plt.subplots(1,2,figsize=(11,5.4))
    usable=[r for r in climb if numeric(r.get('duracion_ascenso_s')) and numeric(r.get('ratio_empuje_ascenso_max'))]
    if usable:
        time=[r['duracion_ascenso_s']/60 for r in usable]
        axes[0].plot(time,[r['ratio_empuje_ascenso_max'] for r in usable],'o-',color=BLUE)
        axes[0].axhline(1,color=RED,ls='--');axes[0].set(xlabel='Duración del ascenso inicial [min]',ylabel='T requerido / disponible en ascenso [–]')
        axes[1].plot(time,[number(r.get('combustible_final_kg'))/1000 for r in usable],'o-',color=ORANGE)
        axes[1].set(xlabel='Duración del ascenso inicial [min]',ylabel='Combustible final tras reservas [t]')
    else:
        for ax in axes:missing(ax,'NO DISPONIBLE: activar análisis adicionales con un ascenso inicial explícito.')
    save(fig,'19_perfil_ascenso','Sensibilidad del empuje al perfil de ascenso prescrito',
        'Avión y fuel inicial fijos, mismo alcance al destino; sólo cambia la duración del ascenso inicial. No implica que el resto del diseño cumpla. Este estudio distingue una demanda excesiva del perfil de un error de conteo OEI.')
    descent=rows(diag.get('descenso'))
    fig,axes=plt.subplots(1,2,figsize=(11,5.4))
    if descent:
        tx=[number(r.get('tiempo_s'))/3600 for r in descent]
        axes[0].scatter(tx,[number(r.get('resistencia_adicional_n'))/1000 for r in descent],s=8,color=BLUE)
        axes[1].scatter(tx,[number(r.get('delta_cd_requerido')) for r in descent],s=8,color=ORANGE,label='Requerido')
        axes[1].scatter(tx,[number(r.get('delta_cd_disponible')) for r in descent],s=8,color=GREEN,label='Disponible declarado')
        axes[0].set(xlabel='Tiempo de misión [h]',ylabel='Resistencia adicional requerida [kN]')
        axes[1].set(xlabel='Tiempo de misión [h]',ylabel='DeltaCD [–]');axes[1].legend(fontsize=8)
    else:
        for ax in axes:missing(ax,'NO APLICA: no hay descensos integrados en este perfil.')
    save(fig,'20_descenso','Descenso prescrito: resistencia adicional y capacidad pendiente',
        'Se cuantifica el drag necesario para sostener la trayectoria con el idle supuesto. Disponible0 significa que no se ha declarado capacidad; no que el avión real carezca de aerofrenos. Introducir un dato validado o revisar el perfil, sin ocultar el incumplimiento.')
    (out/'manifest_graficos5.json').write_text(json.dumps({'figuras':manifest,'estado':'figuras de diagnóstico; no validación física'},ensure_ascii=False,indent=2),encoding='utf-8')
    return paths


generar=generar5
