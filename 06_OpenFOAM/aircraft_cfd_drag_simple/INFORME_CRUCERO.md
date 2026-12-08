# Crucero del Boeing 747-8I simplificado

## Caso calculado

Se usó el archivo `B-747-8i_cfd_simple.stl` sin escalar ni reparar. OpenFOAM Foundation 10 confirmó una superficie cerrada, una única pieza y ausencia de autointersecciones. La auditoría de los 132.664 triángulos obtuvo 76,176 m de longitud, 68,408 m de envergadura, 3.061,20 m² de superficie mojada y 2.801,97 m³ de volumen encerrado. El volumen coincide con la ficha del STL del documento. La tabla geométrica del mismo documento indica 2.831 m³ y 3.081 m².

El flujo entra en la dirección (cos α, 0, sin α), con α = 2° respecto al eje x del CAD, que corresponde a la actitud estática del modelo. Se tomó el ángulo del ejemplo del documento. La condición de la misión es Mach 0,85 a FL350 en ISA, con 218,808 K, 23.842,27 Pa, 0,37960 kg/m³, 252,06 m/s y Reynolds de cuerda de 6,882 × 10⁷. La presión dinámica es 12.058,23 Pa. El CL de vuelo nivelado a 350 t es 0,49659. Las 350 t proceden del caso anterior y se usan como referencia de carga.

El cálculo resuelve y ≥ 0 con `symmetryPlane` en y = 0 y flujo libre a ambos lados de z = 0. Se usaron 286,6 m² para el semimodelo, 573,2 m² para el equivalente completo, cuerda media de 10,31 m y centro de momentos (35,41 m, 0 m, 4,66 m). El momento positivo en +y corresponde a morro arriba. Para la aeronave equivalente se duplican las fuerzas longitudinales y My. Se cancelan la fuerza lateral, el alabeo y la guiñada por simetría.

## Mallado y controles

Se generó el dominio principal x de −400 a 1.200 m, y de 0 a 500 m y z de −500 a 500 m con celdas base de 20 m y una caja de estela entre (−10, 0, −5) y (160, 40, 25) m. El dominio ampliado conserva la separación de 20 m, las posiciones de las líneas del mallado en la zona del avión y el refinamiento grueso. Sus límites son x de −600 a 1.500 m, y de 0 a 700 m y z de −700 a 700 m.

| Malla | Celdas | Máx. no ortog. | Máx. asimetría | Volumen mín. (m³) | Celdas cóncavas | Caras con peso <0,05 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Gruesa | 277.126 | 64,87° | 3,673 | 5,81 × 10⁻⁵ | 20.113 | 15 |
| Media | 604.506 | 64,96° | 3,416 | 5,13 × 10⁻⁵ | 38.186 | 17 |
| Dominio ampliado | 430.889 | 64,53° | 3,125 | 1,38 × 10⁻⁴ | 19.336 | 4 |

Las tres pasan los controles estándar y los límites de no ortogonalidad, asimetría y volumen del documento. El chequeo ampliado falla por concavidad y pesos de interpolación bajos. El volumen retirado por el mallado del avión fue de unos 1.395 m³ en la gruesa y el dominio ampliado, y 1.399 m³ en la media. La mitad del STL encierra unos 1.401 m³.

El registro de `snappyHexMesh` de la malla media marcó una cara ilegal al finalizar. El chequeo estándar posterior aprobó volúmenes y pirámides. ParaView también emitió avisos de triangulación al recortar algunas celdas poliédricas. Los resultados de estas mallas tienen alcance de diagnóstico.

Se solicitaron cinco capas con crecimiento 1,2 y espesor final relativo de 0,4. En la malla gruesa, el 91,85 % de la pared tiene al menos una capa, el 35,36 % tiene cinco y el promedio por área es de 3,17 capas. La celda nominal en las aristas de la malla media es 20 / 2⁸ = 0,0781 m. Eso supera el espesor de 5 mm del borde de salida en la punta indicado en el documento. Dos o tres celdas a través de ese espesor requerirían tamaños de 1,7 a 2,5 mm en la zona.

## Formulaciones de presión

Se usó `rhoSimpleFoam` con gas perfecto, entalpía sensible, viscosidad de Sutherland y k-ω SST con funciones de pared. Los dos intentos con `transonic yes` sobre la malla gruesa se conservaron como diagnóstico. El primero se detuvo en 80 iteraciones tras 80 pasos con limitación de presión y CD = −0,00425 en el último registro. Con relajación adicional de la ecuación de presión se llegó a 130 iteraciones, con 100 pasos limitados en la última ventana y CD = −0,00628. Se descartaron ambos campos para estimar cargas.

