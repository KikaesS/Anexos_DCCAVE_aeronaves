# Misión MD-1 del 747-8I en ALAS v1.5.0 (2026-11-11)

Definición completa de la misión con la que se ha probado ALAS, para revisar los errores del caso. Cada valor indica su clave en la configuración y su origen. "Memoria" es el TFM que define la misión (capítulos 4, 7 y 8); "ACAP" es el documento de Boeing D6-58326-3 rev. E; "base de ALAS" es el valor por defecto de la herramienta.

Archivos:

- Configuración: `configuracion/B-747-8i_sin_tren_ligero.json` (y `.yaml`, idéntico y con comentarios de procedencia).
- Ruta: `Herramientas_externas/ALAS/alas/data/routes/KADW_RJTT.kml`.
- Aeropuerto de salida: `Herramientas_externas/ALAS/biblioteca/KADW.json` (biblioteca de aeropuertos de ALAS).
- Última pasada por consola: `2026-11-10_prueba_RF08_situado/` (`consola.log`, `design_database.json`).

Ejecución: `alas_v1.5.0.exe -c B-747-8i_sin_tren_ligero.json -o <carpeta> --no-optimize --no-baseline --plot-data`.

## 1. Descripción

Transporte presidencial sin escalas de Joint Base Andrews (KADW) a Tokio Haneda (RJTT) por Alaska y el Pacífico norte, sin sobrevolar Rusia, con 101 personas. Avión de referencia analizado a su MTOW publicada, sin redimensionar ni optimizar.

Segmentos de la memoria (tab. de segmentos de la MD-1):

| Tramo | Segmento | Modo de operación según la memoria |
|---|---|---|
| 0–1 | Calentamiento, rodaje y despegue | Despegue con empuje máximo |
| 1–2 | Ascenso y aceleración | Régimen máximo de ascenso hasta superar los 20 000 ft |
| 2–3 | Crucero | Escalonado, M 0.85 |
| 3–4 | Descenso | Descenso rápido hasta la zona protegida del aeropuerto |
| 4–5 | Espera | Reserva de 30 min a 1500 ft |
| 5–6 | Aterrizaje | Sin medios de tierra del anfitrión |

El desvío a Narita no se vuela: solo se reserva su combustible.

## 2. Ruta y aeropuertos

| Dato | Valor | Clave | Origen |
|---|---|---|---|
| Salida | KADW, 38.8108° N, 76.8670° W; elevación 85 m; TODA 3327.8 m; ISA+15 °C | `departure_airport` | Biblioteca de ALAS |
| Llegada | RJTT, 35.5523° N, 139.7798° E | `arrival_airport` | Catálogo de ALAS |
| Puntos de paso | PAED (61.2513° N, 149.8065° W), 52° N 170° E, 45° N 155° E | KML | Memoria, fig. de la ruta |
| Distancia de la ruta | 5975.1 nmi (geodésicas WGS84); ALAS mide 5961.2 nmi (semiverseno, esfera de 6371 km) | — | Cálculo propio |
| Alcance de diseño | 5980 nmi | `optimizer.objective.design_range_nmi`, `mass_model.flops_transport.design_range_nmi` | Memoria, RP-01 |
| Alternativo | Narita (RJAA), 33 nmi | `fuel_policy.alternate_distance_nmi` | Memoria, RP-06 |

## 3. Requisitos y cargas

| Dato | Valor | Clave | Origen |
|---|---|---|---|
| Mach de crucero | 0.85 | `requirements.cruise_mach` | Memoria, RP-02 |
| Altitud de crucero de diseño | 10 668 m (FL350), techo de la escalera de crucero | `requirements.cruise_altitude_m` | Memoria, cap. 8 |
| MTOW | 447 695 kg | `requirements.mtow_kg` | ACAP 2-3 |
| Dimensionamiento de la masa de despegue | Cerrada con la misión, sin tope, con la carga de pago de 15 785 kg, el alcance de 5980 nmi y las reservas; la estructura sigue esa masa | `optimizer.objective.mtow_sizing: payload_adjusted` (cambiado el 2026-11-11; antes `fixed_requirement`, 447 695 kg) | RP-01, RP-06 |
| Ocupantes | 101 (30 tripulantes y 71 pasajeros) | `requirements.num_passengers` | Memoria, RF-06 |
| Masa por ocupante | 131.535 kg con 30 kg de equipaje facturado | `requirements.passenger_mass_kg` | Media de (10 255 + 3030)/101 kg, RF-06 y RF-07 |
| Carga de pago | 15 785 kg: 10 255 kg de personas, 3030 kg de equipaje y 2500 kg de suministros | `cabin.payload_items`, `custom_only: true` | Memoria, RF-07 |
| Distribución | 20 zonas en las cubiertas principal y superior, 5 contenedores en la bodega trasera (38.5 a 46.5 m); CG de la carga en 37.4 m | `cabin.payload_items` | Propuesta de cabina |
| Equipos de misión | 18 000 kg en la OEW como margen | `mass_model.empty_mass_margin_fraction` = 0.09692 | Memoria, RF-08 |
| OEW resultante | 209 832 kg | — | Salida de ALAS |

