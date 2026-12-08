# motores_candidatos.csv

Fecha de acceso a todas las fuentes: 2026-10-18. Codificacion UTF-8, separador coma, punto decimal. `n/d` = no disponible en la fuente (no se ha estimado nada).

## Fuentes

- Principal: https://jet-engine.net/civtfspec.htm ("Civil Turbojet/Turbofan Specifications", sorted by engine manufacturer). La pagina es un envoltorio de una hoja Excel; los datos estan en https://jet-engine.net/civtfspec_files/sheet001.htm. Es una compilacion de terceros, no del fabricante; la pagina no indica autor y declara que la informacion es "to the best of my knowledge".
- Contraste con EASA TCDS (columnas `tcds_*`):
  - GEnx: EASA TCDS IM.E.102, Issue 12, 25 febrero 2026.
  - Trent 1000 y Trent 7000: EASA TCDS E.036, Issue 24, 09 junio 2026.
  - GE90: EASA TCDS IM.E.002, Issue 05, 05 marzo 2023.

## Seleccion de filas

`solicitado = si`: motores pedidos explicitamente (GEnx-2B67, GEnx-1B64/70/74/76 y variantes /P, Trent 1000 y 7000, Trent XWB-84, CF6-80C2B5F/B8F, PW4062/4090/4098, RB.211-524G/H, GE90-94B/115B, Trent 8xx y 9xx, GP7270, GE9X). Algunos quedan fuera del rango 230-420 kN y se indica en `notas`.
`solicitado = no`: resto de filas de la hoja con empuje entre 51 700 y 94 400 lbf (aprox. 230-420 kN) y BPR >= 4 (o BPR vacio y diametro de fan >= 90 in).

## Columnas

| Columna | Contenido |
|---|---|
| id | Numero de fila |
| fabricante, modelo, aplicacion | Tal como figuran en la fuente |
| solicitado | si/no (ver arriba) |
| empuje_despegue_lbf / _kN | Columna "Thrust (dry) [lbf]" de la fuente (estatico, nivel del mar; la fuente no la llama take-off) y conversion a kN (1 lbf = 4.4482216 N) |
| sfc_despegue_lb_lbfh / _g_kNs | Columna "SFC (dry) (static)" en lb/(lbf h) y conversion a g/(kN s) (1 lb/(lbf h) = 28.3255 g/(kN s)) |
| flujo_masico_lb_s / _kg_s | "Airflow (static)" y conversion (1 lb = 0.45359237 kg) |
| OPR, FPR, BPR | Relaciones de presion global y del fan, y relacion de derivacion (estaticas) |
| empuje_crucero_lbf / _kN | "Thrust (cruise)" |
| sfc_crucero_lb_lbfh / _g_kNs | "SFC (cruise)" |
| crucero_Mach, crucero_altitud_ft / _m | Condicion de crucero de la fuente; varia entre motores (M 0.8 a 0.85; 35 000 ft) |
| TIT_K | Temperatura de entrada a turbina |
| diam_fan_in / _m | "Fan Diameter" (1 in = 0.0254 m) |
| longitud_in / _m | "Length" |
| diam_max_in | "Width/Diameter" (diametro maximo de la envolvente) |
| peso_seco_lb / _kg | "Dry Weight" y conversion |
| entrada_servicio | n/d en todas las filas: la hoja no incluye la fecha de entrada en servicio |
| tcds_empuje_despegue_kN | Empuje de despegue certificado (EASA TCDS) |
| tcds_peso_seco_kg | Peso seco del TCDS |
| tcds_referencia | Numero, issue y fecha del TCDS usado |
| dif_empuje_fuente_vs_tcds_pct | (empuje fuente - TCDS) / TCDS, en % |
| notas | Observaciones (marcas `**` sin nota en la fuente, valores ausentes, fuera de rango, etc.) |
| fuente | URL de origen |

## Salvedades

- Las condiciones de SFC de crucero no son homogeneas entre motores ni siempre estan declaradas; donde no hay Mach/altitud, el dato es n/d.
- Los pesos de Trent 1000 en el TCDS dependen del boletin SB 72-G319 (5936 kg sin SB, 6033 kg con SB) y el TCDS los define como incluyendo elementos EBU de gondola.
- El TCDS de GEnx lista pesos y dimensiones por familia (1B: 6147.1 kg; 2B: 5613.2 kg). GEnx-1B74 y 1B76 (sin sufijo) no estan en el TCDS: se compara con 1B74/75 y 1B76/P2.
- Los valores `**` de longitud/diametro en la fuente carecen de nota explicativa; se conserva el numero sin la marca.
