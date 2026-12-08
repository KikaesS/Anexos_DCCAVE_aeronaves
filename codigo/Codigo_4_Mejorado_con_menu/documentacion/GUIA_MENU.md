# Guía de Codigo_4_Mejorado_con_menu

## 1. Inicio y organización

Abra `INICIAR_MENU.bat`. El programa inicia un servidor sólo en este equipo y muestra una dirección `http://127.0.0.1:...`. Esa dirección depende del puerto disponible. Mantenga abierto el proceso del menú mientras trabaja; cerrar una pestaña del navegador no conserva cambios pendientes del proyecto ni necesariamente detiene un cálculo.

La copia del núcleo científico permanece accesible desde sus lanzadores y `main.py`. El menú reúne sus entradas y llama al mismo programa con archivos de configuración propios de cada ejecución. No existe un segundo modelo de cálculo dentro del navegador.

| Carpeta o archivo | Función |
|---|---|
| `proyectos/` | Un JSON por proyecto guardado |
| `ejecuciones_menu/<identificador>/` | Entradas congeladas, registro y resultados de un cálculo |
| `datos/menu/ejemplo_*.json` | Casos completos de ejemplo, editables por una persona o IA |
| `datos/menu/esquema_proyecto.json` | Contrato del JSON del menú |
| `datos/raymer/` | Catálogo, tablas y lecturas históricas, separadas por edición |
| `datos/menu/academicos.json` | Entradas, unidades, ejemplos y límites de 18 bloques |
| `datos/menu/cobertura.json` | 33 filas de cobertura de temas, memoria, Zara y fuentes |
| `datos/menu/inventario_api.json` | Inventario de funciones públicas del núcleo; no es una lista de acciones ejecutables arbitrarias |
| `fuentes_pdf/` | Fuentes locales y manifiestos de procedencia |

## 2. Caso: empezar, abrir y guardar

Seleccione una tarjeta de caso para copiar sus valores al proyecto. **Abrir proyecto** carga un JSON completo del menú. Un JSON antiguo que contiene solamente los requisitos del núcleo debe incorporarse dentro de `configuracion` de un proyecto completo; no tiene la misma estructura que el JSON del menú.

El formulario permite revisar los apartados de la configuración. El origen de las estimaciones se gestiona en **Parámetros** y la etapa en **Solver y análisis**; las copias heredadas de esas secciones no se ofrecen como controles independientes en Caso. El editor **Proyecto completo · JSON** permite editar también estructuras anidadas, listas y campos avanzados. Pulse **Aplicar JSON** después de escribir allí. Al salir de ese editor, el menú aplica el borrador válido antes de permitir otras ediciones; si no es válido, indica el error y mantiene el borrador. Pulse **Comprobar datos** tras cambios importantes y **Guardar proyecto** para conservarlos.

Un proyecto guardado no contiene resultados nuevos hasta que se ejecuta. Cambiar un proyecto tampoco actualiza las ejecuciones anteriores: cada una conserva sus entradas originales. Al compartir un estudio incluya el proyecto y el ZIP de la ejecución que se ha interpretado.

## 3. Qué datos se deben revisar

| Apartado | Decisiones principales |
|---|---|
| Masas | Pasajeros/payload, crew, masas VVIP adicionales, método de vacío y referencia |
| Misión y reservas | Alcance nominal, Mach, alternativo, espera, contingencia, reserva final y discretización |
| Aerodinámica | Polar prescrita, histórica o desglose; AR, eficiencia, CD0, CLmax por configuración |
| Propulsión | Número de motores, empuje fijo/dimensionado, instalación, rating, mapa y consumo |
| Aeropuerto/ascenso | Pistas, atmósfera, gradientes, techo y fracciones de masa de actuación |
| Geometría/combustible | Ala, fuselaje, colas, brazos, límites geométricos, tanques y densidad |
| Estabilidad/control | CG, posiciones, derivadas, incidencias, límites de mando y criterios |
| Selección/solver | Malla W/S, T/W, semillas, relajación, tolerancias y estrategia |
| Académicos | Sólo los bloques para los que se proporcionan entradas específicas |
| Calidad de datos | Procedencia, estado medido/hipótesis, reservas de interpretación |

