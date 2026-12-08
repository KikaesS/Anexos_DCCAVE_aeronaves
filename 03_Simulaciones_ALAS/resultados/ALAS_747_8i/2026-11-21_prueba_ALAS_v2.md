# Prueba de alas_v1.5.0_v2.exe con el caso del 747-8I (2026-11-21)

Ejecutable: `Herramientas_externas/ALAS/alas_v1.5.0_v2.exe` (56 352 256 bytes; SHA-256 947E7485D7EEA992DA33B471801DAF8429BF548ECD2F75EF4DAA32EE6934AAB0). La v1 es `alas_v1.5.0.exe` (51 807 232 bytes). Todas las pasadas son por consola, con VSPAERO, AVL, OpenVSP, MSES, Nastran y Patran, y con `--no-optimize --no-baseline --plot-data`. No se ha probado la interfaz.

## Pasadas

| Carpeta | Configuración | Objeto |
|---|---|---|
| `2026-11-21_consola_v2/` | `configuracion/B-747-8i_sin_tren_ligero.json` (la misma que con la v1, más el reparto de carga del ACAP) | Comparar con la v1 |
| `2026-11-21_prueba_RF08_situado_v2/` | RF-08 situado por bloques | Comprobar el balance por elementos |
| `2026-11-21_prueba_v2_RF08_tren_MMO/` | `configuracion/B-747-8i_sin_tren_ligero_v2.json` | Variante para la v2 |
| `2026-11-21_prueba_v2_masa_de_mision/` | La variante con MTOW de 346 532 kg | Prueba descartada (apartado 5) |

Las tres últimas conservan solo el registro y `design_database.json`, para ahorrar espacio.

## 1. Resumen

- `drag_table` ya no falla. ALAS despacha el combustible, vuela la misión y evalúa pista, ascenso con un motor inoperativo y aterrizaje.
- De los 9 hallazgos de la v1 queda 1: la carga mínima en el tren de morro.
- Cn_β ya no da error y el margen estático baja del 37.3 % al 23.7 % de la CMA.
- Con RF-08 situado, el balance por elementos ya no suma esas masas a la carga de pago.
- AVL funciona dentro de ALAS.

## 2. Resuelto en la v2

| Problema (v1) | v2 |
|---|---|
| `sizing closure failed: drag_table` (puntos 17 y 19) | Sin fallo. El despacho de combustible converge |
| ALAS vuela con los depósitos llenos y no evalúa crucero, pista ni motor inoperativo | Evalúa todo. Combustible de viaje 106 212 kg, de bloque 107 194 kg, de rampa 120 982 kg; masa de despegue 345 723 kg; tiempo de viaje 43 388 s (12.05 h) en 11 040 km |
| Rodaje sin valorar (`ground-idle fuel flow is unavailable`) | Valorado: 620.2 kg con 12 min y 0.8614 kg/s (4 × 0.2154). El consumo de ralentí del EEDB da unos 620 kg |
| Cn_β de −0.008 1/rad (punto 29) | Ya no se informa |
| Margen estático del 36 al 46 % de la CMA (punto 30) | 23.7 % (26.0 % con RF-08 situado), dentro del 15 al 29 % del 747-100 de NASA CR-2144 |
| Cálculo y gradientes de pista sin evaluar | Pista de despegue a masa máxima, ISA a nivel del mar: 3070 m. Gradiente con un motor inoperativo disponible 5.9 %, exigido 3.0 %. Techo de servicio 10 337 m. Aterrizaje a MLW: 2367 m. En KADW, el gráfico `lto_departure` da 2532 m requeridos frente a una TODA de 3328 m (margen de 796 m) |
| Balance por elementos con RF-08 situado: 33 785 frente a 15 785 kg (punto 34) | Sin error. OEW 209 599 kg, CG 36.20 m, margen estático 26.0 % |
| AVL dentro de ALAS: `output_missing` (punto 28) | Sin fallo; escribe los `.ft` |
| Semiala frente a ala completa en el resumen estructural (punto 14) | Compara `wing box (one side)` 16 981 kg con `mass-ledger wing (complete wing)` 51 262 kg |
| Aviso de capacidad de depósitos sin sentido (punto 12) | Ya no aparece |
| Aviso de 725 MPa en zonas de introducción de cargas | Ya no aparece |
| Aviso de CG concentrado frente a inventario (punto 33) | Ya no aparece |
| Hallazgos repetidos con prefijo `Design loading:` (punto 13) | Ya no se repiten. Sigue repetido el de respuesta del ala a carga última |
| Longitudes del mapa de ruta fuera de [−180°, 180°] (punto 9) | Las gráficas van de −180° a 180° |
| Veredicto sin más información | Da el veredicto (`NOT ACCEPTED`), el bloqueante y avisos asesores. Código de salida 3 |

## 3. Sigue sin resolverse

