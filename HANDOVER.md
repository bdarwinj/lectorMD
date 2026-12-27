# HANDOVER — lectorMD

Historial de trabajo y estado del proyecto. Se actualiza al terminar cada
tarea. Vocabulario de estado: `VERIFICADO`, `SIN VERIFICAR`, `DEFECTUOSO`,
`PENDIENTE`, `DESCARTADO` (ver `CLAUDE.md`).

## Estado actual

- Versión publicada: **2.2.0** (etiqueta `v2.2.0` sobre `06e0dbb`, release en GitHub
  del 2026-12-27 con .deb, AppImage, instalador y portable de Windows, y sumas
  SHA-256). Anteriores: 2.1.1 (`d8fbe31`), 2.1.0 (`8d5c829`, se abre en blanco en
  Linux recientes, D48), 2.0.2 (`049c927`), 2.0.1 (`efbce12`) y 2.0.0 (`ef7bd26`);
  las dos últimas no abren en Linux recientes (D12).
- CI: ejecución 52153661294 (`v2.2.0`) con éxito el 2026-12-27.

## Defectos y mejoras conocidos

D1–D15: análisis del 2026-09-29. D16–D47: análisis del 2026-12-23, reproducidos
en Linux sin ventana salvo D44–D47 (por lectura).

| # | Estado | Descripción |
|---|---|---|
| D1 | VERIFICADO | `dist/paquetes/` local se compiló el 2026-09-22 antes de `ef7bd26`: no incluye la corrección del modo terminal. Los paquetes buenos son los de la release de GitHub. → 2026-12-27: borradas las compilaciones locales antiguas; `dist/` no se versiona. |
| D2 | VERIFICADO | No hay tests automáticos; solo la prueba de humo de la CI. → 2026-12-23: 103 pruebas con pytest, también en la CI. |
| D3 | VERIFICADO | No hay `pyproject.toml`: el paquete no se instala con pip ni tiene *entry point*. → 2026-12-27: `pyproject.toml`; instalado con pip en una carpeta aparte, `lectormd --version` responde. |
| D4 | VERIFICADO | CSP de `shell.html`: `script-src file:` admite cualquier script local, no solo los del programa (hoy no explotable porque el cuerpo entra por `innerHTML`). → 2026-12-27: el filtro de peticiones bloquea los scripts que no son del programa. Prueba automática. |
| D5 | VERIFICADO | `img-src http: https:` y la exportación a Word descargan imágenes remotas al abrir/exportar: filtra la IP de quien lee (píxel de rastreo). → Se puede desactivar en el menú; por defecto siguen activas. Prueba automática. |
| D6 | VERIFICADO | En Ubuntu 24.04+ se desactiva el sandbox de Chromium (`app.py`, `_preparar_entorno`). Decisión documentada; revisar si hay alternativa. → 2026-12-27: el .deb instala un perfil de AppArmor, y el sandbox solo se desactiva si una prueba real falla (AppImage, código fuente). Comprobado en Ubuntu 24.04 con la restricción activa (CI 52150401654). |
| D7 | VERIFICADO | Datos duplicados: paletas en `style.css` y `PALETAS` de `app.py`; `AVISOS` en `renderer.py` y `exportar.py` con colores distintos; `lectormd.svg` en `assets/` y `packaging/iconos/`. → 2026-12-27: los colores se leen de `style.css` (`estilo.py`), las etiquetas de los avisos de `renderer.AVISOS` y el icono es uno solo. |
| D8 | VERIFICADO | Código sin uso: `renderer.renderizar_archivo()` y los campos `tiene_mermaid` / `tiene_matematicas` de `Documento`. → Eliminado. |
| D9 | VERIFICADO | `mathml2omml==0.0.2` fijada y muy pequeña: si falla, las fórmulas caen a texto plano sin aviso. → 2026-12-27: se avisa de cuántas fórmulas quedan como texto, en la ventana y en la terminal. Prueba automática. |
| D10 | VERIFICADO | `PySide6<6.12`: habrá que probar y subir el tope cuando salga Qt 6.12. → 2026-12-27: con PySide6 6.12.1 pasan todas las pruebas y la ventana real se ve; tope en `<6.13`. Los ejecutables siguen con 6.11.2 (`versiones.txt`). |
| D11 | PENDIENTE | GitHub muestra a `claude` en Contributors. Origen: el primer push (2026-09-23 05:23Z) subió `4e59add` y `e0891d2` con `Co-Authored-By: Claude Opus 5.5`; a los 7 min un force-push los sustituyó por `4631f04` y `492112c`, que están limpios. Los commits viejos siguen en GitHub sin rama, los referencia la ejecución de Actions `35822208398` y la barra lateral de Contributors está en caché. El historial actual (local y remoto) está limpio. 2026-09-29: se sube un commit nuevo para forzar el recálculo; borrar la ejecución `35822208398` queda para el autor (Actions → ejecución → «Delete workflow run»). Si persiste: GitHub Support. |
| D12 | VERIFICADO | 2.0.1 (.deb y AppImage de la CI) aborta al abrir la ventana en Zorin 18 / Ubuntu 24.04: `Could not initialize GLX`. Causa: la CI (Ubuntu 22.04) empaqueta `libstdc++.so.6` (GLIBCXX 3.4.30) y `libgcc_s.so.1`, más viejas que las que necesita Mesa del sistema (3.4.33). Corregido en `packaging/lectormd.spec` (se excluyen en Linux) y publicado en 2.0.2; falta abrir la 2.0.2 instalada. El modo terminal no falla porque usa offscreen sin GPU: por eso la prueba de humo de la CI no lo detectó. → 2026-12-23: la 2.1.0 ya no aborta, pero se abre en blanco (D48). Resuelto en la 2.1.1. |
| D13 | VERIFICADO | La CI no prueba la ventana real: solo exporta en offscreen con `--disable-gpu`. Un fallo de GLX o del plugin xcb pasa sin detectarse. → La CI abre la ventana con xvfb; correcto en la ejecución 51344680133. |
| D14 | VERIFICADO | La glib empaquetada (22.04) choca con módulos GIO del sistema (`libgvfsdbus.so: undefined symbol: g_task_set_static_name`). Hoy solo es un aviso; vigilar. → Resuelto en la 2.1.1: se usa la GLib del sistema. |
| D15 | VERIFICADO | En este equipo no está instalado `libxcb-cursor0`: las compilaciones locales salen sin él y no abren ventana (`build.sh` solo avisa). También impide `python -m lectormd` en desarrollo. → 2026-12-27: `build.sh` se detiene con un error en vez de crear un paquete que no abre. Instalar `libxcb-cursor0` sigue siendo cosa del equipo. |
| D16 | VERIFICADO | Los encabezados «Progreso», «Índice», «Meta»… chocan con los `id` de la interfaz: se descolocan en pantalla y desaparecen del PDF. → Corregido; prueba automática. |
| D17 | VERIFICADO | Un `.md` con `<meta http-equiv="refresh">` abre el navegador sin que nadie haga clic. → Corregido; prueba automática. |
| D18 | SIN VERIFICAR | Un clic en un enlace a un `.desktop` o `.exe` local se lo pasa al sistema sin confirmar. → Corregido: se muestra la carpeta. Probado en Linux; falta Windows. |
| D19 | VERIFICADO | Se pierde el texto entre dos `---` al principio del documento aunque no sea una cabecera YAML. → Corregido; prueba automática. |
| D20 | VERIFICADO | `$$a$$ y más texto` se traga lo que sigue hasta el próximo `$$`. → Corregido; prueba automática. |
| D21 | VERIFICADO | Las listas de más de 9 niveles pierden los niveles más profundos. → Corregido; prueba automática. |
| D22 | VERIFICADO | La exportación a Word falla entera por caracteres de control, por ```` ``` ```` seguido de espacios o por una URL de imagen mal escrita. → Corregido; prueba automática. |
| D23 | VERIFICADO | Si se abre otro documento durante la exportación a Word, se exporta el nuevo. → Corregido; prueba automática. |
| D24 | VERIFICADO | Las tablas anchas se cortan en el PDF. → Corregido: se reducen al imprimir. PDF revisado. |
| D25 | VERIFICADO | Una fecha inválida en la cabecera YAML impide abrir el archivo, sin mensaje. → Corregido; prueba automática. |
| D26 | VERIFICADO | Los enlaces internos con tilde (`#introducción`) no funcionan; puede haber `id` repetidos. → Corregido; prueba automática. |
| D27 | VERIFICADO | Los enlaces a `otro.md#sección` se rompen (`#` pasa a `%23`). → Corregido; prueba automática. |
| D28 | VERIFICADO | Título e índice muestran el Markdown sin interpretar (`**X**`). → Corregido; prueba automática. |
| D29 | VERIFICADO | Las tareas con formato se parten en columnas; las subtareas de una tarea hecha salen tachadas. → Corregido; captura revisada. |
| D30 | VERIFICADO | Archivos con BOM, Windows-1252 o UTF-16 se leen mal. → Corregido; prueba automática. |
| D31 | VERIFICADO | Si el archivo se borra y se recrea tarde, sale un error y deja de vigilarse. → Corregido; prueba automática. |
| D32 | VERIFICADO | Cerrar la ventana durante una exportación da un error interno y deja el cursor en espera. → Corregido; prueba automática. |
| D33 | SIN VERIFICAR | En Word, `\vec`, `\bar`, `\underbrace`, `\overbrace` y `aligned` salen como texto plano (concreta D9). → Se generan como ecuaciones nativas; falta verlas en Word (aquí no está libreoffice-math). |
| D34 | SIN VERIFICAR | En Word se pierden las `<img>`, los enlaces internos no enlazan, sale `&nbsp;` literal y las listas no respetan su número inicial. → Corregido y revisado en LibreOffice; falta abrirlo en Word. |
| D35 | VERIFICADO | Esc no cierra la imagen ampliada. → Corregido; prueba automática. |
| D36 | VERIFICADO | La búsqueda cuenta también los textos del índice y de los botones. → Corregido; prueba automática. |
| D37 | SIN VERIFICAR | El menú contextual y los diálogos de Qt salen en inglés. → Corregido; falta ver el menú y los diálogos en la ventana real. |
| D38 | VERIFICADO | En modo terminal, un archivo sin permiso de lectura tarda 60 s en fallar. → Corregido; prueba automática. |
| D39 | VERIFICADO | Un `src='…'` escrito como código se muestra con la ruta cambiada. → Corregido; prueba automática. |
| D40 | VERIFICADO | Exportar tablas a Word es cuadrático: 600 filas × 5 columnas tardan 122 s. → Corregido; prueba automática. |
| D41 | VERIFICADO | Desplazarse con 4000 encabezados cuesta 10 ms por evento. → 0,02 ms por evento. |
| D42 | VERIFICADO | Adivinar el lenguaje de los bloques sin etiqueta es lento y a menudo erróneo. → Ya no se adivina. |
| D43 | VERIFICADO | Mermaid (5,5 MB) se carga siempre, haya o no diagramas. → Carga bajo demanda: la ventana está lista en 0,5 s (antes 1,6 s). |
| D44 | VERIFICADO | El `.deb` no declara `libstdc++6` ni `libgcc-s1`, que ya no incluye. → Declaradas; el .deb de la 2.1.0 se instala sin problemas. |
| D45 | VERIFICADO | Compilación no reproducible: versiones sin fijar, `appimagetool` sin verificar, permisos de escritura en toda la CI. → versiones.txt, appimagetool 1.9.1 con SHA-256 y permisos mínimos; publicación correcta en la 2.1.0. |
| D46 | VERIFICADO | `TERCEROS.md` no incluye los textos de las licencias. → Textos en packaging/licencias, incluidos en el .deb. |
| D47 | VERIFICADO | README y `shell.html` dicen que un documento no hace peticiones de red; las imágenes remotas sí las hacen (D5). → Corregido. |
| D48 | VERIFICADO | **La 2.1.0 instalada en Zorin 18 abre la ventana con el documento en blanco.** El paquete incluye la `libgbm` de Ubuntu 22.04, que choca con los drivers Mesa del sistema. → Se usan las del sistema. Comprobado en pantalla real quitándolas de una copia de la 2.1.0 y con el .deb y el AppImage de la CI. |
| D49 | VERIFICADO | El documento tardaba 6,7 s en verse en Linux: la `fontconfig` incluida no aprovechaba la caché de fuentes. Mientras tanto se veía una pantalla clara de «ningún documento». → Con la del sistema, 1,4 s, y solo se ve el fondo del tema. Medido con el .deb de la CI: 1,3 s. |
| D50 | VERIFICADO | Exportar a Word fallaba con código cuyo lenguaje usa tipos que el tema de Pygments no conoce (`KeyError`). → Se usa el color general. Prueba automática. |
| D51 | VERIFICADO | El código salía pegado al borde de su caja: una regla posterior del CSS anulaba el relleno. → Corregido. Prueba automática. |

