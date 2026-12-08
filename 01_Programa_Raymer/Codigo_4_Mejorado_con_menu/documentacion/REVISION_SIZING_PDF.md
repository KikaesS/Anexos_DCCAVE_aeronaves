# Revisión del sizing inicial · 20 de octubre de 2026

Actualización de `Codigo_4_Mejorado_con_menu`. Se han comprobado los dos PDF entregados, incluida la corrección de las páginas 10–11 del V4b. Las fuentes se conservan en `fuentes_pdf/manifest_sizing_pdf.json`. No se han cambiado las carpetas de proyectos ni los resultados anteriores.

## Cómo utilizarlo

1. Abrir **INICIAR_MENU.bat**. En **Caso**, crear un caso desde uno de los cuatro ejemplos «PDF» nuevos. No sobrescribir un proyecto propio para probarlos.
2. Para reproducir el segundo PDF, elegir **PDF2 Raymer V4 · sizing inicial**. En Solver está la tarjeta **Punto de diseño del dimensionamiento inicial**: método `raymer_v4`, criterio `manual`, aplicar activado. W/S=600 kg/m² se introduce como **5883,99 N/m²**; T/W=0,30. Son elecciones de proyecto, no salidas de una regresión.
3. Para el matching corregido del primer PDF, elegir **PDF1 V4b · motor fijo**, método `loftin_pdf1`, criterio `motor_fijo`. También se puede estudiar A con `minimo_tw` o B con `maximo_ws`; para dimensionar el empuje de A/B seleccionar motor dimensionado.
4. Calcular. Revisar Resumen, cargar su detalle, comprobar la tabla de puntos, los estados físicos y las gráficas. Guardar el proyecto JSON para conservar requisitos, misión y selectores; guardar los resultados de la ejecución por separado.
5. El modo `legacy` conserva el criterio anterior de los casos Zara. Cambiar de método es una decisión explícita: los ejemplos nuevos no sustituyen automáticamente el caso VVIP.

Activar `aplicar` introduce el W/S y T/W elegido en la iteración de masas, geometría, polar y vacío. Desactivarlo conserva el avión del caso y sólo muestra la propuesta; sus comprobaciones y límites operativos siguen calculándose con el avión efectivamente cerrado. Un motor fijo conserva su empuje durante la iteración y cambia T/W al cambiar la masa.

## Cálculos y cobertura

| Bloque de los PDF | Cálculo incorporado o conectado | Contexto y límites |
|---|---|---|
| Requisitos, payload y crew | Cargas en kg, alcance, velocidad, espera, masas adicionales y convención We/OEW | CSV explícitos sustituyen sus totales; no sumar la tripulación dos veces. |
| Primer orden Raymer | Balance iterado; vacío básico o refinado, Breguet y L/D ideal por alargamiento mojado | Se mantienen los datos por edición. Un catálogo parcial no se completa con otra edición. |
| Initial sizing | Vacío refinado/componentes, combustible por fases, L/D de polar al CL real, cierre de masas | El L/D real no recibe otra vez el factor 0,866 propio de la condición ideal. |
| Aproximación | Vs=Vapp/f; límite de m0/S=ρ(Vapp/f)²CLmax,L/(2gβL) | PDF2 usa f=1,23 y 135 kt. |
| Aterrizaje por pista | Límite kL·σ·CLmax,L·LFL/βL; Vapp implícita=1,70√LFL | Loftin V4b adopta kL=0,119; el histórico 0,107 es seleccionable. La pista es seca factorada. No factorarla de nuevo. |
| Densidad del campo | σ=ρ(h,ΔISA)/ρISA,SL | Se corrigió el denominador que anulaba el efecto de elevación del aeropuerto. |
| Despegue | T/W=kTO(m0/S)/(LTO·σ·CLmax,TO) | Relación empírica; no equivale al campo compensado integrado. |
| Segundo segmento OEI y aproximación | E de configuración, gradientes y n/(n−1) aplicados una vez | El segundo segmento se refiere a MTOW; la aproximación usa βL. El factor 1,3 de la polar OEI se conserva separado del 1,23 de Vapp. |
| Crucero Loftin | Barrido de alturas, CL de diseño, W/S=qCL/(βg), T/W=β/(αE) | α de Scholz5.28 para M≈0,8 y BPR explícito; alternativa de polar fija con α declarado o tabla sin extrapolar. No es un deck real de motor. |
| Punto A/B/C | Intersecciones de curvas y restricciones; A mínimo T/W, B máximo W/S, C motor fijo | Se cierra conjuntamente con masa/ala. Un candidato imposible produce diagnóstico; no se marca como diseño válido. |
| Punto Raymer | CLopt=√(CD0/(3K)), W/S ideal de crucero, T/W histórico=0,297Mmax^0,350, punto adoptado | El óptimo de crucero es un objetivo blando. El PDF adopta 600/0,30; no contiene una demostración OEI que deduzca exactamente 0,30. |
| Ala | S=m0g/(W/S), b=√(AR·S), cuerdas y MAC trapezoidales, flecha | AR, taper y perfiles/dispositivos necesitan datos/históricos aplicables. |
| Fuselaje y cabina | Longitud por zonas o correlación Raymer con mínimo de layout; finura Lf/D; ancho/filas/pitch LOPA opcionales | Un contenedor o un sistema de evacuación no queda validado sólo con un diámetro. |
| Colas | SH=VH·S·MAC/lH y SV=VV·S·b/lV; brazos fijos o fracción de Lf | Los brazos calculados alimentan también trim y la precomprobación de timón OEI. Volúmenes no sustituyen estabilidad/control. |
| Mandos conceptuales | Alerones/S, elevador/SH y timón/SV con fracciones explícitas | Ejemplo 5 %, 25 % y 32 %. Sin fracciones quedan pendientes. No prueban eficacia, aeroelasticidad ni bisagras. |
| Hot/high, techo y OEI en ruta | Límites de masa con S y T fijos por escenarios declarados | En el V4b corregido limitan la operación, no obligan a redimensionar el motor base. Requieren α, altura, velocidad, gradiente/ROC y β compatibles. |
| Excel, aeronaves y temas restantes | Se conservan las comparaciones y los 18 bloques académicos del menú | Las funciones necesitan sus datos específicos: consultar GUIA_ENTRADAS_FUNCIONES.md. No se activan con números inventados. |

