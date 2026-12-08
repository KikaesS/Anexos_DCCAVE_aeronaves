"""Resultados legibles, trazabilidad por tema y gráficos científicos."""
from pathlib import Path
import csv,html,json,math
from ecuaciones.academicos_mejorado import evaluar_academicos


def guardar_json(path,value):
    from .informe5 import publico
    Path(path).write_text(json.dumps(publico(value),ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def graficas(result,academic,out,md2=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    out=Path(out);out.mkdir(parents=True,exist_ok=True);files=[]
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'figure.figsize':(9,5)})
    def save(name,xlabel,ylabel,title):
        plt.xlabel(xlabel);plt.ylabel(ylabel);plt.title(title);plt.grid(alpha=.22);plt.tight_layout()
        filename=name+'.png';plt.savefig(out/filename,dpi=165);plt.savefig(out/(name+'.svg'));plt.close();files.append(filename)
    history=result.get('historial_balance',result.get('historial_convergencia',[]))
    if history and 'm0_kg' in history[0]:
        plt.figure();plt.plot([r['iteracion'] for r in history],[r['m0_kg']/1000 for r in history],marker='o',markersize=3)
        save('01_convergencia','Iteración','Masa [t]','Cierre de masas')
    if result.get('matching'):
        rows=result['matching']['curvas'];plt.figure()
        for key in ('despegue','segundo_segmento_oei','aproximacion_oei','aterrizaje_aeo','crucero','techo_inicial'):
            if any(r.get(key) is not None for r in rows):
                plt.plot([r['ws_kg_m2'] for r in rows],[r.get(key) for r in rows],label=key.replace('_',' '))
        admissible=[r for r in rows if r['aterrizaje_admisible'] and r.get('dominio_admisible',True)]
        if admissible:
            top=max(.45,result['tw']*1.3,max(r['tw_requerido'] for r in admissible)*1.15)
            plt.fill_between([r['ws_kg_m2'] for r in admissible],[r['tw_requerido'] for r in admissible],top,color='#40a77d',alpha=.12,label='Restricciones evaluadas')
        plt.axvline(result['matching']['limite_ws_aterrizaje_kg_m2'],color='k',ls='--',label='Límite aterrizaje')
        for name,point in result['matching'].get('puntos',{}).items():
            if point:
                plt.scatter([point['ws_kg_m2']],[point['tw']],marker={'A':'*','B':'D','C':'s'}.get(name,'o'),s=65,label='Punto '+name)
        plt.scatter([result['ws_n_m2']/9.80665],[result['tw']],color='red',zorder=5,label='Caso calculado')
        plt.legend(fontsize=8,ncol=2,loc='upper right');save('02_matching','Carga alar [kg/m²]','T/W instalado total','Matching académico: supuestos declarados')
    if result.get('cd0_base_limpia'):
        cl=np.linspace(.1,.6,150);cd=result['cd0_base_limpia']+result['k']*cl**2
        fig,ax=plt.subplots(1,2,figsize=(10,4.5));ax[0].plot(cd,cl);ax[0].set(xlabel='CD',ylabel='CL');ax[1].plot(cl,cl/cd);ax[1].set(xlabel='CL',ylabel='L/D')
        for a in ax:a.grid(alpha=.2)
        fig.suptitle('Polar parabólica y eficiencia · intervalo CL=0,1–0,6');fig.tight_layout()
        name='03_polar.png';fig.savefig(out/name,dpi=165);fig.savefig(out/'03_polar.svg');plt.close(fig);files.append(name)
    if academic.get('scissors',{}).get('estado')=='calculado':
        rows=academic['scissors']['resultado']['curvas'];plt.figure()
        for key in ('sh_s_control','sh_s_estabilidad_fijo','sh_s_estabilidad_libre'):
            if rows and rows[0][key] is not None:plt.plot([r['xcg_mac'] for r in rows],[r[key] for r in rows],label=key.replace('sh_s_',''))
        plt.legend();save('04_scissors','CG / MAC','SH / S','Scissors con las derivadas de entrada')
    if academic.get('cargas_ala',{}).get('estado')=='calculado':
        data=academic['cargas_ala']['resultado'];fig,ax=plt.subplots(1,2,figsize=(10,4.5))
        ax[0].plot(data['y_m'],np.array(data['cortante_n'])/1000);ax[0].set(xlabel='Semienvergadura [m]',ylabel='Cortante bruto [kN]')
        ax[1].plot(data['y_m'],np.array(data['momento_nm'])/1e6);ax[1].set(xlabel='Semienvergadura [m]',ylabel='Momento bruto [MN·m]')
        for a in ax:a.grid(alpha=.2)
        fig.suptitle('Sustentación elíptica: falta descontar masas de ala, motores y fuel');fig.tight_layout()
        name='05_cargas_ala.png';fig.savefig(out/name,dpi=165);fig.savefig(out/'05_cargas_ala.svg');plt.close(fig);files.append(name)
    if md2:
        plt.figure()
        for name,data in md2.items():
            if not isinstance(data,dict) or 'estados' not in data:continue
            plt.plot([s['t_s']/3600 for s in data['estados']],[s['masa_kg']/1000 for s in data['estados']],label=name)
        plt.legend();save('06_md2','Tiempo desde el despegue [h]','Masa del mismo avión [t]','MD2: consumo y cinco contactos, sin redimensionar')
    return files


def completar_informe(result,cfg,root,out,*,excel=None,graficos=True,md2=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    academic=evaluar_academicos(cfg,result,root)
    guardar_json(out/'analisis_academicos.json',academic)
    guardar_json(out/'entradas_cargadas.json',{k:v for k,v in cfg.items() if not k.startswith('_')})
    comparison=None
    if excel:
        from herramientas.comparar_excel_mejorado import comparar
        comparison=comparar(root,cfg,result,excel,out/'comparacion_excel')
    images=graficas(result,academic,out/'graficos_mejorado',md2) if graficos else []
    result['version_distribucion']='codigo_4_MEJORADO_1.0';result['analisis_academicos']=academic
    if comparison:result['comparacion_excel']={'equivalencia_cumple':comparison['equivalencia_cumple'],'archivo':'comparacion_excel/comparacion_excel.html'}
    guardar_json(out/'resultados.json',result)
    def esc(s):return html.escape(str(s))
    metrics={'Masa de despegue [kg]':result.get('m0_kg',result.get('mtow_kg')),
             'OEW [kg]':result.get('OEW_modelo_kg',result.get('pesos',{}).get('oew_vvip_kg')),
             'Combustible [kg]':result.get('combustible_kg',result.get('mision',{}).get('combustible_vuelo_kg')),
             'Superficie [m²]':result.get('S_m2',result.get('geometria',{}).get('ala',{}).get('superficie_m2')),
             'Envergadura [m]':result.get('b_m',result.get('geometria',{}).get('ala',{}).get('envergadura_m'))}
    body='<h1>'+esc(cfg.get('nombre','Análisis aeronave'))+'</h1><p>Código_4_MEJORADO · etapa '+esc(result.get('etapa','integrado'))+'</p>'
    body+='<table>'+''.join('<tr><th>'+esc(k)+'</th><td>'+esc(round(v,4) if isinstance(v,(int,float)) else v)+'</td></tr>' for k,v in metrics.items())+'</table>'
    body+='<p class="nota">Convergencia del cálculo no equivale a factibilidad completa. Revise comprobaciones, datos pendientes y modelos de referencia. Un método por componentes necesita datos compatibles para mejorar la predicción.</p>'
    if result.get('comprobaciones_preliminares'):
        body+='<h2>Comprobaciones de initial sizing</h2><ul>'+''.join('<li>'+esc(r['nombre'])+': <b>'+('SATISFECHA' if r['cumple'] else 'NO SATISFECHA')+'</b></li>' for r in result['comprobaciones_preliminares'])+'</ul>'
    matching=result.get('matching',{})
    if matching.get('puntos'):
        body+='<h2>Selección del punto de diseño</h2><p>'+esc(result.get('punto_diseno_aplicado',{}))+'</p>'
        body+='<p>A: mínimo T/W; B: máximo W/S; C: motor fijo. En Raymer V4 el compromiso manual de W/S y T/W es una decisión de proyecto. El objetivo de crucero se informa aparte.</p>'
        body+='<table><tr><th>Punto</th><th>m/S [kg/m²]</th><th>T/W</th><th>S [m²]</th><th>Empuje total [kN]</th><th>Factible en modelo</th></tr>'
        for name,point in {**matching['puntos'],'Calculado':matching.get('punto_calculado')}.items():
            if not point:
                body+='<tr><td>'+esc(name)+'</td><td colspan="5">Sin candidato admisible</td></tr>';continue
            body+='<tr><td>'+esc(name)+'</td>'+''.join('<td>'+esc(round(point[key],5))+'</td>' for key in ('ws_kg_m2','tw','S_m2'))+'<td>'+esc(round(point['empuje_total_neto_n']/1000,3))+'</td><td>'+esc(point['factible'])+'</td></tr>'
        body+='</table><details><summary>Hipótesis, objetivos y límites del matching</summary><pre>'+esc(json.dumps({k:v for k,v in matching.items() if k not in ('curvas','puntos','punto_elegido','punto_calculado')},ensure_ascii=False,indent=2))+'</pre></details>'
    pre=result.get('prelayout_pdf')
    if pre:
        body+='<h2>Geometría y superficies de mando preliminares</h2><p>Finura Lf/D: '+esc(round(pre['finura_fuselaje'],4))+'; Swet/S geométrica: '+esc(round(pre['swet_s_geometrico'],4))+'.</p>'
        body+='<table><tr><th>Superficie</th><th>Área [m²]</th><th>Origen</th></tr>'
        for name,area in pre['superficies_mando'].items():body+='<tr><td>'+esc(name)+'</td><td>'+esc(round(area['superficie_m2'],4) if 'superficie_m2' in area else 'Pendiente')+'</td><td>'+esc(area['estado'])+'</td></tr>'
        body+='</table><details><summary>Cabina, ala, colas y datos completos</summary><pre>'+esc(json.dumps(pre,ensure_ascii=False,indent=2))+'</pre></details>'
    fo=result.get('primer_orden_asociado')
    if fo:
        body+='<h2>Contraste con primer orden</h2><p>Estado: '+esc(fo['estado'])+'. '
        if fo.get('resultado'):
            body+='Masa del balance global: '+esc(round(fo['resultado']['m0_kg']/1000,3))+' t; etapa refinada: '+esc(round(result['m0_kg']/1000,3))+' t. Las hipótesis de polar y vacío difieren entre etapas.'
        else:body+=esc(fo.get('motivo',''))
        body+='</p>'
    if result.get('comprobaciones'):
        body+='<h2>Comprobaciones integradas</h2><table><tr><th>Condición</th><th>Valor</th><th>Límite</th><th>Estado</th></tr>'
        for row in result['comprobaciones']:
            body+='<tr>'+''.join('<td>'+esc(row.get(k,''))+'</td>' for k in ('comprobacion','valor','limite'))+'<td>'+('SATISFECHA' if row['cumple'] else 'NO SATISFECHA')+'</td></tr>'
        body+='</table>'
    if cfg.get('carga_entradas',{}).get('normalizaciones'):
        body+='<p>'+esc(' '.join(cfg['carga_entradas']['normalizaciones']))+'</p>'
    body+='<h2>Análisis por temas</h2><table><tr><th>Análisis</th><th>Estado de este caso</th><th>Fuente/alcance</th></tr>'
    for key,row in academic.items():body+='<tr><td>'+esc(key)+'</td><td>'+esc(row['estado'])+'</td><td>'+esc(row.get('fuente',row.get('nota',row.get('error',''))))+'</td></tr>'
    body+='</table><p>Las funciones pendientes de datos están implementadas, pero no se han evaluado para este avión. El archivo analisis_academicos.json conserva entradas, resultados y errores de cada bloque.</p>'
    if comparison:body+='<p><a href="comparacion_excel/comparacion_excel.html">Comparación normal y banco armonizado con el Excel</a></p>'
    if md2:
        body+='<h2>MD2 de 72 horas: mismo avión de MD1</h2><table><tr><th>Modelo</th><th>Combustible recibido [t]</th><th>Final [t]</th><th>Margen final [t]</th><th>Margen mínimo 6 tramos [t]</th><th>Balance y fuel</th></tr>'
        for name,data in md2.items():
            body+='<tr><td>'+esc(name)+'</td>'+''.join('<td>'+esc(round(data[k]/1000,3))+'</td>' for k in ('combustible_recibido_kg','combustible_final_kg','margen_reserva_kg','margen_min_todos_tramos_kg'))+'<td>'+esc(data['cumple_balance_y_combustible'])+'</td></tr>'
        body+='</table><p>Sin caudal declarado, los contactos calculan la transferencia necesaria; la capacidad del cisterna queda sin verificar.</p>'
    for image in images:body+='<img src="graficos_mejorado/'+image+'" alt="'+esc(image)+'">'
    body+='<h2>Advertencias del modelo</h2><ul>'+''.join('<li>'+esc(w)+'</li>' for w in result.get('advertencias',[]))+'</ul>'
    body+='<p><a href="resultados.json">Resultados completos</a> · <a href="entradas_cargadas.json">Entradas y modo de estimación</a></p>'
    (out/'informe_mejorado.html').write_text('<!doctype html><html lang="es"><meta charset="utf-8"><title>Código4 mejorado</title><style>body{font:17px/1.55 system-ui;max-width:1120px;margin:35px auto;padding:20px;color:#203347}h1,h2{color:#173f60}table{border-collapse:collapse;width:100%}td,th{padding:9px;text-align:left;border-bottom:1px solid #d6e1e9}th{background:#eaf1f7}.nota{background:#fff3ce;padding:17px}img{display:block;max-width:100%;margin:30px auto}a{color:#175999}</style>'+body+'</html>',encoding='utf-8')
    return {'academicos':academic,'imagenes':images,'comparacion':comparison}
