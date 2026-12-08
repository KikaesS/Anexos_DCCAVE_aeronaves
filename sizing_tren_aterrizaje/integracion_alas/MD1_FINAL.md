# Predimensionamiento del tren de la MD‑1 final

## Configuración y fuentes

Se usa el [JSON final entregado](../datos/MD1_configuracion_final_ALAS.json) y la versión actualizada de la memoria DCCAVE, capítulos 7 a 11 y 13. Para las masas de la aeronave con los perfiles elegidos se usa el desglose del capítulo 13. Los capítulos 12 y 14 de la memoria y el apartado de estabilidad del capítulo 13 pertenecen al trabajo anterior y se excluyeron del cálculo. La memoria y sus figuras se consultaron sin editar sus archivos.

- **Geometría.** Fuselaje de 74,22 m, ala de 65 m y 519,7 m² según el criterio de superficie de ALAS documentado en el capítulo 10. Morro a 7,740 m, bogies de ala a 36,310 m y bogies de fuselaje a 39,380 m, medidos desde la punta del morro. Son las estaciones incluidas en el JSON final y coinciden con los capítulos 10 y 11. La vía de ala es de 11 m. La vía de fuselaje, los pasos entre ejes y la separación de ruedas se adoptan como hipótesis de huella de referencia. Se usan dos ruedas de morro y cuatro bogies de cuatro ruedas.
- **Datum vertical.** La distancia estática entre el vientre y el suelo es de 2,98 m según el JSON. El contorno se reconstruye con secciones de fuselaje, planta y diedro del ala, y posición y perfil de las góndolas. La cota del suelo se obtiene del punto más bajo del fuselaje. Las longitudes efectivas de pata se aproximan con esa distancia proyectada a 7° de inclinación. El programa de cálculo usa 10° de cabeceo de rotación del JSON y, para la toma, 10,2° de cabeceo y ±5° de alabeo como hipótesis de holgura.
- **Aerodinámica y velocidades.** El caso base usa las entradas ALAS de Cₗmáx 2,23 en despegue y 2,13 en aterrizaje. Se prueba también Cₗmáx 2,66 sobre la misma superficie de ALAS como sensibilidad. Si se conserva el producto S·Cₗmáx del capítulo 9, definido sobre 500,3 m², el coeficiente equivalente sobre 519,68 m² es 2,56. Con esa equivalencia, la demanda estimada de aterrizaje a MLW es 28,98 MJ por freno. Las estimaciones de velocidad siguen los factores del JSON para el escenario de diseño RP-03/RP-04, a nivel del mar, ISA +15 °C y viento nulo. El aterrizaje pesado es un caso térmico hipotético a 286,7 t. La MLW de diseño es 236,1 t.
- **Tanques.** La [base original de MD1_ih30](md1_ih30/design_database.json) procede de aerodinamica_13.zip y corresponde a la configuración final. Aporta la capacidad útil de 164 454,4 kg, los centroides de los seis tanques, la curva de centrado del combustible y los estados de masa y CG. El balance exportado incluye masas inutilizables por tanque. El reparto de combustible útil por tanque en cada fase sigue por confirmar.
- **Centrado.** Se usan directamente la ZFW de 204 711,92 kg y los CG X/Y/Z de ALAS al despegue de ruta, en la llegada a Haneda y a MTOW. Las rampas y el aterrizaje a MLW se estiman por primeros momentos con la curva nativa. El barrido de llenado delantero y trasero sigue siendo geométrico y permite repartos que podrían quedar fuera de la política operativa. El cálculo de cargas incluye ±0,12 m de CG lateral como hipótesis para los extremos de diseño.
- **Rotación de ruta.** La [envolvente original](md1_ih30/cg_envelope.json) llega hasta la masa de despegue de la ruta de 322 012 kg. En ese punto, el CG es 29,93 % de la CMA, entre el límite delantero de rotación de 23,99 % y el trasero por carga de morro de 33,80 %. El margen delantero del modelo ALAS es de 5,94 puntos porcentuales de CMA. La envolvente exportada requiere complementarse para evaluar la rotación a 337 300 kg.

| Estado | Masa (kg) | Combustible útil por balance (kg) | Origen de la masa |
|---|---:|---:|---|
| Rampa de diseño | 338 500 | 133 788 | MTOW más 1 200 kg de rodaje supuestos |
| Despegue de diseño | 337 300 | 132 588 | MTOW del JSON |
| Aterrizaje de diseño | 236 110 | 31 398 | MLW exacta del JSON, 70 % de la MTOW |
| Rampa de ruta KADW–RJTT | 322 633 | 117 921 | Despegue de ruta más 620,20 kg de rodaje según el despacho ALAS |
| Despegue de ruta KADW–RJTT | 322 012 | 117 300 | Estado directo de ALAS |
| Llegada nominal a Haneda | 218 499 | 13 787 | Estado directo de ALAS |

