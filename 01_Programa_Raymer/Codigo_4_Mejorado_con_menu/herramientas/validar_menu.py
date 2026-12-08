"""Prueba de extremo a extremo contra el menú local ya iniciado.

Ejecutar con el mismo Python científico que menu.py. Conserva evidencia, no
reemplaza proyectos ni resultados anteriores. No se incluye en unittest.
"""
from pathlib import Path
from copy import deepcopy
import http.client
import json
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[1]


def main():
    record=json.loads((ROOT/'menu_app/sesion_local.json').read_text(encoding='utf-8'))
    port=record['puerto']
    def request(path,data=None,raw=False):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=180)
        headers={'Content-Type':'application/json'}
        if data is not None:headers['X-Menu-Token']=token
        c.request('GET' if data is None else 'POST',path,body=json.dumps(data,ensure_ascii=False).encode('utf-8') if data is not None else None,headers=headers)
        try:
            r=c.getresponse();content=r.read();status=r.status
        except (ConnectionResetError, http.client.IncompleteRead):
            c.close()
            if data is not None:raise
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=180)
            c.request('GET',path,headers=headers)
            r=c.getresponse();content=r.read();status=r.status
        finally:c.close()
        if status not in (200,202):raise RuntimeError(str(status)+': '+content.decode('utf-8'))
        return content if raw else json.loads(content)
    page=request('/',raw=True).decode('utf-8')
    token=json.loads(re.search(r'window.MENU_TOKEN=("[^"]+")',page)[1])
    evidence={'fecha':time.strftime('%Y-%m-%d %H:%M:%S'), 'casos':{}, 'comprobaciones':[]}
    def check(name,condition,detail=None):
        evidence['comprobaciones'].append({'nombre':name,'cumple':bool(condition),'detalle':detail})
        if not condition:raise AssertionError(name+': '+str(detail))
    def new(template,label):
        return request('/api/proyectos/nuevo',{'plantilla':template,'nombre':'Validación menú · '+label})
    def run(project,action='calcular'):
        answer=request('/api/trabajos',{'proyecto':project,'accion':action})
        print('Iniciado',action,project['nombre'],answer['id'],flush=True)
        return answer['id']
    def wait(key,label):
        limit=time.monotonic()+1800
        while time.monotonic()<limit:
            job=request('/api/trabajos/'+key)
            if job['estado']!='en_curso':break
            time.sleep(1)
        else:raise TimeoutError(label)
        print('Terminado',label,job['estado'],job['exit_code'],flush=True)
        evidence['casos'][label]={'id':key,'estado':job['estado'],'resumen':job['resumen'],'comprobaciones':job['comprobaciones']}
        check(label+' sin error de ejecución',job['estado']=='completado',job['log'][-1800:])
        return job
    p=new('zara_inicial','initial sizing')
    request('/api/proyectos/guardar',p)
    initial=run(p)
    integrated_p=new('integrado','verificación integrada')
    integrated=run(integrated_p)
    job=wait(initial,'initial')
    check('Initial reproduce 369232.39306 kg',abs(job['resumen']['mtow_kg']-369232.39306)<0.02,job['resumen'])
    check('Gráficas generadas',any(a['tipo']=='png' for a in job['artefactos']))
    ij=wait(integrated,'integrado')
    check('Integrado conserva diagnóstico no factible',ij['comprobaciones']['factible_comprobaciones_implementadas'] is False)
    foo=new('first_order','primer orden');foo['ejecucion']['graficos']=False
    fho=new('historico_6','históricos sexta edición');fho['ejecucion']['graficos']=False
    fi=run(foo);hi=run(fho)
    fj=wait(fi,'primer_orden');hj=wait(hi,'historico_6')
    check('Primer orden reproduce masa',abs(fj['resumen']['mtow_kg']-220330)<5,fj['resumen'])
    check('Históricos se distinguen del manual',abs(hj['resumen']['mtow_kg']-fj['resumen']['mtow_kg'])>1000,hj['resumen'])
    # Los18 ejemplos docentes usan datos explícitos del catálogo, no completan
    # automáticamente las derivadas físicas del avión.
    all_academic=deepcopy(p)
    cat=request('/api/bootstrap')['catalogo']
    all_academic['configuracion']['academicos']={r['id']:r['plantilla'] for r in cat['academicos']}
    aj=wait(run(all_academic,'academicos_solos'),'academicos')
    academic=request('/api/trabajos/'+aj['id']+'/resultado')['analisis_academicos']
    check('18 ejemplos académicos calculados',sum(r.get('estado')=='calculado' for r in academic.values())==18,{k:r['estado'] for k,r in academic.items()})
    for action in ('auditoria_historicos','galeria_raymer','benchmarks','casos_zara'):
        wait(run(foo,action),action)
    cancellation=run(integrated_p)
    cancelled=request('/api/trabajos/'+cancellation+'/cancelar',{})
    check('Cancelar sólo la ejecución propia',cancelled['estado']=='cancelado',cancelled['estado'])
    # Comparación posterior al cálculo, manteniendo las entradas ejecutadas.
    comparison=request('/api/comparar',{'trabajos':[initial,hi], 'referencia':'b747_8i', 'excel':p['comparacion']['excel'], 'proyecto':p})
    check('Comparación produce magnitudes',len(comparison['filas'])>5)
    check('Excel evalúa 239 fórmulas en ambos casos',all(r.get('informe',{}).get('formulas_originales_verificadas')==239 for r in comparison['excel']),comparison['excel'])
    evidence['comparacion']=comparison
    package=request('/api/trabajos/'+initial+'/descargar',raw=True)
    import io,zipfile
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        check('ZIP contiene proyecto y resultados',all(n in z.namelist() for n in ('proyecto.json','resultados/resultados.json','entradas/mision.csv')))
        reloaded=json.loads(z.read('proyecto.json'))
        check('JSON exportado conserva configuración',reloaded['configuracion']==p['configuracion'])
    evidence['cumple']=all(r['cumple'] for r in evidence['comprobaciones'])
    out=ROOT/'documentacion/VALIDACION_MENU_E2E.json'
    out.write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Evidencia guardada:',out,flush=True)


if __name__=='__main__':main()
