# Modelo simplificado del Boeing 747-8I para OpenFOAM

Documento de contexto para un asistente (ChatGPT u otro) que prepare un caso de OpenFOAM con este modelo. Recoge qué es la geometría, sus valores de referencia y cómo mallarla sin errores. Los datos de las secciones 2 y 3 se han medido sobre el propio modelo y el resto procede de las referencias citadas.

## 1. Archivos de la carpeta

| Archivo | Contenido |
|---|---|
| `B-747-8i_cfd_simple.stp` | Geometría maestra. STEP AP214, un único `MANIFOLD_SOLID_BREP` con un `CLOSED_SHELL` (574 caras NURBS). Unidades: metros. |
| `B-747-8i_cfd_simple.stl` | Superficie triangulada lista para `snappyHexMesh`. STL binario, metros, 132 664 triángulos, estanca (cada arista la comparten dos triángulos), normales hacia fuera (volumen encerrado positivo, 2802 m³). |
| `B-747-8i_cfd_simple.vsp3` | Modelo OpenVSP 3.55 del que sale el STEP. Solo para regenerar. |
| `perfiles/` | Perfiles del ala usados en el modelo. |

Regeneración desde `02_Traductor_OpenVSP_ALAS/ModelosOpenVSP`:

```bash
python exportar_step_cfd.py      # .vsp3 -> .stp (requiere la API de OpenVSP 3.55)
python step_a_stl.py             # .stp -> .stl (requiere gmsh)
```

`step_a_stl.py` admite un tercer argumento con el tamaño máximo de triángulo en metros (0.6 por defecto). Si se usa otra herramienta (FreeCAD, Salome, gmsh por GUI), el STEP debe importarse en metros: OpenCASCADE convierte por defecto a milímetros y el modelo queda 1000 veces mayor.

## 2. Geometría

### 2.1 Sistema de referencia

| Eje | Sentido | Origen |
|---|---|---|
| x | Hacia atrás (de morro a cola) | Punta del morro |
| y | Hacia el ala derecha | Plano de simetría |
| z | Hacia arriba | Suelo, con el avión en actitud estática en tierra |

Consecuencias para OpenFOAM:

- La corriente libre de crucero va en +x. Con ángulo de ataque α: U∞ = V·(cos α, 0, sin α), ya que el avión vuela en −x y el aire llega por el morro.
- El ángulo de ataque se mide respecto al eje x del modelo, que corresponde a la actitud estática en tierra de la figura 2.3.2 del ACAP [1], no a la línea de referencia del fuselaje. Para referirlo a la línea de referencia del fuselaje hay que corregirlo con la actitud estática.
- z = 0 es el suelo de la actitud en tierra, no un plano del avión. En vuelo libre no se debe poner una pared en z = 0.
- El modelo es simétrico respecto a y = 0, por lo que admite un semimodelo (apartado 4.4).

### 2.2 Dimensiones

| Magnitud | Valor |
|---|---|
| Longitud total, x (m) | 0 a 76.18 |
| Envergadura, y (m) | −34.20 a 34.20 (68.41) |
| Altura, z (m) | 0.96 a 19.18 |
| Área mojada (m²) | 3081 |
| Volumen encerrado (m³) | 2831 |
| Área frontal proyectada, plano yz (m²) | 162 |
| Área en planta proyectada, plano xy (m²) | 1081 |

### 2.3 Componentes

Fuselaje con joroba, carenado ala-fuselaje, ala, estabilizador horizontal, deriva, dos pilones por semiala y dos góndolas por semiala. Todos forman una sola superficie cerrada: las intersecciones entre componentes ya están recortadas y no hay superficies interiores ni solapes.

Perfiles: NASA SC(2)-0712 en la raíz, SC(2)-0710 en el quiebro (y = 14.08 m) y mezcla de SC(2)-0610 y SC(2)-0606 en la punta [2]. La cola usa NACA 0010 y el estabilizador tiene −2.0° de calado.

### 2.4 Simplificaciones respecto al avión real

| Elemento | Tratamiento en el modelo | Efecto en CFD |
|---|---|---|
| Tren de aterrizaje | Eliminado, fuselaje cerrado sin pozos | Configuración limpia de crucero |
| Góndolas | Cuerpos de revolución macizos: radio exterior del capó, toma cerrada con casquete elíptico y cola elíptica que acaba en punta | Sin flujo interno ni chorro. La resistencia y la interferencia de las góndolas no son representativas, salvo por su forma exterior |
| Carenados de los raíles de flap | Eliminados | Ligera subestimación de la resistencia |
| Pilones | Sección de rectángulo redondeado | Forma aproximada |
| Flaps, slats, alerones | Retraídos, sin huecos | Solo crucero |
| Superficies de control, antenas, juntas | No modeladas | Superficie lisa |

Precisión geométrica: los contornos del fuselaje se apartan como máximo 5.5 cm del modelo de partida y la planta del ala 3 cm.

### 2.5 Detalles que condicionan la malla

