# Qué introducir para usar las demás funciones del programa

Guía de entradas de la copia `Codigo_4_Mejorado_con_menu`, revisada el 20/10/2026 mediante lectura de código, plantillas y catálogo. No se ejecutó ningún nuevo diseño para esta guía. Los números ya distribuidos son ejemplos o hipótesis del programa; no se convierten en datos confirmados del VVIP por copiarlos.

## 1. Flujo práctico en el menú

1. En **Caso**, partir de un caso o duplicar un proyecto para conservar el original. Para aprender están los casos Zara; para preparar el integrado existe «VVIP · integrado». Este último contiene supuestos heredados que hay que sustituir o justificar.
2. En **Caso**, revisar las secciones de configuración. En **Parámetros**, decidir el origen de cada magnitud. En **Misión**, editar la tabla de tramos si se usará integrado. En **Datos**, incorporar y asignar los CSV/JSON/XLSX necesarios.
3. En **Solver y análisis**, elegir etapa y objetivo, y activar solamente los análisis necesarios. Pulsar **Comprobar datos** y revisar además el contexto científico; la validación estructural no demuestra que los datos sean físicos.
4. Guardar y calcular. En **Resultados**, revisar las comprobaciones y el resultado completo, además del estado «Completado». Una ejecución completada puede conservar incumplimientos o datos pendientes.
5. Descargar el ZIP de la ejecución para conservar entradas y trazas. Usar **Comparaciones** después del cálculo cuando se quiera contrastar ejecuciones, una referencia publicada o Excel.

El proyecto portátil del menú es un JSON `DMCVA_MENU` con `configuracion`, `estimaciones`, `mision_tramos`, `ejecucion`, `comparacion`, `archivos` y `referencias_reales`. Un JSON de requisitos suelto o la plantilla de un bloque no es un proyecto completo importable. En las rutas siguientes, **C** significa `configuracion` y **E** significa `estimaciones`, ambos en la raíz del proyecto del menú. En los JSON de requisitos distribuidos, las secciones de C aparecen directamente en la raíz. No pegar el prefijo C dentro del archivo de requisitos.

El menú usa `mision_tramos` como tabla efectiva y la materializa en un CSV por ejecución; editar sólo `C.mision.archivo_segmentos` no sustituye la tabla del proyecto abierto. Los archivos de datos deben apuntar a `datos/...` o incorporarse como `asset:nombre.csv`/`asset:nombre.json`. Incorporar un archivo sin asignarlo a su entrada no cambia el modelo.

## 2. Qué permite cada etapa

| Función | Selección exacta del proyecto | Qué necesita antes de calcular | Qué estima o comprueba |
|---|---|---|---|
| Primer orden | `ejecucion.etapa="first_order"` | Requisitos de misión, payload/crew, fracciones, TSFC y ley global de vacío compatibles | Balance global y Breguet; sin trayectoria CSV integrada, AAR, campo, tanques ni control |
| Dimensionamiento inicial | `ejecucion.etapa="initial_sizing"` | Entradas preliminares de masa, polar, consumo y restricciones | Cierre masa/polar/CL y matching académico; puede servir de avión fijo para MD2 |
| Integrado: dimensionar | `ejecucion.etapa="integrado"`, `ejecucion.modo="dimensionar"` | CSV compatible, motor, geometría, masas, pista, depósitos y control | Cierra candidatos de W/S con misión, combustible y comprobaciones implementadas |
| Integrado: avión fijo | `ejecucion.etapa="integrado"`, `ejecucion.modo="verificar_aeronave"` | Lo anterior más `C.aeronave_fijada` completo y motor fijado coherente | Evalúa el avión impuesto; MTOW, ala o motor fijados son entradas |
| MD2 | `ejecucion.etapa="initial_sizing"`, `ejecucion.md2="documento"`, `"polar"` o `"ambos"` | Avión obtenido en initial sizing y `C.zara.md2` | Permanencia/contactos sobre el mismo avión |
| Bloques académicos | Acción «Calcular bloques definidos» | `C.academicos.<id>` completo por bloque, o resultado previo compatible si usa `@` | Evalúa sólo los bloques presentes |

`ejecucion.md2="no"` desactiva MD2. Un contacto MD1 en el CSV exige integrado y no se admite en las etapas preliminares. Sensibilidad y análisis adicionales del solver requieren integrado; el perfil de componentes exige initial sizing o integrado.

Ejemplos existentes para aprender: `datos/casos_zara/primer_orden.json`, `datos/casos_zara/initial_calibrado.json`, `datos/ejemplos/caso_integrado_Zara.json`, `datos/casos/codigo5/747_verificacion.json` y `datos/casos/codigo5/vvip.json`. La verificación Zara fija el avión de su caso inicial; no valida de forma independiente sus entradas.

### 2.1. Método de curvas y selección del punto inicial

En la copia revisada hay una tarjeta **Punto del dimensionamiento inicial** en Solver y análisis. Son decisiones distintas: qué familia de curvas se evalúa y qué punto se realimenta al cierre de masa/geometría. Los proyectos heredados conservan su comportamiento al abrirlos; los nuevos controles se guardan cuando se editan.

| Ruta exacta del proyecto | Opciones y efecto |
|---|---|
| `C.initial_sizing.punto_diseno.metodo` | `"legacy"` conserva la ruta del caso; `"loftin_pdf1"` usa la revisión del PDF1; `"raymer_v4"` la formulación del PDF2 |
| `C.initial_sizing.punto_diseno.criterio` | `"manual"` usa los valores declarados; `"minimo_tw"` corresponde al punto A de mínimo T/W; `"maximo_ws"` al punto B de máximo W/S admisible; `"motor_fijo"` al punto C con el empuje disponible fijado |
| `C.initial_sizing.punto_diseno.aplicar` | `true` realimenta el punto elegido al dimensionamiento; `false` permite consultar el matching manteniendo la selección del caso |
| `C.seleccion.ws_objetivo_n_m2` y `C.seleccion.tw_min` | Entradas del punto manual, en N/m² y adimensional respectivamente; no se crean otras claves de W/S o T/W dentro de punto_diseno |

El punto declarado en el ejemplo Raymer, 600 kg/m² y T/W=0,30, es una elección manual del documento. En la entrada SI corresponde a W/S=5883,99 N/m² (600×9,80665). No presentarlo como el óptimo calculado A o B. En criterio motor fijo, T/W=número de motores×empuje por motor×eficiencia de instalación/(m0×g); cambiar masa modifica T/W, no el tamaño del motor. Revisar `C.propulsion.modo_empuje="fijo"` y su empuje declarado para el punto C.

Los auxiliares opcionales existentes se muestran en **Supuestos adicionales de las curvas**. Entre ellos pueden figurar `vapp_max_kt` (kt), `factor_vapp_vs` (adimensional), `mach_max` (adimensional) y `kL_kg_m3` (kg/m³). La procedencia y el método determinan la constante aplicable: no trasladar una constante de Loftin al ejemplo Raymer sin declararlo. Las hipótesis de crucero libre/altitud se documentan en el caso que las activa y exigen BPR, CL y condiciones del mismo modelo.

Si W/S o T/W está seleccionado como Manual en **Parámetros**, la tarjeta edita el `E.parametros["seleccion.ws_objetivo_n_m2"].valor` o `E.parametros["seleccion.tw_min"].valor` efectivo. Con origen Actual edita la configuración base. Si el origen es Histórico hay que cambiarlo a Manual para imponerlo: una cifra de C no debe parecer aplicada cuando el selector la sustituye.

