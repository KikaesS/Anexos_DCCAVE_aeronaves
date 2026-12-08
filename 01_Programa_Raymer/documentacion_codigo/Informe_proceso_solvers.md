# Auditoría del proceso de cálculo de los tres solvers

**Instalación examinada:** `C:\Users\<usuario>\Desktop\Memoria_AAFR_redactar\codigo\Codigo_4_Mejorado_con_menu`. **Fecha:** 21 de octubre de 2026. Esta auditoría describe el comportamiento que ejecuta esa instalación y lo contrasta con controles independientes. No modifica el código ni las fuentes. La localización de funciones indicada al final permite volver desde cada explicación a su implementación.

## 1. Resultado principal de la revisión

Las tres etapas ejecutan modelos físicos diferentes: primer orden es un balance global Raymer con Breguet; initial sizing añade el CL real, el prelayout y un matching preliminar; integrado resuelve la misión por tramos y contrasta actuaciones, motor, tanques y control. No son tres nombres del mismo cálculo ni tres algoritmos intercambiables para obtener una misma masa.

Los controles realizados reproducen las operaciones centrales de cada etapa: 20 controles de primer orden, 16 controles nominales de initial sizing y 20 controles de integrado, todos superados. El catálogo histórico contiene 40 métodos de edición 6 y 9 de edición 7; 68 controles algebraicos del catálogo también resultaron correctos. Estos recuentos se refieren a controles específicos de esta auditoría, no a toda la batería de pruebas de la aplicación.

**Existe una incompatibilidad confirmada y todavía no corregida:** en initial sizing, combinar un motor de empuje fijo con la aplicación automática del punto A —mínimo T/W— o B —máximo W/S— puede hacer que el resumen de empuje use el T/W requerido del candidato mientras la geometría conserva el empuje del motor fijado. Debe utilizarse el punto C —motor fijo— o Manual al conservar un motor real. La tabla del apartado 6 cuantifica este hallazgo. Que el balance converja no elimina esta incompatibilidad.

## 2. Qué significa elegir un solver

| Elección | Qué cambia realmente | Qué no debe interpretarse |
|---|---|---|
| `first_order` | Ley global de vacío, fracciones de misión y Breguet con L/D inicial | No verifica el vuelo ni dimensiona un motor por actuaciones |
| `initial_sizing` | Polar al CL real, geometría y masas realimentadas, matching y punto de diseño opcional | No simula el perfil temporal de la misión |
| `integrado` | Trayectoria, combustible, empuje, geometría y comprobaciones acopladas | No es un cálculo de certificación ni un optimizador global |
| `candidato_objetivo`, `objetivo_y_vecinos`, `malla_completa` | Número y orden de cargas alares que estudia el integrado | No son distintas ecuaciones aerodinámicas ni distintas ediciones de Raymer |

El despachador examina primero `analisis.etapa`. Si la etapa es integrada y `version_modelo` empieza por `5`, llama al motor `integrado5`. Versiones heredadas pueden pasar por `motor_calculo/integrado.py` o por el cierre legado de `solver.py`; por eso el nombre de la carpeta no basta para identificar el motor efectivo. Los casos actuales auditados utilizan las rutas modernas indicadas en este informe.

## 3. Preparación y prioridad de las entradas

### 3.1 Secuencia común antes del cálculo

1. Se copia el JSON del caso para no alterar las entradas originales durante el cierre.
2. Se leen `datos/tablas.json`, `datos/analogos.csv`, la misión por tramos, las zonas de cabina y el reparto de vacío.
3. Si se ha definido un CSV de carga, su suma sustituye `payload_kg`; su distribución longitudinal también determina la posición nominal de esa carga.
4. Si existe un inventario VVIP, sus partidas sustituyen los incrementos numéricos de interior, sistemas y redundancia del JSON.
5. Si la misión contiene contactos, se incorpora la masa declarada del sistema receptor una sola vez. El modelo no añade la masa del cisterna al receptor.
6. Se carga el modelo auxiliar de componentes cuando corresponde a masas por componentes o a aerodinámica por buildup.
7. Se leen las opciones de estimación. Los selectores estáticos se resuelven en la carga; los que dependen de masa o geometría se evalúan posteriormente durante las iteraciones.
8. El catálogo de consumo de motor, si se ha activado explícitamente, se aplica después de los selectores Raymer y prevalece sobre ellos. Se escala la forma del mapa para pasar por el punto de consumo elegido; ello no crea un deck real de motor.
9. Se preparan las convenciones de alcance y se validan las combinaciones de etapa, misión y métodos.

### 3.2 Qué valor usa al existir Caso y Parámetros

La configuración base de Caso es el conjunto de datos de partida. Parámetros contiene el selector de procedencia de una magnitud: `modelo_actual`, `manual` o `historico`. No deben sumarse ambas entradas. En modo Manual se utiliza el valor del selector; en Histórico se sustituye por el resultado de la correlación; en Modelo actual conserva el procedimiento del modelo, que puede ser buildup y no el número CD0 visible en Caso.

