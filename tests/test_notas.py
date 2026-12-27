"""Notas al pie: [^1] y [^1]: texto."""

import re
import zipfile

import pytest
from docx import Document
from docx.oxml.ns import qn
from lxml import etree

from lectormd import exportar as E
from lectormd import renderer as R


def cuerpo(md, **kw):
    return R.renderizar(md, **kw).cuerpo


def test_se_numeran_por_orden_de_aparicion():
    h = cuerpo("a[^z] b[^y] c[^z]\n\n[^y]: segunda\n[^z]: primera")
    assert re.findall(r'nota-ref"><a href="#_ui_nota_(\d)"', h) == ["1", "2", "1"]
    assert h.index("primera") < h.index("segunda")
    assert h.count('class="nota-volver"') == 3
    ids = re.findall(r'id="([^"]+)"', h)
    assert len(ids) == len(set(ids))
    assert {d[1:] for d in re.findall(r'href="(#[^"]+)"', h)} <= set(ids)


@pytest.mark.parametrize("md", ["x[^1]", "`[^1]`\n\n[^1]: a", "\\[^1]\n\n[^1]: a", "[^1]: sola", "x [^]\n\n[^]: a", "[^1]:"])
def test_sin_llamada_o_sin_definicion_no_hay_notas(md):
    assert "_ui_nota_" not in cuerpo(md)


def test_varios_bloques_y_final():
    h = cuerpo("a[^1]\n\n[^1]: uno\n\n    dos\n\n    - tres\n\nfuera")
    nota = h[h.index("<li id="):]
    assert all(t in nota for t in ("uno", "dos", "tres")) and "fuera" not in nota


@pytest.mark.parametrize("md", ["- a[^1]\n[^1]: n", "> a[^1]\n[^1]: n", "a[^1]\n[^1]: n", "a[^Uno]\n\n[^uno]: n"])
def test_definicion_pegada_a_otro_bloque(md):
    assert '<li id="_ui_nota_1">\n<p>n</p>' in cuerpo(md)


def test_notas_que_se_citan_entre_si():
    assert cuerpo("a[^1]\n\n[^1]: ve[^2]\n[^2]: ve[^1]").count("<li id=") == 2


def test_lineas_en_orden_para_el_editor():
    for md in ("a[^1]\n\n[^1]: n\n\nb", "a[^1]\n\nb\n\n[^1]: n"):
        lineas = [int(n) for n in re.findall(r'data-linea="(\d+)"', cuerpo(md, lineas=True))]
        assert lineas == sorted(lineas)
    assert '<section class="notas" data-linea="4">' in cuerpo(md, lineas=True)


def test_titulo_con_nota_no_la_pierde():
    assert '<li id="_ui_nota_1">' in cuerpo("# T[^1]\n\n[^1]: n") and "nota-ref" in cuerpo("# T[^1]\n\n[^1]: n")


def _word(md, carpeta):
    E.exportar_docx(md, carpeta / "x.docx", carpeta)
    with zipfile.ZipFile(carpeta / "x.docx") as z:
        notas = etree.fromstring(z.read("word/footnotes.xml")) if "word/footnotes.xml" in z.namelist() else None
    return Document(carpeta / "x.docx"), notas


def test_word_notas_nativas(tmp_path):
    md = ("a[^1] b[^2] c[^1]\n\n|x|\n|-|\n|y[^3]|\n\n[^1]: uno [e](https://a.es)\n[^2]: ```\n    cod\n    ```\n"
          "[^3]: ve[^4]\n[^4]: - anidada\n")
    doc, notas = _word(md, tmp_path)
    llamadas = [r.get(qn("w:id")) for r in doc.element.iter(qn("w:footnoteReference"))]
    propias = [n for n in notas if n.get(qn("w:type")) is None]
    assert llamadas == ["1", "2", "3"] == [n.get(qn("w:id")) for n in propias]
    for n in propias:
        assert n[0].tag == n[-1].tag == qn("w:p") and len(list(n[0].iter(qn("w:footnoteRef")))) == 1
    assert "anidada" in "".join(propias[2].itertext())
    campo = next(doc.element.iter(qn("w:fldSimple")))
    marcas = {m.get(qn("w:name")) for m in doc.element.iter(qn("w:bookmarkStart"))}
    assert campo.get(qn("w:instr")).split()[1] in marcas


def test_word_sin_notas_no_lleva_la_parte(tmp_path):
    assert _word("hola", tmp_path)[1] is None


def test_word_marcadores_sin_repetir(tmp_path):
    doc, _ = _word("# T\n\n## A[^1]\n\n## B[^2]\n\n[^1]: x\n[^2]: y", tmp_path)
    ids = [m.get(qn("w:id")) for m in doc.element.iter(qn("w:bookmarkStart"))]
    assert len(ids) == len(set(ids)) >= 4
