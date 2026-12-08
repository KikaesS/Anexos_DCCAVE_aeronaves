# Resultados del capítulo 13

| Archivo | Contenido | Origen |
|---|---|---|
| `MD1_configuracion_final_ALAS.json` | Configuración final del avión para enviar: la de `casos/MD1_ih30.json` con los acentos corregidos y sin rutas locales | `alas_v1.5.0_v2.exe` la lee con `--config` |
| `casos/MD1_ih30` | Caso final de ALAS: RAE 2822, NACA 0012, reglaje −3.0° | `alas_v1.5.0_v2.exe` con `casos/MD1_ih30.json` |
| `casos/A_*`, `B_*`, `MD1_final`, `MD1_ih35`, `diagnostico_*` | Variantes de perfil y reglaje | ALAS |
| `validacion_747.json` | Error de la polar de ALAS del 747-8I | `python -m aerodinamica_13.validacion_747` desde `02_Codigo` |
| `clasificacion_ala.json` | Calificación de los perfiles del ala | `reclasificar_ala.py <campaña MK2>` |
| `colas/` | Polares MSES y calificación de los estabilizadores | `cribado_colas.py` |
| `polar_ala.json` | Polar del ala aislada | `polar_ala.py` |
| `campo_flujo/` | Cp por franjas, velocidades de VSPAERO, malla del avión y cifras de los contornos | `python -m aerodinamica_13.campo_flujo` desde `02_Codigo` (borrar los `.npz` y el `.stl` para recalcular) |
| `resultados_alas.json`, `modos_dinamicos.json` | Cifras del caso final | `figuras_alas.py <caso>` |

El código está en `02_Codigo/aerodinamica_13` y las figuras en `01_Memoria/figuras/13_aerodinamica`. La campaña del ala está en `09_Aerodinamica/optimizacion_perfiles_mk2/resultados/Resultados_A320-200_M_0.850_1795441838471`: el nombre procede del preset vacío de MK2, el avión es `Raymer_MD1_ajustado`.

Las colas de `Raymer` se declaran con `naca0012`; con `n0012` (mismo perfil, catálogo) ALAS rechaza el diseño por la rotación.
