# Optimizador de perfiles del ala (MK2), complemento de ALAS v1.5.0

Califica perfiles del catálogo UIUC con ALAS y MSES en la raíz, el quiebro y la punta del ala.

## Requisitos

- Windows 10 u 11 de 64 bits.
- ALAS v1.5.0 (probado con `alas_v1.5.0_v2.exe`).
- Python 3.10 o posterior, en el PATH o indicado en el panel de complementos de ALAS. No necesita paquetes.
- MSES, que no se distribuye aquí: cada usuario lo obtiene con su licencia e indica su carpeta en las preferencias de herramientas de ALAS. La carpeta debe contener `mset.exe`, `mses.exe`, `mplot.exe` y `osmapDP.dat`.

## Instalación

1. Descomprimir el zip: ALAS no admite complementos comprimidos.
2. En el panel de complementos de ALAS, pulsar `Install from folder...` y elegir la carpeta `optimizador_perfiles`. También puede copiarse a `%LOCALAPPDATA%\ALAS\addons`.
3. Leer el aviso y confirmar la confianza en el complemento. Es de tipo proceso: se ejecuta con los derechos del usuario. La confianza se pide de nuevo con cada versión.

Windows puede avisar al abrir `OptimizadorPerfilesMK2.exe`, ya que no está firmado.

## Uso rápido

1. La primera vez, acción 3 y `Run`: elegir el JSON del avión, guardado desde ALAS.
2. Acción 0 y `Run`: se abre el optimizador, guiado en 4 pasos (avión, prioridades, perfiles y resultados). En el paso 3 se eligen todos los perfiles o perfiles concretos de una lista con buscador, y se define la malla. El modo Sencillo oculta los ajustes finos y el Avanzado los muestra.
3. Acción 2 y `Run`: la última clasificación aparece como texto en el panel de ALAS.

El optimizador se cierra solo a los 10 min sin uso, salvo que esté calculando.

## Uso

El panel de ALAS muestra las entradas y las salidas. La interfaz gráfica completa se abre en una ventana propia, con Edge o Chrome; sin ellos, en el navegador por defecto. ALAS no permite incrustarla en la suya.

ALAS solo envía a los complementos el preset y 16 variables de geometría. Para un avión propio:

1. Guardarlo en ALAS como JSON.
2. Ejecutar el complemento con acción 3 (`modo`) y elegir ese archivo. Solo hace falta la primera vez y cuando cambie el avión.
3. Ejecutar con la acción 0 o la 1.

Si el avión abierto en ALAS no coincide con el archivo, se avisa en los mensajes y se calcula el del archivo. Sin archivo se usa el preset abierto con sus 16 variables; borrar `avion\avion_propio.json` para volver a este caso.

| Entrada | Significado |
|---|---|
| `modo` | Acción al pulsar `Run`. 0: abre el optimizador. 1: califica sin ventana. 2: muestra la última clasificación. 3: elige el JSON del avión |
| `limite_perfiles` | Perfiles que se califican (acción 1). Hasta 14, los de la lista propia; con más, los elige MK2 |
| `cl_raiz`, `cl_quiebro`, `cl_punta` | Cl objetivo en el plano normal a la flecha |
| `peso_cd`, `peso_onda`, `peso_cm`, `peso_clmax` | Pesos de la calificación |
| `trabajadores` | Procesos de ALAS en paralelo, de 1 a 4 |

Los Cl y los pesos por defecto son los de la MD-1 (capítulo 13 de la memoria) y se ajustan a cada avión. Los espesores admitidos son de 10 a 14 % en raíz y quiebro y de 8 a 12 % en punta.

## Malla y discretización

| Campo | Por defecto | Intervalo |
|---|---|---|
| Nodos de la malla por perfil (`mset_n`) | 141 | 101 a 361 |
| Iteraciones máximas por ángulo (`max_iterations`) | 100 | 20 a 400 |
| Ángulos por sección y semiancho del barrido | 11 y 5° | 3 a 81 y 0.5 a 20° |

Los valores por defecto de la malla son los del archivo del avión. Sensibilidad medida con el RAE 2822 (5 ángulos, ±2°): entre 141 y 361 nodos el Cd al Cl objetivo varía menos de 1 %; con 101 nodos, hasta 4 %, y con 81, hasta 8 % y un punto sin converger, por lo que no se admite. El parámetro `mset_e` no modificó ningún resultado y no se ofrece. Los dos perfiles que fallaron en la campaña de ±5° (CAST 10-2 y SC(2)-1010) dieron resultado con ±2° y 5 ángulos, con 101, 141 y 201 nodos. Si un perfil falla, en Resultados aparece `Repetir fallidos`, que los lleva al paso 3 para calcularlos con otra malla en un caso nuevo. Las notas solo se comparan con la misma malla.

## Salidas y familias

Familias del filtro de la lista: son supercríticos los perfiles con `supercritical` o `SC(2)` en el título del catálogo, más RAE 2822, CAST 10-2, DFVLR R-4, NYU/Grumman K-1, K-2, K-3 y NLR 7301; son simétricos los de curvatura máxima menor que 0.05 % de la cuerda. Todas se someten a los filtros de espesor, curvatura y uso.

Salidas: `perfiles_validos`, `nota_*` y `cd_mejor_*` por sección. Valen 0 si no hay dato (por ejemplo, en las acciones 0 y 3). Los nombres de los perfiles y los cinco mejores de cada sección se dan en los mensajes. El Cl máximo es el mayor convergido, no la pérdida.

Si ALAS no se encuentra, se define la variable de entorno `OPTIMIZADOR_PERFILES_ALAS` con la ruta de su ejecutable.

El complemento se detiene a los 60 min. Para campañas largas se usa la acción 0, que no tiene ese límite. Con 4 procesos, cada perfil requiere aproximadamente 3.6 min: 14 perfiles, 51 min; los 800 elegibles del catálogo, 2 días.

Cada perfil se abandona a los 30 min. Con el equipo cargado, un perfil de convergencia lenta puede agotarlos y no puntuar, y las notas de los demás cambian, ya que se normalizan entre los perfiles válidos. Conviene repetir esos perfiles con `Reanudar un caso`.

La carpeta de trabajo debe tener una ruta corta: si la de un caso supera 260 caracteres, ALAS no arranca.

## Archivos de trabajo

`%LOCALAPPDATA%\OptimizadorPerfilesMK2\`: `config.json`, `config_cribado.json`, `cribado.log`, `avion\avion_propio.json` (el elegido), `avion\diseno_alas.json` (el calculado) y `resultados\<caso>\` (polares por perfil y `ranking.json`). ALAS no se modifica.

## Licencias

`LICENSE` (MIT) y `THIRD_PARTY_NOTICES.txt`, con los textos en `licenses/`. Catálogo de perfiles: UIUC Airfoil Coordinates Database.
