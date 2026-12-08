# Revisión de ALAS v1.5.0 con el caso MD-1 del 747-8I (2026-11-09)

Pasadas analizadas:

- `2026-11-09_interfaz_MD1/`: "Full analysis" desde la interfaz, sin optimizar.
- `2026-11-09_consola_MD1/`: la misma configuración por consola (`--no-optimize --plot-data`). Da resultados idénticos (margen estático 38.7 %, masa al despegue 417 219 kg) y el texto completo de cada hallazgo en `consola.log`.

Configuración: `configuracion/B-747-8i_sin_tren_ligero.yaml` (geometría con las cotas del ACAP, misión MD-1, 101 personas y 15 785 kg de carga de pago, OEW de 209 830 kg con RF-08).

## Resultados principales

| Magnitud | Valor |
|---|---|
| Veredicto | Inviable: 10 hallazgos bloqueantes y 16 avisos; misión no disponible |
| OEW (kg) | 209 830 |
| Carga de pago (kg) | 15 785 |
| Combustible (kg) | 191 603 (máximo de depósitos: la misión no se dimensionó) |
| Masa al despegue analizada (kg) | 417 219 |
| L/D de crucero | 16.9 |
| CD0 | 0.0216 |
| Margen estático, crucero (% CMA) | 38.7 (36.0 en la masa al despegue analizada) |
| Punto neutro (% CMA) | 56.6 (crítico) a 72.0 (crucero rígido) |
| CG al despegue (% CMA) | 30.9 (inventario detallado) y 28.3 (modelo concentrado) |
| Flecha en punta, tracción hacia arriba (m) | 5.18 |
| Primer modo de flexión (Hz) | 1.15 |

## Para el autor de ALAS

### Interfaz

1. La interfaz ignora `-c <config>`; el caso solo se carga con Archivo > Abrir.
2. Al abrir este JSON, la página Carga de pago quedó en "Carga de pago personalizada" vacía. Eso produjo el problema bloqueante `cabin.payload_items: The custom payload is empty`. La consola, con el mismo archivo, sienta las 101 personas y carga 15 785 kg. El mismo archivo da distinta carga de pago según se abra en la interfaz o en la consola. La configuración lleva `requirements.cabin_preset: Custom`, que es lo que se sospecha que activa el modo personalizado.
3. "Optimizar el espacio de diseño" aparece marcado al abrir un avión en modo sandbox con `optimizer.objective.mtow_sizing: fixed_requirement` (valor de la configuración del 2026-11-09; desde el 2026-11-11 es `payload_adjusted`). Ejecutar sin revisarlo redimensiona el avión de referencia.
4. Sin optimizar, el resumen muestra "Margen estático (referencia) 46.4 % MAC" y "Margen estático (optimizado) 38.7 % MAC" para el mismo avión. La tarjeta "Preajuste" aparece vacía.
5. Con `--no-optimize`, los archivos se siguen llamando `optimized_aircraft.*` y `design_database.json` se titula "ALAS optimized design".
6. Con la interfaz en español, los hallazgos y el registro siguen en inglés.
7. Antes de ejecutar nada, la vista previa de misión muestra "Fuel sizing did not converge (mass 0 kg, fuel 357 kg short)", con masa nula.
8. La tarjeta de MSES dice "Instalación incompleta". La consola da la causa real: falta `osmapDP.dat`. El paquete de la v1.5.0 no lo trae, aunque la v1.4.0 lo incluía en `assets/mses/`. Resuelto el 2026-11-10 copiando el oficial de XFOIL 6.99 junto a `mses.exe`.
9. El mapa de ruta numera longitudes fuera de [−180°, 180°]: −200° y −220° para Haneda.

### Informes y registro

10. El resumen de consola imprime `Systems mass : Some(FlopsTransportV1)`, el formato de depuración de Rust.
11. "MTOW (computed) : 417219 kg" no es una MTOW: es la masa al despegue con los depósitos llenos.
12. Este aviso no dice lo que significan sus cifras: "geometry-estimated usable tank capacity limits the takeoff mass to 417218.544 kg … (actual 222079.483 kg, limit 191603.027 kg)". El valor "actual" es el combustible que cabe hasta la MTOW (MTOW − ZFW), no una capacidad geométrica. El "limit" es la capacidad declarada en `maximum_fuel_capacity_kg`.
13. Hay hallazgos repetidos, lo que infla el recuento:
    - el de la respuesta del ala a carga última aparece dos veces;
    - el rango de CG y la carga mínima en el tren de morro aparecen otra vez con el prefijo "Design loading:".
