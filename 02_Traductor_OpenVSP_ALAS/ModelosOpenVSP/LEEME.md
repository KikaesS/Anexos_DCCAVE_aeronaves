# Modelo OpenVSP del Boeing 747-8I (tren desplegado)

Modelo paramétrico para OpenVSP 3.55.0: `B-747-8i_tren_desplegado.vsp3` (≈ 156 000 triángulos) y `B-747-8i_tren_desplegado_ligero.vsp3`, con la misma geometría y teselado reducido (≈ 42 000 triángulos). A partir de la versión ligera se escribe `B-747-8i_sin_tren_ligero.vsp3` (≈ 16 000 triángulos), configuración limpia sin ruedas, patas ni compuertas. El fuselaje y el carenado ala-fuselaje son superficies cerradas, sin pozos de tren. Los tres archivos se escriben en la misma ejecución de `generar_modelo_openvsp.py`.

## Regeneración

```bash
"/c/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b ../boeing-747-8i/source/748.blend --python extraer_malla_blender.py -- datos/malla_blender.npz
python geometria_referencia.py
python generar_modelo_openvsp.py
python -m pytest ../../02_Codigo/tests/test_modelo_openvsp_747.py -v
```

| Archivo | Función |
|---|---|
| `extraer_malla_blender.py` | Exporta la malla de `748.blend` (modo headless) a `datos/malla_blender.npz`. |
| `geometria_referencia.py` | Pasa la malla al sistema del ACAP, extrae secciones y valida frente al ACAP. Escribe `datos/geometria_747_8i.json`. |
| `perfiles.py` | Perfiles SC(2) y mezclas por estación en `perfiles/`. |
| `generar_modelo_openvsp.py` | Construye el `.vsp3` con la API de OpenVSP. |

## Geometría simplificada para CFD

`exportar_step_cfd.py` escribe `CFD/B-747-8i_cfd_simple.stp`: superficie exterior de la configuración limpia, sin tren, en un único sólido B-rep cerrado (574 caras, 2831 m³, en metros). Simplificaciones respecto al `.vsp3`:

- Góndolas sustituidas por cuerpos de revolución cerrados: radio exterior del capó, casquete elíptico en la toma y cono de cola hasta la punta del núcleo. Sin conducto ni chorro.
- Carenados de flap eliminados.
- Pilones con sección de rectángulo redondeado.
- Fuselaje 56 → 29 secciones, carenado ala-fuselaje 26 → 21, ala 18 → 11 estaciones. Perfiles SC(2) de 49 puntos.

```bash
python exportar_step_cfd.py
python -m pytest ../../02_Codigo/tests/test_exportar_step_cfd.py -v
```

La prueba de estanqueidad requiere `gmsh`. Al importar con OpenCASCADE debe fijarse la unidad en metros (`Geometry.OCCTargetUnit = M` en gmsh), porque la conversión por defecto es a milímetros.

## Traducción a ALAS

La carpeta `ALAS/` contiene la entrada de `B-747-8i_sin_tren_ligero.vsp3` para ALAS v1.5.0.

| Archivo | Contenido |
|---|---|
| `B-747-8i_sin_tren_ligero.yaml` | Configuración generada por `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py`: geometría reconstruida con las leyes de ALAS (error de planta de 0.19 m), con comentarios de procedencia. |
| `B-747-8i_sin_tren_ligero.desviaciones.md` y `.json` | Desviaciones geométricas frente al `.vsp3`. |
| `B-747-8i_sin_tren_ligero.comparacion_acap.md` | Cotas de la geometría que exporta ALAS frente al ACAP (fig. 2.2.2) y al `.vsp3`, y cotas que no puede reproducir. |

El traductor impone las cotas del ACAP donde difieren del `.vsp3` (`CotasAcap`): longitud del fuselaje de 74.22 m y eje y toma de cada góndola. La misión y la carga de pago son las de la MD-1 de la memoria (`mision_md1`: 101 personas, 15 785 kg, 18 t de RF-08 en la OEW, crucero a FL350 y M 0.85, alternativo a 33 nmi); `--carga-acap` conserva la cabina comercial de 467 plazas. La cabina presidencial de `04_Modelo_CAD/codigo/cabina/distribucion.py` entra como carga personalizada de ALAS (`carga_af1.py`: zonas con sus ocupantes y contenedores de bodega); `--sin-interior` la omite. El motor toma los datos del capítulo 8 de la memoria (`motor_memoria`: GEnx-2B67 con derivación 8.0 en despegue y 7.4 en fin de ascenso, OPR de 44.7, consumo de crucero de 0.5 h⁻¹ y empuje disponible en crucero del 20 %). `--situar-rf08` sitúa además los 18 t de RF-08 por bloques en lugar del margen de masa en vacío, pero ALAS v1.5.0 los suma a la carga de pago en el balance por elementos (véase `03_Simulaciones_ALAS/resultados/ALAS_747_8i/2026-11-09_revision_ALAS.md`, punto 34). `--sin-acap` conserva las cotas del `.vsp3`; `--imponer-punta` fija además el borde de salida de la punta del ala en 55.34 m, a costa de 0.33 m de error en el borde de ataque exterior.
| `base/b747_8i_base.yaml` | Configuración base del traductor (motor, masas, misión y requisitos), procedente de ALAS v1.3.0. |

