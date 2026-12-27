"""Conversión de Markdown a HTML para lectorMD.

Usa markdown-it-py (CommonMark + tablas + tachado) y le añade lo que no trae de
fábrica: fórmulas con $...$, bloques ```mermaid, listas de tareas y notas al pie.
El resaltado de código lo pone Pygments.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import unquote

import yaml
from markdown_it import MarkdownIt
from pygments import highlight as pyg_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from . import notas

# Temas de Pygments para cada modo. Se emiten los dos y el CSS elige.
ESTILO_CLARO = "friendly"
ESTILO_OSCURO = "github-dark"

# Avisos tipo GitHub: > [!NOTE], > [!WARNING], etc.
AVISOS = {
    "note": ("Nota", "info"),
    "tip": ("Consejo", "tip"),
    "important": ("Importante", "important"),
    "warning": ("Atención", "warning"),
    "caution": ("Cuidado", "caution"),
}


@dataclass
class Documento:
    """Resultado de renderizar un archivo .md."""

    cuerpo: str = ""
    indice: list[dict] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    titulo: str = ""
    palabras: int = 0
    minutos: int = 0
    id_titulo: str = ""
    ids: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------

def _slug(texto: str) -> str:
    """Convierte un encabezado en un id con las mismas reglas que GitHub.

    Conserva tildes y guiones dobles, para que los enlaces internos escritos
    para GitHub (#introducción, #c--d) funcionen aquí también.
    """
    txt = unicodedata.normalize("NFC", texto).strip().lower()
    return re.sub(r"[^\w\s-]", "", txt).replace(" ", "-").strip() or "seccion"


def _slug_simple(texto: str) -> str:
    """Forma tolerante de un id: sin tildes ni guiones repetidos."""
    txt = unicodedata.normalize("NFKD", texto.lower())
    txt = "".join(c for c in txt if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "-", txt).strip("-")


def resolver_ancla(ids: list[str], fragmento: str) -> str | None:
    """Busca el encabezado al que apunta un #fragmento, exacto o parecido."""
    ancla = unicodedata.normalize("NFC", unquote(fragmento))
    if ancla in ids:
        return ancla
    parecida = _slug_simple(ancla)
    return next((i for i in ids if _slug_simple(i) == parecida), None) if parecida else None


def lenguaje_de(info: str | None) -> str:
    """Primera palabra tras las comillas de un bloque de código, o ""."""
    partes = (info or "").split()
    return partes[0] if partes else ""


def _separar_front_matter(texto: str) -> tuple[dict, str]:
    """Extrae el bloque YAML inicial delimitado por --- si existe.

    Si lo que hay entre las dos rayas no son datos «clave: valor», es
    contenido del documento (líneas horizontales) y no se toca.
    """
    m = re.match(r"---[ \t]*\n(.*?)^(?:---|\.\.\.)[ \t]*$\n*", texto, re.DOTALL | re.MULTILINE)
    if not m:
        return {}, texto
    try:
        # BaseLoader deja todo como texto: una fecha imposible no falla y la
        # que sí es válida se muestra tal como la escribió el autor.
        datos = yaml.load(m.group(1), Loader=yaml.BaseLoader)  # noqa: S506 — solo crea texto, listas y dict
    except (yaml.YAMLError, ValueError, RecursionError):
        return {}, texto
    if not isinstance(datos, dict):
        return {}, texto
    return datos, texto[m.end():]


def _dato(meta: dict, *claves: str) -> str:
    """Primer dato no vacío de la cabecera, como texto."""
    for clave in claves:
        valor = meta.get(clave)
        if isinstance(valor, list):
            valor = ", ".join(v for v in valor if isinstance(v, str))
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
    return ""


def texto_plano(inline) -> str:
    """Texto de un token en línea sin las marcas de Markdown."""
    partes = []
    for h in inline.children or []:
        if h.type in ("text", "code_inline", "math_inline", "image"):
            partes.append(h.content)
        elif h.type in ("softbreak", "hardbreak"):
            partes.append(" ")
    return "".join(partes).strip()


# --------------------------------------------------------------------------
# Reglas propias de markdown-it
# --------------------------------------------------------------------------

def _math_inline(state, silent: bool) -> bool:
    """Reconoce $...$ y $$...$$ dentro de una línea."""
    src, pos = state.src, state.pos
    if src[pos] != "$":
        return False

    doble = src.startswith("$$", pos)
    marca = "$$" if doble else "$"
    inicio = pos + len(marca)
    if inicio >= len(src):
        return False
    # En $...$ el contenido no puede empezar por espacio: evita capturar "$ 5".
    if not doble and src[inicio] in " \t\n":
        return False

    i = inicio
    while True:
        cierre = src.find(marca, i)
        if cierre == -1:
            return False
        # Un $ escapado con \ no cuenta como cierre.
        barras = 0
        j = cierre - 1
        while j >= 0 and src[j] == "\\":
            barras += 1
            j -= 1
        if barras % 2 == 1:
            i = cierre + len(marca)
            continue
        break

    contenido = src[inicio:cierre]
    if not contenido.strip():
        return False
    if not doble and src[cierre - 1] in " \t\n":
        return False
    # "$20 y $30" no son fórmulas: si tras el cierre viene un dígito, se descarta.
    if not doble and cierre + 1 < len(src) and src[cierre + 1].isdigit():
        return False

    if not silent:
        token = state.push("math_inline", "", 0)
        token.content = contenido
        token.markup = marca
        token.meta = {"display": doble}

    state.pos = cierre + len(marca)
    return True


def _math_block(state, linea_ini: int, linea_fin: int, silent: bool) -> bool:
    """Reconoce bloques $$ ... $$ que ocupan líneas completas."""
    ini = state.bMarks[linea_ini] + state.tShift[linea_ini]
    tope = state.eMarks[linea_ini]
    if ini + 2 > tope or state.src[ini : ini + 2] != "$$":
        return False

    primera = state.src[ini + 2 : tope].strip()
    lineas: list[str] = []
    actual = linea_ini

    if primera.endswith("$$"):
        primera = primera[:-2]
        cerrado = True
    else:
        cerrado = False
    # «$$a$$ y más texto» es una fórmula dentro de un párrafo, no un bloque.
    if "$$" in primera:
        return False
    if primera:
        lineas.append(primera)

    while not cerrado:
        actual += 1
        if actual >= linea_fin:
            return False
        texto = state.src[state.bMarks[actual] : state.eMarks[actual]]
        # Una línea con menos sangría queda fuera de la lista que contiene
        # la fórmula: el bloque no estaba cerrado.
        if texto.strip() and state.sCount[actual] < state.blkIndent:
            return False
        if "$$" in texto:
            recorte = texto.strip()
            if recorte.find("$$") != len(recorte) - 2:
                return False
            if recorte[:-2]:
                lineas.append(recorte[:-2])
            cerrado = True
        else:
            lineas.append(texto)

    if silent:
        return True

    state.line = actual + 1
    token = state.push("math_block", "", 0)
    token.block = True
    token.content = "\n".join(lineas).strip()
    token.markup = "$$"
    token.map = [linea_ini, state.line]
    return True


_URL_SUELTA = re.compile(r"https?://[^\s<>\"'`]+")


def _enlazar_urls(state) -> None:
    """Convierte en enlace las direcciones web escritas tal cual."""
    for tok in state.tokens:
        if tok.type != "inline" or "://" not in tok.content:
            continue
        nuevos, en_enlace = [], 0
        for h in tok.children or []:
            if h.type == "link_open":
                en_enlace += 1
            elif h.type == "link_close":
                en_enlace -= 1
            elif h.type == "html_inline" and re.match(r"</?a[\s>]", h.content, re.IGNORECASE):
                en_enlace += -1 if h.content.startswith("</") else 1
            if h.type != "text" or en_enlace > 0:
                nuevos.append(h)
                continue
            pos = 0
            for m in _URL_SUELTA.finditer(h.content):
                url = m.group(0).rstrip(".,;:!?*_~")
                # Un paréntesis final solo es de la URL si se abrió dentro.
                while url.endswith(")") and url.count(")") > url.count("("):
                    url = url[:-1].rstrip(".,;:!?*_~")
                href = state.md.normalizeLink(url)
                if len(url) <= 8 or not state.md.validateLink(href):
                    continue
                for tipo, etiqueta, anida, texto in (("text", "", 0, h.content[pos:m.start()]),
                                                     ("link_open", "a", 1, ""), ("text", "", 0, url),
                                                     ("link_close", "a", -1, "")):
                    t = type(h)(tipo, etiqueta, anida)
                    t.content = texto
                    if tipo == "link_open":
                        t.attrSet("href", href)
                    nuevos.append(t)
                pos = m.start() + len(url)
            if pos:
                h.content = h.content[pos:]
            nuevos.append(h)
        tok.children = nuevos


def _marcar_tareas(state) -> None:
    """Convierte '- [ ] texto' en casillas reales dentro de la lista."""
    tokens = state.tokens
    for i, tok in enumerate(tokens):
        if tok.type != "inline":
            continue
        if i < 2 or tokens[i - 1].type != "paragraph_open":
            continue
        if i < 3 or tokens[i - 2].type != "list_item_open":
            continue
        m = re.match(r"^\[([ xX])\]\s+", tok.content)
        if not m:
            continue

        marcada = m.group(1).lower() == "x"
        tok.content = tok.content[m.end() :]
        if tok.children:
            hijo = tok.children[0]
            if hijo.type == "text":
                hijo.content = re.sub(r"^\[([ xX])\]\s+", "", hijo.content)

        casilla = f'<input type="checkbox" disabled{" checked" if marcada else ""}> '
        marca = type(tok)("html_inline", "", 0)
        marca.content = casilla
        # El texto va envuelto para poder tacharlo sin tachar las subtareas.
        abre = type(tok)("html_inline", "", 0)
        abre.content = '<span class="texto-tarea">'
        cierra = type(tok)("html_inline", "", 0)
        cierra.content = "</span>"
        tok.children = [marca, abre, *(tok.children or []), cierra]

        tokens[i - 2].attrJoin("class", "tarea hecha" if marcada else "tarea")
        # La lista contenedora también se marca, para quitarle las viñetas.
        for j in range(i - 3, -1, -1):
            if tokens[j].type in ("bullet_list_open", "ordered_list_open"):
                tokens[j].attrJoin("class", "lista-tareas")
                break


_FORMATEADOR = HtmlFormatter(nowrap=False, cssclass="hl")


@lru_cache(maxsize=4096)
def _colorear(codigo: str, lenguaje: str) -> str:
    """HTML del código. Se guarda: al editar, casi ningún bloque cambia."""
    try:
        # Sin etiqueta no se adivina el lenguaje: es lento y suele fallar.
        lexer = get_lexer_by_name(lenguaje, stripnl=False) if lenguaje else None
    except ClassNotFound:
        lexer = None
    if lexer is None:
        return f"<pre><code>{html.escape(codigo)}</code></pre>"
    return pyg_highlight(codigo, lexer, _FORMATEADOR)


def _resaltar(codigo: str, lenguaje: str, _attrs) -> str:
    """Resalta un bloque con Pygments y le añade cabecera con copiar."""
    return _envolver_codigo(_colorear(codigo, lenguaje), lenguaje or "texto", codigo)


def _envolver_codigo(cuerpo: str, etiqueta: str, crudo: str) -> str:
    return (
        '<figure class="bloque-codigo">'
        f'<figcaption><span class="lenguaje" data-texto="{html.escape(etiqueta)}"></span>'
        f'<button class="copiar" type="button" data-texto="Copiar" aria-label="Copiar" data-codigo="{html.escape(crudo)}"></button>'
        "</figcaption>"
        f"{cuerpo}</figure>\n"
    )


# --------------------------------------------------------------------------
# Constructor del parser
# --------------------------------------------------------------------------

def _crear_parser() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": True, "highlight": _resaltar, "maxNesting": 200})
    md.enable(["table", "strikethrough"])

    md.inline.ruler.before("escape", "math_inline", _math_inline)
    md.block.ruler.before(
        "fence",
        "math_block",
        _math_block,
        {"alt": ["paragraph", "reference", "blockquote", "list"]},
    )
    notas.instalar(md)
    md.core.ruler.push("urls", _enlazar_urls)
    md.core.ruler.push("tareas", _marcar_tareas)

    def _r_math_inline(self, tokens, idx, options, env):
        tok = tokens[idx]
        clase = "formula bloque" if tok.meta.get("display") else "formula"
        return (
            f'<span class="{clase}" data-display="{1 if tok.meta.get("display") else 0}">'
            f"{html.escape(tok.content)}</span>"
        )

    def _r_math_block(self, tokens, idx, options, env):
        return (
            '<div class="formula-bloque"><span class="formula" data-display="1">'
            f"{html.escape(tokens[idx].content)}</span></div>\n"
        )

    def _r_fence(self, tokens, idx, options, env):
        tok = tokens[idx]
        lenguaje = lenguaje_de(tok.info)
        if lenguaje.lower() == "mermaid":
            return (
                '<figure class="diagrama">'
                f'<div class="mermaid">{html.escape(tok.content)}</div>'
                "</figure>\n"
            )
        return _resaltar(tok.content, lenguaje, tok.attrs)

    md.add_render_rule("math_inline", _r_math_inline)
    md.add_render_rule("math_block", _r_math_block)
    md.add_render_rule("fence", _r_fence)
    # Las tablas anchas se desplazan dentro de su caja en vez de cortarse.
    md.add_render_rule("table_open", lambda self, tokens, idx, options, env:
                       '<div class="caja-tabla">' + self.renderToken(tokens, idx, options, env))
    md.add_render_rule("table_close", lambda self, tokens, idx, options, env: "</table></div>\n")
    return md


_MD = _crear_parser()


# --------------------------------------------------------------------------
# Post-proceso del árbol de tokens
# --------------------------------------------------------------------------

def _anclar_encabezados(tokens) -> tuple[list[dict], list[str]]:
    """Pone id a cada encabezado; devuelve el índice y todos los id."""
    indice: list[dict] = []
    usados: dict[str, int] = {}

    for i, tok in enumerate(tokens):
        if tok.type != "heading_open":
            continue
        nivel = int(tok.tag[1])
        texto = texto_plano(tokens[i + 1])
        if not texto:
            continue

        base = ident = _slug(texto)
        while ident in usados:
            usados[base] += 1
            ident = f"{base}-{usados[base]}"
        usados[ident] = 0

        tok.attrSet("id", ident)
        tok.attrJoin("class", "encabezado")
        if nivel <= 3:
            indice.append({"nivel": nivel, "texto": texto, "id": ident})

    return indice, list(usados)


def _arreglar_enlaces_internos(tokens, ids: list[str]) -> None:
    """Dirige cada enlace #sección al id real de su encabezado."""
    for tok in tokens:
        for hijo in tok.children or []:
            if hijo.type != "link_open":
                continue
            href = str(hijo.attrGet("href") or "")
            if href.startswith("#"):
                destino = resolver_ancla(ids, href[1:])
                if destino:
                    hijo.attrSet("href", f"#{destino}")


def _convertir_avisos(htm: str) -> str:
    """Transforma las citas > [!NOTE] en tarjetas de aviso."""

    def reemplazo(m: re.Match) -> str:
        tipo = m.group(2).lower()
        etiqueta, clase = AVISOS[tipo]
        return f'<blockquote{m.group(1)} class="aviso aviso-{clase}"><p class="aviso-titulo">{etiqueta}</p>\n<p>'

    patron = re.compile(
        r"<blockquote([^>]*)>\s*<p>\s*\[!(" + "|".join(AVISOS) + r")\]\s*(?:<br\s*/?>)?\s*",
        re.IGNORECASE,
    )
    return patron.sub(reemplazo, htm)


def _sacar_titulo(titulo: str, tokens, indice: list[dict]) -> tuple[str, list[dict], str]:
    """Quita del cuerpo el h1 que ya se muestra en la cabecera.

    Sin esto el título aparece dos veces: una en la cabecera del visor y otra
    como primer encabezado del documento. Devuelve también su id, para que los
    enlaces al título sigan funcionando.
    """
    pos = next((i for i, tok in enumerate(tokens) if tok.type == "heading_open"), None)
    if pos is None or tokens[pos].tag != "h1" or tokens[pos].level:
        return titulo, indice, ""

    # Con una nota al pie se deja donde está: la cabecera es solo texto.
    if any(h.type == "nota_ref" for h in tokens[pos + 1].children or []):
        return titulo, indice, ""

    texto = texto_plano(tokens[pos + 1])
    if titulo and texto != titulo:
        return titulo, indice, ""

    hid = str(tokens[pos].attrGet("id") or "")
    del tokens[pos : pos + 3]
    return (titulo or texto), [e for e in indice if e["id"] != hid], hid


# --------------------------------------------------------------------------
# API pública
# --------------------------------------------------------------------------

@dataclass
class Analisis:
    """Árbol de tokens listo para renderizar a HTML o exportar a Word."""

    meta: dict
    tokens: list
    indice: list[dict]
    titulo: str
    env: dict
    fuente: str
    id_titulo: str = ""
    ids: list[str] = field(default_factory=list)


def analizar(texto: str) -> Analisis:
    """Parsea el Markdown sin generar HTML todavía."""
    meta, cuerpo_md = _separar_front_matter(texto)

    env: dict = {}
    tokens = _MD.parse(cuerpo_md, env)
    indice, ids = _anclar_encabezados(tokens)
    _arreglar_enlaces_internos(tokens, ids)

    # Título: front-matter primero, si no el h1 inicial (que se saca del cuerpo).
    titulo, indice, id_titulo = _sacar_titulo(_dato(meta, "title", "titulo"), tokens, indice)

    # Solo los datos que se muestran, ya como texto.
    meta = {k: v for k in ("autor", "author", "fecha", "date") if (v := _dato(meta, k))}
    return Analisis(meta, tokens, indice, titulo, env, cuerpo_md, id_titulo, ids)


def renderizar(texto: str, lineas: bool = False) -> Documento:
    """Convierte texto Markdown en un Documento listo para mostrar.

    Con lineas=True cada bloque lleva la línea del original de la que sale,
    para que el editor y la vista previa se desplacen a la vez.
    """
    a = analizar(texto)
    if lineas:
        cabecera = texto[: len(texto) - len(a.fuente)].count("\n")
        for tok in a.tokens:
            if tok.level == 0 and tok.map and tok.nesting >= 0:
                tok.attrSet("data-linea", str(tok.map[0] + cabecera))
    htm = _MD.renderer.render(a.tokens, _MD.options, a.env)
    htm = _convertir_avisos(htm)

    palabras = len(re.findall(r"\b[\w'’-]+\b", a.fuente))
    return Documento(
        cuerpo=htm,
        indice=a.indice,
        meta=a.meta,
        titulo=a.titulo,
        palabras=palabras,
        minutos=max(1, round(palabras / 220)),
        id_titulo=a.id_titulo,
        ids=a.ids,
    )


def css_resaltado() -> str:
    """CSS de Pygments para los dos temas, cada uno bajo su selector."""
    claro = HtmlFormatter(style=ESTILO_CLARO, cssclass="hl").get_style_defs(
        'body[data-tema="claro"] .hl'
    )
    oscuro = HtmlFormatter(style=ESTILO_OSCURO, cssclass="hl").get_style_defs(
        'body[data-tema="oscuro"] .hl'
    )
    return f"/* tema claro */\n{claro}\n/* tema oscuro */\n{oscuro}\n"
