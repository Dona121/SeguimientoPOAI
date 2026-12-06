// La confirmacion antes de borrar, con la ventana del sistema y no con la del navegador (revision de codigo,
// 5/12/2026). Hasta entonces los formularios de borrar llamaban a confirm(): un cuadro distinto en cada
// navegador, con el nombre del sitio arriba y "Aceptar" en lugar de "Borrar".
//
// Un formulario con data-confirmar="¿Borrar ...?" pregunta antes de enviarse; data-confirmar-boton cambia
// el texto del boton (por defecto "Borrar"). Se carga en todas las paginas del admin (UNFOLD["SCRIPTS"]).
(function () {
  var ventana = null;
  var pendiente = null;

  function crear() {
    ventana = document.createElement("dialog");
    ventana.className = "confirmar";
    ventana.setAttribute("aria-labelledby", "confirmar-texto");
    ventana.innerHTML =
      '<p id="confirmar-texto" class="confirmar-texto"></p>' +
      '<div class="confirmar-botones">' +
      '<button type="button" class="confirmar-cancelar">Cancelar</button>' +
      '<button type="button" class="confirmar-si"></button>' +
      "</div>";
    document.body.appendChild(ventana);
    ventana.querySelector(".confirmar-cancelar").addEventListener("click", function () { ventana.close(); });
    ventana.querySelector(".confirmar-si").addEventListener("click", function () {
      var formulario = pendiente;
      ventana.close();
      // submit() no vuelve a disparar el evento: no pregunta otra vez
      if (formulario) { formulario.submit(); }
    });
    // Un clic en el fondo oscuro la cierra, como las demas ventanas; Esc la cierra el navegador
    ventana.addEventListener("click", function (evento) { if (evento.target === ventana) { ventana.close(); } });
    ventana.addEventListener("close", function () { pendiente = null; });
  }

  document.addEventListener("submit", function (evento) {
    var formulario = evento.target;
    if (!formulario.matches || !formulario.matches("form[data-confirmar]")) { return; }
    evento.preventDefault();
    if (!ventana) { crear(); }
    pendiente = formulario;
    ventana.querySelector(".confirmar-texto").textContent = formulario.dataset.confirmar;
    ventana.querySelector(".confirmar-si").textContent = formulario.dataset.confirmarBoton || "Borrar";
    ventana.showModal();
    ventana.querySelector(".confirmar-cancelar").focus();
  }, true);
})();
