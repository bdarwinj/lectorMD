"""Colores de la aplicación, leídos de style.css.

La hoja de estilo es la única fuente: la barra de herramientas (Qt) y el
documento de Word toman de aquí los mismos colores que se ven en el visor.
"""

from __future__ import annotations

import re

from . import rutas

_CSS = (rutas.assets() / "style.css").read_text(encoding="utf-8")

# Nombre corto que usa la interfaz → variable de style.css.
_VARIABLES = {
    "fondo": "fondo", "alt": "fondo-alt", "sutil": "fondo-sutil", "texto": "texto",
    "suave": "texto-suave", "tenue": "texto-tenue", "borde": "borde",
    "acento": "acento", "acento_suave": "acento-suave",
}


def _paleta(tema: str) -> dict[str, str]:
    bloque = re.search(rf'body\[data-tema="{tema}"\] \{{(.*?)\}}', _CSS, re.DOTALL).group(1)
    valores = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6});", bloque))
    return {corto: valores[largo] for corto, largo in _VARIABLES.items()}


PALETAS = {tema: _paleta(tema) for tema in ("claro", "oscuro")}

# Clase del aviso (info, tip…) → color de su borde y su título.
AVISOS = dict(re.findall(r"blockquote\.aviso-(\w+)\s*\{ border-left-color: (#[0-9a-fA-F]{6});", _CSS))
