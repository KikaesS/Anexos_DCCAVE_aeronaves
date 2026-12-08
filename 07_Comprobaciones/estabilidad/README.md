# Estabilidad y control de una aeronave convencional

**Avión vigente: MD-1 final, caso ALAS MD1_ih30 (24/11/2026).** Ala de 65 m y 519,683 m², MTOW 337,3 t, RAE 2822 y NACA 0012, estabilizador a -3°.

Abra **INICIAR_MD1_FINAL.bat** para consultar el estudio o recalcularlo. [Memoria actualizada](campana_md1_final/Memoria_MD1_Final.pdf) · [Resultados y matrices](campana_md1_final/resultados/informe.html) · [Instrucciones](campana_md1_final/LEEME.txt).

La carpeta campana_7478i_md1 contiene el estudio HISTÓRICO del avión anterior (68,4 m y unas 417 t). Sus cifras de control, rotación y amortiguador no se trasladan al nuevo avión. Los ejemplos 747_publicado y transporte_conceptual son casos de validación y demostración del motor general, no entradas de la MD-1 final.

Herramienta en español para analizar un avión definido o predimensionar un transporte de cola convencional. Resuelve vuelos rectos y horizontales como puntos de referencia. El modelo de geometría incluye trimado, pérdida mediante límites suministrados de CL/ángulo, margen estático, control, fallo de motor y modos del avión rígido. Permite establecer criterios distintos por condición.

## Inicio en Windows

Abra **INICIAR_ESTABILIDAD.bat**. En este equipo el menú detecta Python 3.10; también admite Python 3.10 o posterior con NumPy. Si el menú indica que falta NumPy, abra **INSTALAR_NUMPY.bat**: la instalación de la dependencia es local a esta carpeta. No es necesaria para visualizar los informes ya calculados. **Memoria_estabilidad.pdf** explica ecuaciones, fuentes, casos y límites de validez.

Desde PowerShell, con un intérprete que tenga NumPy (si py no encuentra Python, use la ruta de su ejecutable Python):

    py -3.10 -B estabilidad.py analizar casos/747_publicado.json
    py -3.10 -B estabilidad.py analizar casos/transporte_conceptual.json
    py -3.10 -B estabilidad.py dimensionar casos/transporte_conceptual.json --estricto
    py -3.10 -B estabilidad.py barrido casos/transporte_conceptual.json --caso "Aproximación · CG delantero" --cg 0.12 0.44 9 --velocidad 76 90 3
    py -3.10 -B verificar.py

Cada ejecución crea una carpeta nueva en resultados. Puede nombrarla con --salida NOMBRE. --sin-tijera omite el diagrama en las corridas rápidas. --estricto devuelve código 2 si hay criterios incumplidos; el código 1 indica un error de entrada o de ejecución. Un informe con resultados adversos es una ejecución válida.

## Elegir el caso de partida

| Archivo | Para qué sirve |
|---|---|
| casos/747_publicado.json | Avión existente: cinco condiciones de los datos publicados del 747 clásico. La aproximación FC2 sirve de contraste cuantitativo. |
| casos/transporte_conceptual.json | Diseño de clase 747 con geometría y derivados de partida supuestos: cuatro condiciones nominales y tres variantes de incertidumbre. |
| casos/centrado_componentes.json | Cálculo de centro de gravedad y tensor de inercia a partir de estaciones e inercias propias. |

En el modo **derivatives** introduzca masa, CG, inercias y derivadas alrededor de un equilibrio conocido, un juego por configuración y punto. El programa comprueba la coherencia entre CL y peso y construye las matrices, pero no infiere deflexiones, ni traslada automáticamente derivados a un CG distinto. En **geometry** el programa obtiene el equilibrio y estima derivados a partir del ala-fuselaje, las colas y los mandos. Puede analizar la geometría actual o buscar una nueva con el mismo archivo.

## Contrato de entrada

Los JSON son UTF-8, admiten números finitos y no llevan comentarios. Use SI. Los campos terminados en _deg y los límites de deflexiones se expresan en grados; las pendientes en el modelo aerodinámico son por radián. MAC es la cuerda media aerodinámica del ala. 0,25 MAC se escribe como 0.25, desde LEMAC hacia atrás.

