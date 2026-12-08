# Optimización con ALAS v1.5.0 v2: 747-8I y avión de Raymer (misión MD-1)

Casos generados con `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/casos_optimizacion.py` y ejecutados con `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/ejecutar_casos_optimizacion.py` (`Herramientas_externas/ALAS/alas_v1.5.0_v2.exe`).

## Casos

| Carpeta | Contenido |
|---|---|
| `747_8I/` | Configuraciones del 747-8I: análisis sin optimizar y optimizaciones por combustible de bloque, masa de despegue y masa en vacío operativa (`.yaml` comentado y `.json`). |
| `Raymer/` | Las mismas cuatro configuraciones del avión de Raymer (cap. 8 de la memoria) y una carpeta de resultados por pasada. |

Los resultados del 747-8I están en `03_Simulaciones_ALAS/resultados/ALAS_747_8i/2026-11-21_MD1_*`. Cada carpeta de resultados contiene `caso.json` y `caso.yaml` (copia del caso), `consola.log` (orden, salida y código de salida) y la salida de ALAS.

Ajustes comunes a los ocho casos:

- `mtow_sizing: payload_adjusted`: la masa de despegue se cierra con la carga de pago de la MD-1 (15 785 kg) a 5980 nmi y la estructura se dimensiona con esa masa. Sin optimización, ALAS no lo aplica y analiza la MTOW configurada.
- `engine_sized_by_requirements: false`: se conserva el GEnx-2B67 (299.8 kN).
- `min_wing_loading_kg_m2: 485` (valor por defecto de ALAS). El valor anterior, 650 kg/m², no tenía fuente y habría restringido el avión de Raymer (649 kg/m²).
- Fuselaje fijo en 74.22 m (cabina de RF-08) y envergadura entre 65.0 m (RF-10) y 79.9 m (código F).

## Estado a 2026-11-22

| Pasada | Código | Duración | Resultado |
|---|---|---|---|
| 747-8I, análisis | 3 | 204 s | No aceptado: carga en el tren de morro de 0.038 frente a 0.053 del peso. Misión no cerrada. |
| Raymer, análisis | 3 | 321 s | No aceptado: carga en el tren de morro de 0.046 frente a 0.050 del peso. Misión no cerrada. |
| 747-8I, combustible de bloque | 1 | 28 633 s | Ningún diseño viable en 38 051 evaluaciones. |
| Resto de optimizaciones | | | Detenidas: fallarían por la misma causa. |

### Causa del fallo de la optimización

En `ALAS_747_8i/2026-11-21_MD1_opt_combustible_bloque/solvers/vlm/optimization_search.json`, todos los candidatos evaluados incumplen las mismas restricciones duras, con independencia del vector de diseño:

| Restricción | Candidatos que la incumplen | Origen |
|---|---|---|
| `geometric_body_alpha` | 100 % | Ventana de actitud del fuselaje en crucero de 2 a 4° (`optimizer.weights.geometric_body_alpha_min_deg` y `_max_deg`). El mejor candidato vuela a 0.99°; el análisis del 747-8I da 0.46°. El vector de diseño no incluye la incidencia del ala. |
| `buffet_margin` | 100 % | Margen de 1.3 g hasta el inicio del bataneo con la relación de Korn. En modo `clean_sheet` el límite es absoluto. El propio código de ALAS indica que esa estimación da de 0.94 a 1.20 g en los aviones de fuselaje ancho registrados, en su punto de crucero. |
| `takeoff_obstacle_clearance_evidence_gap` | 100 % | Comprobación nueva de v1.5 (franqueamiento de obstáculos en el despegue). No hay código fuente de v1.5 para confirmar la causa. |
| `candidate_state_unavailable` | 100 % | Alguna restricción devuelve un valor no finito, por lo que la violación total queda indefinida. |

Además, los límites de tiempo de 300 s por etapa no se aplicaron (`time_limited: false`): cada etapa agotó sus 20 000 evaluaciones, y la pasada duró 8 h.

### Mejor candidato (no viable, solo diagnóstico)

| Magnitud | Valor |
|---|---|
| Masa de despegue cerrada (kg) | 341 062 |
| Combustible de bloque (kg) | 101 648 |
| Envergadura, b (m) | 76.77 |
| Superficie de referencia, S (m²) | 546.2 |
| L/D en crucero | 19.9 |
| Flecha (°) | 45.0 |
| Cuerda en la raíz (m) | 12.00 |

