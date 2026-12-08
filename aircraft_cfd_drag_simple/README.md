# Boeing 747-8I simplificado en OpenFOAM

Esta copia de `aircraft_cfd_drag` usa el STL de la carpeta `CFD`. Los archivos de entrada del CAD y su documento se conservan en `geometries/` y `INSTRUCCIONES_OpenFOAM.md`. El cálculo se ejecuta en OpenFOAM Foundation 10.

## Cálculo de crucero

En un terminal de Ubuntu, desde la carpeta del proyecto de la máquina virtual:

```bash
cd ~/aircraft_cfd_drag_simple
bash aircraft_cfd_run.sh mi_crucero --mesh media_cfd --alpha 2 --pressure-mode compressible --processes 3 --iterations 360 --confirm 40
```

La primera ejecución verifica el STL, genera la caja, extrae aristas, recorta el dominio en `y=0`, ajusta la malla a la pared, intenta extruir cinco capas y pasa `checkMesh`. Tras el cálculo escribe los registros, las cargas y los coeficientes, reconstruye el último campo y ejecuta el control de convergencia. El segundo caso conserva un arranque desde el campo reconstruido y comprueba la continuidad con el anterior. Usa un nombre nuevo por ejecución.

- `--strict` exige que el chequeo ampliado termine en `Mesh OK`. El modo de diagnóstico conserva avisos de concavidad y pesos de interpolación bajos cuando el chequeo estándar y los límites de calidad del encargo se cumplen.
- `--mesh-only` permite inspeccionar la malla antes de resolver. `--no-view` ejecuta el flujo de trabajo sin lanzar ParaView.
- `--pressure-mode compressible` es el ajuste por defecto y usa `rhoSimpleFoam` con `transonic no`, gas perfecto y el Mach de entrada solicitado. `--pressure-mode transonic` permite reproducir el ajuste del documento que mostró inestabilidad en las pruebas.
- `gruesa_cfd` usa niveles de superficie 5–6, aristas 7 y estela 3. `media_cfd` aplica 6–7, 8 y 4. `fina_cfd` permite un estudio posterior con más memoria.
- `dominio_ampliado` conserva el refinamiento local de `gruesa_cfd` y desplaza los límites de la caja. Los dos dominios mantienen celdas de fondo cúbicas de 20 m.

El caso usa Mach 0,85, FL350, flujo libre de ISA y α=2° respecto al eje del STL. La configuración tiene `rhoSimpleFoam`, gas perfecto, viscosidad de Sutherland y k-ω SST con funciones de pared. La opción `--pressure-mode transonic` reproduce la formulación inicial del documento. `Aref` vale 286,6 m² para el semimodelo y 573,2 m² para la aeronave equivalente. Las fuerzas longitudinales y el momento de cabeceo del caso simétrico se duplican al reconstruir las cargas dimensionales. Los coeficientes se conservan. La masa de 350 t se usa únicamente para calcular el CL de referencia de vuelo nivelado.

## Ver un cálculo existente

```bash
bash ver_simulacion.sh crucero_gruesa_compresible_a2 25 Ma
bash ver_simulacion.sh crucero_gruesa_compresible_a2 31 U
bash ver_simulacion.sh crucero_gruesa_compresible_a2 25 p
```

Las vistas muestran la caja fluida, el detalle de la malla y el campo en el mismo corte. Para cambiar de estación, selecciona **Corte editable en Y**, modifica **Origin → Y** y pulsa **Apply**. También puedes colorear por temperatura `T`, densidad `rho`, energía cinética turbulenta `k` u `omega` si esos campos están guardados. En Windows puedes abrir `aircraft.foam` con ParaView, pulsar **Apply** y seleccionar el último tiempo reconstruido.

En la copia de Windows, `results/crucero_gruesa_compresible_a2/vista_malla_mach.pvsm` abre directamente la vista guardada con la iteración 480. El archivo `malla_mach_y25.png` muestra el resultado sin arrancar ParaView.

## Comprobaciones

`results/` conserva la evolución, residuales, balance de masa, cargas de presión y viscosas, aceptación por dos ventanas de 100 iteraciones y comparación de polares a la misma sustentación dimensional. Los campos auxiliares se pueden regenerar con ParaView 6.1 y sus scripts Python.

```bash
pvpython scripts/inspect_fields.py runs/NOMBRE --output results/NOMBRE/field_stats.json
pvpython scripts/layer_report.py runs/NOMBRE --output results/NOMBRE/layers
pvpython scripts/wing_sections.py runs/NOMBRE --output results/NOMBRE/wing_cp.csv
pvpython scripts/export_fields.py runs/NOMBRE results/NOMBRE/fields --stations 12 25 31 --streamlines
pvpython scripts/region_loads.py runs/NOMBRE --components geometries/components --output results/NOMBRE/regions
pvpython scripts/check_compression.py runs/NOMBRE --output results/NOMBRE/compression
```

Los cortes de (C_p) de 25, 28 y 31 m atraviesan solo el ala. El reflejo de la pared en ParaView sirve para visualizar el avión completo. Las cargas equivalentes proceden del cálculo en el semidominio.

Para contrastar la sensibilidad, usa como primer argumento la malla gruesa y compara resultados de la misma incidencia, Mach y geometría. El programa identifica diferencias de iteración y de convergencia.

```bash
python3 scripts/compare_cases.py runs/GRUESA runs/MEDIA runs/DOMINIO --results results --at 300
```

## Adaptar la configuración

Para cambiar la geometría, añade otro JSON en `configs/aircraft/` con un STL en metros, sus límites, área, cuerda y centro de momentos. Crea un perfil de malla coherente con esos límites y con el origen de la geometría. Para cambiar Mach, altitud o masa de referencia, crea una condición en `configs/flight_conditions/`. La preparación calcula las propiedades ISA y las direcciones de fuerza a partir de esos datos.

```bash
python3 scripts/prepare_case.py --aircraft NUEVA --condition CONDICION --mesh PERFIL --processes 3 --output runs/caso_nuevo
bash scripts/run_case.sh runs/caso_nuevo 3 screening
python3 scripts/analyze.py runs/caso_nuevo --output results/caso_nuevo
```
