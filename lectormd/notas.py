"""Notas al pie con la sintaxis de GitHub: [^1] en el texto y [^1]: en su definición.

Son reglas de markdown-it. Cada llamada produce un token `nota_ref` y todas las
definiciones acaban juntas al final del árbol:

    notas_open  (nota_open … nota_close)*  notas_close

Se numeran por orden de aparición en el texto, no por su etiqueta. Una llamada
sin definición se queda como texto, y una definición sin llamada no se muestra.
"""

from __future__ import annotations

import re

from markdown_it import MarkdownIt

_ETIQUETA = re.compile(r"\[\^([^\s\[\]^]+)\]")


def _clave(etiqueta: str) -> str:
    return etiqueta.casefold()


def _definicion(state, linea: int, linea_fin: int, silent: bool) -> bool:
    """Bloque «[^etiqueta]: texto»; sigue mientras haya 4 espacios de sangría."""
    if state.is_code_block(linea):
        return False
    ini, tope = state.bMarks[linea] + state.tShift[linea], state.eMarks[linea]
    m = _ETIQUETA.match(state.src, ini, tope)
    if not m or m.end() >= tope or state.src[m.end()] != ":":
        return False
    if silent:
        return True

    clave = _clave(m.group(1))
    state.env.setdefault("notas", set()).add(clave)
    abre = state.push("nota_open", "", 1)
    abre.block = True
    abre.meta = {"clave": clave}

    pos = m.end() + 1
    while pos < tope and state.src[pos] in " \t":
        pos += 1
    # El resto de la línea se lee como si empezara en la columna del contenido.
    previo = (state.bMarks[linea], state.tShift[linea], state.sCount[linea], state.parentType, state.blkIndent)
    state.blkIndent += 4
    state.bMarks[linea], state.tShift[linea], state.sCount[linea] = pos, 0, state.blkIndent
    state.parentType = "footnote"
    state.md.block.tokenize(state, linea, linea_fin)
    state.bMarks[linea], state.tShift[linea], state.sCount[linea], state.parentType, state.blkIndent = previo

    abre.map = [linea, state.line]
    state.push("nota_close", "", -1).block = True
    return True


def _llamada(state, silent: bool) -> bool:
    m = _ETIQUETA.match(state.src, state.pos, state.posMax)
    if not m or _clave(m.group(1)) not in state.env.get("notas", ()):
        return False
    if not silent:
        token = state.push("nota_ref", "", 0)
        token.content = m.group(0)
        token.meta = {"clave": _clave(m.group(1))}
    state.pos = m.end()
    return True


def _llamadas(tokens):
    return (h for t in tokens for h in t.children or () if h.type == "nota_ref")


def _reunir(state) -> None:
    """Numera las notas y lleva al final las que se usan."""
    if "notas" not in state.env:
        return
    cuerpo: list = []
    notas: dict[str, tuple] = {}
    pila: list[tuple] = []
    for t in state.tokens:
        if t.type == "nota_open":
            pila.append((t, []))
        elif t.type == "nota_close":
            abre, dentro = pila.pop()
            # Si una etiqueta se define dos veces vale la primera, como en GitHub.
            notas.setdefault(abre.meta["clave"], (abre, dentro, t))
        else:
            (pila[-1][1] if pila else cuerpo).append(t)

    # Primero las del texto y luego las que solo se citan desde otras notas.
    orden: dict[str, int] = {}
    veces: dict[str, int] = {}

    def numerar(tokens) -> None:
        for ref in _llamadas(tokens):
            clave = ref.meta["clave"]
            numero = orden.setdefault(clave, len(orden) + 1)
            veces[clave] = veces.get(clave, 0) + 1
            ref.meta.update(numero=numero, vez=veces[clave])

    numerar(cuerpo)
    hechas = 0
    while hechas < len(orden):
        numerar(notas[list(orden)[hechas]][1])
        hechas += 1

    if orden:
        Token = type(state.tokens[0])
        abre_todas = Token("notas_open", "section", 1)
        abre_todas.block = True
        abre_todas.attrSet("class", "notas")
        # Para que el editor siga a la vista previa: solo si están al final del
        # original, porque las líneas de los bloques deben ir en orden.
        lineas = [notas[c][0].map[0] for c in orden]
        if min(lineas) >= max((t.map[1] for t in cuerpo if t.map), default=0):
            abre_todas.map = [min(lineas), max(notas[c][0].map[1] for c in orden)]
        cuerpo.append(abre_todas)
        for clave, numero in orden.items():
            abre, dentro, cierra = notas[clave]
            abre.meta["numero"] = cierra.meta["numero"] = numero
            cierra.meta["veces"] = veces[clave]
            for t in (abre, *dentro, cierra):
                t.level += 1
            cuerpo += [abre, *dentro, cierra]
        cierra_todas = Token("notas_close", "section", -1)
        cierra_todas.block = True
        cuerpo.append(cierra_todas)
    state.tokens = cuerpo


# ------------------------------------------------------------------ HTML
def _r_ref(self, tokens, idx, options, env):
    n, vez = tokens[idx].meta["numero"], tokens[idx].meta["vez"]
    return (f'<sup class="nota-ref"><a href="#_ui_nota_{n}" id="_ui_nota_{n}_ref_{vez}" '
            f'aria-label="Nota {n}">{n}</a></sup>')


def _r_open(self, tokens, idx, options, env):
    return f'<li id="_ui_nota_{tokens[idx].meta["numero"]}">\n'


def _r_close(self, tokens, idx, options, env):
    n, veces = tokens[idx].meta["numero"], tokens[idx].meta["veces"]
    flechas = "".join(
        f'<a class="nota-volver" href="#_ui_nota_{n}_ref_{v}" aria-label="Volver al texto" '
        f'data-texto="↩{v if veces > 1 else ""}"></a>' for v in range(1, veces + 1))
    return f'<span class="nota-vueltas">{flechas}</span></li>\n'


def instalar(md: MarkdownIt) -> None:
    md.block.ruler.before("reference", "nota", _definicion,
                          {"alt": ["paragraph", "reference", "blockquote", "list"]})
    md.inline.ruler.before("link", "nota_ref", _llamada)
    md.core.ruler.after("inline", "notas", _reunir)
    md.add_render_rule("nota_ref", _r_ref)
    md.add_render_rule("notas_open", lambda self, tokens, idx, options, env:
                       self.renderToken(tokens, idx, options, env).rstrip() + "<ol>\n")
    md.add_render_rule("notas_close", lambda self, tokens, idx, options, env: "</ol></section>\n")
    md.add_render_rule("nota_open", _r_open)
    md.add_render_rule("nota_close", _r_close)
