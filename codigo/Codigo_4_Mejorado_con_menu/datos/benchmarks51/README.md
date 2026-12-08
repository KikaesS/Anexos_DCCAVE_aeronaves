# Referencias de contraste del código 5.1

Este catálogo documenta cuatro transportes convencionales y permite revisar qué dato es publicado, qué se leyó de una gráfica y qué sigue siendo una hipótesis. No es una base de prestaciones certificadas ni un mapa de motores.

En esta entrega no se calibran coeficientes Raymer con estos aviones. Las etiquetas entrenamiento/holdout del catálogo describen una partición propuesta para un eventual ajuste futuro; no indican que se haya realizado ese ajuste ni acreditan una prueba ciega.

| Referencia | MTOW, kg | OEW de referencia, kg | Uso previsto |
|---|---:|---:|---|
| 737-800 sin winglets, columna 174 200 lb | 79 015 | 41 412 | Posible entrenamiento futuro |
| 777-300ER, GE90-115BL en las curvas | 351 534 | 167 829,18 | Posible entrenamiento futuro; OEW histórico Boeing 2014 |
| 747-8 Intercontinental, GEnx-2B67 | 447 695 | 220 128 | Reservado para eventual contraste fuera del ajuste |
| 787-8, curvas «Typical Engines» | 227 930 | 117 752,58 | Contraste exploratorio; OEW histórico 2014 |