## 4. Perfil de vuelo

Velocidades verdaderas (`climb_descent_speed_reference` por defecto, TAS). Política de niveles `optimum_step` (valor por defecto, por eso no aparece en `--save-config`).

| Segmento | Velocidad (m/s) | Régimen (m/s) | Límite | Clave | Origen |
|---|---|---|---|---|---|
| Rodaje de salida | — | — | 12 min | `fuel_policy.taxi_time_min` | Base de ALAS |
| Carrera de despegue | — | — | 42 s | `takeoff_roll_time_s` | Base de ALAS (ICAO LTO) |
| Despegue | 128.6 | 10.0 | Hasta 457.2 m (1500 ft) sobre el campo | `takeoff_*` | Base de ALAS |
| Ascenso inicial | 170.0 | 12.0 | Hasta 0.885714 de la altitud de crucero (FL310) | `initial_climb_*` | Niveles de la memoria |
| Escalón 1 | 250.0 | 3.0 | Hasta 0.942857 (FL330) | `step_climb_1_*` | Niveles de la memoria |
| Escalón 2 | 248.0 | 2.5 | Hasta FL350 | `step_climb_2_*` | Base de ALAS |
| Crucero 1 | 256.58 (M 0.85 a FL310, ISA) | — | 28.169 % de la distancia de crucero | `cruise_1_*` | RP-02 |
| Crucero 2 | 254.33 (M 0.85 a FL330) | — | 33.803 % | `cruise_2_*` | RP-02 |
| Crucero 3 | 252.06 (M 0.85 a FL350) | — | 38.028 % | `cruise_3_*` | RP-02 |
| Descenso 1 | 220.0 | 4.5 | Hasta 30 000 ft | `descent_1_*` | Base de ALAS |
| Descenso 2 | 195.0 | 5.0 | Hasta 17 000 ft | `descent_2_*` | Base de ALAS |
| Descenso 3 | 170.0 | 5.0 | Hasta 10 000 ft | `descent_3_*` | Base de ALAS |
| Descenso 4 | 150.0 | 5.0 | Hasta 3000 ft | `descent_4_*` | Base de ALAS |
| Aproximación | 83.6 | 3.0 | Hasta el campo | `landing_*` | Base de ALAS |

Interpretación esperada, según el código fuente de la v1.4.0 (`alas-opt/src/mdo/mission_model/adapt.rs` y `cruise_levels.rs`): con `optimum_step`, ALAS calcula el nivel inicial con 300 ft/min residuales a la masa de fin de ascenso (en una rejilla de 1 m, no en niveles de vuelo) y sube en escalones de 2000 ft hasta FL350. Las fracciones de FL310 y FL330 son, por tanto, nominales. Se pide confirmar que la v1.5.0 hace lo mismo.

## 5. Reservas

| Dato | Valor | Clave | Origen |
|---|---|---|---|
| Esquema | 14 CFR 121.645 (vuelo internacional) | `fuel_policy.scheme: faa_flag_supplemental` | Memoria, RP-06 |
| Contingencia | 10 % del tiempo de vuelo | `flag_flight_time_fraction: 0.10` | RP-06 |
| Alternativo | 33 nmi | `alternate_distance_nmi` | RP-06 |
| Espera final | 30 min a 1500 ft | `final_reserve_hold_min`, `holding_altitude_ft` | RP-06 |

## 6. Motor y combustible