- **aircraft**: S_m2, b_m, c_m; LEMAC_m si calcula el CG por estaciones. **cases**: cada caso tiene id único, alt_m (ISA, 0 si se omite), y V_m_s (velocidad verdadera) o Mach. La densidad suministrada rho_kg_m3 reemplaza la densidad ISA.
- **load** (dentro de cada caso) o **load_id** (una etiqueta de loads): m_kg, cg_mac, Ix, Iy, Iz, Ixz; las inercias se expresan en kg·m² en ejes de estabilidad del caso, con Ixz = ∫xz dm y elementos del tensor fuera de diagonal −Ixz. Alternativamente indique components con m_kg, x_m, y_m y z_m (estaciones hacia popa, derecha y arriba); admita Ix, Iy, Iz, Ixz como inercias propias de cada componente ya alineadas. Carga y combustible se representan mediante componentes. La distribución debe ser simétrica. Con kg_m2_h y kg_m2_v en geometry, el programa añade masas puntuales equivalentes de cola si usa components; exclúyalas de la lista base para evitar duplicarlas. No se añade masa de cola a un load de masa e inercias prescritas.
- **derivatives**: los sufijos a, b y adot significan α, β y derivada temporal de α. q y adot se normalizan por c/(2V); p y r, por b/(2V). de, da y dr son elevador, alerón y timón; signos del ejemplo del 747: Cm_de < 0, Cl_da > 0, Cn_dr < 0. Mayúscula L en CL significa sustentación; minúscula l en Cl, momento de alabeo. Los derivados de fuerzas de control/tasas y Mach presentes en un JSON se usan; las opciones CL_M, CD_M, Cm_M, CT_u, Cm_u, CD_de, CD_q, CD_adot, CY_p, CY_r y CY_da se toman nulas si faltan. CT_u y Cm_u son incrementos propulsivos normalizados con el q dinámico de referencia, por perturbación Δu/V. CT_u no es la pendiente de un coeficiente con q dinámico instantáneo.
- **geometry**: Sh_m2 y Sv_m2 son áreas de las colas. lh_m va del centro aerodinámico efectivo ala-fuselaje xac_MAC al de la cola horizontal. lv_m va desde xac_v_MAC al centro aerodinámico de la deriva. zv_m es la altura del centro de la deriva sobre el CG; positivo hacia arriba. Incluya relaciones de cuerda de elevador, timón y alerón, fracción de semienvergadura cubierta por alerón (ail_span), su origen (ail_start) y wing_taper. AR_h, AR_v, taper_h y taper_v definen la planta equivalente; el área del alerón incluye ambas semialas. ih_deg es la incidencia base del HTP y ih_offset_deg el ajuste de cada caso. Si omite una pendiente a_w, a_h o a_v, se estima en subsónico mediante AR, flecha a c/4 de la superficie (sweep_w_deg, sweep_h_deg o sweep_v_deg) y pendiente 2D a0_w, a0_h o a0_v. Por encima de M=0,75 se requieren las pendientes explícitas. Si falta deps_da, se estima con downwash_kappa y e_w. dsigma_db es el gradiente opcional de sidewash en β. Las pendientes y los coeficientes prescritos tienen prioridad.
- **Por condición geométrica**: eta_h y eta_v son razones de presión dinámica. CL0_w y Cm0 se refieren al ala-fuselaje; Cm0_prop es un sesgo en cabeceo opcional. Use lateral_wb con las contribuciones ala-fuselaje (el programa suma la deriva), polar CD0, k_w, k_h y k_de opcional, y límites de CL_w, CL_h, alpha_deg, de_deg, da_deg y dr_deg. T_max_N es empuje longitudinal disponible opcional. trim_n permite añadir puntos de equilibrio por factor de carga a la misma velocidad; la dinámica siempre se construye alrededor de n=1. hinge con Ch_a y Ch_de añade el punto neutro a mando libre cuasiestático. No representa el sistema real de fuerzas.
- **Control lateral**: oei añade pérdida de empuje y arrastre en la góndola, con estación transversal firmada y_engine_m; y>0 corresponde al motor derecho. Se pueden añadir Y_N, L_Nm, N_Nm, y fijar bank_deg o optimizar dentro de bank_range_deg. El equilibrio verifica los límites de β, alerón y timón. sideslip_deg especifica resbalamientos rectos con todos los motores y verifica alabeo máximo bank_abs_max_deg más autoridad de mandos. La velocidad del caso es una entrada; un barrido permite medir sensibilidad cerca del mínimo de control, sin certificar VMC.
- **targets** globales o por condición: sm_min, sm_max, sm_free_min, Cn_b_min, minus_Cl_b_min, max_CL_imbalance, zeta_sp_min/max, wn_sp_min/max, zeta_ph_min, zeta_dr_min, wn_dr_min, zeta_wn_dr_min, roll_tau_max_s, spiral_double_min_s, roll_acc_min_deg_s2, roll_rate_min_deg_s, all_modes_stable. En el JSON escriba nombres completos, por ejemplo zeta_sp_min y zeta_sp_max. Con yaw_gain_s no nulo, los umbrales dinámicos laterales usan la planta aumentada y se exportan las dos. all_modes_stable exige raíces estrictamente estables incluso en espiral; spiral_double_min_s permite una divergencia en espiral lenta y exige estabilidad de los demás modos. Si no se reconoce el modo exigido, el criterio queda incumplido.
- **Dimensionado**: sizing.bounds puede acotar Sh_m2, Sv_m2, lh_m, lv_m, AR_h, AR_v, elev_chord, rud_chord, ail_chord, ail_span, ih_deg y yaw_gain_s. Los demás se conservan. Para modificar pendientes al variar AR, no las fije en los casos subsónicos. sizing.weights pondera el coste geométrico y sizing.budget limita el número de evaluaciones. uncertainty añade copias de casos con campos modificados: scale multiplica valores escalares y set reemplaza campos completos. Compare las restricciones activas, el coste y la geometría de partida. «Sin factible encontrado» depende de los límites y del presupuesto.
- **Respuestas**: responses admite case, axis (longitudinal, lateral o lateral_con_yaw_damper), duration_s, dt_s, initial y pulses. Cada pulso contiene [inicio_s, fin_s, columna_de_mando, grados]. Los índices parten de cero. Orden de estados y mandos en resultados.json. No hay saturación ni dinámica de actuadores del piloto; el actuador incluido, si se activa, solo representa el canal del amortiguador de guiñada.