La elección global de estrategia aerodinámica también puede reconstruir selectores para evitar que varias rutas incompatibles se apliquen a la vez. Por ejemplo, imponer CD0 manualmente hace innecesario calcularlo otra vez como Cfe·Swet/S. La traza `estrategia_resuelta` conserva las elecciones sustituidas o ignoradas.

En verificación de aeronave fija prevalecen MTOW, S, b y longitud conocidos. El AR pasa a ser b²/S. Los selectores de esas dimensiones se identifican como ignorados, no como regresiones exitosas. La tripulación se separa de We y se añade una sola vez; comparar We con un OEW comercial exige armonizar esas partidas.

## 4. Primer orden: proceso físico y numérico

### 4.1 Alcance del método

Es una estimación global previa al layout. No acepta reabastecimiento ni sustituciones parciales de masas por componentes. Fuerza una ruta aerodinámica inicial coherente, `raymer_first_order`, aun si la estrategia aerodinámica recibida era otra; esta circunstancia queda registrada. Requiere las estimaciones activas.

### 4.2 Aerodinámica de referencia

Se seleccionan AR, Swet/S, Cfe, KLD o sus alternativas manuales. Las identidades centrales son:

\[
C_{D0}=C_{fe}\frac{S_{wet}}{S},\qquad
(L/D)_{max}=K_{LD}\sqrt{\frac{AR}{S_{wet}/S}}.
\]

Si CD0 o L/D máximo son manuales, se conserva esa alternativa. A continuación se fuerza coherencia con la polar parabólica:

\[
C_D=C_{D0}+K C_L^2,\quad
K=\frac{1}{4C_{D0}(L/D)_{max}^2},\quad
e=\frac{1}{\pi AR K}.
\]

En esta ruta e es una **inferencia algebraica**, no una segunda regresión Oswald independiente. Un valor e fuera del dominio admisible se rechaza; no se recorta para lograr una solución. Cuando se aporta Swet/S desde geometría, esta etapa congela la razón del layout recibido; no genera una nueva geometría en cada iteración.

La velocidad es la entrada explícita o Mach·a(altura ISA). El valor nominal de crucero es `0,866·(L/D)max`, modificable mediante su factor explícito. Es una hipótesis de primera estimación; no calcula el CL del ala a una altura y carga alar prescritas.

### 4.3 Misión simplificada y combustible

Para crucero y espera se aplican las fracciones Breguet, con cT normalizada en h⁻¹:

\[
f_{cr}=\exp\left[-\frac{Rc_T}{3600V(L/D)_{cr}}\right],\qquad
f_{esp}=\exp\left[-\frac{t c_{T,esp}}{3600(L/D)_{esp}}\right].
\]

R se introduce en metros, V en m/s y t en segundos. Las fracciones start, ascenso, descenso y aterrizaje se multiplican con las de vuelo. En edición 6 hay valores históricos de clase para las fases documentadas; en edición 7 las fases cuya tabla no está disponible exigen datos manuales explícitos. No se completa la edición 7 con cifras de edición 6 sin declararlo.

La política de reservas puede ser explícita, factor 1,06 o sin reservas. En modo automático se prefieren reservas explícitas si existen. La contingencia se aplica al consumo del viaje nominal al destino, excluyendo alternativo, espera y reserva por tiempo. La reserva absoluta en kg se añade al combustible cargado. El factor 1,06 es una alternativa y no se admite simultáneamente otro multiplicador de combustible. El taxi del integrado no se añade de nuevo sobre la fracción histórica start.

### 4.4 Cierre de masa

Sea m la masa de diseño, fe la fracción We/m después del factor tecnológico, P el payload, C la tripulación, Δ las masas VVIP adicionales, Fabs la reserva absoluta y r el margen de integración definido sobre el OEW final. La formulación usada es:

\[
OEW=\frac{m f_e+C+\Delta}{1-r},\qquad
m_{objetivo}=\frac{P+(C+\Delta)/(1-r)+F_{abs}}
 {1-f_e/(1-r)-f_f}.
\]

La fracción fe puede cambiar con m por la ley Raymer. Si We es una masa manual, el numerador se forma directamente con We, tripulación y deltas, y el denominador pasa a `1−ff`. El cierre usa relajación:

\[
m_{n+1}=m_n+\lambda(m_{objetivo}-m_n).
\]

Finaliza cuando el residuo relativo es menor que la tolerancia configurada. Denominadores no admisibles, masas no finitas y falta de convergencia generan error. En motor fijo, T/W se actualiza como Tinstalado/(m·g); el motor no aumenta de rating para cerrar la masa.

### 4.5 Qué devuelve

MTOW conceptual, We, OEW, combustible, S=m·g/(W/S), b=√(AR·S), empuje de referencia y trazas de fórmulas. T/W y W/S siguen siendo elecciones iniciales: esta etapa no acredita que las alas, motores o tanques permitan la misión.

### 4.6 Controles y resultados