La OEW de ALAS es 188 927 kg, con 16 653 kg de tren ya incluidos. Los 15 785 kg añadidos incluyen la tripulación según el convenio de ALAS. La estimación empírica independiente con longitudes de pata aproximadas da 11,92 t. El balance usa las cifras sin redondear de la corrida original. La diferencia de 4,73 t requiere cotejar el alcance de ambos modelos y las longitudes reales antes de actualizar la OEW.

Para la redacción, adopta los 519,68 m² de la geometría ALAS en este capítulo y conserva los 500,3 m² del trapecio de referencia del dimensionamiento inicial en su contexto. El balance final de ALAS usa 204,712 t de ZFW frente a las 203,085 t del caso de dimensionamiento inicial. La comparación se hace en ZFW porque ALAS lleva la tripulación en carga de pago y el dimensionamiento inicial la incluye en la OEW.

## Resultados del caso final

| Comprobación | Resultado preliminar |
|---|---|
| Carga de morro en estados directos de ALAS | 6,41 % al despegue de ruta, 7,67 % a la llegada a Haneda y 7,35 % a MTOW con la carga de combustible calculada por ALAS. Las reacciones se recalculan con el modelo del tren. Los tres estados superan el 5 % y quedan por debajo del 8 % orientativo preferente. |
| Carga de morro en límites de llenado | Mínimo de 2,14 % a MLW en el extremo geométrico trasero, frente al criterio del 5 %. A MTOW, el extremo trasero da 4,02 %. A MLW, con depósito de cola vacío y el combustible restante lo más atrasado posible según las capacidades, se obtiene 5,46 %. Es una sensibilidad y hace falta confirmar la política real de transferencia. |
| Holgura más baja de góndola | 0,679 m frente a un mínimo de proyecto de 0,250 m, con el contorno y las actitudes adoptadas. |
| Neumáticos con un 25 % de reserva | 502Q29-1 en morro y 522Q69-1 en principal. Demanda nominal de 229,15 y 280,12 kN por rueda. Tras aplicar la reserva, quedan 24,85 kN de margen nominal en morro y 15,69 kN en principal. Se requiere confirmar compatibilidad de llanta y conjunto de freno. |
| Amortiguadores | Carreras de 320 mm en principal y 359 mm en morro. La carrera de morro usa la proporción adoptada en el método. |
| Pico de energía por freno | 77,54 MJ estimados para despegue rechazado, con 15 frenos activos. A MLW, el caso de aterrizaje da 34,84 MJ con Cₗmáx 2,13 y 27,89 MJ con 2,66. Son demandas de cálculo. |
| Rotación | La comprobación geométrica usa 10°. El modelo simplificado estima una demanda de momento de 2,74 MN·m. ALAS sitúa el despegue de la ruta dentro de su intervalo de CG. Se ha estimado la sensibilidad a MTOW a partir del límite delantero de la ruta. La comprobación directa del momento disponible queda pendiente. |
| Integración y pavimento | Disposición en planta comprobada con la huella adoptada. Quedan por verificar pozos, anclajes, puertas, retracción y ACR/PCR. |

Consulta el [informe principal](../resultados/md1_final/informe.html), el [centrado y carga de morro por estado](../resultados/md1_final/estados_centrado.csv), la [lista de comprobaciones](../resultados/md1_final/verificaciones.csv), las [cargas por pata](../resultados/md1_final/cargas_por_pata.csv), la [planta](../resultados/md1_final/planta.svg), la [trazabilidad de entradas](../resultados/md1_final/trazabilidad_alas.json) y la [sensibilidad con Cₗmáx 2,66](../resultados/md1_final_clmax_266/informe.html).

## Carga de cola a MLW y rotación a MTOW

**Combustible de cola.** A 236 110 kg, con 31 398 kg de combustible útil, se fija la carga del tanque de cola y se asigna el combustible restante simétricamente por orden de estación, de atrás hacia delante. Se calculan las reacciones con CG lateral centrado y con ±0,12 m, y se busca por bisección la carga de cola que deja el mínimo de morro en el 5 %. El modelo llega al 5 % con **978,06 kg útiles en cola** y **CG a 36,3915 m** del morro. Con cola vacía queda un 5,46 % y con 8 609,77 kg en cola baja al 2,14 %. El umbral corresponde a la ZFW y al reparto de carga analizados. Un desplazamiento hipotético de 0,05 m hacia atrás del CG sin combustible reduce el umbral a 675 kg con las demás entradas fijas. Para el estudio se puede evaluar cola vacía como caso de diseño. Hace falta confirmar el combustible útil permitido por el sistema de transferencia y una reserva de margen antes de adoptar un límite operativo.