## Interpretar la salida

Abra informe.html. resumen.csv permite comparar casos rápidamente; criterios.csv conserva todas las reservas y sus sentidos; modos.csv contiene raíces, frecuencias, amortiguamientos y escalas de tiempo. Los SVG muestran polos, respuesta y, si aplica, el diagrama de tijera y la evolución del coste. resultados.json contiene A, B, E, F, H, derivados, inercias y balances. entrada_resuelta.json contiene la geometría y los casos efectivamente aplicados: puede pasarlo a analizar para repetirlos. Los CSV están en UTF-8 con BOM e importación como texto delimitado por comas.

El diagrama de tijera conserva las demás variables y barre el área horizontal entre cotas. Sus curvas son el primer mínimo encontrado por estabilidad y por control; un hueco indica que ese criterio no se alcanzó en la malla dentro de las cotas. En un barrido de CG se mantienen las inercias del caso base salvo efectos del área sobre las masas cuando se explora el diagrama con components. Los escalones de velocidad tampoco recalculan datos del ala-fuselaje prescritos para la configuración.

El programa sirve para anteproyecto y análisis de pequeña perturbación. Para basar decisiones de vuelo o certificación en estos resultados hacen falta una base aerodinámica e inercial trazable para toda la envolvente, modelos pertinentes de propulsión y mandos, y validación según corresponda. Los umbrales del ejemplo son objetivos de proyecto. No se presentan como requisitos reglamentarios. Consulte la memoria y fuentes/ORIGEN_Y_USO.txt para procedencia, hipótesis y límites.


## Transferir resultados de ALAS 1.4.0

    py -3.10 -B estabilidad.py importar-alas "resultados/alas_140_7478i_cpacs" --salida 7478i_insumos_alas

La operación lee el design_database.json de la corrida. Usa, cuando están disponibles, el CPACS exportado cuya ruta figura en el JSON y la tabla redondeada de plots/dynamic_modes.svg. Si el CPACS exportado está en otra carpeta, indique su ubicación con --cpacs. El resultado recupera referencias geométricas, trim estático, estados de carga e inercias, y estima las pendientes en α de la polar CPACS en el punto de diseño. La tabla modal sirve para comparar con ALAS. Su escala de tiempo es 2π/|λ| y puede ser finita para raíces reales.

Para un análisis dinámico nuevo, hace falta un estado de equilibrio por fase con masa, centrado, TAS o Mach e inercias en ejes de estabilidad, junto con el conjunto de derivados de estabilidad y mando del mismo estado. El archivo insumos_alas.json es un inventario de entradas recuperadas y pendientes de cálculo. Consulte los ejemplos derivatives para preparar el caso final.
