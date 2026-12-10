// Agroservicio Ruta Verde — comportamiento común de la interfaz.
(function () {
  'use strict';

  // Confirmación de operaciones críticas: <form data-confirmar="¿Seguro?"> o en el botón que envía.
  document.addEventListener('submit', function (evento) {
    var form = evento.target;
    var boton = evento.submitter;
    var mensaje = (boton && boton.getAttribute('data-confirmar')) || form.getAttribute('data-confirmar');
    if (mensaje && !window.confirm(mensaje)) {
      evento.preventDefault();
      return;
    }
    // Evita envíos duplicados (doble clic): deshabilita los botones tras el primer envío.
    if (form.dataset.enviado === '1') {
      evento.preventDefault();
      return;
    }
    if (form.method && form.method.toLowerCase() === 'post') {
      form.dataset.enviado = '1';
      form.querySelectorAll('button[type="submit"], button:not([type])').forEach(function (b) {
        b.disabled = true;
        b.dataset.textoOriginal = b.innerHTML;
        b.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> Procesando…';
      });
    }
  });

  // Si el usuario vuelve con el botón Atrás, reactivar los formularios.
  window.addEventListener('pageshow', function () {
    document.querySelectorAll('form[data-enviado="1"]').forEach(function (form) {
      form.dataset.enviado = '';
      form.querySelectorAll('button[disabled]').forEach(function (b) {
        b.disabled = false;
        if (b.dataset.textoOriginal) { b.innerHTML = b.dataset.textoOriginal; }
      });
    });
  });

  // Menú lateral: al cambiar de página conserva la posición del desplazamiento (antes volvía al inicio y
  // las últimas opciones quedaban fuera de la vista). Sin posición guardada, muestra el enlace activo.
  var menu = document.getElementById('rvSidebar');
  if (menu) {
    var CLAVE = 'rv-menu-scroll';
    var guardar = function () {
      try { sessionStorage.setItem(CLAVE, String(menu.scrollTop)); } catch (e) { /* almacenamiento no disponible */ }
    };
    var guardado = null;
    try { guardado = sessionStorage.getItem(CLAVE); } catch (e) { /* almacenamiento no disponible */ }
    if (guardado !== null) {
      menu.scrollTop = parseInt(guardado, 10) || 0;
    }
    var activo = menu.querySelector('.nav-link.active');
    if (activo) {
      var caja = menu.getBoundingClientRect();
      var enlace = activo.getBoundingClientRect();
      if (enlace.top < caja.top || enlace.bottom > caja.bottom) {
        menu.scrollTop += (enlace.top - caja.top) - (caja.height - enlace.height) / 2;
      }
    }
    menu.addEventListener('click', function (evento) {
      if (evento.target.closest('a')) { guardar(); }
    });
    window.addEventListener('pagehide', guardar);
  }
})();