Las unidades aparecen en nombres y ayudas. W/S se expresa en **N/m²**, no kg/m². TSFC de peso aparece en **h⁻¹** en las estimaciones de misión: no introducir directamente kg/(N·s). Las fracciones se escriben entre 0 y 1; los ángulos con sufijo `_deg` son grados. JSON usa punto decimal y los valores lógicos `true`/`false`; no admite comentarios `//`.

Si `archivo_payload` tiene un CSV, sus filas sustituyen el payload numérico. Lo mismo sucede con el inventario VVIP y las masas adicionales que calcula. Para imponer un total manual, quite primero la referencia CSV que lo sustituye. Los campos Mach/altitud de los tramos prevalecen en la misión integrada sobre los valores generales. La configuración efectivamente combinada y las trazas históricas quedan en la ejecución para revisar estas prioridades.

## 4. Parámetros: valor manual, modelo del caso o Raymer

Cada selector permite:

- **Modelo actual** (`modelo_actual`): conserva la ruta del caso. Si ésta usa desglose de componentes, no equivale a imponer el número visible de CD0.
- **Manual** (`manual`): usa el campo `valor` de ese selector.
- **Histórico** (`historico`): evalúa la `correlacion` elegida con su edición, clase y entradas auxiliares.

La estrategia y la etapa pueden derivar algunas magnitudes en lugar de tratarlas como entradas independientes. Primer orden infiere la eficiencia e a partir de CD0 y L/D; `primer_orden.metodo_vacio="basico"` o `"refinado"` impone esa ley global de vacío. Para que ese método respete la fila de vacío, use `"selector"`. Primer orden exige estimaciones activas y no calcula campo, layout ni matching. El aviso de validación explica estas prioridades; la traza de cada ejecución identifica las elecciones que realmente se aplicaron.

**Edición compartida desde la revisión 1.2:** si una fila está en Manual, el control correspondiente de Caso edita el mismo `estimaciones.parametros[ruta].valor`. La base anterior se conserva como referencia y para volver a Modelo actual; no se pide introducir dos números. Con Histórico, Caso identifica y bloquea su base de referencia. Los alias de TSFC de primer orden y dimensionamiento inicial enlazan el mismo selector cuando éste se aplica. Si se ha elegido `propulsion.fuente_tsfc="catalogo_motor"`, esa fuente tiene prioridad sobre la fila TSFC; cambie la fuente de propulsión para utilizar el selector. Las filas de e, Cfe, K_LD o vacío que el método deriva o sustituye muestran su motivo.

Un campo numérico vacío o un JSON incompleto bloquea guardar y calcular hasta corregirlo; navegar no recupera silenciosamente el valor antiguo. Los perfiles globales elegidos se deben aplicar con **Aplicar perfil a los selectores** y revisar en Parámetros antes de iniciar el cálculo. Los errores concretos aparecen al principio de cualquier página.

Para controlar cada fila use en **Solver y análisis** el perfil **Conservar selección por parámetro** (`conservar`). Los perfiles globales `manual`, `historico_6`, `historico_7` o `componentes` son atajos del cargador: pueden cambiar varios selectores. Consulte las selecciones efectivas del resultado después de aplicarlos.

Ejemplo para fijar CD0: en la fila `aerodinamica.cd0`, seleccione Manual y escriba `0.0144`; mantenga el perfil `conservar`. Si elige un CD0 global, no active a la vez factores de forma del desglose que pretendan definir otra resistencia parásita.

Ejemplo para estudiar Raymer 6: abra `datos/menu/ejemplo_zara_historico6.json`, revise edición `edicion_6`, clase `jet_transport`, sus selectores y las entradas comunes. El caso utiliza realmente las estimaciones históricas disponibles y no tiene por qué reproducir las entradas manuales del informe Zara.

