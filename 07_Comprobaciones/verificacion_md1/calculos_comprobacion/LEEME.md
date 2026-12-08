# Comprobación reproducible de la MD-1

Caso de transporte nominal `MD1_ih30`. Las magnitudes de cálculo se guardan en SI salvo las columnas cuyo nombre indica otras unidades.

## Entradas

- `aerodinamica_13.zip` contiene la configuración final, la base de diseño, las geometrías, las salidas aerodinámicas y las tarjetas y resultados estructurales. Se leen solo los miembros necesarios.
- `areas_mojadas.csv` conserva la salida de OpenVSP Comp Geom. Se excluyen las ruedas que figuran como geometría en el modelo. `comp_geom.vspscript` regenera el cálculo a partir de la misma geometría.
- El centrado y la rotación se contrastan con los resultados previos en `sizing_tren_aterrizaje/resultados/md1_final` y `estabilidad/campana_md1_final`.

## Ejecución

Desde esta carpeta, con Python 3.10 o posterior y NumPy en el mismo entorno:

```powershell
python verificar_md1.py
```

AVL se invoca con el ejecutable configurado en la campaña de estabilidad. Si se usa otra instalación, indique su ubicación en la variable `ESTABILIDAD_AVL`. Los archivos AVL existentes se reutilizan solo si coinciden las entradas y órdenes guardadas. Los directorios de resultados de AVL conservan las 16 ejecuciones de perturbación y equilibrio, con sus geometrías y listados.

El argumento `--openvsp` admite la ruta de `vspscript.exe` para regenerar las áreas mojadas con Comp Geom. La opción `--publicar` requiere Matplotlib y actualiza las figuras y las tablas Typst del capítulo 15. Ambos argumentos son opcionales y se pueden combinar.

## Resultados

El archivo `resultados_md1/comprobacion_md1.json` reúne entradas efectivas, hipótesis, resultados, comprobaciones numéricas y SHA-256 de los miembros leídos. Los CSV de la misma carpeta permiten revisar de forma directa las geometrías de mando, el centrado, los barridos de pista y ascenso, la polar de crucero, el balance de misión y el cierre de fuerzas del SOL 101.

- `aero_md1.py` integra la geometría, aplica el modelo semiempírico de hipersustentación y reconstruye la polar. El término inducido viene de VSPAERO, con extensión cuadrática identificada cuando se usa fuera del intervalo nativo. El término parásito procede de las áreas de OpenVSP y de factores de forma e interferencia. El término de onda procede de Korn–Lock.
- `campo_md1.py` calcula la carrera de despegue y las tres ramas decisivas, el aterrizaje desde 50 ft y los gradientes estacionarios. Los barridos son sensibilidades deterministas. La desaceleración es neta y la potencia transitoria de motor se representa mediante fracciones supuestas.
- `mision_md1.py` reintegra el crucero de ALAS con sus series de empuje y TSFC. Después recalcula los tramos de crucero y las reservas con la polar propia. En la reconstrucción de 5 980 nmi se conservan los consumos fuera de crucero de ALAS. Las duraciones son tiempos en vuelo.
- `masas_md1.py` conserva las masas y cambia solo las estaciones longitudinales que discrepan con el CAD. La corrección de centrado se propaga como sensibilidad a las cargas de morro y al margen de rotación trasladado.
- `alabeo_md1.py` usa AVL y deriva una respuesta lineal de alabeo en cuatro reglajes, con dos mallas y perturbación del alerón.
- `estructura_md1.py` integra masas y cargas en el BDF, cierra reacciones con el F06, reintegra la flecha de la viga y comprueba los autovalores del SOL 103. La geometría deformada y el acoplamiento aeroelástico quedan fuera del modelo lineal.

El capítulo 15 documenta los métodos y el capítulo 16 reúne la evidencia y el estado de los requisitos. La interpretación de márgenes depende del reglaje hipersustentador, de la curva de empuje, de la TSFC y del modelo de frenado considerados.
