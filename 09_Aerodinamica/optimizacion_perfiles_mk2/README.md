Lee primero LEEME_PRIMERO.txt e INSTRUCCIONES.txt para configurar las rutas de tu ordenador. Este paquete no incluye ALAS/MSES ni las campañas históricas de validación.

# Optimizador de perfiles MK2 — Rust + ALAS/MSES

Aplicación independiente en `optimizacion_perfiles_mk2`. Conserva intactos ALAS y la primera versión. Ejecuta el ALAS original con configuraciones y preferencias temporales propias. No necesita Python.

## Inicio

Abrir **Iniciar.bat** o **OptimizadorPerfilesMK2.exe**. La interfaz local usa `http://127.0.0.1:8766/`. Configurar avión, condiciones y objetivos locales de sustentación; revisar la selección e iniciar un piloto. El catálogo completo y las optimizaciones adicionales se activan expresamente.

Los Cl objetivo iniciales son **ejemplos editables**, no una distribución de cargas validada del A320. El objetivo de cada sección debe proceder del caso de diseño. El programa distingue la cuerda central geométrica de la cuerda aerodinámica efectiva que utiliza ALAS en la raíz.

## Mejoras de MK2

- Comparación a **Cl objetivo local**: Cd, Cl/Cd, ángulo, pendiente y resistencia de onda en ese punto. Solo interpola entre muestras solicitadas, adyacentes y convergidas; sin extrapolar ni atravesar huecos. Rechaza ramas ambiguas.
- Valores en el punto de diseño separados de los máximos del barrido.
- Hasta doce escenarios con Mach, altitud, Ncrit, barrido, peso y objetivo propios. Distingue crucero y baja velocidad; esta última no añade flaps automáticamente.
- Ampliación adaptativa del barrido, con intentos y límites guardados. Una falta de convergencia nunca se interpreta como pérdida.
- Restricciones geométricas por sección y límites obligatorios por métrica, antes de puntuar. Las aplicaciones desconocidas siguen siendo provisionales.
- Refinamiento de finalistas con más muestras angulares, otro parámetro de malla MSET y valores declarados de Ncrit. Conserva la clasificación inicial y muestra por separado la variación numérica y su tolerancia.
- Sensibilidad del ganador a los pesos, con cohorte válida y normalización fijas. Muestra empates y cambios de ganador.
- Polares Cl–ángulo y Cd–Cl, calidad, CSV/JSON, cancelación, reanudación e informes por búsqueda.

## Criterios de ranking

Se pueden añadir, ordenar, retirar y ponderar catorce criterios. El orden de la lista organiza las prioridades visibles; el cálculo utiliza los pesos normalizados, no un orden lexicográfico.

| Criterio | Preferencia | Evidencia necesaria |
|---|---|---|
| Eficiencia máxima muestreada | Mayor | Puntos convergidos |
| Cd mínimo muestreado | Menor | Puntos convergidos |
| Cl máximo muestreado | Mayor | No equivale al máximo físico |
| Cd al Cl objetivo | Menor | Objetivo cubierto |
| Cl/Cd al Cl objetivo | Mayor | Objetivo cubierto |
| Valor absoluto de Cm al objetivo | Menor | Cm seccional exportado |
| Pendiente local de sustentación | Mayor | Secante local convergida, en 1/grado |
| Resistencia de onda al objetivo | Menor | Componente disponible |
| Margen hasta un pico numérico de Cl | Mayor | Pico encerrado por puntos convergidos |
| Fracción de puntos válidos | Mayor | Convergencia registrada |
| Cd ponderado de los cruceros | Menor | Todos los cruceros requeridos cubiertos |
| Cl/Cd ponderado de los cruceros | Mayor | Todos los cruceros requeridos cubiertos |
| Máximo numérico de Cl a baja velocidad | Mayor | Pico encerrado en todos los casos requeridos de baja velocidad |
| Constancia entre cruceros | Mayor | Al menos dos cruceros completos |

**La exportación habitual de esta versión de ALAS no contiene Cm seccional.** Ese criterio queda sin dato; no se sustituye por el residuo de trimado del avión. Un criterio activo sin dato impide clasificar al candidato, sin redistribuir su peso.

La constancia es `1 / (1 + CV ponderado de Cd al objetivo)`: cerca de 1 significa poca variación relativa, no que el arrastre sea bajo. A Cl fijo, Cd y Cl/Cd producen la misma ordenación; se advierte de esa redundancia.

