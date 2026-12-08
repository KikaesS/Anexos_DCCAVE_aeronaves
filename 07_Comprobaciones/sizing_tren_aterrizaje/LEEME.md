# Dimensionamiento del tren de aterrizaje

El cálculo principal usa la configuración final de ALAS de la MD‑1 y la memoria DCCAVE actualizada. El [resumen técnico](integracion_alas/MD1_FINAL.md) explica las fuentes, los resultados y qué queda por verificar.

## Ejecutar

Abra **Ejecutar_dimensionamiento.bat** para generar el informe principal y la sensibilidad de aterrizaje. Se necesita Python 3.10 o posterior. Desde PowerShell en esta carpeta puede utilizar los comandos siguientes.

~~~powershell
python -B -X utf8 integrar_md1_final.py
python -B -X utf8 integrar_md1_final.py --clmax-aterrizaje 2.66 --salida resultados/md1_final_clmax_266
python -B -X utf8 verificar.py
~~~

El [informe principal](resultados/md1_final/informe.html) y la [sensibilidad con Cₗmáx 2,66](resultados/md1_final_clmax_266/informe.html) conservan sus JSON, CSV y planta. El estado «cumple» indica que el resultado satisface el límite del modelo. «Revisar» marca un margen insuficiente y «pendiente» una verificación todavía abierta. Para evaluar la entrada ya generada, utilice **sizing.py --caso md1-final**. Los casos **md1** y **747** reproducen los cálculos históricos.

## Configurar otro caso

1. Copie **datos/md1.json** dentro de esta carpeta con un nombre nuevo y modifique su copia. Ejecute **python -B -X utf8 sizing.py --entrada datos/nuevo_caso.json --salida resultados/nuevo_caso**.
2. Introduzca masas en kg, posiciones en m y ángulos en grados. El eje x crece hacia la cola desde la proa, y hacia el ala derecha y z hacia arriba desde el suelo estático. Cada grupo con y positiva genera patas simétricas. Los offsets de ejes y ruedas se introducen respecto del centro de cada pata. La rigidez es relativa. Introduzca los CG extremos por fase y, si dispone de ellos, casos masa–CG correlacionados en **casos_adicionales**.
3. Ajuste el modelo de aproximación **aerodinamica** y las velocidades TAS de toma, RTO o despegue si dispone de ellas. El programa suma la componente de viento de cola para obtener velocidad suelo. Use **momento_rotacion_disponible_nm** si dispone de un momento neto evaluado con las ruedas en tierra.
4. Ajuste **ruedas** y **frenos**. Los índices del catálogo usan las unidades del fabricante. Los cálculos convierten lbf, mph, psi y pulgadas a SI. La selección solo examina las referencias listadas para la familia. Indique los datos térmicos del freno y sus dimensiones, y su energía declarada cuando exista.
5. Actualice **retraccion**, puntos de holgura, longitudes y parámetros de amortiguadores y estructura con CAD o ensayos. Las cajas de bahía se introducen como centro XYZ y dimensiones. Las definidas para patas por pares se espejan respecto del eje. Los obstáculos se introducen mediante esquinas mínimas y máximas.
6. Introduzca un ACR calculado para la geometría y masa evaluadas y el PCR para igual pavimento y subrasante. Introduzca también el límite de presión publicado.
7. **--desplazar-principal DX_M** mueve solidariamente las patas principales con sus bisagras. Las bahías y los puntos de holgura quedan fijos en coordenadas de aeronave. **--explorar MIN MAX PASO** añade un barrido de esta variable al informe base. La salida se escribe dentro de la carpeta del programa.

La memoria histórica editable en Typst se puede regenerar después de ejecutar sus tres casos de referencia. Desde esta carpeta, ejecute **typst compile Memoria_tren_aterrizaje.typ Memoria_tren_aterrizaje.pdf**. Consulte **papers/PROCEDENCIA.txt** para identificar el origen y el uso de cada fuente.

## Cálculos anteriores

Abra [resultados y datos faltantes de la MD-1 con ALAS](integracion_alas/RESULTADOS_Y_DATOS_FALTANTES.md) para consultar aquella integración, sus variantes y sus entradas nativas.


La [revisión con el ZIP de ALAS](integracion_alas/REVISION_ZIP.md) incorpora la implantación detallada, compara cuatro variantes y enlaza el anexo actualizado de cálculo.