| Dato | Valor | Origen |
|---|---|---|
| Motor | 4 GEnx-2B67 con el selector `engine_name: GEnx-1B` (el 2B67 no está en el catálogo) | Memoria, tab. de motores |
| Empuje de despegue | 299.8 kN por motor | Memoria |
| Derivación | 8.0 en despegue, 7.4 de ciclo | Memoria |
| OPR | 44.7 | Memoria |
| Consumo de crucero | 0.5 h⁻¹ | Memoria (Raymer) |
| Consumo a potencia parcial | 2.451 kg/s en despegue; razones 0.0881, 0.2860, 0.8209 y 1.0 a 7, 30, 85 y 100 % del empuje | Banco de datos de emisiones de OACI (v32B, 11/2026), fila 11GE139 GEnx-2B67 |
| FPR y TIT | 1.644 y 1574.5 K | Calibrados con el ciclo de ALAS: 299.8 kN con 2297 lb/s (GE) y FPR de empuje específico máximo (`calibracion_motor/`) |
| Empuje de referencia en crucero | 59 960 N a FL350 y M 0.85 (α = 0.20), evidencia `aircraft-requirement-calibration` | Memoria, cap. 8 |
| Consumo en espera | 0.4 h⁻¹ en la memoria; sin clave en ALAS | — |
| Combustible utilizable | 238 609 L (63 034 US gal) en 4 grupos de depósitos | ACAP 2-3; reparto estimado |

## 7. Comprobaciones que se esperan de ALAS

| Requisito | Criterio | Origen |
|---|---|---|
| Alcance | Cerrar 5980 nmi con 15 785 kg de carga y las reservas del apartado 5 sin superar la MTOW | RP-01 |
| Tiempo de bloque | ≤ 14 h | RP-02 |
| Crucero | M 0.82 a 0.85 entre 31 000 y 41 000 ft | RP-02 |
| Pista de despegue | ≤ 2900 m al nivel del mar, ISA+15 °C, MTOW, fallo de motor en V1 | RP-03 |
| Pista de aterrizaje | ≤ 2200 m a la MLW, ISA+15 °C, factor 1/0.6 | RP-04 |
| Gradientes | 2.º segmento ≥ 3.0 % (4 motores); aproximación ≥ 2.7 %; aterrizaje ≥ 3.2 % | RP-05 |

## 8. Errores de ALAS que impiden evaluar la misión

Numeración de `2026-11-09_revision_ALAS.md`.

1. `drag_table` falla (puntos 17 y 19). Sin la tabla no se dimensiona el combustible: ALAS vuela con los depósitos llenos (191 603 kg, despegue con 417 220 kg) y no evalúa el crucero, los ascensos, la pista ni el motor inoperativo. La pasada del 2026-11-07 sí dimensionó el combustible, pero su configuración no se conservó y volver al tren antiguo con la configuración actual no la recupera (`2026-11-11_diagnostico_drag_table/`): la causa es desconocida.
2. La vista previa de misión, antes de ejecutar, da "Fuel sizing did not converge (mass 0 kg, fuel 357 kg short)" (punto 7) y una ruta de 10 930 km que no coincide con la ruta KML ni con el alcance de diseño.
3. Aviso "the engine's ground-idle fuel flow is unavailable, so the taxi cannot be priced": no se valora el combustible de rodaje.
4. Sin clave para el consumo en espera de un turbofán (`holding_tsfc_factor` fijo en 1.0) ni para el empuje máximo continuo (punto 35).
5. El GEnx-2B67 no está en el catálogo y un nombre desconocido anula el motor (punto 35).
6. La interfaz abre este JSON con la carga personalizada vacía, mientras la consola carga los 15 785 kg (punto 2).
7. El balance por elementos suma los equipos y el mobiliario a la carga de pago (punto 34).
8. Las distancias se miden sobre una esfera de 6371 km: −0.23 % frente a WGS84.
9. Cn_β negativo (punto 29) y margen estático del 36 al 46 % (punto 30): afectan al centrado de la misión.

## 9. Hipótesis abiertas del caso

- Los niveles FL310, FL330 y FL350 son impares (sentido este en la regla semicircular de OACI). La MD-1 vuela hacia el oeste, que usaría niveles pares (FL300, FL320, FL340). Pendiente de decidir; con `optimum_step` ALAS no los ajusta a niveles de vuelo.
- El ascenso, el descenso, el rodaje y la carrera de despegue usan valores de ALAS: la memoria no los cuantifica. El descenso 4, de 10 000 a 3000 ft a 150 m/s (292 kt TAS), supera los 250 kt IAS por debajo de 10 000 ft (unos 288 kt TAS a 10 000 ft y 261 kt TAS a 3000 ft en ISA).
- MMO y VMO del 747-8 declarados desde el 2026-11-11 (`max_operating_mach` 0.90 y `max_operating_cas_m_s` 187.772, es decir 365 KCAS): EASA TCDS IM.A.196, issue 19, sección 7, p. 61.
