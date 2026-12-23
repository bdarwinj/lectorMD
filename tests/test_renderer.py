"""Conversión de Markdown a HTML."""

import pytest

from lectormd import renderer as R


def ids(md):
    return [e["id"] for e in R.renderizar(md).indice]


def test_texto_entre_rayas_no_se_pierde():
    assert "Importante" in R.renderizar("---\nImportante\n---\n\nResto").cuerpo


def test_cabecera_yaml():
    d = R.renderizar("---\ntitle: Hola\nautor: [Ana, Luis]\nfecha: 2026-13-45\n---\ntexto")
    assert (d.titulo, d.meta) == ("Hola", {"autor": "Ana, Luis", "fecha": "2026-13-45"})
    assert d.cuerpo == "<p>texto</p>\n"


@pytest.mark.parametrize("cab", ["a: [", "2026-01-01: x", "? [a]\n: b", "x: !!python/name:os.system"])
def test_cabeceras_raras_no_fallan(cab):
    assert "hola" in R.renderizar(f"---\n{cab}\n---\nhola").cuerpo


def test_formula_seguida_de_texto_no_se_traga_nada():
    d = R.renderizar("$$a$$ y luego\n\n## Sección\n\n$$\nb\n$$\n")
    assert ids("$$a$$ y luego\n\n## Sección\n\n$$\nb\n$$\n") == ["sección"]
    assert "y luego</p>" in d.cuerpo and d.cuerpo.count("formula-bloque") == 1


def test_formula_sin_cerrar_en_lista():
    cuerpo = R.renderizar("- $$\n  x\n\nFuera\n\n$$y$$\n").cuerpo
    assert "<p>Fuera</p>" in cuerpo


@pytest.mark.parametrize("md", ["$$x$$", "$$\nx\n$$", "$$ x\n$$", "> $$\n> x\n> $$", "- $$\n  x\n  $$", "texto\n$$\nx\n$$"])
def test_formulas_en_bloque(md):
    assert '<div class="formula-bloque"><span class="formula" data-display="1">x</span>' in R.renderizar(md).cuerpo


def test_dos_formulas_en_una_linea():
    assert R.renderizar("$$a$$ y $$b$$").cuerpo.count('data-display="1"') == 2


def test_listas_muy_anidadas():
    cuerpo = R.renderizar("".join("  " * i + f"- n{i}.\n" for i in range(40))).cuerpo
    assert all(f"n{i}." in cuerpo for i in range(40))


def test_ids_como_github_y_unicos():
    assert ids("## Introducción\n\n## C & D\n\n## a\n\n## a\n\n## a-1\n") == ["introducción", "c--d", "a", "a-1", "a-1-1"]


@pytest.mark.parametrize("enlace", ["#introducción", "#introduccion", "#Introducci%C3%B3n"])
def test_enlaces_internos(enlace):
    assert 'href="#introducción"' in R.renderizar(f"[ir]({enlace})\n\n## Introducción").cuerpo


def test_titulo_e_indice_sin_marcas():
    d = R.renderizar("# Guía de **X** y `y`\n\n## Uso [web](http://a.b)\n\n## Otro")
    assert d.titulo == "Guía de X y y" and d.indice[0]["texto"] == "Uso web"
    assert d.id_titulo == "guía-de-x-y-y"


def test_tareas():
    cuerpo = R.renderizar("- [x] uno **dos**\n  - [ ] tres\n").cuerpo
    assert '<span class="texto-tarea">uno <strong>dos</strong></span>' in cuerpo


def test_bloque_sin_lenguaje_no_se_adivina():
    assert 'class="hl"' not in R.renderizar("```\nimport os\n```").cuerpo
    assert 'class="hl"' in R.renderizar("```python\nimport os\n```").cuerpo
    assert R.renderizar("```   \nx\n```").cuerpo


def test_url_suelta():
    cuerpo = R.renderizar("Ver https://a.es/x_(y), y (https://b.es/z). `https://c.es` [https://d.es](https://d.es)").cuerpo
    assert '<a href="https://a.es/x_(y)">https://a.es/x_(y)</a>,' in cuerpo
    assert '(<a href="https://b.es/z">https://b.es/z</a>).' in cuerpo
    assert "<code>https://c.es</code>" in cuerpo and cuerpo.count("<a ") == 3


def test_avisos():
    assert 'aviso aviso-warning' in R.renderizar("> [!WARNING]\n> ojo").cuerpo