Para añadir crucero a las curvas, el objeto es `C.initial_sizing.punto_diseno.crucero`. Sus variantes no son intercambiables:

| `crucero.modo` | Entradas y alcance |
|---|---|
| `"tabulada"` | Tabla `C.initial_sizing.punto_diseno.puntos_crucero[]` con `ws_kg_m2`, `tw`, `h_m`, al menos dos abscisas diferentes y fuente en `fuente_puntos_crucero`; interpolación dentro del dominio de la tabla |
| `"polar_fija"` | `crucero.altitud_m`, `crucero.alpha` (empuje de crucero/empuje TO de referencia), `crucero.beta` (masa/MTOW), Mach general y polar del caso; altitud fija |
| `"loftin_altitud_libre"` | `crucero.bpr`, `crucero.cl_diseno`, `crucero.ld_crucero`, `crucero.altitud_min_m`, `crucero.altitud_max_m`, `crucero.beta`; estima altura mediante presión ISA y modelo de pérdida de empuje Scholz/Loftin. Es una aproximación, no un deck real |

`C.initial_sizing.punto_diseno.incluir_crucero` decide si entra en la envolvente, y `exigir_dominio_crucero` si se exige permanecer dentro del dominio declarado. Los resultados distinguen matching incompleto o punto fuera de dominio. Las curvas de crucero de altitud fija no deben presentarse como la curva de altitud libre del PDF1.

Para el prelayout, `C.initial_sizing.geometria_preliminar.fraccion_alerones_s`, `.fraccion_elevador_sh` y `.fraccion_timon_sv` son fracciones en (0,1) de las áreas de ala, cola horizontal y cola vertical. El programa obtiene áreas, no autoridad aerodinámica. Si faltan, aparecen pendientes. La cabina por clases opcional está en `.geometria_preliminar.cabina`: `clases[]` contiene `nombre`, `pasajeros` y `asientos_por_fila` enteros, `pitch_m` y `ancho_asiento_m`; completar `ancho_pasillos_total_m`, `holguras_total_m`, `espesor_estructura_total_m` y `longitud_servicios_m`. Contrasta ancho/longitud aproximados con la geometría adoptada; no determina evacuación.

`C.initial_sizing.comparar_primer_orden` activa el contraste asociado. En **Resultados → Resumen**, **Mostrar detalle del cálculo** carga la tabla de puntos A/B/C/Manual/Avión calculado, su factibilidad, el contraste de masas con primer orden y finura/Swet/mandos preliminares. Si el contraste no dispone de entradas compatibles muestra su motivo y permanece pendiente. Las áreas o masas no exportadas aparecen «No calculado».

Casos nuevos en la biblioteca: **PDF1 · Loftin con motor fijo**, **PDF2 · Raymer primer orden**, **PDF2 · Raymer primer orden refinado** y **PDF2 · Raymer dimensionamiento inicial**. Sus archivos están en `datos/casos_pdf_sizing/`, con nombres `pdf1_v4b_motor_fijo.json`, `pdf2_raymer_v4_first_order.json`, `pdf2_raymer_v4_first_order_refinado.json` y `pdf2_raymer_v4_initial.json`. Cada caso usa sus propias opciones. Su CSV `segmentos_compatibilidad.csv` tiene una fracción 1 para satisfacer el formato del menú: no es una trayectoria integrada ni agrega una misión VVIP.

## 3. Manual, Actual y Raymer: qué aporta cada uno

| Origen | Campo exacto | Usuario aporta | Programa aporta |
|---|---|---|---|
| Actual | `E.parametros["ruta"].modo="modelo_actual"` | Configuración base y sus modelos/CSV | Conserva el método existente; puede seguir siendo un buildup o una hipótesis |
| Manual | `E.parametros["ruta"].modo="manual"`, `.valor` numérico | Valor físico y fuente en la unidad de esa fila | Lo aplica; no lo vuelve a estimar |
| Raymer | `E.parametros["ruta"].modo="historico"`, `.correlacion` | Edición, clase y auxiliares de la correlación | Evalúa la correlación disponible y conserva su trazabilidad |

El identificador de ruta es una clave con puntos, por ejemplo `E.parametros["aerodinamica.ar"]`; no es otro objeto `aerodinamica` anidado dentro de `parametros`. `E.activo=true` sólo habilita selectores: no convierte todas las filas en Raymer.

En **Parámetros**, revisar también `E.edicion` (`"edicion_6"`/`"edicion_7"`), `E.clase`, `E.entradas` y, cuando exista, la estrategia de polar. Los auxiliares incluyen `mach_max` y `kvs`; para CLmax hacen falta perfil, fracciones y tipos de flap/slat, extensiones y flecha de bisagra. Todos son datos o decisiones del usuario, no resultados deducidos del requisito de alcance. Mach máximo y Mach de crucero son entradas distintas.

En **Solver y análisis**, `ejecucion.perfil_estimacion` permite `"conservar"`, `"manual"`, `"historico_6"`, `"historico_7"` y `"componentes"`. Las selecciones explícitas por fila tienen prioridad; pulsar **Aplicar perfil a los selectores** si se quiere sustituirlas. Cambiar sólo el desplegable puede dejar filas previas prevaleciendo.

Ejemplos ya existentes: `datos/ejemplos/parametros_mixtos.json`, `parametros_vacio_manual.json` y `parametros_edicion7_completada.json`. Estos archivos describen selectores, no un proyecto completo. El ejemplo de We manual contiene una masa procedente de un cálculo previo, no una medición del VVIP.

Elegir una única ruta de vacío: **We sin crew en kg**, **We/W0 global**, o **componentes**. El cálculo añade crew e incrementos netos VVIP. No activar We y fracción global a la vez; tampoco combinarlas con componentes históricos. Para fijar We en `E.parametros["masas.vacio_sin_crew_kg"]`, dejar la fracción vacía en Actual.

Para resistencia, respetar la cadena elegida: `Cfe` y `Swet/S` necesitan CD0 histórico `"cd0"`; `K_LD` necesita L/D histórico conectado a CD0; L/D máximo suele aplicarse con `"cd0_desde_ldmax"` o mediante la estrategia coherente `"raymer_first_order"`. No activar CD0 global y factores de forma del buildup simultáneamente. La opción `incluir_onda_modelo_actual` de la fila CD0 debe decidirse expresamente si se usa: una tabla de onda hipotética no se convierte en resistencia de onda validada.

La edición 7 distribuida es parcial: si falta una correlación, elegir una entrada manual justificada o otra edición explícita. No sustituir silenciosamente datos ausentes de la 7 por la 6. `permitir_mezcla_ediciones` y `permitir_fuera_dominio` arrancan en false.

## 4. Qué completar para el estudio integrado

Las unidades base son kg, m, m², N, m/s, s, nmi y grados, salvo derivadas por radián. W/S se introduce en **N/m²**, no kg/m². Los sufijos y la tabla del menú ayudan, pero los datos deben proceder de una fuente o hipótesis declarada.