Los valores en kg y lb transcritos de una misma tabla pueden diferir ligeramente de la conversión exacta. Se conservan ambos. Los OEW del 777 y del 787 proceden de la tabla 2 de [Boeing LCG/LCN, 10 de febrero de 2014](https://www.boeing.com/content/dam/boeing/v2/airports/faq/lcglcn.pdf), PDF página 3. No se atribuyen a una cabina de operador actual. El mínimo de las tablas ACR de los ACAP actuales no se utiliza como OEW.

## Archivos y reproducción

- `benchmarks51.json`: valores, variante, partición, convenciones, fuentes por magnitud y limitaciones por avión.
- `criterios_aceptacion_propuestos51.json`: criterios previos propuestos para este estudio, sin carácter normativo.
- `tsfc_motor_nasa2020.csv` y `.json`: puntos TSFC, ausencias y vecinos de familia diferenciados.
- `paginas/`: páginas originales relevantes renderizadas y algunos recortes para revisar las lecturas. Los PDF completos y sus hashes están en `fuentes_pdf/manifest_benchmarks51.json`.
- `auditoria/`: resumen CSV, trazabilidad CSV, curvas/pistas CSV y auditoría de integridad regenerables.

Desde la carpeta principal del programa:

```text
python -B validacion/benchmark_datos51.py
python -B validacion/benchmark_datos51.py --salida datos/benchmarks51/auditoria
```

El primer comando sólo lee. El segundo actualiza exclusivamente su carpeta de salida. `--descargar-fuentes` permite recuperar PDF ausentes desde sus URL oficiales: exige el hash registrado y no sobrescribe archivos existentes. Una revisión remota distinta se rechaza para revisión humana. El auditor usa la biblioteca estándar, no recalcula misiones y no ajusta coeficientes.

## Qué se contrasta

**Subsistemas con avión fijado.** MTOW, geometría y OEW manual son entradas. Su coincidencia con Boeing no es un éxito predictivo. Son contrastables, por separado, una estimación de OEW sin ancla, el volumen de combustible, las demandas de empuje y las distancias de pista bajo las condiciones apropiadas. Si se resta una masa de crew para obtener el `We` de Raymer, esa masa es una hipótesis: ninguna de estas fuentes proporciona el desglose de crew en kg.

**Dimensionamiento y misión completa.** Sólo son predicciones las magnitudes que el cálculo puede elegir sin fijarlas al objetivo. Para una comparación fuerte de combustible deben coincidir payload, OEW, perfil, reservas, motor y condiciones. Las gráficas Boeing publican «typical mission rules» sin detallar reservas, alternativo o espera. Por ello se conserva un punto aproximado de ZFW/rango y su incertidumbre visual; el resultado de una misión con reservas propias se informa como comparación condicional.

`BRGW − ZFW` es combustible **cargado al soltar frenos**, no consumo de viaje: incluye combustible que quedará como reserva. Tampoco incluye el taxi anterior. El payload derivado depende del OEW de la fila; en 777/787 hereda su limitación histórica.

## Pistas y motores

Las distancias son lecturas visuales a nivel del mar, día estándar, viento cero, pendiente cero y pista seca. Despegue se lee a MTOW; aterrizaje se lee a **MLW**, porque la curva no admite extrapolar a MTOW. Se indican flaps y condiciones de cada página. Los intervalos representan resolución de lectura, no tolerancias Boeing.

| Avión | Despegue, m | Aterrizaje, m | PDF / página impresa |
|---|---:|---:|---|
| 737-800 | 2 350–2 450 | 1 750–1 850 | ACAP C: 96 / 3-36 y 111 / 3-51 |
| 777-300ER | 3 000–3 150 | 1 750–1 850 | ACAP G: 54 / 3-13 y 71 / 3-30 |
| 787-8 | 3 050–3 200 | 1 600–1 700 | ACAP Q: 40 / 3-5 y 64 / 3-29 |
| 747-8I | 3 050–3 150 | 1 930–2 030 | ACAP E: 40 / 3-8 y 44 / 3-12 |

El cuadro interior de la página 3-8 del 747 dice «747-8», mientras su encabezado dice «747-8F»; se conserva esta inconsistencia editorial. En el 787, «Typical Engines» no identifica fabricante, variante o rating exactos.

Los ratings EASA son de banco calibrado, con sus condiciones específicas. No son empuje instalado en vuelo. La curva 737 agrupa motores a 26 000 lb SLST, mientras el rating EASA del 7B26 no es numéricamente idéntico; no se deduce un factor de instalación de esa diferencia. Tampoco se exige que el mínimo de empuje calculado coincida exactamente con el motor real: el margen de diseño no está publicado. Deben contrastarse las restricciones y la pista, además del rating.

No se ha verificado una superficie alar primaria en los documentos inspeccionados. Los valores auxiliares 124,6 / 436,8 / 554 / 377 m² son hipótesis de entrada separadas, no objetivos independientes acreditados por estos ACAP.

## Puntos TSFC de NASA

[NASA/TM-20205007448, Michael T. Tong, octubre de 2020](https://ntrs.nasa.gov/api/citations/20205007448/downloads/TM-20205007448.pdf), tabla IX:

| Motor solicitado | TSFC, lb/(lbf·h) | Mach | Altitud | Página PDF / impresa |
|---|---:|---:|---:|---|
| CFM56-7B26 | 0,603 | 0,80 | 35 000 ft | 15 / 11 |
| GE90-115B | 0,550 | 0,80 | 35 000 ft | 16 / 12 |
| GEnx-1B67 | No disponible | — | — | Inspección 15–17 / 11–13 |
| GEnx-2B67 | No disponible | — | — | Inspección 15–17 / 11–13 |

Se guardan aparte los GEnx-1B54/58/64/70: 0,514 a Mach 0,85 y 40 000 ft. Son otros modelos. La fila «Simulated Genx», 0,523 a Mach 0,85 y 35 000 ft, corresponde a un modelo de investigación NASA, no al GEnx-2B67. No hay sustitución automática.

El informe es fuente primaria de su análisis y de la compilación publicada. Para los motores comerciales recopila referencias 2–8, incluidos Jane’s, Meier, fabricantes e ICAO; no identifica el origen individual de cada celda. No constituye una campaña de ensayos NASA de esos motores. No declara throttle, sangrados, instalación o degradación de cada punto. El error estadístico de su predictor no es incertidumbre de nuestra misión.

Para el modelo que expresa consumo como flujo de peso/empuje por hora, el valor numérico `c_peso_h_1` coincide con lb/(lbf·h) usando gravedad estándar. El consumo másico se convierte mediante `TSFC_kg_N_s = TSFC_lb_lbf_h / (9,80665 × 3600)`. Un punto de crucero no define TO, MCT o idle ni un mapa completo.

## Independencia y aceptación

La partición precede a cualquier ajuste nuevo 5.1. El 747 ya fue utilizado en el desarrollo anterior: es un caso excluido de **esa calibración nueva**, no una prueba ciega de todo el desarrollo. Tampoco se ha demostrado su exclusión de las bases históricas originales de Raymer. El 787 ofrece un contraste exploratorio adicional con condiciones de referencia incompletas.

Dos familias de entrenamiento no justifican una regresión libre con numerosos parámetros. Un ajuste, si se realiza, debe declararse, conservar la partición, mostrar el error por familia y distinguir resultados dentro del ajuste de los dejados fuera. Las tolerancias propuestas del JSON son decisiones del estudio conceptual; una falta de equivalencia se informa como `CONDICIONAL` o `NO_EVALUABLE`, aunque una cifra parezca cercana.
