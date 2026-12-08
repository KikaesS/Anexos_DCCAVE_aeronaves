"""Pruebas del montaje del repositorio de código (02_Codigo/repositorio)."""

import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "repositorio"))

import montar_repositorio as mr  # noqa: E402


def test_raiz_del_proyecto_pasa_a_marcador():
    texto = '"mses_dir": "<RAIZ_PROYECTO>\\\\06_Herramientas"'
    limpio, n = mr.limpiar_texto(texto)
    assert n == 1
    assert limpio == '"mses_dir": "<RAIZ_PROYECTO>\\\\06_Herramientas"'


def test_otras_carpetas_de_usuario_pasan_a_usuario_generico():
    for original, esperado in (
        ("C:\\Users\\<usuario>\\Desktop\\avl.exe", "C:\\Users\\<usuario>\\Desktop\\avl.exe"),
        ("C:/Users/<usuario>/x", "C:/Users/<usuario>/x"),
    ):
        assert mr.limpiar_texto(original)[0] == esperado


def test_rutas_ya_limpias_o_publicas_no_cambian():
    for t in ("C:\\Users\\<usuario>\\x", "C:\\Users\\Public\\x", "<RAIZ_PROYECTO>/a"):
        assert mr.limpiar_texto(t) == (t, 0)


def test_coincidencia_de_patrones():
    assert mr.coincide("a/b/regions/x.csv", ("regions/*",))
    assert mr.coincide("x.pyc", ("*.pyc",))
    assert not mr.coincide("src/main.rs", ("*.py",))
    assert mr.coincide("calculos_comprobacion/aerodinamica_13.zip", mr.PERMITIDOS)


def test_seleccion_respeta_exclusiones(tmp_path):
    origen = tmp_path / "o"
    for rel in ("a.py", "b.exe", "__pycache__/c.py", "datos/d.json", "grande.json"):
        (origen / rel).parent.mkdir(parents=True, exist_ok=True)
        (origen / rel).write_text("x" * (2000 if rel == "grande.json" else 1))
    b = mr.Bloque(origen, "o", max_bytes=1000)
    elegidos = {f.relative_to(origen).as_posix() for f in mr.seleccionar(b)}
    assert elegidos == {"a.py", "datos/d.json"}


def test_zip_limpia_miembros_de_texto(tmp_path):
    origen, destino = tmp_path / "e.zip", tmp_path / "s.zip"
    with zipfile.ZipFile(origen, "w") as z:
        z.writestr("m.json", '{"p": "C:/Users/<usuario>/x"}')
        z.writestr("b.bin", b"\x00\x01")
    assert mr.copiar(origen, destino) == 1
    with zipfile.ZipFile(destino) as z:
        assert z.read("m.json").decode() == '{"p": "C:/Users/<usuario>/x"}'
        assert z.read("b.bin") == b"\x00\x01"