### Coherencia de las rutas aerodinámicas

Las opciones completas de estimación incluyen `estrategia_aerodinamica`:

| Valor | Uso |
|---|---|
| `por_parametro` | Control individual; el validador comprueba dependencias y conflictos |
| `actual` | Conserva la aerodinámica del caso |
| `raymer_cfe` | Ruta de CD0 a partir de Cfe y Swet/S |
| `raymer_ld` | Ruta a partir de L/D máximo y polar compatible |
| `raymer_first_order` | Cierra de forma coherente la primera estimación histórica; conserva elecciones independientes y declara las que reemplaza |

La relación habitual `CD0 = Cfe·Swet/S` y la inferencia desde L/D son alternativas. Activar sólo Cfe o Swet/S no garantiza que el caso los utilice. Un L/D máximo no es el L/D constante de todas las fases. AR de transporte puede proceder de un rango típico en lugar de una regresión con Mach. Los volúmenes de cola son valores o rangos de clase: no una predicción detallada de la autoridad de control.

**Ediciones:** las tablas 6 y 7 se mantienen separadas. La cobertura de la 7 es parcial. Un método no transcrito de la 7 se marca como ausente; no se completa silenciosamente con la 6. El permiso de mezcla, si se edita expresamente, debe quedar declarado. Los pesos de componentes transcritos están disponibles sólo para la 6. La opción de permitir fuera de dominio es una extrapolación declarada, no una ampliación de validez física.

Las tablas CSV son revisables en `datos/raymer/edicion_6/` y `edicion_7/`, y el catálogo identifica fuente, página, unidad, ley, rango o lecturas. No todas las curvas son ajustes estadísticos. **Galería de correlaciones** regenera las gráficas; **Auditar históricos** contrasta implementación, unidades y tablas. Si cambia una tabla local, vuelva a ejecutar ambos y archive la versión de los datos con el estudio.

## 5. Misión por tramos

La tabla se ejecuta en su orden visible. Puede añadir, duplicar, editar, eliminar y subir o bajar un tramo, además de editar la lista completa en JSON. No basta con añadir un contacto: revise la continuidad antes y después y el combustible que llega a ese punto.

| Tipo | Interpretación |
|---|---|
| `fraccion` | Fracción de masa de la fase; la primera fila establece el arranque |
| `crucero` | `valor` es fracción del alcance de crucero; el reparto total debe ser coherente |
| `ascenso`, `step_climb` | Cambio de altitud/Mach; revisar tiempo o modelo de energía disponible |
| `descenso`, `trayectoria` | Transición explícita; el descenso puede requerir resistencia adicional real |
| `alternativo` | Tramo de reserva asociado a la distancia de alternativo |
| `espera` | Duración de espera definida por el caso o la fila |
| `reserva_tiempo` | Fracción del tiempo real hasta destino; va en grupo `reserva` |
| `reabastecimiento` | Contacto nivelado con transferencia y consumo durante su duración |

Los tramos con grupo `reserva` se sitúan después de los de `mision`. No vuelva al grupo `mision` después de empezar las reservas. Mantenga continuidad de altitud/Mach entre tramos salvo el reinicio definido por una fase de fracción. Los tramos nivelados no admiten una transición oculta de nivel o velocidad.

El editor avanzado preserva campos del núcleo como `configuracion`, `rating_motor`, `motores_operativos` y `fraccion_empuje`. Use las cadenas y ratings del caso de partida. Una fila puede tener números como cadenas de un CSV; deje vacíos los campos que no correspondan en vez de inventar ceros.

### Reabastecimiento en varios tramos

Los contactos arbitrarios del CSV pertenecen a **integrado**. Primer orden e initial sizing no se convierten en misiones AAR por añadir filas: rechazan esa combinación. Para MD2 hay una herramienta específica sobre el avión inicial fijado.

