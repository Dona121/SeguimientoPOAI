// El JavaScript de la ficha de la meta (siifweb/ficha_meta.html) y del modal del proyecto, que tambien usa la matriz
// de metas (siifweb/metas_matriz.html). Hasta el 5/12/2026 iba dentro de la
// plantilla (revision de codigo). Se carga al final de la pagina: los elementos ya existen. Los datos de la
// plantilla (la meta, ?abrir= y ?ver=) llegan en los data-* de #ficha-meta.

(function () {
  var modal = document.getElementById("modal-detalle");
  if (!modal) { return; }
  var titulo = document.getElementById("modal-detalle-titulo");
  var cuerpo = document.getElementById("modal-detalle-cuerpo");
  var enlace = document.getElementById("modal-detalle-enlace");
  var ficha = document.getElementById("modal-detalle-ficha");
  var formulario = document.getElementById("nueva-observacion");
  var campo = document.getElementById("nueva-observacion-texto");
  var aviso = document.getElementById("nueva-observacion-aviso");
  var actual = null;   // el enlace del proyecto abierto en el modal
  var VACIO = "—";
  var pie = document.getElementById("modal-detalle-pie");
  var botonEditar = document.getElementById("modal-detalle-editar");
  var botonSeguimiento = document.getElementById("modal-detalle-seguimiento");
  var plantillaSeguimiento = document.getElementById("seguimiento-plantilla");
  var plantillaEditar = document.getElementById("editar-plantilla");
  var plantillaFila = document.getElementById("programar-plantilla");

  function nodo(etiqueta, clases, texto) {
    var e = document.createElement(etiqueta);
    e.className = clases;
    if (texto !== undefined) { e.textContent = texto; }
    return e;
  }

  function celda(etiqueta, valor, mono) {
    var caja = nodo("div", "celda");
    caja.appendChild(nodo("div", "etiqueta text-base-500", etiqueta));
    caja.appendChild(nodo("div", "dato text-sm text-base-900 dark:text-base-100 break-words" +
                                 (mono ? " font-mono" : ""), valor || VACIO));
    return caja;
  }

  function abrir(boton) {
    var d = boton.dataset;
    titulo.textContent = d.nombre || "";
    cuerpo.innerHTML = "";
    var grid = nodo("div", "datos");
    grid.appendChild(celda("BPIN", d.bpin, true));
    grid.appendChild(celda("Tipo de banco", d.banco));
    grid.appendChild(celda("Vigencias", d.vigencias, true));
    cuerpo.appendChild(grid);
    // La ejecucion en SIIFWEB del BPIN, de todas las vigencias
    if (d.fichaUrl) {
      var plata = nodo("div", "datos");
      plata.appendChild(celda("Comprometido en SIIFWEB", "$" + (d.comprometido || "0"), true));
      plata.appendChild(celda("Obligado", "$" + (d.obligado || "0"), true));
      plata.appendChild(celda("Pagado", "$" + (d.pagado || "0"), true));
      cuerpo.appendChild(plata);
      ficha.href = d.fichaUrl;
      ficha.classList.remove("hidden");
    } else {
      ficha.classList.add("hidden");
    }
    cuerpo.appendChild(celda("Municipios", d.municipios));
    // Todas las metas en que esta programado; la de esta ficha va resaltada
    var metas = (d.metas || "").split("\n").filter(function (m) { return m.trim(); });
    if (metas.length) {
      var bloque = nodo("div", "celda");
      bloque.appendChild(nodo("div", "etiqueta text-base-500", "Metas en que está programado (" + metas.length + ")"));
      var tabla = nodo("table", "w-full text-sm dato metas-del-proyecto");
      var encabezado = nodo("tr", "text-xs uppercase tracking-wider text-base-500");
      [["Meta", "text-left"], ["Vigencia", "text-left"], ["Programación", "text-right"]].forEach(function (c) {
        encabezado.appendChild(nodo("th", "py-1 pr-4 " + c[1], c[0]));
      });
      tabla.appendChild(encabezado);
      metas.forEach(function (linea) {
        var partes = linea.split("\t");
        var fila = nodo("tr", partes[0] === d.meta ? "actual" : "");
        fila.appendChild(nodo("td", "py-1 pr-4 font-mono", partes[0]));
        fila.appendChild(nodo("td", "py-1 pr-4", partes[1]));
        fila.appendChild(nodo("td", "py-1 text-right font-mono", partes[2]));
        tabla.appendChild(fila);
      });
      bloque.appendChild(tabla);
      cuerpo.appendChild(bloque);
    }
    // El seguimiento ya reportado en esta meta
    var reportes = JSON.parse(d.seguimientos || "[]");
    if (reportes.length) {
      var bloqueSeg = nodo("div", "celda");
      bloqueSeg.appendChild(nodo("div", "etiqueta text-base-500", "Seguimiento en esta meta (" + reportes.length + ")"));
      var tablaSeg = nodo("table", "w-full text-sm dato metas-del-proyecto");
      var cabeza = nodo("tr", "text-xs uppercase tracking-wider text-base-500");
      [["Vigencia", "text-left"], ["Mes", "text-left"], ["Valor", "text-right"], ["Observación", "text-left"]]
        .forEach(function (c) { cabeza.appendChild(nodo("th", "py-1 pr-4 " + c[1], c[0])); });
      tablaSeg.appendChild(cabeza);
      reportes.forEach(function (r) {
        var filaSeg = nodo("tr", "");
        filaSeg.appendChild(nodo("td", "py-1 pr-4", String(r.vigencia)));
        filaSeg.appendChild(nodo("td", "py-1 pr-4", r.mes));
        filaSeg.appendChild(nodo("td", "py-1 pr-4 text-right font-mono", r.valor));
        filaSeg.appendChild(nodo("td", "py-1 break-words", r.observacion || ""));
        tablaSeg.appendChild(filaSeg);
      });
      bloqueSeg.appendChild(tablaSeg);
      cuerpo.appendChild(bloqueSeg);
    }
    var notas = (d.observaciones || "").split("\n").filter(function (n) { return n.trim(); });
    var caja = nodo("div", "celda");
    caja.id = "modal-observaciones";
    if (notas.length || d.observacionUrl) {
      caja.appendChild(nodo("div", "etiqueta text-base-500", "Observaciones (" + notas.length + ")"));
      var lista = nodo("ul", "dato text-sm text-base-900 dark:text-base-100 flex flex-col gap-2");
      notas.forEach(function (n) { lista.appendChild(nodo("li", "break-words", n)); });
      caja.appendChild(lista);
      cuerpo.appendChild(caja);
    }
    enlace.href = d.url;
    actual = boton;
    campo.value = "";
    aviso.textContent = "";
    formulario.classList.toggle("hidden", !d.observacionUrl);
    pie.classList.remove("hidden");
    botonEditar.classList.toggle("hidden", !(d.editarUrl && plantillaEditar));
    botonSeguimiento.classList.toggle("hidden", !(plantillaSeguimiento && JSON.parse(d.reportables || "[]").length));
    modal.classList.remove("hidden");
    modal.classList.add("flex");
  }

  // Una fila de programacion en el formulario de edicion. Las del Access sin vigencia, o con una
  // fuera del plan, conservan la suya
  function filaEditable(contenedor, p) {
    var fila = plantillaFila.content.firstElementChild.cloneNode(true);
    fila.querySelector('[name="programacion"]').value = p.id || "";
    fila.querySelector('[name="meta"]').value = String(p.meta || actual.dataset.metaId);
    var vigencia = fila.querySelector('[name="vigencia"]');
    if (p.vigencia === null) {
      vigencia.insertBefore(new Option("Sin vigencia", ""), vigencia.firstChild);
      vigencia.value = "";
    } else if (p.vigencia) {
      var esta = [].some.call(vigencia.options, function (o) { return o.value === String(p.vigencia); });
      if (!esta) { vigencia.add(new Option(p.vigencia, p.vigencia)); }
      vigencia.value = String(p.vigencia);
    }
    fila.querySelector('[name="meta_vigencia"]').value = p.valor || "";
    contenedor.appendChild(fila);
    ajustarQuitar(contenedor);
  }

  // El proyecto queda al menos en una meta
  function ajustarQuitar(contenedor) {
    var botones = contenedor.querySelectorAll("[data-quitar-fila]");
    botones.forEach(function (b) { b.disabled = botones.length === 1; });
  }

  function editar() {
    var datos = JSON.parse(actual.dataset.editar);
    var form = plantillaEditar.content.firstElementChild.cloneNode(true);
    form.querySelector('[name="bpin"]').value = datos.bpin;
    form.querySelector('[name="nombre"]').value = datos.nombre;
    form.querySelector('[name="tipo_banco"]').value = datos.tipo_banco ? String(datos.tipo_banco) : "";
    form.querySelectorAll('[name="municipios"]').forEach(function (c) {
      c.checked = datos.municipios.indexOf(Number(c.value)) >= 0;
    });
    var filas = form.querySelector("[data-filas]");
    if (filas) {
      datos.programaciones.forEach(function (p) { filaEditable(filas, p); });
      form.querySelector("[data-agregar-fila]").addEventListener("click", function () { filaEditable(filas, {}); });
      filas.addEventListener("click", function (evento) {
        var b = evento.target.closest("[data-quitar-fila]");
        if (b && !b.disabled) { b.closest(".fila-programar").remove(); ajustarQuitar(filas); }
      });
    }
    form.querySelector("[data-cancelar-edicion]").addEventListener("click", function () { abrir(actual); });
    form.addEventListener("submit", guardar);
    cuerpo.innerHTML = "";
    cuerpo.appendChild(form);
    formulario.classList.add("hidden");
    pie.classList.add("hidden");
    form.querySelector('[name="nombre"]').focus();
  }

  // Guarda y recarga la ficha, porque cambian los totales de las vigencias. Vuelve con la
  // vigencia desplegada y el proyecto abierto. La matriz atiende "proyecto-guardado" y no recarga
  function guardar(evento) {
    evento.preventDefault();
    var form = evento.target;
    var enviado = actual;      // mientras se guarda se puede cerrar el modal o abrir otro proyecto
    var avisoEditar = form.querySelector('[role="alert"]');
    var boton = form.querySelector('[type="submit"]');
    boton.disabled = true;
    avisoEditar.className = "text-sm";
    avisoEditar.textContent = "Guardando...";
    fetch(form.dataset.url || enviado.dataset.editarUrl,
          {method: "POST", body: new FormData(form), credentials: "same-origin"})
      .then(function (r) { return r.json().then(function (j) { return {ok: r.ok, j: j}; }); })
      .then(function (res) {
        if (!res.ok) {
          boton.disabled = false;
          avisoEditar.className = "text-sm error";
          avisoEditar.textContent = res.j.error || "No se pudo guardar.";
          return;
        }
        // Las metas que pudieron cambiar: la del modal, las que tenia el proyecto y las del formulario
        var antes = JSON.parse(enviado.dataset.editar || "{}").programaciones || [];
        var metas = [enviado.dataset.metaId].concat(antes.map(function (p) { return String(p.meta); }),
                                                   new FormData(form).getAll("meta"));
        var suceso = new CustomEvent("proyecto-guardado", {cancelable: true, detail: {
          proyecto: res.j.proyecto, meta: enviado.dataset.metaId, metas: Array.from(new Set(metas)),
          // Que hay ahora en el modal: el proyecto que se guardo, otro, o nada
          enElModal: function () {
            if (modal.classList.contains("hidden")) { return ""; }
            var suyo = actual === enviado && (form.isConnected || !cuerpo.querySelector("form"));
            return suyo ? "suyo" : "otro";
          }}});
        if (!document.dispatchEvent(suceso)) { return; }
        var q = new URLSearchParams({ver: res.j.proyecto});
        if (enviado.dataset.vigencia) { q.set("abrir", enviado.dataset.vigencia); }
        window.location.href = window.location.pathname + "?" + q.toString();
      })
      .catch(function () {
        boton.disabled = false;
        avisoEditar.className = "text-sm error";
        avisoEditar.textContent = "No se pudo guardar.";
      });
  }

  botonEditar.addEventListener("click", function () { if (actual) { editar(); } });

  function reportar() {
    var form = plantillaSeguimiento.content.firstElementChild.cloneNode(true);
    form.querySelector('[name="proyecto"]').value = actual.dataset.proyecto;
    form.dataset.url = actual.dataset.seguimientoUrl;
    form.querySelector("[data-meta-codigo]").textContent = "Meta " + actual.dataset.meta;
    // Solo las vigencias abiertas en las que el proyecto esta programado en la meta
    var reportables = JSON.parse(actual.dataset.reportables || "[]").map(String);
    Array.prototype.slice.call(form.querySelectorAll('[name="vigencia"] option')).forEach(function (o) {
      if (reportables.indexOf(o.value) < 0) { o.remove(); }
    });
    form.querySelector("[data-cancelar-edicion]").addEventListener("click", function () { abrir(actual); });
    form.addEventListener("submit", guardar);
    cuerpo.innerHTML = "";
    cuerpo.appendChild(form);
    formulario.classList.add("hidden");
    pie.classList.add("hidden");
    form.querySelector('[name="valor"]').focus();
  }

  botonSeguimiento.addEventListener("click", function () { if (actual && plantillaSeguimiento) { reportar(); } });

  // Guarda la observacion y la pone al comienzo de la lista, sin recargar la pagina
  formulario.addEventListener("submit", function (evento) {
    evento.preventDefault();
    if (!actual || !campo.value.trim()) { return; }
    var datos = new FormData(formulario);
    var boton = formulario.querySelector("button");
    boton.disabled = true;
    aviso.textContent = "Guardando...";
    fetch(actual.dataset.observacionUrl, {method: "POST", body: datos, credentials: "same-origin"})
      .then(function (r) { return r.json().then(function (j) { return {ok: r.ok, j: j}; }); })
      .then(function (res) {
        boton.disabled = false;
        if (!res.ok) { aviso.textContent = res.j.error || "No se pudo guardar."; return; }
        var linea = res.j.fecha + ": " + res.j.texto;
        // Todos los enlaces del mismo proyecto (puede salir en varias vigencias)
        document.querySelectorAll('[data-observacion-url="' + actual.dataset.observacionUrl + '"]')
          .forEach(function (a) {
            a.dataset.observaciones = a.dataset.observaciones ? linea + "\n" + a.dataset.observaciones : linea;
          });
        abrir(actual);
        aviso.textContent = "Observación agregada.";
      })
      .catch(function () { boton.disabled = false; aviso.textContent = "No se pudo guardar."; });
  });

  // El proyecto recien guardado, abierto y con el aviso
  window.abrirGuardado = function (enlace) {
    abrir(enlace);
    cuerpo.prepend(nodo("div", "text-sm font-medium text-primary-700", "Cambios guardados."));
  };

  function cerrar() {
    modal.classList.add("hidden");
    modal.classList.remove("flex");
  }

  document.addEventListener("click", function (evento) {
    var flecha = evento.target.closest("[data-desplegar]");
    if (flecha) {
      var abierta = flecha.getAttribute("aria-expanded") === "true";
      flecha.setAttribute("aria-expanded", abierta ? "false" : "true");
      flecha.closest("tr").nextElementSibling.classList.toggle("hidden", abierta);
      return;
    }
    var boton = evento.target.closest("[data-detalle]");
    if (boton) { evento.preventDefault(); abrir(boton); return; }
    if (evento.target.closest("[data-cerrar-detalle]")) { cerrar(); }
  });
  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape") { cerrar(); }
  });
})();