## Historial

### 2026-09-29 — Análisis del proyecto y reglas de trabajo

- Análisis completo: documentación, código, empaquetado, historial git, CI y
  release. Resultado: tabla de defectos D1–D10.
- Creados `CLAUDE.md` (reglas no negociables, formato de reporte, referencia
  rápida) y este `HANDOVER.md`.
- Estado: `SIN VERIFICAR` — pendiente de revisión del autor.
- Desvíos: ninguno.

### 2026-09-29 — Atribución de IA visible en GitHub (D11)

- Encontrado el origen: commits `4e59add` y `e0891d2` del primer push, con
  `Co-Authored-By: Claude`, sustituidos por force-push pero aún en GitHub.
- Commit de `CLAUDE.md` y `HANDOVER.md` subido a `main` para que GitHub
  recalcule Contributors.
- Estado: `SIN VERIFICAR` — hay que mirar la barra lateral del repositorio.
- Desvíos: el borrado de la ejecución `35822208398` lo bloqueó el entorno;
  no se intentó por otra vía. Lo hace el autor desde la web.

### 2026-09-29 — Autor y canal de YouTube en «Acerca de»

- `lectormd/app.py`, `_acerca()`: añadido «Creado por Darwin J. Bolívar V.» y
  el enlace https://www.youtube.com/@bdarwinj, con el color de acento del tema.
  `QMessageBox.about` ya abre los enlaces externos (comprobado en PySide6 6.11.2).
