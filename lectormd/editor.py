"""Editor de Markdown que acompaña a la vista previa."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import QPlainTextEdit

_ITEM = re.compile(r"^(\s*(?:> ?)*)(?:([-*+])|(\d{1,9})([.)]))( +)(\[[ xX]\] +)?")


class Resaltador(QSyntaxHighlighter):
    """Colores discretos para distinguir la estructura del texto."""

    REGLAS = (
        (re.compile(r"\*\*[^*]+\*\*|__[^_]+__"), "negrita"),
        (re.compile(r"(?<![*\w])\*[^*\s][^*]*\*(?!\*)"), "cursiva"),
        (re.compile(r"!?\[[^\]]*\]\([^)]*\)|https?://\S+"), "acento"),
        (re.compile(r"^\s*(?:[-*+]|\d+[.)])(?: \[[ xX]\])?(?= )"), "acento"),
        (re.compile(r"^\s*>+"), "tenue"),
        (re.compile(r"`[^`]+`"), "codigo"),
    )

    def __init__(self, documento: QTextDocument):
        super().__init__(documento)
        self.formatos: dict[str, QTextCharFormat] = {}

    def colores(self, paleta: dict[str, str]) -> None:
        def formato(color: str, peso=None, cursiva=False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(paleta[color]))
            if peso:
                f.setFontWeight(peso)
            f.setFontItalic(cursiva)
            return f

        self.formatos = {
            "titulo": formato("acento", QFont.Weight.Bold),
            "negrita": formato("texto", QFont.Weight.Bold),
            "cursiva": formato("texto", cursiva=True),
            "acento": formato("acento"),
            "tenue": formato("tenue"),
            "codigo": formato("suave"),
        }
        self.rehighlight()

    def highlightBlock(self, texto: str) -> None:  # noqa: N802
        if not self.formatos:
            return
        # Estado: 0 = texto; n > 0 = dentro de un bloque ``` o ~~~ de n marcas.
        previo = max(0, self.previousBlockState())
        m = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", texto)
        if previo:
            largo, virgulilla = previo >> 1, previo & 1
            cierra = (m and (m[1][0] == "~") == bool(virgulilla) and len(m[1]) >= largo and not m[2].strip())
            self.setFormat(0, len(texto), self.formatos["codigo"])
            self.setCurrentBlockState(0 if cierra else previo)
            return
        if m and not (m[1][0] == "`" and "`" in m[2]):
            self.setFormat(0, len(texto), self.formatos["codigo"])
            self.setCurrentBlockState(len(m[1]) << 1 | (m[1][0] == "~"))
            return
        self.setCurrentBlockState(0)
        if re.match(r"^\s{0,3}#{1,6}(\s|$)", texto):
            self.setFormat(0, len(texto), self.formatos["titulo"])
            return
        for patron, nombre in self.REGLAS:
            for m in patron.finditer(texto):
                self.setFormat(m.start(), m.end() - m.start(), self.formatos[nombre])


class Editor(QPlainTextEdit):
    def __init__(self, padre=None):
        super().__init__(padre)
        fuente = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        fuente.setPointSizeF(max(10.0, fuente.pointSizeF()))
        self.setFont(fuente)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.document().setDocumentMargin(16)
        self.setCursorWidth(2)
        # Los archivos soltados los abre la ventana; aquí se pegaría su ruta.
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)
        self.resaltador = Resaltador(self.document())

    def texto(self) -> str:
        """El contenido exacto. toPlainText() cambiaría los espacios duros
        por normales y se perderían al guardar."""
        return self.document().toRawText().replace("\u2029", "\n")

    def poner(self, texto: str) -> None:
        """Carga otro documento y olvida el historial de deshacer."""
        self.setPlainText(texto)

    def actualizar(self, texto: str) -> None:
        """Carga una versión nueva del mismo documento sin mover la vista."""
        posicion = self.textCursor().position()
        barra = self.verticalScrollBar().value()
        self.poner(texto)
        cursor = self.textCursor()
        cursor.setPosition(min(posicion, self.document().characterCount() - 1))
        self.setTextCursor(cursor)
        self.verticalScrollBar().setValue(barra)

    def primera_linea(self) -> int:
        return self.firstVisibleBlock().blockNumber()

    def buscar(self, texto: str, atras: bool = False, seguir: bool = True) -> None:
        """Selecciona la coincidencia siguiente; al llegar al final, da la vuelta."""
        if not texto:
            return
        if not seguir:  # mientras se escribe, la coincidencia actual también vale
            cursor = self.textCursor()
            cursor.setPosition(cursor.selectionStart())
            self.setTextCursor(cursor)
        banderas = QTextDocument.FindFlag.FindBackward if atras else QTextDocument.FindFlag(0)
        if not self.find(texto, banderas):
            previo = self.textCursor()
            self.moveCursor(QTextCursor.MoveOperation.End if atras else QTextCursor.MoveOperation.Start)
            if not self.find(texto, banderas):
                self.setTextCursor(previo)

    # ------------------------------------------------------------- formato
    def envolver(self, marca: str) -> None:
        """Pone o quita una marca (** o *) alrededor de la selección."""
        cursor = self.textCursor()
        texto = cursor.selectedText()
        n = len(marca)
        if len(texto) >= 2 * n and texto.startswith(marca) and texto.endswith(marca):
            nuevo, inicio = texto[n:-n], 0
        else:
            nuevo, inicio = marca + texto + marca, n
        base = cursor.selectionStart()
        cursor.insertText(nuevo)
        if texto:
            cursor.setPosition(base)
            cursor.setPosition(base + len(nuevo), QTextCursor.MoveMode.KeepAnchor)
        else:
            cursor.setPosition(base + inicio)
        self.setTextCursor(cursor)

    def enlace(self) -> None:
        cursor = self.textCursor()
        texto = cursor.selectedText()
        base = cursor.selectionStart()
        cursor.insertText(f"[{texto}]()")
        # Sin selección se escribe primero el texto; con ella, la dirección.
        cursor.setPosition(base + (len(texto) + 3 if texto else 1))
        self.setTextCursor(cursor)

    def _continuar_lista(self) -> bool:
        cursor = self.textCursor()
        linea = cursor.block().text()
        m = _ITEM.match(linea)
        if not m or cursor.hasSelection() or cursor.positionInBlock() < m.end():
            return False
        if not linea[m.end():].strip():
            # Intro en un punto vacío termina la lista.
            cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            return True
        vineta = m[2] or f"{int(m[3]) + 1}{m[4]}"
        cursor.insertText(f"\n{m[1]}{vineta}{m[5]}{'[ ] ' if m[6] else ''}")
        self.ensureCursorVisible()
        return True

    def keyPressEvent(self, evento):  # noqa: N802
        tecla, control = evento.key(), evento.modifiers() == Qt.KeyboardModifier.ControlModifier
        if control and tecla == Qt.Key.Key_B:
            self.envolver("**")
        elif control and tecla == Qt.Key.Key_I:
            self.envolver("*")
        elif control and tecla == Qt.Key.Key_K:
            self.enlace()
        elif (tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
              and evento.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier)
              and self._continuar_lista()):
            pass
        else:
            super().keyPressEvent(evento)