Para PDF2 básico se obtuvo m=71.953,061652 kg, combustible=17.724,454925 kg y S=119,921769 m². Para PDF2 con vacío refinado se obtuvo m=78.173,142383 kg, combustible=19.505,285300 kg y S=130,288571 m². El L/D máximo fue 19,503739 y el L/D de crucero inicial 16,890238 en ambos. La diferencia entre ambas masas procede de la ley de vacío y las opciones de caso; no significa que una tabla más reciente deba reproducir el mismo resultado que la anterior.

Los 20 controles de `primer_orden/comprobaciones_independientes.json` incluyen balances por bisección independiente, identidades aerodinámicas y rechazo de combinaciones incompatibles. El balance de PDF2 básico difiere de la raíz independiente unos 5,6·10⁻⁶ kg.

## 5. Initial sizing: proceso físico y numérico

### 5.1 Información adicional respecto al primer orden

Mantiene una geometría actualizada y evalúa la polar al CL del vuelo. Admite vacío estadístico, global histórico, manual o por componentes según el selector. No utiliza el CSV de misión como integración temporal de todas las fases; conserva fracciones y distancias equivalentes. Reabastecimiento en MD1 se rechaza; para ello debe utilizarse MD2 específico o el integrado, con sus entradas propias.

### 5.2 Iteración exterior

Para una semilla de masa y un W/S inicial:

1. Obtiene T/W del motor fijado o de la selección de empuje dimensionado.
2. Si el método de punto de diseño no es `legacy`, evalúa el matching con la polar anterior; en la primera iteración usa la polar de partida.
3. Si se ha activado «Aplicar», adopta el punto propuesto cuando existe. Sin aplicar, conserva el avión del caso y presenta la propuesta como comparación.
4. Dimensiona ala, fuselaje, colas y nacelas; recalcula las superficies mojadas auxiliares.
5. Evalúa la polar con las elecciones manuales, históricas o buildup activas.
6. Calcula la fracción de crucero al CL de masa media o con la solución analítica de polar constante.
7. Añade las fases, espera, contingencia y reserva final; calcula el peso vacío con la geometría vigente.
8. Cierra la masa y, si se aplica punto automático, exige también estabilidad del W/S y T/W entre iteraciones.

El valor L/D máximo se recalcula con `1/(2√(CD0·K))`. El CL es `β(W/S)/q`, con q=ρV²/2. Por ello el L/D de crucero puede diferir del `0,866·L/Dmax` inicial y depende del punto de vuelo elegido.

### 5.3 Dos métodos de crucero disponibles

**Masa media Breguet.** Itera internamente la fracción fc con:

\[
\bar\beta=\tfrac12\beta_{inicio}(1+f_c),\quad
C_L=\bar\beta(W/S)/q,\quad
L/D=\frac{C_L}{C_{D0}+K C_L^2},\quad
f_c=\exp[-Rc_T/(3600V(L/D))].
\]

Utiliza relajación interna de 0,5 y tolerancia 10⁻¹² en la fracción, con un límite de iteraciones.

**Polar analítica.** Para altura, TAS, CD0 y K constantes resuelve exactamente:

\[
\frac{d\beta}{dt}=-a-b\beta^2,\quad
a=\frac{c_TqC_{D0}}{3600(W/S)},\quad
b=\frac{c_TK(W/S)}{3600q},
\]

\[
\beta_f=\sqrt{a/b}\tan\{\arctan[\beta_i\sqrt{b/a}]-\sqrt{ab}\,t\}.
\]

No es una regresión. Si el ángulo cruza cero, la hipótesis agota toda la masa y se rechaza. La comprobación frente a RK4 a 500, 3.000 y 6.000 NM coincide dentro de aproximadamente 10⁻¹⁴ en fracción.

### 5.4 Reservas y cierre

La distancia equivalente incluye la misión y el alternativo declarados. La espera usa Breguet con L/D máximo y cT de espera explícita o, por defecto, 0,8·cT crucero; este último factor se identifica como hipótesis, no como tabla Raymer. La contingencia se calcula sobre el viaje nominal, sin gravar otra vez las reservas. El combustible es `m·ff+Fabs`, y el objetivo de masa:

\[
m_{objetivo}=\frac{OEW(m,geometría)+P+F_{abs}}{1-f_f}.
\]

El cierre exterior usa relajación. Además del residuo de masa, cuando se aplica punto automático comprueba el cambio relativo de W/S y T/W. El matching se vuelve a evaluar para el avión realmente cerrado: una propuesta sugerida no sustituye a la comprobación del punto efectivo.

### 5.5 Matching y puntos A, B, C o Manual

Hay tres familias: matching académico `legacy`, `loftin_pdf1` y `raymer_v4`. No debe atribuirse a Raymer todo el matching: las ecuaciones de pista y parte del procedimiento se implementan como método docente Loftin/Scholz y apuntes aportados.

El matching utiliza `x=m/S` en kg/m² y lo convierte a W/S mediante g. T/W es siempre empuje total instalado de despegue SL dividido por W0. Entre sus ecuaciones:

