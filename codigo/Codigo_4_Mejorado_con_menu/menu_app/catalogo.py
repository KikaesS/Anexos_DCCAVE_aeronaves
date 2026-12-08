"""Catálogo contextual del menú. Sólo lee metadatos y nunca ejecuta ciencia.

Las funciones de infraestructura se inventarían para consulta; las acciones
ejecutables son una lista explícita. Un ejemplo académico no describe el VVIP.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path


def _raiz(root=None):
    return Path(root).resolve() if root is not None else Path(__file__).resolve().parents[1]


def _leer(root, name):
    with (root / "datos" / "menu" / name).open(encoding="utf-8-sig") as stream:
        return json.load(stream)


ETAPAS = [
    {"id": "first_order", "nombre": "Primer orden", "descripcion": "Balance global de masa y Breguet con vacío global. Rápido; no incluye AAR, trayectoria, campo, tanques ni control."},
    {"id": "initial_sizing", "nombre": "Dimensionamiento inicial", "descripcion": "Acopla vacío, polar, CL medio, fases y matching académico. Permite MD2 con el mismo avión; no equivale a la misión integrada."},
    {"id": "integrado", "nombre": "Análisis integrado", "descripcion": "Misión CSV multitramos, ascenso por energía, motor, campo compensado, combustible, CG y control. Necesita perfil y datos compatibles; más detalle no garantiza más precisión."},
]

ACCIONES = [
    {"id": "calcular", "nombre": "Calcular el caso", "descripcion": "Ejecuta la etapa, modo y opciones del proyecto. Guarda entradas, trazas, informes y comprobaciones.", "etapas": ["first_order", "initial_sizing", "integrado"], "requisitos": ["Configuración completa y selectores compatibles", "Perfil CSV para integrado", "MD2 requiere initial_sizing; elegir documento, polar o ambos"], "limites": ["Convergencia y balance no demuestran factibilidad global ni certificación.", "first_order usa vacío global y excluye AAR. Perfil componentes requiere initial_sizing o integrado.", "Análisis adicionales con avión fijo y sensibilidad con redimensionamiento tienen alcances distintos."]},
    {"id": "academicos_solos", "nombre": "Calcular bloques académicos", "descripcion": "Evalúa sólo los bloques habilitados en configuracion.academicos con datos explícitos. Los ausentes permanecen pendientes.", "etapas": ["first_order", "initial_sizing", "integrado"], "requisitos": ["Entradas completas por bloque", "Para referencias @m0_kg/@S_m2/@b_m, resultado previo compatible o valores numéricos"], "limites": ["Las plantillas son ejemplos docentes, no datos confirmados del VVIP.", "Importar una polar no ejecuta CFD. FEM 1D y Prandtl son idealizaciones acotadas."]},
    {"id": "casos_zara", "nombre": "Resolver batería Zara", "descripcion": "Reproduce los siete casos documentados, MD2 ideal/polar, contacto perdido y refinamiento de paso sobre el mismo avión.", "etapas": [], "requisitos": ["Archivos datos/casos_zara originales de la copia", "Dependencias científicas disponibles"], "limites": ["Usa sus propios casos, no variantes del proyecto abierto.", "Reproducción documental con factores rotulados; no validación independiente del VVIP."]},
    {"id": "auditoria_historicos", "nombre": "Auditar métodos históricos", "descripcion": "Contrasta tablas, fórmulas, unidades y ediciones con cálculos independientes y exporta el inventario.", "etapas": [], "requisitos": ["Catálogo Raymer y CSV separados por edición"], "limites": ["Evalúa implementación y trazabilidad; no precisión predictiva.", "Edición 7 parcial: no se completan lagunas con edición 6."]},
    {"id": "galeria_raymer", "nombre": "Regenerar galería Raymer", "descripcion": "Regenera once figuras, CSV, ajustes propios a lecturas y galería autocontenida desde datos locales.", "etapas": [], "requisitos": ["Catálogo y CSV Raymer", "matplotlib, numpy y Pillow", "Recortes originales disponibles para comparación"], "limites": ["Las curvas son leyes, rangos o ajustes a lecturas según cada fuente; no todos son regresiones.", "La comprobación automática revisa integridad. Cambios de datos requieren inspección visual."]},
    {"id": "pruebas", "nombre": "Ejecutar pruebas del programa", "descripcion": "Ejecuta la batería unittest distribuida y conserva sus resultados y omisiones en el registro.", "etapas": [], "requisitos": ["Dependencias instaladas", "Tests y datos distribuidos"], "limites": ["Puede tardar. Pruebas analíticas/de implementación no certifican la aeronave.", "La ausencia de una referencia opcional puede producir una prueba omitida, que debe leerse en el informe. La auditoría histórica también tiene acción propia."]},
    {"id": "benchmarks", "nombre": "Contrastar cuatro aeronaves reales", "descripcion": "Recalcula en primer orden los casos de referencia 737-800, 747-8i, 777-300ER y 787-8 con sus configuraciones distribuidas; compara masas sin ajustar coeficientes.", "etapas": [], "requisitos": ["datos/benchmarks51/benchmarks51.json", "Cuatro casos datos/casos/revision51", "Dependencias científicas disponibles"], "limites": ["Usa los casos de referencia distribuidos, no el proyecto abierto. No prueba todos los subsistemas ni una misión equivalente certificada.", "Misión condicional por reservas/perfil/deck incompletos. Ratings de banco no son empuje instalado.", "Las superficies auxiliares son hipótesis. El 747 ya se usó en desarrollo; no es una prueba ciega completa."]},
]

SOLVERS = [
    {"id": "pdf1_v4b_motor_fijo", "nombre": "PDF1 · Loftin con motor fijo", "etapas": ["initial_sizing"], "ruta_config": "datos/casos_pdf_sizing/pdf1_v4b_motor_fijo.json", "descripcion": "Revisión documental del matching Loftin: puntos A (mínimo T/W), B (máximo W/S) y C (motor fijo). Datos del PDF1; revisar hipótesis antes de usarlos en otro avión."},
    {"id": "pdf2_raymer_v4_first_order", "nombre": "PDF2 · Raymer primer orden", "etapas": ["first_order"], "ruta_config": "datos/casos_pdf_sizing/pdf2_raymer_v4_first_order.json", "descripcion": "Reproducción del balance de primer orden del PDF2 con sus propias entradas y selectores. No integra la misión CSV."},
    {"id": "pdf2_raymer_v4_first_order_refinado", "nombre": "PDF2 · Raymer primer orden refinado", "etapas": ["first_order"], "ruta_config": "datos/casos_pdf_sizing/pdf2_raymer_v4_first_order_refinado.json", "descripcion": "Variante documental de vacío refinado del PDF2; permite contrastar la ley básica sin cambiar los requisitos del ejemplo."},
    {"id": "pdf2_raymer_v4_initial", "nombre": "PDF2 · Raymer dimensionamiento inicial", "etapas": ["initial_sizing"], "ruta_config": "datos/casos_pdf_sizing/pdf2_raymer_v4_initial.json", "descripcion": "Matching Raymer del PDF2 y selección manual declarada de W/S y T/W. Los valores del documento no se atribuyen a una optimización automática."},
    {"id": "zara_initial_calibrado", "nombre": "Zara · inicial calibrado", "etapas": ["initial_sizing"], "ruta_config": "datos/casos_zara/initial_calibrado.json", "descripcion": "Caso de arranque. Reproducción documental del inicial con motor fijo; factor de vacío rotulado."},
    {"id": "zara_initial_sin_calibrar", "nombre": "Zara · inicial sin calibrar", "etapas": ["initial_sizing"], "ruta_config": "datos/casos_zara/initial_sin_calibrar.json", "descripcion": "Mismas hipótesis de misión/polar, sin factor documental de calibración de vacío."},
    {"id": "zara_primer_orden", "nombre": "Zara · primer orden", "etapas": ["first_order"], "ruta_config": "datos/casos_zara/primer_orden.json", "descripcion": "Reproduce el balance global, Swet/S=6 y factor 1.06 del documento."},
    {"id": "zara_primer_orden_calibrado", "nombre": "Zara · primer orden calibrado", "etapas": ["first_order"], "ruta_config": "datos/casos_zara/primer_orden_calibrado.json", "descripcion": "Pareja L/D y TSFC y factor documental declarados; no ajuste nuevo al benchmark."},
    {"id": "zara_historico6", "nombre": "Zara · histórico edición 6", "etapas": ["first_order"], "ruta_config": "datos/casos_zara/historico_6.json", "descripcion": "Estima realmente AR, W/S, T/W y demás filas históricas disponibles. No reproduce los valores manuales del PDF."},
    {"id": "zara_sin_6pct", "nombre": "Zara · sin factor adicional 6 %", "etapas": ["first_order"], "ruta_config": "datos/casos_zara/primer_orden_sin_6pct.json", "descripcion": "Contraste del multiplicador de combustible; no corrección impuesta al libro."},
    {"id": "zara_polar_analitica", "nombre": "Zara · crucero de polar analítica", "etapas": ["initial_sizing"], "ruta_config": "datos/casos_zara/initial_polar_analitica.json", "descripcion": "Integra variación de masa con polar parabólica fija. No solver CFD."},
    {"id": "zara_integrado_fijo", "nombre": "Zara · verificación integrada", "etapas": ["integrado"], "ruta_config": "datos/ejemplos/caso_integrado_Zara.json", "descripcion": "Comprueba el avión obtenido en initial sizing con perfil integrado propuesto. Conserva pendientes de trim y resistencia de descenso."},
    {"id": "base_heredada", "nombre": "Caso integrado heredado", "etapas": ["integrado"], "ruta_config": "datos/requisitos.json", "descripcion": "Configuración base anterior, con datos y supuestos heredados que deben revisarse."},
    {"id": "747_dimensionar", "nombre": "747 · dimensionamiento conceptual", "etapas": ["integrado"], "ruta_config": "datos/casos/codigo5/747_dimensionamiento.json", "descripcion": "Caso existente para contrastar un dimensionamiento libre; revisar qué magnitudes están impuestas."},
    {"id": "747_verificar", "nombre": "747 · verificar avión fijado", "etapas": ["integrado"], "ruta_config": "datos/casos/codigo5/747_verificacion.json", "descripcion": "MTOW/geometría/motor fijados son entradas, no aciertos predictivos."},
    {"id": "vvip_integrado", "nombre": "VVIP · integrado", "etapas": ["integrado"], "ruta_config": "datos/casos/codigo5/vvip.json", "descripcion": "Caso conceptual integrado existente. Requiere revisar layout, motor y autoridad de control."},
]

# Los presets anteriores conservan su clave histórica para clientes del menú.
# Aquí se documentan por separado los métodos numéricos que sí usa el núcleo.
METODOS_CALCULO = [
    {"id": "balance_global", "nombre": "Iteración del balance global", "etapas": ["first_order"], "ruta_config": "primer_orden", "descripcion": "Punto fijo relajado de masa con vacío global y fracciones Breguet. Semilla, relajación y tolerancia son controles numéricos; la semilla no impone la masa final."},
    {"id": "masa_media_breguet", "nombre": "Crucero con masa media y Breguet", "etapas": ["initial_sizing"], "ruta_config": "initial_sizing.metodo_crucero", "descripcion": "Cierre exterior de masa y consistencia interior entre CL, polar y L/D. Es el valor masa_media_breguet del caso inicial."},
    {"id": "polar_analitica", "nombre": "Crucero de polar parabólica integrada", "etapas": ["initial_sizing"], "ruta_config": "initial_sizing.metodo_crucero", "descripcion": "Integra la evolución de masa para polar, velocidad y altitud constantes. Es un contraste analítico con hipótesis explícitas; no incorpora por sí solo una misión variable."},
    {"id": "punto_initial_pdf", "nombre": "Punto del matching inicial", "etapas": ["initial_sizing"], "ruta_config": "initial_sizing.punto_diseno", "descripcion": "Método legacy, Loftin PDF1 o Raymer PDF2; criterio manual, mínimo T/W (A), máximo W/S (B) o motor fijo (C). aplicar=true realimenta el punto al cierre; false conserva la selección del caso. El motor fijo conserva su empuje."},
    {"id": "mision_integrada", "nombre": "Integración por tramos y cierre de candidatos", "etapas": ["integrado"], "ruta_config": "solver", "descripcion": "En dimensionar, cierra masas/combustible para los candidatos W/S elegidos. En verificar_aeronave evalúa geometría y masa fijadas; sus entradas no son predicciones."},
]

ESTRATEGIAS_INTEGRADO = [
    {"id": "candidato_objetivo", "alias": ["objetivo"], "descripcion": "Evalúa únicamente seleccion.ws_objetivo_n_m2."},
    {"id": "objetivo_y_vecinos", "descripcion": "Evalúa los puntos de la malla más próximos al objetivo hasta 1+2*solver.numero_vecinos candidatos."},
    {"id": "malla_completa", "alias": ["puntos_fijos"], "descripcion": "Explora la malla ordenada por cercanía al objetivo; devuelve el primer candidato que satisface las comprobaciones. Si ninguno cumple, conserva el diagnóstico cerrado con menos incumplimientos. No es una optimización global."},
]


def referencias_reales(root=None):
    """Datos de comparación con roles explícitos, sin rellenar ausencias."""
    root = _raiz(root)
    meta = _leer(root, "referencias_comparables.json")
    sources = {}
    for manifest in ("manifest_benchmarks51.json", "manifest_reproduccion_747.json"):
        path = root / "fuentes_pdf" / manifest
        if path.is_file():
            sources.update({row["id"]: row for row in json.loads(path.read_text(encoding="utf-8-sig")).get("fuentes", [])})
    result = []
    for row in meta["aeronaves"]:
        trace = row.get("trazabilidad", {})
        source_ids = list(dict.fromkeys(x.get("fuente") for x in trace.values() if x.get("fuente")))
        data = {"mtow_kg": row.get("mtow_kg"), "oew_kg": row.get("oew_kg"),
                "S_m2": row.get("superficie_alar_m2"), "b_m": row.get("envergadura_m"),
                "empuje_motor_n": row.get("empuje_to_por_motor_n"),
                "mlw_kg": row.get("mlw_kg"), "mzfw_kg": row.get("mzfw_kg"),
                "combustible_util_kg": row.get("combustible_util_kg")}
        result.append({
            "id": row["id"], "nombre": row["variante"], "fuente": ", ".join(source_ids),
            "fuentes": [{"id": key, **{field: sources.get(key, {}).get(field) for field in ("titulo", "url", "archivo", "sha256")}} for key in source_ids],
            "condiciones": {"cabina": row.get("configuracion_cabina"), "motor": row.get("motor_convencion"),
                "payload_range": row.get("payload_range"), "pistas": row.get("pistas"),
                "faltantes": row.get("datos_no_disponibles"), "trazabilidad": trace},
            "datos": data,
            "roles": {"mtow_kg": "limite", "oew_kg": "referencia_publicada", "S_m2": "referencia_publicada", "b_m": "referencia_publicada",
                      "empuje_motor_n": "limite", "mlw_kg": "limite", "mzfw_kg": "limite", "combustible_util_kg": "limite"},
            "nota": "Referencia publicada, no peso medido de matrícula. OEW/geometría fijados no son predicciones. "
                    + (row.get("oew_nota") or "") + " Superficie primaria no verificada: S_m2 permanece null; superficie auxiliar "
                    + str(row.get("superficie_auxiliar_m2")) + " m² es hipótesis, no objetivo independiente. "
                    + "Misión y pista requieren equivalencia de condiciones; ratings estáticos no sustituyen deck instalado.",
            "particion": row.get("particion"), "particion_estado": "Propuesta previa para eventual calibración nueva; no se han ajustado coeficientes en este menú.",
            "naturaleza": "referencia_publicada_con_limitaciones",
        })
    return result


def catalogo(root=None):
    """Devuelve un objeto JSON serializable con acciones de alcance explícito."""
    root = _raiz(root)
    inventory = _leer(root, "inventario_api.json")
    solvers = deepcopy(SOLVERS)
    for solver in solvers:
        solver["disponible"] = (root / solver["ruta_config"]).is_file()
    return {
        "version": "menu_1.0", "acciones": deepcopy(ACCIONES), "academicos": _leer(root, "academicos.json"),
        "etapas": deepcopy(ETAPAS), "solvers": solvers, "cobertura": _leer(root, "cobertura.json"),
        "nota_solvers": "solvers contiene casos de partida. Los algoritmos y controles del núcleo se detallan en metodos_calculo y estrategias_integrado.",
        "metodos_calculo": deepcopy(METODOS_CALCULO), "estrategias_integrado": deepcopy(ESTRATEGIAS_INTEGRADO),
        "inventario_api": inventory["funciones"], "alcance_inventario": inventory["alcance"],
        "referencias_reales": referencias_reales(root),
        "estado_externos": [
            {"id": "cfd", "estado": "externo", "descripcion": "No hay solver CFD 2D/3D. Se pueden importar CL/CD externos con Sref y condiciones declaradas."},
            {"id": "flops", "estado": "no_integrado", "descripcion": "FLOPS no está instalado ni integrado; requeriría herramienta, modelo y datos externos."},
            {"id": "fast", "estado": "no_integrado", "descripcion": "FAST no está instalado ni integrado; requeriría herramienta, modelo y datos externos."},
            {"id": "certificacion", "estado": "no_demostrada", "descripcion": "No demuestra certificación, evacuación, EMC ni resistencia última de célula completa."},
        ],
    }


construir_catalogo = catalogo
