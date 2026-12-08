"""Contraste numérico independiente de tablas, unidades y trazabilidad."""
from pathlib import Path
import csv,hashlib,json,math
from ecuaciones.raymer import cargar_catalogo,estimar


def auditar(root,out=None):
    root=Path(root);cat=cargar_catalogo(root);checks=[];inventory=[]
    def check(name,got,expected):
        checks.append({'prueba':name,'valor_programa':got,'valor_independiente':expected,
            'cumple':math.isclose(got,expected,rel_tol=2e-12,abs_tol=1e-12)})
    for edition,content in cat['ediciones'].items():
        for name,spec in content['correlaciones'].items():
            filename=spec.get('archivo_csv');source=spec.get('fuente',{})
            inventory.append({'edicion':edition,'metodo':name,'tipo':spec.get('tipo'),
                'formula':spec['formula_id'],'csv':filename,'fuente':source,
                'sha256_actual':hashlib.sha256((root/'datos/raymer'/filename).read_bytes()).hexdigest() if filename else None})
    rows=cat['_filas']['edicion_6/empty_fraction.csv']
    for row in rows:
        for m in (6000.,75000.,450000.):
            expected=float(row['A_kg'])*m**float(row['C'])
            got=estimar('fraccion_vacio_basica',{'mtow_kg':m},'edicion_6',row['aircraft_class'],cat)['valor']
            check('We6 básico '+row['aircraft_class']+' '+str(m),got,expected)
    for row in cat['_filas']['edicion_6/empty_fraction_refined.csv']:
        for m in (75000.,450000.):
            x={'mtow_kg':m,'ar':8.5,'tw':.3,'ws_n_m2':6000.,'mach_max':.9}
            expected=float(row['a'])+float(row['b'])*(m/0.45359237)**float(row['C1'])*8.5**float(row['C2'])*.3**float(row['C3'])*(6000/47.88025898033584)**float(row['C4'])*.9**float(row['C5'])
            check('We6 refinado FPS '+row['aircraft_class']+' '+str(m),
                estimar('fraccion_vacio_refinada',x,'edicion_6',row['aircraft_class'],cat)['valor'],expected)
    for row in cat['_filas']['edicion_6/thrust_loading_mach.csv']:
        check('T/W a Mmax '+row['aircraft_class'],
              estimar('tw_referencia',{'mach_max':.9},'edicion_6',row['aircraft_class'],cat)['valor'],
              float(row['a'])*.9**float(row['C']))
    ar=estimar('ar',{'posicion_rango':.5},'edicion_6','jet_transport',cat)
    check('AR es rango, punto medio declarado',ar['valor'],8.75)
    check('WS categoría transportes/bombarderos',estimar('ws_tipico',{},'edicion_6','jet_transport',cat)['valor'],586*9.80665)
    check('LD mojado',estimar('ld_maximo',{'ar':8.45,'swet_s':6.},'edicion_6','jet_transport',cat)['valor'],15.5*math.sqrt(8.45/6))
    check('CD0 Cfe*Swet/S',estimar('cd0',{'cfe':.0026,'swet_s':6.3},'edicion_6','jet_transport',cat)['valor'],.0026*6.3)
    check('Fracción ascenso Mcruise',estimar('fraccion_ascenso_refinada',{'mach_crucero':.85},'edicion_6','jet_transport',cat)['valor'],1.0065-.0325*.85)
    # Pruebas negativas: nunca completar una edición con otra ni extrapolar
    # una lectura gráfica sin petición explícita.
    for name,args in [('método6 ausente en7',('cf_equivalente',{},'edicion_7','jet_transport',cat)),
                      ('falta Mmax',('tw_referencia',{'mach_crucero':.85},'edicion_6','jet_transport',cat))]:
        try:estimar(*args);ok=False
        except ValueError:ok=True
        checks.append({'prueba':name,'cumple':ok})
    report={'cumple':all(r['cumple'] for r in checks),'comprobaciones':len(checks),'pruebas':checks,
        'inventario_metodos':inventory,
        'avisos_tablas_modificadas':{k:v for k,v in cat['_avisos_datos'].items() if v},
        'convenciones':['We excluye crew; OEW se compone explícitamente una vez.',
            'Tabla3.1: coeficiente métrico publicado. Tabla6.1: W0 lb y W0/S lb/ft², con conversión SI explícita.',
            'Rangos, tablas típicas y lecturas de figuras no son regresiones de muestras de aeronaves.',
            'La figura3.6 da aproximadamente Swet/S=6.3 para Boeing747; Zara adopta6.0. Sus casos se conservan separados.',
            'La calibración OEW/We necesita una convención de tripulación compatible; los factores del PDF se rotulan como reproducción documental.',
            'La evaluación correcta de una ecuación no demuestra precisión predictiva o certificación.'],
        'verificacion_visual':['Raymer6 PDF61 tabla3.1','Raymer6 PDF178 tabla6.1','Raymer6 PDF70 figura3.6','Tema2 PDF37 DATCOM','Zara PDF45 tabla29']}
    if out:
        out=Path(out);out.mkdir(parents=True,exist_ok=True)
        (out/'auditoria_historicos.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        with (out/'inventario_metodos.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['edicion','metodo','tipo','formula','csv','sha256_actual'],delimiter=';');w.writeheader()
            w.writerows({k:r[k] for k in w.fieldnames} for r in inventory)
    return report
