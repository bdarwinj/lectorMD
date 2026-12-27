"""La ventana: visor, enlaces, exportación y vigilancia del archivo."""

import subprocess
import sys

import pytest
from docx import Document
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lectormd import app as A
from lectormd import renderer


def test_encabezados_no_chocan_con_la_interfaz(banco):
    banco.abrir("# Doc\n\n## Progreso\n\n## Índice\n\n## Meta\n\n## Cabecera\n\n## Lupa\n")
    estilos = banco.js("[...new Set([...document.querySelectorAll('.contenido h2')].map(e => {"
                       "const c = getComputedStyle(e); return c.position + c.fontSize + c.display}))].length")
    assert estilos == 1


def test_no_se_abre_nada_sin_clic(banco):
    banco.abrir('# M\n\n<meta http-equiv="refresh" content="0;url=http://ejemplo.invalid/">\n')
    banco.pausa(1)
    assert banco.abiertos == [] and banco.js("document.querySelector('#_ui_titulo').textContent") == "M"


def test_enlaces(banco):
    for n in ("a.exe", "b.pdf"):
        (banco.carpeta / n).write_text("x")
    banco.abrir("[a](a.exe) [b](b.pdf) [c](https://a.es) [d](no.pdf) [e](//equipo/x.pdf)")

    def clic(i):
        banco.abiertos.clear()
        banco.js(f"document.querySelectorAll('.contenido a')[{i}].click()")
        banco.pausa(0.3)
        return list(banco.abiertos)

    assert clic(0) == [f"file://{banco.carpeta}"]
    assert clic(1) == [f"file://{banco.carpeta}/b.pdf"]
    assert clic(2) == ["https://a.es/"]
    assert clic(3) == [] and clic(4) == []


def test_enlace_a_seccion_y_atras(banco):
    (banco.carpeta / "otro.md").write_text("# Otro\n\n" + "x\n\n" * 200 + "## Sección ñ\n\n" + "x\n\n" * 200)
    banco.abrir("# Uno\n\n" + "y\n\n" * 200 + "[ir](otro.md#sección-ñ)")
    banco.js("scrollTo({top: 3000, behavior: 'instant'})")
    banco.js("document.querySelector('.contenido a').click()")
    banco.hasta(lambda: banco.v.ruta.name == "otro.md")
    assert abs(banco.js("document.querySelector('.contenido h2').getBoundingClientRect().top")) < 60
    banco.v.atras()
    assert banco.v.ruta.name == "doc.md" and banco.js("scrollY") == 3000 and not banco.v.a_atras.isEnabled()


def test_absolutizar(tmp_path):
    def f(md):
        return A._absolutizar(renderer.renderizar(md).cuerpo, tmp_path)

    assert "src='foo.png'" in f("`<img src='foo.png'>`")
    assert f'href="file://{tmp_path}/a%20b.md#s"' in f("[x](a%20b.md#s)")
    assert f'src="file://{tmp_path}/a&amp;b.png"' in f("![x](a&b.png)")
    assert 'src=""' in f("![x](//equipo/a.png)")


def test_imagenes_remotas_bloqueadas(banco):
    banco.v._set_remotas(False)
    banco.abrir("![a](http://127.0.0.1:9/x.png)")
    banco.pausa(0.5)
    assert banco.js("document.querySelector('.contenido img').naturalWidth") == 0
    assert A.ajustes().value("imagenes_remotas", True, type=bool) is False


def test_escape_cierra_la_lupa(banco):
    banco.abrir("hola")
    banco.js("document.querySelector('#_ui_lupa').classList.add('visible')")
    QTest.keyClick(banco.v.visor.focusProxy() or banco.v.visor, Qt.Key.Key_Escape)
    banco.pausa(0.2)
    assert banco.js("document.querySelector('#_ui_lupa').classList.contains('visible')") is False


def test_busqueda_no_cuenta_la_interfaz(banco):
    banco.abrir("# D\n\n## Copiar\n\n## Otro\n\n```python\nx\n```\n")
    banco.v.a_buscar.setChecked(True)
    banco.v.e_buscar.setText("copiar")
    banco.hasta(lambda: banco.v.l_coincidencias.text())
    assert banco.v.l_coincidencias.text() == "1 de 1"


def test_textos_en_espanol(banco):
    assert banco.v.pagina.action(A.QWebEnginePage.WebAction.Copy).text() == "Copiar"


def test_archivo_borrado_y_recreado(banco):
    ruta = banco.abrir("# Uno")
    ruta.unlink()
    banco.pausa(0.7)
    ruta.write_text("# Dos")
    banco.hasta(lambda: banco.v.l_titulo.text() == "Dos", 5)
    ruta.write_text("# Tres")
    banco.hasta(lambda: banco.v.l_titulo.text() == "Tres", 5)
    assert banco.avisos == []


def test_archivo_binario(banco):
    banco.abrir(b"\x89PNG\0\0\0")
    assert len(banco.avisos) == 1 and banco.v.ruta is None


def test_cambiar_de_documento_mientras_exporta(banco):
    banco.abrir("# UNO\n\n```mermaid\ngraph LR\nA-->B\n```")
    (banco.carpeta / "dos.md").write_text("# DOS")
    banco.v.exportar_docx(banco.carpeta / "x.docx")
    banco.v.abrir(banco.carpeta / "dos.md")
    banco.hasta(lambda: banco.v.ruta.name == "dos.md", 30)
    doc = Document(banco.carpeta / "x.docx")
    assert doc.paragraphs[0].text == "UNO" and len(doc.inline_shapes) == 1