// Programar un proyecto nuevo en la meta
(function () {
  var modal = document.getElementById("modal-programar");
  if (!modal) { return; }
  var form = document.getElementById("form-programar");
  var aviso = document.getElementById("programar-aviso");
  var filas = document.getElementById("programar-filas");
  var plantilla = document.getElementById("programar-plantilla");
  var META_FICHA = document.getElementById("ficha-meta").dataset.meta;

  // Una fila de programacion; la primera llega con la meta de esta ficha y no se quita
  function agregarFila(meta) {
    var fila = plantilla.content.firstElementChild.cloneNode(true);
    fila.querySelector('select[name="meta"]').value = meta || META_FICHA;
    filas.appendChild(fila);
    actualizarQuitar();
  }

  function actualizarQuitar() {
    var botones = filas.querySelectorAll("[data-quitar-fila]");
    botones.forEach(function (b, i) { b.disabled = botones.length === 1; });
  }

  document.getElementById("programar-agregar").addEventListener("click", function () { agregarFila(""); });
  filas.addEventListener("click", function (evento) {
    var b = evento.target.closest("[data-quitar-fila]");
    if (b && !b.disabled) { b.closest(".fila-programar").remove(); actualizarQuitar(); }
  });

  function avisar(texto, esError) {
    aviso.textContent = texto || "";
    aviso.className = "text-sm" + (esError ? " error" : " text-base-500");
  }

  form.addEventListener("submit", function (evento) {
    evento.preventDefault();
    var boton = form.querySelector(".btn-programar");
    boton.disabled = true;
    avisar("Guardando...");
    fetch(form.dataset.url, {method: "POST", body: new FormData(form), credentials: "same-origin"})
      .then(function (r) { return r.json().then(function (j) { return {ok: r.ok, j: j}; }); })
      .then(function (res) {
        if (!res.ok) { boton.disabled = false; avisar(res.j.error || "No se pudo programar.", true); return; }
        window.location.href = res.j.volver;   // la ficha, con la vigencia desplegada
      })
      .catch(function () { boton.disabled = false; avisar("No se pudo programar.", true); });
  });

  function abrir() {
    form.reset();
    filas.querySelectorAll(".fila-programar:not(.encabezado)").forEach(function (f) { f.remove(); });
    agregarFila(META_FICHA);
    avisar("");
    modal.classList.remove("hidden");
    modal.classList.add("flex");
    document.getElementById("programar-bpin").focus();
  }

  function cerrar() {
    modal.classList.add("hidden");
    modal.classList.remove("flex");
  }

  document.addEventListener("click", function (evento) {
    if (evento.target.closest("[data-abrir-programar]")) { abrir(); return; }
    if (evento.target.closest("[data-cerrar-programar]")) { cerrar(); }
  });
  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape") { cerrar(); }
  });
})();

// La vigencia recien programada llega desplegada (?abrir=2026), y el proyecto recien editado,
// abierto (?ver=)
(function () {
  var pagina = document.getElementById("ficha-meta");
  if (!pagina) { return; }
  var abrir = pagina.dataset.abrir;
  var ver = pagina.dataset.ver;
  if (abrir) {
    var flecha = document.querySelector('[data-desplegar][data-vigencia="' + abrir + '"]');
    if (flecha) { flecha.click(); flecha.scrollIntoView({block: "center"}); }
  }
  if (!ver) { return; }
  // Si salio de esa vigencia, se abre donde haya quedado
  var enlace = document.querySelector('[data-detalle][data-proyecto="' + ver + '"]');
  if (!enlace) { return; }
  var fila = enlace.closest("tr.detalle-vigencia");
  if (fila && fila.classList.contains("hidden")) {
    var suya = fila.previousElementSibling.querySelector("[data-desplegar]");
    if (suya) { suya.click(); }
  }
  window.abrirGuardado(enlace);
  // Una recarga despues no vuelve a abrir el modal
  window.history.replaceState(null, "", window.location.pathname + (abrir ? "?abrir=" + abrir : ""));
})();