- Borde de salida romo: los perfiles SC(2) tienen espesor finito en el borde de salida, de un 0.6 % de la cuerda (unos 10 cm en la raíz y 5 mm en la punta). Esa cara plana tiene que capturarse con dos o tres celdas como mínimo, o `snappyHexMesh` la redondea.
- Puntas de ala, estabilizador y deriva cerradas con tapa plana: son aristas vivas.
- Cola de las góndolas y extremo del cono de cola del fuselaje en punta: hay que refinar ahí para que no aparezcan celdas degeneradas.
- Uniones ala-fuselaje, ala-pilón y pilón-góndola: aristas cóncavas donde suelen fallar las capas límite.

## 3. Valores de referencia para los coeficientes

Calculados sobre la planta del ala del modelo, prolongada hasta el plano de simetría:

| Magnitud | Valor |
|---|---|
| Superficie de referencia, S_ref (m²) | 573.2 (modelo completo); 286.6 (semimodelo) |
| Cuerda media aerodinámica, c̄ (m) | 10.31 |
| Envergadura, b (m) | 68.41 |
| Borde de ataque de la c̄, x (m) | 32.83 |
| Posición de la c̄ en envergadura, y (m) | 12.39 |
| Centro de momentos al 25 % de la c̄, (x, y, z) (m) | (35.41, 0, 4.66) |

La superficie de referencia oficial de Boeing puede diferir de esta. Si la memoria del proyecto define otra S_ref, debe usarse la de la memoria y declararse.

Condición de crucero de la misión MD-1 del proyecto: M 0.85 a FL350 (10 668 m). Atmósfera estándar [3]:

| Magnitud | Valor |
|---|---|
| Temperatura, T (K) | 218.8 |
| Presión, p (Pa) | 23 842 |
| Densidad, ρ (kg/m³) | 0.3796 |
| Velocidad del sonido, a (m/s) | 296.5 |
| Velocidad, V (m/s) | 252.0 |
| Viscosidad dinámica (Sutherland), μ (Pa·s) | 1.43 · 10⁻⁵ |
| Reynolds basado en c̄ | 6.9 · 10⁷ |

## 4. Flujo de trabajo recomendado en OpenFOAM

Lo que sigue es un punto de partida razonable. El tamaño de dominio y los niveles de refinamiento deben confirmarse con un estudio de sensibilidad de malla.

### 4.1 Preparación de la superficie

1. Copiar `B-747-8i_cfd_simple.stl` a `constant/triSurface/` (en OpenFOAM v11 y posteriores, de la Foundation, la ruta es `constant/geometry/`).
2. Comprobar la superficie:

   ```bash
   surfaceCheck constant/triSurface/B-747-8i_cfd_simple.stl
   ```

   Debe indicar superficie cerrada, sin aristas abiertas ni triángulos ilegales. No hay que escalarla con `surfaceTransformPoints`: ya está en metros.
3. Extraer las aristas vivas con `surfaceFeatureExtract` (ESI, `system/surfaceFeatureExtractDict`) o `surfaceFeatures` (Foundation, `system/surfaceFeaturesDict`). Usar `includedAngle 150`, que captura bordes de salida, puntas planas y uniones.

### 4.2 Dominio de fondo (`blockMesh`)

Longitud característica: L = 76 m. Caja de partida:

| Límite | Valor |
|---|---|
| x (m) | −400 a 1200 |
| y (m) | −500 a 500 (modelo completo) o 0 a 500 (semimodelo) |
| z (m) | −500 a 500 |

Hay que usar celdas de fondo cúbicas (todas las aristas iguales, unos 16 a 20 m) para que el refinamiento de `snappyHexMesh` sea isótropo.

Condiciones de contorno: `freestream` / `freestreamPressure`, o `inletOutlet` según el solver, en las caras exteriores. Si se trabaja con semimodelo, `symmetryPlane` en y = 0.

### 4.3 `snappyHexMesh`

Esqueleto de `system/snappyHexMeshDict` (sintaxis ESI [5]; en la Foundation cambian algunas palabras clave):

```c++
geometry
{
    avion
    {
        type triSurfaceMesh;
        file "B-747-8i_cfd_simple.stl";
    }
    estela      // caja de refinamiento de la estela
    {
        type searchableBox;
        min (-10 -40 -5);
        max (160  40 25);
    }
}

castellatedMeshControls
{
    maxGlobalCells   20000000;
    nCellsBetweenLevels 3;
    features ( { file "B-747-8i_cfd_simple.eMesh"; level 8; } );
    refinementSurfaces
    {
        avion { level (6 7); patchInfo { type wall; } }
    }
    resolveFeatureAngle 30;
    refinementRegions
    {
        estela { mode inside; levels ((1e15 4)); }
    }
    locationInMesh (-50 5 5);   // fuera del avión y dentro del dominio
    allowFreeStandingZoneFaces true;
}

snapControls
{
    nSmoothPatch 3;
    tolerance 2.0;
    nSolveIter 100;
    nRelaxIter 5;
    nFeatureSnapIter 10;
    implicitFeatureSnap false;
    explicitFeatureSnap true;
}

addLayersControls
{
    relativeSizes true;
    layers { avion { nSurfaceLayers 5; } }
    expansionRatio 1.2;
    finalLayerThickness 0.4;
    minThickness 0.1;
    featureAngle 130;
    nGrow 0;
}
```