\[
(T/W)_{TO}=\frac{k_{TO}\,x}{L_{TO}\,\sigma\,C_{Lmax,TO}},\qquad
x_{L,max}=\frac{k_L\sigma C_{Lmax,L}L_L}{\beta_L}.
\]

El límite de aproximación se obtiene de `Vapp=f·Vs` y `L=W`, no de una regresión adicional:

\[
x_{APP,max}=\frac{\rho(V_{APP,max}/f)^2 C_{Lmax,L}}{2\beta_L g}.
\]

OEI aplica `N/(N−1)` una sola vez al requisito total. El segundo segmento utiliza `(1/(L/D)TO+gradiente)`; aproximación incorpora además βL. La eficiencia de flaps usa su propio e declarado. El CLmax utilizado se obtiene del selector efectivo, evitando leer una entrada base distinta a la de la polar.

En crucero hay tres modalidades: tabla interpolada dentro del dominio disponible; altura fija con polar y alpha explícita; o altura libre Loftin con lapse aproximado Scholz, BPR y límites de altura declarados. La tabla no se extrapola silenciosamente. Que falte una condición de crucero puede dejar el matching incompleto aunque las comprobaciones disponibles pasen.

Punto A busca el menor T/W requerido de la envolvente disponible; B busca la mayor carga alar admisible; C estudia la envolvente con el empuje instalado de un motor fijo; Manual comprueba W/S y T/W elegidos. Estos son criterios de prelayout. No optimizan globalmente MTOW, coste, combustible ni todas las dimensiones del avión.

### 5.6 Resultado nominal PDF2

El caso `pdf2_raymer_v4_initial`, criterio Manual aplicado, obtuvo m=72.824,418472 kg, combustible=16.999,957763 kg, OEW=40.824,460655 kg, S=121,374031 m² y empuje total de referencia 214.249,075 N. Usó W/S=5.883,99 N/m² y T/W=0,3. L/D crucero fue 18,792504 frente a L/D máximo 18,946288.

La masa difirió de la bisección independiente sólo 0,000231 kg. Los 16 controles nominales pasaron. Sin embargo, `matching_completo=false`: las comprobaciones preliminares satisfechas no constituyen un matching completo mientras falten sus condiciones de crucero.

## 6. Incompatibilidad confirmada: motor fijo y aplicación automática de A/B

La raíz está en la prioridad del punto aplicado: el bucle obtiene inicialmente el T/W del motor fijo y después puede sustituirlo por el T/W requerido del punto A o B. La geometría moderna vuelve a conservar el motor fijo, mientras el resumen de initial sizing calcula su empuje como `T/W candidato·m·g`. Dos salidas terminan describiendo distinto empuje del mismo caso.

Ensayo con dos motores de 120.000 N de entrada, 240.000 N totales instalados en el caso de prueba:

| Criterio aplicado | MTOW, kg | Empuje del resumen, N | Empuje de geometría, N | Coherencia |
|---|---:|---:|---:|---|
| Manual | 81.384,977 | 240.000,000 | 240.000,000 | Sí |
| A: mínimo T/W | 76.396,362 | 186.128,976 | 240.000,000 | **No** |
| B: máximo W/S | 72.189,874 | 202.173,088 | 240.000,000 | **No** |
| C: motor fijo | 72.189,874 | 240.000,000 | 240.000,000 | Sí |

En A, además, el resultado declara factibles sus comprobaciones disponibles: ese indicador no detecta la contradicción de empuje. En B y C hay incumplimientos propios del caso, independientes de esta incoherencia.

**Uso seguro actual:** conservar motor fijo con C o Manual. Para estudiar A/B, utilizar motor dimensionado o mantener A/B sólo como propuesta sin aplicarlos al balance, y contrastar después con el motor real. **Corrección pendiente recomendada:** separar en todo el resultado T/W requerido y T/W instalado; el empuje instalado debe prevalecer en geometría, masas y combustible si el motor es fijo. Añadir una validación de la combinación hasta que esa separación sea consistente. Esta auditoría no ha aplicado la corrección.

## 7. Integrado: proceso físico y numérico

### 7.1 Elección de candidatos

La variable exterior es W/S. El motor construye la malla entre mínimo y máximo y añade explícitamente el objetivo. Ordena los candidatos por distancia al objetivo, con desempate reproducible por W/S. Las estrategias son:

| Estrategia | Candidatos |
|---|---|
| `candidato_objetivo` o alias `objetivo` | Sólo W/S objetivo |
| `objetivo_y_vecinos` | Los primeros `1+2·numero_vecinos` valores ordenados por proximidad |
| `malla_completa` o `puntos_fijos` | Malla disponible en ese mismo orden |

Se devuelve el **primer candidato cerrado que satisface todas las comprobaciones implementadas**. Por eso `malla_completa` no garantiza que se recorra toda la malla y no minimiza MTOW. Si ninguno satisface todo pero algunos cierran, se muestra el que tiene menos incumplimientos, después el más próximo al objetivo. Si ninguno cierra, se informa error. No se demuestra inviabilidad global mediante una malla finita ni mediante un fallo de semilla.

### 7.2 Cierre de un candidato