def test_cerrar_mientras_exporta(banco):
    banco.abrir("# UNO")
    banco.v.exportar_docx(banco.carpeta / "x.docx")
    banco.v.close()
    assert not banco.v.cerrada
    banco.hasta(lambda: banco.v.cerrada, 30)
    assert Document(banco.carpeta / "x.docx").paragraphs[0].text == "UNO"
    assert QApplication.overrideCursor() is None


def test_diagramas(banco):
    assert banco.js("typeof mermaid") == "undefined"
    banco.abrir("# M\n\n```mermaid\ngraph LR\n A--\n```\n\n```mermaid\ngraph LR\n A-->B\n```\n\n```mermaid\npie\n \"a\": 1\n```\n")
    banco.hasta(lambda: banco.js("document.querySelectorAll('.mermaid[data-clave]').length") == 3)
    assert banco.js("document.querySelectorAll('.mermaid svg').length") == 2
    assert "error de sintaxis" in banco.js("document.querySelector('.mermaid').innerText")
    assert banco.js("document.body.children.length") == 6
    doc = Document(banco.exportar(".docx"))
    assert len(doc.inline_shapes) == 2 and "A--" in doc.tables[0].cell(0, 0).text


@pytest.mark.skipif(sys.platform != "linux", reason="usa pdftotext")
def test_pdf_completo(banco):
    # La última es corta para que no se parta en dos líneas, sea cual sea la fuente.
    columnas = [f"columna_larga{i}" for i in range(15)] + ["FIN"]
    fila = "|" + "|".join(columnas) + "|\n"
    banco.abrir("# D\n\n## Progreso\n\n## Índice\n\n" + fila + "|" + "-|" * 16 + "\n" + fila)
    pdf = banco.exportar(".pdf")
    try:
        texto = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout
    except FileNotFoundError:
        pytest.skip("pdftotext no está instalado")
    assert "Progreso" in texto and "Índice" in texto
    assert texto.count("FIN") == 2


def test_ajustes_se_recuerdan(banco):
    banco.abrir("hola")
    banco.v._set_tema("oscuro")
    banco.v._set_fuente("serif")
    banco.v._zoom(0.1)
    otra = A.Ventana()
    try:
        assert (otra.modo_tema, otra.fuente, round(otra.zoom, 1)) == ("oscuro", "serif", 1.1)
        assert otra._recientes() == [str(banco.v.ruta)]
        otra._llenar_recientes()
        assert otra.m_recientes.actions()[0].text().endswith("doc.md")
    finally:
        otra.close()


def test_terminal_sin_permiso(tmp_path):
    malo = tmp_path / "malo.md"
    malo.write_bytes(b"\0\0")
    r = subprocess.run([sys.executable, "-m", "lectormd", malo, "--pdf", tmp_path / "x.pdf"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 1 and "no es de texto" in r.stderr


def test_terminal_no_pisa_el_original(tmp_path):
    md = tmp_path / "a.md"
    md.write_text("x")
    r = subprocess.run([sys.executable, "-m", "lectormd", md, "--pdf", md], capture_output=True, timeout=30)
    assert r.returncode == 2 and md.read_text() == "x"


def tecla(w, t, mod=Qt.KeyboardModifier.NoModifier, texto=""):
    QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyPress, t, mod, texto))


def test_el_documento_queda_visible_tras_arrancar(banco):
    banco.abrir("# Hola\n\ntexto")
    assert banco.js("document.body.classList.contains('arrancando')") is False


def test_notas_al_pie_en_la_ventana(banco):
    banco.abrir("# D\n\nuno[^1]\n\n" + "texto\n\n" * 80 + "[^1]: la nota")
    banco.js("document.querySelector('.nota-ref a').click()")
    banco.hasta(lambda: banco.js("window.scrollY") > 200)
    assert banco.js("getComputedStyle(document.querySelector('.nota-volver'), '::before').content") == '"↩"'
    banco.js("document.querySelector('.nota-volver').click()")
    banco.hasta(lambda: banco.js("window.scrollY") < 200)
    assert not banco.abiertos


def test_solo_se_cargan_los_scripts_del_programa(banco):
    ajeno = banco.carpeta / "ajeno.js"
    ajeno.write_text("window.__ajeno = true")
    banco.abrir("hola")
    banco.js("window.__fin = 0; for (const u of " + repr([ajeno.as_uri(), "app.js"]) + ") { const s = "
             "document.createElement('script'); s.src = u; s.onload = s.onerror = () => window.__fin++; "
             "document.head.append(s); } 1")
    banco.hasta(lambda: banco.js("window.__fin") == 2)
    assert banco.js("window.__ajeno === undefined") is True


def test_avisa_de_formulas_sin_convertir(banco, monkeypatch):
    monkeypatch.setattr(A.exportar, "_omml", lambda *a, **k: None)
    banco.abrir("$x$ y\n\n$$y$$")
    banco.exportar(".docx")
    assert "2 fórmulas quedaron como texto" in banco.js("document.querySelector('#_ui_flotante').textContent")


def test_el_codigo_no_queda_pegado_al_borde(banco):
    banco.abrir("```python\nx = 1\n```\n\n```\ny\n```")
    assert banco.js("[...document.querySelectorAll('.bloque-codigo pre')]"
                    ".every(e => parseFloat(getComputedStyle(e).paddingLeft) > 10)") is True