Las notas se normalizan separadamente por sección, utilizando solo candidatos válidos. Hay normalización robusta, min–max y límites fijos en JSON. Los extremos efectivos se guardan. La marca de Pareto identifica alternativas no dominadas.

## Búsquedas posteriores

Todas tienen un máximo de evaluaciones y producen propuestas experimentales. Sus métricas 3D no se mezclan con la puntuación 2D del catálogo.

**Raíz–punta:** combina finalistas y compara el arrastre del modelo nativo 3D con sustentación próxima a la referencia y trimado numérico. No verifica automáticamente cargas estructurales.

**Forma:** busca valores de los parámetros morfológicos originales de ALAS y comprueba las coordenadas realmente generadas. Actúan en raíz/quiebro y se mezclan hacia la punta de catálogo; la interfaz pública no permite una deformación continua independiente de la punta. Se minimiza Cd al objetivo en la sección declarada. Las formas nuevas permanecen provisionales.

**Winglet:** analiza geometría no coplanaria real con VLM. Lee el dispositivo del preset, congela la envergadura del ala principal y varía dimensiones, inclinación o toe-out. `cant_deg` se mide desde la vertical. La envergadura total puede cambiar. El modelo es inviscido con correlaciones de resistencia, no CFD viscoso 3D. Se conserva también un resultado peor que la referencia.

El modo seccional `wingtip` sigue siendo un proxy 2D de la punta del ala principal; es distinto de la búsqueda 3D del winglet.

## Resultados y ejemplos

Cada caso se guarda bajo `resultados/Resultados_<avion>_M_<Mach>_<id>/`. Contiene configuración, selección, entradas y salidas originales, polares, clasificación, normalización y recomendaciones. Escenarios e intentos: `conditions/`; refinados: `refinement/`; búsquedas: `optimizations/`. `optimizaciones.json` reúne los informes y las rutas de las propuestas ALAS.

- `examples/MK2_validacion_comparativa.json`: dos perfiles y búsquedas 3D pequeñas.
- `examples/MK2_validacion_adaptativa.json`: objetivo fuera del barrido inicial.
- `examples/MK2_mision_y_baja_velocidad.json`: varios escenarios, restricciones y refinamiento; ilustrativo y más costoso.
- `examples/MK2_forma_y_winglet.json`: búsquedas de forma y geometría 3D.

Se pueden recalcular pesos de criterios, objetivos y restricciones sobre resultados guardados sin MSES. Los cambios físicos exigen otra ejecución; los pesos de escenarios se definen al crear el estudio. Reanudar exige el mismo caso físico y catálogo. Las evaluaciones incompletas se reintentan. Escenarios, refinados y búsquedas multiplican el tiempo. Hay un máximo de 81 puntos por barrido: el paso solicitado puede quedar limitado y las muestras efectivas siempre se conservan.

## Comandos

```powershell
.\OptimizadorPerfilesMK2.exe doctor
.\OptimizadorPerfilesMK2.exe criteria
.\OptimizadorPerfilesMK2.exe preview --config .\examples\MK2_validacion_comparativa.json
.\OptimizadorPerfilesMK2.exe run --config .\examples\MK2_validacion_comparativa.json
.\OptimizadorPerfilesMK2.exe rerank --case ID --weights cd_at_target=70,valid_fraction=30
```

Todos admiten `--project CARPETA`. `gui --port 8766 --no-browser` inicia únicamente el servidor. Para compilar: **Compilar.bat**. Para probar: `cargo test --locked`; la prueba real marcada como ignorada se ejecuta por separado. Para recompilar, instala Rust, MSVC y Windows SDK en tu ordenador. `Cargo.lock` fija las dependencias.

## Alcance y fuentes

El corpus local contiene 1.665 perfiles incluidos en ALAS; no se sincroniza automáticamente todo AirfoilTools. Los filtros no certifican idoneidad estructural u operacional. Un máximo numérico encerrado no certifica la pérdida física. Las comprobaciones de esta entrega están en **VALIDACION_MK2.md**.

- [Manual MSES](https://web.mit.edu/drela/Public/web/mses/mses.pdf).
- [Coordenadas UIUC](https://m-selig.web.engr.illinois.edu/ads/coord_database.html).
- [NASA TP-2969](https://ntrs.nasa.gov/api/citations/19900007394/downloads/19900007394.pdf).
- [NASA: winglets](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/winglets/).

ALAS es de Marcos Quiroga Rodríguez y conserva sus licencias y atribuciones. Se utilizan las instalaciones originales del usuario y no se redistribuyen ALAS/MSES.