| Bloque y rutas exactas tras C | Datos que prepara el usuario | Efecto y prioridad |
|---|---|---|
| `masas` | `tripulantes`, `masa_por_tripulante_kg`, `ocupantes_totales`; payload y deltas VVIP con sus posiciones; método de vacío, `factor_tecnologia_oew`, `factor_sistemas`, `factor_tren`, `n_ultimo` | Crew se suma aparte; ocupantes totales no crea automáticamente pasajeros/equipajes. Los CSV de payload e inventario sustituyen los valores resumidos |
| `mision` | `alcance_nominal_destino_nmi` o alcance principal, `mach_crucero`, `alternativo_nmi`, `espera_min`, `contingencia_fraccion_trip`, `reserva_final_kg`, `taxi_previo_kg`, `paso_integracion_s`, `perfil_ascenso`, `fraccion_empuje_ascenso` | Si existe alcance nominal al destino prevalece sobre total/al objetivo/alcance de crucero; no sumar reservas por duplicado. En integrado se descuenta distancia de transiciones para obtener crucero |
| `aerodinamica` | `ar`, `e`, `cd0`, `cd0_to`, `cd0_landing`, `cd0_approach`, `clmax_clean`, `clmax_to`, `clmax_landing`, `clmax_approach`, `metodo` | Coeficientes adimensionales; método `buildup` requiere modelo de componentes; selectores activos pueden sustituir los números base |
| `propulsion` | `numero_motores`, `modo_empuje`, `empuje_motor_sin_instalar_n` si fijo, `eta_instalacion_sl`, `archivo_mapa_motor`, `factor_tsfc`, `factor_max_continuo`, `rating_ascenso`, límites temporales de takeoff | Motor fijo usa rating/instalación; dimensionado obtiene la escala de empuje del matching. Un mapa sintético limita el significado de la comprobación |
| `aeropuerto` | `altitud_m`, `delta_isa_k`, `pista_to_m`, `pista_landing_m`, CL y rozamientos de rodaje/frenada, velocidades como factores de Vs, reacción al fallo, rotación y pantalla | Restricciones de campo en condiciones declaradas. `metodo_despegue="campo_compensado"` necesita hipótesis de fallo motor; no certifica el avión |
| `ascenso` | `altitud_aeo_m`, `mach_aeo`, `gradiente_aeo`, `techo_m`, `roc_techo_m_s`, `beta_techo`, `beta_aeo`, `beta_final_to`, `factor_vfinal_vs_clean` | Define restricciones; β es masa/MTOW, gradiente es adimensional y ROC m/s. No sustituye los ascensos de la tabla de misión |
| `geometria` | `taper`, `flecha_cuarto_cuerda_deg`, `espesor_relativo`, límites de b, `vh`, `vv`, brazos de cola, nariz/cono/diámetro, archivo de zonas | Ala/colas/fuselaje de bajo orden. Layout y límites geométricos deben justificarse antes de tratar resultados como diseño VVIP |
| `combustible` | `densidad_kg_m3`, `inicio_tanque_semiala`, `fin_tanque_semiala`, `factor_area_seccion`, `utilizacion_volumen`, `tanque_central_util_m3` | Estima capacidad útil. Las posiciones son fracciones de semienvergadura; el volumen central ya es útil |
| `estabilidad` | Posiciones `x_*_fraccion_lf`, `x_fuel_fraccion_mac`, `xac_wf_mac`, `eta_h`, `a_h_por_rad`, `a_wf_por_rad`, `downwash_derivada`, `correccion_fuselaje_mac`, `margen_estatico_min`, geometría motor y autoridad de timón | Estima CG/margen y control con los datos dados. Fracción de longitud de fuselaje y fracción MAC tienen referencias distintas |
| `control` | `activo`, `redimensionar_colas`, `vh_max`, `vv_max`, límites de incidencia/elevador, `eficacia_elevador`, `cl_h_min/max`, CL0/Cm0 por fase, tanques y orden de consumo | Trimado y autoridad. En modelo 5, `factor_aumento_cola` es legado sin efecto; no se puede reparar un dato físico cambiando ese factor |
| `reabastecimiento` | `masa_sistema_kg`, `delta_cd0_receptor`, `factor_masa_max_vuelo` y contactos en misión | Añade receptor si hay contactos. No duplicar su masa en el inventario. `capacidad_limitante` es legado y no permite eludir la capacidad física |
| `maniobras` | `incluir_giro`, `inclinacion_deg`, `altitud_m`, `mach`, `beta` | Añade restricción de giro; no crea por sí solo un tramo girando ni su consumo |
| `seleccion` y `solver` | Malla W/S y objetivo, límites T/W, márgenes; `semilla_mtow_kg`, `relajacion`, `tolerancia_relativa`, `max_iteraciones`, `estrategia`, `numero_vecinos`, `max_iteraciones_por_candidato` | La semilla inicia y no impone MTOW. No relajar tolerancia para ocultar divergencia. `malla_completa` devuelve el primer candidato que cumple en su orden de búsqueda; no optimiza globalmente |

En modo fijo, completar `C.aeronave_fijada.mtow_kg`, `.superficie_alar_m2`, `.envergadura_m`, `.longitud_m` y, si se quiere imponerlo, `.combustible_inicial_kg`. Revisar `C.propulsion.modo_empuje="fijo"` y su empuje, y los límites adicionales de aeronave si se incorporan. En modo dimensionar esas magnitudes deben distinguirse de restricciones o anclas de referencia.

### Tablas auxiliares que hay que preparar

| Asignación en C | Ejemplo incluido | Columnas y unidades |
|---|---|---|
| `masas.archivo_payload` | `datos/carga_pago.csv` | `grupo;cantidad;masa_unitaria_kg;x_fraccion_lf;procedencia`; masa total = cantidad × masa unitaria; posición fracción Lf |
| `masas.archivo_inventario_vvip` | `datos/inventario_vvip.csv` | `grupo;partida;masa_kg;x_fraccion_lf;procedencia`; partidas admitidas: `interior_vvip_adicional_kg`, `sistemas_adicionales_kg`, `redundancia_adicional_kg` |
| `masas.archivo_reparto_vacio` | `datos/reparto_vacio.csv` | `grupo;fraccion;procedencia`; fracciones no negativas que sumen 1. Es reparto contable del vacío existente, no nueva predicción de masas |
| `geometria.archivo_zonas_cabina` | `datos/zonas_cabina.csv` | `zona;longitud_m;procedencia`; las longitudes contribuyen al mínimo de fuselaje |
| `propulsion.archivo_mapa_motor` | `datos/mapa_motor.csv` | Versión simple: `altitud_m;mach;alpha;tsfc_h_inv`; α es factor de empuje de referencia y TSFC h⁻¹. Un deck con ratings debe cubrir las condiciones exigidas y declarar sus convenciones |
| `archivo_modelo_componentes` | `datos/modelo_componentes.json` | Objeto con referencia de masa/geometría, componentes, exponentes, estaciones y modelo de resistencia/alta sustentación; ver sección siguiente |

## 5. Cómo definir la misión integrada

En **Misión** editar `mision_tramos[]`. Los CSV usan punto decimal y `;`. Cabeceras básicas: `nombre;tipo;grupo;valor;altitud_m;mach;procedencia`. Según el tipo se añaden `duracion_s`, `altitud_fin_m`, `mach_fin`, `motores_operativos`, `fraccion_empuje` y datos de transferencia. La primera fila debe ser `fraccion`; todos los tramos `grupo="mision"` deben preceder a los `grupo="reserva"`.

| tipo | Entradas específicas y significado |
|---|---|
| `fraccion` | `valor` es masa después/antes entre 0 y 1. Es combustible agregado, no trayectoria |
| `crucero` | `valor` es fracción del alcance de crucero; las fracciones deben sumar 1; `altitud_m` y `mach` constantes |
| `ascenso` / `step_climb` | Altitud y Mach inicial/final continuos con vecinos. Final superior a inicial. Con ascenso energético duración resulta del empuje; para perfil prescrito hace falta `duracion_s` positiva |
| `descenso` / `trayectoria` | Inicio/fin de altitud y Mach más `duracion_s` positiva. En descenso final inferior; revisar demanda de resistencia adicional y continuidad |
| `alternativo` | Usa `C.mision.alternativo_nmi`; altitud/Mach constantes |
| `espera` | `duracion_s` explícita o duración de `C.mision.espera_min`; altitud/Mach constantes |
| `reserva_tiempo` | Grupo reserva; `valor` entre 0 y 0,3 multiplicado por tiempo hasta destino |
| `reabastecimiento` | Contacto nivelado con altitud/Mach, `duracion_s`, `tasa_transferencia_kg_s`, `eficiencia_transferencia`, objetivo bruto y reserva mínima antes de contacto; `contacto_exitoso` para fallo |

