# Codigo_4_Mejorado_con_menu

Interfaz local en español para preparar, ejecutar y revisar los análisis de `codigo_4_MEJORADO`. Esta distribución es una copia separada: el programa de cálculo sigue siendo `main.py` y sus módulos científicos.

1. Abra `INICIAR_MENU.bat` con doble clic. Se abrirá el menú en el navegador.
2. En **Caso**, elija un caso de partida o pulse **Abrir proyecto** para cargar uno de los JSON de `datos/menu/ejemplo_*.json`.
3. Revise **Parámetros**, **Misión por tramos** y **Solver y análisis**. Pulse **Comprobar datos** y después **Calcular proyecto**.
4. Consulte **Resultados**: resumen, comprobaciones, informes, tablas, gráficas y registro. Puede descargar la ejecución completa en ZIP.
5. En **Comparaciones**, seleccione ejecuciones y, si corresponde, una referencia real o el libro Excel.

**Guardar proyecto** conserva las entradas; descargar una ejecución conserva además los resultados de esa ejecución. Cada cálculo utiliza una carpeta propia en `ejecuciones_menu/`. Los proyectos guardados están en `proyectos/`.

- [Guía de uso y alcance](documentacion/GUIA_MENU.md)
- [Proyecto inicial Zara editable](datos/menu/ejemplo_zara_inicial.json)
- [Proyecto histórico Raymer 6 editable](datos/menu/ejemplo_zara_historico6.json)
- [Verificación integrada Zara](datos/menu/ejemplo_integrado_zara.json)
- [Ejemplo docente de los 18 bloques académicos](datos/menu/ejemplo_academicos_docentes.json)
- [Esquema JSON para edición por IA](datos/menu/esquema_proyecto.json)
- [Mapa de cobertura de temas y memoria](datos/menu/cobertura.json)

Un estado **Completado** significa que el proceso terminó y dejó sus resultados. La factibilidad se lee en las comprobaciones. Las aproximaciones históricas, los mapas sintéticos y las derivadas prescritas conservan sus límites; el menú no los convierte en datos medidos ni en una certificación.

Requiere Python con las dependencias científicas del programa base. El lanzador busca primero un entorno local, después el entorno ya existente de `Codigo_3` y finalmente `python` disponible en el sistema. No necesita instalar un servidor web, paquetes JavaScript ni conectarse a Internet. Conserve la carpeta completa para que sigan disponibles sus datos de referencia.
