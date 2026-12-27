"""Ventana principal de lectorMD (Qt / PySide6).

La interfaz es Qt (barra de herramientas, diálogos) y el documento se maqueta
con HTML y CSS dentro de un QWebEngineView, igual en Windows y Linux.

Uso:  lectormd [archivo.md ...]
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote

from lectormd import NOMBRE, __version__


def _sandbox_disponible() -> bool:
    """Prueba en un proceso aparte lo mismo que hará Chromium al arrancar.

    No basta con crear el espacio de usuario: con la restricción de Ubuntu se
    crea, pero sin permisos para usarlo.
    """
    try:
        if Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns").read_text().strip() != "1":
            return True
        hijo = os.fork()
    except OSError:
        return True  # sin esa restricción: Chromium decide
    if hijo == 0:
        try:
            os.unshare(os.CLONE_NEWUSER)
            os.unshare(os.CLONE_NEWPID | os.CLONE_NEWNET)
        except BaseException:  # noqa: BLE001 — el hijo debe acabar aquí pase lo que pase
            os._exit(1)
        os._exit(0)
    return os.waitpid(hijo, 0)[1] == 0


def _preparar_entorno() -> None:
    """Ajustes que deben hacerse antes de arrancar Qt WebEngine."""
    # El sandbox de Chromium necesita "user namespaces". Ubuntu 24.04+ los
    # restringe con AppArmor: el .deb instala un perfil que los permite, pero el
    # AppImage o el código fuente no lo tienen, y entonces el motor web no
    # arrancaría. Solo en ese caso se desactiva. El contenido es local y una CSP
    # estricta impide ejecutar scripts del documento: el riesgo es acotado.
    if sys.platform == "linux" and not _sandbox_disponible():
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")


_preparar_entorno()

# QtWebEngineWidgets debe importarse antes de crear la QApplication.
from PySide6.QtCore import (  # noqa: E402
    QEvent,
    QFileSystemWatcher,
    QLibraryInfo,
    QMarginsF,
    QObject,
    QSettings,
    QSize,
    Qt,
    QTimer,
    QTranslator,
    QUrl,
    Signal,
)
from PySide6.QtGui import (  # noqa: E402
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPageLayout,
    QPageSize,
)
from PySide6.QtWebEngineCore import (  # noqa: E402
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSplitter,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from lectormd import archivos, exportar, renderer, rutas  # noqa: E402
from lectormd.editor import Editor  # noqa: E402
from lectormd.estilo import PALETAS  # noqa: E402
from lectormd.iconos import icono  # noqa: E402

EXTENSIONES = (".md", ".markdown", ".mdown", ".mkd", ".mkdn")
FILTRO_MD = "Markdown (*.md *.markdown *.mdown *.mkd *.mkdn);;Todos los archivos (*)"
# Lo que se abre directamente al pulsar un enlace local. Todo lo demás podría
# ejecutar algo (.exe, .desktop, .bat…): se muestra su carpeta y decide el usuario.
ABRIR_DIRECTO = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".txt", ".docx", ".xlsx",
                 ".pptx", ".odt", ".ods", ".odp", ".mp3", ".mp4", ".webm", ".ogg", ".wav"}
MAX_RECIENTES = 10
DEPURAR = bool(os.environ.get("LECTORMD_DEBUG"))

QSS = """
QMainWindow, QWidget#raiz {{ background: {fondo}; }}
QToolBar {{
    background: {alt}; border: 0; border-bottom: 1px solid {borde};
    padding: 5px 8px; spacing: 3px;
}}
QToolBar QToolButton {{
    background: transparent; color: {texto};
    border: 1px solid transparent; border-radius: 7px; padding: 5px;
}}
QToolBar QToolButton:hover {{ background: {sutil}; }}
QToolBar QToolButton:checked, QToolBar QToolButton:pressed {{
    background: {acento_suave}; color: {acento};
}}
QToolBar QToolButton:disabled {{ color: {tenue}; }}
QToolBar QToolButton::menu-indicator {{ image: none; width: 0; }}
QToolButton#exportar {{ padding: 5px 11px 5px 7px; font-weight: 600; }}
QLabel#titulo {{ color: {texto}; font-weight: 600; }}
QLabel#subtitulo {{ color: {tenue}; }}
QWidget#busqueda {{ background: {alt}; border-bottom: 1px solid {borde}; }}
QWidget#busqueda QToolButton {{
    background: transparent; border: 0; border-radius: 6px; padding: 4px;
}}
QWidget#busqueda QToolButton:hover {{ background: {sutil}; }}
QLabel#coincidencias {{ color: {tenue}; }}
QLineEdit {{
    background: {fondo}; color: {texto}; border: 1px solid {borde};
    border-radius: 7px; padding: 5px 9px;
    selection-background-color: {acento}; selection-color: {alt};
}}
QLineEdit:focus {{ border-color: {acento}; }}
QMenu {{
    background: {alt}; color: {texto}; border: 1px solid {borde};
    border-radius: 8px; padding: 5px;
}}
QMenu::item {{ padding: 6px 26px 6px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: {acento_suave}; color: {acento}; }}
QMenu::item:disabled {{ color: {tenue}; }}
QMenu::separator {{ height: 1px; background: {borde}; margin: 4px 8px; }}
QPlainTextEdit {{
    background: {alt}; color: {texto}; border: 0; border-right: 1px solid {borde};
    selection-background-color: {acento}; selection-color: {alt};
}}
QScrollBar:vertical {{ background: {alt}; width: 11px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {borde}; border-radius: 4px; min-height: 30px; margin: 2px; }}
QScrollBar::handle:vertical:hover {{ background: {tenue}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
QSplitter::handle {{ background: {borde}; }}
QToolTip {{
    background: {texto}; color: {fondo}; border: 0;
    padding: 4px 8px; border-radius: 5px;
}}
"""

# src/href relativos: se reescriben a file:// para que carguen las imágenes.
# El esquema tiene dos letras o más: «C:» es una unidad de Windows.
_ABSOLUTAS = re.compile(r"^(?:[a-z][a-z0-9+.-]+:|#)", re.IGNORECASE)
_ETIQUETA = re.compile(r"<[a-zA-Z][^<>]*>")
_ATRIBUTO = re.compile(r"""(\s(src|href)\s*=\s*)("[^"]*"|'[^']*')""", re.IGNORECASE)


def _absolutizar(htm: str, carpeta: Path) -> str:
    """Solo toca atributos de etiquetas reales, nunca el texto ni el código."""

    def arreglar(m: re.Match) -> str:
        valor = html.unescape(m.group(3)[1:-1]).strip()
        if valor.startswith(("//", "\\\\")):
            # Otro equipo de la red: en Windows, solo con mostrar la imagen se
            # le enviarían las credenciales del usuario.
            return f'{m.group(1)}""'
        if not valor or _ABSOLUTAS.match(valor):
            return m.group(0)
        camino, _, fragmento = valor.partition("#")
        url = QUrl.fromLocalFile(os.path.abspath(carpeta / unquote(camino.split("?", 1)[0])))
        if fragmento:
            url.setFragment(unquote(fragmento))
        return f'{m.group(1)}"{html.escape(url.toString(QUrl.ComponentFormattingOption.FullyEncoded))}"'

    return _ETIQUETA.sub(lambda e: _ATRIBUTO.sub(arreglar, e.group(0)), htm)


def ajustes() -> QSettings:
    """Preferencias del usuario (~/.config/lectorMD o %APPDATA%\\lectorMD)."""
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, NOMBRE, NOMBRE)