Con celdas de fondo de unos 16 m, el nivel 6 da 0.25 m sobre la superficie y el nivel 8 da 6 cm en las aristas. Para resolver el borde de salida romo cerca de la punta (5 mm) haría falta un nivel mayor en esa zona, por ejemplo una `refinementRegions` de tipo `distance` alrededor de los bordes de salida.

Comprobación final:

```bash
checkMesh -allGeometry -allTopology
```

La malla no debe tener celdas con no ortogonalidad superior a 70°, asimetría superior a 4 ni volumen negativo.

### 4.4 Semimodelo

El modelo es simétrico respecto a y = 0. Basta con fijar el límite del `blockMesh` en y = 0 con `symmetryPlane`: `snappyHexMesh` recorta el STL por ese plano sin necesidad de partirlo. En ese caso S_ref = 286.6 m² en `forceCoeffs`, y las fuerzas laterales y los momentos de balance y guiñada no tienen sentido.

### 4.5 Solver y modelo de turbulencia

| Caso | Solver | Comentario |
|---|---|---|
| Crucero, M 0.85 (transónico, compresible) | `rhoSimpleFoam` con `transonic yes` | Estacionario. Termofísica de gas perfecto con Sutherland |
| Validación a baja velocidad (M < 0.3) | `simpleFoam` | Incompresible, U y ν cinemática |
| Choques con resolución temporal | `rhoCentralFoam` | Transitorio, más caro |

Modelo de turbulencia: k-ω SST [4] con funciones de pared (`nutkWallFunction`, `kqRWallFunction`, `omegaWallFunction`), apuntando a y⁺ ≈ 30 a 100. Para integrar hasta la pared (y⁺ ≈ 1) a Re = 6.9 · 10⁷, la primera celda queda del orden de micrómetros, inviable con `snappyHexMesh` en este tamaño de modelo.

### 4.6 Coeficientes (`forceCoeffs`)

```c++
coeffs
{
    type        forceCoeffs;
    libs        (forces);
    patches     (avion);
    rho         rhoInf;      // usar rho si el solver es compresible
    rhoInf      0.3796;
    magUInf     252.0;
    lRef        10.31;
    Aref        573.2;       // 286.6 en semimodelo
    CofR        (35.41 0 4.66);
    liftDir     (-0.0349 0 0.9994);  // ejemplo para α = 2°: (−sin α, 0, cos α)
    dragDir     ( 0.9994 0 0.0349);  // (cos α, 0, sin α)
    pitchAxis   (0 1 0);
}
```

Con el sistema del modelo (x hacia atrás, y a la derecha, z arriba, triedro directo), un momento positivo en torno a +y levanta el morro (encabrita). Es el mismo signo que el convenio aeronáutico habitual de Cm.

## 5. Errores frecuentes que deben evitarse

- Importar el STEP en milímetros: hay que comprobar que la envergadura es 68.41 y no 68 410.
- Escalar el STL: ya está en metros.
- Poner `locationInMesh` dentro del avión o justo en y = 0 en un semimodelo: debe quedar fuera del sólido y sin coincidir con una cara de la malla de fondo.
- Interpretar la resistencia de las góndolas como la real: son cuerpos macizos sin flujo interno.
- Tomar z = 0 como plano de suelo en vuelo: es la referencia de la actitud en tierra.

## 6. Instrucciones para el asistente

- La geometría ya es válida y estanca: no hay que proponer reparaciones del STL salvo que `surfaceCheck` indique lo contrario.
- Hay que usar los valores de referencia del apartado 3 y respetar el sistema de ejes del apartado 2.1.
- Cualquier valor que no figure en este documento (S_ref oficial, actitud estática, empuje) debe preguntarse, no suponerse.
- Las respuestas deben indicar la versión de OpenFOAM (ESI v2xxx o Foundation vNN), porque los nombres de las utilidades y algunas palabras clave cambian.

## Referencias

[1] Boeing Commercial Airplanes, "747-8 Airplane Characteristics for Airport Planning", D6-58326-3, rev. E.

[2] C. D. Harris, "NASA Supercritical Airfoils: A Matrix of Family-Related Airfoils", NASA TP-2969, 1990.

[3] NOAA, NASA y USAF, "U.S. Standard Atmosphere, 1976", NOAA-S/T 76-1562, Washington D.C., 1976.

[4] F. R. Menter, "Two-equation eddy-viscosity turbulence models for engineering applications", AIAA Journal, vol. 32, n.º 8, pp. 1598-1605, 1994.

[5] OpenCFD Ltd., "OpenFOAM User Guide". Disponible: https://www.openfoam.com/documentation/user-guide