| Punto | Estado en la v2 |
|---|---|
| Carga mínima en el tren de morro | 0.028 con RF-08 como margen y 0.038 con RF-08 situado, frente al 0.060 de la configuración base. Es el único hallazgo bloqueante. La v2 aclara que es un síntoma del límite trasero del CG: la envolvente admite centrados que el tren no puede soportar |
| Recorte y desplazamiento de zonas de proa y cola (punto 37) | Igual: la cabina de vuelo, declarada de 4.5 a 8.0 m y 2.87 m de ancho, se dibuja de 4.69 a 8.19 m y 2.41 m |
| `payload_layout.json` | Añade una cocina y un aseo propios en la cubierta superior (x = 22.6 a 23.55 m, masa 0). Su resumen sigue a cero (0 pasajeros, 0 salidas) con la carga personalizada |
| Masa por persona | Uniforme: cada ocupante pesa 101.535 kg; no hay masa por grupo (RF-01 y RF-04 a 105 kg, el resto a 100 kg) |
| `Systems mass : Some(FlopsTransportV1)` (punto 10) | Igual |
| `"generator": "ALAS 1.3.2"` en los JSON de las gráficas (punto 15) | Igual |
| Dos ángulos de crucero sin explicar (punto 16) | Igual: −0.84° y 0.41° |
| `MTOW (computed)` (punto 11) | Igual, con una línea nueva: `MTOW sizing : payload_adjusted (not applied: analysed at the configured MTOW)` |
| Curvatura del ala 0.282 frente a 0.05 (punto 32) | Igual |
| TIT del resumen del ciclo (punto 36) | Igual: la descomposición de rendimientos usa 1383 K, 0.878 veces los 1574.5 K configurados |
| Catálogo | Sigue sin el GEnx-2B67 y sin claves de consumo en espera ni empuje máximo continuo |
| Aviso de Prandtl-Glauert por encima de M 0.8 (punto 31) | Igual, y se añade otro por la tabla de resistencia hasta M 0.91 |
| `the design mission could not be closed` | Aparece aunque el despacho converge: el cierre de masa con `payload_adjusted` no se aplica sin optimizar |

## 4. Observaciones nuevas de la v2

1. La misión se vuela a ISA+15 °C en todo el trayecto. En FL350, M 0.85 corresponde a 260.6 m/s verdaderos (velocidad del sonido de 306.6 m/s), no a los 252.06 m/s de ISA. RP-02 pide el crucero en ISA. Pregunta para el autor: ¿se aplica la desviación ISA del aeropuerto de salida a toda la misión?
2. Las velocidades de crucero declaradas por tramo (256.58, 254.33 y 252.06 m/s) no son las voladas (265.2, 265.2 y 260.6 m/s). El Mach resulta 0.851 en FL310, 0.858 en FL330 y 0.850 en FL350, con un máximo de 0.861. No se ha determinado la regla con `cruise_altitude_policy: optimum_step`.
3. Mach máximo de la misión 0.861, por debajo del MMO de 0.90 (TCDS IM.A.196).
4. `engine-out second-segment climb: no leading-edge device is stated`: pide declarar la extensión de cuerda del borde de ataque. Sin fuente de las fracciones del 747-8I.
5. `21 of 512 control points outside the propulsion deck's evidence domain`: en el aterrizaje final, Mach 0.282 queda fuera del rango de 0.3 a 0.9 de las tablas de ascenso máximo.
6. Estado analizado: con `fixed_requirement` o `payload_adjusted`, sin optimizar, ALAS analiza a la MTOW configurada (limitada por los depósitos): 416 964 kg, no los 345 723 kg del despacho. Los hallazgos de tren y CG son de ese estado.

Claves y opciones nuevas de la v2:

- Claves: `requirements.ultimate_load_factor_from_mtow`, `requirements.max_operating_mach`, `requirements.high_speed_protection`, `performance.cl_max_le_increment`, `performance.takeoff_packs_on`, `mass_model.flops_transport.bleed_air_system`, `thrust_reverser_engine_count`, `control_surfaces.inboard_aileron_*` (el 747 tiene alerón interior).
- Línea de comandos: `--only <etapas>`, `--preset`, `--cache-dir`, `--refresh-cache`, `--trust-config-tool-paths` y `--live-dispatch`. Sin `--trust-config-tool-paths`, ALAS ignora `mses.mses_dir` de la configuración y usa las preferencias de la herramienta.
- El servidor `--mcp` y su validador aceptan la configuración sin errores, notas ni avisos.

## 5. Cambios en la configuración

| Cambio | Fuente | Efecto |
|---|---|---|
| `mass_model.pct_load_nlg_min` 0.06 → 0.0531 y `pct_load_mlg_max` 0.93 → 0.9469 (en la configuración principal; válidos en v1 y v2) | ACAP 7.3 (p. 7-6): cuatro patas principales con 234 348 lb cada una de las 990 000 lb de peso de rodaje con el centrado más retrasado. El 6 % de la base no tenía fuente. La ayuda de la v2 da un valor de clase de 3.52 % (13 familias de aviones) | Solo cambia el umbral: la masa y el resto de resultados no varían. Los límites duros pasan de 3 a 2 con RF-08 situado |
| Variante `B-747-8i_sin_tren_ligero_v2.*`: RF-08 situado y `requirements.max_operating_mach` = 0.90 | TCDS IM.A.196, issue 19, sección 7, p. 61; posiciones de `carga_af1.py` | La v1 la rechaza (`unknown field max_operating_mach`). Con la v2, el MMO no cambia ninguna masa en esta pasada |

Opción `--v2` del traductor (`02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py`): genera la variante. Pruebas nuevas en `02_Traductor_OpenVSP_ALAS/codigo/tests/test_vsp3_a_alas.py`.

Prueba descartada: poner `requirements.mtow_kg` = 346 532 kg para analizar el estado de despegue de la misión. La OEW baja a 195 627 kg y aparecen dos errores nuevos (centrado delantero con el combustible agotado y velocidad mínima de control de 1.179 VSR, por encima de 1.13), y el tren de morro sigue en 0.040. No se adopta.

## 6. Qué falta

- Carga del tren de morro. Con el límite del ACAP (0.0531), la variante queda en 0.038 y falla por 1.5 puntos de peso. Habría que adelantar el CG del avión cargado unos decímetros. Las posiciones de RF-08 y de las bodegas son propuestas de este proyecto, no cotas del ACAP.
- Interfaz: no probada. Los fallos reportados (búsqueda rápida, nombre del motor, `enable` de business, vistas 3D, rotación, `+Zone` en cubierta superior, OSMAP y carga de aviones de carga) siguen según `cambios_GUI_ALAS.md`.
