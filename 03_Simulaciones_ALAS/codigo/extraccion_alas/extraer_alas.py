"""Extrae los resultados numéricos de ALAS a un Excel con una hoja por capítulo.

Lee, para cada ejecución, design_database.json, run.log, los barridos de AVL,
los diagnósticos y la capa límite de MSES, la cabina (payload_layout.json), el
perfil de raíz y las gráficas SVG (anotaciones, curvas digitalizadas y tablas
de la hoja de carga y centrado). Reparte cada resultado en el capítulo de la
memoria donde se usa; lo que no encaja en ninguno va a la hoja «Sin asignar».

Uso (desde Trabajo_DCCAVE):
    python 03_Simulaciones_ALAS/codigo/extraccion_alas/extraer_alas.py
    python 03_Simulaciones_ALAS/codigo/extraccion_alas/extraer_alas.py --ejecucion "Sin calibrar=RUTA" \\
        --ejecucion "Calibrado=RUTA" --salida 03_Resultados/ALAS/resultados.xlsx
"""
from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))

import graficas  # noqa: E402
import lectores  # noqa: E402
from lectores import Aviso, Escalar, Tabla  # noqa: E402

RAIZ = _RP("")
SALIDAS = RAIZ / "03_Resultados" / "ALAS_v1.3"
EJECUCIONES_POR_DEFECTO = [
    ("Sin calibrar", SALIDAS / "b747_8i_sin_calibrar_20261017"),
    ("Calibrado", SALIDAS / "b747_8i_calibrado"),
]
SALIDA_POR_DEFECTO = RAIZ / "03_Resultados" / "ALAS_v1.3" / "resultados_alas_747_8i.xlsx"

# ── Capítulos de la memoria ─────────────────────────────────────────────────
CAPITULOS: dict[str, tuple[str, str]] = {
    "08": ("08 Primer orden", "Capítulo 8. Dimensionado de primer orden"),
    "09": ("09 Punto de diseño", "Capítulo 9. Punto de diseño"),
    "10": ("10 Dimensionado inicial", "Capítulo 10. Dimensionado inicial y planta propulsora"),
    "11": ("11 Fuselaje y cabina", "Capítulo 11. Fuselaje, cabina y bodega"),
    "12": ("12 Ala", "Capítulo 12. Diseño del ala"),
    "13": ("13 Hipersust. y mandos", "Capítulo 13. Dispositivos hipersustentadores y superficies de control del ala"),
    "14": ("14 Empenaje preliminar", "Capítulo 14. Empenaje: estimación preliminar"),
    "15": ("15 Tren de aterrizaje", "Capítulo 15. Tren de aterrizaje"),
    "16": ("16 Masas y centrado", "Capítulo 16. Masas por componentes y centrado"),
    "17": ("17 HTP", "Capítulo 17. Estabilizador horizontal: dimensionado final"),
    "18": ("18 VTP", "Capítulo 18. Estabilizador vertical: dimensionado final"),
    "19": ("19 Modelo aerodinámico", "Capítulo 19. Modelo aerodinámico y geométrico"),
    "20": ("20 Misión y actuaciones", "Capítulo 20. Análisis de misión y actuaciones"),
    "A": ("Ampliaciones", "Ampliaciones: diagrama V-n y estructura del ala"),
    "X": ("Sin asignar", "Resultados sin capítulo asignado"),
}

# Primera regla que coincide; el orden importa.
REGLAS_CLAVE: list[tuple[str, str]] = [
    (r"^svg\.control_surfaces\.v[hv]$", "14"),
    (r"^entrada\.requirements\.", "17"),
    (r"^entrada\.", "13"),
    (r"^weights\.mtow", "08"),
    (r"^weights\.flops_mass_buildup\.wing_composite", "16"),
    (r"^weights\.flops_mass_buildup", "10"),
    (r"^weights\.", "16"),
    (r"^feasibility\.mass_balance\.(tanks|unusable_fuel|usable_capacity|geometric_calibration)", "12"),
    (r"^feasibility\.mass_balance", "16"),
    (r"^feasibility\.fuel_loading\.design_takeoff_loading", "10"),
    (r"^feasibility\.", "20"),
    (r"^geometry\.(h_stab|v_stab)", "14"),
    (r"^geometry\.fuselage", "11"),
    (r"^geometry\.(takeoff_|analysis_)", "10"),
    (r"^geometry\.", "12"),
    (r"^design_vector\.fuselage", "11"),
    (r"^design_vector\.tail", "14"),
    (r"^design_vector\.", "12"),
    (r"^aerodynamics\.(static_margin|trimmed_design_point\.(trim_ih|cm_residual))", "17"),
    (r"^aerodynamics\.", "19"),
    (r"^cpacs\.", "19"),
    (r"^metadata\.", "19"),
    (r"^cabina\.", "11"),
    (r"^mses\.", "12"),
    (r"^runlog\.(cruise_alpha|cruise_cl|cruise_cd|l_d|polar|cd0|k_factor|oswald|aspect)", "19"),
    (r"^runlog\.(aero_static|trimmed|model_cg|aft_cg|cg_reference)", "17"),
    (r"^runlog\.(mtow|oew|payload|fuel|systems_mass)", "10"),
    (r"^runlog\.(wing_structure|fuselage_struct|physical)", "16"),
    (r"^runlog\.fuselage_length", "11"),
    (r"^runlog\.(span|wing_area|taper|root_break|wing_break|sweep)", "12"),
    (r"^runlog\.cruise_force", "20"),
    (r"^runlog\.mses", "12"),
    (r"^runlog\.wingbox", "A"),
    (r"^runlog\.cpacs", "19"),
]

