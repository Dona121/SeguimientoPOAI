// El JavaScript de la ficha del proyecto (siifweb/ficha_proyecto.html). Hasta el 5/12/2026 iba dentro de la
// plantilla (revision de codigo). Se carga al final de la pagina: los elementos ya existen.

(function () {
  var modal = document.getElementById("modal-detalle");
  if (!modal) { return; }
  var fuente = document.getElementById("modal-detalle-fuente");
  var titulo = document.getElementById("modal-detalle-titulo");
  var subtitulo = document.getElementById("modal-detalle-subtitulo");
  var chip = document.getElementById("modal-detalle-estado");
  var cuerpo = document.getElementById("modal-detalle-cuerpo");
  var acciones = document.getElementById("modal-detalle-acciones");

  var VACIO = "—";

  function hay(valor) { return valor && valor !== VACIO; }

  function nodo(etiqueta, clases, texto) {
    var e = document.createElement(etiqueta);
    e.className = clases;
    if (texto !== undefined) { e.textContent = texto; }
    return e;
  }

  // El color dice el estado de un vistazo, sin tener que leerlo
  function color(estado) {
    var e = (estado || "").toLowerCase();
    if (e.indexOf("ejecu") >= 0 || e.indexOf("aprob") >= 0 || e.indexOf("seleccion") >= 0) { return "#16a34a"; }
    if (e.indexOf("cancel") >= 0 || e.indexOf("suspend") >= 0 || e.indexOf("cedid") >= 0) { return "#d97706"; }
    if (e.indexOf("termin") >= 0 || e.indexOf("cerrad") >= 0) { return "#2563eb"; }
    return "#6b7280";
  }

  function insignia(estado) {
    if (!hay(estado)) { return null; }
    var tono = color(estado);
    var span = nodo("span", "inline-block text-xs px-2 py-1 rounded-default border whitespace-nowrap", estado);
    span.style.color = tono;
    span.style.borderColor = tono;
    return span;
  }

  // Seccion con titulo tenue y una linea de separacion arriba
  function seccion(nombre) {
    var caja = nodo("div", "");
    if (nombre) {
      caja.appendChild(nodo("div", "text-xs text-base-500 uppercase tracking-wider mb-3", nombre));
    }
    return caja;
  }

  // La unidad de todo el modal: un dato por celda, con su etiqueta encima
  function celda(etiqueta, valor, clases) {
    var caja = nodo("div", "celda " + (clases || ""));
    caja.appendChild(nodo("div", "etiqueta text-base-500", etiqueta));
    caja.appendChild(nodo("div", "dato text-sm text-base-900 dark:text-base-100 break-words", valor));
    return caja;
  }

  // Fechas en fila, en el orden en que ocurren
  function tiempos(items) {
    var presentes = items.filter(function (i) { return hay(i[1]); });
    if (!presentes.length) { return null; }
    var fila = nodo("div", "flex flex-wrap items-center gap-2");
    presentes.forEach(function (item) {
      var caja = celda(item[0], item[1]);
      caja.lastChild.className += " font-mono whitespace-nowrap";
      fila.appendChild(caja);
    });
    return fila;
  }

  // Pares etiqueta/valor en dos columnas; los identificadores van en monoespaciada
  function campos(items) {
    var presentes = items.filter(function (i) { return hay(i[1]); });
    if (!presentes.length) { return null; }
    var grid = nodo("div", "grid grid-cols-1 gap-2 sm:grid-cols-2");
    presentes.forEach(function (item) {
      var caja = celda(item[0], item[1]);
      if (item[2]) { caja.lastChild.className += " font-mono"; }
      grid.appendChild(caja);
    });
    return grid;
  }

  function parrafo(nombre, texto) {
    if (!hay(texto)) { return null; }
    var caja = celda(nombre, texto);
    caja.lastChild.style.lineHeight = "1.6";
    return caja;
  }

  function separador() {
    return nodo("div", "border-t dark:border-base-800");
  }

  function enlace(texto, url, principal) {
    var a = document.createElement("a");
    a.href = url;
    a.className = "font-medium px-3 py-2 rounded-default text-sm border " +
                  (principal ? "text-primary-600 border-primary-600"
                             : "text-base-700 dark:text-base-300 dark:border-base-700");
    a.textContent = texto;
    if (principal) { a.target = "_blank"; a.rel = "noopener"; }
    return a;
  }

  // Una franja de cifras: la primera destacada, y las fechas a continuacion
  function cabecera(destacado, otros, fechas) {
    var fila = nodo("div", "flex flex-wrap items-stretch gap-2");
    var monto = celda(destacado[0], destacado[1] || VACIO, "destacada");
    monto.lastChild.className += " font-mono font-semibold text-xl whitespace-nowrap";
    fila.appendChild(monto);
    otros.filter(function (o) { return hay(o[1]); }).forEach(function (o) {
      var caja = celda(o[0], o[1]);
      caja.lastChild.className += " font-mono whitespace-nowrap";
      fila.appendChild(caja);
    });
    var plazo = tiempos(fechas);
    if (plazo) { fila.appendChild(plazo); }
    return fila;
  }

  // El contrato de SECOP II, con su proceso de contratacion
  function detalleSecop(d) {
    var partes = [];
    var esContrato = hay(d.contratoId);
    if (esContrato) {
      partes.push(cabecera(["Valor del contrato", d.contratoValor], [],
                           [["Firma", d.contratoFirma], ["Inicio", d.contratoInicio],
                            ["Fin", d.contratoFin]]));
      partes.push(parrafo("Objeto del contrato", d.contratoObjeto));
      // La descripcion del proceso suele ser el mismo texto del objeto: solo se
      // muestra cuando aporta algo distinto
      if (d.contratoDescripcion !== d.contratoObjeto) {
        partes.push(parrafo("Descripcion del proceso", d.contratoDescripcion));
      }
      partes.push(separador());
    }
    var proceso = seccion("Proceso de contratacion");
    var datos = campos([["ID del proceso", d.procesoId, true],
                        ["ID del portafolio", d.procesoPortafolio, true],
                        ["Estado del procedimiento", d.procesoEstado],
                        ["ID del contrato", esContrato ? d.contratoId : "", true]]);
    if (datos) { proceso.appendChild(datos); }
    var publicacion = tiempos([["Publicacion", d.procesoPublicacion],
                               ["Ultima publicacion", d.procesoUltima],
                               ["Recepcion de respuestas", d.procesoRecepcion],
                               ["Apertura de respuestas", d.procesoApertura],
                               ["Apertura efectiva", d.procesoEfectiva]]);
    if (publicacion) {
      publicacion.classList.add("mt-2");
      proceso.appendChild(publicacion);
    }
    partes.push(proceso);
    return partes;
  }

  // El calendario de pagos del contrato: cada acta con su fecha y su valor
  function calendarioDelContrato(d) {
    var actas = JSON.parse(d.siifwebActasDetalle || "[]");
    var caja = seccion("Calendario de pagos (" + actas.length + ")");
    if (!actas.length) {
      caja.appendChild(nodo("div", "text-sm text-base-500", "Sin actas de pago registradas."));
      return caja;
    }
    var envoltura = nodo("div", "lineas");
    var tabla = nodo("table", "");
    var cabeza = nodo("tr", "");
    [["Fecha de pago", ""], ["Acta", ""], ["Tipo", ""], ["Concepto", ""],
     ["Valor", "num"]].forEach(function (c) { cabeza.appendChild(nodo("th", c[1], c[0])); });
    tabla.appendChild(nodo("thead", "")).appendChild(cabeza);
    var cuerpoTabla = tabla.appendChild(nodo("tbody", ""));
    actas.forEach(function (a) {
      var fila = nodo("tr", "");
      fila.appendChild(nodo("td", "fecha", a.fecha));
      fila.appendChild(nodo("td", "codigo", a.acta));
      fila.appendChild(nodo("td", "", a.tipo));
      fila.appendChild(nodo("td", "concepto", a.concepto));
      fila.appendChild(nodo("td", "num", a.valor));
      cuerpoTabla.appendChild(fila);
    });
    if (actas.length > 1) {
      var total = nodo("tr", "");
      total.appendChild(nodo("td", "", "Total"));
      ["", "", ""].forEach(function () { total.appendChild(nodo("td", "", "")); });
      total.appendChild(nodo("td", "num", (d.siifwebPagado || "").replace("$", "")));
      tabla.appendChild(nodo("tfoot", "")).appendChild(total);
    }
    envoltura.appendChild(tabla);
    caja.appendChild(envoltura);
    return caja;
  }

  // El contrato del historial de orden de gasto (SIIFWEB)
  function detalleSiifweb(d) {
    return [
      cabecera(["Valor del contrato", d.siifwebValor],
               [["Pagado", d.siifwebPagado], ["Actas de pago", d.siifwebActas]],
               [["Firma", d.siifwebFirma], ["Inicio", d.siifwebInicio], ["Fin", d.siifwebFin]]),
      parrafo("Descripcion", d.siifwebDescripcion),
      separador(),
      (function () {
        var caja = seccion("Datos del contrato");
        var datos = campos([["Tipo de contrato", d.siifwebTipo],
                            ["Numero", d.siifwebNumero, true],
                            ["Contratista", d.siifwebContratista],
                            ["Interventor", d.siifwebInterventor],
                            ["Dependencia", d.siifwebDependencia]]);
        if (datos) { caja.appendChild(datos); }
        return caja;
      })(),
      separador(),
      calendarioDelContrato(d),
    ];
  }

  // La reserva, con el CDP de origen, el rubro y la fuente de cada una de sus lineas
  function detalleReserva(d) {
    var lineas = JSON.parse(d.reservaLineas || "[]");
    var caja = seccion("CDP de origen, rubro y fuente (" + lineas.length + ")");
    var envoltura = nodo("div", "lineas");
    var tabla = nodo("table", "");
    var cabeza = nodo("tr", "");
    [["CDP de origen", ""], ["Rubro", ""], ["Fuente", ""], ["Valor definitivo", "num"],
     ["Obligaciones", "num"], ["Pagos", "num"], ["Saldo", "num"]].forEach(function (c) {
      cabeza.appendChild(nodo("th", c[1], c[0]));
    });
    tabla.appendChild(nodo("thead", "")).appendChild(cabeza);
    var cuerpoTabla = tabla.appendChild(nodo("tbody", ""));
    lineas.forEach(function (l) {
      var fila = nodo("tr", "");
      fila.appendChild(nodo("td", "codigo", l.cdp));
      // El codigo del rubro arriba y su nombre debajo, en pequeno
      var rubro = nodo("td", "");
      rubro.appendChild(nodo("div", "codigo", l.rubro));
      rubro.appendChild(nodo("div", "nombre", l.rubro_nombre));
      fila.appendChild(rubro);
      fila.appendChild(nodo("td", "", l.fuente));
      [l.definitivo, l.obligado, l.pagado, l.saldo].forEach(function (v) {
        fila.appendChild(nodo("td", "num", v));
      });
      cuerpoTabla.appendChild(fila);
    });
    // Con varias lineas, su total: es lo mismo que muestra la cabecera del modal
    if (lineas.length > 1) {
      var total = nodo("tr", "");
      total.appendChild(nodo("td", "", "Total"));
      total.appendChild(nodo("td", "", ""));
      total.appendChild(nodo("td", "", ""));
      [d.reservaDefinitivo, d.reservaObligado, d.reservaPagado, d.reservaSaldo].forEach(function (v) {
        total.appendChild(nodo("td", "num", (v || "").replace("$", "")));
      });
      tabla.appendChild(nodo("tfoot", "")).appendChild(total);
    }
    envoltura.appendChild(tabla);
    caja.appendChild(envoltura);
    return [
      cabecera(["Valor reserva definitivo", d.reservaDefinitivo],
               [["Obligaciones", d.reservaObligado], ["Pagos", d.reservaPagado],
                ["Saldo reserva", d.reservaSaldo]],
               [["Fecha de la reserva", d.reservaFecha]]),
      parrafo("Objeto", d.reservaObjeto),
      campos([["Acto administrativo", d.reservaActo]]),
      separador(),
      caja,
    ];
  }

  var ORIGEN = {siifweb: "Contrato de SIIFWEB", reserva: "Reserva"};

  function abrir(boton) {
    var d = boton.dataset;
    var esSiifweb = d.tipo === "siifweb";
    var esReserva = d.tipo === "reserva";

    fuente.textContent = ORIGEN[d.tipo] || "Contratacion SECOP II";
    titulo.textContent = d.titulo || "";
    subtitulo.textContent = (esReserva ? d.reservaBeneficiario
                             : esSiifweb ? d.siifwebContratista : d.contratoProveedor) || "";
    chip.innerHTML = "";
    var marca = insignia(esSiifweb || esReserva ? "" : (hay(d.contratoId) ? d.contratoEstado : d.procesoEstado));
    if (marca) { chip.appendChild(marca); }

    // La reserva trae una tabla de siete columnas: el panel se abre mas ancho,
    // y el contrato de SIIFWEB, la de su calendario de pagos
    document.getElementById("modal-detalle-panel").style.maxWidth =
      esReserva || esSiifweb ? "68rem" : "52rem";
    // El panel se centra en el area de contenido, no en toda la ventana: centrado en
    // la ventana, el de 68rem queda pegado al menu lateral. Con el menu oculto
    // (pantalla angosta o menu plegado) el margen es el de siempre
    var menu = document.getElementById("nav-sidebar");
    var borde = menu ? menu.getBoundingClientRect() : null;
    modal.style.paddingLeft = borde && borde.width > 0 && borde.right > 0
      ? (borde.right + 16) + "px" : "";
    cuerpo.innerHTML = "";
    acciones.innerHTML = "";
    (esReserva ? detalleReserva(d) : esSiifweb ? detalleSiifweb(d) : detalleSecop(d)).forEach(function (parte) {
      if (parte) { cuerpo.appendChild(parte); }
    });

    if (hay(d.urlSecop)) { acciones.appendChild(enlace("Ver el proceso en SECOP II", d.urlSecop, true)); }
    if (hay(d.urlAdmin)) { acciones.appendChild(enlace(esReserva ? "Abrir la reserva" : "Abrir el contrato", d.urlAdmin)); }
    if (hay(d.urlProcesoAdmin)) { acciones.appendChild(enlace("Abrir el proceso", d.urlProcesoAdmin)); }

    modal.classList.remove("hidden");
    modal.classList.add("flex");
  }

  function cerrar() {
    modal.classList.add("hidden");
    modal.classList.remove("flex");
  }

  document.addEventListener("click", function (evento) {
    var boton = evento.target.closest("[data-detalle]");
    if (boton) { evento.preventDefault(); abrir(boton); return; }
    if (evento.target.closest("[data-cerrar-detalle]")) { cerrar(); }
  });
  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape") { cerrar(); }
  });
})();

// Las ventanas de descripciones del producto (Ficha PIIP) se cierran al hacer clic fuera
document.querySelectorAll("dialog.desc-modal").forEach(function (d) {
  d.addEventListener("click", function (e) { if (e.target === d) { d.close(); } });
});