La ley primaria de lapse se verificó en Scholz, *Aircraft Design*, capítulo 5, ecuación 5.28, página impresa 5-17: α=(0,0013·BPR−0,0397)h[km]−0,0248·BPR+0,7125. Se añade como referencia separada de Raymer; no es una mezcla de sus ediciones. Se rechaza α fuera de (0,1].

## Controles numéricos

Para **masa de referencia 79.800 kg**, motor 240 kN, LFL=1600 m y el resto de condiciones del V4b:

| Punto | m0/S [kg/m²] | T/W | S [m²] |
|---|---:|---:|---:|
| A | 545,63258 | 0,24843949 | 146,25226 |
| B | 627,20000 | 0,28557908 | 127,23214 |
| C corregido | 627,20000 | 0,30668157 | 127,23214 |

Estos puntos se comprueban directamente a la masa indicada. El ejemplo INITIAL del PDF1, al cerrar una misión prestada explícitamente del PDF2, estima otra masa: no se debe exigir que conserve el T/W calculado a 79,8 t. El empuje fijo sí permanece en 240 kN.

En el segundo PDF se obtienen aproximadamente 71,953 t en primer orden básico, 78,173 t con vacío refinado y eficiencia ideal, y **72,824 t** con la polar evaluada al CL real. Para este último: S≈121,374 m², b≈33,957 m y 107,12 kN por motor. El límite de aproximación es ≈655,932 kg/m²; el punto adoptado 600 queda dentro. Las discrepancias entre niveles proceden de sus distintas hipótesis de L/D y vacío.

Los 79,8 t del documento corresponden a un balance con fracciones redondeadas (0,55 y 0,255), Mcr/Mmax no uniformes y un factor 0,866 añadido a una eficiencia ya obtenida de la polar. La implementación no fuerza esa cifra. Son referencias docentes; no constituyen validación experimental de un A320 ni del VVIP.

Los cuatro casos se recalculan con el programa principal mediante `herramientas/verificar_pdf_sizing.py`. Los informes, trazas y gráficas están en `validacion_sizing_pdf_20261020/RESUMEN.html`. Las pruebas automatizadas incluyen balances por bisección independientes, raíces del matching, unidades, densidad, motor fallado, acoplamiento, candidatos inviables y compatibilidad del Zara anterior.

## Qué debe definir el usuario para continuar

La guía **GUIA_ENTRADAS_FUNCIONES.md** contiene las rutas JSON, unidades, campos obligatorios y plantillas de cada bloque. Para el estudio integrado son necesarios misión CSV, motor y polar compatibles, masas/CG, geometría y aeropuertos. Para estabilidad/control: derivadas, límites de mando y envolvente de CG. Para estructuras/aeroelasticidad/dinámica: distribución de cargas, rigideces, inercias y amortiguamiento. Para AAR: contactos, caudal, límites y compatibilidad del cisterna. Para sistemas y costes: inventario de equipos, potencias, consumibles y partidas económicas.

El sizing puede emplear hipótesis documentadas; un bloque pendiente o una comparación contra un dato impuesto no debe presentarse como un resultado predictivo validado. Los controles del menú separan el éxito de ejecución del cumplimiento de las comprobaciones implementadas.