GRAFICA_CAP: dict[str, str] = {
    "matching_chart": "09",
    "payload_range": "10", "propulsion_altitude_sweep": "10", "propulsion_bpr_sensitivity": "10",
    "propulsion_carpet_plot": "10", "propulsion_cycle_summary": "10",
    "propulsion_efficiency_decomposition": "10",
    "cabin_payload": "11", "cabin_section": "11",
    "airfoil_comparison": "12", "airfoil_evolution": "12", "airfoil_reynolds": "12",
    "planform_comparison": "12", "span_loading": "12", "fuel_volume_check": "12",
    "mses_convergence": "12", "mses_cp_contours": "12", "mses_mach_contours": "12", "mses_pressure": "12",
    "control_surfaces": "13",
    "landing_gear_planform": "15",
    "mass_breakdown": "16", "mass_distribution": "16", "cg_envelope": "16",
    "stability_side_view": "17",
    "dynamic_modes": "18",
    "aero_panel": "19", "drag_breakdown": "19", "polar_comparison": "19", "model_comparison": "19",
    "vlm_flow": "19", "openvsp_cad_preview": "19", "vspaero_load_distribution": "19",
    "vspaero_polar": "19", "vspaero_wake_convergence": "19", "threeview": "19",
    "wireframe_empennage": "19", "wireframe_fuselage": "19", "wireframe_wing": "19",
    "mission_aero_coefficients": "20", "mission_aero_forces": "20", "mission_drag_components": "20",
    "mission_flight_path": "20", "mission_profile": "20", "mission_route_2d": "20",
    "mission_route_3d": "20", "mission_velocities": "20", "lto_arrival": "20", "lto_departure": "20",
    "vn_diagram": "A", "structures_loads": "A", "structures_modes": "A", "structures_patran": "A",
    "structures_sizing": "A", "structures_stress": "A", "structures_vibration": "A",
}

# Curvas que no se digitalizan, con el motivo (se declara en la hoja de fuentes).
CURVAS_EXCLUIDAS = {
    "threeview": "Dibujo de la geometría (unos 12 800 puntos); la geometría completa está en el CPACS y en el script de OpenVSP.",
}

REGLAS_AVISO: list[tuple[str, str]] = [
    (r"nose-gear|tail-scrape|turnover|tip-back", "15"),
    (r"landing mass|arrival mass", "20"),
    (r"payload", "11"),
    (r"OEI", "18"),
    (r"structure|wing response|NASTRAN|FE primary|beam", "A"),
    (r"CG|centre of gravity|MAC", "16"),
]

