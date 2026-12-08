# Reproducción parcial del Boeing 747-8 Intercontinental

Ensayo añadido a Codigo4, separado del escenario VVIP y sin cambiar su núcleo.
Se fija la aeronave conocida y se contrastan predicciones de consumo, empuje,
volumen de combustible y pista. **No se ha reproducido de forma independiente
el MTOW: es una entrada del ensayo.** OEW y dimensiones principales también
se fijan; reproducir el ancla de OEW no valida los pesos por componentes.

## Ejecutar

Desde esta carpeta, dentro de `codigo_4/validacion/reproduccion_747`:

```powershell
python -B ensayo_747.py
python -B ensayo_campo_747.py --salida resultados
python -B comprobar_ensayo.py
python -B crear_informe.py
```

También se puede abrir `Ejecutar_reproduccion_747.bat`. Las tres primeras
órdenes sólo necesitan la biblioteca estándar. El informe con gráficos usa
matplotlib, ya incluido entre las dependencias de Codigo4. Para evaluar otra
instalación, ambas órdenes de ensayo admiten `--codigo RUTA_CODIGO4`.

Los resultados quedan en `resultados/`, con JSON y CSV separados para misión,
convergencia, TSFC, duración de ascenso, reservas, idle y pista. El informe
es `informe_reproduccion_747.html`; `resumen_reproduccion_747.md` recoge el
diagnóstico. Las ejecuciones diagnósticas que incumplen las hipótesis **no**
se convierten en aeronaves factibles ni en errores del 747 real.
`config_747.json` y `geometria_747.json` son entradas del ensayo con avión
fijado; no se deben pasar como escenario al solver general `main.py`.

## Qué se fija y qué se predice

- Boeing ACAP Rev E: MTOW447695kg, OEW220128kg, MZFW295288kg,
  MLW312071kg, longitud76.25m, envergadura68.4m y límites de combustible.
- EASA GEnx: rating299.8kN por motor, con las condiciones publicadas de banco.
  Se aplica eta de instalación0.97 como hipótesis, no como dato GE/EASA.
- S554m² sigue como entrada auxiliar: no se ha verificado su procedencia
  primaria en los documentos consultados. SH/SV, t/c, taper y flecha son
  hipótesis heredadas del modelo. Las superficies mojadas son aproximadas.
- Se conservan el buildup, tabla de onda, CLmax, coeficientes de campo y mapa
  sintético de alpha/TSFC. No se han reajustado para hacer coincidir el avión.
- El fuel de misión usa **OEW publicado**, aislando su cálculo de los
  componentes supuestos. Se reporta el ancla de componentes por separado.

## Misión y comparación

Se leen tres puntos aproximados en la curva Boeing de masa al soltar frenos
987000lb:6500,7000y7500nmi, con ZFW aproximadas626000,606000y586000lb.
Payload=ZFW−OEW; fuel inicial=MTOW−ZFW. La incertidumbre de lectura estimada
es±2000lb de ZFW y±75nmi de alcance; no es una incertidumbre estadística.

La ruta del ensayo incluye la distancia de ascenso, crucero, ascensos
escalonados y descenso. Las reservas quedan fuera de la distancia de
transporte. Se exploran nivel11000m y niveles32000/34000/36000/38000ft.
Los tiempos de transición y los niveles inicial/final son hipótesis propias.

Boeing publica M0.855, ascensos de2000ft, ISA y viento cero. El mapa heredado
llega a M0.85: se conserva ese límite y se declara la diferencia. No se ha
extrapolado silenciosamente un mapa GEnx inexistente. Las reglas exactas
de reserva del gráfico no están disponibles. El ensayo usa250nmi de
alternativo,30min de espera,3%trip y1000kg finales, como hipótesis explícitas.
El caso sin reservas es sólo un diagnóstico de consumo.

El integrador permite calcular un saldo negativo para localizar un déficit
respecto a OEW+payload. Es una **continuación matemática diagnóstica**: la
aeronave no podría continuar volando después de agotar el fuel. Los estados
así obtenidos no son una simulación de vuelo realizable.

El empuje se contrasta inicialmente con una envolvente sintética escalada al
rating de despegue: es una comparación optimista, no una ley válida de uso
continuo del motor. El factor260.2/299.8 muestra sólo una sensibilidad al
rating continuo SL; no es un deck de ascenso/crucero. EASA limita temporalmente
el rating de despegue. No se encontró TSFC absoluto de crucero público primario.

## Interpretación y comprobaciones

Se evalúan30 ejecuciones diagnósticas de misión, incluidas repeticiones de
referencia en las sensibilidades; no son30 validaciones independientes.
Se calculan9 resultados de campo (tres métodos por tres discretizaciones).
`comprobar_ensayo.py` verifica7 propiedades del adaptador, incluida su
coincidencia con `calcular_mision_4` en un caso que conserva combustible.
Pasar estas pruebas no acredita la exactitud física.

La etiqueta `factible_bajo_hipotesis` requiere fuel, capacidad, límites de
masa, empuje, CLmax y ausencia de resistencia adicional sin dimensionar.
Un resultado falso significa que estas hipótesis no reproducen el avión
conocido. No significa que el avión real sea inviable.

## Fuentes y trazabilidad

`referencias/manifest_referencias.json` identifica las fuentes, páginas,
condiciones, hashes y discrepancias. Los PDF primarios se conservan ahí y
en `codigo_4/fuentes_pdf`. Las imágenes de las curvas permiten revisar las
lecturas. `referencias/descargar_referencias.py` verifica los documentos
archivados y sólo descarga los que falten; una versión nueva puede tener
un hash distinto, lo que debe revisarse antes de sustituir la referencia.

Las curvas son orientativas de planificación, no datos para despacho. La
página de despegue presenta una discrepancia editorial747-8F/747-8;
la configuración real flaps20/30 no se reproduce de forma explícita en
los CLmax supuestos. Las comparaciones de pista son parciales y se dan
como intervalos visuales, sin error porcentual exacto.

El contraste777-300ER queda pendiente: la revisión actual del ACAP no
publica OEW. No se han utilizado pesos mínimos de curvas ACN como OEW.
