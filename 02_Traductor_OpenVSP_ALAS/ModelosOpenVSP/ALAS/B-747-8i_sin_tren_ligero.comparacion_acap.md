# Geometría de ALAS v1.5.0 frente al ACAP y al .vsp3

Medida el 2026-11-09 sobre la exportación de OpenVSP que genera ALAS con `B-747-8i_sin_tren_ligero.yaml`, ya con las cotas del ACAP (`CotasAcap` en `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/vsp3_a_alas.py`). Referencias: figura 2.2.2 del ACAP [1] y `B-747-8i_sin_tren_ligero.vsp3`. Muestreo con `02_Traductor_OpenVSP_ALAS/codigo/vsp3_a_alas/muestreo_vsp.py` (cajas envolventes y secciones de ala).

## Cotas del ACAP

| Cota | ACAP (m) | .vsp3 (m) | ALAS v1.5 (m) | ALAS − ACAP (m) |
|---|---|---|---|---|
| Longitud total | 76.25 | 76.18 | 76.23 | −0.02 |
| Longitud del fuselaje | 74.22 | 74.17 | 74.22 | 0.00 |
| Anchura del fuselaje (tramo de sección constante) | 6.50 | 6.50 | 6.50 | 0.00 |
| Envergadura | 68.40 | 68.40 | 68.40 | 0.00 |
| Borde de salida de la punta, x | 55.34 | 55.31 | 55.12 | −0.22 |
| Envergadura del estabilizador | 21.99 | 22.00 | 22.01 | +0.02 |
| Toma del motor interior, x | 27.25 | 27.14 | 27.43 | +0.18 |
| Toma del motor exterior, x | 35.86 | 35.83 | 35.68 | −0.18 |
| Eje del motor interior, y | 11.93 | 12.03 | 11.93 | 0.00 |
| Eje del motor exterior, y | 21.18 | 21.16 | 21.18 | 0.00 |
| Tren de morro, x | 7.74 | sin tren | 7.74 | 0.00 |
| Tren de ala, x | 35.86 | sin tren | 35.86 | 0.00 |
| Tren de fuselaje, x | 38.93 | sin tren | 38.93 | 0.00 |
| Vía del tren de ala | 10.99 | sin tren | 10.99 | 0.00 |
| Vía del tren de fuselaje | 3.83 | sin tren | 4.95 | +1.12 |

La anchura máxima del fuselaje es de 6.54 m en ambos modelos: es un ensanchamiento local en la transición de la joroba (x ≈ 25.5 m), no la del tramo de sección constante, que es la que acota el ACAP y la que ALAS toma como diámetro.

## Cotas del ACAP impuestas a ALAS

El traductor sustituye estas cotas del `.vsp3` por las del ACAP antes de calibrar:

- Fuselaje: abscisas de las secciones escaladas de 74.17 a 74.22 m. Estabilizador y deriva se desplazan 0.05 m con la punta de la cola.
- Góndolas: eje en 11.93 y 21.18 m y tomas en 27.25 y 35.86 m. La silueta, el radio y la altura siguen siendo los del `.vsp3`.
- Tren: estaciones y vía del tren de ala, ya fijadas en la configuración base.

## Diferencias que ALAS no puede eliminar

- Tomas de motor: ALAS admite un único desplazamiento de la toma respecto al borde de ataque para todas las góndolas. Los del ACAP son 5.33 m (interior) y 4.96 m (exterior), y cada toma queda a la mitad de la diferencia (±0.18 m).
- Vía del tren de fuselaje: ALAS la fija en el 45 % de la del tren de ala y no la admite como dato.
- Punta del ala: la ley de planta de ALAS no reproduce la punta curva. Con el ajuste libre, el error máximo de los bordes es de 0.19 m, y en el borde de salida de la punta llega a 0.22 m. Si se impone el borde de salida del ACAP en la punta (opción `--imponer-punta` del traductor), el error del borde de ataque exterior sube a 0.33 m. Por defecto no se impone.

## Magnitudes sin cota en el ACAP

| Magnitud | .vsp3 | ALAS v1.5 | Diferencia (%) |
|---|---|---|---|
| Superficie alar en planta, hasta el plano de simetría (m²) | 573.3 | 575.5 | +0.4 |
| Superficie alar expuesta, y ≥ 3.27 m (m²) | 469.8 | 471.5 | +0.4 |
| Cuerda de punta (m) | 0.87 | 0.87 | 0.0 |
| Estabilizador expuesto, y ≥ 2 m (m²) | 98.6 | 101.8 | +3.2 |
| Altura máxima del fuselaje (m) | 7.79 | 7.79 | 0.0 |
| Diámetro de góndola (m) | 3.47 | 3.46 | −0.3 |
| Punta de la deriva sobre la quilla (m) | 16.80 | 16.80 | 0.0 |

El estabilizador tiene errores de hasta 0.33 m en borde de ataque y cuerda junto a la raíz (véase `B-747-8i_sin_tren_ligero.desviaciones.md`).

## Referencias

[1] Boeing Commercial Airplanes, "747-8 Airplane Characteristics for Airport Planning," D6-58326-3, Rev. E, ene. 2026.