14. El resumen estructural compara la masa de una semiala con la del ala completa: "semi-wing mass : 18386.0 kg (Torenbeek: 51260.3 kg)". El aviso correspondiente sí compara alas completas (36 772 frente a 51 260 kg).
15. Los JSON de las gráficas (`plots/*.json`) declaran `"generator": "ALAS 1.3.2"` en la v1.5.0.
16. Hay dos ángulos de crucero distintos sin explicación: "Cruise alpha (reported): −0.46 deg" y "Trimmed body alpha: 0.90 deg".
17. Del fallo `drag_table` solo se imprime "sizing closure failed: drag_table". El código distingue Solve, SingularJacobian, UntrimmedNode, InducedCheck, NonPhysical y Refinement, pero la causa va a `tracing::warn!` y el ejecutable no tiene suscriptor. `RUST_LOG` no la muestra.
18. Cuando falla el despacho de combustible, ALAS vuela con los depósitos llenos y evalúa centrado, aterrizaje y tren en esa carga. Por ejemplo, da un aterrizaje a 244 776 kg. Esos hallazgos no se marcan como consecuencia del fallo anterior.

### Modelo

19. `drag_table` falló el 2026-11-09 al pasar el tren principal a las estaciones del ACAP (35.86 y 38.93 m en lugar de 37.40 y 40.47 m), mientras que con el tren anterior (pasada del 2026-11-07) la tabla se construía. Corrección del 2026-11-11: con la configuración vigente, volver a las estaciones antiguas (y batallas de referencia de 29.66 y 32.73 m) no recupera la tabla, ni en pasada completa ni con las secciones de la configuración base ni con las cotas del `.vsp3`; véase `2026-11-11_diagnostico_drag_table/`. El tren no es, por tanto, la causa suficiente y la causa sigue sin conocerse.
20. `cabin.passenger.<clase>.mass_per_pax_kg` no se usa. Todas las personas pesan `requirements.passenger_mass_kg`, con el equipaje facturado incluido: con 100 kg y 30 kg de equipaje, cada asiento recibe 70 kg.
21. La tara de los contenedores de bodega se suma a la carga de pago: 492 kg con 6 AKE. Además, los elementos operativos de la OEW incluyen 635 kg de "cargo_containers". Parece una doble contabilidad.
22. No existe una masa fija en la OEW para equipos de misión. Solo puede añadirse como `empty_mass_margin_fraction`, que la reparte como el margen en el centrado.
23. Con 101 personas, `deck_utilization` da un 97.8 % en la cubierta superior y un 100 % en la principal, para 101 de 630 plazas. 99 personas van en la cubierta superior y solo 2 filas en la principal.
24. La capacidad es incoherente: `exit_capacity` 210 (2 pares de salidas tipo A) y `max_certifiable_capacity` 630, con `capacity_binding: geometry_exit_limit`. El 747-8 tiene más pares de salidas.
25. La vía del tren de fuselaje está fijada en el 45 % de la del tren de ala (`alas-perf/src/landing_gear/mod.rs`). En el 747-8 es el 35 % (3.83 frente a 10.99 m) y no puede declararse.
26. Hay un único `inlet_x_offset_m` para todos los motores. En el 747-8 las tomas están a 5.33 y 4.96 m del borde de ataque, y la de cada góndola queda a ±0.18 m de su cota.
27. La vía del tren escala con `geometry.fuselage.diameter_m` (`track_diameter_factor`): cambiar la anchura del fuselaje cambia la vía.
28. AVL:
    - el loft deja 0.17 m entre las estaciones de 32.00 y 32.17 m;
    - con `Nspan = max(10·fine_spanwise_resolution, 20, 4·n_secciones)` no cabe ningún vórtice en ese tramo;
    - AVL termina con éxito pero sin escribir los `.ft` ("output_missing");
    - subir la resolución desborda NVMAX (5000).
