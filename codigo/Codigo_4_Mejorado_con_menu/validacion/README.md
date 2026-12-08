# Qué se ha contrastado

Los dos programas usan la biblioteca estándar. No modifican el Excel ni los datos
del cálculo principal. Sus JSON/CSV son evidencia de cálculo y comparación;
no acreditan certificación ni validan una aeronave VVIP completa.

## Auditoría del ejemplo de Scholz

Desde la raíz del proyecto:

```powershell
python -m validacion.auditar_excel "RUTA\A-C_Preliminary_Sizing.xlsx" --salida resultados_validacion
```

Lee el contenedor ZIP/XML, sus nombres definidos, valores literales, fórmulas,
fórmulas compartidas y cachés. Un evaluador AST restringido recalcula las fórmulas
escalares del ejemplo sin usar cachés como entradas y sin ejecutar código del libro.
Una fórmula no soportada se informa como error; no se sustituye por su caché.
No ejecuta Microsoft Excel: se verifica el subconjunto matemático inspeccionado.

En el libro suministrado se recalcularon 239 fórmulas. Sus valores coinciden con
las cachés a tolerancia relativa 1e-9. Ocho casos comparan las ecuaciones del
programa con el mismo ejemplo: Breguet de crucero/espera, L/D máximo, superficie
alar y restricción de crucero a cuatro altitudes. Son equivalencias de ecuaciones
con entradas comunes, no una comparación entre dos aeronaves distintas.

Hojas activas: `1.) Preliminary Sizing I`, `2.) Max. Glide Ratio in Cruise` y
`3.) Preliminary Sizing II`. El resto de hojas del libro están vacías.

| Magnitud | Celdas del ejemplo | Convención |
|---|---|---|
| Carga alar | Hoja 1 C34; hoja 3 C43 | kg/m² de masa; multiplicar por g para N/m² |
| T/W | Hoja 1 C61/C78; hoja 3 C44 | Empuje referido al peso al despegue |
| Consumo específico | Hoja 3 C64 | kg/(N·s); multiplicar por g×3600 para 1/h |
| Alcance | Hoja 3 C55/C56 | NM y m; 1 NM = 1852 m |
| Fracción crucero/espera | Hoja 3 C67/C73 | Breguet con L/D constante |
| Fracción de vacío | Hoja 3 C88/C90 | Estimación Loftin basada en T/W |
| Cierre de masa | Hoja 3 C99 | Payload / (1 − fuel fraction − empty fraction) |
| Superficie alar | Hoja 3 C103 | m²; no define una planta detallada |
| Empuje | Hoja 3 C104/C105 | Total y por motor, N |
| Fuel y volumen | Hoja 3 C108/C110 | kg y m³; densidad en C109 |

El ejemplo usa g=9,81 m/s²; el código usa su propia constante ISA. La conversión
de carga alar y SFC se hace explícita para no introducir un falso error de unidades.
No usa W/S imperial: ft, kt y lbf aparecen como conversiones de presentación.

C76/C77 (arranque/taxi) intervienen en fuel C108 y no en MTOW C99. Antes de
comparar totales de combustible se debe fijar si se mide masa en rampa o al
soltar frenos. El programa principal usa MTOW al soltar frenos y taxi previo aparte.

Las fórmulas de pista y lapse motor del Excel son métodos empíricos diferentes de
los del programa. Se conservan como resultados comparativos, no se fuerza igualdad.
No hay información suficiente para contrastar CG, trim, estabilidad dinámica,
hipersustentadores o geometría 3D a partir de este libro.

## Validación estadística y aeronaves publicadas

```powershell
python -m validacion.validar_regresion --salida resultados_validacion
python -m validacion.validar_regresion --resultados resultados\resultados.json --salida resultados_validacion
```

Se retira una familia amplia completa y se reajusta la ley con las restantes:
por ejemplo, se retiran todos los A340 juntos, o todos los B747. Se conserva la
agrupación configurada por subfamilia. El informe identifica grupos retenidos,
familias de entrenamiento, coeficientes, rango de masas y extrapolaciones.
No se usa R² de entrenamiento como validación.

Con los datos iniciales: ocho familias, 18 grupos; OEW MAPE por grupo 4,59%,
MAPE con igual peso por familia 4,76%, RMSE 9,80 t. Para longitud: MAPE 5,17%,
RMSE 4,30 m. Estos errores no son intervalos de confianza del MTOW VVIP.

El benchmark 747-8I excluye toda la familia B747. Frente al OEW estándar estimado
por Boeing de 220.128 kg predice 215.775 kg (−1,98%); frente a 76,25 m predice
73,74 m (−3,29%). Esto contrasta esas dos regresiones convencionales; no valida
el interior, los sistemas, el combustible o las prestaciones del concepto VVIP.

El C-17 acredita una configuración existente receptora de reabastecimiento en
vuelo. Su misión militar y arquitectura difieren del conjunto comercial usado
para ajustar. La predicción de longitud difiere aproximadamente +21,3%, por lo
que se etiqueta expresamente fuera del dominio. La ficha USAF consultada no
publica OEW ni capacidad de fuel: esos campos quedan `null` y no se inventan.

`datos/validacion_benchmarks.json` reúne las cifras, configuraciones, URLs y
páginas primarias Boeing/USAF. Los ratings nominales de empuje no son un deck ni
empuje neto instalado. Los ratios opcionales de escala comparan configuraciones
distintas y no generan un estado de aprobado/rechazado.

Origen oficial del ejemplo de Scholz:
https://www.fzt.haw-hamburg.de/pers/Scholz/materialFE/A-C_Preliminary_Sizing.xlsx

Contexto metodológico HAW:
https://www.fzt.haw-hamburg.de/pers/Scholz/HOOU/

Documentación NASA de métodos de pesos:
https://ntrs.nasa.gov/api/citations/20170005851/downloads/20170005851.pdf

Comparación NASA de métodos de predicción de pesos:
https://ntrs.nasa.gov/api/citations/20190000431/downloads/20190000431.pdf

Los resultados guardan hashes de los datos y código relevante; la auditoría Excel
guarda además el hash del libro. Cambiar el conjunto de análogos exige volver a
ejecutar el análisis; los resultados anteriores no se actualizan solos.

Identidad de familias: el auditor distingue A350 de los alias A340-900/1000
conservados en la transcripción FAST, y agrupa códigos ICAO Boeing de variante
en su familia amplia. Se conserva la tabla original y se evita separar B744/B748
como si fueran familias independientes en la validación.