NOMBRES: dict[str, str] = {
    "weights.mtow_kg": "Masa máxima al despegue, MTOW",
    "weights.mtow_limit_kg": "Límite de MTOW",
    "runlog.oew": "Masa en vacío operativa, OEW",
    "runlog.mtow_specified": "MTOW especificada",
    "runlog.mtow_computed": "MTOW calculada",
    "runlog.payload": "Carga de pago",
    "runlog.fuel": "Combustible a MTOW",
    "runlog.wing_structure": "Estructura del ala (FLOPS)",
    "runlog.fuselage_struct": "Estructura del fuselaje (FLOPS)",
    "runlog.physical_cg_x": "Posición del centro de gravedad, x",
    "runlog.cruise_cl": "Coeficiente de sustentación de crucero, CL",
    "runlog.cruise_cd": "Coeficiente de resistencia de crucero, CD",
    "runlog.l_d_cruise": "Eficiencia de crucero, L/D",
    "runlog.cd0_clean_fit": "Resistencia parásita limpia, CD0 (ajuste de la polar)",
    "runlog.k_factor": "Factor de resistencia inducida, k",
    "runlog.oswald_e": "Factor de Oswald, e",
    "runlog.aspect_ratio": "Alargamiento, A",
    "runlog.aero_static_marg": "Margen estático aerodinámico",
    "runlog.span": "Envergadura, b",
    "runlog.wing_area": "Superficie alar, S",
    "runlog.taper_ratio": "Estrechamiento, λ",
    "runlog.fuselage_length": "Longitud del fuselaje",
    "geometry.reference_area_m2": "Superficie de referencia, Sref",
    "geometry.mean_aerodynamic_chord_m": "Cuerda media aerodinámica, MAC",
    "geometry.h_stab_area_m2": "Superficie del estabilizador horizontal, SH",
    "geometry.v_stab_area_m2": "Superficie del estabilizador vertical, SV",
    "aerodynamics.static_margin": "Margen estático (fracción de la MAC)",
    "aerodynamics.trimmed_design_point.trim_ih_deg": "Calaje del estabilizador para trimar, iH",
    "aerodynamics.cd0_cruise": "CD0 de crucero",
    "aerodynamics.oswald_efficiency": "Factor de Oswald, e",
    "feasibility.fuel_loading.usable_capacity_kg": "Capacidad de combustible utilizable",
    "feasibility.fuel_loading.dispatch.plan.trip.kg": "Combustible de viaje",
    "feasibility.fuel_loading.dispatch.plan.contingency.kg": "Combustible de contingencia (10 % del tiempo)",
    "feasibility.fuel_loading.dispatch.plan.alternate.kg": "Combustible al alternativo",
    "feasibility.fuel_loading.dispatch.plan.final_reserve.kg": "Reserva final (30 min de espera)",
    "feasibility.fuel_loading.dispatch.plan.block_fuel_kg": "Combustible de bloque",
    "feasibility.fuel_loading.dispatch.plan.trip_time_s": "Tiempo de viaje",
    "feasibility.fuel_loading.dispatch.route_distance_m": "Distancia de la ruta",
    "svg.payload_range.B.alcance": "Codo de MZFW: alcance",
    "svg.payload_range.B.carga_de_pago": "Codo de MZFW: carga de pago",
    "svg.payload_range.C.alcance": "Codo de capacidad de combustible: alcance",
    "svg.payload_range.C.carga_de_pago": "Codo de capacidad de combustible: carga de pago",
    "svg.payload_range.D.alcance": "Alcance sin carga de pago",
    "svg.control_surfaces.vh": "Coeficiente de volumen horizontal, VH",
    "svg.control_surfaces.vv": "Coeficiente de volumen vertical, VV",
    "weights.flops_mass_buildup.inputs.engine_count": "Número de motores",
    "weights.flops_mass_buildup.inputs.rated_thrust_per_engine_n": "Empuje de despegue por motor",
}

G0 = 9.80665


def capitulo_de_clave(clave: str) -> str:
    for patron, cap in REGLAS_CLAVE:
        if re.search(patron, clave):
            return cap
    if clave.startswith("svg."):
        return GRAFICA_CAP.get(clave.split(".")[1], "X")
    return "X"


def capitulo_de_aviso(texto: str) -> str:
    for patron, cap in REGLAS_AVISO:
        if re.search(patron, texto):
            return cap
    return "X"


def nombre_de(clave: str) -> str:
    if clave in NOMBRES:
        return NOMBRES[clave]
    partes = [p for p in re.split(r"\.(?![^\[]*\])", clave) if p]
    partes = [p for p in partes if p not in ("runlog", "svg", "entrada")] or partes
    return " · ".join(partes[-2:]).replace("_", " ")


# ── Recogida de datos de una ejecución ──────────────────────────────────────
@dataclass
class Ejecucion:
    etiqueta: str
    carpeta: Path
    escalares: dict[str, Escalar] = field(default_factory=dict)
    avisos: list[Aviso] = field(default_factory=list)
    tablas: list[tuple[str, Tabla]] = field(default_factory=list)
    anotaciones: dict[str, list[str]] = field(default_factory=dict)
    paneles: dict[str, list[graficas.Panel]] = field(default_factory=dict)
    leidos: list[str] = field(default_factory=list)


