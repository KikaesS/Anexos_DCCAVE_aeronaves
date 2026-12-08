"""Genera inventarios revisables de cobertura, selectores y tablas históricas.

No rellena datos aerodinámicos ni convierte una función en validación física.
Ejecutar desde la raíz: python -m herramientas.documentar_mejorado
"""
from pathlib import Path
import csv,html,inspect,json
from ecuaciones import academicos_mejorado as ac
from ecuaciones.raymer import PARAMETROS,cargar_catalogo

ROOT=Path(__file__).resolve().parents[1]


def generar(root=ROOT):
    root=Path(root);out=root/'documentacion';out.mkdir(exist_ok=True)
    rows=[]
    def add(source,analysis,method,state,required,limit):
        rows.append(dict(fuente=source,analisis=analysis,implementacion=method,estado_Zara=state,
            datos_necesarios=required,limite=limit))
    add('Tema1; Memoria §2','Requisitos, misión, carga y unidades','ecuaciones/entradas_mejorado.py; convenciones_mision.py','ejecutado',
        'JSON base + requisitos parciales + selectores; CSV sólo para integrado','Requisitos de proyecto, no criterios normativos completos')
    add('Tema1; Memoria §3','Selección W/S y T/W por actuaciones','initial_sizing_mejorado.matching_academico; actuaciones.Restricciones','ejecutado académico',
        'Pistas, CLmax, gradientes, beta, lapse de motor','Matching inicial empírico; integrado resuelve campo/energía con otro nivel de detalle')
    add('Tema1; Memoria §4; Raymer6 cap3','First order sizing','ecuaciones/first_order.py','ejecutado',
        'Alcance, payload, crew, vacío, L/D, TSFC y política de reservas','Balance global, no confirma control, campo o tanques')
    add('Tema1; Memoria §5; Raymer6 cap6','Initial sizing','ecuaciones/initial_sizing_mejorado.py','ejecutado',
        'Polar, W/S, motor fijo/dimensionado, fases, calibración de vacío','Evolución de masa; polar fija/masa media; no full mission')
    add('Tema1; Zara MD1','Misión integrada con ascenso por energía','ecuaciones/mision.py; ascenso_energia.py; trayectoria.py','ejecutado sobre avión fijo de initial; trim y drag de descenso pendientes',
        'CSV de transiciones, ratings, deck motor y drag de cada configuración','No se deduce un perfil completo del alcance escalar')
    add('Zara MD2B','72h, cinco contactos, avión de MD1 fijo','ecuaciones/md2_mejorado.py','ejecutado ideal y polar/CAS/viraje',
        'Duración, órbita, caudal/tiempo reales para validar capacidad','Sin caudal sólo calcula la transferencia requerida. RamaA no desarrollada en PDF')
    add('Memoria §6; Tema2','Geometría de perfil','academicos_mejorado.perfil_naca4','disponible; perfil real pendiente',
        'Código NACA4 o coordenadas propias','NACA4 no representa el perfil supercrítico real del747; geometría sin polar viscosa')
    add('Memoria §6.1.1–6.2; §14','CFD2D/3D y polar experimental','academicos_mejorado.importar_polar','interfaz disponible; simulación externa pendiente',
        'Malla, modelo físico, Re/M, condiciones y CSV CL;CD con Sref','No se ejecuta Ansys ni CFD transónico. El ajuste propio no es una tabla Raymer')
    add('Tema2 pp13–19; Memoria §7','Ala multitrapecio, MAC y posición','academicos_mejorado.mac_multitramo; geometria.dimensionar','ejecutado',
        'Paneles y referencia de superficie','El ala de referencia da602.8736m² brutos; no sustituye Sref554m²')
    add('Tema2 p37','Pendiente CLalpha DATCOM','academicos_mejorado.pendiente_datcom','ejecutado con hipótesis docentes',
        'AR, M, flecha50%, eta del perfil y superficie expuesta','Aproximación lineal; no reproduce onda/pérdida transónicas')
    add('Tema2 pp41–44','Desplazamiento centro aerodinámico con Mach','estabilidad.py; control.py: posición prescrita','entrada disponible; curva específica pendiente',
        'Curva xAC(M) digitalizada/CFD del ala real','No se ha inventado una regresión de gráficos sin puntos suficientes')
    add('Raymer6 cap12; Memoria §7 y §14','CD0, fricción, forma, onda y resistencia inducida','aerodinamica.py; componentes.py; raymer.py','polar prescrita/histórica ejecutada; buildup disponible',
        'Re, Mach, Swet, longitudes, espesores, forma, uniones y acabados','CD0 histórico y buildup son alternativas; dato6 no rellena edición7')
    add('Tema3 pp4,13–16; Memoria §11','Alerones, CVA, efectividad y velocidad de alabeo','academicos_mejorado.aleron_datcom','pendiente de datos reales',
        'Área, cuerda, bisagra, Cl_delta, Clp, TAS y deflexión','Clp y eficacia de perfil son entradas; no se inventan para Zara')
    add('Tema3 pp21–23','Inversión de alerón y divergencia torsional','academicos_mejorado.aeroelasticidad_aleron','pendiente de rigidez/derivadas',
        'Kt en N·m/rad y brazos/derivadas consistentes','Modelo2×2 de semiala, no certificación flutter')
    add('Memoria §11; Raymer6 cap12','Hipersustentadores y CLmax','raymer.py; aerodinamica.parametros_estado; datos/modelo_componentes.json','prescrito en Zara; histórico opcional',
        'Perfil, CLmax2D, flap/slat, área afectada y geometría','No se suman un CLmax global y un incremento que ya esté incluido')
    add('Tema4 pp39–54; Memoria §12,15','Cola horizontal, punto neutro, trim y scissors','control.py; estabilidad.py; academicos_mejorado.scissors','scissors docente ejecutado; cierre real pendiente',
        'CG, derivadas ala/fuselaje/HTP, downwash, elevador y bisagra','Mando libre sólo con CHalpha, CHdelta y CLdelta_e; no fuerza de palanca real')
    add('Tema5 pp24–31; Memoria §12,15','Cola vertical y derivadas direccionales','estabilidad.py; academicos_mejorado.derivadas_vtp','motor disponible; derivadas reales pendientes',
        'Sv, brazos, sidewash, eficacia timón y contribuciones ala/fuselaje','La contribución de la cola no equivale a derivadas de avión completo')
    add('Tema5 pp33–41','Trim lateral y motor inoperativo','control.py; academicos_mejorado.trim_lateral','pendiente de derivadas/CG reales',
        'Matriz de derivadas, momento asimétrico, masa, q y banco','OEI de gradiente no demuestra autoridad de timón/VMC')
    add('Tema5 p41','Equilibrio con viento cruzado','academicos_mejorado.trim_viento_cruzado','pendiente de derivadas reales',
        'Viento, TAS, límites de banco/mando y derivadas','Lineal, eje alineado con pista; no demuestra aterrizaje dinámico')
    add('Tema6; Memoria §8','Cabina, sección, LOPA y áreas de servicio','geometria.py; academicos_mejorado.cabina_lopa','método disponible; LOPA Zara detallada pendiente',
        'Zonas VVIP, asientos, pasillos, cubiertas, bodegas y servicios','101ocupantes no bastan para definir puestos/descanso/volumen reales')
    add('Tema6; Memoria §8.4','Puertas, transparencias y evacuación','geometría por entrada; documentación externa','pendiente externo',
        'Plano, salidas, accesibilidad, resistencia de ventanas y demostración','No es verificable con un balance numérico de sizing')
    add('Memoria §9','Tren: reacciones, tipback, vuelco y cola','academicos_mejorado.tren_estatico','pendiente de estaciones/CG definitivos',
        'Apoyos, CG3D, vía y cola','No dimensiona neumáticos, amortiguadores o energía de frenada')
    add('Memoria §10','Motor, ratings, empuje instalado y OEI','propulsion.py; catalogo_motor.py; campo.py; oei_ruta.py','empuje fijo de documento; integrado ejecutado con mapa sintético',
        'Deck/rating, instalación, TSFC, arrastre de motor parado','N/(N−1) se aplica una vez; alpha=.20 académico no es mapa GEnx')
    add('Memoria §10.4','Diseño de hélice','no aplicable al VVIP turbofán','no aplicable',
        'Sólo si se redefine la propulsión como turbohélice','No se importa la hélice del avión regional al747')
    add('Memoria §13','Masas, crew, equipos, margen OEW y CG','pesos.py; convenciones_masas.py; control.py','masas ejecutadas; CG con distribución propia pendiente',
        'Inventarios, estaciones y tanques','We excluye crew. Margen OEW final r usa (We+crew+extras)/(1−r)')
    add('Memoria §16','Estabilidad dinámica','academicos_mejorado.modos_lineales','pendiente de matriz dinámica del avión',
        'MatrizA, estados, inercias y derivadas dimensionales','Autovalores no generan derivadas ni identifican modos sin estados')
    add('Tema2 cargas; comprobación estructural conceptual','Carga de sustentación, cortante y momento','academicos_mejorado.cargas_elipticas','ejecutado como carga bruta',
        'Masa, n y envergadura; después masas distribuidas/puntuales','La distribución elíptica no resta peso de ala, motores ni fuel')
    add('Complemento estructural','Viga1D estática y frecuencias propias','academicos_mejorado.viga_fem','probado con solución analítica; rigidez real pendiente',
        'EI, masa lineal, cargas, malla y apoyos','No es FEM de célula ni flutter acoplado')
    add('Memoria §17','CAD3D y render de aeronave','planta y geometría numérica; modelo externo','pendiente CAD externo',
        'Superficies, sólidos, integración y tolerancias','Una figura de planta no es un modelo CAD completo')
    add('Memoria §18; Zara equipos','Balances eléctrico, térmico y consumibles','academicos_mejorado.balance_sistemas','pendiente de inventario y perfiles de carga',
        'Potencia, redundanciaN−1, disipación, batería y agua','No se inventa potencia a partir de masa total de equipos')
    add('Memoria §19','Costes y viabilidad','academicos_mejorado.costes_partidas','pendiente de cantidades/precios/año',
        'Partidas recurrentes/desarrollo, unidades y producción','Sin coeficientes DAPCA inventados ni precios de mercado supuestos')
    add('Excel A-C Preliminary Sizing','Lectura, recálculo y banco de ecuaciones comunes','excel_hoja.py; herramientas/comparar_excel_mejorado.py','ejecutado',
        'Libro original y caso resuelto','239fórmulas contrastadas. No es ejecución nativa de Excel ni equivalencia Loftin–Raymer')
    add('Memoria §2.3 y conclusiones','Certificación y validación final','informe de comprobaciones y pendientes','externo/no demostrado',
        'Base aplicable, verificaciones de ingeniería, ensayos y autoridades','Convergencia numérica ≠ predicción independiente ≠ certificación')
    for ext in ('json','csv'):
        path=out/('COBERTURA_TEMAS.'+ext)
        if ext=='json':path.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
        else:
            with path.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter=';');w.writeheader();w.writerows(rows)
    headers=['fuente','analisis','implementacion','estado_Zara','datos_necesarios','limite']
    body='<h1>Cobertura de temas y memoria</h1><p>Auditoría de alcance. Una función disponible no significa un análisis cerrado para el VVIP. Las páginas de Memoria se refieren a su numeración impresa; las de Tema a diapositivas/PDF.</p><table><tr>'+''.join('<th>'+h+'</th>' for h in headers)+'</tr>'
    body+=''.join('<tr>'+''.join('<td>'+html.escape(r[k])+'</td>' for k in headers)+'</tr>' for r in rows)+'</table>'
    (out/'COBERTURA_TEMAS.html').write_text('<!doctype html><meta charset="utf-8"><style>body{font:15px/1.5 system-ui;margin:30px;color:#18384d}table{border-collapse:collapse}th,td{border:1px solid #ccd8e0;padding:10px;vertical-align:top}th{background:#18384d;color:white}tr:nth-child(even){background:#f1f6f9}</style>'+body,encoding='utf-8')
    methods=[];cat=cargar_catalogo(root)
    for edition,data in cat['ediciones'].items():
        for key,spec in data['correlaciones'].items():
            source=spec.get('fuente',{}).get('metadatos',{})
            methods.append({'edicion':edition,'id':key,'formula':spec['formula_id'],'tipo':spec.get('tipo',''),
                'unidad_salida':spec.get('unidad','ver fórmula'),'archivo_csv':spec.get('archivo_csv',''),
                'pagina_impresa':source.get('book_page',''),'pagina_pdf':source.get('pdf_page',''),
                'referencia':source.get('source_label','ver catálogo')})
    with (out/'INVENTARIO_HISTORICOS.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(methods[0]),delimiter=';');w.writeheader();w.writerows(methods)
    md=['# Métodos históricos y selectores','',
        'Las leyes publicadas, tablas típicas, rangos y lecturas de figuras se distinguen en el catálogo. No todos los métodos son regresiones. Una figura de categorías Swet/S no se trata como una nube estadística.',
        '', 'Datos editables: `datos/raymer/catalogo.json`, `datos/raymer/edicion_6/*.csv`, `datos/raymer/edicion_7/*.csv`. Gráficas: `datos/raymer/graficas/`; recortes originales: `graficas_originales/`. Los cambios de CSV se detectan por hash y se anuncian como variante del usuario.',
        '', 'La edición6 tiene '+str(sum(m['edicion']=='edicion_6' for m in methods))+' entradas de método; la7, '+str(sum(m['edicion']=='edicion_7' for m in methods))+'. Esto es un inventario, no una afirmación de que se apliquen todos simultáneamente.',
        '', 'No se rellenan lagunas de7 con6. Los coeficientes FPS requieren lb/lbf, ft y lb/ft² según la fórmula. Las tablas métricas redondeadas se conservan como las publica el libro. We y OEW no son sinónimos.',
        '', '## Selectores por parámetro','', '|Ruta JSON|Significado|Métodos históricos permitidos|','|---|---|---|']
    md+=['|'+k+'|'+v[0]+'|'+', '.join(v[1])+'|' for k,v in PARAMETROS.items()]
    md+=['','## Funciones académicas: entradas que deben aportarse','',
        'Los argumentos sin valor por defecto son obligatorios. Las unidades aparecen en los nombres y comentarios de cada función. Cada bloque se configura en `academicos`; para el caso actual los ausentes quedan `pendiente_datos`. No se activan usando valores supuestos ocultos.','']
    for name in ('mac_multitramo','pendiente_datcom','aleron_datcom','aeroelasticidad_aleron','scissors','derivadas_vtp','trim_lateral','trim_viento_cruzado','cabina_lopa','tren_estatico','lifting_line','viga_fem','modos_lineales','balance_sistemas','costes_partidas','importar_polar'):
        md.append('- `'+name+str(inspect.signature(getattr(ac,name)))+'`')
    (out/'METODOS_Y_DATOS.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
    return rows


if __name__=='__main__':
    print('Bloques de cobertura documentados:',len(generar()))
