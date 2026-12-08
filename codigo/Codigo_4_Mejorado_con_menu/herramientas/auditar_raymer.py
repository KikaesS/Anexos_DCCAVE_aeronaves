"""Auditar catálogo, dominios y ajustes de lecturas; sin ejecutar el avión.

Salida JSON y CSV revisables. Los residuos son contra las lecturas del libro,
no contra aeronaves independientes. No se modifica ni calibra una tabla.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from ecuaciones.raymer import cargar_catalogo,estimar,flecha_borde_ataque_deg


def auditar(root=ROOT):
    catalog=cargar_catalogo(root)
    availability=[]
    for edition,data in catalog['ediciones'].items():
        for name,spec in data['correlaciones'].items():
            source=spec.get('fuente',{})
            metadata=source.get('metadatos',{})
            rows=catalog['_filas'].get(spec.get('archivo_csv'),[])
            column=spec.get('columna_clase','aircraft_class')
            availability.append({'edicion':edition,'id':name,'formula_id':spec['formula_id'],
                'tipo':spec.get('tipo'),'archivo_csv':spec.get('archivo_csv'),
                'clases_transcritas':sorted({r[column] for r in rows if r.get(column)}),
                'fuente':source,'restricciones':spec.get('restricciones',{}),
                'pagina_libro':metadata.get('book_page'),'pagina_pdf':source.get('pagina_pdf',metadata.get('pdf_page'))})
    # Geometría auxiliar del caso de contraste: no constituye datos oficiales
    # de las superficies alares ni una calibración con el Boeing747.
    ar=68.4**2/554.
    le=flecha_borde_ataque_deg(ar,.28,37.5)
    oswald=estimar('oswald',{'ar':ar,'sweep_le_deg':le},catalogo=catalog)
    oracle=4.61*(1-.045*ar**.68)*math.cos(math.radians(le))**.15-3.1
    oswald.update(ar=ar,sweep_le_deg=le,oraculo_aritmetico=oracle,
        diferencia_aritmetica=oswald['valor']-oracle,
        comparacion_con_e_manual_085='Escenarios alternativos, no valor validado ni recorte admisible de la fórmula.',
        factor_k_frente_a_e085=.85/oswald['valor'])
    try:
        estimar('oswald',{'ar':ar,'sweep_le_deg':le},'edicion_7',catalogo=catalog)
    except ValueError as exc:
        seven={'rechazo_esperado':True,'motivo':str(exc)}
    else:
        seven={'rechazo_esperado':False}
    fits=[]
    for name in ('espesor_grafica','taper_grafica','clmax_grafica'):
        spec=catalog['ediciones']['edicion_6']['correlaciones'][name]
        rows=catalog['_filas'][spec['archivo_csv']]
        for cls in sorted({r['aircraft_class'] for r in rows}):
            selected=[r for r in rows if r['aircraft_class']==cls]
            query={spec['entrada_x']:float(selected[len(selected)//2]['x']),'ar':6.}
            answer=estimar(name,query,'edicion_6',cls,catalog)
            fits.append({'id':name,'clase':cls,**answer['ajuste'],
                'rmse_lecturas':answer['rmse_lecturas'],
                'residuo_maximo_lecturas':answer['residuo_maximo_lecturas'],
                'incertidumbre_lectura_y':answer['incertidumbre_lectura_y'],
                'r2_escala':'log(y)' if answer['ajuste']['tipo'] in ('potencial','exponencial') else 'y',
                'advertencias':answer['advertencias'],
                'nota':'R² del ajuste a la figura digitalizada; no validación de precisión física.'})
    swet=estimar('swet_s',{},catalogo=catalog)
    wet=swet['valor'];uncertainty=swet['incertidumbre_lectura_y']
    reading={'swet_s':wet,'incertidumbre_lectura_swet_s':uncertainty,
        'cd0_cfe0026_intervalo_lectura':[.0026*(wet-uncertainty),.0026*(wet+uncertainty)],
        'ld_k155_intervalo_lectura':[15.5*math.sqrt(ar/(wet+uncertainty)),15.5*math.sqrt(ar/(wet-uncertainty))],
        'nota':'Propagación determinista sólo de ±0.1 de lectura de Swet/S; no incluye dispersión de Cfe,KLD,e ni del avión.'}
    rough=[]
    for row in catalog['_filas']['edicion_6/skin_roughness.csv']:
        converted=float(row['k_ft'])*.3048
        rough.append({'clase':row['aircraft_class'],'k_ft_impreso':float(row['k_ft']),
            'k_m_impreso':float(row['k_m']),'k_m_desde_fps':converted,
            'diferencia_relativa_mks_fps':float(row['k_m'])/converted-1,
            'requiere_eleccion_explicita':abs(float(row['k_m'])/converted-1)>.02})
    return {'validacion_fisica':False,'catalogo_sha256':hashlib.sha256((Path(root)/'datos/raymer/catalogo.json').read_bytes()).hexdigest(),
        'nota':'Auditoría de implementación/fuentes; no se ejecuta misión ni se ajusta el programa a747.',
        'oswald_caso_747_auxiliar':oswald,'oswald7_misma_geometria':seven,
        'incertidumbre_lectura_swet':reading,'ajustes_lecturas':fits,
        'consistencia_unidades_rugosidad':rough,'disponibilidad_motor':availability,
        'restricciones_fuentes':[
            'Edición6 PDF450/libro420 no muestra Eq12.27 turbulenta: el scan termina tras Turbulent. No se transcriben coeficientes no visibles.',
            'Edición6 PDF474/libro444 contiene Eqs12.47–12.49 y sus límites; e≈.48 resulta de la ecuación, no de un error de unidades.',
            'Edición7 sólo capturas y apunte adaptado aportados; no se infiere contenido de capítulos no disponibles.',
            'Edición6 PDF179/libro149 limita ecuaciones globales refinadas al prelayout, no a trade studies tras layout.',
            'No se suministran intervalos de confianza ni dispersión física a partir de incertidumbres visuales.']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--salida',type=Path,default=ROOT/'validacion/resultados_raymer/auditoria_codigo5')
    args=parser.parse_args()
    result=auditar()
    args.salida.mkdir(parents=True,exist_ok=True)
    (args.salida/'auditoria_raymer.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    for name,rows in (('ajustes_lecturas',result['ajustes_lecturas']),('rugosidad',result['consistencia_unidades_rugosidad'])):
        with (args.salida/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,list(rows[0]),delimiter=';');writer.writeheader();writer.writerows(rows)
    print(json.dumps({'salida':str(args.salida),'e_747_auxiliar':result['oswald_caso_747_auxiliar']['valor'],
        'ajustes_auditados':len(result['ajustes_lecturas']),'validacion_fisica':False},ensure_ascii=False))
    return 0


if __name__=='__main__': raise SystemExit(main())