Los casos comparables usan la formulación alternativa `transonic no` del mismo solver, conservando densidad variable, gas perfecto y Mach 0,85. Se adoptó tras observar la inestabilidad de los dos primeros intentos. La convección de cantidad de movimiento y entalpía usa upwind de primer orden para este diagnóstico.

## Criterios de evaluación

La convergencia iterativa se comprueba en dos ventanas consecutivas de 100 pasos. Los límites de amplitud y deriva entre medias son 0,005 en CL, 0,00050 en CD y 0,002 en Cm. Se exige que el limitador no actúe y que el desequilibrio de masa sea como máximo 10⁻⁵ del caudal de entrada. También se informa el desequilibrio respecto a ρ∞ U∞ Sref,mitad porque la caja exterior es grande.

Las polares de Sun et al. y OpenAP se evalúan a igual sustentación dimensional, convirtiendo CL al área de 554 m² y devolviendo CD a la base de 573,2 m². Para Sun, 554 m² es un supuesto de normalización. Se muestran la polar limpia y la corrección empírica de onda por separado. El contraste orienta sobre el orden de magnitud, ya que la geometría de este caso tiene góndolas macizas, carece de flujo interno, chorro y carenados de raíles de flap, y tiene resolución limitada de pared y borde de salida. [Sun et al. (2020)](https://doi.org/10.1016/j.trc.2020.01.026) · [OpenAP](https://github.com/junzis/openap/tree/master/openap/data)

## Resultado de la malla gruesa

El caso `crucero_gruesa_compresible_a2` cumplió el criterio iterativo en las ventanas 281–380 y 381–480. El intervalo final de CD fue 0,0000176 y la deriva entre medias fue 0,0000112. Los dos intervalos estuvieron libres de limitación. El desequilibrio final fue −0,00790 kg/s y la integral de |φ| por la simetría fue 0 kg/s.

| Iteración | CL | CD | Cm | L/D | L equivalente (MN) | D equivalente (MN) | My equivalente (MN·m) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 480 | 0,484382 | 0,124109 | −0,110638 | 3,903 | 3,348 | 0,858 | −7,884 |

La sustentación calculada es un 2,46 % menor que la requerida para 350 t. El punto está definido por la incidencia del CAD y queda pendiente el ajuste de sustentación y trimado. El equivalente completo da 810,3 kN de resistencia de presión y 47,6 kN de resistencia viscosa. El 94,5 % de D procede de la presión. La clasificación por proximidad a los componentes del mismo CAD atribuye 371,5 kN de presión al ala y 260,8 kN a las góndolas. La suma regional reprodujo la integral de presión de OpenFOAM con una diferencia inferior a 0,01 N. La atribución cerca de las uniones depende de la clasificación por proximidad.

La mediana de y⁺ ponderada por área es 5.155. Solo el 0,011 % del área de pared está entre 30 y 100 y el 87,7 % supera 1.000. El espesor estimado de la primera capa para y⁺ ≈ 100 es del orden de 1 a 2 mm según región, a partir del esfuerzo de pared de esta corrida. Hace falta una nueva verificación tras ajustar las capas.

El Mach máximo local fue 1,269, con velocidades de hasta 350,1 m/s. Se guardaron mapas de presión y Cp, esfuerzo cortante, y⁺, velocidad, densidad, temperatura, Mach y líneas de corriente. El seguimiento de compresiones busca una caída local de Mach de al menos 1,02 a 0,98 acompañada de un aumento de Cp de al menos 0,05. En las estaciones de 17,5, 25, 28 y 31 m, los perfiles a 0,15 y 0,30 m sobre el extradós no identificaron una transición que cumpliera el criterio en las iteraciones 300 y 480. La malla y el esquema upwind limitan la resolución de las ondas de choque.

### Comparación de resistencia

| Referencia a igual sustentación | CD con 573,2 m² | CFD menos referencia | CFD / referencia |
| --- | ---: | ---: | ---: |
| Sun et al., polar limpia | 0,03799 | 0,08612 | 3,27 |
| Sun et al., con corrección de onda | 0,05414 | 0,06997 | 2,29 |
| OpenAP B748, con corrección de onda | 0,03171 | 0,09240 | 3,91 |

En el anterior `pasante_confirm_400`, CD y CL equivalen a 0,13400 y 0,55738 al llevarlos al área de esta geometría. Aquel caso tenía otra geometría, incidencia de 3° y otro mallado. La comparación muestra la magnitud del cambio combinado. La discrepancia con las polares persiste y el CD calculado queda como dato de diagnóstico.

## Refinamiento

En la iteración común 300, el perfil grueso dio CL = 0,484066, CD = 0,124083 y Cm = −0,110379. El perfil medio dio CL = 0,532018, CD = 0,112521 y Cm = −0,126756. El cambio es de −0,011562 en CD, equivalente a −115,6 cuentas de resistencia y −9,32 %. La sustentación subió 0,04795 en CL. Las cargas equivalentes de la malla media son 3,677 MN de sustentación, 0,778 MN de resistencia y −9,033 MN·m de cabeceo.

La malla media conservó masa y pasó las últimas 200 iteraciones sin limitadores. En la última ventana, el intervalo de CL fue 0,00808 y el de CD fue 0,000711, por encima de los límites respectivos de 0,005 y 0,00050. La diferencia de CD entre mallas es unas 16 veces la amplitud de esa última ventana. El estudio detecta sensibilidad de los coeficientes y queda abierta la independencia de malla.

En la malla media, el 84,34 % del área de pared tiene al menos una capa y el 51,83 % tiene las cinco. La mediana de y⁺ baja a 4.176 y el 0,018 % del área queda entre 30 y 100. A la sustentación de la malla media, OpenAP da CD = 0,03406 y Sun con la corrección de onda CD = 0,05659. La resistencia calculada es 3,30 y 1,99 veces esos valores, respectivamente.

## Sensibilidad al dominio exterior

Se amplió la caja manteniendo las dimensiones de la celda base, la caja de estela y los niveles de refinamiento locales de la malla gruesa. El cálculo se ejecutó en serie hasta la iteración 120 y se continuó con tres procesos MPI hasta la 300. El control verificó la coincidencia de los archivos de malla, ajustes numéricos y campos de arranque de ambas etapas antes de unir las ventanas.

| Caso a la iteración 300 | CL | CD | Cm | ΔCD frente a la gruesa |
| --- | ---: | ---: | ---: | ---: |
| Gruesa | 0,484066 | 0,124083 | −0,110379 | — |
| Media | 0,532018 | 0,112521 | −0,126756 | −0,011562 |
| Dominio ampliado | 0,487508 | 0,124619 | −0,110114 | +0,000536 |

El dominio ampliado da un CD un 0,43 % mayor en la comparación a 300 pasos. Su intervalo de CD en los últimos 100 pasos fue 0,00243 y el mayor desequilibrio de masa fue 3,11 × 10⁻⁵ del caudal de entrada. En ambas ventanas el limitador estuvo inactivo. La integral de |φ| por el plano de simetría fue 0. La diferencia observada entre cajas es menor que la variación iterativa del propio caso ampliado, por lo que la independencia del dominio queda abierta.

En el dominio ampliado, el 89,51 % de la pared recibió alguna capa y el 34,23 % recibió cinco. La mediana de y⁺ fue 5.165, con un 0,017 % del área entre 30 y 100. En la iteración 300, el corte de y = 25 m y a 0,15 m del extradós mostró una compresión candidata cerca de x/c = 0,494. El Mach muestreado cayó de 1,035 a 0,972, junto con una subida de Cp de 0,056. El resto de los cortes y la iteración 120 quedaron sin candidatos con el mismo criterio. La posición requiere comprobarse con una malla y un esquema que resuelvan mejor el gradiente.

## Alcance y reproducibilidad

Los cálculos se ejecutaron en Ubuntu con OpenFOAM Foundation 10, cuatro vCPU y 3,9 GiB de RAM visibles en la máquina virtual. Los registros de entorno, comandos, temporización del mallado, descomposición y solver se conservan por caso. El posproceso se verificó con ParaView 6.1 en Windows y el visor con ParaView 5.6 en Ubuntu. La iteración 480 de la malla gruesa sirve como solución de diagnóstico reproducible. El contraste muestra resistencia excesiva frente a ambas polares, sensibilidad al refinamiento y una primera celda de pared demasiado gruesa para el objetivo de y⁺.

La campaña cubre Mach 0,85 y una incidencia de 2° en configuración limpia. El perfil fino queda preparado para una campaña posterior. Para evaluar resistencia del avión real hacen falta una malla con mayor resolución de pared y borde de salida, una comprobación del esquema de convección y una representación de las góndolas acorde con el objetivo de resistencia instalada. Los archivos `campaign.csv` y `sensitivity.csv` resumen las verificaciones, y cada caso conserva sus datos para revisar las cifras.