def _permisos_normales(ruta: Path) -> None:
    """Chromium crea el PDF con permisos 0600; se aplican los habituales."""
    if os.name != "posix":
        return
    mascara = os.umask(0)
    os.umask(mascara)
    try:
        os.chmod(ruta, 0o666 & ~mascara)
    except OSError:
        pass


# --------------------------------------------------------------------------
# Motor web
# --------------------------------------------------------------------------

class Filtro(QWebEngineUrlRequestInterceptor):
    """Impide peticiones a la red que el usuario no quiere hacer.

    Y solo deja cargar los scripts del programa: la CSP admite cualquier
    script local, porque no sabe distinguir carpetas en direcciones file:.
    """

    _TIPO = QWebEngineUrlRequestInfo.ResourceType
    SCRIPTS = {_TIPO.ResourceTypeScript, _TIPO.ResourceTypeWorker, _TIPO.ResourceTypeSharedWorker,
               _TIPO.ResourceTypeServiceWorker}

    def __init__(self, padre=None):
        super().__init__(padre)
        self.remotas = True

    def interceptRequest(self, info):  # noqa: N802
        url = info.requestUrl()
        if info.resourceType() in self.SCRIPTS:
            ruta = Path(os.path.normpath(url.toLocalFile())) if url.isLocalFile() and not url.host() else None
            info.block(ruta is None or not ruta.is_relative_to(rutas.assets()))
        elif url.isLocalFile():
            info.block(bool(url.host()))
        elif url.scheme() in ("http", "https"):
            info.block(not self.remotas)


class Pagina(QWebEnginePage):
    """No navega nunca: los enlaces pulsados se los pasa a la ventana."""

    enlace = Signal(QUrl)

    def __init__(self, perfil: QWebEngineProfile, shell: Path, padre=None):
        super().__init__(perfil, padre)
        self.shell = shell
        self.newWindowRequested.connect(self._ventana_nueva)

        # El catálogo español que trae Qt WebEngine no cubre estos textos.
        accion = QWebEnginePage.WebAction
        for cual, texto in ((accion.Copy, "Copiar"), (accion.SelectAll, "Seleccionar todo"),
                            (accion.CopyLinkToClipboard, "Copiar dirección del enlace"),
                            (accion.CopyImageToClipboard, "Copiar imagen"),
                            (accion.CopyImageUrlToClipboard, "Copiar dirección de la imagen")):
            self.action(cual).setText(texto)

    def _ventana_nueva(self, peticion) -> None:
        if peticion.isUserInitiated():  # <a target="_blank">
            self.enlace.emit(peticion.requestedUrl())

    def acceptNavigationRequest(self, url: QUrl, tipo, principal: bool) -> bool:  # noqa: N802
        clic = tipo == QWebEnginePage.NavigationType.NavigationTypeLinkClicked
        if url.isLocalFile() and Path(url.toLocalFile()) == self.shell:
            # La carga inicial y los saltos a una sección (#…).
            return url.hasFragment() if clic else self.url().isEmpty()
        # Sin clic no se abre nada: un documento puede llevar un
        # <meta http-equiv="refresh"> que dispararía el navegador él solo.
        if clic:
            self.enlace.emit(url)
        return False

    def javaScriptConsoleMessage(self, nivel, mensaje, linea, fuente):  # noqa: N802
        if DEPURAR:
            print(f"[js:{linea}] {mensaje}", file=sys.stderr)


class Visor(QWebEngineView):
    """El WebView con menú contextual recortado y arrastrar y soltar propio."""

    soltado = Signal(str)

    def __init__(self, padre=None):
        super().__init__(padre)
        self.setAcceptDrops(True)

    def contextMenuEvent(self, evento):  # noqa: N802
        menu = self.createStandardContextMenu()
        # Atrás, recargar, guardar página… romperían el visor.
        fuera = {
            QWebEnginePage.WebAction.Back, QWebEnginePage.WebAction.Forward,
            QWebEnginePage.WebAction.Reload, QWebEnginePage.WebAction.SavePage,
            QWebEnginePage.WebAction.ViewSource, QWebEnginePage.WebAction.OpenLinkInNewTab,
            QWebEnginePage.WebAction.OpenLinkInNewWindow,
            QWebEnginePage.WebAction.OpenLinkInThisWindow,
            QWebEnginePage.WebAction.DownloadLinkToDisk,
            QWebEnginePage.WebAction.DownloadImageToDisk,
        }
        if not DEPURAR:
            fuera.add(QWebEnginePage.WebAction.InspectElement)
        acciones_fuera = {self.page().action(a) for a in fuera}
        for accion in list(menu.actions()):
            if accion in acciones_fuera:
                menu.removeAction(accion)
        # Quita separadores duplicados que quedan al borrar entradas.
        previo_sep = True
        for accion in list(menu.actions()):
            if accion.isSeparator() and previo_sep:
                menu.removeAction(accion)
            previo_sep = accion.isSeparator()
        if menu.actions():
            menu.exec(evento.globalPos())

    def _ruta_md(self, evento) -> str | None:
        if evento.mimeData().hasUrls():
            for url in evento.mimeData().urls():
                if url.isLocalFile():
                    return url.toLocalFile()
        return None

    def dragEnterEvent(self, evento):  # noqa: N802
        if self._ruta_md(evento):
            evento.acceptProposedAction()
        else:
            super().dragEnterEvent(evento)

    def dragMoveEvent(self, evento):  # noqa: N802
        if self._ruta_md(evento):
            evento.acceptProposedAction()
        else:
            super().dragMoveEvent(evento)

    def dropEvent(self, evento):  # noqa: N802
        ruta = self._ruta_md(evento)
        if ruta:
            evento.acceptProposedAction()
            self.soltado.emit(ruta)
        else:
            super().dropEvent(evento)


class _Senales(QObject):
    """Puente para avisar al hilo de la interfaz desde un hilo de trabajo."""

    docx_listo = Signal(str, str, int)  # ruta, error ("" si fue bien), fórmulas sin convertir


# --------------------------------------------------------------------------
# Ventana
# --------------------------------------------------------------------------