En contacto, `combustible_objetivo_bruto_kg` es la transferencia bruta solicitada, no la capacidad final del tanque. Su máximo depende de tasa × duración y eficiencia; el avión consume durante todo el contacto incluso si se marca fallido. Cuidar el valor de `reserva_min_precontacto_kg`. La compatibilidad/disponibilidad de cisterna y caudales reales son datos externos.

Ejemplos para inspeccionar y copiar a un proyecto de trabajo: `datos/ejemplos/mision_integrada_MD1.csv` (perfil propuesto para Zara), `datos/segmentos_mision_refuelling.csv` (contactos) y `datos/segmentos_mision.csv` (fracciones heredadas). El último no representa por sí mismo un ascenso energético detallado. Mach y altitud escritos en cada fila prevalecen sobre los valores generales; cambiar el Mach general puede no cambiar una fila ya explícita.

## 6. Qué necesita el desglose de componentes

Hay dos niveles distintos. El perfil `componentes` establece `C.masas.metodo_oew="componentes"` y `C.aerodinamica.metodo="buildup"`: usa el modelo de ancla/escalado de `datos/modelo_componentes.json`, con sus fracciones, exponentes y estaciones. El usuario debe revisar la referencia, qué incluye la OEW, crew de referencia, geometría auxiliar, nacelas, factores de interferencia, excrescencias, hipótesis de onda y datos de hipersustentación. El programa escala y suma; no obtiene esas entradas de un plano ni ejecuta FLOPS/OpenVSP/CFD.

Opcionalmente se sustituyen partidas estructurales por las seis ecuaciones Raymer 6 mediante `E.componentes.<id>.modo="historico"`, `.edicion="edicion_6"` y `.entradas={...}`. Los campos que siguen son los de la función de componente en SI; el adaptador usa además la geometría/masa del cierre y permite declarar auxiliares. Aportar un campo explícito dentro de `.entradas` lo impone, por lo que conviene no congelar una masa o superficie que deba evolucionar con el dimensionado.

| id | Campos de entrada de la ecuación, además de su selección histórica |
|---|---|
| `ala` | `masa_diseno_kg`, `nz_ultimo`, `superficie_m2`, `ar`, `espesor_relativo_raiz`, `taper`, `flecha_cuarto_deg`, `area_control_m2` |
| `fuselaje` | `masa_diseno_kg`, `nz_ultimo`, `longitud_estructural_m`, `superficie_mojada_m2`, `profundidad_estructural_m`, `envergadura_m`, `taper_ala`, `flecha_ala_cuarto_deg`, `kdoor`, `klg` |
| `cola_horizontal` | `masa_diseno_kg`, `nz_ultimo`, `ancho_fuselaje_m`, `envergadura_m`, `superficie_m2`, `brazo_m`, `radio_giro_cabeceo_m`, `flecha_cuarto_deg`, `ar`, `area_elevador_m2`, `kuht` |
| `cola_vertical` | `masa_diseno_kg`, `nz_ultimo`, `altura_ht_sobre_hv`, `superficie_m2`, `brazo_m`, `radio_giro_guinada_m`, `flecha_cuarto_deg`, `ar`, `espesor_relativo_raiz` |
| `tren_principal` | `masa_aterrizaje_kg`, `nl_ultimo`, `longitud_extendida_m`, `numero_ruedas`, `numero_amortiguadores`, `velocidad_stall_m_s`, `kmp` |
| `tren_morro` | `masa_aterrizaje_kg`, `nl_ultimo`, `longitud_extendida_m`, `numero_ruedas`, `knp` |

Los factores últimos `nz_ultimo`/`nl_ultimo` ya son últimos: no se multiplica silenciosamente por 1,5. Los K adimensionales deben declararse con su justificación; no asumirlos automáticamente iguales a 1. Las masas de diseño/aterrizaje y radios de giro son decisiones/datos que hay que justificar. La conversión a libras, pies, pulgadas de longitud de tren y knots se hace internamente: la entrada sigue siendo SI.

Activar ambos trenes a la vez para sustituir el grupo de tren combinado. Las partidas no seleccionadas siguen en el modelo de ancla: no es una OEW enteramente calculada con Raymer. Motores, equipos, asientos y cabina no salen de estas seis ecuaciones. La asignación del vacío con `reparto_vacio.csv` tampoco equivale a ese cálculo estructural.

## 7. MD2 y contactos

En **Solver y análisis** elegir initial sizing y MD2 `documento`, `polar` o `ambos`. Las entradas están en `C.zara.md2`: `duracion_h`, `intervalo_contactos_h`, `tiempo_ascenso_s`, `duracion_contacto_s`, `altitud_orbita_m`, `bank_deg`, `cas_min_kt`, `cas_max_kt`, `tsfc_espera_h_inv` y, si procede, `fraccion_start`, `fraccion_ascenso`, `delta_cd0_contacto`, `caudal_cisterna_kg_s`, `eficiencia_transferencia`.

Duración e intervalo son h; ascenso/contacto son s; CAS es **kt**, no m/s ni Mach; altitud m, banco grados, TSFC h⁻¹ y caudal kg/s. La duración de contacto debe ser menor que el intervalo. Si se declara caudal, debe ser positivo y el contacto tener duración positiva. El usuario aporta programa de permanencia, órbita y capacidad real de transferencia. El avión, masa seca, ala, polar y capacidad proceden del initial sizing anterior.

`documento` usa la idealización Breguet de L/D máximo; `polar` calcula consumo con polar, CAS y banco. Los contactos sin caudal son transferencias requeridas idealizadas: un balance cerrado no demuestra la capacidad del cisterna. `ejecucion.omitir_contacto=null` conserva todos; un entero desde 1 omite ese contacto existente. Revisar balance, reservas, agotamiento, capacidad de depósitos y `capacidad_transferencia_verificada`, no sólo `cumple_balance_y_combustible`.

Ejemplos distribuidos: `datos/casos_zara/initial_calibrado.json` contiene `zara.md2`; `datos/ejemplos/md2_contacto_finito.json` y `md2_hipotesis_caudal.json` permiten revisar las variantes. Son parches/hipótesis, no demostración de AAR real. MD2 no redimensiona el avión para cada órbita o contacto perdido; la trayectoria AAR multitramos del integrado se define de otra forma, en la tabla de misión.

## 8. Sensibilidad, adicionales y OEI

| Opción | Activación y datos exactos | Qué mantiene/varía |
|---|---|---|
| Sensibilidad | `ejecucion.sensibilidad=true`; `C.sensibilidad.alcances_nmi`, `.interiores_kg`, `.factores_tsfc` | Barre una variable cada vez y vuelve a resolver casos. En dimensionar hay nuevo cierre de diseño; en verificar_aeronave conserva las magnitudes fijadas por ese modo. Los factores TSFC multiplican el efectivo nominal |
| Adicionales | `ejecucion.analisis_adicionales=true`; `C.analisis_adicionales.pasos_integracion_s`, `.factores_duracion_ascenso`, `.factores_tsfc`, `.factores_cd0`, `.fracciones_payload`, `.rango_payload_range_nmi`, `.iteraciones_payload_range` | Avión, ala y motor fijos: refinamiento temporal, perturbaciones, payload-range y fallo individual de contactos |
| OEI en ruta | `C.oei_ruta.activo=true`; `.beta`, `.altitudes_m`, `.mach_min`, `.mach_max`, `.simular_descenso`, `.altitud_fallo_m`, `.paso_s`, `.duracion_max_s`, `.exigir_mantener_crucero` | Masa de estudio = β×MTOW; busca capacidad con un motor inoperativo a máximo continuo dentro del mapa y, opcionalmente, descenso |

