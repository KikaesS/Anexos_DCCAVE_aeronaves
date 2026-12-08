# Resultados y validez de la entrega

|Caso|MTOW código [t]|MTOW PDF [t]|Diferencia [%]|
|---|---:|---:|---:|
|primer_orden|220.330|220.300|0.0138|
|primer_orden_calibrado|310.194|310.200|-0.0020|
|initial_sin_calibrar|296.442|296.800|-0.1208|
|initial_calibrado|369.232|369.500|-0.0724|

294 pruebas automáticas sin fallos, 68 controles históricos, ocho ejecuciones de carga por main y239fórmulas originales del Excel comprobadas. Los archivos originales se conservan.

Las cifras del PDF son referencias posteriores al cálculo. Sus calibraciones se reproducen explícitamente; no se han ajustado nuevos coeficientes para igualarlas.

MD2 usa el mismo avión de369.232t. Con polar/CAS/banco requiere≈512.01t recibidas durante72h, conserva≈58.47t al final y el menor margen tras30min de reserva es≈46.90t, en el primer tramo. Cinco contactos ideales no prueban caudal ni disponibilidad del cisterna. Perder el primero agota el combustible hacia20.18h sin redimensionar.

La verificación integrada del avión fijado consume≈151.89t y conserva≈7.35t con el perfil propuesto. No satisface trim ni el drag adicional de descenso. El modo por componentes con datos heredados da≈563.18t y83.33m e incumple empuje/envergadura. Estos modelos necesitan datos adecuados antes de adoptarlos como diseño.

El banco armonizado con Excel coincide en los balances físicamente admisibles. En los tres casos initial, Loftin con esas entradas produce denominador no positivo; se marca no físico, no se fuerza igualdad. Una coincidencia algebraica no es validación independiente de Raymer.

Consulte COBERTURA_TEMAS.html y PENDIENTES_ZARA.md: deck motor, layout/CG/derivadas, aerofrenos, CFD, estructura de célula, integración de sistemas y certificación siguen pendientes.