Para cada `reabastecimiento` revise `duracion_s`, `tasa_transferencia_kg_s`, `eficiencia_transferencia`, `combustible_objetivo_bruto_kg`, `reserva_min_precontacto_kg` y `contacto_exitoso`. La duración y el caudal deben permitir transferir la cantidad objetivo, y la capacidad de los tanques y la masa en vuelo siguen limitando el contacto. La aeronave consume combustible durante toda la maniobra aunque se deje de transferir antes. Duplicar un contacto no crea combustible ilimitado ni justifica técnicamente la capacidad AAR del avión.

## 6. Elegir etapa, solver y análisis

| Etapa | Qué calcula | Qué no queda demostrado |
|---|---|---|
| `first_order` | Balance de masa con vacío global, fracciones y Breguet | Misión multitramos AAR, campos, trim, tanques o certificación |
| `initial_sizing` | Cierre de masa, polar/CL/L/D y matching académico | Misión integrada variable y validez física de las hipótesis |
| `integrado` | Misión CSV, motor, energía, combustible, campo, CG/control y comprobaciones implementadas | Certificación ni corrección de datos aerodinámicos/motor ausentes |

`dimensionar` permite buscar una aeronave con las variables que el caso deja libres. `verificar_aeronave` exige **integrado**, geometría/masa conocidas y motor fijo; evalúa ese avión. Reproducir una masa impuesta en este modo no cuenta como acierto de predicción.

Los controles de primer orden están en `configuracion.primer_orden`; los de inicial, en `configuracion.initial_sizing`. Para inicial el `metodo_crucero` puede ser `masa_media_breguet` o `polar_analitica`: el segundo integra una polar parabólica fija. Semilla, relajación y tolerancia controlan iteración, no precisión de las hipótesis físicas.

Para el dimensionamiento integrado `configuracion.solver.estrategia` admite `candidato_objetivo`, `objetivo_y_vecinos` y `malla_completa`. El objetivo y la malla están en `seleccion`. La malla se explora en orden de cercanía al objetivo; no es una búsqueda de óptimo global. Si ningún candidato cumple todo, puede devolverse uno cerrado para diagnóstico, con los incumplimientos visibles.

### MD2 y herramientas complementarias

MD2 se habilita después de **initial_sizing**. `documento` reproduce la idealización documental; `polar` contrasta órbita, CAS y viraje con polar; `ambos` entrega las dos. El campo `omitir_contacto` permite estudiar un contacto perdido. Duración, intervalo y condiciones están en `configuracion.zara.md2`. Si no se declara un caudal/duración real, el cálculo estima la transferencia requerida, sin demostrar que el equipo AAR pueda suministrarla.

La sensibilidad y los análisis adicionales del solver integrado tienen contextos propios. Un barrido que redimensiona el avión y una perturbación sobre avión fijo responden preguntas diferentes. Las opciones que no aplican a la etapa deben revisarse en la validación en vez de interpretarse como un análisis realizado.

- **Casos Zara:** ejecuta sus siete configuraciones distribuidas, con contrastes de MD2, contacto perdido y paso; no usa las variaciones del proyecto abierto.
- **Auditar históricos:** comprueba transcripción/implementación, unidades y ediciones. No mide precisión predictiva del avión.
- **Galería de correlaciones:** regenera figuras y datos de las curvas históricas.
- **Benchmarks:** recalcula en primer orden los cuatro casos de aeronaves de referencia y conserva sus condiciones. No ajusta las correlaciones.
- **Análisis académicos:** ejecuta sólo los bloques definidos en `configuracion.academicos`. Los ausentes permanecen pendientes. Puede reutilizar un resultado previo del mismo proyecto para referencias como `@m0_kg`; revise el registro para saber si se utilizó.
- **Comprobar el programa:** ejecuta las pruebas distribuidas y conserva fallos, errores y omisiones.

