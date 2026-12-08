# Made in Heaven: código de cálculo

Código, entradas y resultados de referencia de la memoria *Diseño conceptual de un avión presidencial superviviente: Made in Heaven* (DCCAVE, entrega del 9 de diciembre de 2026). Cada anexo de la memoria remite a una carpeta de este repositorio.

El repositorio conserva la estructura de carpetas del proyecto, porque el código construye sus rutas desde la raíz y busca los programas externos en `06_Herramientas/`. En los archivos de configuración y en los registros, las rutas absolutas del equipo de cálculo se han sustituido por el marcador `<RAIZ_PROYECTO>`, que corresponde a la raíz del repositorio.

## Contenido

| Herramienta | Carpeta | Anexo |
|---|---|---|
| Programa de dimensionamiento por el método de Raymer (menú 1.1) | `codigo/Codigo_4_Mejorado_con_menu/` | Guía de uso del programa y tablas de Raymer |
| Dimensionado inicial (capítulo 8) | `02_Codigo/dimensionado_inicial/` | Guía de uso del programa |
| Traductor de OpenVSP a ALAS y modelo paramétrico del 747-8I | `02_Codigo/vsp3_a_alas/`, `07_CAD/ModelosOpenVSP/` | Traductor de OpenVSP a ALAS |
| Complemento de ALAS para la elección de perfiles y optimizador MK2 (Rust) | `09_Aerodinamica/complemento_alas/`, `09_Aerodinamica/optimizacion_perfiles_mk2/`, `02_Codigo/aerodinamica_13/` | Complemento de ALAS |
| Simulaciones de ALAS: casos, configuraciones y bases de datos de diseño | `03_Resultados/ALAS_747_8i/`, `03_Resultados/21112026_ALAS_v1.5_v2/`, `03_Resultados/aerodinamica_13/`, `06_Herramientas/ALAS/` (ruta y aeropuerto) | Simulaciones de ALAS |
| Simulación de OpenFOAM del 747-8I | `aircraft_cfd_drag_simple/` | Simulación de OpenFOAM |
| Comprobaciones de las misiones MD-1 y MD-2, centrado, estabilidad, tren y motor | `verificacion_md1/`, `estabilidad/`, `sizing_tren_aterrizaje/`, `02_Codigo/centrado/`, `02_Codigo/verificacion_md2/`, `02_Codigo/motor/`, `02_Codigo/tren/` | Comprobaciones de las misiones |
| Modelo CAD del interior y vistas | `02_Codigo/cad/`, `02_Codigo/cabina/`, `07_CAD/` | Modelo CAD y vistas |
| Modelo económico | `02_Codigo/economia/`, `10_Economia/` | Modelo económico |
| Figuras, planificación y catálogo de motores | `02_Codigo/figuras/`, `02_Codigo/planificacion/`, `02_Codigo/motores/` | - |
| Pruebas automáticas | `02_Codigo/tests/` y `tests/` de cada programa | - |

Las pruebas que necesitan un programa externo o salidas completas de ALAS que no se incluyen se omiten o fallan al no encontrarlos.

## Requisitos

Python 3.12 con los paquetes de `requirements.txt`:

```
python -m pip install -r requirements.txt
```

No se incluyen y deben instalarse aparte, en `06_Herramientas/` cuando el código los busca allí:

- ALAS v1.5.0 (`06_Herramientas/ALAS/alas_v1.5.0_v2.exe`), MSES y AVL 3.52, para repetir los casos de ALAS y las campañas de perfiles.
- OpenVSP 3.55.0 con su API de Python (`06_Herramientas/OpenVSP-3.55.0/`).
- Blender 5.2, para el modelo CAD y los renders.
- OpenFOAM Foundation 10 y ParaView 6.1, en Linux, para el caso CFD.
- Rust (cadena MSVC), para compilar el optimizador MK2.

## Qué queda fuera

- Programas de terceros: ALAS, MSES, OpenVSP, AVL y el catálogo de perfiles `selig.txt` de ALAS.
- Libros, apuntes, documentos de Boeing y demás PDF con derechos de autor (`fuentes_pdf/` contiene solo los índices).
- Salidas completas de ALAS (unos 10 GB), mallas y campos tridimensionales de OpenFOAM salvo la superficie del caso de referencia.
- Modelos de Blender del interior: incluyen modelos externos y texturas de uso privado. `07_CAD/interior/modelos_externos/LICENCIAS.md` lista el origen y la licencia de cada modelo externo, y `07_CAD/interior/informe_*.json` registra el montaje.
- La memoria (fuentes Typst, figuras y PDF).

## Licencia

El optimizador MK2 se distribuye con licencia MIT (`09_Aerodinamica/optimizacion_perfiles_mk2/LICENSE`). El resto del código no tiene licencia de uso abierta: el repositorio acompaña a la memoria para su evaluación.