**Rotación.** Se toma el límite de ruta de 23,99 % de la CMA como punto de referencia. Se equilibra el momento de cabeceo por unidad de peso sobre el pivote efectivo de los cuatro bogies, con inercia y altura de CG de los estados de ALAS y aceleración angular de 5 °/s² adoptada. Se mantienen los términos aerodinámicos y de rodadura por unidad de peso, y se varían el empuje a la velocidad de rotación y un incremento de Cₘ de −0,05, 0 o +0,05 respecto al punto de referencia. Los valores representan una sensibilidad de cálculo. El [código de ALAS](https://github.com/MarcosQuirogaR/ALAS) documenta el balance y la [guía de ensayos FAA AC 25-7D](https://www.faa.gov/regulations_policies/advisory_circulars/index.cfm/go/document.information/documentid/1033309) recoge las comprobaciones de rotación aplicables a transporte.

Con Cₘ constante, el límite delantero estimado a 337,3 t queda entre 23,52 y 24,30 % de la CMA. El CG nominal de ALAS es 27,00 % de la CMA y su margen varía entre 2,69 y 3,48 puntos. Con Cₘ y empuje variados, el límite se extiende de 20,93 a 26,91 % de la CMA y el margen mínimo baja a 0,09 puntos, unos 9 mm. El extremo geométrico delantero de llenado a MTOW, x = 34,572 m, queda por delante incluso del límite menos restrictivo del barrido, x = 35,076 m. Hace falta confirmar los estados de carga admitidos y el límite delantero mediante una evaluación de rotación a MTOW. [Escenarios de sensibilidad](../resultados/md1_final/rotacion_mtow_estimada.csv).

## Entradas pendientes

1. **Política operativa de depósitos.** Hace falta confirmar las combinaciones de carga y combustible permitidas en rampa, despegue y aterrizaje a MLW. Para cerrar el caso más desfavorable del morro interesa confirmar si el sistema puede garantizar una carga de cola por debajo del límite teórico calculado, con margen. La salida original ya resuelve los estados directos enumerados arriba.
2. **Integración geométrica.** CAD o planos de las bisagras, anclajes, cotas verticales de patas y bogies, envolventes de pozo y puertas, y geometría de rueda y freno. Las estaciones del capítulo 11 permiten localizar los pozos y el plano acotado permite verificar su volumen, interferencias y recorrido.
3. **Validación de la rotación y de los componentes.** Son necesarios el momento con flaps de despegue, el mando de elevador y trim disponibles y el empuje instalado a la velocidad de rotación, o bien un resultado directo de ALAS a MTOW con el CG delantero operativo. Para el freno hace falta la ficha del conjunto y su capacidad energética en el escenario evaluado.
4. **Pavimento.** Se requieren el ACR del tren final y los PCR y límites de presión de las pistas, rodajes y plataformas asignadas.

## Incorporación a la memoria

El capítulo 12 actual todavía cita la planta de md1_zip_ajuste y muestra, entre otras cifras, 0,290 m de holgura de góndola y 81,21 MJ por freno. Para la MD‑1 final, sustituye ese bloque coherentemente con la planta de md1_final, las estaciones de la nueva implantación, las tablas de carga y las comprobaciones de este resumen. Mantén en el presupuesto de masas las 16,65 t de tren de ALAS y presenta las 11,92 t de Raymer como estimación independiente. Las holguras y los neumáticos dan márgenes positivos en el modelo. El cierre de la envolvente operativa depende del reparto de combustible y de la rotación directa a MTOW.

## Reproducción

Abre **Ejecutar_dimensionamiento.bat** o ejecuta desde la carpeta del programa:

~~~powershell
python -B -X utf8 integrar_md1_final.py
python -B -X utf8 integrar_md1_final.py --clmax-aterrizaje 2.66 --salida resultados/md1_final_clmax_266
python -B -X utf8 verificar.py
~~~

El JSON del avión y los archivos seleccionados de la corrida original se guardan junto al programa. La corrida de compatibilidad con ALAS 1.4.0 queda como antecedente. La [guía para redactar el capítulo](../Guia_ChatGPT_Work_Memoria_MD1.md) apunta a esta revisión. Los informes **md1**, **md1_alas** y **md1_zip** son antecedentes fechados.

