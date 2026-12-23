"""El editor integrado."""

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent, QTextCursor
from PySide6.QtWidgets import QMessageBox
from test_ventana import tecla

from lectormd.editor import Editor


def al_final(ed):
    ed.moveCursor(QTextCursor.MoveOperation.End)


def test_editar_y_guardar(banco):
    ruta = banco.abrir("# Uno\r\n\r\na\xa0b\r\n".encode("cp1252"))
    v = banco.v
    v.a_editar.setChecked(True)
    assert v.editor.isVisible() and v.editor.texto() == "# Uno\n\na\xa0b\n" and not v.isWindowModified()
    al_final(v.editor)
    v.editor.insertPlainText("nuevo")
    assert v.isWindowModified() and v.a_guardar.isEnabled()
    banco.hasta(lambda: "nuevo" in banco.js("document.querySelector('.contenido').innerText"))
    assert v.guardar() and not v.isWindowModified()
    assert ruta.read_bytes() == "# Uno\r\n\r\na\xa0b\r\nnuevo".encode("cp1252")
    banco.pausa(0.5)  # la vigilancia no debe deshacer ni avisar
    assert v.editor.texto().endswith("nuevo") and banco.avisos == []


def test_exporta_lo_que_se_esta_escribiendo(banco):
    from docx import Document
    banco.abrir("# Uno")
    banco.v.a_editar.setChecked(True)
    al_final(banco.v.editor)
    banco.v.editor.insertPlainText("\n\nsin guardar")
    assert Document(banco.exportar(".docx")).paragraphs[-1].text == "sin guardar"


def test_ocultar_el_editor_no_pierde_cambios(banco):
    banco.abrir("# Uno")
    v = banco.v
    v.a_editar.setChecked(True)
    al_final(v.editor)
    v.editor.insertPlainText(" y dos")
    v.a_editar.setChecked(False)
    assert v.l_titulo.text() == "Uno y dos" and v.isWindowModified()
    v.a_editar.setChecked(True)
    assert v.editor.texto() == "# Uno y dos"


@pytest.mark.parametrize("boton,abre,guarda", [("Save", True, True), ("Discard", True, False), ("Cancel", False, False)])
def test_cambios_sin_guardar(banco, monkeypatch, boton, abre, guarda):
    ruta = banco.abrir("# Uno")
    (banco.carpeta / "dos.md").write_text("# Dos")
    v = banco.v
    v.a_editar.setChecked(True)
    al_final(v.editor)
    v.editor.insertPlainText("!")
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton[boton])
    assert v.abrir(banco.carpeta / "dos.md") is abre
    assert ruta.read_text() == ("# Uno!" if guarda else "# Uno")
    assert v.editor.texto() == ("# Dos" if abre else "# Uno!")
    if boton == "Cancel":
        v.close()
        assert not v.cerrada


def test_cambio_ajeno(banco, monkeypatch):
    ruta = banco.abrir("# Uno")
    v = banco.v
    v.a_editar.setChecked(True)
    ruta.write_text("# Fuera")
    banco.hasta(lambda: v.editor.texto() == "# Fuera", 5)
    al_final(v.editor)
    v.editor.insertPlainText(" mio")
    ruta.write_text("# Otro")
    banco.pausa(0.6)
    assert v.editor.texto() == "# Fuera mio"
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.StandardButton.No))
    assert v.guardar() is False and ruta.read_text() == "# Otro"
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.StandardButton.Yes))
    assert v.guardar() and ruta.read_text() == "# Fuera mio"


def test_scroll_sincronizado(banco):
    banco.abrir("---\ntitle: T\n---\n\n" + "".join(f"## S{i}\n\ntexto\n\n" for i in range(200)))
    v = banco.v
    v.a_editar.setChecked(True)
    banco.pausa(0.3)
    v.editor.verticalScrollBar().setValue(4 + 4 * 100)
    banco.pausa(0.3)
    arriba = banco.js("[...document.querySelectorAll('.contenido h2')].find(h => h.getBoundingClientRect().bottom > 0).id")
    assert arriba == "s100"


@pytest.mark.parametrize("antes,despues", [("- a", "- a\n- "), ("9. a", "9. a\n10. "), ("  * [x] a", "  * [x] a\n  * [ ] "),
                                           ("- a\n- ", "- a\n"), ("texto", "texto\n"), ("> - a", "> - a\n> - ")])
def test_intro_en_listas(qt, antes, despues):
    ed = Editor()
    ed.poner(antes)
    al_final(ed)
    tecla(ed, Qt.Key.Key_Return, texto="\r")
    assert ed.texto() == despues


def test_formato(qt):
    ed = Editor()
    ed.poner("hola")
    ed.selectAll()
    ctrl = Qt.KeyboardModifier.ControlModifier
    tecla(ed, Qt.Key.Key_B, ctrl)
    assert ed.texto() == "**hola**"
    tecla(ed, Qt.Key.Key_B, ctrl)
    assert ed.texto() == "hola"
    tecla(ed, Qt.Key.Key_K, ctrl)
    assert ed.texto() == "[hola]()"
    ed.undo()
    assert ed.texto() == "hola"


def test_solo_se_repintan_los_bloques_cambiados(banco):
    tabla = "|a|\n|-|\n|b|\n\n"
    banco.abrir("# T\n\nuno\n\ndos\n\n" + tabla + "- x\n\n$z$\n\n```mermaid\ngraph LR\nA-->B\n```\n\nfin\n")
    v = banco.v
    v.a_editar.setChecked(True)
    banco.hasta(lambda: banco.js("document.querySelectorAll('.mermaid svg').length") == 1)
    banco.js("document.querySelectorAll('.contenido > *').forEach(e => e.marca = 1)")

    def cambiar(antes, despues):
        v.editor.actualizar(v.editor.texto().replace(antes, despues))
        v._refrescar_vista()
        return banco.js("[...document.querySelectorAll('.contenido > *')].filter(e => !e.marca).length")

    assert cambiar("dos\n", "dos\n\nnuevo\n\notro\n") == 2
    # Los números de línea se corrigen aunque el bloque no se repinte.
    assert banco.js("document.querySelector('.contenido table').dataset.linea") == "10"
    # El resultado es el mismo que pintándolo de cero.
    visible = "document.querySelector('.contenido').innerText"
    incremental = banco.js(visible)
    v.a_editar.setChecked(False)
    banco.pausa(0.3)
    assert banco.js(visible) == incremental


def test_deshacer_deja_de_estar_modificado(banco):
    banco.abrir("# Uno")
    v = banco.v
    v.a_editar.setChecked(True)
    al_final(v.editor)
    v.editor.insertPlainText("x")
    assert v.isWindowModified()
    v.editor.undo()
    assert not v.isWindowModified() and not v.a_guardar.isEnabled()


def test_soltar_un_archivo_sobre_el_editor(banco):
    banco.abrir("# Uno")
    (banco.carpeta / "dos.md").write_text("# Dos")
    v = banco.v
    v.a_editar.setChecked(True)
    assert not v.editor.acceptDrops() and not v.editor.viewport().acceptDrops() and v.acceptDrops()
    datos = QMimeData()
    datos.setUrls([QUrl.fromLocalFile(str(banco.carpeta / "dos.md"))])
    v.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, datos, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier))
    assert v.editor.texto() == "# Dos"
