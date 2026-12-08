# Simulación ALAS del 747-8I (ruta MD-1, salida KADW)

Resultados vigentes del modelo `02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/B-747-8i_sin_tren_ligero.vsp3` traducido a ALAS v1.5.0 con `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py`.

## Abrir la simulación

1. Abrir ALAS v1.5.0 (menú Inicio o `Herramientas_externas/ALAS/alas_v1.5.0.exe`).
2. File > Open > `configuracion/B-747-8i_sin_tren_ligero.json`. Se abre en modo sandbox.
3. Pulsar "Full analysis" y, al terminar, "Results".

El `.json` y el `.yaml` contienen la misma configuración; ALAS genera con ambos una configuración efectiva idéntica. El `.yaml` conserva los comentarios con la procedencia de cada dato y es el que escribe `vsp3_a_alas.py`; el `.json` es su conversión directa.

## Contenido

| Carpeta o archivo | Contenido |
|---|---|
| `configuracion/` | Configuración vigente en `.json` (para abrir en ALAS) y en `.yaml` comentado (copia de `02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/`), e informe de desviaciones geométricas frente al `.vsp3`. |
| `2026-11-07_consola_KADW/` | Pasada por consola (`--plot-data`): `plots/` con SVG, CSV y JSON de cada figura; `design_database.json`; `consola.log`. |
| `2026-11-09_consola_KADW_tren_ACAP/` | Pasada con el tren principal del ACAP (35.86 y 38.93 m) y MMO de 0.90 (EASA TCDS IM.A.196). Desaparece el error de CG delantero, pero ALAS no construye la tabla de resistencia trimada (`drag_table`) y no evalúa combustible, crucero, OEI, subida ni pista. El fallo se atribuyó al cambio del tren, no al del MMO (el diagnóstico del 2026-11-11 no confirma lo primero: con el tren antiguo sigue fallando, véase `2026-11-11_diagnostico_drag_table/`), y no se resuelve con más resolución del VLM. |
| `2026-11-09_interfaz_MD1/` y `2026-11-09_consola_MD1/` | Pasadas de la configuración vigente (misión MD-1), desde la interfaz y por consola, con resultados idénticos. Inviable: sin tabla de resistencia no se dimensiona el combustible (vuela con depósitos llenos). Revisión completa en `2026-11-09_revision_ALAS.md`. |
| (configuración) | La configuración vigente lleva además las cotas del ACAP (fuselaje de 74.22 m y góndolas en su eje y su toma; véase `02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/B-747-8i_sin_tren_ligero.comparacion_acap.md`) y la misión MD-1 de la memoria: 101 personas y 15 785 kg de carga de pago, 18 t de equipos de RF-08 en la OEW, ruta de 5961 nmi, crucero único a FL350 y M 0.85 y alternativo de Narita a 33 nmi. Desde el 2026-11-10, la carga de pago se declara como carga personalizada (`cabin.payload_items`) con la cabina presidencial de `04_Modelo_CAD/codigo/cabina/distribucion.py`: 20 zonas en las cubiertas principal y superior con sus 101 ocupantes, y el equipaje y los suministros en 5 contenedores de la bodega trasera. Lo genera `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/carga_af1.py`. Con esta carga, el CG de la carga de pago pasa de 33.4 a 37.4 m. Las pasadas anteriores a las de la MD-1 son del 747-8I comercial (467 plazas). |
| `2026-11-11_diagnostico_drag_table/` | Pasadas completas con el tren principal en las estaciones antiguas, con y sin las secciones de la configuración base: `drag_table` sigue fallando. Configuraciones y consolas para el autor de ALAS. |
| `2026-11-21_prueba_ALAS_v2.md` y carpetas `2026-11-21_*` | Prueba de `alas_v1.5.0_v2.exe`: con ella `drag_table` ya no falla y ALAS dimensiona el combustible, vuela la misión y evalúa pista y ascensos. Queda un hallazgo bloqueante (carga mínima en el tren de morro). La carpeta `2026-11-21_consola_v2/` es la pasada completa; las otras tres conservan solo el registro. |
| `2026-11-11_mision_MD1_para_ALAS.md` | Definición completa de la misión MD-1 en ALAS (claves, valores y origen), comprobaciones esperadas y errores que impiden evaluarla, para el creador de ALAS. |
| `2026-11-10_prueba_RF08_situado/` | Prueba (sin VSPAERO, AVL ni OpenVSP) con los 18 t de RF-08 situados por bloques (`carga_af1.py --situar-rf08`). La OEW es correcta, pero ALAS suma esas masas a la carga de pago en el balance por elementos y lo descarta; por eso la configuración vigente mantiene RF-08 como margen. |
| `2026-11-08_interfaz_KADW/` | Pasada completa desde la interfaz, con VSPAERO, Nastran y Patran. Sin gráficas exportadas. |
| `avl_manual/` | AVL 3.52 ejecutado fuera de ALAS (véase abajo): decks `.avl`, derivadas (`st_*.txt`) y fuerzas por superficie (`fn_*.txt`). |
| `estabilidad_referencia/` | Páginas de NASA CR-2144 (B-747-100) y tabla `cr2144_747_derivadas.csv` con Cmα, CLα y punto neutro por condición. |
| `calibraciones/despegue_clmax/` | Calibración del CLmax de despegue (2.1, 2.23 y 2.25) frente a la TODR del ACAP: configuraciones, registros y, por pasada, `design_database.json` y datos de las gráficas. Se eligió 2.23. |
| `calibracion_motor/calibracion_ciclo_turbofan.xlsx` | Calibración de FPR (1.644) y TIT (1574.5 K) del GEnx-2B67 con el ciclo de ALAS, el empuje del TCDS y el gasto de la hoja de GE. Reutilizable con otro motor (Solver preparado). Lo genera `07_Comprobaciones/codigo/motor/excel_calibracion.py`. |
| `calibraciones/consumo_tsfc/` | Barrido del consumo específico (0.48 a 0.50) frente al payload-range del ACAP. Superado: desde el 2026-11-10 se usa el de la memoria, 0.5 h⁻¹ (cap. 8). |