Para cada W/S se copia el caso y se inicializan masa y T/W. Cada iteración calcula:

1. Empuje disponible y T/W efectivo del motor fijado o dimensionado.
2. Geometría con S=m·g/(W/S), b=√(AR·S), colas, fuselaje, superficies mojadas, nacelas y tanques.
3. Polar a las condiciones del vuelo y masas según el selector efectivo.
4. Masa seca = OEW+payload.
5. Combustible inicial que permite recorrer el perfil y terminar con reservas, conservando capacidad y masa máximas como comprobaciones finales diferidas durante el cierre interno.
6. Restricciones al W/S del candidato y T/W requerido con margen.
7. Estabilidad y, si está autorizado, redimensionado reversible de las colas dentro de mínimos y máximos explícitos.
8. Masa objetivo = masa seca + combustible inicial requerido.

En motor dimensionado se aproxima T/W al requerido, limitado por el máximo permitido. En motor fijo se conserva la fuerza total y T/W varía inversamente con la masa. Si la demanda supera el máximo, cerrar numéricamente no transforma al candidato en factible.

La masa se actualiza por relajación; una secante acotada puede acelerar el cierre si el punto y las colas ya son estables. El T/W dimensionado se relaja con factor 0,6. Se exige residuo de masa menor que la tolerancia, convergencia de T/W y ausencia de cambio de colas. La masa debe permanecer en el dominio conceptual 10–2.000 t.

Existe una recuperación de semilla limitada para el primer fallo por pérdida de un ascenso por energía. Puede aumentar la referencia geométrica mediante el factor y número de reintentos configurados; no cambia CD0, CLmax ni la ley del motor. No se aplica después de que una misión haya resuelto, a aeronave fija ni a cualquier tipo de fallo. Un fallo no demuestra automáticamente que todo el diseño sea imposible.

### 7.3 Trayectoria prescrita

Por cada subpaso se calculan ISA, velocidad verdadera, q, CL y polar local:

\[
C_L=\frac{mg}{qS},\qquad D=qS(C_{D0}+K C_L^2).
\]

El balance de energía para el perfil prescrito es:

\[
T_{energia}=D+\frac{mg}{V}\dot h+m\dot V.
\]

La derivada de velocidad incluye Mach y velocidad del sonido, `V=M·a(h)`. El empuje realmente requerido es el mayor entre esa demanda y el idle. Si el perfil de descenso exige drag adicional, se cuantifica y se contrasta con el aerofreno declarado; no se oculta como empuje negativo.

El gasto es:

\[
\dot m_f=\frac{c_T T}{3600g},\qquad
\dot m=\dot m_{recibida}-\dot m_f.
\]

Se integra la masa por RK4 con paso máximo configurable. El alcance horizontal se integra con `√(V²−ḣ²)`. Si la demanda supera el motor, puede conservarse una continuación diagnóstica, identificada como no realizable; se comprueba posteriormente el máximo ratio empuje requerido/disponible.

### 7.4 Ascenso por energía disponible

Con `perfil_ascenso=energia_disponible`, el tiempo de ascenso es un resultado. Se prescribe una ley Mach-altura y una fracción de empuje; la tasa de ascenso es:

\[
\dot h=\frac{(T-D)V}{mg[1+(V/g)(dV/dh)]}.
\]

Se integran masa, tiempo y distancia con altura como variable mediante RK4 y reducción del paso para controlar error. Deben cumplirse potencia excedente positiva, CL≤CLmax, factor de energía positivo y límites de rating conocidos.

La formulación de energía se documenta con NASA-TM-89659, ecuaciones 26–27. El matching no realimenta como requisito la tasa observada de ese mismo ascenso: construye una condición independiente de potencia mínima con ROC mínimo explícito. Con ROC=0 y margen T/W=0 se obtiene sólo la frontera T=D; el propio vuelo debe tener potencia positiva. Esto evita aumentar artificialmente el motor para cumplir una duración de CSV que ya no es requisito.

### 7.5 Disparo de combustible y alcance

La geometría permanece fija durante cada disparo. Se ensayan cantidades de combustible inicial y se simula toda la misión. El residuo mínimo considera combustible no negativo, reservas mínimas antes de contactos y reserva final absoluta más contingencia del consumo trip.

El algoritmo busca un intervalo que encierre la solución y emplea secante acotada/bisección. En ascenso por energía evita confundir un ensayo superior demasiado pesado, que no puede subir, con ausencia de una raíz físicamente realizable a menor masa. Si se fija combustible inicial, se simula ese valor sin aumentarlo para ocultar un fallo de contacto.

Cuando se ha definido alcance total al destino, el integrado puede cerrar además la distancia de crucero: descuenta las transiciones realmente integradas y usa secante acotada en el crucero hasta cumplir la tolerancia de alcance. Las reservas se excluyen del alcance hasta destino.

### 7.6 Reabastecimiento por tramos

