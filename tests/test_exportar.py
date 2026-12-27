"""Exportación a Word."""

import base64
import time

import pytest
from docx import Document
from docx.oxml.ns import qn

from lectormd import exportar as E

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


@pytest.fixture
def word(tmp_path):
    (tmp_path / "a.png").write_bytes(PNG)

    def exportar(md, **kw):
        E.exportar_docx(md, tmp_path / "x.docx", tmp_path, **kw)
        return Document(tmp_path / "x.docx")

    return exportar


def textos(doc):
    return [p.text for p in doc.paragraphs if p.text]


@pytest.mark.parametrize("md", [
    "```  \nx\n```", "log \x1b[31mrojo\x1b[0m", "# a\x0cb", "```\na\x0cb\n```", '---\ntitle: "a\\x1bb"\n---\nx',
    "![a](http://exa%20mple.com:abc/x.png)", "$\\sum$", "$$\x01$$", "# " + "largo " * 80, "![a](data:image/png;base64,@@)",
    "- # x", "- ```\n  x\n  ```", "<div", "<p>\x1b</p>", "[a](//h/x) [b](javascript:x) [c]()",
])
def test_no_falla(word, md):
    word(md)


@pytest.mark.parametrize("f", [r"\vec{v}", r"\bar{x}", r"\underbrace{a}_{c}", r"\overbrace{a}^{c}", r"\hat{x}", r"\sqrt{x}",
                               r"\begin{aligned}a&=b\\c&=d\end{aligned}", r"\begin{gathered}a\\b\end{gathered}",
                               r"\begin{pmatrix}a&b\end{pmatrix}", r"\sum_{i=1}^n i"])
def test_formulas_nativas(f):
    assert E._omml(f, True) is not None


def test_imagenes_html(word):
    doc = word('<p align="center"><img src="a.png" width="100"></p>\n\nuno <img src="a.png"> dos')
    assert [s.width for s in doc.inline_shapes] == [100 * E.EMU_POR_PX, E.EMU_POR_PX]


def test_html_en_bloque(word):
    assert textos(word("<style>p{}</style>\n\n<p>a &amp; <b>b</b>&nbsp;c</p>")) == ["a & b\xa0c"]


def test_enlaces(word):
    doc = word("# T\n\n[a](#Sección) [t](#t) [b](otro.md) [c](#nada)\n\n## Sección\n")
    marcas = {m.get(qn("w:name")) for m in doc.element.iter(qn("w:bookmarkStart"))}
    enlaces = list(doc.element.iter(qn("w:hyperlink")))
    anclas = [h.get(qn("w:anchor")) for h in enlaces if h.get(qn("w:anchor"))]
    assert len(enlaces) == 3 and len(anclas) == 2 and set(anclas) <= marcas


def test_lista_desde_cinco(word):
    doc = word("5. a\n6. b")
    num = doc.part.numbering_part.element
    assert num.findall(qn("w:num"))[-1].find(".//" + qn("w:startOverride")).get(qn("w:val")) == "5"


def test_tabla_larga_es_rapida(word):
    inicio = time.perf_counter()
    doc = word("|a|b|c|d|e|\n|-|-|-|-|-|\n" + "|1|2|3|4|5|\n" * 600)
    assert time.perf_counter() - inicio < 15
    assert len(doc.tables[0].rows) == 601


def test_remotas_desactivadas(word, monkeypatch):
    monkeypatch.setattr(E.urllib.request, "urlopen", lambda *a, **k: pytest.fail("hubo descarga"))
    assert textos(word("![foto](https://a.es/x.png)", remotas=False)) == ["[imagen: foto]"]


def test_codigo_con_tipos_que_el_tema_no_conoce(word, monkeypatch):
    class Lexer:
        def get_tokens(self, codigo):
            yield E.renderer.get_lexer_by_name("python").get_tokens("x").__next__()[0].Raro.Nuevo, codigo

    monkeypatch.setattr(E, "get_lexer_by_name", lambda *a, **k: Lexer())
    assert "hola" in word("```x\nhola\n```").tables[0].cell(0, 0).text