29. Da Cn_β de fuselaje y deriva = −0.006 1/rad a la velocidad de aproximación, es decir, inestabilidad direccional, con la deriva de 79.6 m² y la aleta dorsal del 747-8.
30. El punto neutro sale entre el 56.6 y el 72.0 % de la CMA y el margen estático entre el 36 y el 46 %. NASA CR-2144 da para el 747-100 un margen del 15 al 29 % (Kn = −Cmα/CLα). Se sospecha del término de fuselaje (Multhopp con upwash de vórtice ligado y Torenbeek).
31. El aviso de Prandtl-Glauert por encima de M 0.8 salta siempre en el crucero de cualquier reactor de transporte.
32. El cajón alar nativo pesa 36.8 t, frente a las 51.3 t de FLOPS. Con él, el ala tiene 5.18 m de flecha en punta, 1.15 Hz de primer modo y una curvatura 6.6 veces el límite lineal. Nastran da 725 MPa en zonas de introducción de cargas, frente a 480 MPa admisibles.
33. El aviso de CG concentrado frente a inventario (28.3 frente a 30.9 % CMA) se repite en todas las pasadas sin indicar cuál usar.
34. Carga personalizada (`cabin.payload_items`), comprobado el 2026-11-10 (`2026-11-10_prueba_RF08_situado/`):
    - las masas puntuales de categoría `equipment` y el mobiliario de las zonas (`total_mass_kg`, `furnishing_kg_per_m2`) entran bien en la OEW (209 831 kg), pero el balance por elementos los suma a la carga de pago: "payload items total 33784.935 kg but the component buildup carries 15785.035 kg";
    - por ese error falta el balance por elementos ("design CG assessment requires the item-level mass statement") y el cierre de tamaño falla en `trim_solve` en lugar de `drag_table`;
    - el CG concentrado no cambia al mover 18 t de equipos (35.92 m con todo a 20 m o repartido);
    - ALAS recorta en silencio la anchura y desplaza las zonas de proa a su sección (cabina de vuelo de 2.87 a 2.41 m), sin aviso, y con `furnishing_kg_per_m2` cambia así la masa declarada (152 kg menos);
    - el ocupante de una zona pesa `passenger_mass_kg − checked_bag_mass_kg`; no hay masa por zona ni por ocupante;
    - el esquema solo admite las cubiertas `main` y `upper`: la bodega no puede tener zonas;
    - la cubierta superior de ALAS empieza en 7.3 m y la cabina de vuelo del 747 en torno a 4.5 m, pero la zona se acepta sin aviso.
35. Motor: el catálogo no tiene el GEnx-2B67 del 747-8 y obliga a usar `engine_name: GEnx-1B` como selector (la interfaz muestra "GEnx-1B"). No hay claves para el empuje máximo continuo ni para el consumo en espera de un turbofán (`holding_tsfc_factor` está fijado a 1.0 en el código).

36. Pestaña Propulsion (`propulsion_cycle`), comprobado el 2026-11-11: no cambia ningún resultado del análisis (con todos los rendimientos rebajados 0.08 y la recuperación de la toma en 0.90, `design_database.json` sale idéntico). Solo alimenta la vista previa y las gráficas del ciclo, y la interfaz no lo indica. Las gráficas de Results (resumen del ciclo, descomposición de rendimientos) usan en crucero una TIT menor que la configurada (1462 K con 1650 K, es decir, 0.886 veces; 1396 K con 1574.5 K), sin explicarlo; la vista previa T-s de la pestaña sí usa la TIT completa. El ciclo de la v1.4.0 no detecta la tobera del núcleo sin expansión (presión total por debajo de la ambiente): da velocidad nula y un empuje de presión ficticio, y con FPR 1.8 y TIT 1450 K el motor de misión falla con "non-finite propulsion output: static core mass flow".
37. Carga personalizada, revisión del 2026-11-11 con la configuración vigente (101 ocupantes, 15 785.035 kg, CG en 37.385 m; coincide con RF-06 y RF-07):
    - ALAS recorta y desplaza zonas sin avisar. La cabina de vuelo, declarada de 4.5 a 8.0 m y 2.87 m de ancho, se dibuja de 4.69 a 8.19 m y 2.41 m; la suite presidencial, de 2.0 a 8.9 m y 3.79 m, sale de 2.14 a 9.04 m y 3.60 m; la cocina trasera, de 61.4 a 65.5 m y 4.4 m, de 61.19 a 65.29 m y 3.40 m. Al desplazar la zona entera hacia dentro se solapa 0.14 a 0.2 m con la vecina.
    - No se puede compensar declarando valores menores: cada vez que se declara la zona ya recortada, ALAS la vuelve a recortar y desplazar (anchura de la cabina de vuelo 2.87, 2.41, 2.26 y 2.18 m en pasadas sucesivas). La masa no cambia y el CG varía menos de 0.01 m.
    - `payload_layout.json` añade una cocina y un aseo propios en la cubierta superior (x = 23.08 m, masa 0) aunque `galley_count` y `lavatory_count` valen 0.
    - El resumen de cabina de `payload_layout.json` da 0 pasajeros, 0 sentados, 0 t de carga de pago, 0 % de ocupación y 0 salidas con la carga personalizada, mientras que el inventario suma 15 785.035 kg.
    - Las masas por persona son uniformes: no hay masa por grupo (RF-01 y RF-04 a 105 kg, el resto a 100 kg). El efecto en el CG es de 0.05 m.
    - `mass_model.flops_transport`: el total de elementos operativos de la OEW es fijo (6119 kg) y los recuentos de tripulación solo lo reparten (cabin_crew_and_baggage 703 kg y flight_crew_and_baggage 204 kg frente a 907 kg de la memoria, que ya incluye la tripulación en la carga de pago). Con flight_attendant_count a 0 la OEW no cambia (209 832 kg); con flight_crew_count a 1 baja 647 kg por la masa de sistemas, y con 0 el cálculo se rechaza ("invalid_resolved_input"). Los recuentos de pasajeros por clase (19, 96 y 352) no afectan a la OEW.
    - El error del balance por elementos (33 784.9 kg frente a 15 785 kg) solo aparece al situar RF-08 en la cabina; con la configuración vigente (RF-08 como margen) no aparece.

