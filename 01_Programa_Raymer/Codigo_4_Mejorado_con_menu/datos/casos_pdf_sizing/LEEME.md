# Casos preliminares de los dos PDF docentes

Estos son JSON de requisitos nativos del programa. Sus selectores están en los archivos `opciones_*.json` de esta carpeta. La configuración completa conserva los campos que requiere el cargador, pero elimina los CSV de pasajeros e inventario del caso VVIP: payload es15000kg y crew es6×95=570kg, contabilizada una sola vez.

| Caso | Etapa y objetivo |
|---|---|
| `pdf2_raymer_v4_first_order.json` | Primer orden: vacío simple tabla3.1 edición7, LDmax por alargamiento mojado, Breguet. |
| `pdf2_raymer_v4_first_order_refinado.json` | Primer orden con vacío refinado tabla6.1 edición7 y ascenso dependiente de Mach; conserva LD ideal de primer orden. |
| `pdf2_raymer_v4_initial.json` | INITIAL con vacío refinado7, polar parabólica evaluada al CL real y punto manual600kg/m²/.30 del apunteV4. |
| `pdf1_v4b_motor_fijo.json` | INITIAL con restricciones Loftin del PDF1, motor fijo2×120kN netos y selección del punto durante el cierre de masas. |

La misión3000NM/150pasajeros/45min del PDF2 se presta de forma explícita al ejemplo PDF1, que no define una misión completa con la que cerrar el peso. Es una hipótesis comparativa. El número79,800kg es una semilla en INITIAL, nunca un resultado impuesto.

El apunteV4 utiliza espera45min **y** factor1.06 sobre el combustible consumido. Se configura `reservas=explicitas`, `espera_min=45` y `multiplicador_combustible=1.06`, sin alternativo, contingencia ni reserva final adicional. Descenso independiente es1; el.995histórico ya agrupa descenso y aterrizaje.

`segmentos_compatibilidad.csv` tiene una sola fracción neutra. Permite pasar el cargador de casos, que siempre lee un CSV de misión. FIRST_ORDER e INITIAL calculan sus segmentos desde los datos del JSON y no integran esta fila como un perfil real. Estos casos no son ejemplos de trayectoria integrada. `zonas_cabina_pdf2.csv` sí contiene las dimensiones de cabina del apunte.

En el ejemploPDF2, CD0=.016 es el valor redondeado adoptado por el documento. FIRST_ORDER usa LDmax=15.5sqrt(9.5/6) e infiere e para mantener coherencia de polar. INITIAL usa eOswald=.769758951 y calcula LD al CL real. Por eso ambos niveles no producen exactamente el mismo peso. INITIAL no vuelve a multiplicar ese LDreal por.866.

Con las constantes ISA del programa, referencias independientes sin redondear:

- Primer orden simple:71953.061658kg; combustible17724.454926kg.
- Primer orden con vacío refinado:78173.142386kg.
- INITIAL PDF2, polar real, punto600/.30 y vacío refinado:72824.418240kg; combustible16999.957709kg; S121.374030m²; b33.956638m.

Los79,800kg del PDF resultan de otro procedimiento: redondea fe=.55 y ff=.255 y efectúa un cierre de una pasada. No debe exigirse coincidencia exacta con un cierre iterado que usa Mmax=.82 y elimina el doble factor.866.

El modoPDF2 raymer_v4 comprueba aproximación135kt con factor1.23y betaL.85. Con CLmaxL2.8, límite W/S0≈655.93kg/m²;600es admisible. El óptimo ideal de crucero es una referencia blanda, no un límite que prohíba600. El documento adoptaT/W=.30 por criterio docente: no contiene un cálculo OEI que demuestre ese valor.

Las pistas2336/1600m y CLmaxTO2.2 vienen del PDF1. Se conservan como datos de compatibilidad en el JSON del PDF2, que selecciona por el método raymer_v4. Los parámetros de depósito (incluido tanque central5m³), t/c=.12 y los derivados de control son hipótesis auxiliares; no se encuentran determinados por el apunte. La capacidad calculada es conceptual. El control y su redimensionado están desactivados para no atribuir a estos ejemplos una validación que no contienen.

Geometría preliminar de mandos: alerones5%S, elevador25%SH y timón32%SV son las elecciones del ejemploV4. La nota de sus páginasPDF22–23explica que fracción de área =fracción de cuerda ×fracción de envergadura. Solo con mando de envergadura completa y cuerda proporcional se puede identificar fracción de área con fracción de cuerda. Los porcentajes no verifican autoridad de control.