La masa cerrada queda cerca de los 337.3 t del dimensionado de Raymer de la memoria, pero el diseño incumple las restricciones anteriores y ALAS no lo verifica con la fidelidad de informe. La flecha (45°), la cuerda en la raíz (12 m) y la escala de las colas (1.25) están en los extremos del intervalo explorado, señal de que la búsqueda empuja contra las restricciones incumplibles y no hacia un óptimo.

## Avión de Raymer ajustado (2026-11-22)

El análisis de Raymer no se aceptaba por la carga en el tren de morro (4.6 % frente a 5 %). Con `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/ajuste_raymer.py` se generaron, a partir de `Raymer/Raymer_MD1_analisis.yaml` (que no se modifica), variantes con el tren principal retrasado; casos y resultados en `Raymer/ajuste/`.

| Retroceso (m) | Veredicto | Límite delantero / trasero (% CMA) | Margen mínimo delantero / trasero (% CMA) | Carga de morro, despegue / vacío (%) |
|---|---|---|---|---|
| 0 | No aceptado | 19.9 / 28.0 | 6.9 / −1.3 | 4.6 / 8.3 |
| 0.6 | Aceptado | 23.6 / 33.8 | 3.5 / 4.2 | 6.4 / 10.0 |
| 0.7 | Aceptado | 24.2 / 34.8 | 2.9 / 5.1 | 6.7 / 10.3 |
| 1.1 | Aceptado | 26.7 / 38.6 | 0.6 / 8.7 | 7.8 / 11.4 |
| 1.6 | Aceptado | 29.8 / 43.5 | −2.3 / 13.4 | 9.2 / 12.7 |

Los márgenes se miden con los dos estados de despegue (ruta y depósitos llenos); ALAS solo comprueba el primero, por eso acepta el de 1.6 m. Se elige 0.6 m (máximo del margen mínimo): patas de ala a 36.31 m y de fuselaje a 39.38 m. Caso elegido: `Raymer/Raymer_MD1_ajustado.{yaml,json}` (copia de `ajuste/Raymer_MD1_tren_mas060cm`), resultados en `Raymer/ajuste/Raymer_MD1_tren_mas060cm/`.

Despacho de la ruta KADW-RJTT (14 CFR 121.645): 323 875 kg al despegue, 13.4 t por debajo de la MTOW; combustible de bloque 103 948 kg (747-8I: 346 532 kg y 107 899 kg). Lo que no cierra en los análisis es la misión de diseño registrada, no la ruta.

## Carga mínima de morro unificada y validación de la OEW (2026-12-05)

A raíz de la revisión de la memoria se unifica la carga mínima en el tren de morro con la del 747-8I, 0.0531 (ACAP, sección 7.3), en lugar del 0.05 por defecto de ALAS. Barrido repetido con `ajuste_raymer.py 0 0.6 0.7 1.1 1.6 --morro-min 0.0531 --ejecutar`; casos y resultados en `Raymer/ajuste_morro0531/`. Los estados de centrado y el límite delantero no cambian; el límite trasero se adelanta ≈0.95 % CMA.

| Retroceso (m) | Veredicto | Límite delantero / trasero (% CMA) | Margen mínimo delantero / trasero (% CMA) |
|---|---|---|---|
| 0 | No aceptado | 19.9 / 27.1 | 6.9 / −2.3 |
| 0.6 | Aceptado | 23.6 / 32.8 | 3.5 / 3.2 |
| 0.7 | Aceptado | 24.2 / 33.8 | 2.9 / 4.1 |
| 1.1 | Aceptado | 26.7 / 37.7 | 0.6 / 7.8 |
| 1.6 | Aceptado | 29.8 / 42.5 | −2.3 / 12.3 |

Se mantiene 0.6 m. `Raymer/Raymer_MD1_ajustado.{yaml,json}` pasa a ser la copia de `ajuste_morro0531/Raymer_MD1_tren_mas060cm` (la anterior, con 0.05, sigue en `ajuste/`). El despacho, la OEW y el margen estático no cambian.

Validación de la OEW: `validacion_OEW/B-747-8i_comercial_ACAP` es el 747-8I con la geometría calibrada de la configuración v2 y la cabina comercial del ACAP (467 plazas, sin RF-08), generado con `vsp3_a_alas.py --v2 --carga-acap`. OEW de ALAS 222 483 kg frente a 220 128 kg del ACAP (+1.1 %). No se acepta por el centrado delantero del estado sin combustible con la carga comercial automática.

## Abrir en ALAS

File > Open > el `.json` del caso. Para ver la búsqueda fallida, el archivo `optimization_search.json` contiene el historial completo de candidatos.
