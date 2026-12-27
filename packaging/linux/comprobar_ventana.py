"""Abre un ejecutable de lectorMD y comprueba que el documento SE VE.

Que la ventana siga abierta no basta: la 2.1.0 se abría en blanco. Aquí se abre
un documento con un bloque de un color inconfundible y se busca ese color en
una captura de la ventana.

Uso:  python packaging/linux/comprobar_ventana.py dist/lectormd/lectormd [segundos] [--con-sandbox]
Con --con-sandbox falla si el motor web se abrió sin su aislamiento.
Necesita X11 (o xvfb-run) y los programas xwininfo (x11-utils) y xwd (x11-apps).
"""

import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

COLOR = (0xE0, 0x1B, 0x9A)
DOCUMENTO = '# {}\n\n<div style="background:#e01b9a;height:900px">&nbsp;</div>\n'


def proporcion(captura: bytes) -> float:
    """Parte de la captura XWD pintada con COLOR."""
    cab = struct.unpack(">25I", captura[:100])
    tam, ancho, alto, orden, bits, paso, colores = (cab[i] for i in (0, 4, 5, 7, 11, 12, 19))
    if bits not in (24, 32):
        sys.exit(f"Captura de {bits} bits por píxel; se esperaban 24 o 32")
    octetos = bits // 8
    buscado = bytes(COLOR if orden else COLOR[::-1])
    desde = 1 if orden and octetos == 4 else 0
    base = tam + colores * 12
    vistos = total = 0
    for y in range(0, alto, 8):
        for x in range(0, ancho, 8):
            p = base + y * paso + x * octetos + desde
            total += 1
            vistos += captura[p:p + 3] == buscado
    return vistos / max(total, 1)


def aislado() -> bool:
    procesos = subprocess.run(["ps", "-ww", "-eo", "args"], capture_output=True, text=True).stdout.splitlines()
    motores = [p for p in procesos if "QtWebEngineProcess" in p.split(" --")[0]]
    return bool(motores) and not any("--no-sandbox" in p for p in motores)


def main() -> int:
    argumentos = [a for a in sys.argv[1:] if a != "--con-sandbox"]
    programa, limite = argumentos[0], float(argumentos[1]) if len(argumentos) > 1 else 30
    titulo = f"PRUEBA{os.getpid()}"
    with tempfile.TemporaryDirectory() as carpeta:
        doc = Path(carpeta) / "prueba.md"
        doc.write_text(DOCUMENTO.format(titulo), encoding="utf-8")
        inicio = time.monotonic()
        p = subprocess.Popen([programa, str(doc)], env={**os.environ, "XDG_CONFIG_HOME": carpeta},
                             start_new_session=True)
        try:
            while time.monotonic() - inicio < limite:
                if p.poll() is not None:
                    print(f"La ventana se cerró sola (código {p.returncode})")
                    return 1
                arbol = subprocess.run(["xwininfo", "-root", "-tree"], capture_output=True, text=True).stdout
                m = re.search(rf"(0x[0-9a-f]+) .*{titulo}", arbol)
                if m:
                    foto = subprocess.run(["xwd", "-silent", "-id", m[1]], capture_output=True).stdout
                    if len(foto) > 100 and proporcion(foto) > 0.1:
                        print(f"El documento se ve a los {time.monotonic() - inicio:.1f} s")
                        if "--con-sandbox" in sys.argv and not aislado():
                            print("El motor web se abrió sin aislamiento (sandbox)")
                            return 1
                        return 0
                time.sleep(0.2)
            print(f"El documento no se ve tras {limite:.0f} s: ventana en blanco")
            return 1
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)  # el AppImage lanza un hijo
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)


if __name__ == "__main__":
    sys.exit(main())