Cada contacto declara duración, tasa bruta, eficiencia, objetivo bruto y reserva mínima precontacto. La entrega neta es `η·objetivo_bruto`; se corta la transferencia al alcanzar el objetivo, manteniendo el consumo durante toda la duración del contacto. No se reduce la entrega para esconder un tanque lleno o una masa excesiva. Un fallo explícito del contacto entrega cero.

La conservación final exigida es:

\[
F_{inicial}+F_{recibido}-F_{consumido}-F_{final}=0.
\]

Se evalúan las capacidades en rampa y después de contactos y la masa máxima de vuelo. La disponibilidad del cisterna, formación, compatibilidad de envolventes y certificación del sistema no se calculan.

### 7.7 Matching integrado, motores y OEI

La restricción general expresada respecto a W0 utiliza:

\[
\frac{T_{SL}}{W_0}=\frac{1}{\alpha}
\left[\frac{qC_{D0}}{W_0/S}+\frac{K\beta^2(W_0/S)}q+\beta\,\gamma\right].
\]

Aquí β=Wfase/W0, y alpha es empuje disponible respecto al total instalado TO/SL. Para energía prescrita, γ incluye ascenso y aceleración. El término β² del inducido es necesario al referir el peso a W0.

El mapa motor se interpola bilinealmente en altura y Mach, sin extrapolar fuera de su tabla. Puede tener ratings takeoff, máximo continuo y go-around separados. Si no los tiene, máximo continuo aplica un factor declarado al mapa legado y conserva su TSFC como aproximación. No se trata de una regresión Raymer de empuje disponible. El factor de motores operativos Nop/N se aplica una vez dentro de alpha. Windmill y trim/yaw OEI añaden sus incrementos CD separados, sin repetirlos en la reconstrucción del matching.

Las restricciones comprenden crucero y reservas, trayectoria prescrita, potencia mínima de ascenso, segmentos de despegue OEI, final TO, ascenso AEO, techo ROC, aproximación OEI, pista y, según las opciones, giro y campo compensado. Los gradientes de `tablas.json` dependen del número de motores y se identifican con 14 CFR 25.121; el modelo no demuestra cumplimiento de esa norma en una aeronave real.

El análisis OEI en ruta calcula envolvente, techo y descenso drift-down como diagnóstico. Mantener el crucero OEI se convierte en restricción sólo si se exige explícitamente. No sostener la altitud nominal tras perder un motor no implica por sí solo que un transporte real incumpla sus requisitos; harían falta datos AFM, obstáculos y condiciones operativas para esa conclusión.

### 7.8 Aeronave fija

`verificar_aeronave` requiere MTOW, superficie, envergadura y longitud positivos y motor fijo. Desactiva el redimensionado de colas y conserva las dimensiones conocidas. AR se reconstruye como b²/S; Oswald se vuelve a evaluar, si se eligió, con ese AR efectivo. El combustible es el valor explícito o MTOW−OEW−payload. Se comprueba la misión de ese avión: no se hace crecer la aeronave para eliminar sus incumplimientos.

Una coincidencia en MTOW, S, b, longitud o rating en esta modalidad es impuesta. El diagnóstico etiqueta su procedencia para que no se presente como validación independiente de una regresión.

### 7.9 Convergencia, factibilidad y validación

Son tres conceptos diferentes. Convergencia indica que se resolvió el balance numérico. Factibilidad indica que pasa todas las comprobaciones que sí están implementadas. Validación física requiere datos independientes adecuados al contexto.

La finalización vuelve a calcular geometría, pesos, misión y matching en el mismo estado. Comprueba masa, conservación de combustible, reservas, no agotamiento, envergadura, límites W/S, capacidad efectiva, masa máxima, empuje, CLmax, ratings con límite conocido, aerofreno, campo compensado, aterrizaje, estabilidad/trim cuando están activos y cola vertical OEI. Los límites publicados MZFW, MLW y rating se contrastan si se aportaron.

Condiciones sin tiempo o límite de rating no se consideran verificadas: se informa cobertura incompleta. La etiqueta de factibilidad del código no exige que la cobertura de todos los datos sea completa; debe leerse junto a los datos faltantes de `validacion_contextual`.

### 7.10 Controles independientes y caso Zara

Los 20 controles integrados de esta auditoría comprobaron Nop/N para 2, 3 y 4 motores; conversión TSFC; empuje constante del motor fijo; matching referido a W0; RK4 frente a una solución analítica independiente; conservación AAR y reservas; y dimensiones conservadas en Zara fija.

En el ensayo analítico nivelado de 7.200 s, la masa final exacta fue 188.398,035074625 kg. RK4 con pasos 240, 120 y 60 s difirió como máximo 2,33·10⁻¹⁰ kg. En el contacto de prueba, 6.000 kg brutos y eficiencia 0,98 produjeron exactamente 5.880 kg netos; el residuo de combustible fue cero y la reserva final se cumplió dentro de 0,0041 kg.

