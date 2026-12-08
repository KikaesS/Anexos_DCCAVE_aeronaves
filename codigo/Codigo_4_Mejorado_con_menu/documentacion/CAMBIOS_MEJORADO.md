# Cambios de esta distribución

- Se parte de4 y se migran las correcciones5.1 sin alterar esas carpetas. PROCEDENCIA_CODIGO.json conserva hashes y procedencia.
- Se separan first_order, initial_sizing e integrado. Initial sizing deja de ser un alias de integrado: usa polar y CL medio, o integración analítica de crucero como contraste.
- Carga de requisitos/selector/misión por archivos, interfaz de selección, perfiles y snapshot reproducible. La selección TSFC ya no queda tapada por un valor de fase anterior. Los valores ausentes del perfil manual conservan su selector.
- Se separan alcance nominal, reserva por tiempo y alternativo; reserva temporal real en el integrado. Se registra la convención en resultados.
- We, crew, equipos y margen de integración OEW se contabilizan una vez. Se mantiene factor de calibración documental explícito.
- Se corrige el alias de categoría de carga alar histórica para transportes. No se modifican los coeficientes publicados para hacer coincidir resultados.
- Excel se lee/recalcula sin tocar el original; soporte de fórmulas compartidas y comprobación de239cachés. Banco Loftin armonizado separado de comparación Raymer. Balance negativo de hoja se informa como no físico.
- Se añaden herramientas de temas2–6: MAC multitramo, DATCOM, alerones, aeroelasticidad2×2, scissors fijo/libre, VTP/trim lateral/viento cruzado, LOPA y tren. Prandtl, viga1D/modos, sistemas/costes y polar externa requieren sus datos.
- MD2 fija el avión de MD1, comprueba seis intervalos y30min de reserva, incluye consumo de TO/ascenso dentro de72h, cinco contactos y fallo sin redimensionar. Contactos continuos incluyen consumo y caudal; agotamiento es un evento físico.
- Se reproducen siete casos Zara y se comparan los cuatro publicados después de calcular. Se generan convergencia, matching, polar, scissors, cargas y MD2 en PNG/SVG.
- Se separa cobertura de método, evaluación de caso y validación externa. Los informes históricos de5 están archivados como antecedentes.

Limitaciones relevantes: Tsfc=.570/.456 y factor de vacío1.05 son la pareja/calibración del PDF, no mediciones GEnx. El receptor con incremento CD0=0 sólo reproduce la polar documental; el diseño operativo debe declarar su arrastre real. Swet/S=6.0 del PDF y≈6.3 de figura6 son casos distintos. La envolvente4F exige65≤b<80m. Los primeros balances que no la cumplen no se etiquetan como aeronave final viable.