def recoger(etiqueta: str, carpeta: Path) -> Ejecucion:
    ej = Ejecucion(etiqueta, carpeta)

    def poner(lista: list[Escalar]) -> None:
        for e in lista:
            ej.escalares.setdefault(e.clave, e)

    poner(lectores.leer_database(carpeta))
    ej.leidos.append("design_database.json")
    escalares, ej.avisos = lectores.leer_runlog(carpeta)
    poner(escalares)
    ej.leidos.append("run.log")
    avl = lectores.leer_avl(carpeta)
    if avl.filas:
        ej.tablas.append(("19", avl))
        ej.leidos.append(f"avl/*.ft ({len(avl.filas)} ángulos)")
    escalares, tablas = lectores.leer_mses(carpeta)
    poner(escalares)
    ej.tablas += [("12", t) for t in tablas]
    ej.leidos.append("mses/polar_diagnostics.json, mses/pressure_diagnostics.json, mses/bl_dump.txt")
    poner(lectores.leer_entradas(carpeta))
    escalares, cabina = lectores.leer_cabina(carpeta)
    poner(escalares)
    ej.tablas.append(("11", cabina))
    ej.leidos.append("payload_layout.json")
    perfil = lectores.leer_perfil(carpeta)
    if perfil.filas:
        ej.tablas.append(("12", perfil))
        ej.leidos.append("airfoils/optimized_root.dat")
    for svg in sorted((carpeta / "plots").glob("*.svg")):
        texto = svg.read_text(encoding="utf-8")
        nombre = svg.stem
        ej.anotaciones[nombre] = graficas.anotaciones(texto)
        poner(graficas.escalares_de_anotaciones(nombre, ej.anotaciones[nombre]))
        if nombre not in CURVAS_EXCLUIDAS:
            ej.paneles[nombre] = graficas.digitalizar(texto)
        if nombre == "cg_envelope":
            for cab, filas in graficas.tablas_carga_y_centrado(texto):
                ej.tablas.append(("16", Tabla(f"Hoja de carga y centrado: {', '.join(cab[1:3])}…",
                                              "plots/cg_envelope.svg", cab, filas)))
    ej.leidos.append(f"plots/*.svg ({len(ej.anotaciones)} gráficas)")
    return ej


# ── Escritura del libro ─────────────────────────────────────────────────────
FUENTE = "Arial"
F_NORMAL = Font(name=FUENTE, size=10)
F_TITULO = Font(name=FUENTE, size=14, bold=True)
F_BLOQUE = Font(name=FUENTE, size=11, bold=True, color="1F3864")
F_CABECERA = Font(name=FUENTE, size=10, bold=True)
F_NOTA = Font(name=FUENTE, size=9, italic=True, color="52514E")
F_ENTRADA = Font(name=FUENTE, size=10, color="0000FF")
RELLENO_CAB = PatternFill("solid", fgColor="D9E1F2")
BORDE = Border(bottom=Side(style="thin", color="A6A6A6"))


@dataclass
class Hoja:
    ws: Any
    fila: int = 1


