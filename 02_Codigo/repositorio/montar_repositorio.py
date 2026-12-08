"""Monta el repositorio de código de la memoria a partir de la carpeta del proyecto.

Uso, desde la raíz del proyecto:
    python 02_Codigo/repositorio/montar_repositorio.py [--destino 11_Anexos/made-in-heaven-codigo]

El repositorio conserva la estructura de carpetas del proyecto (02_Codigo, 03_Resultados,
07_CAD, 09_Aerodinamica...), porque el código construye sus rutas desde la raíz. La base es
el paquete 11_Anexos/Codigo_DCCAVE_para_Git (programa de Raymer, estabilidad, tren,
verificación de la MD-1 y caso de OpenFOAM), al que se añade el resto del código.

Quedan fuera los programas de terceros (ALAS, MSES, OpenVSP), los PDF y textos con
derechos, las salidas pesadas, los modelos de Blender (llevan texturas de uso privado) y
las figuras. Las rutas absolutas con nombres de usuario se sustituyen por marcadores.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PAQUETE = RAIZ / "11_Anexos" / "Codigo_DCCAVE_para_Git" / "Codigo_DCCAVE"
DESTINO = RAIZ / "11_Anexos" / "made-in-heaven-codigo"
PLANTILLAS = Path(__file__).resolve().parent / "plantillas"

# Directorios que nunca se copian, se encuentren donde se encuentren
DIRS_EXCLUIDOS = {
    "__pycache__", ".pytest_cache", ".venv", ".vscode", "target", ".runtime",
    "structures", "openvsp", "mses", "cpacs", "flowunsteady", "polyMesh", "triSurface",
    "campo_flujo", "diagnostico_cola", "diagnostico_zfw", ".alas-cache",
}
# Archivos que nunca se copian
ARCHIVOS_EXCLUIDOS = (
    "*.pyc", "*.exe", "*.dll", "*.zip", "*.rar", "*.7z", "*.pdf", "*.blend", "*.blend1",
    "*.af", "*.skp", "*.stp", "*.step", "*.log.bak", "sesion_local.json", "config.json",
    "*.xlsm",
)
# Excepciones a ARCHIVOS_EXCLUIDOS: entradas reducidas de ALAS que lee verificar_md1.py
PERMITIDOS = ("calculos_comprobacion/aerodinamica_13.zip",)
# Extensiones de texto en las que se buscan rutas personales
TEXTO = {
    ".py", ".json", ".yaml", ".yml", ".md", ".txt", ".csv", ".bat", ".sh", ".rs", ".toml",
    ".html", ".js", ".cjs", ".css", ".svg", ".log", ".vspscript", ".kml", ".dat", ".xml",
    ".typ", ".ps1", "",
}
# Rutas absolutas con nombre de usuario: la raíz del proyecto pasa a un marcador y el
# resto de carpetas de usuario, a un usuario genérico
_SEP = r"[\\/]+"                 # \, \\ (JSON) o /
_USUARIO = r"(?!<usuario>)(?!Public\b)(?!Default\b)[^\\/\s\"'<>:]+"
SUSTITUCIONES = (
    (re.compile(rf"C:{_SEP}Users{_SEP}{_USUARIO}{_SEP}Documentos{_SEP}Trabajo_DCCAVE",
                re.IGNORECASE), "<RAIZ_PROYECTO>"),
    (re.compile(rf"C:({_SEP})Users({_SEP}){_USUARIO}", re.IGNORECASE),
     r"C:\1Users\2<usuario>"),
)


@dataclass
class Bloque:
    """Carpeta de origen que se copia al repositorio con sus filtros."""

    origen: Path
    destino: str
    incluir: tuple[str, ...] = ("*",)
    excluir: tuple[str, ...] = ()
    max_bytes: int | None = None
    notas: list[str] = field(default_factory=list)


def bloques() -> list[Bloque]:
    r = RAIZ
    texto_resultados = ("*.json", "*.yaml", "*.yml", "*.md", "*.csv", "*.log", "*.xlsx",
                        "*.kml", "*.txt")
    return [
        # Paquete base: Raymer, estabilidad, tren, MD-1 y OpenFOAM
        Bloque(PAQUETE / "codigo", "codigo", excluir=(
            "*/fuentes_pdf/*.pdf", "*/datos/benchmarks51/*_texto.txt",
            "*/datos/raymer/graficas_originales/*", "*/datos/raymer/graficas/galeria.html",
            "*/documentacion/revision_visual/*", "*/documentacion/legado/*",
            "*/ejecuciones_menu/*", "*/proyectos/*", "*/resultados/*",
            "*/resultados_validacion/*", "*/tmp_pruebas/*", "*/menu_app/cache_graficos/*",
            "*/validacion/reproduccion_747/referencias/*",
            "*/datos/referencia/A-C_Preliminary_Sizing.xlsx",   # hoja de terceros
        )),
        Bloque(PAQUETE / "estabilidad", "estabilidad"),
        Bloque(PAQUETE / "sizing_tren_aterrizaje", "sizing_tren_aterrizaje"),
        Bloque(PAQUETE / "verificacion_md1", "verificacion_md1"),
        Bloque(PAQUETE / "aircraft_cfd_drag_simple", "aircraft_cfd_drag_simple", excluir=(
            "references/AIAA_DPW6.html", "references/OpenFOAM10_*", "references/openap_*",
            "runs/*/processor*", "runs/*/800/*", "runs/*/0/nSurfaceLayers",
            "runs/*/0/thickness", "runs/*/0/thicknessFraction",
        )),
        # Corrida de 300 iteraciones de la que salen la figura de Cp, el reparto y el
        # desglose por componentes del capítulo 12
        Bloque(r / "09_Aerodinamica/FOAM/extraido/Entrega_CFD_747-8I/aircraft_cfd_drag_simple"
               / "results/crucero_media_a2",
               "aircraft_cfd_drag_simple/results/crucero_media_a2",
               incluir=("summary.json", "acceptance.json", "wing_cp.csv", "regions/*",
                        "fields/pared_avion_completo.vtp")),
        Bloque(r / "09_Aerodinamica/FOAM/extraido/Entrega_CFD_747-8I/aircraft_cfd_drag_simple"
               / "results", "aircraft_cfd_drag_simple/results", incluir=("campaign.csv",)),
        # Código del proyecto
        Bloque(r / "02_Codigo", "02_Codigo", excluir=(
            "dimensionamiento_saul/*", "repositorio/plantillas/*",
        ), max_bytes=5_000_000),
        # Optimizador de perfiles MK2 (Rust) y complemento de ALAS
        Bloque(r / "09_Aerodinamica/optimizacion_perfiles_mk2",
               "09_Aerodinamica/optimizacion_perfiles_mk2",
               incluir=("src/*", "web/*", "Cargo.toml", "Cargo.lock", "README.md", "LICENSE",
                        "THIRD_PARTY_NOTICES.txt", "licenses/*", "VALIDACION_MK2.md",
                        "INSTRUCCIONES.txt", "LEEME_PRIMERO.txt", "MEJORAS_RENDIMIENTO.txt",
                        "COMPROBACION_ENTREGA.txt", "*.bat", "examples/*",
                        "data/airfoil_usage.json", ".gitignore")),
        Bloque(r / "09_Aerodinamica/complemento_alas/optimizador_perfiles",
               "09_Aerodinamica/complemento_alas/optimizador_perfiles",
               incluir=("*.py", "addon.toml", "LEEME.md", "LICENSE", "THIRD_PARTY_NOTICES.txt"),
               excluir=("data/*", "licenses/*")),
        # Modelo de OpenVSP, traductor y configuraciones base de ALAS
        Bloque(r / "07_CAD/ModelosOpenVSP", "07_CAD/ModelosOpenVSP",
               incluir=("*.py", "*.md", "perfiles/*", "datos/*", "ALAS/*",
                        "B-747-8i_sin_tren_ligero.vsp3", "CFD/INSTRUCCIONES_OpenFOAM.md"),
               excluir=("CFD/*.stp", "CFD/*.stl", "CFD/*.vsp3")),
        # Scripts de Blender del modelo base y licencias de los modelos externos
        Bloque(r / "07_CAD/boeing-747-8i/scripts", "07_CAD/boeing-747-8i/scripts"),
        Bloque(r / "07_CAD/interior", "07_CAD/interior",
               incluir=("informe_*.json", "modelos_propios/informe_*.json",
                        "modelos_externos/LICENCIAS.md")),
        # Ruta y aeropuerto de la misión MD-1 para ALAS
        Bloque(r / "06_Herramientas/ALAS/alas/data/routes", "06_Herramientas/ALAS/alas/data/routes",
               incluir=("KADW_RJTT.kml",)),
        Bloque(r / "06_Herramientas/ALAS/biblioteca", "06_Herramientas/ALAS/biblioteca",
               incluir=("KADW.json",)),
        # Casos y resultados resumidos de ALAS
        Bloque(r / "03_Resultados/aerodinamica_13", "03_Resultados/aerodinamica_13",
               incluir=texto_resultados, excluir=("casos/*/plots/*", "casos/*/avl*/*"),
               max_bytes=1_000_000),
        Bloque(r / "03_Resultados/aerodinamica_13/casos/MD1_ih30_m053/plots",
               "03_Resultados/aerodinamica_13/casos/MD1_ih30_m053/plots",
               incluir=("*.json", "structures_modes.svg", "landing_gear_planform*.svg")),
        Bloque(r / "03_Resultados/ALAS_747_8i", "03_Resultados/ALAS_747_8i",
               incluir=texto_resultados,
               excluir=("2026-11-0*/*", "2026-11-10*/*", "2026-11-11_*/*", "2026-11-21_prueba*/*",
                        "2026-11-21_consola_v2/*", "*/plots/*", "*/avl*/*",
                        "calibraciones/*/*/*"),
               max_bytes=1_000_000),
        Bloque(r / "03_Resultados/21112026_ALAS_v1.5_v2", "03_Resultados/21112026_ALAS_v1.5_v2",
               incluir=texto_resultados, excluir=("*/plots/*", "*/avl*/*"),
               max_bytes=1_000_000),
        Bloque(r / "03_Resultados/ALAS_v1.3", "03_Resultados/ALAS_v1.3", incluir=("*.yaml", "*.md")),
        Bloque(r / "03_Resultados/centrado", "03_Resultados/centrado"),
        Bloque(r / "03_Resultados/verificacion_md2", "03_Resultados/verificacion_md2"),
        Bloque(r / "03_Resultados/economia", "03_Resultados/economia", incluir=("*.json",)),
        Bloque(r / "03_Resultados/cabina/comprobaciones", "03_Resultados/cabina/comprobaciones",
               incluir=("*.csv", "*.json"), max_bytes=1_000_000),
        Bloque(r / "10_Economia", "10_Economia", incluir=("Modelo_Economico_MadeInHeaven.xlsx",)),
    ]


def coincide(rel: str, patrones: tuple[str, ...]) -> bool:
    """Coincidencia de una ruta relativa con barras normales frente a patrones fnmatch.

    Un patrón sin barra se compara con el nombre del archivo; con barra, con la ruta entera
    y con cualquier sufijo de ella, de modo que "regions/*" vale a cualquier profundidad.
    """
    nombre = rel.rsplit("/", 1)[-1]
    partes = rel.split("/")
    sufijos = ["/".join(partes[k:]) for k in range(len(partes))]
    for p in patrones:
        if "/" not in p:
            if fnmatch.fnmatch(nombre, p):
                return True
        elif any(fnmatch.fnmatch(s, p) for s in sufijos):
            return True
    return False


def seleccionar(b: Bloque) -> list[Path]:
    if not b.origen.exists():
        b.notas.append(f"no existe {b.origen}")
        return []
    elegidos = []
    for f in sorted(b.origen.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(b.origen).as_posix()
        if any(p in DIRS_EXCLUIDOS for p in rel.split("/")[:-1]):
            continue
        excluido = coincide(rel, ARCHIVOS_EXCLUIDOS) and not coincide(rel, PERMITIDOS)
        if excluido or coincide(rel, b.excluir):
            continue
        if b.incluir != ("*",) and not coincide(rel, b.incluir):
            continue
        if b.max_bytes is not None and f.stat().st_size > b.max_bytes:
            b.notas.append(f"omitido por tamaño: {rel} ({f.stat().st_size} B)")
            continue
        elegidos.append(f)
    return elegidos


def limpiar_texto(texto: str) -> tuple[str, int]:
    """Sustituye las rutas absolutas con nombre de usuario; devuelve el texto y el número de cambios."""
    total = 0
    for patron, nuevo in SUSTITUCIONES:
        texto, n = patron.subn(nuevo, texto)
        total += n
    return texto, total


def copiar_zip(f: Path, dest: Path) -> int:
    """Copia un ZIP limpiando sus miembros de texto; los demás miembros no cambian."""
    total = 0
    with zipfile.ZipFile(f) as zin, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            datos = zin.read(info)
            if Path(info.filename).suffix.lower() in TEXTO:
                try:
                    limpio, n = limpiar_texto(datos.decode("utf-8"))
                except UnicodeDecodeError:
                    n = 0
                if n:
                    datos, total = limpio.encode("utf-8"), total + n
            zout.writestr(info, datos)
    return total


def copiar(f: Path, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if f.suffix.lower() in (".zip", ".xlsx"):
        return copiar_zip(f, dest)
    if f.suffix.lower() in TEXTO and f.stat().st_size < 20_000_000:
        datos = f.read_bytes()
        try:
            texto = datos.decode("utf-8")
        except UnicodeDecodeError:
            shutil.copy2(f, dest)
            return 0
        limpio, n = limpiar_texto(texto)
        if n:
            dest.write_bytes(limpio.encode("utf-8"))
            shutil.copystat(f, dest)
            return n
    shutil.copy2(f, dest)
    return 0


def montar(destino: Path = DESTINO) -> dict:
    """Copia los bloques al destino, sin tocar su carpeta .git, y devuelve un resumen."""
    destino.mkdir(parents=True, exist_ok=True)
    for hijo in destino.iterdir():
        if hijo.name == ".git":
            continue
        if hijo.is_dir():
            shutil.rmtree(hijo)
        else:
            hijo.unlink()
    resumen = {"archivos": 0, "bytes": 0, "sustituciones": 0, "notas": []}
    for b in bloques():
        for f in seleccionar(b):
            dest = destino / b.destino / f.relative_to(b.origen)
            resumen["sustituciones"] += copiar(f, dest)
            resumen["archivos"] += 1
            resumen["bytes"] += f.stat().st_size
        resumen["notas"] += [f"{b.destino}: {n}" for n in b.notas]
    for plantilla in PLANTILLAS.glob("*"):
        shutil.copy2(plantilla, destino / plantilla.name.removesuffix(".plantilla"))
    return resumen


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--destino", type=Path, default=DESTINO)
    a = p.parse_args()
    r = montar(a.destino)
    print(f"{r['archivos']} archivos, {r['bytes'] / 1e6:.1f} MB, "
          f"{r['sustituciones']} rutas personales sustituidas")
    omitidos = [n for n in r["notas"] if "omitido por tamaño" in n]
    print(f"{len(omitidos)} archivos omitidos por tamaño")
    for n in (n for n in r["notas"] if n not in omitidos):
        print(" -", n)


if __name__ == "__main__":
    main()
