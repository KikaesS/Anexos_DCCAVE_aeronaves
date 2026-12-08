# Métodos históricos y selectores

Las leyes publicadas, tablas típicas, rangos y lecturas de figuras se distinguen en el catálogo. No todos los métodos son regresiones. Una figura de categorías Swet/S no se trata como una nube estadística.

Datos editables: `datos/raymer/catalogo.json`, `datos/raymer/edicion_6/*.csv`, `datos/raymer/edicion_7/*.csv`. Gráficas: `datos/raymer/graficas/`; recortes originales: `graficas_originales/`. Los cambios de CSV se detectan por hash y se anuncian como variante del usuario.

La edición6 tiene 40 entradas de método; la7, 9. Esto es un inventario, no una afirmación de que se apliquen todos simultáneamente.

No se rellenan lagunas de7 con6. Los coeficientes FPS requieren lb/lbf, ft y lb/ft² según la fórmula. Las tablas métricas redondeadas se conservan como las publica el libro. We y OEW no son sinónimos.

## Selectores por parámetro

|Ruta JSON|Significado|Métodos históricos permitidos|
|---|---|---|
|aerodinamica.ar|Alargamiento del ala (AR)|ar|
|aerodinamica.e|Eficiencia de Oswald|oswald|
|aerodinamica.swet_s|Relación superficie mojada / alar|swet_s|
|aerodinamica.cfe|Coeficiente de fricción equivalente|cf_equivalente|
|aerodinamica.k_ld|Factor histórico K de L/D|k_ld|
|aerodinamica.ld_max|L/D máximo de referencia|ld_maximo|
|aerodinamica.cd0|CD0 limpio|cd0, cd0_desde_ldmax|
|geometria.taper|Estrechamiento del ala|taper_tipico, taper_grafica|
|geometria.espesor_relativo|Espesor relativo del ala|espesor_grafica|
|geometria.flecha_cuarto_cuerda_deg|Flecha a 1/4 de cuerda [°]||
|geometria.longitud_fuselaje_m|Longitud del fuselaje [m]|longitud_fuselaje|
|geometria.vh|Volumen de cola horizontal|volumen_cola_h|
|geometria.vv|Volumen de cola vertical|volumen_cola_v|
|geometria.ar_horizontal|Alargamiento de cola horizontal|ar_cola_horizontal|
|geometria.ar_vertical|Alargamiento de cola vertical|ar_cola_vertical|
|geometria.taper_horizontal|Estrechamiento de cola horizontal|taper_cola_horizontal|
|geometria.taper_vertical|Estrechamiento de cola vertical|taper_cola_vertical|
|seleccion.tw_min|T/W mínimo de referencia|tw_referencia, tw_tipico|
|seleccion.ws_objetivo_n_m2|W/S objetivo [N/m²]|ws_tipico|
|masas.fraccion_vacio|Fracción vacía We/W0 (sin crew)|fraccion_vacio_basica, fraccion_vacio_refinada|
|masas.vacio_sin_crew_kg|Masa vacía We manual [kg]||
|propulsion.tsfc_crucero_h_inv|TSFC de crucero [1/h]|tsfc_crucero|
|aerodinamica.cd0_to|CD0 to||
|aerodinamica.cd0_landing|CD0 landing||
|aerodinamica.cd0_approach|CD0 approach||
|aerodinamica.clmax_clean|CLmax clean|clmax_limpio, clmax_limpio_tipico, clmax_grafica|
|aerodinamica.clmax_to|CLmax to|clmax_dispositivos, clmax_aterrizaje_tipico, clmax_grafica|
|aerodinamica.clmax_landing|CLmax landing|clmax_dispositivos, clmax_aterrizaje_tipico, clmax_grafica|
|aerodinamica.clmax_approach|CLmax approach|clmax_dispositivos, clmax_aterrizaje_tipico, clmax_grafica|
|aerodinamica.factor_forma_ala|Factor de forma ala|factor_forma_ala|
|aerodinamica.factor_forma_fuselaje|Factor de forma fuselaje|factor_forma_fuselaje|
|aerodinamica.factor_forma_nacela|Factor de forma nacela|factor_forma_nacela|

## Funciones académicas: entradas que deben aportarse

Los argumentos sin valor por defecto son obligatorios. Las unidades aparecen en los nombres y comentarios de cada función. Cada bloque se configura en `academicos`; para el caso actual los ausentes quedan `pendiente_datos`. No se activan usando valores supuestos ocultos.

- `mac_multitramo(paneles)`
- `pendiente_datcom(ar, mach, flecha_50_deg, eta_perfil=1.0, s_expuesta_s=1.0, factor_fuselaje=1.0)`
- `aleron_datcom(cf_c, s_afectada_s, cl_alpha, cl_delta_perfil, kf, flecha_bisagra_deg, y_medio_sobre_b, *, s_alerones_s=None, cl_p=None, delta_deg=10.0, velocidad_m_s=None, b_m=None, huelgo=False)`
- `aeroelasticidad_aleron(q, s, b, kt_nm_rad, cl_p, cl_da, cl_theta, ratio_xp_yp, ratio_xa_ya, ratio_xt_yt, delta_deg)`
- `scissors(x_cg, cl, cm0, xa, aw, ah, eta_h, downwash, lh_mac, clh_min, clh_max, margen_estatico=0.05, ch_alpha=None, ch_delta=None, cl_delta_e=None)`
- `derivadas_vtp(sv_s, lv_b, zv_b, a_v, eta_v, sidewash, tau_r)`
- `trim_lateral(derivadas, masa_kg, q, s, b, momento_motor_nm=0.0, phi_deg=0.0, cy_externo=0.0, cl_externo=0.0)`
- `trim_viento_cruzado(derivadas, masa_kg, q, s, b, tas_m_s, viento_desde_derecha_m_s, momento_motor_nm=0.0, limite_banco_deg=5.0, limite_aleron_deg=20.0, limite_timon_deg=25.0)`
- `cabina_lopa(npax, asientos_fila, ancho_asiento_m, paso_m, pasillos, ancho_pasillo_m, longitud_servicios_m, holgura_lateral_m=0.1, cubiertas=1)`
- `tren_estatico(masa_kg, x_cg, z_cg, x_nose, x_main, via_m, x_cola=None, h_cola=None)`
- `lifting_line(s, b, taper, alpha_deg, alpha0_deg=0.0, torsion_punta_deg=0.0, mach=0.0, n=20, eliptica=False)`
- `viga_fem(longitud_m, ei_n_m2, carga_n_m=0.0, carga_punta_n=0.0, elementos=20, masa_lineal_kg_m=None)`
- `modos_lineales(matrix)`
- `balance_sistemas(cargas, capacidad_generador_kw, numero_generadores, horas, masa_agua_persona_dia_kg=0.0, personas=0)`
- `costes_partidas(partidas, numero_aviones)`
- `importar_polar(path, referencia_area_m2)`
