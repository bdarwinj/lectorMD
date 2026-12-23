"""Lectura y escritura de documentos respetando su codificación original."""

from __future__ import annotations

import codecs
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Formato:
    """Cómo estaba escrito un archivo, para poder guardarlo igual."""

    codificacion: str = "utf-8"
    salto: str = "\n"


def decodificar(datos: bytes) -> tuple[str, Formato]:
    """Convierte los bytes de un archivo en texto con saltos de línea \\n."""
    if datos.startswith(codecs.BOM_UTF8):
        codificacion = "utf-8-sig"
    elif datos.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        codificacion = "utf-16"
    else:
        codificacion = "utf-8"
    try:
        texto = datos.decode(codificacion)
    except UnicodeDecodeError:
        # Los .md antiguos de Windows en español suelen estar en cp1252.
        try:
            codificacion = "cp1252"
            texto = datos.decode(codificacion)
        except UnicodeDecodeError:
            codificacion = "latin-1"
            texto = datos.decode(codificacion)
    # Con saltos mezclados manda la mayoría.
    salto = "\r\n" if texto.count("\r\n") * 2 > texto.count("\n") else "\n"
    return texto.replace("\r\n", "\n").replace("\r", "\n"), Formato(codificacion, salto)


def leer(ruta: Path) -> tuple[str, Formato]:
    """Lee un documento; lanza OSError si no se puede o no es de texto."""
    datos = Path(ruta).read_bytes()
    if b"\0" in datos[:8192] and not datos.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise OSError("El archivo no es de texto")
    return decodificar(datos)


def codificar(texto: str, formato: Formato) -> tuple[bytes, Formato]:
    """Inverso de decodificar. Si el texto ya no cabe en la codificación
    original (p. ej. un emoji en cp1252), pasa a UTF-8."""
    con_saltos = texto.replace("\n", formato.salto) if formato.salto != "\n" else texto
    try:
        return con_saltos.encode(formato.codificacion), formato
    except UnicodeEncodeError:
        nuevo = Formato("utf-8", formato.salto)
        return con_saltos.encode("utf-8", errors="replace"), nuevo


def guardar(ruta: Path, texto: str, formato: Formato) -> Formato:
    """Guarda sin dejar nunca el archivo a medias; lanza OSError si falla."""
    from PySide6.QtCore import QIODevice, QSaveFile

    datos, formato = codificar(texto, formato)
    # resolve(): si es un enlace simbólico se escribe en el archivo real.
    archivo = QSaveFile(str(Path(ruta).resolve()))
    # En carpetas donde no se puede crear el temporal se escribe directamente.
    archivo.setDirectWriteFallback(True)
    if not archivo.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(archivo.errorString())
    if archivo.write(datos) != len(datos) or not archivo.commit():
        raise OSError(archivo.errorString())
    return formato
