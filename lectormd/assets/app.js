/* lectorMD — lógica del visor.
   Se ejecuta dentro del WebView; Python le pasa el contenido ya renderizado
   y lo controla a través del objeto global `lector`. */

(function () {
  "use strict";

  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));

  // Mermaid pone las etiquetas como HTML dentro del SVG (foreignObject), que
  // se ve mejor pero "ensucia" el canvas y no se puede pasar a PNG. Para
  // exportar a Word se repinta con etiquetas SVG puras.
  let etiquetasSvg = false;

  /* ------------------------------------------------------------ fórmulas */
  function pintarFormulas() {
    if (typeof katex === "undefined") return;
    $$(".formula").forEach((el) => {
      if (el.dataset.hecho === "1") return;
      const origen = el.textContent;
      el.dataset.latex = origen;
      try {
        katex.render(origen, el, {
          displayMode: el.dataset.display === "1",
          throwOnError: false,
          output: "html",
        });
        el.dataset.hecho = "1";
      } catch (e) {
        el.classList.add("formula-error");
        el.textContent = origen;
      }
    });
  }

  /* ------------------------------------------------------------ diagramas */
  function temaMermaid() {
    return document.body.dataset.tema === "oscuro" ? "dark" : "default";
  }

  // Mermaid pesa 5,5 MB: solo se carga cuando un documento lo necesita.
  let cargaMermaid = null;
  function cargarMermaid() {
    if (!cargaMermaid) {
      cargaMermaid = new Promise((resolver, rechazar) => {
        const s = document.createElement("script");
        s.src = "vendor/mermaid.min.js";
        s.onload = resolver;
        s.onerror = () => rechazar(new Error("no se pudo cargar Mermaid"));
        document.head.appendChild(s);
      });
    }
    return cargaMermaid;
  }

  // Diagramas ya dibujados, para no repetirlos al editar o cambiar de tema.
  const dibujados = new Map();
  let contadorDiagramas = 0;

  // Los repintados van en fila: dos a la vez mezclarían sus configuraciones.
  let filaDiagramas = Promise.resolve();
  function pintarDiagramas() {
    filaDiagramas = filaDiagramas.then(dibujarPendientes).catch((e) => console.warn("mermaid:", e));
    return filaDiagramas;
  }

  function claveDiagrama(n) {
    if (n.dataset.fuente === undefined) n.dataset.fuente = n.textContent.trim();
    return [temaMermaid(), etiquetasSvg, n.dataset.fuente].join("|");
  }

  /* Coloca al instante los que ya se dibujaron: al editar no parpadean. */
  function reponerDiagramas() {
    $$(".contenido .mermaid").forEach((n) => {
      const clave = claveDiagrama(n);
      const svg = dibujados.get(clave);
      if (!svg) return;
      n.innerHTML = svg;
      n.dataset.clave = clave;
    });
  }

  async function dibujarPendientes() {
    const nodos = $$(".contenido .mermaid");
    if (!nodos.length) return;
    await cargarMermaid();

    const tema = temaMermaid();
    const conSvg = etiquetasSvg;
    mermaid.initialize({
      startOnLoad: false,
      theme: tema,
      securityLevel: "strict",
      suppressErrorRendering: true,
      htmlLabels: !conSvg,
      // Con etiquetas SVG, Mermaid parte palabras largas a 200 px.
      flowchart: { htmlLabels: !conSvg, wrappingWidth: conSvg ? 480 : 200 },
      fontFamily: getComputedStyle(document.body).getPropertyValue("--fuente-ui"),
    });

    for (const n of nodos) {
      // Mientras tanto se pudo cargar otro contenido: ese nodo ya no importa.
      if (!n.isConnected) continue;
      claveDiagrama(n);
      const clave = [tema, conSvg, n.dataset.fuente].join("|");
      if (n.dataset.clave === clave) continue;
      let svg = dibujados.get(clave);
      if (svg === undefined) {
        const id = "_ui_diagrama_" + ++contadorDiagramas;
        try {
          svg = (await mermaid.render(id, n.dataset.fuente)).svg;
        } catch (e) {
          svg = null;
          console.warn("mermaid:", e);
          [id, "d" + id].forEach((x) => { const r = document.getElementById(x); if (r) r.remove(); });
        }
        if (dibujados.size >= 200) dibujados.delete(dibujados.keys().next().value);
        dibujados.set(clave, svg);
      }
      n.dataset.clave = clave;
      if (svg !== null) {
        n.innerHTML = svg;
      } else {
        const aviso = document.createElement("p");
        aviso.className = "diagrama-error";
        aviso.textContent = "Este diagrama tiene un error de sintaxis";
        const codigo = document.createElement("pre");
        codigo.textContent = n.dataset.fuente;
        n.replaceChildren(aviso, codigo);
      }
    }
  }

  /* Convierte un SVG de Mermaid en PNG. Devuelve null si no se puede. */
  function svgAPng(svg, escala = 2) {
    return new Promise((resolver) => {
      try {
        const caja = svg.getBoundingClientRect();
        const ancho = Math.ceil(caja.width) || 600;
        const alto = Math.ceil(caja.height) || 400;

        const copia = svg.cloneNode(true);
        copia.setAttribute("width", ancho);
        copia.setAttribute("height", alto);
        copia.setAttribute("xmlns", "http://www.w3.org/2000/svg");
        copia.style.maxWidth = "none";

        const xml = new XMLSerializer().serializeToString(copia);
        const url = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml);

        const img = new Image();
        img.onload = () => {
          try {
            const lienzo = document.createElement("canvas");
            lienzo.width = ancho * escala;
            lienzo.height = alto * escala;
            const ctx = lienzo.getContext("2d");
            ctx.fillStyle = "#ffffff";
            ctx.fillRect(0, 0, lienzo.width, lienzo.height);
            ctx.scale(escala, escala);
            ctx.drawImage(img, 0, 0, ancho, alto);
            resolver({ png: lienzo.toDataURL("image/png"), ancho, alto });
          } catch (e) {
            console.warn("canvas:", e);
            resolver(null);
          }
        };
        img.onerror = () => resolver(null);
        img.src = url;
      } catch (e) {
        resolver(null);
      }
    });
  }

  /* --------------------------------------------------------------- copiar */
  function activarCopiar() {
    $$(".copiar").forEach((btn) => {
      if (btn.dataset.listo === "1") return;
      btn.dataset.listo = "1";
      btn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(btn.dataset.codigo || "");
        } catch (e) {
          const ta = document.createElement("textarea");
          ta.value = btn.dataset.codigo || "";
          ta.style.position = "fixed";
          ta.style.opacity = "0";
          document.body.appendChild(ta);
          ta.select();
          try { document.execCommand("copy"); } catch (_) {}
          ta.remove();
        }
        btn.dataset.texto = "Copiado";
        btn.classList.add("listo");
        setTimeout(() => {
          btn.dataset.texto = "Copiar";
          btn.classList.remove("listo");
        }, 1400);
      });
    });
  }

  /* --------------------------------------------------------------- anclas */
  function ponerAnclas() {
    $$(".encabezado").forEach((h) => {
      if (!h.id || $(".ancla", h)) return;
      const a = document.createElement("a");
      a.className = "ancla";
      a.href = "#" + h.id;
      a.textContent = "#";
      a.setAttribute("aria-label", "Enlace a esta sección");
      h.prepend(a);
    });
  }

  /* ---------------------------------------------------------------- lupa */
  function activarLupa() {
    const lupa = $("#_ui_lupa");
    const img = $("img", lupa);
    $$(".contenido img").forEach((el) => {
      if (el.dataset.lupa === "1") return;
      el.dataset.lupa = "1";
      el.addEventListener("click", () => {
        img.src = el.src;
        lupa.classList.add("visible");
      });
    });
  }

  /* --------------------------------------------- progreso y índice activo */
  let encabezados = [];
  let enlacesIndice = new Map();

  function indexar() {
    encabezados = $$(".contenido .encabezado").filter((h) => h.id);
    enlacesIndice = new Map();
    enlaceActivo = null;
    $$("#_ui_indice a").forEach((a) => enlacesIndice.set(a.getAttribute("href").slice(1), a));
  }

  let enlaceActivo = null;

  function alDesplazar() {
    const alto = document.documentElement.scrollHeight - window.innerHeight;
    const pct = alto > 0 ? (window.scrollY / alto) * 100 : 0;
    $("#_ui_progreso").style.width = pct + "%";

    let activo = null;
    if (encabezados.length) {
      // Van en orden de arriba abajo: búsqueda binaria del último que ya pasó.
      const limite = window.innerHeight * 0.3;
      let a = 0;
      let b = encabezados.length - 1;
      if (alto > 0 && window.scrollY >= alto - 4) a = b;
      while (a < b) {
        const medio = (a + b + 1) >> 1;
        if (encabezados[medio].getBoundingClientRect().top <= limite) a = medio;
        else b = medio - 1;
      }
      activo = enlacesIndice.get(encabezados[a].id) || null;
    }
    if (activo === enlaceActivo) return;
    if (enlaceActivo) enlaceActivo.classList.remove("activo");
    enlaceActivo = activo;
    if (activo) {
      activo.classList.add("activo");
      const caja = $("#_ui_indice");
      const r = activo.getBoundingClientRect();
      const rc = caja.getBoundingClientRect();
      // Se mueve solo el índice: scrollIntoView arrastraría también la página.
      if (r.top < rc.top) caja.scrollTop -= rc.top - r.top + 8;
      else if (r.bottom > rc.bottom) caja.scrollTop += r.bottom - rc.bottom + 8;
    }
  }

  let fotogramaPedido = false;
  function programarDesplazar() {
    if (fotogramaPedido) return;
    fotogramaPedido = true;
    requestAnimationFrame(() => {
      fotogramaPedido = false;
      alDesplazar();
    });
  }

  /* ------------------------------------------------------ aviso flotante */
  let temporizador = null;
  function avisar(texto, tipo = "ok") {
    const el = $("#_ui_flotante");
    el.textContent = texto;
    el.className = "visible " + tipo;
    clearTimeout(temporizador);
    temporizador = setTimeout(() => (el.className = ""), tipo === "error" ? 5000 : 2600);
  }

  /* ------------------------------------------------- tablas en papel
     Un A4 con márgenes de 16 mm deja 178 mm (673 px). Las tablas cuyo ancho
     mínimo no cabe se reducen al imprimir, hasta un límite legible. */
  const ANCHO_A4 = 673;
  function ajustarTablas() {
    $$(".contenido table").forEach((t) => {
      t.classList.remove("apretada");
      const previo = t.style.width;
      t.style.width = "min-content";
      const tam = parseFloat(getComputedStyle(t).fontSize);
      // 10,5 pt = 14 px es el cuerpo del texto en papel.
      const enPapel = t.offsetWidth * ((14 * 0.92) / tam);
      t.style.width = previo;
      if (enPapel <= ANCHO_A4) return;
      t.style.setProperty("--reduccion", Math.max(0.55, ANCHO_A4 / enPapel).toFixed(3));
      t.classList.add("apretada");
      // Solo se parten las palabras largas; nunca una cifra o una palabra corta.
      $$("th, td", t).forEach((c) => c.classList.toggle("partible", /\S{11}/.test(c.textContent)));
    });
  }

  /* ------------------------------------------------- pintar el cuerpo
     Al editar solo se sustituyen los bloques que cambiaron: en documentos
     largos es mucho más rápido, y las imágenes y diagramas no parpadean. */
  let fuentes = null;   // HTML original de cada bloque que hay en pantalla

  function ponerCuerpo(html, editando) {
    const articulo = $(".contenido");
    if (!editando) {
      fuentes = null;
      articulo.innerHTML = html;
      return;
    }
    const molde = document.createElement("template");
    molde.innerHTML = html;
    const nuevos = Array.from(molde.content.childNodes);
    // El número de línea cambia al insertar texto más arriba: se compara sin él.
    const lineas = nuevos.map((n) => {
      const el = n.nodeType === 1 && (n.matches("[data-linea]") ? n : n.querySelector("[data-linea]"));
      const linea = el ? el.dataset.linea : null;
      if (el) el.removeAttribute("data-linea");
      return linea;
    });
    const textos = nuevos.map((n) => (n.nodeType === 1 ? n.outerHTML : n.nodeType + (n.data || "")));
    const viejos = Array.from(articulo.childNodes);

    let ini = 0;
    let fin = 0;
    if (fuentes && fuentes.length === viejos.length) {
      const comun = Math.min(textos.length, fuentes.length);
      while (ini < comun && textos[ini] === fuentes[ini]) ini++;
      while (fin < comun - ini && textos[textos.length - 1 - fin] === fuentes[fuentes.length - 1 - fin]) fin++;
    }
    const siguiente = viejos[viejos.length - fin] || null;
    viejos.slice(ini, viejos.length - fin).forEach((n) => n.remove());
    const trozo = document.createDocumentFragment();
    trozo.append(...nuevos.slice(ini, nuevos.length - fin));
    articulo.insertBefore(trozo, siguiente);
    fuentes = textos;

    articulo.childNodes.forEach((n, i) => {
      if (lineas[i] === null) return;
      const el = n.matches(".caja-tabla") ? n.firstElementChild : n;
      if (el.dataset.linea !== lineas[i]) el.dataset.linea = lineas[i];
    });
  }

  /* ------------------------------------------------------- API para Python */
  let temaPrevio = null;

  window.lector = {
    estilos(css) {
      $("#css-resaltado").textContent = css;
    },

    cargar(datos) {
      $("#_ui_vacio").style.display = "none";
      $("#_ui_cabecera").style.display = "";
      ponerCuerpo(datos.cuerpo, datos.editando);
      $("#_ui_titulo").textContent = datos.titulo || "";
      $("#_ui_cabecera > a").id = datos.idTitulo || "_ui_ancla";

      const meta = $("#_ui_meta");
      meta.innerHTML = "";
      const m = datos.meta || {};
      const propios = [m.autor, m.author, m.fecha, m.date].filter(Boolean);
      const calculados = [
        datos.palabras.toLocaleString("es") + (datos.palabras === 1 ? " palabra" : " palabras"),
        datos.minutos + " min de lectura",
      ];
      [...propios, ...calculados].forEach((t, i) => {
        if (i) {
          const p = document.createElement("span");
          p.className = "punto";
          meta.appendChild(p);
        }
        const s = document.createElement("span");
        if (i < propios.length) s.textContent = t;
        else s.dataset.texto = t;
        meta.appendChild(s);
      });

      const idx = $("#_ui_indice");
      const clave = JSON.stringify(datos.indice);
      const conIndice = datos.indice.length > 1;
      if (idx.dataset.clave !== clave) idx.innerHTML = "";
      if (conIndice && idx.dataset.clave === clave) {
        if (document.body.dataset.indice !== "cerrado") document.body.dataset.indice = "visible";
      } else if (conIndice) {
        const h2 = document.createElement("h2");
        h2.dataset.texto = "Contenido";
        const ul = document.createElement("ul");
        datos.indice.forEach((e) => {
          const li = document.createElement("li");
          const a = document.createElement("a");
          a.href = "#" + e.id;
          a.className = "n" + e.nivel;
          a.dataset.texto = e.texto;
          a.setAttribute("aria-label", e.texto);
          a.title = e.texto;
          li.appendChild(a);
          ul.appendChild(li);
        });
        idx.append(h2, ul);
        if (document.body.dataset.indice !== "cerrado") document.body.dataset.indice = "visible";
      } else {
        if (document.body.dataset.indice !== "cerrado") document.body.dataset.indice = "oculto";
      }

      idx.dataset.clave = clave;

      ponerAnclas();
      activarCopiar();
      activarLupa();
      pintarFormulas();
      reponerDiagramas();
      pintarDiagramas();
      indexar();
      const destino = datos.ancla && document.getElementById(datos.ancla);
      if (destino) destino.scrollIntoView({ behavior: "instant" });
      else if (datos.posicion !== null) window.scrollTo({ top: datos.posicion, behavior: "instant" });
      else if (!datos.conservarScroll) window.scrollTo({ top: 0, behavior: "instant" });
      alDesplazar();
      window.__docCargado = true;
      return datos.indice ? datos.indice.length : 0;
    },

    /* Lleva la vista a la línea n del original (la manda el editor). */
    irALinea(n) {
      const bloques = $$(".contenido [data-linea]");
      let i = -1;
      while (i + 1 < bloques.length && Number(bloques[i + 1].dataset.linea) <= n) i++;
      let y = 0;
      if (i >= 0) {
        const linea = Number(bloques[i].dataset.linea);
        const arriba = bloques[i].getBoundingClientRect().top + window.scrollY;
        const sig = bloques[i + 1];
        y = arriba;
        if (sig) {
          // Entre dos bloques se avanza en proporción a las líneas.
          const abajo = sig.getBoundingClientRect().top + window.scrollY;
          y += (abajo - arriba) * ((n - linea) / (Number(sig.dataset.linea) - linea));
        }
        y -= 16;
      }
      window.scrollTo({ top: Math.max(0, y), behavior: "instant" });
    },

    irA(id) {
      const destino = id && document.getElementById(id);
      if (destino) destino.scrollIntoView();
      else window.scrollTo({ top: 0 });
    },

    cerrarLupa() {
      $("#_ui_lupa").classList.remove("visible");
    },

    tema(t) {
      // Durante una exportación manda el tema claro; el nuevo se aplica después.
      if (temaPrevio) {
        temaPrevio = t;
        return;
      }
      document.body.dataset.tema = t;
      pintarDiagramas();
    },

    fuente(cual) {
      document.body.dataset.fuente = cual;
    },

    indice(visible) {
      document.body.dataset.indice = visible ? "visible" : "cerrado";
    },

    avisar,

    /* Exportación: Python llama a prepararExportacion, espera la bandera,
       hace su trabajo y luego llama a restaurar. */
    prepararExportacion(opciones = {}) {
      window.__exportListo = false;
      temaPrevio = document.body.dataset.tema;
      document.body.dataset.tema = "claro";
      etiquetasSvg = !!opciones.svg;
      $("#_ui_lupa").classList.remove("visible");
      ajustarTablas();
      const imagenes = $$(".contenido img").map((i) => i.decode().catch(() => {}));
      // Una imagen remota que no responde no debe bloquear la exportación.
      const plazo = new Promise((r) => setTimeout(r, 8000));
      Promise.all([pintarDiagramas(), document.fonts.ready, Promise.race([Promise.all(imagenes), plazo])]).then(() => {
        // Dos fotogramas para que el repintado termine antes de imprimir. Una
        // vista oculta no genera fotogramas: por eso hay un plazo de respaldo.
        let hecho = false;
        const listo = () => {
          if (!hecho) {
            hecho = true;
            window.__exportListo = true;
          }
        };
        requestAnimationFrame(() => requestAnimationFrame(listo));
        setTimeout(listo, 300);
      });
      return true;
    },

    capturarDiagramas() {
      window.__diagramas = null;
      const svgs = $$("figure.diagrama > .mermaid").map((n) => $("svg", n));
      Promise.all(svgs.map((s) => (s ? svgAPng(s) : Promise.resolve(null)))).then((r) => {
        window.__diagramas = JSON.stringify(r);
      });
      return svgs.length;
    },

    restaurar() {
      etiquetasSvg = false;
      if (temaPrevio) document.body.dataset.tema = temaPrevio;
      temaPrevio = null;
      pintarDiagramas();
    },
  };

  /* ------------------------------------------------------------- arranque */
  window.addEventListener("scroll", programarDesplazar, { passive: true });
  window.addEventListener("resize", programarDesplazar, { passive: true });
  $("#_ui_lupa").addEventListener("click", () => $("#_ui_lupa").classList.remove("visible"));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") $("#_ui_lupa").classList.remove("visible");
  });
})();