class Libro:
    def __init__(self, ejecuciones: list[Ejecucion]) -> None:
        self.ejs = ejecuciones
        self.wb = Workbook()
        self.wb.remove(self.wb.active)
        self.indice = self.wb.create_sheet("Índice")
        self.hojas: dict[str, Hoja] = {}
        for cap, (nombre, _titulo) in CAPITULOS.items():
            self.hojas[cap] = Hoja(self.wb.create_sheet(nombre))
        self.fuentes = self.wb.create_sheet("Fuentes")
        self.celdas: dict[str, tuple[str, int]] = {}  # clave → (hoja, fila)
        self.n = len(ejecuciones)
        self.col_val = 4  # columna D: primera ejecución
        self.recuento: dict[str, dict[str, int]] = {c: {} for c in CAPITULOS}

    # utilidades
    def _cab(self, h: Hoja, textos: list[str]) -> None:
        for j, t in enumerate(textos, start=1):
            c = h.ws.cell(h.fila, j, t)
            c.font, c.fill, c.border = F_CABECERA, RELLENO_CAB, BORDE
            c.alignment = Alignment(wrap_text=True, vertical="center")
        h.fila += 1

    def _bloque(self, h: Hoja, titulo: str, nota: str = "") -> None:
        h.fila += 1
        h.ws.cell(h.fila, 1, titulo).font = F_BLOQUE
        h.fila += 1
        if nota:
            h.ws.cell(h.fila, 1, nota).font = F_NOTA
            h.fila += 1

    def _contar(self, cap: str, que: str, n: int = 1) -> None:
        self.recuento[cap][que] = self.recuento[cap].get(que, 0) + n

    def ref(self, clave: str, k: int, desde: str) -> str | None:
        """Referencia de celda al valor de la ejecución k de una clave."""
        if clave not in self.celdas:
            return None
        hoja, fila = self.celdas[clave]
        celda = f"{get_column_letter(self.col_val + k)}{fila}"
        return celda if hoja == desde else f"'{hoja}'!{celda}"

    # bloques
    def escribir_escalares(self) -> None:
        claves: list[str] = []
        for ej in self.ejs:
            claves += [c for c in ej.escalares if c not in claves]
        por_cap: dict[str, list[str]] = {c: [] for c in CAPITULOS}
        for c in claves:
            por_cap[capitulo_de_clave(c)].append(c)
        etiquetas = [e.etiqueta for e in self.ejs]
        for cap, lista in por_cap.items():
            h = self.hojas[cap]
            nombre, titulo = CAPITULOS[cap]
            h.ws.cell(1, 1, titulo + ": resultados de ALAS").font = F_TITULO
            h.ws.cell(2, 1, "Ejecuciones: " + "; ".join(f"{e.etiqueta} ({e.carpeta.name})"
                                                       for e in self.ejs)).font = F_NOTA
            h.fila = 3
            if not lista:
                continue
            self._bloque(h, "Magnitudes",
                         "Valores tal como los da ALAS; las claves «entrada.» son datos de la configuración, "
                         "no resultados. Δ compara la última ejecución con la primera.")
            cab = ["Magnitud", "Clave", "Unidad"] + etiquetas
            if self.n > 1:
                cab.append(f"Δ {etiquetas[-1]} / {etiquetas[0]}")
            self._cab(h, cab + ["Fuente"])
            for clave in lista:
                ejemplo = next(e.escalares[clave] for e in self.ejs if clave in e.escalares)
                fila = h.fila
                h.ws.cell(fila, 1, nombre_de(clave))
                h.ws.cell(fila, 2, clave)
                h.ws.cell(fila, 3, ejemplo.unidad)
                for k, ej in enumerate(self.ejs):
                    v = ej.escalares.get(clave)
                    valor = v.valor if v else None
                    if isinstance(valor, bool):
                        valor = "sí" if valor else "no"
                    h.ws.cell(fila, self.col_val + k, valor)
                if self.n > 1:
                    a = get_column_letter(self.col_val)
                    b = get_column_letter(self.col_val + self.n - 1)
                    c = h.ws.cell(fila, self.col_val + self.n,
                                  f'=IF(AND(ISNUMBER({a}{fila}),ISNUMBER({b}{fila}),{a}{fila}<>0),'
                                  f'({b}{fila}-{a}{fila})/{a}{fila},"")')
                    c.number_format = "0.0%"
                h.ws.cell(fila, self.col_val + self.n + (1 if self.n > 1 else 0), ejemplo.fuente)
                self.celdas[clave] = (nombre, fila)
                h.fila += 1
            self._contar(cap, "magnitudes", len(lista))

    def escribir_calculos(self) -> None:
        """Bloques con fórmulas que enlazan los resultados con los métodos de los apuntes."""
        etiquetas = [e.etiqueta for e in self.ejs]

        def bloque(cap: str, titulo: str, nota: str, filas: list[tuple[str, str, Any]]) -> None:
            h = self.hojas[cap]
            nombre = CAPITULOS[cap][0]
            self._bloque(h, titulo, nota)
            self._cab(h, ["Magnitud", "Expresión", "Unidad"] + etiquetas)
            for texto, unidad, formula in filas:
                h.ws.cell(h.fila, 1, texto)
                h.ws.cell(h.fila, 3, unidad)
                expresion = None
                for k in range(self.n):
                    f = formula(k, nombre)
                    if f is None:
                        continue
                    h.ws.cell(h.fila, self.col_val + k, "=" + f)
                    expresion = expresion or f
                h.ws.cell(h.fila, 2, expresion or "dato no disponible")
                h.fila += 1
            self._contar(cap, "cálculos", len(filas))

        def cociente(num: str, den: str, factor: str = "") -> Any:
            def f(k: int, hoja: str) -> str | None:
                a, b = self.ref(num, k, hoja), self.ref(den, k, hoja)
                return f"{a}/{b}{factor}" if a and b else None
            return f

        bloque("08", "Fracciones de masa (fórmulas)",
               "Equivalentes de ALAS a las fracciones del método de primer orden (Tema 1).",
               [("Fracción de masa en vacío, We/W0", "", cociente("runlog.oew", "weights.mtow_kg")),
                ("Fracción de combustible, Wf/W0", "", cociente("runlog.fuel", "weights.mtow_kg")),
                ("Fracción de carga de pago, Wp/W0", "", cociente("runlog.payload", "weights.mtow_kg"))])

        def ws_n(k: int, hoja: str) -> str | None:
            m, s = self.ref("weights.mtow_kg", k, hoja), self.ref("geometry.reference_area_m2", k, hoja)
            return f"{m}*{G0}/{s}" if m and s else None

        def tw(k: int, hoja: str) -> str | None:
            n = self.ref("weights.flops_mass_buildup.inputs.engine_count", k, hoja)
            t = self.ref("weights.flops_mass_buildup.inputs.rated_thrust_per_engine_n", k, hoja)
            m = self.ref("weights.mtow_kg", k, hoja)
            return f"{n}*{t}/({m}*{G0})" if n and t and m else None

        bloque("09", "Punto de diseño del modelo (fórmulas)",
               "Carga alar y relación empuje-peso a MTOW, para situar el modelo en el diagrama de actuaciones.",
               [("Carga alar, W/S", "kg/m²", cociente("weights.mtow_kg", "geometry.reference_area_m2")),
                ("Carga alar, W/S", "N/m²", ws_n),
                ("Relación empuje-peso, T/W", "", tw)])

        # Contraste con el ACAP (valores de entrada en azul, con su fuente).
        h = self.hojas["10"]
        nombre = CAPITULOS["10"][0]
        self._bloque(h, "Contraste con el ACAP del 747-8",
                     "Valores del ACAP en azul (entradas). Error = (ALAS − ACAP) / ACAP.")
        self._cab(h, ["Magnitud", "Clave ALAS", "Unidad", "ACAP"] + [f"Error {e}" for e in etiquetas])
        acap = [
            ("OEW", "runlog.oew", "kg", 220128, "ACAP D6-58326-3 Rev E, 2.1.2"),
            ("MTOW", "weights.mtow_kg", "kg", 447695, "ACAP D6-58326-3 Rev E, 2.1.2"),
            ("Combustible utilizable", "feasibility.fuel_loading.usable_capacity_kg", "kg", 191603,
             "ACAP D6-58326-3 Rev E, 2.1.2"),
            ("Codo de MZFW: alcance", "svg.payload_range.B.alcance", "nmi", 5900,
             "ACAP 3.2.2, lectura del gráfico ±100 nmi"),
            ("Codo de MZFW: carga de pago", "svg.payload_range.B.carga_de_pago", "t", 75.16,
             "MZFW − OEW, ACAP 2.1.2"),
            ("Codo de capacidad: alcance", "svg.payload_range.C.alcance", "nmi", 8000,
             "ACAP 3.2.2, lectura del gráfico ±100 nmi"),
            ("Codo de capacidad: carga de pago", "svg.payload_range.C.carga_de_pago", "t", 36.15,
             "ACAP 3.2.2, ZFW leída ≈ 565 000 lb"),
        ]
        for texto, clave, unidad, valor, fuente in acap:
            h.ws.cell(h.fila, 1, texto)
            h.ws.cell(h.fila, 2, clave)
            h.ws.cell(h.fila, 3, unidad)
            c = h.ws.cell(h.fila, 4, valor)
            c.font = F_ENTRADA
            c.comment = Comment(f"Fuente: {fuente}", "extraer_alas")
            for k in range(self.n):
                r = self.ref(clave, k, nombre)
                if r:
                    e = h.ws.cell(h.fila, 5 + k, f"=({r}-D{h.fila})/D{h.fila}")
                    e.number_format = "0.0%"
            h.fila += 1
        self._contar("10", "cálculos", len(acap))

    def escribir_avisos(self) -> None:
        por_cap: dict[str, list[tuple[str, Aviso]]] = {}
        for ej in self.ejs:
            for a in ej.avisos:
                por_cap.setdefault(capitulo_de_aviso(a.texto), []).append((ej.etiqueta, a))
        for cap, lista in por_cap.items():
            h = self.hojas[cap]
            self._bloque(h, "Avisos de la verificación física de ALAS (run.log)")
            self._cab(h, ["Ejecución", "Nivel", "Aviso", "Valor", "Límite", "Unidad"])
            for etiqueta, a in lista:
                for j, v in enumerate([etiqueta, a.nivel, a.texto, a.actual, a.limite, a.unidad], 1):
                    h.ws.cell(h.fila, j, v)
                h.ws.cell(h.fila, 3).alignment = Alignment(wrap_text=True, vertical="top")
                h.fila += 1
            self._contar(cap, "avisos", len(lista))

    def escribir_anotaciones(self) -> None:
        graficas_todas = sorted({g for e in self.ejs for g in e.anotaciones})
        por_cap: dict[str, list[str]] = {}
        for g in graficas_todas:
            if any(e.anotaciones.get(g) for e in self.ejs):
                por_cap.setdefault(GRAFICA_CAP.get(g, "X"), []).append(g)
        for cap, lista in por_cap.items():
            h = self.hojas[cap]
            self._bloque(h, "Anotaciones de las gráficas",
                         "Textos con cifras de cada SVG (sin las marcas de los ejes).")
            self._cab(h, ["Gráfica"] + [e.etiqueta for e in self.ejs])
            n = 0
            for g in lista:
                filas = max(len(e.anotaciones.get(g, [])) for e in self.ejs)
                for i in range(filas):
                    h.ws.cell(h.fila, 1, f"{g}.svg")
                    for k, e in enumerate(self.ejs):
                        a = e.anotaciones.get(g, [])
                        h.ws.cell(h.fila, 2 + k, a[i] if i < len(a) else None)
                    h.fila += 1
                    n += 1
            self._contar(cap, "anotaciones", n)

    def escribir_tablas(self) -> None:
        por_cap: dict[str, dict[str, list[tuple[str, Tabla]]]] = {}
        for e in self.ejs:
            for cap, t in e.tablas:
                por_cap.setdefault(cap, {}).setdefault(t.nombre, []).append((e.etiqueta, t))
        for cap, tablas in por_cap.items():
            h = self.hojas[cap]
            for nombre, lista in tablas.items():
                self._bloque(h, nombre, f"Fuente: {lista[0][1].fuente}")
                self._cab(h, ["Ejecución"] + lista[0][1].columnas)
                for etiqueta, t in lista:
                    for fila in t.filas:
                        h.ws.cell(h.fila, 1, etiqueta)
                        for j, v in enumerate(fila, start=2):
                            h.ws.cell(h.fila, j, v)
                        h.fila += 1
                self._contar(cap, "filas de tablas", sum(len(t.filas) for _, t in lista))

    def escribir_curvas(self) -> None:
        por_cap: dict[str, list[str]] = {}
        for g in sorted({g for e in self.ejs for g in e.paneles}):
            if any(e.paneles.get(g) for e in self.ejs):
                por_cap.setdefault(GRAFICA_CAP.get(g, "X"), []).append(g)
        for cap, lista in por_cap.items():
            h = self.hojas[cap]
            self._bloque(h, "Curvas digitalizadas de las gráficas",
                         "Puntos recuperados de las polilíneas y marcadores de cada SVG con la escala de sus "
                         "marcas de eje (lineal o logarítmica). Precisión del orden del 0.1 % del rango del eje.")
            self._cab(h, ["Gráfica", "Panel", "Eje x", "Eje y", "Serie", "Ejecución", "Punto", "x", "y"])
            n = 0
            for g in lista:
                for e in self.ejs:
                    for p in e.paneles.get(g, []):
                        for s in p.series:
                            for i, (x, y) in enumerate(s.puntos, start=1):
                                for j, v in enumerate([f"{g}.svg", p.titulo, p.eje_x, p.eje_y, s.nombre,
                                                       e.etiqueta, i, x, y], start=1):
                                    h.ws.cell(h.fila, j, v)
                                h.fila += 1
                                n += 1
            self._contar(cap, "puntos de curvas", n)

    def escribir_indice_y_fuentes(self) -> None:
        ws = self.indice
        ws.cell(1, 1, "Resultados de ALAS por capítulo de la memoria").font = F_TITULO
        ws.cell(2, 1, "Generado por 03_Simulaciones_ALAS/codigo/extraccion_alas/extraer_alas.py a partir de las salidas de "
                      "ALAS 1.3.1. No editar a mano: se regenera con el script.").font = F_NOTA
        fila = 4
        ws.cell(fila, 1, "Ejecuciones").font = F_BLOQUE
        fila += 1
        for j, t in enumerate(["Etiqueta", "Carpeta"], 1):
            c = ws.cell(fila, j, t)
            c.font, c.fill = F_CABECERA, RELLENO_CAB
        fila += 1
        for e in self.ejs:
            ws.cell(fila, 1, e.etiqueta)
            ws.cell(fila, 2, str(e.carpeta))
            fila += 1
        fila += 1
        ws.cell(fila, 1, "Contenido de cada hoja").font = F_BLOQUE
        fila += 1
        tipos = ["magnitudes", "cálculos", "avisos", "anotaciones", "filas de tablas", "puntos de curvas"]
        for j, t in enumerate(["Hoja", "Capítulo"] + tipos, 1):
            c = ws.cell(fila, j, t)
            c.font, c.fill = F_CABECERA, RELLENO_CAB
        fila += 1
        for cap, (nombre, titulo) in CAPITULOS.items():
            c = ws.cell(fila, 1, nombre)
            c.hyperlink = f"#'{nombre}'!A1"
            c.font = Font(name=FUENTE, size=10, color="0563C1", underline="single")
            ws.cell(fila, 2, titulo)
            for j, t in enumerate(tipos, 3):
                ws.cell(fila, j, self.recuento[cap].get(t, 0))
            fila += 1
        fila += 1
        ws.cell(fila, 1, "Leyenda").font = F_BLOQUE
        fila += 1
        for texto in [
            "Magnitudes: valores leídos de design_database.json, run.log, MSES, la cabina y las anotaciones "
            "con formato fijo de las gráficas.",
            "Δ: variación relativa de la última ejecución respecto de la primera (fórmula).",
            "Cálculos: fórmulas que enlazan los valores de ALAS con los métodos de los apuntes.",
            "Texto azul: dato de entrada externo (ACAP de Boeing), con la fuente en un comentario.",
            "Curvas digitalizadas: formato largo; filtrar por gráfica, serie y ejecución.",
        ]:
            ws.cell(fila, 1, texto).font = F_NORMAL
            fila += 1

        ws = self.fuentes
        ws.cell(1, 1, "Archivos leídos y omitidos").font = F_TITULO
        fila = 3
        for j, t in enumerate(["Ejecución", "Archivo", "Estado"], 1):
            c = ws.cell(fila, j, t)
            c.font, c.fill = F_CABECERA, RELLENO_CAB
        fila += 1
        for e in self.ejs:
            for leido in e.leidos:
                ws.cell(fila, 1, e.etiqueta)
                ws.cell(fila, 2, leido)
                ws.cell(fila, 3, "leído")
                fila += 1
            omitidos = [
                ("mses/flowfield.txt", "Campo fluido de MSES (unas 8000 muestras de x, y, ρ, p, u, v, M, Cp): "
                                       "datos de visualización, no resultados."),
                ("structures/*.bdf", "Mallas y tarjetas de Nastran del cajón del ala: entradas de un solver."),
                ("cpacs/optimized_aircraft.cpacs.xml", "Geometría completa exportada; sus magnitudes "
                                                        "principales ya están en design_database.json."),
                ("openvsp/optimized_aircraft.vspscript", "Script de geometría para OpenVSP."),
                ("cabin_scene_v2.json", "Escena de renderizado de la cabina; la disposición numérica está en "
                                        "payload_layout.json."),
                ("Transcripciones de los solvers", "Textos de salida de MSES y AVL (más de 400 caracteres)."),
            ] + [(f"plots/{g}.svg (curvas)", motivo) for g, motivo in CURVAS_EXCLUIDAS.items()]
            for archivo, motivo in omitidos:
                ws.cell(fila, 1, e.etiqueta)
                ws.cell(fila, 2, archivo)
                ws.cell(fila, 3, "omitido: " + motivo)
                fila += 1

    def formato(self) -> None:
        anchos = {1: 46, 2: 44, 3: 12}
        for ws in self.wb.worksheets:
            for fila in ws.iter_rows():
                for c in fila:
                    if c.font == Font() or c.font.name != FUENTE:
                        c.font = Font(name=FUENTE, size=c.font.size or 10, bold=c.font.bold,
                                      italic=c.font.italic, color=c.font.color)
                    if isinstance(c.value, float) and not c.number_format.endswith("%"):
                        c.number_format = "0.0000" if abs(c.value) < 10 else "#,##0.0"
            for j in range(1, ws.max_column + 1):
                ws.column_dimensions[get_column_letter(j)].width = anchos.get(j, 16)
        self.indice.column_dimensions["B"].width = 70
        self.fuentes.column_dimensions["B"].width = 40
        self.fuentes.column_dimensions["C"].width = 110

    def guardar(self, ruta: Path) -> None:
        self.escribir_escalares()
        self.escribir_calculos()
        self.escribir_avisos()
        self.escribir_anotaciones()
        self.escribir_tablas()
        self.escribir_curvas()
        self.escribir_indice_y_fuentes()
        self.formato()
        # openpyxl no guarda el resultado de las fórmulas: Excel las recalcula al abrir.
        self.wb.calculation.fullCalcOnLoad = True
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self.wb.save(ruta)


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ejecucion", action="append", default=[],
                    help='«Etiqueta=carpeta de salida de ALAS»; se puede repetir.')
    ap.add_argument("--salida", type=Path, default=SALIDA_POR_DEFECTO)
    args = ap.parse_args(argv)
    ejecuciones = [tuple(e.split("=", 1)) for e in args.ejecucion] or EJECUCIONES_POR_DEFECTO
    datos = [recoger(etq, Path(carpeta)) for etq, carpeta in ejecuciones]
    libro = Libro(datos)
    libro.guardar(args.salida)
    total = {t: sum(r.get(t, 0) for r in libro.recuento.values())
             for t in ("magnitudes", "cálculos", "avisos", "anotaciones", "filas de tablas", "puntos de curvas")}
    print(f"Escrito {args.salida}")
    print("  " + ", ".join(f"{k}: {v}" for k, v in total.items()))
    print(f"  sin asignar: {libro.recuento['X']}")
    return args.salida


if __name__ == "__main__":
    main()