class Ventana(QMainWindow):
    def __init__(self, ruta: Path | None = None, terminal: bool = False):
        super().__init__()
        self.terminal = terminal         # exportación sin ventana: sin diálogos
        self.error_carga = ""
        self.ruta: Path | None = None
        self.texto = ""                  # lo que se ve (y se exporta)
        self.en_disco = ""               # lo último leído o guardado
        self.editor_lleno = False        # el editor contiene este documento
        self.formato = archivos.Formato()
        self.ids: list[str] = []
        self.anteriores: list[tuple[Path, float]] = []
        self.cerrada = False
        self.en_espera = None            # qué hacer al acabar una exportación
        self.instantanea: tuple[str, Path] | None = None
        self.listo = False
        self.pendiente = ruta
        self.ajustes = ajustes()
        self.modo_tema = "auto"
        self.fuente = "sans"
        self.zoom = 1.0
        self.remotas = self.ajustes.value("imagenes_remotas", True, type=bool)
        if not terminal:
            self._leer_ajustes()
        self.ocupado = False
        self.tras_exportar = None  # modo terminal: callable(ok, detalle)
        self.senales = _Senales()
        self.senales.docx_listo.connect(self._docx_listo)

        self.shell = rutas.assets() / "shell.html"
        self.setWindowTitle(NOMBRE)
        self.setWindowIcon(QIcon(str(rutas.assets() / "lectormd.svg")))
        self.resize(1140, 840)
        geometria = None if terminal else self.ajustes.value("geometria")
        if geometria:
            self.restoreGeometry(geometria)
        self.setMinimumSize(460, 360)
        self.setAcceptDrops(True)

        self.vigilante = QFileSystemWatcher(self)
        self.vigilante.fileChanged.connect(self._archivo_cambio)
        self.recarga = QTimer(self, singleShot=True, interval=180)
        self.recarga.timeout.connect(self._releer)
        self.vista_previa = QTimer(self, singleShot=True, interval=300)
        self.vista_previa.timeout.connect(self._refrescar_vista)

        self._construir()
        self._acciones()
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda *_: self._aplicar_tema())
        self._aplicar_tema()
        self.visor.load(QUrl.fromLocalFile(str(self.shell)))

    # ------------------------------------------------------------ interfaz
    def _construir(self) -> None:
        # --- motor web: perfil sin disco (ni caché ni cookies persistentes)
        self.perfil = QWebEngineProfile(self)
        self.filtro = Filtro(self)
        self.filtro.remotas = self.remotas
        self.perfil.setUrlRequestInterceptor(self.filtro)
        self.pagina = Pagina(self.perfil, self.shell, self)
        ajustes = self.pagina.settings()
        ajustes.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        ajustes.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        ajustes.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        ajustes.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        ajustes.setAttribute(QWebEngineSettings.WebAttribute.PdfViewerEnabled, False)
        self.pagina.enlace.connect(self._abrir_enlace)
        self.pagina.loadFinished.connect(self._shell_cargado)
        self.pagina.pdfPrintingFinished.connect(self._pdf_listo)
        self.pagina.findTextFinished.connect(self._resultado_busqueda)

        self.visor = Visor(self)
        self.visor.setPage(self.pagina)
        self.visor.soltado.connect(lambda r: self.abrir(Path(r)))

        # --- barra de herramientas
        barra = QToolBar(self)
        barra.setMovable(False)
        barra.setFloatable(False)
        barra.setIconSize(QSize(20, 20))
        barra.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(barra)
        self.barra = barra

        self.a_abrir = QAction("Abrir…", self, shortcut=QKeySequence.StandardKey.Open,
                               toolTip="Abrir documento  (Ctrl+O)")
        self.a_abrir.triggered.connect(self.elegir_archivo)
        barra.addAction(self.a_abrir)

        self.a_atras = QAction("Atrás", self, enabled=False,
                               shortcuts=[QKeySequence("Alt+Left"), QKeySequence(Qt.Key.Key_Back)],
                               toolTip="Volver al documento anterior  (Alt+←)")
        self.a_atras.triggered.connect(self.atras)
        barra.addAction(self.a_atras)

        self.a_indice = QAction("Índice", self, checkable=True, checked=True,
                                shortcut=QKeySequence("F9"), toolTip="Mostrar u ocultar el índice  (F9)")
        self.a_indice.toggled.connect(lambda v: self._js(f"lector.indice({json.dumps(v)})"))
        barra.addAction(self.a_indice)

        self.a_editar = QAction("Editar", self, checkable=True, shortcut=QKeySequence("Ctrl+E"),
                                toolTip="Editar el documento  (Ctrl+E)")
        self.a_editar.toggled.connect(self._mostrar_editor)
        barra.addAction(self.a_editar)
        self.a_guardar = QAction("Guardar", self, enabled=False, shortcut=QKeySequence.StandardKey.Save,
                                 toolTip="Guardar los cambios  (Ctrl+S)")
        self.a_guardar.triggered.connect(lambda: self.guardar())
        barra.addAction(self.a_guardar)
        self.a_guardar_como = QAction("Guardar como…", self, shortcut=QKeySequence("Ctrl+Shift+S"))
        self.a_guardar_como.triggered.connect(lambda: self.guardar_como())

        # Título centrado: dos espaciadores elásticos a los lados.
        barra.addWidget(self._espaciador())
        caja_titulo = QWidget(barra)
        lt = QVBoxLayout(caja_titulo)
        lt.setContentsMargins(0, 0, 0, 0)
        lt.setSpacing(0)
        self.l_titulo = QLabel(NOMBRE, objectName="titulo", alignment=Qt.AlignmentFlag.AlignCenter)
        self.l_subtitulo = QLabel("ningún documento", objectName="subtitulo",
                                  alignment=Qt.AlignmentFlag.AlignCenter)
        fuente_sub = self.l_subtitulo.font()
        fuente_sub.setPointSizeF(max(7.5, fuente_sub.pointSizeF() - 1.5))
        self.l_subtitulo.setFont(fuente_sub)
        for etiqueta in (self.l_titulo, self.l_subtitulo):
            etiqueta.setMaximumWidth(620)
            etiqueta.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        lt.addWidget(self.l_titulo)
        lt.addWidget(self.l_subtitulo)
        barra.addWidget(caja_titulo)
        barra.addWidget(self._espaciador())

        self.a_buscar = QAction("Buscar", self, checkable=True, shortcut=QKeySequence.StandardKey.Find,
                                toolTip="Buscar en el documento  (Ctrl+F)")
        self.a_buscar.toggled.connect(self._mostrar_busqueda)
        barra.addAction(self.a_buscar)

        # Exportar: botón con texto y menú desplegable.
        self.a_pdf = QAction("Exportar a PDF…", self, shortcut=QKeySequence("Ctrl+P"))
        self.a_pdf.triggered.connect(lambda: self.exportar_pdf())
        self.a_docx = QAction("Exportar a Word (.docx)…", self, shortcut=QKeySequence("Ctrl+Shift+E"))
        self.a_docx.triggered.connect(lambda: self.exportar_docx())
        menu_exp = QMenu(self)
        menu_exp.addAction(self.a_pdf)
        menu_exp.addAction(self.a_docx)
        self.b_exportar = QToolButton(self, objectName="exportar", text="Exportar",
                                      toolTip="Exportar a PDF o Word",
                                      popupMode=QToolButton.ToolButtonPopupMode.InstantPopup,
                                      toolButtonStyle=Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.b_exportar.setMenu(menu_exp)
        barra.addWidget(self.b_exportar)

        self.b_menu = QToolButton(self, toolTip="Menú",
                                  popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_menu.setMenu(self._menu_principal())
        barra.addWidget(self.b_menu)

        # --- barra de búsqueda (oculta hasta Ctrl+F)
        self.busqueda = QWidget(self, objectName="busqueda")
        lb = QHBoxLayout(self.busqueda)
        lb.setContentsMargins(12, 6, 10, 6)
        lb.setSpacing(4)
        self.e_buscar = QLineEdit(placeholderText="Buscar en el documento", clearButtonEnabled=True)
        self.e_buscar.setMaximumWidth(360)
        self.e_buscar.textChanged.connect(lambda _: self._buscar(seguir=False))
        self.e_buscar.returnPressed.connect(lambda: self._buscar())
        self.l_coincidencias = QLabel("", objectName="coincidencias")
        self.b_anterior = QToolButton(self, toolTip="Anterior  (Mayús+F3)")
        self.b_anterior.clicked.connect(lambda: self._buscar(atras=True))
        self.b_siguiente = QToolButton(self, toolTip="Siguiente  (F3)")
        self.b_siguiente.clicked.connect(lambda: self._buscar())
        self.b_cerrar_busqueda = QToolButton(self, toolTip="Cerrar  (Esc)")
        self.b_cerrar_busqueda.clicked.connect(lambda: self.a_buscar.setChecked(False))
        lb.addWidget(self.e_buscar)
        lb.addWidget(self.l_coincidencias)
        lb.addWidget(self.b_anterior)
        lb.addWidget(self.b_siguiente)
        lb.addStretch(1)
        lb.addWidget(self.b_cerrar_busqueda)
        self.busqueda.hide()

        self.editor = Editor(self)
        self.editor.hide()
        self.editor.textChanged.connect(self._texto_editado)
        self.editor.verticalScrollBar().valueChanged.connect(lambda _: self._sincronizar_scroll())
        self.divisor = QSplitter(Qt.Orientation.Horizontal, self)
        self.divisor.setChildrenCollapsible(False)
        self.divisor.setHandleWidth(1)
        self.divisor.addWidget(self.editor)
        self.divisor.addWidget(self.visor)
        self.divisor.setSizes([500, 500])

        raiz = QWidget(self, objectName="raiz")
        lr = QVBoxLayout(raiz)
        lr.setContentsMargins(0, 0, 0, 0)
        lr.setSpacing(0)
        lr.addWidget(self.busqueda)
        lr.addWidget(self.divisor, 1)
        self.setCentralWidget(raiz)
        self._habilitar_documento(False)

    @staticmethod
    def _espaciador() -> QWidget:
        w = QWidget()
        w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        return w

    def _menu_principal(self) -> QMenu:
        menu = QMenu(self)

        self.m_recientes = QMenu("Abrir reciente", self)
        self.m_recientes.aboutToShow.connect(self._llenar_recientes)
        menu.addMenu(self.m_recientes)
        menu.addAction(self.a_guardar)
        menu.addAction(self.a_guardar_como)
        menu.addSeparator()

        grupo_tema = QActionGroup(self)
        self.acciones_tema = {}
        for clave, texto in (("auto", "Tema del sistema"), ("claro", "Tema claro"), ("oscuro", "Tema oscuro")):
            a = QAction(texto, self, checkable=True, checked=(clave == self.modo_tema))
            a.triggered.connect(lambda _=False, c=clave: self._set_tema(c))
            grupo_tema.addAction(a)
            menu.addAction(a)
            self.acciones_tema[clave] = a
        menu.addSeparator()

        grupo_fuente = QActionGroup(self)
        for clave, texto in (("sans", "Tipografía sans"), ("serif", "Tipografía serif")):
            a = QAction(texto, self, checkable=True, checked=(clave == self.fuente))
            a.triggered.connect(lambda _=False, c=clave: self._set_fuente(c))
            grupo_fuente.addAction(a)
            menu.addAction(a)
        menu.addSeparator()

        for texto, atajos, factor in (
            ("Acercar", [QKeySequence.StandardKey.ZoomIn, QKeySequence("Ctrl+=")], 0.1),
            ("Alejar", [QKeySequence.StandardKey.ZoomOut], -0.1),
            ("Tamaño normal", [QKeySequence("Ctrl+0")], 0),
        ):
            a = QAction(texto, self)
            a.setShortcuts(atajos)
            a.triggered.connect(lambda _=False, f=factor: self._zoom(f))
            menu.addAction(a)
            self.addAction(a)
        menu.addSeparator()

        a_remotas = QAction("Cargar imágenes de internet", self, checkable=True, checked=self.remotas)
        a_remotas.toggled.connect(self._set_remotas)
        menu.addAction(a_remotas)
        self.a_recargar = QAction("Recargar", self, shortcuts=[QKeySequence("Ctrl+R"), QKeySequence("F5")])
        self.a_recargar.triggered.connect(self.recargar)
        menu.addAction(self.a_recargar)
        a_acerca = QAction(f"Acerca de {NOMBRE}", self)
        a_acerca.triggered.connect(self._acerca)
        menu.addAction(a_acerca)
        menu.addSeparator()
        a_salir = QAction("Salir", self, shortcut=QKeySequence.StandardKey.Quit)
        a_salir.triggered.connect(QApplication.instance().quit)
        menu.addAction(a_salir)
        return menu

    def _acciones(self) -> None:
        """Atajos que no tienen botón visible."""
        for atajo, funcion in (
            ("Ctrl+W", self.close),
            ("F3", lambda: self._buscar_desde_atajo(False)),
            ("Shift+F3", lambda: self._buscar_desde_atajo(True)),
            ("Escape", self._escape),
        ):
            a = QAction(self, shortcut=QKeySequence(atajo))
            a.triggered.connect(funcion)
            self.addAction(a)
        for a in (self.a_pdf, self.a_docx, self.a_recargar, self.a_guardar_como):
            self.addAction(a)

    def _habilitar_documento(self, si: bool) -> None:
        for w in (self.a_pdf, self.a_docx, self.a_recargar, self.b_exportar):
            w.setEnabled(si and not self.ocupado)
        for w in (self.a_buscar, self.a_editar, self.a_guardar_como):
            w.setEnabled(si)

    def _escape(self) -> None:
        self._js("lector.cerrarLupa()")
        self.a_buscar.setChecked(False)

    # ------------------------------------------------------------- ajustes
    def _leer_ajustes(self) -> None:
        tema, fuente = self.ajustes.value("tema"), self.ajustes.value("fuente")
        self.modo_tema = tema if tema in ("auto", "claro", "oscuro") else "auto"
        self.fuente = fuente if fuente in ("sans", "serif") else "sans"
        try:
            self.zoom = min(3.0, max(0.4, float(self.ajustes.value("zoom", 1.0))))
        except (TypeError, ValueError):
            self.zoom = 1.0

    def _set_remotas(self, si: bool) -> None:
        self.remotas = self.filtro.remotas = si
        self.ajustes.setValue("imagenes_remotas", si)
        if self.ruta:
            self._mostrar(conservar_scroll=True)

    def _recientes(self) -> list[str]:
        valor = self.ajustes.value("recientes") or []
        return [valor] if isinstance(valor, str) else list(valor)

    def _anotar_reciente(self, ruta: Path) -> None:
        if self.terminal:
            return
        lista = [str(ruta), *(r for r in self._recientes() if r != str(ruta))]
        self.ajustes.setValue("recientes", lista[:MAX_RECIENTES])

    def _llenar_recientes(self) -> None:
        self.m_recientes.clear()
        lista = self._recientes()
        for r in lista:
            # En un menú, & marca la tecla de acceso: se escribe doble.
            a = self.m_recientes.addAction(self._recortar(r, 70, izquierda=True).replace("&", "&&"))
            a.triggered.connect(lambda _=False, ruta=r: self.abrir(Path(ruta)))
        if not lista:
            self.m_recientes.addAction("Ninguno todavía").setEnabled(False)
            return
        self.m_recientes.addSeparator()
        self.m_recientes.addAction("Vaciar la lista").triggered.connect(lambda: self.ajustes.remove("recientes"))

    # --------------------------------------------------------------- tema
    def _tema_efectivo(self) -> str:
        if self.modo_tema != "auto":
            return self.modo_tema
        esquema = QGuiApplication.styleHints().colorScheme()
        return "oscuro" if esquema == Qt.ColorScheme.Dark else "claro"

    def _aplicar_tema(self) -> None:
        if self.cerrada:
            return
        tema = self._tema_efectivo()
        c = PALETAS[tema]
        self.setStyleSheet(QSS.format(**c))
        # El fondo del WebView antes de pintar evita un destello blanco.
        if not self.ocupado:
            self.pagina.setBackgroundColor(QColor(c["fondo"]))
        pintar = lambda n: icono(n, c["suave"], c["acento"], apagado=c["borde"])  # noqa: E731
        self.a_abrir.setIcon(pintar("abrir"))
        self.a_indice.setIcon(pintar("indice"))
        self.a_atras.setIcon(pintar("atras"))
        self.a_editar.setIcon(pintar("editar"))
        self.a_guardar.setIcon(pintar("guardar"))
        self.editor.resaltador.colores(c)
        self.a_buscar.setIcon(pintar("buscar"))
        self.b_exportar.setIcon(pintar("exportar"))
        self.b_menu.setIcon(pintar("menu"))
        self.a_pdf.setIcon(pintar("pdf"))
        self.a_docx.setIcon(pintar("word"))
        self.b_anterior.setIcon(pintar("anterior"))
        self.b_siguiente.setIcon(pintar("siguiente"))
        self.b_cerrar_busqueda.setIcon(pintar("cerrar"))
        self._js(f"lector.tema({json.dumps(tema)})")

    def _set_tema(self, modo: str) -> None:
        self.modo_tema = modo
        self.ajustes.setValue("tema", modo)
        self._aplicar_tema()

    def _set_fuente(self, cual: str) -> None:
        self.fuente = cual
        self.ajustes.setValue("fuente", cual)
        self._js(f"lector.fuente({json.dumps(cual)})")

    def _zoom(self, delta: float) -> None:
        z = 1.0 if delta == 0 else min(3.0, max(0.4, self.visor.zoomFactor() + delta))
        self.zoom = z
        self.visor.setZoomFactor(z)
        self.ajustes.setValue("zoom", z)

    # ------------------------------------------------------------ carga web
    def _js(self, codigo: str, cb=None) -> None:
        if not self.listo:
            return
        if cb is None:
            self.pagina.runJavaScript(codigo, 0)
        else:
            self.pagina.runJavaScript(codigo, 0, cb)

    def _shell_cargado(self, ok: bool) -> None:
        if not ok or self.listo:
            return
        self.listo = True
        self.visor.setZoomFactor(self.zoom)
        self._js(f"lector.estilos({json.dumps(renderer.css_resaltado())})")
        self._js(f"lector.fuente({json.dumps(self.fuente)})")
        self._aplicar_tema()
        if self.pendiente:
            ruta, self.pendiente = self.pendiente, None
            self.abrir(ruta)
        self._js("document.body.classList.remove('arrancando')")

    # ---------------------------------------------------------- documento
    def _error(self, titulo: str, detalle: str) -> None:
        if self.terminal:
            self.error_carga = detalle.replace("\n\n", ": ")
        else:
            QMessageBox.warning(self, titulo, detalle)

    def abrir(self, ruta: Path, ancla: str = "", posicion: float | None = None) -> bool:
        """Abre un documento. Devuelve False si no se pudo o se canceló."""
        ruta = Path(ruta).expanduser()
        if not self.listo:
            self.pendiente = ruta
            return False
        if self.ocupado:
            # Cambiar de documento a mitad de una exportación la estropearía.
            self.en_espera = lambda: self.abrir(ruta, ancla, posicion)
            return False
        try:
            # Primero se comprueba que se puede leer: no hay que preguntar por
            # los cambios si al final no se va a abrir nada.
            texto, formato = archivos.leer(ruta)
            if self._hay_cambios():
                if not self._confirmar_cambios():
                    return False
                texto, formato = archivos.leer(ruta)
        except OSError as e:
            self._error("No se pudo abrir", f"{ruta}\n\n{e.strerror or e}")
            return False
        previa = self.ruta
        self.ruta, self.formato = ruta.resolve(), formato
        self.texto = self.en_disco = texto
        self._llenar_editor()
        if not self._mostrar(ancla=ancla, posicion=posicion):
            self.ruta = previa if previa == self.ruta else None
            self._habilitar_documento(self.ruta is not None)
            return False
        self._habilitar_documento(True)
        self._vigilar(self.ruta)
        self._anotar_reciente(self.ruta)
        return True

    def _mostrar(self, conservar_scroll: bool = False, ancla: str = "", posicion: float | None = None) -> bool:
        """Convierte self.texto y lo pinta en el visor."""
        try:
            doc = renderer.renderizar(self.texto, lineas=self.a_editar.isChecked())
        except Exception as e:  # noqa: BLE001 — se informa en vez de quedarse mudo
            self._error("No se pudo mostrar", f"{self.ruta}\n\n{type(e).__name__}: {e}")
            return False
        titulo = doc.titulo or self.ruta.stem
        self.ids = doc.ids
        datos = {
            "cuerpo": _absolutizar(doc.cuerpo, self.ruta.parent),
            "indice": doc.indice,
            "meta": doc.meta,
            "titulo": titulo,
            "idTitulo": doc.id_titulo,
            "palabras": doc.palabras,
            "minutos": doc.minutos,
            "conservarScroll": conservar_scroll,
            "editando": self._editando(),
            "ancla": (renderer.resolver_ancla(doc.ids, ancla) or "") if ancla else "",
            "posicion": posicion,
        }
        self._js(f"lector.cargar({json.dumps(datos)})")

        self.l_titulo.setText(self._recortar(titulo, 70))
        carpeta = str(self.ruta.parent)
        casa = str(Path.home())
        if carpeta == casa or carpeta.startswith(casa + os.sep):
            carpeta = "~" + carpeta[len(casa):]
        self.l_subtitulo.setText(self._recortar(carpeta, 90, izquierda=True))
        self.l_subtitulo.setToolTip(str(self.ruta))
        # Qt cambia [*] por un asterisco cuando hay cambios sin guardar.
        self.setWindowTitle(f"{titulo.replace('[*]', '')}[*] — {NOMBRE}")
        self.a_indice.setEnabled(len(doc.indice) > 1)
        return True

    def _abrir_enlace(self, url: QUrl) -> None:
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        if not url.isLocalFile() or url.host():
            self._avisar("Este tipo de enlace no se puede abrir", "error")
            return
        ruta = Path(url.toLocalFile())
        if ruta.suffix.lower() in EXTENSIONES:
            ancla = url.fragment(QUrl.ComponentFormattingOption.FullyDecoded)
            # Se recuerda por dónde iba la lectura, para poder volver.
            self._js("window.scrollY", lambda y: self._seguir_enlace(ruta, ancla, y))
        elif not ruta.exists():
            self._avisar(f"No existe: {ruta.name}", "error")
        elif ruta.is_dir() or ruta.resolve().suffix.lower() in ABRIR_DIRECTO:
            QDesktopServices.openUrl(url)
        else:
            self._avisar(f"Por seguridad, {ruta.name} no se abre directamente: se muestra su carpeta")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta.parent)))

    def _seguir_enlace(self, ruta: Path, ancla: str, posicion) -> None:
        origen = self.ruta
        if ruta.resolve() == origen:
            destino = renderer.resolver_ancla(self.ids, ancla) if ancla else None
            self._js(f"lector.irA({json.dumps(destino or '')})")
            return
        if self.abrir(ruta, ancla) and origen:
            self.anteriores.append((origen, float(posicion or 0)))
            self.a_atras.setEnabled(True)

    def atras(self) -> None:
        if self.anteriores and not self.ocupado:
            ruta, posicion = self.anteriores[-1]
            if self.abrir(ruta, posicion=posicion):
                self.anteriores.pop()
                self.a_atras.setEnabled(bool(self.anteriores))

    # ------------------------------------------------------------- edición
    def _editando(self) -> bool:
        return self.a_editar.isChecked()

    def _hay_cambios(self) -> bool:
        # Se compara el texto en vez de usar document().isModified(): Qt
        # también marca como cambiado lo que solo se ha coloreado.
        return self.editor_lleno and self.editor.texto() != self.en_disco

    def _modificado(self) -> None:
        si = self._hay_cambios()
        self.setWindowModified(si)
        self.a_guardar.setEnabled(si)

    def _llenar_editor(self) -> None:
        """El editor solo se llena al usarlo: leer no debe costar más."""
        self.editor.blockSignals(True)
        self.editor_lleno = self._editando()
        self.editor.poner(self.texto if self.editor_lleno else "")
        self.editor.blockSignals(False)
        self._modificado()
        self.vista_previa.stop()

    def _mostrar_editor(self, visible: bool) -> None:
        if visible and not self._hay_cambios():
            self._llenar_editor()
        elif not visible:
            self._refrescar_vista()
        self.editor.setVisible(visible)
        if self.ruta and not self.ocupado:
            self._mostrar(conservar_scroll=True)
        (self.editor if visible else self.visor).setFocus()

    def _texto_editado(self) -> None:
        self._modificado()
        self.vista_previa.start()

    def _refrescar_vista(self) -> None:
        """Pasa a la vista previa lo escrito en el editor."""
        if self.ocupado:
            self.vista_previa.start()
            return
        self.vista_previa.stop()
        if not self._editando() and not self._hay_cambios():
            return
        texto = self.editor.texto()
        if self.ruta and texto != self.texto:
            self.texto = texto
            inicio = time.perf_counter()
            self._mostrar(conservar_scroll=True)
            # En documentos muy largos se espera a una pausa más clara al
            # escribir, para que convertirlos no entorpezca el teclado.
            coste = (time.perf_counter() - inicio) * 1000
            self.vista_previa.setInterval(int(min(2000, max(300, 3 * coste))))

    def _sincronizar_scroll(self) -> None:
        if self._editando() and not self.ocupado:
            self._js(f"lector.irALinea({self.editor.primera_linea()})")

    def _confirmar_cambios(self) -> bool:
        """True si se puede dejar el documento actual."""
        if not self._hay_cambios():
            return True
        b = QMessageBox.StandardButton
        caja = QMessageBox(QMessageBox.Icon.Warning, "Cambios sin guardar",
                           f"¿Guardar los cambios de «{self.ruta.name}»?", b.Save | b.Discard | b.Cancel, self)
        for boton, texto in ((b.Save, "Guardar"), (b.Discard, "Descartar"), (b.Cancel, "Cancelar")):
            caja.button(boton).setText(texto)
        caja.setDefaultButton(b.Save)
        respuesta = caja.exec()
        if respuesta == b.Save:
            return self.guardar()
        if respuesta == b.Discard:
            return True
        return False

    def _cambio_ajeno(self) -> bool:
        """¿Otro programa cambió el archivo desde que se leyó?"""
        try:
            return archivos.leer(self.ruta)[0] != self.en_disco
        except OSError:
            return False

    def guardar(self) -> bool:
        if not self.ruta or not self._hay_cambios():
            return True
        if self._cambio_ajeno():
            b = QMessageBox.StandardButton
            respuesta = QMessageBox.question(
                self, "El archivo cambió en disco",
                f"Otro programa modificó «{self.ruta.name}» mientras lo editabas.\n\n"
                "¿Guardar de todos modos y reemplazar esa versión?", b.Yes | b.No, b.No)
            if respuesta != b.Yes:
                return False
        return self._escribir(self.ruta)

    def guardar_como(self) -> bool:
        if not self.ruta:
            return False
        destino, _ = QFileDialog.getSaveFileName(self, "Guardar como", str(self.ruta), FILTRO_MD)
        if not destino:
            return False
        ruta = Path(destino)
        return self._escribir(ruta if ruta.suffix else ruta.with_suffix(".md"))

    def _escribir(self, ruta: Path) -> bool:
        texto = self.editor.texto() if self._editando() or self._hay_cambios() else self.texto
        try:
            formato = archivos.guardar(ruta, texto, self.formato)
        except OSError as e:
            self._error("No se pudo guardar", f"{ruta}\n\n{e.strerror or e}")
            return False
        self.formato, self.ruta = formato, ruta.resolve()
        self.texto = self.en_disco = texto
        self._modificado()
        if not self.ocupado:
            self._mostrar(conservar_scroll=True)
        self._vigilar(self.ruta)
        self._anotar_reciente(self.ruta)
        self._avisar(f"Guardado · {self.ruta.name}")
        return True

    @staticmethod
    def _recortar(texto: str, maximo: int, izquierda: bool = False) -> str:
        if len(texto) <= maximo:
            return texto
        return "…" + texto[-(maximo - 1):] if izquierda else texto[: maximo - 1] + "…"

    def recargar(self) -> None:
        """Vuelve a leer el archivo a petición del usuario."""
        if self.ruta and not self.ocupado:
            self._js("window.scrollY", lambda y: self.abrir(self.ruta, posicion=y))

    def _releer(self) -> None:
        """El archivo cambió en disco: actualiza la vista si procede."""
        if not self.ruta or self.cerrada:
            return
        if self.ocupado:
            self.recarga.start()
            return
        try:
            texto, formato = archivos.leer(self.ruta)
        except OSError:
            # Se borró o lo están reescribiendo: se espera a que vuelva.
            QTimer.singleShot(1000, self._releer)
            return
        self._vigilar(self.ruta)
        if texto == self.en_disco:
            return
        if self._hay_cambios():
            self._avisar("El archivo cambió en disco; tus cambios sin guardar siguen aquí", "error")
            return
        self.texto = self.en_disco = texto
        self.formato = formato
        if self._editando():
            self.editor.blockSignals(True)
            self.editor.actualizar(texto)
            self.editor.blockSignals(False)
            self._modificado()
        self._mostrar(conservar_scroll=True)

    def _vigilar(self, ruta: Path) -> None:
        """Recarga sola si el archivo cambia en disco mientras lo lees."""
        viejos = self.vigilante.files()
        if viejos:
            self.vigilante.removePaths(viejos)
        self.vigilante.addPath(str(ruta))

    def _archivo_cambio(self, _ruta: str) -> None:
        self.recarga.start()

    def elegir_archivo(self) -> None:
        inicio = str(self.ruta.parent) if self.ruta else str(Path.home())
        ruta, _ = QFileDialog.getOpenFileName(self, "Abrir documento", inicio, FILTRO_MD)
        if ruta:
            self.abrir(Path(ruta))

    # ------------------------------------------------------------ búsqueda
    def _mostrar_busqueda(self, visible: bool) -> None:
        self.busqueda.setVisible(visible)
        if visible:
            self.e_buscar.setFocus()
            self.e_buscar.selectAll()
        else:
            self.pagina.findText("")
            self.l_coincidencias.setText("")
            (self.editor if self._editando() else self.visor).setFocus()

    def _buscar_desde_atajo(self, atras: bool) -> None:
        if not self.a_buscar.isChecked():
            self.a_buscar.setChecked(True)
            return
        self._buscar(atras)

    def _buscar(self, atras: bool = False, seguir: bool = True) -> None:
        texto = self.e_buscar.text()
        if self._editando():
            self.editor.buscar(texto, atras, seguir)
        banderas = QWebEnginePage.FindFlag.FindBackward if atras else QWebEnginePage.FindFlag(0)
        self.pagina.findText(texto, banderas)
        if not texto:
            self.l_coincidencias.setText("")

    def _resultado_busqueda(self, resultado) -> None:
        total = resultado.numberOfMatches()
        if not self.e_buscar.text():
            self.l_coincidencias.setText("")
        elif total:
            self.l_coincidencias.setText(f"{resultado.activeMatch()} de {total}")
        else:
            self.l_coincidencias.setText("sin resultados")

    # ---------------------------------------------------------- exportación
    def _avisar(self, texto: str, tipo: str = "ok") -> None:
        self._js(f"lector.avisar({json.dumps(texto)}, {json.dumps(tipo)})")

    def _set_ocupado(self, si: bool) -> None:
        self.ocupado = si
        if si:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()
        self._habilitar_documento(self.ruta is not None)
        if not si:
            QTimer.singleShot(0, self._tras_ocupado)

    def _tras_ocupado(self) -> None:
        accion, self.en_espera = self.en_espera, None
        if accion and not self.cerrada and not self.ocupado:
            accion()

    def _pedir_destino(self, titulo: str, extension: str, filtro: str) -> Path | None:
        sugerido = str(self.ruta.with_suffix(extension))
        destino, _ = QFileDialog.getSaveFileName(self, titulo, sugerido, filtro)
        if not destino:
            return None
        if not destino.lower().endswith(extension):
            destino += extension
        return Path(destino)

    def _esperar(self, expresion: str, luego, limite: float, fallo) -> None:
        """Sondea una expresión JS hasta que sea verdadera o venza el plazo."""
        inicio = time.monotonic()

        def sondear():
            def respuesta(valor):
                if valor:
                    luego()
                elif time.monotonic() - inicio > limite:
                    fallo()
                else:
                    QTimer.singleShot(60, sondear)

            if not self.cerrada:
                self.pagina.runJavaScript(expresion, 0, respuesta)

        sondear()

    def _empezar_exportacion(self) -> None:
        self._refrescar_vista()
        self._set_ocupado(True)
        # Lo que se exporta es lo que había al pedirlo, pase lo que pase luego.
        self.instantanea = (self.texto, self.ruta.parent)

    def _fallo_exportacion(self, detalle: str) -> None:
        self._js("lector.restaurar()")
        self._set_ocupado(False)
        self._avisar(f"No se pudo exportar: {detalle}", "error")
        if self.tras_exportar:
            self.tras_exportar(False, detalle)

    def exportar_pdf(self, destino: Path | None = None) -> None:
        if not self.ruta or self.ocupado:
            return
        if destino is None:
            destino = self._pedir_destino("Exportar a PDF", ".pdf", "PDF (*.pdf)")
        if not destino:
            return
        self._empezar_exportacion()
        self._js("lector.prepararExportacion({svg: false})")
        self._esperar("window.__exportListo === true", lambda: self._imprimir(destino), 20,
                      lambda: self._fallo_exportacion("el documento tardó demasiado en prepararse"))

    def _imprimir(self, destino: Path) -> None:
        # El color de fondo del motor web se cuela en los márgenes del PDF.
        self.pagina.setBackgroundColor(QColor("white"))
        pagina = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                             QMarginsF(16, 16, 16, 18), QPageLayout.Unit.Millimeter)
        self.pagina.printToPdf(str(destino), pagina)

    def _pdf_listo(self, ruta: str, ok: bool) -> None:
        self._js("lector.restaurar()")
        self.pagina.setBackgroundColor(QColor(PALETAS[self._tema_efectivo()]["fondo"]))
        self._set_ocupado(False)
        if ok:
            _permisos_normales(Path(ruta))
            self._avisar(f"PDF guardado · {Path(ruta).name}")
        else:
            self._avisar("No se pudo escribir el PDF", "error")
        if self.tras_exportar:
            self.tras_exportar(ok, ruta)

    def exportar_docx(self, destino: Path | None = None) -> None:
        if not self.ruta or self.ocupado:
            return
        if destino is None:
            destino = self._pedir_destino("Exportar a Word", ".docx", "Documento de Word (*.docx)")
        if not destino:
            return
        self._empezar_exportacion()
        self._avisar("Exportando a Word…")
        # Word no entiende Mermaid: los diagramas se repintan en tema claro con
        # etiquetas SVG puras y se pasan a PNG antes de construir el .docx.
        self._js("lector.prepararExportacion({svg: true})")
        self._esperar("window.__exportListo === true", lambda: self._capturar(destino), 20,
                      lambda: self._fallo_exportacion("el documento tardó demasiado en prepararse"))

    def _capturar(self, destino: Path) -> None:
        self._js("lector.capturarDiagramas()")
        self._esperar(
            "window.__diagramas !== null && window.__diagramas !== undefined",
            lambda: self.pagina.runJavaScript("window.__diagramas", 0,
                                              lambda js: self._construir_docx(destino, js)),
            30,
            lambda: self._fallo_exportacion("los diagramas tardaron demasiado"),
        )

    def _construir_docx(self, destino: Path, js: str | None) -> None:
        self._js("lector.restaurar()")
        try:
            diagramas = json.loads(js) if js else []
        except (TypeError, ValueError):
            diagramas = []
        texto, carpeta = self.instantanea
        remotas = self.remotas

        # python-docx puede tardar (imágenes remotas): fuera del hilo de la UI.
        def trabajo():
            try:
                fallidas = exportar.exportar_docx(texto, destino, carpeta, diagramas, remotas)
                self.senales.docx_listo.emit(str(destino), "", fallidas)
            except Exception as e:  # noqa: BLE001 — se informa al usuario
                self.senales.docx_listo.emit(str(destino), f"{type(e).__name__}: {e}", 0)

        threading.Thread(target=trabajo, daemon=True).start()

    def _docx_listo(self, ruta: str, error: str, fallidas: int) -> None:
        self._set_ocupado(False)
        aviso = ""
        if fallidas:
            aviso = "1 fórmula quedó como texto" if fallidas == 1 else f"{fallidas} fórmulas quedaron como texto"
        if self.tras_exportar:
            if aviso and not error:
                print(f"! {aviso}: Word no admite esa notación", file=sys.stderr, flush=True)
            self.tras_exportar(not error, error or ruta)
            return
        if error:
            self._avisar("No se pudo exportar a Word", "error")
            QMessageBox.warning(self, "Error al exportar", error)
        else:
            self._avisar(f"Word guardado · {Path(ruta).name}" + (f" · {aviso}" if aviso else ""),
                         "aviso" if aviso else "ok")

    # -------------------------------------------------------------- varios
    def _acerca(self) -> None:
        acento = PALETAS[self._tema_efectivo()]["acento"]
        QMessageBox.about(
            self,
            f"Acerca de {NOMBRE}",
            f"<h3>{NOMBRE} {__version__}</h3>"
            "<p>Visor de Markdown con exportación a PDF y Word.</p>"
            "<p>Creado por <b>Darwin J. Bolívar V.</b><br>"
            f"<a href='https://www.youtube.com/@bdarwinj' style='color:{acento}'>"
            "youtube.com/@bdarwinj</a></p>"
            "<p style='color:gray'>Construido con Qt (PySide6, LGPLv3), markdown-it-py, "
            "Pygments, python-docx, Mermaid y KaTeX.</p>",
        )

    # El visor gestiona lo que se le suelta encima; esto cubre el resto de la
    # ventana, incluido el editor.
    def dragEnterEvent(self, evento):  # noqa: N802
        if any(u.isLocalFile() for u in evento.mimeData().urls()):
            evento.acceptProposedAction()

    def dropEvent(self, evento):  # noqa: N802
        ruta = next((u.toLocalFile() for u in evento.mimeData().urls() if u.isLocalFile()), None)
        if ruta:
            evento.acceptProposedAction()
            self.abrir(Path(ruta))

    def closeEvent(self, evento):  # noqa: N802
        if self.ocupado:
            # Cerrar ahora dejaría el archivo a medias.
            self.en_espera = self.close
            self._avisar("Se cerrará al terminar la exportación")
            evento.ignore()
            return
        if not self._confirmar_cambios():
            evento.ignore()
            return
        self.cerrada, self.listo = True, False
        self.recarga.stop()
        self.vista_previa.stop()
        self.ajustes.setValue("geometria", self.saveGeometry())
        # El perfil debe morir después de la página o Qt avisa en la consola.
        self.visor.setPage(None)
        self.pagina.deleteLater()
        super().closeEvent(evento)


