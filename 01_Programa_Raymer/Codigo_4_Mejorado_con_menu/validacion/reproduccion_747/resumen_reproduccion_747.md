# Reproducción del Boeing 747-8I: parcial

El ensayo reproduce algunas relaciones y magnitudes del Boeing 747-8I, pero sus predicciones de combustible, empuje y pista todavía no sustentan una reproducción física suficiente. El resultado es PARCIAL.

## Qué se ha comprobado

MTOW, OEW, dimensiones principales y límites publicados se introducen como datos. No se predicen de forma independiente. El avión permanece fijado: no se agranda el ala o el motor para hacer pasar los casos.

El ancla de componentes devuelve 220,128 t de OEW porque ese valor forma parte de su referencia: es un cierre circular como validación. Con rating EASA y eficiencia de instalación supuesta, el buildup devuelve 219,572 t. La misión utiliza el OEW publicado.

## Tanques y pistas

La masa calculada emplea una densidad supuesta de 800 kg/m³. El dato de volumen y el dato de masa publicados no tienen exactamente esa conversión; por ello sus diferencias relativas son distintas.

Las longitudes de pista del modelo quedan por debajo de los intervalos visuales Boeing. La comparación es parcial: no se reproducen explícitamente flaps 20/30, CG, sistemas o todas las condiciones certificadas. La curva de despegue presenta además una discrepancia editorial 747-8F/747-8. No se calcula un error porcentual exacto de pista.

| Magnitud | Modelo | Referencia | Diferencia |
| --- | --- | --- | --- |
| Capacidad de combustible | 202,614 t | 191,603 t | +5,75% |
| Volumen útil | 253,267 m³ | 238,609 m³ | +6,14% |

| Pista | Modelo | Intervalo visual Boeing | Condición |
| --- | --- | --- | --- |
| Campo compensado | 2.554,78 m | 3.050–3.150 m | MTOW, SL, ISA, seco |
| Aterrizaje | 1.691,62 m | 1.930–2.030 m | MLW, SL, seco |

## Misión: déficit bajo las hipótesis declaradas

Se contrastan tres lecturas aproximadas de payload/range. El margen es el combustible final diagnóstico menos la reserva final exigida; no es un error de consumo contra una misión Boeing idéntica. Las reglas exactas de reserva del gráfico no están publicadas.

El ensayo usa alternativo de 250 nmi, espera de 30 min, contingencia del 3% del consumo principal y 1.000 kg finales. La distancia incluye ascenso, crucero, cambios de nivel y descenso; las reservas quedan fuera de la distancia de transporte.

Boeing publica Mach 0,855 y escalones de 2.000 ft; el mapa heredado termina en Mach 0,85. Se conserva ese límite y se declara la diferencia. Las lecturas gráficas tienen incertidumbre visual orientativa ±2.000 lb de ZFW y ±75 nmi.

Tras agotar combustible, el cálculo continúa únicamente para cuantificar el déficit. Es una continuación matemática diagnóstica; esos estados no representan un vuelo físicamente realizable.

| Transporte | Payload fijado | Fuel inicial | Margen de reserva |
| --- | --- | --- | --- |
| 6.500 nmi | 63,82 t | 163,75 t | -8,56 t |
| 7.000 nmi | 54,75 t | 172,82 t | -9,06 t |
| 7.500 nmi | 45,68 t | 181,89 t | -9,56 t |

## Las hipótesis de motor y descenso dominan el resultado

El ascenso prescrito de 25 min alcanza una relación empuje requerido/disponible de 1,226. La envolvente sintética se escala al rating de despegue, cuyo uso EASA normal está limitado a 5 min. Esa comparación es optimista; el proxy de máximo continuo SL eleva la relación a 1,413. El proxy tampoco es un deck de ascenso o crucero.

No se ha obtenido TSFC absoluto de crucero ni deck GEnx público primario verificable. La eficiencia de instalación 0,97 es una hipótesis. La polar, CLmax y geometría auxiliar —incluida S=554 m² sin fuente primaria verificada— requieren contraste propio.

Idle=0,04×peso de referencia impone 175,6 kN: es una hipótesis fuerte sin validar. Reducirla a 0,01 mejora el margen de combustible en aproximadamente 5,12 t. Esta sensibilidad señala una prioridad de revisión; no autoriza a ajustar el coeficiente sólo para acertar la referencia.

## Verificación numérica y siguiente paso

Se han registrado 30 ejecuciones diagnósticas de misión, incluidas repeticiones, y 9 resultados de campo. Las 7 pruebas del adaptador pasan según el registro guardado. Refinar de 60 a 30 s cambia el consumo en 5,53 kg; esa variación no explica déficits del orden de 9 t. La convergencia demuestra consistencia numérica, no exactitud física.

63/63 archivos de núcleo/datos comprobados intactos. Se añaden ensayos e informes sin modificar el núcleo ni los datos VVIP. No se han calibrado coeficientes para hacer pasar el 747.

Continuar por motor/idle y perfiles de ascenso, polares/hipersustentación y geometría útil de tanques; después repetir los contrastes con reservas y configuración realmente comparables. El ensayo todavía no justifica usar el modelo como predicción física validada del VVIP.

## Fuentes y trazabilidad

[Boeing ACAP Rev E, enero 2026](https://www.boeing.com/content/dam/boeing/v2/airports/acaps/747-8_Rev_E.pdf): PDF 14 / 2-3, masas y fuel; PDF 16 / 2-5, dimensiones; PDF 35 / 3-3, payload/range; PDF 40 / 3-8 y PDF 44 / 3-12, pistas.

[EASA IM.E.102, issue 12](https://www.easa.europa.eu/en/downloads/7641/en): PDF 9, ratings; PDF 17, condiciones y límite temporal. [GE GEnx datasheet](https://www.geaerospace.com/sites/default/files/2022-01/GEnx-Datasheet.pdf): PDF 2, características generales; sin TSFC absoluto de crucero.

El manifest de referencias conserva las discrepancias entre tablas, conversiones y gráfico. Los JSON de ensayo registran hashes de ecuaciones/datos; este informe lee esos resultados y no ejecuta otra simulación.