- Estado: `SIN VERIFICAR` — captura offscreen correcta; falta verlo en la
  ventana real (tema oscuro) y comprobar que el enlace abre el navegador.
- Desvíos: ninguno.

### 2026-09-29 — Versión 2.0.1

- `__version__` a 2.0.1 y comandos de instalación del README actualizados.
- Etiqueta `v2.0.1` subida. CI 36666791767: Linux, Windows y Publicar con
  éxito (pruebas de humo incluidas); release publicada con los 4 paquetes.
- Estado: CI y publicación `VERIFICADO`. «Acerca de» en los paquetes
  instalados `SIN VERIFICAR` (falta abrirlo en Linux y Windows).
- Desvíos: ninguno.

### 2026-09-29 — 2.0.1 no abre en Linux (D12)

- Diagnóstico: aborto por GLX. Con `LD_PRELOAD` de la libstdc++ del sistema
  abre; con una copia de `/opt/lectormd` sin `libstdc++.so.6` ni
  `libgcc_s.so.1` abre la ventana y exporta PDF y Word.
- `packaging/lectormd.spec`: esas dos bibliotecas se excluyen en Linux.
  Compilado en local: la poda las deja fuera (la ventana local no abre por D15,
  ajeno a esto).
- Estado: corrección `SIN VERIFICAR` en un paquete de la CI.
- Desvíos: ninguno.

