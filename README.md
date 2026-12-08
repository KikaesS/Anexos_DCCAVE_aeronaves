# Made in Heaven: código de cálculo

Código, entradas y resultados de referencia de la memoria *Diseño conceptual de un avión presidencial superviviente: Made in Heaven* (DCCAVE, entrega del 9 de diciembre de 2026). Cada carpeta numerada corresponde a un anexo de la memoria y reúne su código, sus datos y sus resultados.

| Carpeta | Contenido | Anexo |
|---|---|---|
| `00_Comun/` | Estilo de las figuras, figuras generales (CONOPS, ruta, carga de pago-alcance), planificación y catálogo de motores | - |
| `01_Programa_Raymer/` | Programa de dimensionamiento por el método de Raymer (menú 1.1), ejemplo de la guía y dimensionado inicial del capítulo 8 | A.4 y A.5 |
| `02_Traductor_OpenVSP_ALAS/` | Traductor de OpenVSP a ALAS y modelo paramétrico del 747-8I en OpenVSP | A.6 |
| `03_Simulaciones_ALAS/` | Casos de ALAS, configuraciones, bases de datos de diseño y programas de extracción de resultados | A.7 |
| `04_Modelo_CAD/` | Scripts de Blender del modelo CAD y de las vistas, informes de montaje y licencias de los modelos externos | A.8 |
| `05_Complemento_perfiles/` | Complemento de ALAS para la elección de perfiles y optimizador MK2 (Rust) | A.9 |
| `06_OpenFOAM/` | Caso de OpenFOAM del 747-8I en crucero | A.10 |
| `07_Comprobaciones/` | Verificación de las misiones MD-1 y MD-2, centrado, motor, tren de aterrizaje y estabilidad | A.11 |
| `08_Economia/` | Modelo económico: código, libro de Excel y resultados | A.12 |
| `Herramientas_externas/` | Ubicación de los programas de terceros (no incluidos), con la ruta y el aeropuerto de la MD-1 para ALAS | - |

Dentro de cada anexo, `codigo/` contiene los paquetes de Python y sus pruebas (`codigo/tests/`), y `resultados/`, las salidas de referencia. Los programas que tienen estructura propia (el programa de Raymer, la estabilidad, el tren, la verificación de la MD-1, el caso de OpenFOAM y el optimizador MK2) conservan su carpeta original.

Los programas se escribieron en una carpeta de trabajo con otra estructura. `_rutas_repositorio.py` traduce las rutas de esa estructura (`02_Codigo/`, `03_Resultados/`, `07_CAD/`...) a las carpetas de este repositorio, por lo que los programas se ejecutan desde la raíz sin cambios. En los archivos de configuración y en los registros, las rutas absolutas del equipo de cálculo se han sustituido por el marcador `<RAIZ_PROYECTO>`.

## Requisitos

Python 3.12 con los paquetes de `requirements.txt`:

```
python -m pip install -r requirements.txt
```

No se incluyen y deben instalarse aparte, en `Herramientas_externas/` cuando el código los busca allí:

- ALAS v1.5.0 (`Herramientas_externas/ALAS/alas_v1.5.0_v2.exe`), MSES y AVL 3.52, para repetir los casos de ALAS y las campañas de perfiles.
- OpenVSP 3.55.0 con su API de Python (`Herramientas_externas/OpenVSP-3.55.0/`).
- Blender 5.2, para el modelo CAD y las vistas.
- OpenFOAM Foundation 10 y ParaView 6.1, en Linux, para el caso CFD.
- Rust (cadena MSVC), para compilar el optimizador MK2.

## Pruebas

```
python -m pytest 00_Comun/codigo/tests 01_Programa_Raymer/codigo/tests 02_Traductor_OpenVSP_ALAS/codigo/tests 03_Simulaciones_ALAS/codigo/tests 04_Modelo_CAD/codigo/tests 05_Complemento_perfiles/codigo/tests 07_Comprobaciones/codigo/tests 08_Economia/codigo/tests
```

Las pruebas que necesitan un programa externo, los modelos de Blender o salidas completas de ALAS que no se incluyen se omiten o fallan al no encontrarlos. El programa de Raymer, la estabilidad y el tren tienen sus propias pruebas en su carpeta.

## Qué queda fuera

- Programas de terceros: ALAS, MSES, OpenVSP, AVL y el catálogo de perfiles `selig.txt` de ALAS.
- Libros, apuntes, documentos de Boeing y demás PDF con derechos de autor (`fuentes_pdf/` del programa de Raymer contiene solo los índices).
- Salidas completas de ALAS (unos 10 GB), mallas y campos tridimensionales de OpenFOAM salvo la superficie del caso de referencia.
- Modelos de Blender del interior: incluyen modelos externos y texturas de uso privado. `04_Modelo_CAD/modelos/interior/modelos_externos/LICENCIAS.md` lista el origen y la licencia de cada modelo externo.
- La memoria (fuentes Typst, figuras y PDF).

## Licencia

El optimizador MK2 se distribuye con licencia MIT (`05_Complemento_perfiles/optimizacion_perfiles_mk2/LICENSE`). El resto del código no tiene licencia de uso abierta: el repositorio acompaña a la memoria para su evaluación.