## Lo que falta definir en el caso

### Bloquea resultados

- Combustible de la MD-1: sin la tabla de resistencia, ALAS no dimensiona el combustible ni evalúa crucero, OEI, ascensos ni pista. Mientras no se resuelva, los resultados de misión y de centrado no son válidos.

### Datos estimados, sin fuente del 747-8I

| Dato | Valor | Estado |
|---|---|---|
| Consumo específico de crucero | 0.5 kg/(kgf·h) | Memoria, cap. 8 (Raymer); sin dato del fabricante. Desde el 2026-11-10 |
| FPR y TIT del motor | 1.644, 1574.5 K | Calibrados el 2026-11-11 con el ciclo de ALAS (299.8 kN y 2297 lb/s de GE, FPR de empuje específico máximo; `calibracion_motor/`). Los rendimientos de la pestaña Propulsion siguen siendo los de ALAS: sin dato del fabricante |
| Consumo en espera y empuje máximo continuo | 0.4 h⁻¹, 260.2 kN (memoria) | Sin clave en ALAS v1.5.0: la espera usa el consumo de crucero |
| Consumo de despegue y a potencia parcial | 2.451 kg/s en despegue; 0.216, 0.701 y 2.012 kg/s a 7, 30 y 85 % | Resuelto el 2026-11-11: banco de datos de emisiones de OACI (v32B, 11/2026), fila 11GE139 GEnx-2B67 |
| CLmax de aterrizaje | 2.13 | Preset B747-400 |
| CLmax de despegue | 2.23 | Calibrado con la TODR del ACAP |
| Reparto entre depósitos y depósito del estabilizador | 12 492 L | Proporción del 747-400 |
| Velocidad de picado | 210 m/s | Preset B747-400 |
| Presión hidráulica y número de depósitos | 3000 psi, 8 | Estimados |
| Rango de CG exigido | 30 % CMA | Sin fuente; el 747-8I real no es público |
| Cono de cola | 17 m | Hipótesis |
| Velocidades de ascenso y descenso | Preset de ALAS | La memoria pide régimen máximo hasta más de 20 000 ft |

### Hipótesis de la MD-1 en ALAS

- Equipos de RF-08 (18 t): siguen como margen de masa en vacío. Están preparados por bloques (`carga_af1.py --situar-rf08`: mando y receptáculo en la bodega C3, blindaje entre esa bodega y el centro de comunicaciones, configuración presidencial repartida por superficie en la cabina), pero ALAS v1.5.0 no los trata bien (punto 34).
- Cabina: desde el 2026-11-10, la de la propuesta de interior (`04_Modelo_CAD/codigo/cabina/distribucion.py`) como carga personalizada: 20 zonas con los 101 ocupantes y 5 contenedores de equipaje y suministros (CG de la carga de pago en 37.4 m, antes 33.4 m).
- Tripulación: la OEW mantiene la tripulación comercial (2 pilotos y 10 auxiliares, unos 0.7 t con equipaje), que la MD-1 ya cuenta como carga de pago.
- Salidas de emergencia: ALAS supone 2 pares tipo A (210 plazas). Falta declarar las del 747-8.
- Ruta: 5961 nmi en ALAS frente a 5975 nmi WGS84 (−0.23 %).

### Pendientes anteriores

- Perfil de misión: crucero escalonado en FL310, FL330 y FL350, con el reparto de distancia de la base de ALAS (28 %, 34 % y 38 %). Los niveles son elegidos, no calculados: el cap. 8 dice que el 747-8I no puede iniciar el crucero a FL350 con la MTOW; FL310 es el mínimo de RP-02 y los escalones son de 2000 ft. Comprobar con ALAS cuando dimensione la misión (ahora la vista previa los dibuja por fracción y la ejecución puede elegir otro nivel inicial). Siguen sin datos de la memoria el régimen de ascenso hasta 20 000 ft, el descenso rápido y los tiempos de rodaje.

- Cota A: 10.17 m frente a un máximo de 9.84 m del ACAP.
- Holgura del tren: el plano muestra la quilla a 1.40 m sobre las ruedas, frente a los 2.78 m declarados.
- Vía del tren de fuselaje (4.95 frente a 3.83 m) y tomas de motor (±0.18 m): limitaciones de ALAS.
- AVL dentro de ALAS (tramo de 0.17 m).
