// Formulario de compra: búsqueda de productos y líneas dinámicas.
(function () {
  'use strict';
  var entrada = document.getElementById('buscar-producto');
  var lista = document.getElementById('resultados');
  var cuerpo = document.querySelector('#lineas tbody');
  var subtotal = document.getElementById('subtotal');
  if (!entrada) { return; }
  var temporizador = null;

  function texto(valor) { var d = document.createElement('span'); d.textContent = valor; return d.innerHTML; }
  function numero(valor) { var n = parseFloat(String(valor).replace(',', '.')); return isNaN(n) ? 0 : n; }

  function recalcular() {
    var total = 0;
    cuerpo.querySelectorAll('tr').forEach(function (fila) {
      var t = numero(fila.querySelector('[name="cantidad[]"]').value) * numero(fila.querySelector('[name="costo_unitario[]"]').value);
      fila.querySelector('.total').textContent = '$' + t.toFixed(2);
      total += t;
    });
    subtotal.textContent = '$' + total.toFixed(2);
  }

  function agregar(p) {
    var fila = document.createElement('tr');
    var lote = p.controla_lote ? '<input name="lote[]" class="form-control form-control-sm" maxlength="40" required>' :
      '<input type="hidden" name="lote[]" value=""><span class="text-muted small">—</span>';
    var vence = p.controla_lote ? '<input name="vencimiento[]" type="date" class="form-control form-control-sm"' + (p.controla_vencimiento ? ' required' : '') + '>' :
      '<input type="hidden" name="vencimiento[]" value=""><span class="text-muted small">—</span>';
    fila.innerHTML = '<td><input type="hidden" name="presentacion_id[]" value="' + p.id + '">' + texto(p.descripcion) +
      '<div class="small text-muted">' + texto(p.sku) + ' · ' + texto(p.factor) + ' ' + texto(p.unidad) + '</div></td>' +
      '<td><input name="cantidad[]" inputmode="decimal" class="form-control form-control-sm" value="1" required></td>' +
      '<td><input name="costo_unitario[]" inputmode="decimal" class="form-control form-control-sm" value="' + texto(numero(p.costo_presentacion).toFixed(4)) + '" required></td>' +
      '<td>' + lote + '</td><td>' + vence + '</td><td class="text-end total">$0.00</td>' +
      '<td><button type="button" class="btn btn-sm btn-outline-danger quitar" aria-label="Quitar"><i class="bi bi-x"></i></button></td>';
    cuerpo.appendChild(fila);
    recalcular();
    fila.querySelector('[name="cantidad[]"]').focus();
  }

  function buscar() {
    var q = entrada.value.trim();
    if (!q) { lista.innerHTML = ''; return; }
    fetch(entrada.dataset.url + '?q=' + encodeURIComponent(q), {headers: {'Accept': 'application/json'}})
      .then(function (r) { return r.json(); })
      .then(function (datos) {
        lista.innerHTML = '';
        datos.forEach(function (p) {
          var b = document.createElement('button');
          b.type = 'button';
          b.className = 'list-group-item list-group-item-action';
          b.innerHTML = texto(p.descripcion) + ' <span class="small text-muted">' + texto(p.sku) + '</span>';
          b.addEventListener('click', function () { agregar(p); lista.innerHTML = ''; entrada.value = ''; entrada.focus(); });
          lista.appendChild(b);
        });
        if (datos.length === 1 && (datos[0].sku.toLowerCase() === q.toLowerCase())) { lista.firstChild.click(); }
      });
  }

  entrada.addEventListener('input', function () { clearTimeout(temporizador); temporizador = setTimeout(buscar, 250); });
  entrada.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { e.preventDefault(); var primero = lista.querySelector('button'); if (primero) { primero.click(); } }
  });
  cuerpo.addEventListener('input', recalcular);
  cuerpo.addEventListener('click', function (e) {
    var boton = e.target.closest('.quitar');
    if (boton) { boton.closest('tr').remove(); recalcular(); }
  });
})();
