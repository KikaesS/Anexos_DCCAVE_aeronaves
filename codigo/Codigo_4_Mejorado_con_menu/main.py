"""Entrada del proyecto. Ejecutar: python main.py; fórmulas en ecuaciones/."""
import argparse
import json
import platform
from pathlib import Path
import sys
from motor_calculo.solver import cargar,resolver,sensibilidad
from motor_calculo.informe import exportar,json_write

# USO: lea COMO_USAR_CODIGO_4_MEJORADO.txt antes de editar los datos.
# Las rutas de datos se resuelven desde la carpeta de este programa.
ROOT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description="Dimensionamiento conceptual de gran aeronave VVIP")
    # La ejecución sin opciones reproduce el initial sizing calibrado de Zara.
    # La base anterior se conserva en datos/requisitos.json por compatibilidad.
    parser.add_argument("--config",type=Path,default=ROOT/'datos/casos_zara/initial_calibrado.json',help="Caso base JSON; defecto: initial_calibrado de Zara")
    parser.add_argument("--salida",type=Path,default=ROOT/"resultados",help="Carpeta de resultados")
    parser.add_argument("--sin-graficos",action="store_true",help="Sólo informes y CSV, sin matplotlib")
    parser.add_argument("--sin-sensibilidad",action="store_true",help="Omitir estudio de sensibilidad")
    parser.add_argument("--descargar-fuentes",action="store_true",help="Descargar/verificar fuentes antes de calcular")
    parser.add_argument('--modo',choices=['dimensionar','verificar_aeronave'],help='V5: dimensionar o comprobar una aeronave con masa, geometría y motor fijados')
    parser.add_argument('--etapa',choices=['first_order','initial_sizing','integrado'],help='5.1: balance rápido Raymer, sizing inicial con misión o análisis integrado')
    parser.add_argument('--analisis-adicionales',action='store_true',help='V5: convergencia, perturbaciones, payload-range y fallo de contactos con avión fijo')
    parser.add_argument('--validacion-estricta',action='store_true',help='Salir con código3 si alguna comprobación no se satisface')
    parser.add_argument('--requisitos',type=Path,help='JSON parcial de requisitos de misión, masas y límites; se combina con --config o la base')
    parser.add_argument('--parametros',type=Path,help='JSON de selectores manual/historico/modelo_actual por parámetro')
    parser.add_argument('--perfil-estimacion',choices=['conservar','manual','historico_6','historico_7','componentes'],default='conservar',help='Perfil de origen; los selectores por fila prevalecen')
    parser.add_argument('--mision-csv',type=Path,help='Perfil de misión detallado CSV alternativo')
    parser.add_argument('--guardar-configuracion',type=Path,help='Guardar las entradas combinadas para repetir el caso')
    parser.add_argument('--comparar-excel',type=Path,help='Leer A-C_Preliminary_Sizing.xlsx y contrastar fórmulas con la salida real')
    parser.add_argument('--casos-zara',action='store_true',help='Resolver la batería del documento Zara, con tablas y MD2 sobre el mismo avión')
    parser.add_argument('--md2',choices=['documento','polar','ambos'],help='Simular MD2 con el avión del initial sizing y requisitos zara.md2 del JSON cargado')
    parser.add_argument('--omitir-contacto',type=int,help='En MD2, omitir el contacto indicado sin redimensionar el avión')
    parser.add_argument('--auditar-historicos',action='store_true',help='Auditar tablas, unidades, coeficientes y ediciones antes de calcular')
    args=parser.parse_args()
    # La carpeta de salida se reutiliza y sus informes se sobrescriben. Para
    # comparar casos, use --salida resultados/caso_nombre en cada ejecución.
    out=args.salida.resolve();out.mkdir(parents=True,exist_ok=True)
    json_write(out/"estado_ejecucion.json",{"estado":"en curso","python":platform.python_version()})
    try:
        if args.casos_zara:
            if args.requisitos or args.parametros or args.mision_csv or args.perfil_estimacion!='conservar' or args.etapa or args.modo or args.md2 or args.omitir_contacto or '--config' in sys.argv:
                raise ValueError('La batería Zara usa sus archivos de caso. Para variantes, elija --config datos/casos_zara/<caso>.json y añada sus requisitos/parámetros.')
            from herramientas.resolver_zara import ejecutar
            summary=ejecutar(ROOT,out,excel=args.comparar_excel,graficos=not args.sin_graficos)
            json_write(out/'estado_ejecucion.json',{'estado':'completado: batería Zara',
                'distribucion':'Codigo_4_Mejorado_con_menu_1.1','casos':len(summary),
                'balances_cumplen':all(r['balance_cumple'] for r in summary),
                'nota':'Reproducción y verificación conceptual; la factibilidad física tiene límites documentados.'})
            return 0
        if args.auditar_historicos:
            from validacion.auditar_historicos_mejorado import auditar
            audit_h=auditar(ROOT,out/'auditoria_historicos')
            if not audit_h['cumple']:raise ValueError('La auditoría histórica ha encontrado discrepancias; consulte su informe')
        if args.descargar_fuentes:
            from descargar_fuentes import descargar
            sources=descargar(ROOT)
        else:
            catalog=ROOT/"fuentes_pdf/manifest_fuentes.json"
            sources=json.loads(catalog.read_text(encoding="utf-8")) if catalog.exists() else json.loads((ROOT/"datos/fuentes.json").read_text(encoding="utf-8"))
        for name in ('manifest_raymer.json','manifest_reproduccion_747.json','manifest_oei_ruta5.json','manifest_propulsion_codigo5.json','manifest_revision51.json','manifest_benchmarks51.json','manifest_sizing_pdf.json'):
            catalog=ROOT/'fuentes_pdf'/name
            if catalog.exists():
                extra=json.loads(catalog.read_text(encoding='utf-8-sig'))
                sources=list(sources)+(extra if isinstance(extra,list) else extra.get('fuentes',[]))
        registry=ROOT/'documentacion/FUENTES_PROYECTO.json'
        if registry.exists():sources=list(sources)+json.loads(registry.read_text(encoding='utf-8-sig'))
        # Cargar integra requisitos, CSV de masas y misión, y los selectores
        # Actual/Manual/Raymer; resolver cierra el diseño completo.
        from ecuaciones.entradas_mejorado import cargar_entradas,guardar_entradas
        loaded=cargar_entradas(ROOT,base=args.config,requisitos=args.requisitos,parametros=args.parametros,
            perfil=args.perfil_estimacion,mision_csv=args.mision_csv)
        cfg,tables,models,audit,segments,zones,allocation=cargar(ROOT,args.config,configuracion=loaded,etapa=args.etapa)
        if args.guardar_configuracion:guardar_entradas(loaded,args.guardar_configuracion)
        if args.modo:cfg.setdefault('analisis',{})['modo']=args.modo
        if args.etapa:cfg.setdefault('analisis',{})['etapa']=args.etapa
        if args.omitir_contacto is not None and (not args.md2 or args.omitir_contacto<1):
            raise ValueError('--omitir-contacto requiere --md2 y un número positivo')
        if args.md2 and cfg.get('analisis',{}).get('etapa')!='initial_sizing':
            raise ValueError('--md2 requiere initial_sizing para fijar el avión de MD1; en integrado use el CSV multitramos')
        result=resolver(cfg,tables,models,segments,zones,allocation,ROOT,progress=print)
        if result.get('etapa') in ('first_order','initial_sizing'):
            from motor_calculo.informe_first_order import exportar as exportar_rapido
            exportar_rapido(result,cfg,ROOT,out,sources)
            from motor_calculo.informe_mejorado import completar_informe
            md2=None
            if args.md2:
                from ecuaciones.md2_mejorado import simular_md2
                selected=['documento','polar'] if args.md2=='ambos' else [args.md2]
                md2={name:simular_md2(result,cfg,modelo=name,omitir_contacto=args.omitir_contacto) for name in selected}
                for name,data in md2.items():json_write(out/('MD2_'+name+'.json'),data)
            completar_informe(result,cfg,ROOT,out,excel=args.comparar_excel,graficos=not args.sin_graficos,md2=md2)
            ok=result['comprobaciones_del_balance']['balance_cumple']
            json_write(out/'estado_ejecucion.json',{'estado':'completado: '+result['etapa'],'convergido':True,
                'version_modelo':result['version_modelo'],'distribucion':'Codigo_4_Mejorado_con_menu_1.1','balance_cumple':ok,
                'factible_comprobaciones_implementadas':result.get('factible_comprobaciones_implementadas'),
                'factibilidad_aeronave':'no certificada; ver comprobaciones y pendientes'})
            print(f"M0 conceptual: {result['m0_kg']/1000:.3f} t. Empuje de referencia por motor: {result['empuje_motor_sin_instalar_n']/1000:.2f} kN.")
            print(('Sólo balance de primer orden. ' if result['etapa']=='first_order' else 'Initial sizing y matching académico. ')+
                  'Revise comprobaciones y datos pendientes. Resultados: '+str(out))
            failed=[r['nombre'] for r in result.get('comprobaciones_preliminares',[]) if not r['cumple']]
            if failed:print('NO SATISFECHAS: '+', '.join(failed))
            valid=result.get('factible_comprobaciones_implementadas',ok) and (not md2 or all(d['cumple_balance_y_combustible'] for d in md2.values()))
            return 3 if args.validacion_estricta and not valid else 0
        modern=str(result.get('version_modelo','')).startswith('5')
        integrated=str(result.get('version_modelo','')).startswith(('4','5'))
        closed=result.get('configuracion_cerrada',cfg)
        if modern and args.analisis_adicionales:
            from motor_calculo.analisis5 import completar
            completar(result,cfg,tables,models,segments,zones,allocation,ROOT,progress=print)
        # La sensibilidad vuelve a cerrar casos alternativos: puede tardar.
        # Ejecutar_programa.bat la omite; por consola es opcional omitirla.
        if args.sin_sensibilidad:
            sens=[]
        elif modern:
            from motor_calculo.integrado5 import sensibilidad5
            sens=sensibilidad5(cfg,tables,models,segments,zones,allocation,ROOT,base_result=result,progress=print)
        elif integrated:
            from motor_calculo.integrado import sensibilidad_integrada
            from copy import deepcopy
            seed_cfg=deepcopy(cfg)
            seed_cfg['solver'].update(semilla_mtow_kg=result['mtow_kg'],semilla_ws_n_m2=result['punto_diseno']['ws_n_m2'],semilla_tw=result['punto_diseno']['tw'])
            sens=sensibilidad_integrada(seed_cfg,tables,models,segments,zones,allocation,ROOT,progress=print,base_result=result)
        else:
            sens=sensibilidad(cfg,models,segments,ROOT,result['punto_diseno']['ws_n_m2'])
        images=[]
        if not args.sin_graficos:
            try:
                if modern:
                    from motor_calculo.graficos5 import generar5 as generar
                elif integrated:
                    from motor_calculo.graficos4 import generar
                else:
                    from motor_calculo.graficos import generar
                images=generar(result,closed,audit,models,sens,tables,out/"graficos")
            except ImportError as exc:
                raise RuntimeError("Falta matplotlib o sus dependencias. Ejecuta Instalar_dependencias.bat o usa --sin-graficos.") from exc
        if modern:
            from motor_calculo.informe5 import exportar5
            exportar5(result,cfg,tables,audit,sens,ROOT,out,images,sources)
        elif integrated:
            from motor_calculo.informe4 import exportar as exportar_integrado
            exportar_integrado(result,cfg,tables,audit,sens,ROOT,out,images,sources)
        else:
            exportar(result,cfg,tables,audit,sens,ROOT,out,images,sources)
        # Compruebe este estado y los avisos antes de aceptar el informe.
        # Convergencia y comprobaciones implementadas no certifican el avión.
        feasible=result['factible_comprobaciones_implementadas']
        from motor_calculo.informe_mejorado import completar_informe
        completar_informe(result,closed,ROOT,out,excel=args.comparar_excel,graficos=not args.sin_graficos)
        json_write(out/'estado_ejecucion.json',{'estado':'completado' if feasible else 'completado con comprobaciones no satisfechas','python':platform.python_version(),
                   'convergido':True,'graficos':len(images),'version_modelo':result.get('version_modelo','legado'),
                   'modo_analisis':result.get('modo_analisis','dimensionar'),
                   'factible_comprobaciones_implementadas':feasible,
                   'validacion_aeronave_completa':'pendiente; cálculo conceptual no certifica la aeronave'})
        mission=result['mision']
        print(f"\nMTOW: {result['mtow_kg']/1000:.3f} t. Fuel inicial: {mission['combustible_vuelo_kg']/1000:.3f} t.")
        if integrated:
            print(f"Fuel recibido: {mission.get('combustible_recibido_kg',0)/1000:.3f} t; consumido: {mission.get('combustible_consumido_kg',0)/1000:.3f} t; final: {mission.get('combustible_final_kg',0)/1000:.3f} t.")
        print('Comprobaciones implementadas: '+('satisfechas' if feasible else 'hay condiciones NO satisfechas'))
        print(f"Resultados: {out}")
        for warning in result["advertencias"]: print("AVISO: "+warning)
        return 3 if args.validacion_estricta and not feasible else 0
    # Tras un fallo pueden quedar informes antiguos en la misma carpeta.
    # estado_ejecucion.json identifica el último intento, incluso si falla.
    except (ValueError,RuntimeError,OSError,KeyError,TypeError,ArithmeticError) as exc:
        json_write(out/"estado_ejecucion.json",{"estado":"fallo","error":str(exc),
            "codigo_diagnostico":getattr(exc,'codigo',None),"estado_fisico":getattr(exc,'estado',None),
            "nota":"Resultados de ejecuciones anteriores, si existen, no corresponden a este intento."})
        print("ERROR: "+str(exc),file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
