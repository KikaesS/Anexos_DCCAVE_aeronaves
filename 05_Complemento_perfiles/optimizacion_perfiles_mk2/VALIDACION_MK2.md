# Validación de MK2 — 28 de octubre de 2026

Programa Rust 0.2.0, ALAS original 1.4.0 y MSES instalado. ALAS y el ejecutable de la primera versión mantienen las mismas huellas SHA-256 anteriores al trabajo. La primera versión puede seguir ejecutándose por separado.

## Pruebas de Rust e interfaz

- **77 pruebas automáticas aprobadas**, cero fallos. Una prueba de integración se excluye de la ejecución ordinaria porque arranca ALAS real; también se ejecutó expresamente y pasó.
- Pruebas de los 14 criterios, direcciones de preferencia, restricciones obligatorias, alias anteriores, datos ausentes, interpolación sin extrapolación ni cruces de fallos, máximos numéricos, agregación de escenarios y sensibilidad de pesos.
- Pruebas de las búsquedas acotadas, preservación del ala principal, sustentación comparable, trimado, aplicación de restricciones a coordenadas generadas y separación entre candidatos aceptados/provisionales.
- Interfaz abierta en navegador: conexión real, tabla dinámica, selección de perfil y polar, objetivo interpolado, cuerda efectiva, incorporación de otro criterio y cambio de pesos a 60/30/10 sin repetir MSES. El orden y los pesos se guardan en `ranking_config.json`.
- API: catálogo, calidad, sensibilidad, CSV con criterios nuevos, JSON, polares por escenario y reportes de optimizaciones. La sensibilidad de una sección con un único candidato se marca como no informativa.

## Comparación real entre dos perfiles

Caso `Resultados_A320-200_M_0.780_1793201564196`. A320-200 como referencia; Mach libre 0,78; altitud 11.278 m; SC(2)-0610 y SC(2)-0410. Tres puntos por sección, semiancho 1°. Los Cl objetivo son demostrativos.

| Sección | Perfil | Cd al objetivo | Resultado |
|---|---|---:|---|
| Raíz, Cl 0,9 | sc20610 | 0,01130036 | Interpolado |
| Raíz, Cl 0,9 | sc20410 | Sin dato | Objetivo fuera del intervalo; excluido |
| Quiebro, Cl 0,7 | sc20610 | 0,00687340 | Interpolado |
| Quiebro, Cl 0,7 | sc20410 | 0,01006917 | Interpolado |
| Punta, Cl 0,3 | sc20610 | 0,00548442 | Interpolado |
| Punta, Cl 0,3 | sc20410 | 0,00557923 | Interpolado |

Las polares originales de ambos candidatos convergieron en sus tres puntos por sección. El programa produce cinco resultados clasificables y uno excluido, sin extrapolar para hacer pasar el objetivo. La campaña queda **parcial**, de forma deliberada. No establece un ganador general del catálogo ni valida las secciones reales del A320.

Se evaluaron dos combinaciones raíz–punta con el modelo 3D nativo. La referencia conservó el menor Cd de las combinaciones probadas: 0,03356424, a Cl 0,6021333.

## Winglet 3D real

La búsqueda del caso comparativo realizó cuatro evaluaciones: descubrimiento de geometría, referencia con ala principal congelada y dos variantes de inclinación. Se conservaron la envergadura principal de **34,1077971 m** y una sustentación comparable. La mejor opción fue la propia referencia, Cd **0,03356609**; las variantes no demostraron mejora en ese modelo.

Además, la prueba independiente comparó un dispositivo solo geométrico con su inclusión aerodinámica en VLM, manteniendo idénticos envergadura principal y Cl. El cambio alteró Cd y Cl/Cd, confirmando que se analiza una superficie no coplanaria real. Evidencia adicional: `resultados/Prueba_VLM_3D/proof.json`.

Son resultados de VLM inviscido y correlaciones de resistencia, no CFD viscoso 3D ni comprobación estructural.

## Búsqueda de forma

Caso `Validacion_importada_SC20610`, copia de la evidencia anterior dentro de MK2. La búsqueda efectuó tres evaluaciones: base, una variante y una comprobación 3D de la seleccionada.

- Sección objetivo: raíz, Cl 0,9.
- Variante seleccionada: escala de espesor **1,01**, resto de parámetros de identidad.
- Cd calculado en el objetivo: base **0,01130036**; variante **0,01119470**.
- Comprobación nativa posterior: estado `ok`; Cl 0,6020200; residuo de trimado aproximadamente −2,18×10⁻⁸.

La diferencia es pequeña y procede de un barrido corto: **no establece una mejora física validada**. La propuesta permanece provisional. La transformación afecta raíz/quiebro y se mezcla hacia una punta de catálogo sin deformación independiente.

## Ampliación adaptativa

Caso uniforme `Resultados_A320-200_M_0.780_1793203067619`: mismo perfil en raíz y punta. Se guardaron dos intentos, ampliando de ±0,5° a ±1°. El segundo intervalo cubrió los objetivos de las tres secciones; la campaña terminó completada en aproximadamente 167 s.

Se conserva también el ensayo de raíz sola `Resultados_A320-200_M_0.780_1793202177586`: la punta conservaba otro perfil de referencia, cambiaban sus condiciones locales y no se alcanzó el objetivo dentro de los límites. El programa lo dejó sin ganador, conservando los intentos y sus fallos.

## Refinamiento numérico

Caso `Validacion_refinamiento_SC20610`. Reutilizó la base y calculó cinco muestras por sección con MSET N=180 y Ncrit=9, frente a las tres muestras iniciales.

- Punta: comparación completa; variación relativa de Cd al objetivo **1,008 %**, dentro de la tolerancia declarada del 5 %.
- Raíz y quiebro: sus cálculos refinados alcanzaron límites de convergencia del solver. No se pudo establecer la comparación.
- Estado final **parcial**; conserva la clasificación inicial y señala el refinamiento incompleto. Duración aproximada: 529 s.

No se ha demostrado independencia de malla de todas las secciones. Tampoco se ha completado una campaña de baja velocidad, búsqueda del máximo físico de sustentación, validación experimental o análisis estructural. La agregación y los requisitos de evidencia de los escenarios adicionales sí tienen pruebas automáticas. No se ha ejecutado el catálogo completo desde MK2.