Las listas de sensibilidad contienen nmi, kg y factores adimensionales respectivamente. El barrido de interior desactiva el inventario CSV para que la masa resumida pueda variar; comprobar que su definición sigue siendo comparable a la del caso nominal. El código de sensibilidad elimina algunos campos derivados de alcance pero pueden persistir alias nominales: revisar en cada salida que el alcance efectivo cambió antes de interpretar la pendiente.

Adicionales: pasos y duración son s; fracciones de payload y factores son adimensionales; rango de búsqueda nmi; iteraciones entero. No son incertidumbres probabilísticas. Payload-range se limita por combustible/reservas en el perfil fijo, y puede conservar contactos prescritos; si llega al extremo superior de búsqueda no ha encontrado el límite físico. El fallo AAR sigue la misión matemáticamente y no diseña un desvío seguro.

OEI: requiere deck/motor, polar y geometría compatibles; β es adimensional, altitudes m y Mach adimensional. `exigir_mantener_crucero=false` permite informar descenso/capacidad sin imponer el requisito adicional de mantener crucero. El techo calculado queda limitado al dominio del mapa. No se incluyen terreno, obstáculos ni despacho, y un rating de banco no sustituye empuje instalado.

## 9. Excel, referencias reales y herramientas

En **Comparaciones**, seleccionar una o varias ejecuciones completadas del avión. `comparacion.excel` admite el libro incluido `datos/referencia/A-C_Preliminary_Sizing.xlsx` o `asset:mi_libro.xlsx`. Incorporar un XLSX sin macros ni enlaces externos y asignarlo. Elegir un libro no ejecuta automáticamente la comparación durante «Calcular el caso»: se hace explícitamente con **Comparar selección**. El evaluador lee fórmulas; no controla Microsoft Excel. Revisar el informe de fórmulas, entradas y magnitudes equivalentes: no se presupone que cualquier libro arbitrario tenga las mismas celdas o hipótesis.

Para referencia publicada elegir `comparacion.referencia_real` del catálogo o incorporar `referencias_reales[]`. Una referencia propia requiere `nombre`, `datos` con magnitudes canónicas, `unidades` por magnitud y preferiblemente `roles`, fuente y condiciones. Ejemplos de claves: `mtow_kg`, `oew_kg`, `S_m2`, `b_m`, `empuje_motor_n`, `combustible_util_kg`; unidades exactas kg, m², m, N. En CSV propio: `magnitud;valor;unidad`. Usar `null` para ausencias y no cero. Comparar MTOW con un límite publicado y comparar OEW con una referencia son operaciones distintas. Las entradas impuestas se señalan y no deben contarse como aciertos predictivos.

La herramienta «Contrastar cuatro aeronaves reales» utiliza los cuatro casos distribuidos en `datos/casos/revision51`, no el proyecto abierto. «Resolver batería Zara» usa sus propios siete casos. Auditoría histórica revisa implementación/trazabilidad, galería regenera figuras desde datos locales y pruebas verifica el programa. Ninguna de estas acciones rellena datos que falten del VVIP. CFD, FLOPS y FAST no se ejecutan desde esta copia; la certificación permanece fuera de alcance.

## 10. Los 18 bloques académicos: dónde introducir cada dato

En **Solver y análisis → Análisis académicos y datos de entrada**, desplegar el bloque, pulsar **Definir entradas**, reemplazar la demostración con datos justificados y pulsar **Calcular bloques definidos**. En el editor individual pegar sólo el objeto o lista del bloque. En **Editar conjunto JSON** pegar un objeto cuyas claves sean los identificadores siguientes; no envolverlo en `academicos`. En el JSON completo del proyecto sí debe quedar bajo `configuracion.academicos`.

Una clave ausente queda `pendiente_datos`; quitarla con **Retirar datos** deja de calcularla. `false` no desactiva un bloque y puede producir `entrada_invalida`. «ENTRADAS DEFINIDAS» significa que existe la clave, no que el dato sea correcto. Revisar `analisis_academicos.json`: `calculado`, `pendiente_datos` y `entrada_invalida` son estados diferentes.

Se pueden usar valores numéricos explícitos para evaluar un bloque independientemente. `"@m0_kg"`, `"@S_m2"`, `"@b_m"` se resuelven desde un cálculo previo compatible del mismo proyecto. El menú permite que cambie sólo la lista académica; cambiar otras entradas, opciones o tabla hace que el resultado anterior ya no sirva de referencia. Los bloques no se encadenan automáticamente entre sí: una derivada obtenida en VTP no se vuelca sola a trim lateral.

Las tablas siguientes transcriben nombres y unidades del catálogo instalado. «Obligatorio» se refiere a la firma del bloque, no a que el dato pueda suponerse sin justificación.

### 10.1. Geometría de ala por paneles

**Ruta:** `configuracion.academicos.ala_multitramo`. **Formato:** lista.

**Antes:** Un plano/CAD con las estaciones de la semiala y bordes de ataque, con un mismo origen longitudinal.

**El programa calcula:** Área bruta, envergadura, AR, MAC y posición de MAC por integración de paneles. No cambia automáticamente la geometría del solver.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `paneles` | lista de paneles de semiala; y0,y1,c0,c1,x_le0,x_le1 en m | Sí |

**Límites:** Paneles consecutivos, y>=0, cuerdas positivas. Ala simétrica. Área bruta calculada; no reemplaza Sref del fabricante.