## 7. Los 18 bloques académicos

`datos/menu/academicos.json` ofrece la firma, entradas obligatorias, unidades, fuente, plantilla y límites de cada bloque. Puede copiar las entradas de una plantilla en `configuracion.academicos.<id>` o cargar el proyecto docente completo. Los números docentes no describen automáticamente el VVIP.

| Grupo | Bloques |
|---|---|
| Ala y aerodinámica | Ala multitramo/MAC, pendiente DATCOM, geometría NACA4, lifting line, cargas elípticas, polar externa |
| Mandos y colas | Alerón DATCOM, aeroelasticidad del alerón, scissors, contribución VTP, trim lateral, viento cruzado |
| Geometría y estructura | Cabina LOPA, tren estático, viga FEM 1D |
| Otros | Modos lineales con matriz A prescrita, balance de sistemas, costes por partidas |

Un resultado `calculado` significa que ese bloque pudo evaluarse con las entradas dadas. `pendiente_datos` significa que faltan entradas; `entrada_invalida` exige revisar dominio/formato. Lifting line es teoría potencial para M≤0.7; NACA4 genera geometría; importar una polar no ejecuta CFD; la viga no es FEM de toda la célula; las cargas brutas no incluyen el alivio por masas del ala, motores y combustible. Los bloques de estabilidad no deducen automáticamente todas las derivadas reales ni alimentan cualquier otra parte del modelo sin una conexión explícita.

## 8. Resultados y significado de los estados

Abra **Resultados**, elija una ejecución y pulse abrir. El resumen permite una lectura rápida; las comprobaciones y el registro explican los pendientes. Las pestañas de gráficas, informes, tablas y resultado completo dan acceso al detalle. Descargue el ZIP para archivar todos los archivos permitidos de esa ejecución.

Distinga tres niveles:

1. **Proceso completado:** terminó y dejó archivos. Puede haber comprobaciones no satisfechas.
2. **Convergencia/balance:** el algoritmo cerró la ecuación dentro de la tolerancia.
3. **Factibilidad de las comprobaciones implementadas:** sólo se satisfacen los criterios que realmente se han modelado y para esos datos. No equivale a factibilidad completa ni certificación.

Un proceso detenido por falta de combustible o datos incompatibles conserva su diagnóstico; no se debe completar la curva inventando un tramo válido. Si la validación estricta genera una salida de diagnóstico, lea sus comprobaciones antes de aceptar el caso.

## 9. Comparar ejecuciones, Excel y aeronaves reales

En **Comparaciones**, seleccione una o varias ejecuciones completadas. Use la referencia real sólo cuando tenga sentido para la variante y misión; también puede incorporar referencias propias documentadas. Las ausencias permanecen vacías. La diferencia porcentual es una diferencia numérica condicionada por las entradas, no una medida universal de exactitud.

### Excel

La referencia distribuida es `datos/referencia/A-C_Preliminary_Sizing.xlsx`. Puede incorporar una copia XLSX como archivo del proyecto. El comparador adapta las entradas y evalúa las fórmulas compatibles del libro desde su XML: **no abre ni ejecuta Microsoft Excel nativo**. Un libro con funciones distintas o estructura incompatible puede requerir otro adaptador y se informa como tal.

La comparación separa el caso de avión del banco controlado que utiliza las mismas convenciones y ecuaciones de la hoja. Coincidir con ese banco comprueba implementación de esas fórmulas. Discrepar entre el programa y la hoja puede deberse a hipótesis diferentes: método de vacío, TSFC, reservas, polar, integración de fases o misión. Un denominador no físico en Loftin se informa como no evaluable; no representa una masa negativa válida.

La comprobación de la hoja distribuida evalúa **239 fórmulas** compatibles. Ese recuento describe el libro y el adaptador utilizados, no una identidad de todos los modelos. El caso histórico Raymer 6 y el caso de initial sizing pueden utilizar hipótesis y ecuaciones diferentes de las de la hoja; deben compararse junto con sus entradas efectivas.