El caso Zara de aeronave fijada conservó MTOW=369.232,393061 kg y S=539,025391 m². Su residuo de masa fue 0,0000205 kg. El T/W instalado fue 0,331185 frente a demanda con margen 0,260558; el campo compensado conceptual fue 2.013,20 m frente a 2.900 m y el aterrizaje 1.647,22 m frente a 2.200 m. Aun así **no es factible bajo todas las comprobaciones implementadas**: fallaron 9 casos de trim lineal y quedaron unos 49.315,77 N de drag adicional de descenso sin cubrir. Además, 6 condiciones de rating quedaron sin verificación temporal. Este resultado ilustra por qué un balance muy pequeño no acredita la aeronave completa.

## 8. Qué regresiones son realmente regresiones

### 8.1 Catálogo Raymer

No todos los 49 métodos catalogados son ajustes estadísticos. Hay ecuaciones publicadas, constantes, rangos de clase, identidades derivadas y lecturas gráficas. Debe conservarse esa distinción en la memoria:

| Magnitud | Operación efectiva | Alcance |
|---|---|---|
| We/m básico | `a·m^C·Kvs` | Correlación global; We excluye crew |
| We/m refinado ed. 6 | `[a+b·Wlb^C1·AR^C2·(T/W)^C3·WSpsf^C4·Mmax^C5]·Kvs` | Producto en unidades British, posterior resultado adimensional |
| We/m refinado ed. 7 | `a·Wlb^C1·AR^C2·(T/W)^C3·WSpsf^C4·Mmax^C5·Kvs` | Forma distinta de edición 6; no intercambiar coeficientes |
| Longitud fuselaje | `a·m^C1·Mmax^C2` | Se combina con mínimo de cabina; no sustituye layout |
| T/W de referencia | `a·M^C`, o valor/rango de clase | Elección inicial; no prueba de capacidad OEI |
| AR, taper, VH y VV de clase | Constante o interpolación dentro del rango publicado | No son regresiones de masas ni control |
| L/D máximo | `KLD·√(AR/(Swet/S))` | Estimación inicial de eficiencia máxima |
| CD0 equivalente | `Cfe·Swet/S` | Alternativa al buildup, no suma a éste |
| CD0 desde L/D | `π·AR·e/[4(L/D)max²]` | Identidad de polar, no regresión independiente |
| Oswald | Ley de AR y flecha de borde de ataque según edición | Dominio subsónico y evidencia distintos en 6 y 7 |
| CLmax con dispositivos | Coeficiente 3D, perfil, áreas afectadas y coseno de flecha | Necesita auxiliares reales del dispositivo |
| TSFC por clase | Dato típico de clase | No deck ni efecto throttle real |

Edición 7 no tiene en los PDFs aportados todas las tablas de edición 6. Para sus rutas Cfe/Swet/S/KLD se exigen entradas manuales cuando la tabla no está documentada. Su Oswald de poca flecha está respaldado por el apunte adaptado, no por una lectura del capítulo completo de la edición 7; para flecha LE>30° se rechaza por defecto. No debe citarse como una tabla de libro verificada que no se ha aportado.

La fracción de ascenso refinada de reactor utiliza el Mach de crucero indicado en su ecuación, no Mmax de una tabla de vacío. Las fórmulas refinadas globales de vacío son previas al layout; la propia traza advierte que no constituyen un modelo adecuado de optimización detallada una vez definido éste.

### 8.2 Ajustes propios a gráficos

Se vuelven a ajustar los CSV de lecturas con su forma declarada: espesor–Mach lineal, taper–flecha exponencial y CLmax–flecha mediante coseno. Se registran coeficientes, R², residuos, rango e incertidumbre de lectura. R² mide reproducción de los puntos digitizados, no error frente a una aeronave real. Hay curvas cuyo residuo excede la incertidumbre de lectura; el programa lo avisa y no convierte esas curvas en evidencia más precisa.

### 8.3 Regresiones propias del CSV de análogos

El modelo legado estadístico utiliza una ley potencial `y=a·(m/400000)^b`, ajustada por mínimos cuadrados sobre logaritmos. Agrupa variantes mediante media geométrica de cada subfamilia para no sobrerrepresentar familias con más filas. Estima la mediana lognormal, sin corrección de sesgo ni intervalo de confianza.

En los datos auditados, sobre 18 subfamilias, OEW tiene a=193.589,000717 kg, b=0,874891584 y R²log=0,965492; la longitud a=71,753626 m, b=0,268068851 y R²log=0,619760. El dominio de masa de la muestra es aproximadamente 204–560 t. Extrapolar esta regresión de transportes grandes a un caso de unas 73 t es una limitación importante y no la valida un buen balance.

Estas son regresiones propias de `analogos.csv`, no tablas de Raymer. El CSV contiene rótulos de familias heredados que requieren revisión documental; por ejemplo, aparecen grupos A340-900 y A340-1000. Conviene revisar identificación, fuente y correspondencia de cada fila antes de extraer conclusiones estadísticas sobre esa muestra.

### 8.4 Masas por componentes

La ruta actual por componentes escala partidas mediante `mi=fi·(OEWref−crewref)·Π(x/xref)^pi`. Es un modelo calibrado con un ancla y exponentes explícitos, no FLOPS. Las sustituciones históricas Raymer 6 de ala, fuselaje, colas o tren reemplazan partidas concretas; las restantes siguen dependiendo del ancla, sin renormalizar para recuperar la cifra de referencia. No se han documentado esas partidas en edición 7 y no se trasladan desde edición 6 de forma implícita.

