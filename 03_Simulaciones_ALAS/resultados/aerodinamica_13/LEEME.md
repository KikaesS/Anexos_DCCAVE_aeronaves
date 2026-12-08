# Resultados del capítulo 13

| Archivo | Contenido | Origen |
|---|---|---|
| `MD1_configuracion_final_ALAS.json` | Configuración final del avión para enviar: la de `casos/MD1_ih30_m053.json` con los acentos corregidos y sin rutas locales | `alas_v1.5.0_v2.exe` la lee con `--config` |
| `casos/MD1_ih30_m053` | Caso final de ALAS: RAE 2822, NACA 0012, reglaje −3.0° y carga mínima de morro de 0.053, como en el capítulo 10. Límite trasero 32.9 % de la CMA; el resto de resultados coincide con `MD1_ih30` | `alas_v1.5.0_v2.exe --config casos/MD1_ih30_m053.json --no-optimize --plot-data -o casos/MD1_ih30_m053` |
| `casos/MD1_ih30` | Caso anterior, con carga mínima de morro de 0.05 (límite trasero 33.8 %); sustituido por `MD1_ih30_m053` | `alas_v1.5.0_v2.exe` con `casos/MD1_ih30.json` |
| `casos/A_*`, `B_*`, `MD1_final`, `MD1_ih35`, `diagnostico_*` | Variantes de perfil y reglaje | ALAS |
| `casos/MD1_vd220` | Prueba con V_D = 220 m/s EAS: V_C sube a 185.1 m/s y V_D/V_C sigue en 1.19; no se adopta | `alas_v1.5.0_v2.exe --config casos/MD1_vd220.json --no-optimize --plot-data` |
| `casos/MD1_vd220_mtow` | Centrado a la MTOW (337.3 t, 132.6 t de combustible): x_cg = 35.67 m, 27.0 % de la CMA (`partial_run.json`) | igual, con `--no-mission --only geometry,mass,aero,stability` |
| `casos/MD1_cola_n0012` | Control: el mismo NACA 0012 tomado del catálogo (`n0012`). L/D trimada 16.70, combustible 132 588 kg, rechazo por rotación con límite delantero del 38.0 %, igual que los otros tres | igual |
| `casos/MD1_cola_n63015a`, `MD1_cola_n64015`, `MD1_cola_ls013` | Colas con perfiles del segundo cribado (Cl 0.36, M 0.22, hasta 15 %): L/D trimada y combustible iguales a los del NACA 0012 (±0.01 y 1 kg); ALAS no acepta el diseño por el límite de rotación, que con perfiles del catálogo se evalúa con otro criterio (igual que `n0012`). No se adoptan | `alas_v1.5.0_v2.exe --config casos/MD1_cola_<perfil>.json --no-optimize --plot-data`, con `tail_airfoil` cambiado |
| `validacion_747.json` | Error de la polar de ALAS del 747-8I | `python -m aerodinamica_13.validacion_747` desde `02_Codigo` |
| `clasificacion_ala.json` | Calificación de los perfiles del ala | `reclasificar_ala.py <campaña MK2>` |
| `colas/` | Polares MSES y calificación de los estabilizadores | `cribado_colas.py` |
| `polar_ala.json` | Polar del ala aislada | `polar_ala.py` |
| `campo_flujo/` | Cp por franjas, velocidades de VSPAERO, malla del avión y cifras de los contornos | `python -m aerodinamica_13.campo_flujo` desde `02_Codigo` (borrar los `.npz` y el `.stl` para recalcular) |
| `resultados_alas.json`, `modos_dinamicos.json` | Cifras del caso final | `figuras_alas.py <caso>` |

El código está en `03_Simulaciones_ALAS/codigo/aerodinamica_13` y las figuras en `01_Memoria/figuras/13_aerodinamica`. La campaña del ala está en `05_Complemento_perfiles/optimizacion_perfiles_mk2/resultados/Resultados_A320-200_M_0.850_1795441838471`: el nombre procede del preset vacío de MK2, el avión es `Raymer_MD1_ajustado`.

Las colas de `Raymer` se declaran con `naca0012`; con `n0012` (mismo perfil, catálogo) ALAS rechaza el diseño por la rotación.
