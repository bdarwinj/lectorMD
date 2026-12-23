"""Preparación común: Qt sin pantalla y sin tocar los ajustes del usuario."""

import os
import tempfile
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"

import pytest
from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from lectormd import app as A

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp(prefix="lectormd-pruebas-"))


@pytest.fixture(scope="session")
def qt():
    app = QApplication.instance() or QApplication(["lectormd"])
    app.setStyle("Fusion")
    A._traducir(app)
    yield app


class Banco:
    """Una ventana con utilidades para esperar y consultar la página."""

    def __init__(self, carpeta, avisos, abiertos):
        self.carpeta, self.avisos, self.abiertos = carpeta, avisos, abiertos
        self.v = A.Ventana()
        self.v.show()
        self.hasta(lambda: self.v.listo)

    @staticmethod
    def pausa(s):
        bucle = QEventLoop()
        QTimer.singleShot(int(s * 1000), bucle.quit)
        bucle.exec()

    def hasta(self, condicion, limite=20):
        fin = time.monotonic() + limite
        while not condicion():
            assert time.monotonic() < fin, "se agotó la espera"
            self.pausa(0.02)

    def js(self, codigo):
        r = []
        self.v.pagina.runJavaScript(codigo, 0, r.append)
        self.hasta(lambda: r)
        return r[0]

    def abrir(self, md, nombre="doc.md"):
        ruta = self.carpeta / nombre
        ruta.write_bytes(md if isinstance(md, bytes) else md.encode())
        self.v.abrir(ruta)
        self.js("1")
        return ruta

    def exportar(self, extension):
        destino = self.carpeta / f"salida{extension}"
        (self.v.exportar_pdf if extension == ".pdf" else self.v.exportar_docx)(destino)
        self.hasta(lambda: not self.v.ocupado, 40)
        return destino


@pytest.fixture
def banco(qt, tmp_path, monkeypatch):
    avisos, abiertos = [], []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: avisos.append(a[1:])))
    # Un diálogo inesperado debe hacer fallar la prueba, no colgarla.
    monkeypatch.setattr(QMessageBox, "exec", lambda self: pytest.fail(f"diálogo: {self.text()}"))
    monkeypatch.setattr(A.QDesktopServices, "openUrl", staticmethod(lambda u: abiertos.append(u.toString())))
    A.ajustes().clear()
    b = Banco(tmp_path, avisos, abiertos)
    yield b
    if not b.v.cerrada:
        b.hasta(lambda: not b.v.ocupado, 40)
        b.v.editor_lleno = False
        b.v.close()
    b.pausa(0.05)