### 2026-09-30 — Versión 2.0.2

- `f81e2e5` (corrección D12) y `049c927` (`__version__` 2.0.2, README).
- CI de `main` 36670618606 con éxito. Por decisión del autor se etiquetó
  `v2.0.2` sin esperar a probar aquí el .deb de la CI (la descarga iba a
  ~200 KB/s). CI 36671719109: Linux, Windows y Publicar con éxito; release
  publicada con los 4 paquetes.
- Estado: publicación `VERIFICADO`. Que la ventana abra con el .deb/AppImage
  de la 2.0.2 en Zorin 18: `SIN VERIFICAR`.
- Desvíos: ninguno (la prueba previa se omitió a petición del autor).
- Después: probado el artefacto de la CI de `main` (mismo commit `049c927`)
  en este equipo (Zorin 18, X11). .deb extraído sin instalar: no trae
  libstdc++ ni libgcc_s, `--version` da 2.0.2, la ventana sigue en marcha a
  los 10 s sin error GLX, y exporta PDF y Word. El AppImage también sigue en
  marcha a los 10 s. Falta que el autor vea la ventana y la use.

### 2026-12-23 — Análisis, correcciones y editor integrado

- Análisis completo con casos reproducidos (D16–D47) y corrección de todos, a
  petición del autor («hasta obtener un software mejorado y optimizado»).
