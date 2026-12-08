# Codigo_4_Mejorado_con_menu

Abra **INICIAR_MENU.bat** con doble clic para entrar al menú local en español. Puede preparar requisitos, elegir estimaciones manuales o históricas, crear la misión por tramos, seleccionar etapa y solver, ejecutar análisis, revisar resultados y gráficas, comparar con Excel o referencias reales y guardar el estudio.

El lanzador abre su dirección local con el puerto disponible. No necesita escribir un puerto ni abrir directamente `menu_app/web/index.html`.

1. En **Caso**, elija una plantilla o cargue un proyecto JSON.
2. Revise **Parámetros**, **Misión por tramos** y **Solver y análisis**.
3. Pulse **Comprobar datos**, guarde el proyecto y calcule.
4. En **Resultados**, lea comprobaciones, informes y gráficas; descargue el ZIP.
5. En **Comparaciones**, contraste ejecuciones, Excel o una referencia documentada en condiciones compatibles.

- [Guía rápida en texto](COMO_USAR_MENU.txt)
- [Guía completa y alcance de los métodos](documentacion/GUIA_MENU.md)
- [Proyecto inicial Zara editable](datos/menu/ejemplo_zara_inicial.json)
- [Proyecto histórico Raymer 6 editable](datos/menu/ejemplo_zara_historico6.json)
- [Proyecto integrado Zara con avión fijo](datos/menu/ejemplo_integrado_zara.json)
- [Proyecto docente con 18 bloques académicos](datos/menu/ejemplo_academicos_docentes.json)
- [Esquema JSON para revisión y edición por IA](datos/menu/esquema_proyecto.json)
- [Cobertura de temas, memoria y papers](documentacion/COBERTURA_TEMAS.html)
- [Validación de esta distribución](documentacion/VALIDACION_MENU_FINAL.json)

**Guardar proyecto** conserva las entradas en `proyectos/`. Cada cálculo crea una carpeta propia en `ejecuciones_menu/`, con las entradas utilizadas, el registro y los resultados. Comparta el JSON del proyecto junto al ZIP de la ejecución que ha interpretado.

La interfaz llama al mismo `main.py` y a las mismas ecuaciones de `codigo_4_MEJORADO`; no modifica su núcleo científico. Esta distribución está separada de la original. Las fuentes de referencia se conservan como material de lectura y no se editan desde el menú.

**Completado** describe la ejecución del proceso. La factibilidad se lee en sus comprobaciones. El ejemplo inicial Zara reproduce aproximadamente **369 232,39 kg** con sus hipótesis documentales; la verificación integrada conserva los incumplimientos y no se presenta como aeronave factible. El desglose, los históricos y la primera estimación pueden utilizar hipótesis distintas y dar resultados diferentes.

La comparación Excel evalúa las fórmulas compatibles sin ejecutar Microsoft Excel nativo ni modificar el libro. La MTOW publicada es un límite de una variante; una geometría o masa impuesta es una entrada. Mapas sintéticos y derivadas prescritas siguen necesitando validación específica del avión.

La documentación anterior se conserva en [README_BASE.md](documentacion/README_BASE.md) y [INICIO_BASE.html](INICIO_BASE.html). Sus rutas e informes pertenecen a la distribución anterior; las evidencias nuevas del menú son las enlazadas arriba.