### Datos reales

Las referencias incluidas son 737-800, 747-8 Intercontinental, 777-300ER y 787-8. Sus fuentes, variantes y limitaciones se conservan en `datos/menu/referencias_comparables.json`, `datos/benchmarks51/` y los manifiestos de `fuentes_pdf/`.

La MTOW publicada es un **límite** de una variante. No es la masa que debe producir cualquier misión VVIP. OEW depende de cabina/operador/servicios; los valores históricos del 777/787 no garantizan una cabina actual. No se ha verificado Sref primaria para todos los casos: la superficie auxiliar se conserva como hipótesis. El empuje de banco estático del certificado de motor no es un mapa instalado en vuelo. Combustible al soltar frenos, consumo de viaje y combustible utilizable no son la misma magnitud.

Para validar una predicción no deben fijarse al objetivo las magnitudes que después se llaman resultados. También deben coincidir payload, alcance, reservas, perfil, motor, atmósfera y definición de masas. El 747 fue usado en el desarrollo previo: no debe presentarse como prueba ciega completa aunque figure reservado frente a una eventual calibración nueva.

## 10. JSON fácil de editar por una IA

Los ejemplos completos se encuentran en `datos/menu/`. El esquema formal es `esquema_proyecto.json`. Puede solicitar a una IA que duplique un ejemplo, mantenga nombres y unidades, modifique únicamente las hipótesis pedidas y devuelva un JSON sin código ni comentarios.

| Clave raíz | Contenido |
|---|---|
| `formato`, `version`, `id`, `nombre` | Identidad del proyecto; formato `DMCVA_MENU`, versión 1 |
| `configuracion` | Requisitos completos del núcleo, incluyendo solver y académicos |
| `estimaciones` | Selectores y entradas históricas/manuales |
| `mision_tramos` | Lista ordenada de filas de misión |
| `ejecucion` | Etapa, modo, perfil, gráficas, análisis y MD2 |
| `comparacion` | Libro y referencia real elegidos |
| `archivos` | CSV/JSON de usuario como texto y XLSX como base64 |
| `referencias_reales` | Referencias propias con magnitudes, unidades y procedencia |

Las referencias a los datos distribuidos usan `datos/...`. Los archivos incorporados se referencian como `asset:nombre.csv` o `asset:nombre.json` en la ruta de configuración correspondiente. El XLSX se vincula en `comparacion.excel`. No use rutas absolutas ni `../`; para trasladar una tabla externa incorpore su contenido al proyecto. Los nombres de archivo y extensiones son limitados por el validador. El JSON no contiene instrucciones ejecutables ni comandos.

El esquema ayuda al editor a detectar errores de estructura y opciones; la comprobación del programa valida además rutas disponibles, dependencias entre métodos, misión, dominio físico y compatibilidad con la etapa. Validar sólo la sintaxis JSON no basta para autorizar una interpretación del resultado.

## 11. Límites científicos que siguen presentes

El menú amplía el acceso y la reproducibilidad, conserva el núcleo y sus advertencias. Los mapas de motor sintéticos, las hipótesis de colas/CG, el drag de descenso, los datos reales de dispositivos y la instalación del sistema AAR requieren evidencia específica del avión. Los contrastes documentales Zara, las pruebas de ecuaciones, el Excel y las referencias reales son evidencias distintas; ninguno reemplaza por sí solo esos datos.

La memoria de trabajo sigue necesitando geometría final, aerodinámica de mayor fidelidad o ensayo, derivadas y trim validados, cargas estructurales netas y dimensionado, integración de sistemas y seguridad, evacuación y análisis normativos. La tabla de cobertura indica si cada bloque está ejecutado con hipótesis, disponible con datos pendientes o necesita una herramienta externa. La existencia de una fórmula o una función en el inventario no implica que ese apartado esté terminado para el VVIP.