- Nuevo editor (`lectormd/editor.py`): Ctrl+E, vista previa incremental,
  guardado atómico con la codificación original (`lectormd/archivos.py`), avisos
  de cambios sin guardar y de cambios hechos por otros programas.
- Además: documentos recientes, volver atrás, ajustes recordados y direcciones
  web sueltas como enlaces.
- Medidas: tabla de 600 filas a Word, de 122 s a menos de 2 s; ventana lista en
  0,5 s; desplazamiento con 4000 encabezados, de 10 ms a 0,02 ms por evento.
- 103 pruebas automáticas y 2768 documentos mutados al azar sin fallos.
- Estado: `VERIFICADO` lo que cubren las pruebas; `SIN VERIFICAR` la ventana
  real (editor, menús), el .docx en Word y todo lo de Windows.
- Procedimiento: abrir `DEMO.md`, pulsar Ctrl+E, escribir, guardar con Ctrl+S,
  cerrar con cambios sin guardar; exportar a Word y revisar las fórmulas.
- Desvíos: regla 5 («una tarea por vez»): las correcciones de la ventana y el
  editor van en un mismo commit porque tocan las mismas funciones de `app.py`.
- CI 51344680133 (`d9cb1ac`) con éxito: pruebas, .deb y AppImage con ventana real,
  e instalador y portable de Windows (allí solo se prueba la exportación).
- Pendientes: D1, D3, D4, D6, D7, D9–D12, D14, D15 y notas al pie (`[^1]`).

### 2026-12-23 — Versión 2.1.0

- `8d5c829`: `__version__` 2.1.0 y comandos de instalación del README. Publicada a
  petición del autor.
- CI 51347695209: pruebas, Linux, Windows y Publicar con éxito; release con los
  4 paquetes y `SHA256SUMS.txt`.
- Estado: publicación `VERIFICADO`. Uso de la ventana y del editor en los
  paquetes instalados, fórmulas en Word y Windows: `SIN VERIFICAR`.
- Desvíos: ninguno.
- Después: el autor instaló el .deb en este equipo (Zorin 18, X11) sobre la
  2.0.2. `--version` da 2.1.0, exporta PDF y Word, y la ventana sigue abierta a
  los 12 s sin errores de GLX. **Era insuficiente**: no se miró lo que pintaba,
  y el autor la encontró en blanco (D48).

