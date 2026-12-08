# Datos y métodos de Raymer

Este directorio separa fuentes, transcripciones y métodos ejecutables por edición. **Una tabla disponible no implica que toda su información se aplique al cierre de la aeronave.** El [catálogo ejecutable](catalogo.json) identifica lo que admite la API general; el registro de cada edición conserva información documental adicional.

## Fuentes y ediciones

- **Edición 6, 2018:** libro completo aportado, *Aircraft Design: A Conceptual Approach*, Daniel P. Raymer, ISBN 9781624104909. [registry.json](edicion_6/registry.json) identifica el PDF mediante SHA-256 y recoge página impresa, página PDF y revisión visual de cada transcripción. En este archivo, la página PDF de texto principal corresponde a la impresa más 30.
- **Material adaptado a edición 7, 2024:** `Dimensionamiento_preliminar_aeronave_Raymer_V4.pdf` y `20260923_Cambios_Raymer_v7(1) (2).pdf`. [registro.json](edicion_7/registro.json) identifica ambos archivos. **V4 es la revisión del apunte docente, no la cuarta edición del libro.** El apunte declara adaptación a Raymer 7; el PDF Cambios contiene capturas sin portada editorial. Sus páginas PDF 2 y 3 repiten el mismo pliego 154–155. La [página del autor](https://aircraftdesign.com/aircraft-design-a-conceptual-approach/) identifica la séptima edición de 2024, ISBN 9781624107153, pero no autentica por sí sola cada captura aportada.

**El ejercicio de 150 pasajeros no es una base histórica de aeronaves.** AR=9.5, Swet/S=6, estrechamiento=0.24, CLmax=2.8, W/S=600 kg/m², T/W=0.30 y otras decisiones del ejercicio se conservan como hipótesis separadas. No deben incorporarse a una regresión como observaciones independientes ni adoptarse automáticamente para el VVIP.

## Qué significa cada clasificación

| Clasificación | Uso correcto |
|---|---|
| Tabla o valor publicado | Consultar la fila y sus unidades; no presentarlo como una regresión nueva. |
| Rango recomendado | Elegir una posición dentro del intervalo, identificando esa decisión. Los extremos no son dos observaciones para OLS. |
| Correlación publicada | Evaluar la forma y los coeficientes impresos; no volver a ajustar puntos artificiales generados desde esa misma ley. |
| Lectura de gráfico | Conservar puntos, categorías e incertidumbre visual. Una categoría sin eje X continuo, como figura 3.6, no define una regresión. |
| Ajuste propio a una gráfica | Coeficientes calculados por el programa a partir de lecturas digitalizadas. Son una aproximación a la figura, **no coeficientes publicados por Raymer**. |
| Fórmula del apunte / cita secundaria | Identificar su nivel de evidencia. Citar un valor no equivale a disponer de la tabla completa del libro. |
| Hipótesis del ejercicio | Entrada elegida para el ejemplo; requiere una decisión explícita antes de usarla en otro proyecto. |

## Inventario de transcripciones

La edición 6 contiene **34 CSV**. Las cifras entre paréntesis son filas documentales, no número de aeronaves observadas ni de ecuaciones implementadas.

| Grupo | Archivos de edición 6 y filas |
|---|---|
| Peso vacío global | `empty_fraction.csv` (16); `empty_fraction_refined.csv` (4) |
| Planta alar y geometría inicial | `aspect_ratio.csv` (12); `wing_geometry_guidelines.csv` (5); `dihedral.csv` (9) |
| Empuje y carga alar | `thrust_loading_mach.csv` (5); `thrust_loading_typical.csv` (5); `wing_loading_typical.csv` (8) |
| Fuselaje y colas | `fuselage_length.csv` (13); `tail_volume.csv` (11); `tail_geometry.csv` (7) |
| Aerodinámica global | `ld_wetted.csv` (6); `equivalent_skin_friction.csv` (10); `oswald.csv` (2) |
| Aerodinámica por componentes | `form_factors.csv` (3); `skin_friction_laminar.csv` (1); `roughness_cutoff.csv` (2); `skin_roughness.csv` (5) |
| CLmax e hipersustentación | `clmax_clean.csv` (1); `clmax_typical.csv` (4); `high_lift_angle.csv` (2); `high_lift_increments.csv` (9) |
| Misión y consumo típico | `mission_fractions.csv` (3); `tsfc_typical.csv` (3) |
| Figuras digitalizadas | `wetted_ratio_graph.csv` (10); `thickness_mach_graph.csv` (12); `taper_sweep_graph.csv` (7); `clmax_sweep_graph.csv` (49) |
| Pesos, auxiliares y equipamiento | `component_weights_transport.csv` (21); `component_weight_factors.csv` (19); `component_weight_inputs.csv` (55); `component_weights_approximate.csv` (22); `seats_miscellaneous.csv` (4); `lavatory_weights.csv` (3) |

La edición 7 contiene **10 CSV**, además de `registro.json` y `formulas.json`:

| Archivo | Contenido y procedencia |
|---|---|
| [tabla_3_1.csv](edicion_7/tabla_3_1.csv) | 19 familias; vacío global; Cambios PDF 1 / libro p.33. |
| [tabla_5_3.csv](edicion_7/tabla_5_3.csv) | 6 familias; T/W frente a Mmax; apunte PDF 12 / p.9. |
| [tabla_6_1.csv](edicion_7/tabla_6_1.csv) | 6 familias a reacción; vacío refinado; Cambios PDF 3 / libro p.154. |
| [tabla_6_2.csv](edicion_7/tabla_6_2.csv) | 13 familias de hélice; vacío refinado; Cambios PDF 3 / libro p.155. Transcripción documental; no implementada por la API general. |
| [tabla_6_3.csv](edicion_7/tabla_6_3.csv) | 15 filas visibles de longitud; Cambios PDF 4 / libro p.163. No se completó el borde recortado. |
| [formulas_catalogo.csv](edicion_7/formulas_catalogo.csv) | 25 expresiones documentadas; no equivalen a 25 métodos ejecutables del selector. |
| [hipotesis_apunte.csv](edicion_7/hipotesis_apunte.csv) | 13 elecciones del ejercicio, sin activación automática. |
| [valores_citados_no_tabla_completa.csv](edicion_7/valores_citados_no_tabla_completa.csv) | 19 valores o rangos citados sin tabla completa verificable. |
| [observaciones_apunte.csv](edicion_7/observaciones_apunte.csv) | 12 estimaciones secundarias sobre aeronaves; no datos primarios de fabricantes. |
| [disponibilidad.csv](edicion_7/disponibilidad.csv) | 14 entradas que identifican datos disponibles y ausencias. |

## Métodos ejecutables y conexión con el selector

El catálogo actual expone **40 métodos en edición 6 y 9 en edición 7**, con 40 identificadores distintos. El selector declara **32 parámetros** en `PARAMETROS`, dentro de [ecuaciones/raymer.py](../../ecuaciones/raymer.py). La tabla siguiente deriva de esa declaración; no confunde presencia en CSV con conexión al cierre.

**S** = disponible mediante un parámetro del selector y también consultable por API. **C** = sólo consulta por API general, sin enlace en `PARAMETROS`. “Disponible” significa que existe documentación para alguna clase admitida; no todas las clases tienen todas las filas. `—` exige conservar el modelo actual o elegir manualmente un dato; no activa una sustitución de edición.

| Identificador de método | Edición 6 | Edición 7 | Enlace del selector o uso |
|---|---|---|---|
| `fraccion_vacio_basica` | S · correlación | S · correlación | `masas.fraccion_vacio` |
| `fraccion_vacio_refinada` | S · correlación | S · correlación | `masas.fraccion_vacio` |
| `ar` | S · tabla/rango o ley por clase | — | `aerodinamica.ar` |
| `tw_referencia` | S · correlación | S · correlación | `seleccion.tw_min` |
| `tw_tipico` | S · rango | — | `seleccion.tw_min` |
| `ws_tipico` | S · tabla | — | `seleccion.ws_objetivo_n_m2` |
| `longitud_fuselaje` | S · correlación | S · correlación | `geometria.longitud_fuselaje_m` |
| `volumen_cola_h` | S · tabla | — | `geometria.vh` |
| `volumen_cola_v` | S · tabla | — | `geometria.vv` |
| `k_ld` | S · tabla | — | `aerodinamica.k_ld` |
| `ld_maximo` | S · correlación | S · fórmula del apunte, K citado | `aerodinamica.ld_max` |
| `cf_equivalente` | S · tabla | — | `aerodinamica.cfe` |
| `cd0` | S · fórmula | S · fórmula del apunte | `aerodinamica.cd0` |
| `cd0_desde_ldmax` | S · identidad de polar | S · identidad de polar | `aerodinamica.cd0` |
| `oswald` | S · fórmulas e interpolación LE | S · poca flecha LE≤30° | `aerodinamica.e` |
| `tsfc_crucero` | S · tabla típica | — | `propulsion.tsfc_crucero_h_inv` |
| `tsfc_espera` | C · tabla típica | — | Consulta; no reemplaza automáticamente la misión integrada. |
| `fraccion_despegue` | C · tabla | — | Consulta de dimensionamiento de primer orden. |
| `fraccion_ascenso` | C · tabla | — | Consulta de dimensionamiento de primer orden. |
| `fraccion_aterrizaje` | C · tabla | — | Consulta de dimensionamiento de primer orden. |
| `fraccion_ascenso_refinada` | C · Eq.6.9, Mach de crucero | C · fórmula del apunte | Consulta y first_order con modelo_ascenso=jet_inicial; no sustituye la trayectoria integrada. |
| `clmax_limpio` | S · correlación | — | `aerodinamica.clmax_clean` |
| `clmax_limpio_tipico` | S · rango aproximado | — | `aerodinamica.clmax_clean` |
| `clmax_aterrizaje_tipico` | S · valor aproximado del texto | — | `aerodinamica.clmax_to/landing/approach` |
| `clmax_dispositivos` | S · limpio más incrementos | — | `aerodinamica.clmax_to/landing/approach` |
| `swet_s` | S · lectura categórica | — | `aerodinamica.swet_s` |
| `ar_cola_horizontal` | S · rango | — | `geometria.ar_horizontal` |
| `ar_cola_vertical` | S · rango | — | `geometria.ar_vertical` |
| `taper_cola_horizontal` | S · rango | — | `geometria.taper_horizontal` |
| `taper_cola_vertical` | S · rango | — | `geometria.taper_vertical` |
| `factor_forma_ala` | S · fórmula | — | `aerodinamica.factor_forma_ala` |
| `factor_forma_fuselaje` | S · fórmula | — | `aerodinamica.factor_forma_fuselaje` |
| `factor_forma_nacela` | S · fórmula | — | `aerodinamica.factor_forma_nacela` |
| `cf_laminar` | C · fórmula | — | Consulta de Cf local laminar. |
| `reynolds_rugosidad` | C · fórmula | — | Consulta del límite por rugosidad. |
| `rugosidad` | C · tabla | — | Consulta por tipo de superficie. |
| `taper_tipico` | S · rango | — | `geometria.taper` |
| `espesor_grafica` | S · ajuste propio lineal | — | `geometria.espesor_relativo`; rama subsónica. |
| `taper_grafica` | S · ajuste propio exponencial | — | `geometria.taper`; ala sin torsión. |
| `clmax_grafica` | S · ajuste propio en coseno | — | `aerodinamica.clmax_clean/to/landing/approach`; AR=4–8. |

La GUI permite conservar **Actual**, introducir **Manual** o seleccionar **Raymer** por parámetro. Los parámetros manuales sin método histórico incluyen la flecha al cuarto de cuerda, la masa vacía directa y CD0 de despegue, aterrizaje y aproximación. El archivo [opciones_estimacion.json](../opciones_estimacion.json) arranca con todos los selectores en `modelo_actual`: sus campos manuales inactivos son propuestas editables, no requisitos ni observaciones. Los auxiliares de perfil, dispositivos, cargas y Mmax también son entradas del usuario.

### Estrategia pública de resistencia en código 5

La clave opcional `estrategia_aerodinamica` de las opciones admite cinco valores. Esta estrategia afecta a **resistencia y polar**; AR, geometría y CLmax conservan sus selecciones independientes.

| Estrategia | Elecciones efectivas |
|---|---|
| `por_parametro` | Valor por defecto cuando no se escribe la clave. Conserva los selectores existentes. |
| `actual` | Desactiva en memoria las selecciones de e, Swet/S, Cfe, KLD, L/D, CD0 limpio/de fases y factores de forma; conserva el método actual. |
| `raymer_cfe` | Activa `CD0=Cfe·Swet/S`. Conserva e/Swet/Cfe seleccionados; si estaban en Actual, completa las tablas/correlaciones disponibles de la edición elegida. Desactiva FF y la ruta KLD/L/D. |
| `raymer_ld` | Activa `CD0=π·AR·e/[4·(L/Dmax)²]`. Conserva e seleccionado y L/D manual si existe; en otro caso resuelve `L/Dmax=KLD·sqrt(AR/(Swet/S))`. Desactiva FF y Cfe. Un L/D manual hace inoperantes KLD y Swet/S. |
| `raymer_first_order` | Conserva las dos estimaciones iniciales `CD0=Cfe·Swet/S` y `L/Dmax=KLD·sqrt(AR/(Swet/S))` y **deduce** `k=1/[4·CD0·(L/Dmax)²]`, `e=1/(π·AR·k)`. e no procede de otra ley Oswald independiente. Desactiva e seleccionado y FF; identifica esas elecciones como ignoradas. |

Las estrategias no guardan ni alteran el JSON de entrada. `estrategia_resuelta` conserva elecciones originales, cambios, selecciones ignoradas/reemplazadas y elecciones efectivas en la configuración en memoria y sus evidencias de ejecución. Antes de ejecutar, revisar qué decisiones activas sustituyó la estrategia. Los CD0 manuales de fase, cuando se conservan en una ruta Raymer, son valores totales de esa configuración y no un incremento que deba sumarse otra vez.

En edición 7, `raymer_cfe` exige selecciones **Manual** explícitas para Swet/S y Cfe. `raymer_ld` exige Manual para Swet/S y KLD, salvo que se imponga un L/D máximo manual; no importa las tablas de edición 6. La regla Oswald documentada en el apunte de 7 sólo se aplica hasta LE=30°; con mayor flecha se requiere e manual o una extrapolación expresamente autorizada, que sigue sin constituir validación. La ausencia de una tabla en este catálogo refleja los PDF disponibles, no demuestra que la tabla no exista en el libro completo de 7.

En código 5.1, `raymer_first_order` exige Manual para Swet/S, Cfe y KLD al seleccionar edición 7. Puede sustituirse KLD por L/D máximo manual; Swet/S sigue siendo necesario para CD0. No se importa ninguna tabla de edición 6 ni se fuerza la ley Oswald 7 fuera de su dominio. En edición 6, usa las tablas de esa misma edición o las elecciones explícitas del usuario. La lectura automática Swet/S=6.3±0.1 es el marcador **Boeing 747** de Fig.3.6: aplicarlo a otro transporte es una hipótesis de transferencia, no una nueva constante histórica de toda la clase.

En esa estrategia, `origen_swet_s="seleccion"` conserva el comportamiento anterior y es el valor cuando se omite la clave. La alternativa explícita `origen_swet_s="geometria_actual"` sustituye cualquier selección manual/histórica de Swet/S por `(Swet_ala+Swet_fuselaje+Swet_H+Swet_V+Swet_nacelas)/S` del layout vigente. Las cinco partidas son obligatorias y positivas. La fuente se identifica como **geometría auxiliar**, sin atribución a una figura Raymer; no incorpora Cf, FF ni Q. En edición 7 esta opción proporciona Swet/S geométrico, mientras Cfe y KLD/L/D siguen requiriendo entradas manuales explícitas. Durante la carga se difieren Swet/S y e hasta que exista layout; cada polar vuelve a medir las áreas sin congelar el valor inicial. Las áreas de ala/colas, cuerpo equivalente y nacelas siguen siendo hipótesis del modelo; no sustituyen CAD ni mediciones. Esta clave sólo se admite para `raymer_first_order`.

La nueva estrategia es una **inferencia algebraica de coherencia**, no una regresión publicada, recalibración ni medición de e. Si se usan ambas leyes, la cancelación algebraica da `e=4·Cfe·KLD²/π`; con Cfe=0.0026 y KLD=15.5 resulta aproximadamente 0.7953. Cambiar AR o Swet/S no constituye un ajuste de esa e. Si los datos elegidos implican e fuera de (0,1], se rechazan por incompatibilidad con el dominio de la polar del programa; no se recortan. Las otras cuatro rutas y la ecuación Oswald literal siguen disponibles como alternativas.

Las fuentes primarias verificadas son Eq.3.12 (libro6 p.40), Eq.12.23 y tabla12.3 (p.416–417) y Eq.12.47 (p.444). La derivación inversa de k/e es del programa. [La auditoría de esta ampliación](auditoria_5_1/inferencia_y_convenciones.json) conserva las fórmulas, convenciones, fuentes y las páginas inspeccionadas. Su objetivo es la coherencia **inicial subsónica**; onda, receptor y configuraciones se añaden después, de modo que el L/D máximo efectivo puede ser menor que el objetivo inicial. No aplicar otro 0.866 a un L/D calculado al CL real.

Para pesos, la tabla3.1 es apropiada para la estimación de primer orden a partir de masa; tabla6.1 incorpora AR, T/W, W/S y Mmax en el dimensionamiento inicial previo al layout. La edición6 usa **suma** `a+b·producto`; la7 usa `a·producto` y otros exponentes. No se ha identificado una errata de unidades/exponentes en las filas de transporte implementadas. La tabla6.1 puede mejorar un contraste concreto sin convertirlo en validación general. Su nota de uso previo al layout sigue vigente: no usarla para optimizar el avión una vez definido su layout.

CD0 seleccionado representa la **base limpia**. Sustituye el buildup y sus excrescencias; por defecto elimina también la onda tabulada del modelo anterior. Sólo `incluir_onda_modelo_actual=true` en el selector de CD0 conserva esa onda como hipótesis separada. Después se añaden receptor y las configuraciones que corresponda. La identidad inversa de L/D usa el mismo k/e limpio de la polar aplicada; no emplea e de flaps para reconstruir CD0 limpio.

`diagnosticar_raymer` informa el máximo de la polar efectiva `1/(2·sqrt(CD0·k))`, sus e/k por configuración y la diferencia respecto del L/D máximo objetivo. El receptor, la onda u otros incrementos pueden hacer que el máximo efectivo sea menor que el objetivo. Ninguno de esos máximos equivale al L/D de toda la misión: para un CL concreto se usa `CL/(CD0+k·CL²)`, sin otro factor 0.866 automático.

Hay una conexión adicional para **seis pesos estructurales de edición 6**, mediante [ecuaciones/raymer_componentes.py](../../ecuaciones/raymer_componentes.py) y la sección `componentes` del JSON: ala, fuselaje, cola horizontal, cola vertical, tren principal y tren de morro, ecuaciones 15.25–15.30. Se configuran por JSON, no por las filas de `PARAMETROS` de la GUI. Las restantes ecuaciones de las 21 filas transcritas no se consideran implementadas por ese hecho. Seleccionar sólo algunas partidas mantiene un modelo híbrido con el método actual en las demás; no crea una estimación independiente completa de OEW. La masa vacía global y la sustitución por componentes son alternativas incompatibles; ambos trenes deben seleccionarse juntos.

## Fórmulas, unidades y convenciones

La API general se consulta con `estimar(id, entradas, edicion, clase, catalogo)`. Las entradas canónicas incluyen `mtow_kg`, `ws_n_m2`, `ar`, `tw`, `mach_max`, `sweep_le_deg`, `swet_s` y `cfe`. Devuelve valor, unidad, fórmula, fila de coeficientes, edición y advertencias; las fórmulas son código explícito, no cadenas evaluadas desde un CSV.

| Método | Forma y unidades relevantes |
|---|---|
| Vacío básico | `We/W0 = a·W0^C·Kvs`. El coeficiente métrico usa W0 numérico en kg; el FPS usa lb. |
| Vacío refinado a reacción, 6 | `[a+b·W0^C1·AR^C2·(T/W0)^C3·(W0/S)^C4·Mmax^C5]·Kvs`. W0 en lb, W0/S en lb/ft². |
| Vacío refinado a reacción, 7 | `a·W0^C1·AR^C2·(T/W0)^C3·(W0/S)^C4·Mmax^C5·Kvs`. No sustituirlo por la forma de edición 6. |
| Tabla 6.2 de hélice, 7 | Incluye hp/W0 y Vmax en kt, además de W0 en lb y W0/S en lb/ft². La expresión capturada no imprime Kvs. Sólo documental. |
| T/W y longitud | `T/W0=a·Mmax^C`; `L=a·W0^C1·M^C2`. La tabla 6.3 de edición 7 denomina M sin subíndice; sus filas de transporte tienen C2=0. |
| Aerodinámica global | `CD0=Cfe·Swet/S`; `L/Dmax=KLD·sqrt(AR/(Swet/S))`; `k=1/(π·AR·e)`. La identidad alternativa es `CD0=π·AR·e/[4·(L/Dmax)²]`. |
| Breguet del apunte | Crucero: `exp[-R·cT/(3600·V·L/D)]`, R en m, V en m/s y cT por peso en 1/h. Espera: `exp[-t·cT/(3600·L/D)]`, t en s. Estas expresiones documentales no sustituyen automáticamente la misión paso a paso. |
| Pesos por componentes | API SI, conversión interna a las unidades impresas: lb, ft, ft², pulgadas para longitud del tren y kt para velocidad. `masa_diseno_kg` es Wdg elegido explícitamente; `nz_ultimo` y `nl_ultimo` ya son factores últimos, sin otro 1.5 oculto. |

**We excluye la tripulación**, que aparece como término separado en el balance Raymer. Una OEW comercial puede incluir tripulación estándar y otras partidas operativas: armonizar primero las definiciones. No sumar de nuevo crew después de introducir una OEW que ya lo incluya. W/S en kg/m² es una carga por masa; W/S en N/m² es una carga por peso y difiere por g. T/W es adimensional; no introducir empuje en N dividido por masa en kg.

Kvs=1.04 es para **flecha variable**; un ala con flecha fija usa 1. Mmax no es Mach de crucero: 0.90 en las opciones iniciales es una hipótesis auxiliar explícita. Oswald utiliza flecha del **borde de ataque**, no del cuarto de cuerda. La gráfica de taper utiliza flecha al cuarto de cuerda. No confundir AR geométrico con un AR efectivo atribuido a winglets.

El contexto de código 5 no sustituye Mmax ausente por Mach de crucero. Los métodos que necesitan Mmax fallan hasta recibirlo explícitamente. Tampoco se permite que un auxiliar de una fila aerodinámica cambie silenciosamente AR/flecha/e de la geometría o polar aplicada; deben cambiarse sus selectores correspondientes.

## Editar datos y regenerar gráficos

Los CSV usan UTF-8 y separador `;`. Mantener nombres de columnas, clases, unidades y procedencia. Editar un coeficiente crea una variante del usuario: el catálogo compara su SHA-256 con la transcripción original y devuelve un aviso; no convertir la variante en “coeficiente publicado” cambiando el hash sin documentar su origen.

Desde la raíz del programa:

```text
python configurar_estimaciones.py
python configurar_estimaciones.py --comprobar
python herramientas/graficas_raymer.py
```

El último comando usa el catálogo y la misma API del programa. Genera **11 PNG y 11 SVG** y [galeria.html](graficas/galeria.html), con tablas CSV descargables incorporadas, páginas y capturas originales. `--salida RUTA` cambia el destino de la galería. [ajustes.json](graficas/ajustes.json) y [ajustes.csv](graficas/ajustes.csv) distinguen leyes publicadas de los nueve ajustes propios: espesor subsónico, taper y siete configuraciones de CLmax. [curvas.csv](graficas/curvas.csv) distingue lecturas originales, leyes evaluadas y curvas ajustadas. `manifest_graficas.json` y `qa_galeria.json` registran integridad; hay que inspeccionar visualmente después de cambiar datos o fórmulas.

Las páginas conservadas en [graficas_originales](graficas_originales/manifest.json) son las cuatro figuras digitalizadas de edición 6 y tres pliegos relevantes atribuidos a edición 7, con hashes. No se necesita copiar el libro completo para revisar esas lecturas. Las imágenes de origen permiten revisar los puntos; modificar sólo una imagen PNG no modifica los datos del cálculo: deben actualizarse los CSV y regenerarse los artefactos.

## Límites que deben conservarse visibles

- **Sin sustitución automática entre ediciones.** No hay en el material aportado de 7 una tabla completa de AR, Cfe o volúmenes de cola, ni las figuras históricas de espesor, taper y CLmax. Elegir manualmente el dato o cambiar de edición de forma explícita. La mezcla avanzada requiere autorización en opciones y debe seguir identificando el origen de cada parámetro.
- Las correlaciones globales de vacío son estimaciones previas al layout. Las capturas recomiendan después suma por componentes y análisis de detalle. Aquí no se publican límites de masa ni incertidumbre suficientes para garantizar su extrapolación al VVIP.
- Los ajustes de figuras conservan incertidumbres **de lectura**, no intervalos de confianza ni precisión física. Un R² alto no es validación independiente; algunos residuos del ajuste superan las barras de lectura. La rama supersónica de espesor se conserva separada, sin forzar la recta subsónica. La figura de CLmax sólo documenta AR=4–8.
- La tendencia de taper es para carga aproximadamente elíptica **sin torsión**. Taper muy pequeño requiere revisar pérdida, torsión y configuración; la curva no prescribe automáticamente una solución práctica.
- Cfe·Swet/S y el desglose `Cf·FF·Q` son alternativas: no sumarlos. Las estimaciones de L/D y de polar pueden discrepar. Seleccionar L/D en el cierre requiere la identidad `cd0_desde_ldmax`, según el validador de opciones.
- Un TSFC típico modifica la referencia del mapa sintético existente; no proporciona un mapa real de motor en altitud, Mach y potencia. No duplicar reservas con el factor 1.06 ni aplicar 0.866 de nuevo a un L/D ya evaluado en la polar al CL real.
- Se preservan anomalías de fuente: tabla 6.3 de 7, Homebuilt-Composite, C1=0.130 produce longitudes sospechosas; tabla 12.5 de 6 contiene una conversión incoherente de rugosidad para composite moldeado. Verificar con autor/editor antes de adoptar esas filas; no se corrigen por intuición.

En el caso geométrico auxiliar de contraste 747 (AR=68.4²/554, taper=0.28 y flecha de cuarto=37.5°), la edición 6 produce LE≈39.81° y **e≈0.48027** mediante Eq.12.49. La transcripción es correcta. La fuente exige AR/flechas «normales», excluye planeadores de alto AR y califica el método como simplificado; recomienda el método de succión de borde de ataque. La banda típica e=0.70–0.85 es una advertencia de revisión, no un recorte ni prueba suficiente de que la ecuación sea adecuada para un transporte moderno. Con el mismo AR, ese e implica un k aproximadamente 1.77 veces el obtenido al imponer e=0.85. Ninguno de los dos se considera validado para el avión por esa comparación.

La ecuación turbulenta 12.27 **no es legible en el PDF6 aportado**: libro420/PDF450 termina después de «Turbulent:» y la página siguiente ya presenta la figura/cutoff. El catálogo no reconstruye sus coeficientes de memoria ni los atribuye a esa fuente. La rugosidad se devuelve en metros; el cociente longitud/k del cutoff exige unidades coherentes. Para composite moldeado, elegir explícitamente `usar_conversion_fps=true` usa 7e−6ft×0.3048=2.1336e−6m, conservando la cifra métrica impresa discrepante en la fila de origen.

## Cálculo algebraico de primer orden 5.1

`ecuaciones.first_order.first_order(root,cfg,segmentos=None,opciones=None,*,geometry=None)` es una estimación separada de la trayectoria integrada. Rechaza reabastecimientos. No calcula estabilidad, control, campo, techo ni capacidad; sus comprobaciones sólo verifican el balance algebraico. Conserva una copia de la configuración y devuelve historial, fuentes, estrategia resuelta y advertencias, sin modificar entradas ni escribir resultados.

Las opciones se leen de `cfg.primer_orden` y pueden sobrescribirse en el argumento `opciones`: `metodo_vacio` admite `selector` (elección global existente o básica si no hay elección), `basico` y `refinado`. Una masa We manual se conserva sólo con `selector`. Las sustituciones por componentes no se mezclan con este balance global. El modelo usa `raymer_first_order` para su polar y deja explícita la estrategia recibida y la aplicada en la salida.

El producto de fracciones incluye start/taxi/TO, ascenso, crucero y aterrizaje; en edición 6 las fracciones históricas son .97, .985 y .995. `modelo_ascenso="jet_inicial"` cambia el ascenso a Eq.6.9: `1.0065−.0325·Mcrucero` (libro150/PDF180). `fraccion_start`, `fraccion_ascenso` y `fraccion_aterrizaje` permiten datos explícitos. En edición 7 se exigen estas tres entradas manuales, sin importar tabla3.2 de6.

El crucero usa Breguet con cT en1/h y R/V convertido a horas. Por defecto usa `.866·L/Dmax`, condición óptima inicial del libro para reactor, sin volver a evaluar CL a W/S y altitud prescritos. `factor_ld_crucero` permite declarar otra hipótesis. La altitud por defecto11000m determina TAS y el estado del mapa; no impone la condición óptima de CL. `tsfc_crucero_h_inv` y `tsfc_espera_h_inv` permiten entradas explícitas; si no se suministran se usa el selector/mapa configurado de crucero y tabla de espera6. En edición7 la espera igual a crucero es una hipótesis declarada, sin tabla7. Las nuevas referencias de motor publicadas se conservan en sus fuentes; la forma del mapa fuera del punto sigue siendo una hipótesis.

El alcance toma, en este orden, `alcance_total_destino_nmi`, `alcance_transporte_objetivo_nmi` y `alcance_nmi`; la salida informa el campo consumido. Representa el alcance global simplificado: no se le vuelve a sumar distancia de ascenso/descenso. `reservas="auto"` aplica las reservas explícitas si hay alternativo, espera, contingencia o reserva absoluta; en otro caso aplica1.06 al combustible quemado. Las alternativas `explicitas`, `factor_1_06` y `sin_reservas` son deliberadas y se advierte si ignoran requisitos escritos. La reserva final principal `reserva_final_kg` prevalece sobre el alias `reserva_final_min_kg`, incluso si el valor principal es cero; no se suman entre sí. Una política explícita nunca añade otro1.06.

Sin layout, primer orden debe usar `origen_swet_s="seleccion"`. Si se elige `geometria_actual`, se exige `geometry` o `cfg._geometria_actual`: la función declara que **congela la razón Swet/S del layout aportado** durante su balance. No crea un layout por iteración. INITIAL integrado sí debe aportar a cada polar la geometría vigente; `medir_swet_s_geometria` sirve también para auditar las cinco partidas de forma independiente.

La auditoría rápida `python herramientas/auditar_raymer.py` genera JSON y dos CSV bajo `validacion/resultados_raymer/auditoria_codigo5/`, sin ejecutar la misión. Documenta disponibilidad, Oswald, diez ajustes de lecturas y rugosidad. Para Swet/S=6.3±0.1, sólo la incertidumbre de lectura implica CD0=0.01612–0.01664 con Cfe=0.0026. Ese intervalo **no incluye** dispersión de Cfe, forma de avión, onda ni precisión física del modelo.

Este README describe datos y conexiones implementadas. Los resultados de comprobación del avión, factibilidad, campo, misión o calibración se deben consultar en sus informes de ejecución; no se deducen de la existencia de este catálogo.
