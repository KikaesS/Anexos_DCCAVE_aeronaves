# Código_4_MEJORADO

Versión separada de código4, con correcciones heredadas de5.1 y ampliaciones nuevas. Los originales4/5 y las fuentes del proyecto se conservan. El identificador interno5.1 en algunos módulos mantiene el despacho compatible; la distribución entregada es4_MEJORADO_1.0.

Abra **Cargar_requisitos_y_calcular.bat** para seleccionar el caso, los requisitos de misión, los parámetros y su modo de estimación. **Resolver_casos_Zara.bat** ejecuta los siete casos del informe y MD2 sobre el mismo avión. **Ejecutar_programa.bat** ejecuta el initial sizing calibrado de Zara. No necesita editar ecuaciones.

La guía completa está en [COMO_USAR_CODIGO_4_MEJORADO.txt](COMO_USAR_CODIGO_4_MEJORADO.txt). Los ejemplos de archivos parciales están en [datos/ejemplos](datos/ejemplos). Se leen los archivos seleccionados; el cálculo guarda resultados y una copia de las entradas en la carpeta de salida.

El informe principal es [resultados_zara/RESUMEN_ZARA.html](resultados_zara/RESUMEN_ZARA.html). La [matriz de cobertura](documentacion/COBERTURA_TEMAS.html) distingue cálculos ejecutados, funciones pendientes de datos y trabajos externos. El [inventario histórico](documentacion/METODOS_Y_DATOS.md) y [datos/raymer/README.md](datos/raymer/README.md) explican métodos, unidades, ediciones y gráficos.

Las etapas son diferentes: **first_order** cierra un balance global; **initial_sizing** acopla polar, CL medio, vacío, fases y matching académico; **integrado** conserva la misión multitramos, ascenso por energía, motor, campo compensado, tanques, CG y control del núcleo5.1. Elegir un modelo con más detalle requiere datos compatibles y no garantiza una predicción más precisa.

La reproducción del PDF no es una validación independiente del VVIP. Los factores de calibración y consumos equivalentes se toman del documento y se identifican. Faltan deck real del motor, derivadas/CG definitivos, integración de equipos y validaciones CFD/estructurales/normativas. Los casos de primer orden pueden converger aunque incumplan la envergadura4F.

No se ejecuta Microsoft Excel: se leen y recalculan sus fórmulas sin modificar el libro. Se separa la comparación normal (Loftin frente al método elegido) del banco armonizado de ecuaciones comunes. Si el balance de la hoja produce masa negativa, se informa y no se fuerza al programa a devolver un avión no físico.

Para repetir las pruebas: **Ejecutar_pruebas.bat**. Sus resultados actuales están en [resultados_validacion/VALIDACION.json](resultados_validacion/VALIDACION.json). Los documentos anteriores en documentacion/legado son antecedentes, no validaciones de esta entrega.

También se ha comprobado el avión del sizing en un perfil integrado propuesto: [informe integrado](resultados_integrado_Zara/informe_mejorado.html). Termina con trim y resistencia adicional de descenso pendientes. El perfil por componentes con datos heredados incumple empuje y envergadura; precisa actualizar el layout y las hipótesis antes de adoptarlo. Estos diagnósticos se conservan y no se ocultan como casos válidos.