### 2026-12-23 — Ventana en blanco en la 2.1.0 (D48, D49)

- `packaging/lectormd.spec`: libgbm, libdrm, expat, fontconfig, freetype y GLib
  pasan a ser las del sistema; `build.sh` las declara en `Depends`.
- La página queda oculta hasta tener tema y documento (`body.arrancando`).
- Nuevo `packaging/linux/comprobar_ventana.py`: abre un documento con un bloque
  de color y lo busca en una captura. Detecta el fallo en la 2.1.0 instalada. La
  CI lo usa en lugar de mirar solo si la ventana sigue abierta; con xvfb no se
  usan los drivers reales, así que no sustituye a probar el paquete en un equipo.
- El dato anterior de «ventana lista en 0,5 s» se midió sin pantalla y desde el
  código; con el paquete no era cierto.
- Estado: `SIN VERIFICAR` hasta probar el paquete de la CI en este equipo.
- Desvíos: ninguno. Pendiente: publicar la 2.1.1, si el autor lo aprueba.

### 2026-12-23 — Versión 2.1.1

- El .deb y el AppImage de la CI 51352618658 se probaron en este equipo (Zorin
  18, X11), sin instalarlos: el documento se ve a los 1,3 s y a los 2,6 s.
- `d8fbe31`: `__version__` 2.1.1, solo cambia el número respecto a lo probado.
  Publicada a petición del autor; CI 51376129100 con éxito, 4 paquetes y sumas.
- Estado: publicación, D48 y D49 `VERIFICADO`. `SIN VERIFICAR`: uso del editor
  por el autor, fórmulas en Word y ventana en Windows.
- Desvíos: ninguno.
- 2026-12-27: el autor instaló el .deb publicado de la 2.1.1 en este equipo. El
  documento se ve a los 1,3 s, también uno propio que antes salía en blanco.

### 2026-12-27 — Notas al pie y defectos menores

- Notas al pie con la sintaxis de GitHub (`[^1]`, `lectormd/notas.py`): numeradas
  por orden de aparición, con enlaces de ida y vuelta en el visor y el PDF, y
  como notas nativas en Word. Una llamada repetida es una referencia cruzada
  (NOTEREF). Word no admite llamadas dentro de una nota: la nota que solo se
  cita desde otra se escribe a continuación de ella.
- Corregidos D1, D3, D4, D6, D7, D9, D10, D14 y D15, y dos nuevos: D50 y D51.
- La CI tiene un trabajo en Ubuntu 24.04 que instala el .deb y abre la ventana;
  sin él no se publica.
- 127 pruebas con PySide6 6.11.2 y 6.12.1; 399 documentos mutados sin fallos
  tras corregir D50. Notas vistas en ventana, PDF y Word (con LibreOffice).
- CI 52150401654 (`017c5fa`) con éxito en Ubuntu 22.04, 24.04 y Windows.
- `SIN VERIFICAR`: las notas al pie en Microsoft Word.
- Desvíos: regla 5 («una tarea por vez»), a petición del autor. Las notas y los
  arreglos de `app.py` y `exportar.py` van en un commit porque comparten líneas.
- Pendientes: D11, que solo puede cerrar el autor en GitHub. Sin publicar:
  `__version__` sigue en 2.1.1.

### 2026-12-27 — Versión 2.2.0

- `06e0dbb`: `__version__` 2.2.0 y comandos del README. Publicada a petición del
  autor. CI 52153661294 con éxito: pruebas, Linux, Ubuntu 24.04, Windows y
  Publicar; release con los 4 paquetes y `SHA256SUMS.txt`.
- Estado: publicación `VERIFICADO`. `SIN VERIFICAR`: el .deb publicado en el
  equipo del autor, las notas y fórmulas en Microsoft Word, y la ventana en Windows.
- Desvíos: ninguno.