Las estaciones de CG de las partidas se conservan como hipótesis del modelo: la ecuación histórica de masa no calcula la posición de su centro de gravedad. Reproducir el avión del ancla comprueba calibración, no validación independiente.

## 9. Qué conviene hacer antes de utilizar resultados definitivos

1. Evitar la combinación initial sizing + motor fijo + aplicar A/B hasta separar demanda e instalación en todas las salidas.
2. Completar los datos de crucero del matching PDF2 y revisar su indicador `completo_matching`, además del indicador de factibilidad.
3. Registrar para cada estudio etapa, versión efectiva, edición, clase, estrategia aerodinámica, modos por parámetro y origen de TSFC.
4. Pasar de primer orden a initial y después a integrado conservando una configuración documentada; explicar las hipótesis que cambian, en vez de esperar igualdad de masas entre niveles.
5. En el integrado, revisar explícitamente trim, drag de descenso y cobertura temporal de ratings. No basta con masa cerrada y T/W disponible.
6. Validar mapa, polar y pesos con aeronaves y datos ajenos al ancla o muestra usados para calibrar; armonizar misión, reservas, We/OEW, instalación de motor y masas operativas.
7. Utilizar comparación Excel como verificación cruzada bajo las mismas entradas y ecuaciones. Si el Excel utiliza otra política de reservas, otra ley de vacío o otra condición L/D, una diferencia no implica por sí sola un error de programación.

## 10. Evidencias y localización de implementación

Todos los archivos de implementación citados abajo están dentro de la instalación indicada al inicio. Los números son líneas de la copia auditada el 21 de octubre de 2026.

| Proceso | Archivo y entrada |
|---|---|
| Carga/prioridades y despacho de etapa | `motor_calculo/solver.py`, cargar:78; resolver:156; malla:145 |
| Primer orden | `ecuaciones/first_order.py`, fracciones_breguet:28; first_order:40 |
| Initial sizing | `ecuaciones/initial_sizing_mejorado.py`, analítico:19; masa media:32; matching académico:44; bucle:83 |
| Matching PDF1/PDF2 | `ecuaciones/dimensionamiento_pdf.py`, CLmax:14; alpha Scholz:100; escenarios:114; evaluar_diseno:206 |
| Expansión y prioridad histórica | `ecuaciones/raymer.py`, estimar:115; expandir_estrategia:397; contexto:536; resolver_parametro:562; preparar_configuracion:774; aplicar_polar:838 |
| Integrado moderno | `motor_calculo/integrado5.py`, geometría/pesos:25; colas:76; recuperación semilla:128; candidato:147; finalizar:214; resolver5:309 |
| Misión y combustible | `ecuaciones/mision.py`, calcular_mision_4:134 |
| Trayectoria prescrita | `ecuaciones/trayectoria.py`, integrar_trayectoria |
| Ascenso por energía | `ecuaciones/ascenso_energia.py`, integrar_ascenso_energia:28 |
| Motor/rating/TSFC | `ecuaciones/propulsion.py`, MapaMotor:7; estado_motor:65; empuje_referencia_n:117; tw_disponible:131; gasto_combustible_kg_s:168 |
| Restricciones integradas | `ecuaciones/actuaciones.py`, carga_empuje_ascenso_energia:13; despegue:32; aterrizaje:115; Restricciones:145 |
| Masas | `ecuaciones/pesos.py`, masas:6; `ecuaciones/componentes.py`, escalados y sustituciones históricas |
| Geometría y tanques | `ecuaciones/geometria.py`, ala, empenajes, volumen_combustible, dimensionar, enriquecer |
| OEI en ruta | `ecuaciones/oei_ruta.py`, punto_oei, mejor_punto, analizar_oei |
| Regresiones de análogos | `ecuaciones/regresiones.py`, ajustar_potencial:37; datos_agrupados:74; preparar:96 |
| Validez contextual | `motor_calculo/diagnostico5.py`, adjuntar:31 |

Evidencias reproducibles de esta auditoría:

- `primer_orden/comprobaciones_independientes.json`: 20 controles y resultados de ambos PDF2.
- `initial_sizing/controles.json`: 16 controles, resultados nominales y matriz motor fijo/criterios.
- `integrado/comprobaciones_integrado.json`: 20 controles, misión AAR analítica y diagnóstico completo resumido de Zara fija.
- `historicos/auditoria_historicos.json`: 68 controles algebraicos del catálogo.
- `AUDITORIA_CATALOGO.json` y `CURVAS_AJUSTADAS.csv`: métodos, tablas, ajustes propios, coeficientes y huellas de los datos utilizados.

Los controles independientes contrastan operaciones matemáticas y prioridades de ejecución. No sustituyen una revisión visual de cada transcripción histórica ni una validación aerodinámica, propulsiva y de masas con ensayos o documentación real independiente.
