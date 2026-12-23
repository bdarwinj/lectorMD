"""Lectura y escritura de archivos con distintas codificaciones."""

import os

import pytest

from lectormd import archivos


@pytest.mark.parametrize("cod", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
@pytest.mark.parametrize("salto", ["\n", "\r\n"])
def test_ida_y_vuelta(tmp_path, cod, salto):
    ruta = tmp_path / "a.md"
    original = f"# Año{salto}{salto}Información{salto}".encode(cod)
    ruta.write_bytes(original)
    texto, formato = archivos.leer(ruta)
    assert texto == "# Año\n\nInformación\n"
    archivos.guardar(ruta, texto, formato)
    assert ruta.read_bytes() == original


def test_pasa_a_utf8_si_no_cabe(tmp_path):
    ruta = tmp_path / "a.md"
    assert archivos.guardar(ruta, "😀", archivos.Formato("cp1252")).codificacion == "utf-8"
    assert ruta.read_text(encoding="utf-8") == "😀"


@pytest.mark.skipif(os.name != "posix", reason="permisos y enlaces de Unix")
def test_conserva_permisos_y_enlace(tmp_path):
    real, enlace = tmp_path / "real.md", tmp_path / "enlace.md"
    real.write_text("a")
    real.chmod(0o640)
    enlace.symlink_to(real)
    archivos.guardar(enlace, "b", archivos.Formato())
    assert enlace.is_symlink() and real.read_text() == "b" and real.stat().st_mode & 0o777 == 0o640


def test_error_al_guardar(tmp_path):
    with pytest.raises(OSError):
        archivos.guardar(tmp_path / "no" / "existe.md", "x", archivos.Formato())