**Ejemplo existente:** [datos/menu/academicos/ala_multitramo.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/ala_multitramo.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.2. Pendiente de sustentación DATCOM

**Ruta:** `configuracion.academicos.pendiente_ala`. **Formato:** objeto.

**Antes:** AR y flecha a media cuerda de la geometría elegida; Mach de la condición; eficiencia del perfil y fracción de ala expuesta. No usar flecha a cuarto de cuerda como si fuera la de media cuerda.

**El programa calcula:** Pendiente CLα por radián de la aproximación DATCOM. Es una estimación lineal, no una polar completa.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `ar` | 1 | Sí |
| `mach` | 1 | Sí |
| `flecha_50_deg` | deg | Sí |
| `eta_perfil` | 1 | No; revisar el valor por defecto/resultado parcial |
| `s_expuesta_s` | 1 | No; revisar el valor por defecto/resultado parcial |
| `factor_fuselaje` | 1 | No; revisar el valor por defecto/resultado parcial |

**Límites:** Subsónico M<1; eta_perfil (0,1.2], área expuesta (0,1]. Comprobar divergencia de resistencia aparte.

**Ejemplo existente:** [datos/menu/academicos/pendiente_ala.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/pendiente_ala.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.3. Coordenadas de perfil NACA 4

**Ruta:** `configuracion.academicos.perfil_naca4`. **Formato:** objeto.

**Antes:** Decidir un perfil NACA de cuatro cifras y conservar su código como texto, por ejemplo "2412". La elección del perfil real del VVIP sigue siendo trabajo de diseño.

**El programa calcula:** Coordenadas normalizadas de intradós/extradós. No obtiene CLmax ni resistencia viscosa.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `codigo` | cuatro dígitos NACA | Sí |
| `puntos` | entero >=20 | No; revisar el valor por defecto/resultado parcial |

**Límites:** Espesor 0<t/c<0.4. Generación geométrica sin polar viscosa, pérdida ni CFD. No representa el perfil real del 747.

**Ejemplo existente:** [datos/menu/academicos/perfil_naca4.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/perfil_naca4.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.4. Línea sustentadora de Prandtl

**Ruta:** `configuracion.academicos.lifting_line`. **Formato:** objeto.

**Antes:** S, envergadura, estrechamiento y ángulos coherentes; α0 del perfil y torsión elegida. La geometría y condición deben corresponder a la misma ala.

**El programa calcula:** Distribución de sustentación, CL y resistencia inducida mediante línea sustentadora. No usarla para justificar crucero transónico.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `s` | m² | Sí |
| `b` | m | Sí |
| `taper` | 1 | Sí |
| `alpha_deg` | deg | Sí |
| `alpha0_deg` | deg | No; revisar el valor por defecto/resultado parcial |
| `torsion_punta_deg` | deg | No; revisar el valor por defecto/resultado parcial |
| `mach` | 1 | No; revisar el valor por defecto/resultado parcial |
| `n` | entero 6–100 | No; revisar el valor por defecto/resultado parcial |
| `eliptica` | booleano | No; revisar el valor por defecto/resultado parcial |

**Límites:** M<=0.7. Teoría potencial lineal, sin viscosidad ni onda; no polar transónica del 747.

**Ejemplo existente:** [datos/menu/academicos/lifting_line.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/lifting_line.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.5. Cargas elípticas del ala

**Ruta:** `configuracion.academicos.cargas_ala`. **Formato:** objeto.

**Antes:** Masa del caso de carga, envergadura y factor de carga de la condición. Después hace falta el reparto de masas de ala, motores y combustible para pasar de carga aerodinámica a carga estructural neta.

**El programa calcula:** Distribución elíptica de sustentación, cortante y momento bruto de semiala. No dimensiona el larguero.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `masa_kg` | kg | Sí |
| `b_m` | m | Sí |
| `factor_carga` | 1 | No; revisar el valor por defecto/resultado parcial |
| `puntos` | entero >=10 | No; revisar el valor por defecto/resultado parcial |

**Límites:** Carga aerodinámica bruta ideal. Falta restar masa distribuida del ala, motores y combustible para obtener carga estructural neta.

**Ejemplo existente:** [datos/menu/academicos/cargas_ala.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/cargas_ala.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.6. Alerón DATCOM y velocidad de alabeo

**Ruta:** `configuracion.academicos.aleron`. **Formato:** objeto.

**Antes:** Geometría del alerón; derivadas del perfil; Kf y flecha de bisagra de una fuente declarada. Para velocidad dimensional de alabeo hacen falta además Clp, TAS y b.

**El programa calcula:** Derivada del alerón y, si se aportan Clp/TAS/b, velocidad de alabeo. Sin esos campos una ejecución puede devolver sólo la parte calculable.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `cf_c` | 1 | Sí |
| `s_afectada_s` | suma superficies de ambas semialas / S | Sí |
| `cl_alpha` | rad⁻¹ | Sí |
| `cl_delta_perfil` | rad⁻¹ | Sí |
| `kf` | 1 | Sí |
| `flecha_bisagra_deg` | deg | Sí |
| `y_medio_sobre_b` | 1 | Sí |
| `s_alerones_s` | 1 | No; revisar el valor por defecto/resultado parcial |
| `cl_p` | rad⁻¹ adimensional | No; revisar el valor por defecto/resultado parcial |
| `delta_deg` | deg | No; revisar el valor por defecto/resultado parcial |
| `velocidad_m_s` | m/s | No; revisar el valor por defecto/resultado parcial |
| `b_m` | m | No; revisar el valor por defecto/resultado parcial |
| `huelgo` | booleano | No; revisar el valor por defecto/resultado parcial |

**Límites:** cf/c y áreas (0,1]; 0<y/b<0.5; Cl_p<0. Derivadas docentes; exige geometría real antes de dimensionar el mando.

**Ejemplo existente:** [datos/menu/academicos/aleron.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/aleron.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.7. Modelo aeroelástico del alerón

**Ruta:** `configuracion.academicos.aeroelasticidad`. **Formato:** objeto.

**Antes:** Presión dinámica y geometría, rigidez torsional procedente de estructura y derivadas/razones de brazos con la convención del modelo. Kt se introduce en N·m/rad.

**El programa calcula:** Respuesta estática y presiones de inversión/divergencia cuando existen. No calcula flutter.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `q` | Pa | Sí |
| `s` | m² | Sí |
| `b` | m | Sí |
| `kt_nm_rad` | N·m/rad | Sí |
| `cl_p` | rad⁻¹ | Sí |
| `cl_da` | rad⁻¹ | Sí |
| `cl_theta` | rad⁻¹ | Sí |
| `ratio_xp_yp` | 1 | Sí |
| `ratio_xa_ya` | 1 | Sí |
| `ratio_xt_yt` | 1 | Sí |
| `delta_deg` | deg | Sí |

**Límites:** Modelo lineal de dos incógnitas; Cl_p<0 y Cl_theta<0. Rechaza singularidad; rigidez en N·m/rad, nunca kN·m/grado. No calcula flutter.

**Ejemplo existente:** [datos/menu/academicos/aeroelasticidad.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/aeroelasticidad.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.8. Diagrama scissors longitudinal

**Ruta:** `configuracion.academicos.scissors`. **Formato:** objeto.

**Antes:** Envolvente de CG referida a la MAC, CL/Cm de la condición, pendientes de ala y cola, downwash, brazo de cola y autoridad CLh. Los tres campos ch_alpha/ch_delta/cl_delta_e deben aportarse coherentemente si se desea la rama de mando libre.

**El programa calcula:** Curvas de estabilidad y control para Sh/S y, con derivadas de bisagra, la variante de mando libre. No genera por sí mismo CG ni derivadas.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `x_cg` | lista xCG/MAC | Sí |
| `cl` | 1 | Sí |
| `cm0` | 1 | Sí |
| `xa` | xAC/MAC | Sí |
| `aw` | rad⁻¹ | Sí |
| `ah` | rad⁻¹ | Sí |
| `eta_h` | 1 | Sí |
| `downwash` | dε/dα | Sí |
| `lh_mac` | lh/MAC | Sí |
| `clh_min` | 1 | Sí |
| `clh_max` | 1 | Sí |
| `margen_estatico` | fracción MAC | No; revisar el valor por defecto/resultado parcial |
| `ch_alpha` | rad⁻¹ | No; revisar el valor por defecto/resultado parcial |
| `ch_delta` | rad⁻¹ | No; revisar el valor por defecto/resultado parcial |
| `cl_delta_e` | rad⁻¹ | No; revisar el valor por defecto/resultado parcial |

**Límites:** Downwash [0,1), pendientes y brazo positivos, CLh_min<0<CLh_max. Requiere derivadas y CG del avión; no fuerzas reales de palanca.

**Ejemplo existente:** [datos/menu/academicos/scissors.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/scissors.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.9. Contribución de la cola vertical

**Ruta:** `configuracion.academicos.vtp`. **Formato:** objeto.

**Antes:** Geometría y brazo/altura de cola vertical respecto al CG, pendiente av, eficacia y sidewash. Para obtener derivadas de avión completo hacen falta contribuciones adicionales de ala/fuselaje.

**El programa calcula:** Contribución de VTP a derivadas laterales/direccionales. Sus resultados no sustituyen automáticamente las nueve derivadas de los bloques de trimado.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `sv_s` | Sv/S | Sí |
| `lv_b` | lv/b | Sí |
| `zv_b` | zv/b, positivo encima CG | Sí |
| `a_v` | rad⁻¹ | Sí |
| `eta_v` | 1 | Sí |
| `sidewash` | dσ/dβ | Sí |
| `tau_r` | 1 | Sí |

**Límites:** Contribución aislada de VTP; no incluye ala/fuselaje. Ejes X delante, Y derecha, Z abajo; delta_r positivo produce fuerza +Y.

**Ejemplo existente:** [datos/menu/academicos/vtp.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/vtp.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.10. Equilibrio lateral con banco prescrito

**Ruta:** `configuracion.academicos.trim_lateral`. **Formato:** objeto.

**Antes:** Nueve derivadas del avión completo, masa, q, S y b del mismo estado. Aportar momento de motor en N·m para estudiar asimetría; no basta con poner número de motores.

**El programa calcula:** β, alerón y timón de equilibrio de tres ecuaciones lineales. No comprueba límites de mando ni VMC certificada por sí solo.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `derivadas` | nueve derivadas cy/cl/cn respecto beta, delta_a, delta_r, rad⁻¹ | Sí |
| `masa_kg` | kg | Sí |
| `q` | Pa | Sí |
| `s` | m² | Sí |
| `b` | m | Sí |
| `momento_motor_nm` | N·m | No; revisar el valor por defecto/resultado parcial |
| `phi_deg` | deg | No; revisar el valor por defecto/resultado parcial |
| `cy_externo` | 1 | No; revisar el valor por defecto/resultado parcial |
| `cl_externo` | 1 | No; revisar el valor por defecto/resultado parcial |

**Límites:** Tres ecuaciones lineales; rechaza matrices mal condicionadas. Exige derivadas de avión, no prueba VMC certificada.

**Ejemplo existente:** [datos/menu/academicos/trim_lateral.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/trim_lateral.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.11. Equilibrio con viento cruzado

**Ruta:** `configuracion.academicos.viento_cruzado`. **Formato:** objeto.

**Antes:** Las nueve derivadas de avión, estado de vuelo y viento con signo desde la derecha; límites de banco/alerón/timón justificados por el diseño.

**El programa calcula:** Trimado estacionario con eje alineado con pista y comprobación de límites declarados. No demuestra la toma ni el viento cruzado certificado.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `derivadas` | nueve derivadas cy/cl/cn, rad⁻¹ | Sí |
| `masa_kg` | kg | Sí |
| `q` | Pa | Sí |
| `s` | m² | Sí |
| `b` | m | Sí |
| `tas_m_s` | m/s | Sí |
| `viento_desde_derecha_m_s` | m/s | Sí |
| `momento_motor_nm` | N·m | No; revisar el valor por defecto/resultado parcial |
| `limite_banco_deg` | deg | No; revisar el valor por defecto/resultado parcial |
| `limite_aleron_deg` | deg | No; revisar el valor por defecto/resultado parcial |
| `limite_timon_deg` | deg | No; revisar el valor por defecto/resultado parcial |

**Límites:** Eje alineado con pista y estado estacionario; |viento|<TAS. No simula transición de crab, toma ni viento cruzado demostrado.

**Ejemplo existente:** [datos/menu/academicos/viento_cruzado.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/viento_cruzado.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.12. Geometría LOPA de cabina

**Ruta:** `configuracion.academicos.cabina`. **Formato:** objeto.

**Antes:** Programa de ocupantes y distribución: plazas por fila, asiento, paso, pasillos y longitud de servicios. La plantilla usa cabina regular, no el layout de suites y zonas VVIP.

**El programa calcula:** Filas y dimensiones mínimas aproximadas de cabina. Para VVIP se necesita además LOPA por zonas, puertas, salidas y accesibilidad.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `npax` | entero plazas | Sí |
| `asientos_fila` | entero plazas/fila | Sí |
| `ancho_asiento_m` | m | Sí |
| `paso_m` | m | Sí |
| `pasillos` | entero | Sí |
| `ancho_pasillo_m` | m | Sí |
| `longitud_servicios_m` | m | Sí |
| `holgura_lateral_m` | m | No; revisar el valor por defecto/resultado parcial |
| `cubiertas` | entero | No; revisar el valor por defecto/resultado parcial |

**Límites:** Cubiertas idénticas simplificadas. Faltan áreas VVIP/descanso, accesibilidad, puertas, capacidad de salida y evacuación.

**Ejemplo existente:** [datos/menu/academicos/cabina.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/cabina.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.13. Reacciones y estabilidad del tren

**Ruta:** `configuracion.academicos.tren`. **Formato:** objeto.

**Antes:** Posiciones de CG y tren en un mismo sistema de coordenadas, CG sobre suelo y vía; x_cola/h_cola si se quiere el ángulo de contacto de cola.

**El programa calcula:** Reacciones estáticas y geometría de vuelco/contacto de cola. No calcula frenos, amortiguadores ni dinámica de aterrizaje.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `masa_kg` | kg | Sí |
| `x_cg` | m | Sí |
| `z_cg` | m sobre suelo | Sí |
| `x_nose` | m | Sí |
| `x_main` | m | Sí |
| `via_m` | m | Sí |
| `x_cola` | m | No; revisar el valor por defecto/resultado parcial |
| `h_cola` | m | No; revisar el valor por defecto/resultado parcial |

**Límites:** CG entre tren delantero y principal; altura/vía positivas. Polígono triangular; no dimensiona frenos ni amortiguadores.

**Ejemplo existente:** [datos/menu/academicos/tren.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/tren.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.14. Viga FEM 1D empotrada libre

**Ruta:** `configuracion.academicos.estructura_1d`. **Formato:** objeto.

**Antes:** Longitud y EI justificados por sección/material; carga distribuida y/o puntual neta de la condición. Masa lineal si se desean frecuencias.

**El programa calcula:** Desplazamientos y esfuerzos de viga empotrada Euler–Bernoulli, y frecuencias si hay masa lineal. No es FEM de célula completa.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `longitud_m` | m | Sí |
| `ei_n_m2` | N·m² | Sí |
| `carga_n_m` | N/m | No; revisar el valor por defecto/resultado parcial |
| `carga_punta_n` | N | No; revisar el valor por defecto/resultado parcial |
| `elementos` | entero 2–200 | No; revisar el valor por defecto/resultado parcial |
| `masa_lineal_kg_m` | kg/m | No; revisar el valor por defecto/resultado parcial |

**Límites:** Euler–Bernoulli lineal, EI constante. Frecuencias sólo con masa lineal. No FEM de célula completa ni pandeo, fatiga o compuestos.

**Ejemplo existente:** [datos/menu/academicos/estructura_1d.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/estructura_1d.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.15. Modos de una matriz de estado

**Ruta:** `configuracion.academicos.dinamica`. **Formato:** lista.

**Antes:** Matriz A numérica cuadrada ya linealizada en un punto de vuelo; documentar estados, unidades y orden. El usuario/modelo externo aporta derivadas de estabilidad e inercias necesarias para construirla.

**El programa calcula:** Autovalores y propiedades matemáticas de los modos. No construye A desde el avión ni identifica físicamente modos sin conocer sus estados.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `matrix` | matriz A cuadrada, estados con unidades coherentes; autovalores s⁻¹ | Sí |

**Límites:** Matriz finita prescrita por el usuario. No deduce derivadas/inercia ni etiqueta modos sin conocer estados.

**Ejemplo existente:** [datos/menu/academicos/dinamica.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/dinamica.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.16. Balance eléctrico, calor y agua

**Ruta:** `configuracion.academicos.sistemas`. **Formato:** objeto.

**Antes:** Inventario de cargas eléctricas, simultaneidad y calor; potencia y número de generadores; duración, personas y consumo de agua. Todos son entradas justificadas por el diseño.

**El programa calcula:** Demanda eléctrica, energía/calor y agua; comprueba el balance con las capacidades declaradas. No selecciona equipos de refrigeración ni demuestra EMC.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `cargas` | lista: potencia_kw, simultaneidad [0,1], fraccion_calor [0,1] | Sí |
| `capacidad_generador_kw` | kW | Sí |
| `numero_generadores` | entero >=1 | Sí |
| `horas` | h | Sí |
| `masa_agua_persona_dia_kg` | kg/(persona·día) | No; revisar el valor por defecto/resultado parcial |
| `personas` | personas | No; revisar el valor por defecto/resultado parcial |

**Límites:** Balance estacionario con cargas y simultaneidades declaradas; no dimensiona refrigeración ni demuestra EMC o seguridad de sistemas.

**Ejemplo existente:** [datos/menu/academicos/sistemas.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/sistemas.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.17. Costes por partidas y programa

**Ruta:** `configuracion.academicos.costes`. **Formato:** objeto.

**Antes:** Presupuestos o hipótesis de cada partida, cantidades y número de aviones. Moneda, año base y alcance deben documentarse en la descripción del proyecto: no añadir argumentos no admitidos a la función.

**El programa calcula:** Suma de partidas recurrentes y desarrollo y reparto por avión. No estima precios actuales mediante un modelo económico.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `partidas` | moneda y año base deben declararse; coste_unitario, cantidad, tipo recurrente/desarrollo | Sí |
| `numero_aviones` | entero >=1 | Sí |

**Límites:** Ejemplo numérico sin precios actuales. Declarar moneda/año base en metadatos. No coeficientes DAPCA inventados ni estimación económica validada.

**Ejemplo existente:** [datos/menu/academicos/costes.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/costes.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

### 10.18. Importar polar de ensayo o CFD externo

**Ruta:** `configuracion.academicos.polar_externa`. **Formato:** polar_externa.

**Antes:** CSV CL;CD de ensayo/CFD externo con al menos tres puntos distintos; declarar Sref real, Mach, Reynolds y configuración en metadatos/procedencia. Debe corresponder al mismo avión/configuración.

**El programa calcula:** Ajuste CD=CD0+kCL² y error del ajuste. Importar no ejecuta CFD ni aplica automáticamente el ajuste a los selectores aerodinámicos.

| Campo dentro del bloque | Unidad/formato | Obligatorio |
|---|---|---|
| `archivo` | CSV separado por ; con CL y CD | Sí |
| `Sref_m2` | m² | Sí |

**Límites:** Archivo externo, condiciones de Mach/Re/configuración y Sref declaradas. Al menos tres puntos finitos distintos; ajuste CD0+kCL² físico. Importa y ajusta, no ejecuta CFD.

**Ejemplo existente:** [datos/menu/academicos/polar_externa.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos/polar_externa.json>). Contiene una envoltura `academicos`; en el editor individual usar sólo el valor de este bloque. La descarga de plantilla desde el botón del menú ya entrega ese valor.

## 11. Ejemplo corto que ya existe, sin inventar un VVIP

Para probar el recorrido completo de datos académicos, abrir una copia de `datos/menu/ejemplo_academicos_docentes.json` con **Abrir proyecto JSON**. Es un proyecto completo de demostración con los 18 bloques y números explícitos. Mantener en su descripción que es docente, guardarlo con nombre propio y usar **Calcular bloques definidos**. Su función es conocer los formatos; no usar sus resultados como comprobación del VVIP.

Para una prueba más pequeña, crear un proyecto de aprendizaje y, en **Definir entradas** de «Pendiente de sustentación DATCOM», pegar el objeto ya distribuido en su plantilla:

```json
{
  "ar": 8.0,
  "mach": 0.3,
  "flecha_50_deg": 25.0,
  "eta_perfil": 0.95,
  "s_expuesta_s": 0.8,
  "factor_fuselaje": 1.0
}
```

Estos números son la demostración existente del catálogo. Con ellos se prueba el bloque sin necesitar resultado previo. Para aplicarlo al VVIP, sustituirlos por AR/flecha/área expuesta/perfil de la geometría elegida y por el Mach de la condición que se desea estudiar; conservar la fuente. No se ha calculado un nuevo resultado con este ejemplo en la presente revisión.

Orden de trabajo útil para el VVIP: requisitos y masa/payload → sizing preliminar → geometría/layout coherentes → aerodinámica/motor/perfil integrado → masas y CG → estabilidad/control → cargas estructurales/sistemas. Este orden ayuda a aportar datos; no implica que el programa conecte automáticamente todas las funciones ni que haya cerrado las que siguen pendientes.

## 12. Qué falta aportar para convertir las funciones en un estudio del VVIP

1. Un layout por zonas y un inventario de equipos/interior con masas y posiciones. El total de ocupantes no determina la geometría de una cabina presidencial.
2. Una geometría de ala/colas/fuselaje consistente, perfiles/dispositivos y superficies mojadas. Las plantillas NACA, LLT y paneles docentes no identifican la geometría real.
3. Polar y CLmax por configuración con condiciones y Sref, y mapa instalado del motor con TSFC/ratings que cubra misión, espera y OEI.
4. Distribución de masas, envolvente de CG, derivadas de estabilidad/control, límites de mandos, inercias y rigideces si se pretenden los bloques dinámicos/aeroelásticos/estructurales.
5. Para AAR, programa de contactos, cisterna compatible y tasa/eficiencia/envolvente justificadas; para sistemas, inventario de cargas y consumibles; para costes, partidas, moneda y año.

Si falta uno de estos conjuntos, se puede hacer una exploración con hipótesis expresas o dejar el bloque pendiente. La función disponible, una cifra de plantilla, una convergencia o una comparación con valores fijados no reemplaza el dato faltante.

## Fuentes locales de esta guía

- [menu_app/catalogo.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/menu_app/catalogo.py>)
- [menu_app/proyectos.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/menu_app/proyectos.py>)
- [menu_app/trabajos.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/menu_app/trabajos.py>)
- [menu_app/web/app.js](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/menu_app/web/app.js>)
- [menu_app/comparaciones.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/menu_app/comparaciones.py>)
- [datos/menu/academicos.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/menu/academicos.json>)
- [ecuaciones/academicos_mejorado.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/ecuaciones/academicos_mejorado.py>)
- [ecuaciones/entradas_mejorado.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/ecuaciones/entradas_mejorado.py>)
- [ecuaciones/raymer.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/ecuaciones/raymer.py>)
- [ecuaciones/raymer_componentes.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/ecuaciones/raymer_componentes.py>)
- [ecuaciones/md2_mejorado.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/ecuaciones/md2_mejorado.py>)
- [ecuaciones/oei_ruta.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/ecuaciones/oei_ruta.py>)
- [motor_calculo/integrado5.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/motor_calculo/integrado5.py>)
- [motor_calculo/analisis5.py](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/motor_calculo/analisis5.py>)
- [datos/modelo_componentes.json](<C:/Users/<usuario>/Desktop/Memoria_AAFR_redactar/codigo/Codigo_4_Mejorado_con_menu/datos/modelo_componentes.json>)