# --------------------------------------------------------------------------
# Arranque
# --------------------------------------------------------------------------

def _fuente_interfaz(app: QApplication) -> None:
    familias = set(QFontDatabase.families())
    for candidata in ("Inter", "Segoe UI Variable Text", "Segoe UI", "Cantarell", "Noto Sans"):
        if candidata in familias:
            f = QFont(candidata)
            f.setPointSizeF(app.font().pointSizeF())
            app.setFont(f)
            return


def _argumentos(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    p = argparse.ArgumentParser(
        prog="lectormd",
        description="Visor de Markdown con exportación a PDF y Word.",
        epilog="Ejemplo:  lectormd informe.md --pdf informe.pdf --docx informe.docx",
    )
    p.add_argument("archivos", nargs="*", type=Path, help="documentos .md que abrir")
    p.add_argument("--pdf", type=Path, metavar="SALIDA", help="exportar a PDF sin abrir la ventana")
    p.add_argument("--docx", type=Path, metavar="SALIDA", help="exportar a Word sin abrir la ventana")
    p.add_argument("-v", "--version", action="version", version=f"{NOMBRE} {__version__}")
    # Lo que no reconozca (p. ej. -platform de Qt) se le pasa a Qt.
    return p.parse_known_args(argv[1:])


def _exportar_por_terminal(entrada: Path, pdf: Path | None, docx: Path | None) -> int:
    """Exporta sin mostrar ventana: útil para scripts y conversiones en lote."""
    pendientes = [(t, d.resolve()) for t, d in (("pdf", pdf), ("docx", docx)) if d]
    v = Ventana(entrada, terminal=True)
    codigo = {"valor": 0}

    def siguiente():
        if not pendientes:
            QApplication.instance().exit(codigo["valor"])
            return
        tipo, destino = pendientes.pop(0)
        (v.exportar_pdf if tipo == "pdf" else v.exportar_docx)(destino)

    def terminado(ok: bool, detalle: str):
        print(f"{'✓' if ok else '✗'} {detalle}", file=sys.stdout if ok else sys.stderr, flush=True)
        if not ok:
            codigo["valor"] = 1
        QTimer.singleShot(0, siguiente)

    v.tras_exportar = terminado
    # En la plataforma offscreen "mostrar" no abre nada en pantalla, pero hace
    # que Chromium maquete y pinte la página como si estuviera visible.
    if QGuiApplication.platformName() == "offscreen":
        v.show()
    arranque = time.monotonic()

    def esperar_documento():
        if v.error_carga:
            print(f"✗ {v.error_carga}", file=sys.stderr, flush=True)
            QApplication.instance().exit(1)
            return

        def respuesta(listo):
            if listo:
                siguiente()
            elif time.monotonic() - arranque > 60:
                print("✗ el documento no terminó de cargar", file=sys.stderr)
                QApplication.instance().exit(1)
            else:
                QTimer.singleShot(100, esperar_documento)

        if v.listo:
            v.pagina.runJavaScript("window.__docCargado === true", 0, respuesta)
        else:
            QTimer.singleShot(100, esperar_documento)

    # Un error dentro de una llamada de Qt no detiene el bucle de eventos: sin
    # esto el proceso quedaría colgado en vez de fallar.
    def error_inesperado(tipo, valor, traza):
        sys.__excepthook__(tipo, valor, traza)
        codigo["valor"] = 1
        QApplication.instance().exit(1)

    sys.excepthook = error_inesperado
    QTimer.singleShot(100, esperar_documento)
    resultado = QApplication.instance().exec()

    # La página debe destruirse antes que su perfil; si no, Qt WebEngine puede
    # caerse al cerrar y el código de salida deja de ser fiable.
    v.visor.setPage(None)
    v.pagina.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return resultado or codigo["valor"]


def _traducir(app: QApplication) -> None:
    """Pone en español los textos propios de Qt (menú contextual, diálogos)."""
    carpeta = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    for catalogo in ("qtbase_es", "qtwebengine_es"):
        t = QTranslator(app)
        if t.load(catalogo, carpeta):
            app.installTranslator(t)


def _consola_segura() -> None:
    """Evita que un carácter que la consola no admite (p. ej. ✓ en la cp1252
    de Windows) haga fallar la exportación: se sustituye por '?'."""
    for flujo in (sys.stdout, sys.stderr):
        if flujo is not None and hasattr(flujo, "reconfigure"):
            flujo.reconfigure(errors="replace")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args, resto_qt = _argumentos(argv)
    por_terminal = bool(args.pdf or args.docx)

    if por_terminal:
        _consola_segura()
        if len(args.archivos) != 1:
            print("Para exportar indica exactamente un documento .md", file=sys.stderr)
            return 2
        if not args.archivos[0].is_file():
            print(f"No existe: {args.archivos[0]}", file=sys.stderr)
            return 2
        origen = args.archivos[0].resolve()
        if origen in [d.resolve() for d in (args.pdf, args.docx) if d]:
            print("La salida no puede ser el propio documento", file=sys.stderr)
            return 2
        # Sin ventana: plataforma offscreen y sin GPU, que en ese modo falla.
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        banderas = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
        if "--disable-gpu" not in banderas:
            os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{banderas} --disable-gpu".strip()

    app = QApplication([argv[0], *resto_qt])
    app.setApplicationName(NOMBRE)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(NOMBRE)
    app.setDesktopFileName("lectormd")
    app.setStyle("Fusion")
    _fuente_interfaz(app)
    _traducir(app)

    if por_terminal:
        return _exportar_por_terminal(args.archivos[0], args.pdf, args.docx)

    ventanas = [Ventana(r) for r in args.archivos] or [Ventana()]
    for v in ventanas:
        v.show()
    app._ventanas = ventanas  # que el recolector no las cierre
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