```bash
python 02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/B-747-8i_sin_tren_ligero.vsp3 --base 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/base/b747_8i_base.yaml --salida 02_Traductor_OpenVSP_ALAS/ModelosOpenVSP/ALAS/B-747-8i_sin_tren_ligero.yaml
```

La simulación vigente y la forma de abrirla están en `03_Simulaciones_ALAS/resultados/ALAS_747_8i/`.

La variante CPACS (`vsp3_a_cpacs.py`, error de planta de 0.002 m, sin optimización) quedó desactualizada tras las correcciones C2 a C4 y se eliminó. Puede regenerarse con ese script. Sus limitaciones: secciones de fuselaje elípticas (el lector de ALAS no admite superelipses) y carenados y pilones sin traducir.

El YAML declara la joroba y la cubierta superior, con secciones propias en las estaciones de la joroba para conservar la forma del `.vsp3`. La cabina tiene las 467 plazas del ACAP (p. 2-3). Las 19 de primera se declaran como business, porque ALAS no sienta la primera clase cuando hay cubierta superior.


## Sistema de referencia

x hacia atrás desde la punta del morro, y hacia el ala derecha, z hacia arriba desde el suelo en la actitud estática de la figura 2.3.2 del ACAP. Unidades SI.

## Origen de los datos

| Elemento | Fuente |
|---|---|
| Cotas generales, posiciones de motores, holguras | ACAP D6-58326-3 rev. E, figuras 2.2.2, 2.3.2 y 2.5.2 [boeing_acap_7478_2026] |
| Formas exteriores (fuselaje, joroba, carenados, góndolas, pilones, tren) | Modelo `748.blend` escalado ×1.05988 (envergadura de 68.40 m) y contrastado con el ACAP |
| Neumáticos, vías, batalla, paso y separación de ruedas | ACAP, figuras 2.2.2 y 7.2 |
| Perfiles del ala | NASA SC(2)-0712, -0710, -0610 y -0606 [harris1990_tp2969], ley de `geometria_747.py` (H6) |
| Incidencia y torsión del ala | Incidencia geométrica (borde de ataque-borde de salida) de los cortes del Blender: +1.86° en la raíz, +1.01° en el quiebro, +0.47° en la punta. No se usa el calado de calibración de `geometria_747.py` (-6.3°), propio del modelo de AeroSandbox |
| Perfil de cola e incidencia del estabilizador | NACA 0010 (H8) y -2.0° (H7), `geometria_747.py` |

## Correcciones aplicadas al modelo Blender

- C1: sección del fuselaje y del carenado ala-fuselaje × 6.50/6.59 (anchura acotada del ACAP).
- C2: diedro constante de 5.73°: la línea media de las cuerdas es una recta desde la raíz hasta la holgura M máxima en la punta (6.80 m). Sustituye al diedro de la malla, que subía hasta 7.40 m en la punta. Pilones y carenados de flap se desplazan con el ala.
- C3: góndolas en las holguras N mínima (1.90 m) y P máxima (0.96 m), porque con C2 el capó exterior atravesaría el ala. La base de los pilones baja con ellas.
- C4: morro suavizado hasta x = 15 m con un spline por punto de contorno, para eliminar los quiebros de techo y quilla de la malla.
- Tren: patas desplazadas menos de 0.1 m para casar los bogies con las cotas del ACAP.

## Limitaciones conocidas

- El techo de la joroba queda a 10.17 m, 0.33 m por encima de la holgura A máxima (9.84 m). La figura 2.3.2 a escala da 10.06 m.
- El Blender no modela el conducto secundario: la cara interior del inversor coincide con el capó del núcleo y el cuerpo central atraviesa la pared interior del capó entre x = 29.6 m y 30.4 m.
- La unión entre el cono del fan y el capó del núcleo es lineal (zona interior al conducto).
- Neumáticos sin deflexión estática; flaps, slats y alerones retraídos.
- Las patas y compuertas son prismas y cilindros orientados ajustados a las piezas del Blender, no geometría de detalle.
