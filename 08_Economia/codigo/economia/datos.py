"""Datos de entrada del modelo económico del avión presidencial (capítulo 18).

Cada parámetro tiene tres valores (bajo, nominal y alto), el año del dólar en que
se expresan y la fuente. Los valores sin fuente pública son hipótesis de diseño y
se marcan con la fuente "H". El modelo trabaja en dólares constantes de 2026; los
valores de otros años se escalan con el IPC-U de la BLS (tabla IPC).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Parametro:
    nombre: str          # nombre definido de Excel (sin espacios)
    etiqueta: str
    unidad: str
    bajo: float
    nominal: float
    alto: float
    anio: int | None     # año del dólar; None si no es un importe o ya está en 2026
    fuente: str          # identificador de la hoja Fuentes ("H" = hipótesis)


@dataclass(frozen=True)
class Seccion:
    titulo: str
    parametros: tuple[Parametro, ...]


P = Parametro

SECCIONES: tuple[Seccion, ...] = (
    Seccion("Programa y flota", (
        P("n_av", "Aeronaves de la flota", "ud", 2, 2, 2, None, "M1"),
        P("anio_inicio", "Año de inicio del programa", "año", 2027, 2027, 2027, None, "H"),
        P("anios_des", "Duración de desarrollo y conversión", "años", 5, 5, 5, None, "H"),
        P("vida", "Vida en servicio", "años", 30, 30, 30, None, "H"),
    )),
    Seccion("Adquisición y conversión (por avión)", (
        P("celula", "Célula 747-8I usada", "M USD", 120, 135, 150, 2024, "F1"),
        P("c_estructura", "Estructura, receptáculo UARRSI y radomo", "M USD", 60, 80, 110, None, "H"),
        P("c_mando", "Mando, SATCOM y redes segregadas", "M USD", 300, 400, 550, None, "H"),
        P("c_hemp", "Protección HEMP", "M USD", 100, 150, 220, None, "H"),
        P("c_autoprot", "Autoprotección", "M USD", 35, 50, 70, None, "H"),
        P("c_energia", "Segunda APU y generación eléctrica", "M USD", 20, 30, 45, None, "H"),
        P("c_embarque", "Escaleras y cargador propios", "M USD", 6, 10, 15, None, "H"),
        P("c_pintura", "Pintura exterior", "M USD", 0.175, 0.2, 0.3, 2023, "F9"),
        P("interior_m2", "Acabado VVIP por m² equivalente", "M USD/m²", 0.7881, 0.9829, 1.1774, 2021, "F2"),
    )),
    Seccion("Programa (flota completa)", (
        P("nre", "Ingeniería no recurrente y certificación", "M USD", 1500, 2000, 3000, None, "H"),
        P("contingencia", "Contingencia sobre conversión e ingeniería", "%", 0.0, 0.10, 0.20, None, "F24"),
        P("repuestos", "Repuestos iniciales", "% recurrente", 0.08, 0.10, 0.15, None, "H"),
        P("n_motor_rep", "Motores de repuesto", "ud", 1, 2, 2, None, "H"),
        P("motor", "Motor GEnx-2B67", "M USD", 12, 12, 12, 2009, "F8"),
        P("form_ini", "Formación inicial por persona", "USD", 20000, 30000, 50000, None, "H"),
        P("infra", "Hangar e instalaciones", "M USD", 0, 0, 150, None, "H"),
        P("retirada", "Retirada neta", "% adquisición", 0.0, 0.01, 0.02, None, "H"),
    )),
    Seccion("Operación", (
        P("horas_av", "Horas de vuelo por avión y año", "h", 350, 450, 550, None, "H"),
        P("comb_md1", "Combustible consumido en la MD-1", "t", 94.08, 108.33, 120.77, None, "M2"),
        P("t_md1", "Tiempo de vuelo de la MD-1", "h", 12.40, 12.40, 12.40, None, "M2"),
        P("p_comb", "Precio del combustible JP-8 (bajo: EIA 2025)", "USD/gal", 2.114, 3.67, 4.18, None, "F12"),
        P("densidad", "Densidad del combustible", "kg/L", 0.80, 0.80, 0.80, None, "F14"),
        P("cpfh_sost", "Sostenimiento por hora, sin combustible", "USD/h", 120000, 150000, 180000, None, "H"),
        P("seguro_tasa", "Seguro de casco equivalente", "%/año", 0.0015, 0.002, 0.003, None, "H"),
    )),
    Seccion("Personal", (
        P("tripulacion", "Tripulantes por tripulación", "pers.", 30, 30, 30, None, "M3"),
        P("n_trip", "Tripulaciones completas por avión", "ud", 1.5, 2, 2.5, None, "H"),
        P("coste_trip", "Coste compuesto medio por tripulante", "USD/año", 150000, 180000, 220000, 2025, "F15"),
        P("mecanicos", "Personal de mantenimiento por avión", "pers.", 40, 50, 65, None, "H"),
        P("coste_mec", "Coste compuesto medio por mecánico", "USD/año", 110000, 130000, 150000, 2025, "F15"),
        P("form_rec", "Formación recurrente por persona", "USD/año", 10000, 15000, 25000, None, "H"),
    )),
    Seccion("Misiones", (
        P("viajes", "Viajes oficiales largos por año", "ud", 15, 20, 25, None, "H"),
        P("noches", "Noches en destino por viaje", "noches", 2, 3, 4, None, "H"),
        P("dieta", "Dieta diaria en Tokio", "USD/día", 468, 468, 468, None, "F16"),
        P("ocupantes", "Ocupantes", "pers.", 101, 101, 101, None, "M3"),
        P("comidas", "Comidas por ocupante y tramo", "ud", 2, 3, 3, None, "H"),
        P("p_comida", "Coste por comida", "USD", 40, 60, 100, None, "H"),
        P("handling", "Servicios en tierra por escala", "USD", 10000, 15000, 30000, None, "H"),
        P("mtow", "Masa máxima al despegue", "t", 337.3, 337.3, 337.3, None, "M2"),
        P("md2_recibido", "MD-2: combustible recibido en 72 h", "t", 428.2, 445.0, 461.5, None, "M4"),
        P("md2_inicial", "MD-2: combustible al despegue", "t", 132.6, 132.6, 132.6, None, "M4"),
        P("md2_final", "MD-2: combustible al aterrizar", "t", 45.6, 42.1, 38.7, None, "M4"),
        P("md2_horas", "MD-2: duración", "h", 72, 72, 72, None, "M1"),
        P("salidas_kc", "MD-2: salidas de cisterna", "ud", 10, 10, 10, None, "M4"),
        P("h_salida_kc", "MD-2: horas por salida de cisterna", "h", 4, 5, 6, None, "H"),
        P("tarifa_kc46", "Tarifa horaria del KC-46A", "USD/h", 15096, 15096, 15096, None, "F10"),
    )),
    Seccion("Tasas en régimen civil equivalente", (
        P("jpy_usd", "Tipo de cambio", "JPY/USD", 150, 150, 150, None, "H"),
        P("t_aterrizaje", "Haneda: aterrizaje internacional", "JPY/t", 2600, 2600, 2600, None, "F17"),
        P("t_parking", "Estacionamiento por día (más de 101 t)", "JPY/t", 70, 70, 70, None, "F17"),
        P("t_nav_aerod", "Navegación: término de aeródromo", "JPY", 38800, 38800, 38800, None, "F18"),
        P("t_nav_ruta", "Navegación: término en ruta", "JPY/100 km", 5300, 5300, 5300, None, "F18"),
        P("d_ruta_jp", "Recorrido en ruta en el FIR de Japón", "km", 1000, 1000, 1000, None, "F18"),
        P("t_nav_ocean", "Navegación: término oceánico", "JPY", 13000, 13000, 13000, None, "F18"),
    )),
    Seccion("Parámetros económicos", (
        P("tasa_desc", "Tasa de descuento real", "%", 0.02, 0.02, 0.02, None, "F21"),
        P("usd_eur", "Tipo de cambio", "USD/EUR", 1.13, 1.13, 1.13, None, "F23"),
    )),
)

# IPC-U, media anual de EE. UU. (1982-84 = 100). 2026: media de enero a octubre.
IPC: dict[int, float] = {
    2009: 214.537,
    2017: 245.120,
    2018: 251.107,
    2021: 270.970,
    2023: 304.702,
    2024: 313.689,
    2025: 321.9,
    2026: 332.8,
}

# Zonas de cabina con acabado: (zona, área en m², clase de acabado). Capítulo 11.
ZONAS_CABINA: tuple[tuple[str, float, str], ...] = (
    ("Suite presidencial", 26, "A"),
    ("Despacho presidencial", 23, "A"),
    ("Sala de conferencias", 25, "A"),
    ("Centro de comunicaciones", 37, "B"),
    ("Estado mayor", 47, "B"),
    ("Unidad médica", 22, "B"),
    ("Seguridad", 24, "B"),
    ("Descanso de relevo", 28, "B"),
    ("Prensa y acompañantes", 25, "B"),
    ("Descanso de la tripulación de vuelo", 9, "B"),
    ("Cocinas, aseos y escaleras", 29, "C"),
)

# Factor de acabado por clase (hipótesis): A presidencial, B trabajo y descanso, C servicio.
CLASES_ACABADO: dict[str, tuple[str, float]] = {
    "A": ("Presidencial", 1.5),
    "B": ("Trabajo y descanso", 0.8),
    "C": ("Servicio", 1.0),
}

# Reparto del acabado por partidas (hipótesis).
PARTIDAS_INTERIOR: tuple[tuple[str, float], ...] = (
    ("Mobiliario y ebanistería", 0.30),
    ("Tapizados, moquetas y revestimientos", 0.15),
    ("Iluminación, entretenimiento y conectividad de cabina", 0.20),
    ("Cocinas, aseos y equipo médico", 0.10),
    ("Ingeniería, certificación e integración del interior", 0.25),
)

# Fuentes: id -> (clave de la memoria, descripción, estado de verificación).
FUENTES: tuple[tuple[str, str, str, str], ...] = (
    ("M1", "-", "Requisitos RG-03 y RG-07 de la memoria", "Memoria"),
    ("M2", "-", "Verificación de la MD-1, tabla de misión nominal a M 0.85", "Memoria"),
    ("M3", "-", "Requisitos RF-01 a RF-06 de la memoria", "Memoria"),
    ("M4", "-", "Verificación de la MD-2, factores de resistencia 1.00, 1.05 y 1.10", "Memoria"),
    ("F1", "reuters_korean_snc_2024", "Korean Air vende cinco 747-8I a SNC por 918 000 M KRW (≈ 674 M USD)", "Prensa"),
    ("F2", "bjt_bbj7478_2021", "Business Jet Traveler: 747-8 nuevo a 378 M USD más interior; acabado de jefe de Estado hasta ≈ 2/3 · 10⁹ USD por avión", "Prensa"),
    ("F4", "dod_vc25b_msar_pb2027", "VC-25B MSAR PB 2027: 5280.1 M USD de programa", "Pendiente de verificar"),
    ("F5", "usaf_vc25b_contract_2018", "Contrato de precio fijo del VC-25B: 3900 M USD", "Verificado"),
    ("F6", "dn_saoc_contract_2024", "Contrato E-4C SAOC: 13 000 M USD", "Prensa"),
    ("F7", "afm_qatar_af1_2025", "Conversión del 747-8 de Catar: menos de 400 M USD", "Prensa"),
    ("F8", "ge_genx_korean_2009", "GE: más de 240 M USD por los motores de cinco 747-8I (20 motores)", "Verificado"),
    ("F9", "cnbc_paint_2023", "Pintura de un avión, media: 175 000-200 000 USD", "Prensa"),
    ("F10", "dod_rates_fy2026", "DoD FY2026 Reimbursement Rates: E-4B 178 924 USD/h; KC-46A 15 096 USD/h", "Pendiente de verificar"),
    ("F11", "twz_vc25a_cpfh_2022", "VC-25A: 177 843 USD/h en FY2021", "Prensa"),
    ("F12", "dla_standard_prices_fy2026", "DLA Energy: JP-8 a 3.67 USD/gal (FY2026), 4.18 USD/gal en ala", "Pendiente de verificar"),
    ("F13", "eia_jet_fuel_gulf", "EIA: queroseno de aviación en la Costa del Golfo, media de 2025: 2.114 USD/gal", "Pendiente de verificar"),
    ("F14", "astm_d1655", "ASTM D1655: densidad de 775 a 840 kg/m³ a 15 °C", "Norma, no consultada"),
    ("F15", "dod_composite_rates_fy2025", "DoD FY2025 Military Composite Standard Pay Rates (O-6: 313 572 USD/año)", "Pendiente de verificar"),
    ("F16", "dos_per_diem_2026", "Departamento de Estado: Tokio, 346 + 122 USD/día", "Verificado"),
    ("F17", "mlit_aip_gen41", "AIP Japón GEN 4.1: aterrizaje en Haneda 2600 JPY/t; exención de aeronaves oficiales", "Verificado"),
    ("F18", "mlit_aip_gen42", "AIP Japón GEN 4.2: tasas de navegación; exención de aeronaves oficiales", "Verificado"),
    ("F19", "ecfr_14cfr187_51", "14 CFR 187.51(c): sin tasa de sobrevuelo para vuelos del Gobierno de EE. UU.", "Verificado"),
    ("F20", "gao_17_797sp", "GAO: principio de autoseguro de los bienes federales", "Verificado"),
    ("F21", "omb_a94_appc_2026", "OMB A-94, apéndice C 2026: tasa real a 30 años del 2.0 %", "Verificado"),
    ("F22", "bls_cpi_u", "BLS: IPC-U, medias anuales", "Verificado"),
    ("F23", "bof_eurusd_2025", "BCE (vía Banco de Finlandia): 1.13 USD/EUR, media de 2025", "Verificado"),
    ("F24", "gao_20_195g", "GAO-20-195G: guía de estimación de costes; contingencia según el nivel de confianza", "Verificado"),
    ("F25", "gao_12_340", "GAO-12-340: el O&S supone ≈ 70 % del coste de un sistema de armas", "Verificado"),
    ("H", "-", "Hipótesis de diseño, sin fuente pública; se acota con el escenario bajo y alto", "Hipótesis"),
)

# Referencias de contraste (M USD de su año).
CONTRASTE_PROGRAMA: tuple[tuple[str, float, int, str], ...] = (
    ("VC-25B, coste del programa (2 aviones)", 5280.1, 2026, "F4"),
    ("VC-25B, contrato de precio fijo de 2018", 3900.0, 2018, "F5"),
    ("E-4C SAOC, contrato de 2024 (flota sin publicar)", 13000.0, 2024, "F6"),
    ("Conversión del 747-8 de Catar (1 avión)", 400.0, 2025, "F7"),
)