Los `corre.py` de `calibraciones/` se conservan como registro; apuntan a rutas temporales y no se ejecutan tal cual.

## Resultados principales

| Magnitud | ALAS | Referencia |
|---|---|---|
| TODR a MTOW, KADW, ISA+15 (m) | 3288.8 | 3295 (ACAP, fig. 3.3.6) |
| Combustible para 5902 nmi con reservas FAA (kg) | faltan 5152 | |
| Margen estático, Kn (% CMA de ALAS) | 45.4 | 15 a 29 (747-100, CR-2144) |
| Distancia CG–PN (m) | 4.69 | 1.25 a 2.42 (747-100) |
| PN, AVL ala y colas (m) | 40.35 | |
| PN, AVL ala sola (m) | 36.93 | |
| CG de despegue (m) | 35.11 | sin dato público del 747-8 |

## Limitaciones conocidas

- Pendiente: comprobar el perfil de misión. El crucero escalonado usa FL310, FL330 y FL350, niveles elegidos y no calculados (el cap. 8 dice que el 747-8I no puede iniciar el crucero a FL350 con la MTOW). Véase `2026-11-09_revision_ALAS.md`.

- AVL falla dentro de ALAS: el loft de ALAS deja 0.17 m entre las estaciones de 32.00 y 32.17 m, sin espacio para ningún vórtice. En `avl_manual/b_sin32.avl` se retiró la estación de 32.00 m, colineal con sus vecinas (diferencias de 10⁻⁴ m).
- MSES funciona desde el 2026-11-10 con el `osmapDP.dat` oficial de XFOIL 6.99 (véase `Herramientas_externas/ALAS/LEEME.md`).
- La CMA de ALAS (10.33 m) no es la de referencia de Boeing; los porcentajes de CMA no son comparables con los del AFM.
- El CG no puede validarse: el AFM y el manual de peso y centrado del 747-8 no son públicos.

## Herramientas

Todo en `Herramientas_externas/ALAS/` (véase su `LEEME.md`): ejecutable v1.5.0, AVL 3.52, código fuente de consulta v1.4.0 y copia del aeropuerto KADW.

## Regenerar la configuración

Tras modificar el `.vsp3`:

```bash
python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/B-747-8i_sin_tren_ligero.vsp3 --base 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/base/b747_8i_base.yaml --salida 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/B-747-8i_sin_tren_ligero.yaml
```

Después, copiar el YAML a `configuracion/` y regenerar el `.json`.
