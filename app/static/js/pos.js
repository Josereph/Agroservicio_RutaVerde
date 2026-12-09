// Punto de venta: carrito, cobro y envío de la venta (JSON) con clave de idempotencia.
// Los importes se calculan en centavos enteros con el mismo redondeo que el servidor (mitad hacia arriba).
(function () {
  'use strict';
  var raiz = document.getElementById('pos');
  if (!raiz) { return; }
  var $ = function (id) { return document.getElementById(id); };
  var buscar = $('pos-buscar'), resultados = $('pos-resultados'), cuerpo = document.querySelector('#pos-lineas tbody');
  var puedeDescontar = raiz.dataset.descontar === '1';
  var csrf = document.querySelector('meta[name="csrf-token"]').content;
  var ALMACEN = 'rv-pos-carrito';
  var lineas = [], clave = nuevaClave(), enviando = false, temporizador = null;

  function nuevaClave() {
    var a = new Uint8Array(16); (window.crypto || window.msCrypto).getRandomValues(a);
    return 'pos' + Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }
  function texto(v) { var s = document.createElement('span'); s.textContent = v == null ? '' : v; return s.innerHTML; }
  function centavos(v) {                     // "12.345" → 1235 (mitad hacia arriba)
    var n = parseFloat(String(v || '').replace(',', '.'));
    return isNaN(n) || n < 0 ? 0 : Math.round(n * 100 + 1e-7);
  }
  function milesimas(v) { var n = parseFloat(String(v || '').replace(',', '.')); return isNaN(n) || n < 0 ? 0 : Math.round(n * 1000); }
  function dinero(c) { return '$' + (c / 100).toFixed(2); }
  function totalLinea(l) {
    var bruto = Math.floor((milesimas(l.cantidad) * centavos(l.p.precio) + 500) / 1000);
    return Math.max(bruto - centavos(l.descuento), 0);
  }
  function guardar() { try { localStorage.setItem(ALMACEN, JSON.stringify(lineas)); } catch (e) { /* sin almacenamiento */ } }
  function mensaje(html, tipo) {
    $('pos-mensaje').innerHTML = html ? '<div class="alert alert-' + tipo + ' py-2">' + html + '</div>' : '';
  }

  function totales() {
    var gravado = 0, total = 0, articulos = 0;
    lineas.forEach(function (l) { var t = totalLinea(l); total += t; if (l.p.impuesto === 'gravado') { gravado += t; } articulos += milesimas(l.cantidad) / 1000; });
    var iva = gravado - Math.floor(gravado * 100 / 113 + 0.5);
    return {total: total, iva: iva, articulos: articulos};
  }

  function pagos() {
    return {efectivo: centavos($('pago-efectivo').value), tarjeta: centavos($('pago-tarjeta').value),
            transferencia: centavos($('pago-transferencia').value)};
  }

  function recalcular() {
    var t = totales(), p = pagos();
    $('pos-total').textContent = dinero(t.total);
    $('pos-iva').textContent = dinero(t.iva);
    $('pos-articulos').textContent = String(Math.round(t.articulos * 1000) / 1000);
    var otros = p.tarjeta + p.transferencia, falta = t.total - otros - p.efectivo;
    if (falta > 0) {
      $('pos-cambio-etiqueta').textContent = 'Falta'; $('pos-cambio').textContent = dinero(falta);
      $('pos-cambio').className = 'fs-3 fw-bold text-danger';
    } else {
      $('pos-cambio-etiqueta').textContent = 'Cambio'; $('pos-cambio').textContent = dinero(otros > t.total ? 0 : -falta);
      $('pos-cambio').className = 'fs-3 fw-bold text-success';
    }
    $('pos-cobrar').disabled = !lineas.length || falta > 0 || otros > t.total || enviando;
    $('pos-vacio').style.display = lineas.length ? 'none' : '';
    lineas.forEach(function (l, i) {
      var celda = cuerpo.querySelector('tr[data-i="' + i + '"] .total');
      if (celda) { celda.textContent = dinero(totalLinea(l)); }
    });
    guardar();
  }

  function pintar() {
    cuerpo.innerHTML = '';
    lineas.forEach(function (l, i) {
      var fila = document.createElement('tr');
      fila.dataset.i = i;
      var aviso = parseFloat(l.p.existencia) < milesimas(l.cantidad) / 1000 ?
        ' <span class="badge text-bg-warning" title="Existencia en esta bodega">hay ' + texto(l.p.existencia) + '</span>' : '';
      fila.innerHTML = '<td>' + texto(l.p.descripcion) + aviso + '<div class="small text-muted">' + texto(l.p.sku) +
        (l.p.impuesto === 'exento' ? ' · exento' : '') + '</div></td>' +
        '<td class="text-end">' + dinero(centavos(l.p.precio)) + '</td>' +
        '<td><input class="form-control form-control-sm cantidad" inputmode="decimal" value="' + texto(l.cantidad) + '" aria-label="Cantidad"></td>' +
        (puedeDescontar ? '<td><input class="form-control form-control-sm descuento" inputmode="decimal" value="' + texto(l.descuento || '') + '" placeholder="0.00" aria-label="Descuento"></td>' : '') +
        '<td class="text-end total fw-bold"></td>' +
        '<td><button type="button" class="btn btn-sm btn-outline-danger quitar" aria-label="Quitar"><i class="bi bi-x-lg"></i></button></td>';
      cuerpo.appendChild(fila);
    });
    recalcular();
  }

  function agregar(p) {
    var existente = lineas.filter(function (l) { return l.p.id === p.id; })[0];
    if (existente) { existente.cantidad = String(milesimas(existente.cantidad) / 1000 + 1); } else { lineas.push({p: p, cantidad: '1', descuento: ''}); }
    pintar();
    resultados.innerHTML = ''; buscar.value = ''; buscar.focus();
  }

  function consultar(alPresionarEnter) {
    var q = buscar.value.trim();
    if (!q) { resultados.innerHTML = ''; return; }
    fetch(raiz.dataset.buscar + '?q=' + encodeURIComponent(q), {headers: {'Accept': 'application/json'}})
      .then(function (r) { return r.json(); })
      .then(function (datos) {
        if (q !== buscar.value.trim()) { return; }
        var exacto = datos.length === 1 || datos.filter(function (p) { return p.sku.toLowerCase() === q.toLowerCase(); }).length === datos.length;
        if (alPresionarEnter && datos.length && exacto) { agregar(datos[0]); return; }
        resultados.innerHTML = datos.length ? '' : '<div class="list-group-item text-muted">Sin resultados para «' + texto(q) + '».</div>';
        datos.forEach(function (p) {
          var b = document.createElement('button');
          b.type = 'button'; b.className = 'list-group-item list-group-item-action d-flex justify-content-between';
          b.innerHTML = '<span>' + texto(p.descripcion) + ' <span class="small text-muted">' + texto(p.sku) + '</span></span>' +
            '<span><span class="badge ' + (parseFloat(p.existencia) > 0 ? 'text-bg-light' : 'text-bg-danger') + '">' + texto(p.existencia) +
            '</span> <strong>' + dinero(centavos(p.precio)) + '</strong></span>';
          b.addEventListener('click', function () { agregar(p); });
          resultados.appendChild(b);
        });
      })
      .catch(function () { mensaje('No se pudo buscar. Revisa la conexión con el servidor.', 'danger'); });
  }

  function limpiar() {
    lineas = []; ['pago-efectivo', 'pago-tarjeta', 'ref-tarjeta', 'pago-transferencia', 'ref-transferencia', 'pos-cliente', 'pos-documento']
      .forEach(function (id) { $(id).value = ''; });
    pintar(); buscar.focus();
  }

  function imprimir(url) {
    var marco = document.getElementById('pos-impresion');
    if (marco) { marco.remove(); }
    marco = document.createElement('iframe');
    marco.id = 'pos-impresion'; marco.style.cssText = 'position:absolute;width:0;height:0;border:0;';
    marco.src = url;
    document.body.appendChild(marco);
  }

  function cobrar() {
    if ($('pos-cobrar').disabled || enviando) { return; }
    var p = pagos();
    var datos = {
      clave: clave,
      cliente: {cliente_nombre: $('pos-cliente').value, cliente_documento: $('pos-documento').value},
      lineas: lineas.map(function (l) { return {presentacion_id: l.p.id, cantidad: l.cantidad, descuento: l.descuento || '0'}; }),
      pagos: [{forma: 'efectivo', monto: (p.efectivo / 100).toFixed(2)},
              {forma: 'tarjeta', monto: (p.tarjeta / 100).toFixed(2), referencia: $('ref-tarjeta').value},
              {forma: 'transferencia', monto: (p.transferencia / 100).toFixed(2), referencia: $('ref-transferencia').value}]
    };
    enviando = true; recalcular();
    fetch(raiz.dataset.vender, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf, 'Accept': 'application/json'},
                                body: JSON.stringify(datos)})
      .then(function (r) { return r.json().then(function (j) { return {estado: r.status, datos: j}; }); })
      .then(function (r) {
        enviando = false;
        if (!r.datos.ok) { mensaje(texto(r.datos.error || 'No se pudo registrar la venta.'), 'danger'); recalcular(); return; }
        var d = r.datos;
        mensaje('Venta <strong>' + texto(d.codigo) + '</strong> registrada por ' + dinero(centavos(d.total)) +
                '. <span class="fs-5">Cambio: <strong>' + dinero(centavos(d.cambio)) + '</strong></span>' +
                ' · <a href="' + d.ticket + '" target="_blank">ticket</a> · <a href="' + d.carta + '" target="_blank">hoja carta</a>' +
                (d.entrega ? ' · <a href="' + d.entrega + '" class="btn btn-sm btn-primary ms-2"><i class="bi bi-truck"></i> Programar entrega</a>' : ''), 'success');
        var formato = $('pos-formato').value;
        if (formato) { imprimir(formato === 'carta' ? d.carta : d.ticket); }
        clave = nuevaClave();
        limpiar();
      })
      .catch(function () {
        // La misma clave se reutiliza al reintentar: si la venta sí se guardó, no se duplica.
        enviando = false; recalcular();
        mensaje('Sin respuesta del servidor. Vuelve a presionar «Cobrar»: la venta no se duplicará.', 'warning');
      });
  }

  buscar.addEventListener('input', function () { clearTimeout(temporizador); temporizador = setTimeout(function () { consultar(false); }, 200); });
  buscar.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { e.preventDefault(); clearTimeout(temporizador); consultar(true); }
    if (e.key === 'Escape') { resultados.innerHTML = ''; }
  });
  cuerpo.addEventListener('input', function (e) {
    var i = e.target.closest('tr').dataset.i;
    if (e.target.classList.contains('cantidad')) { lineas[i].cantidad = e.target.value; }
    if (e.target.classList.contains('descuento')) { lineas[i].descuento = e.target.value; }
    recalcular();
  });
  cuerpo.addEventListener('click', function (e) {
    var b = e.target.closest('.quitar');
    if (b) { lineas.splice(Number(b.closest('tr').dataset.i), 1); pintar(); }
  });
  ['pago-efectivo', 'pago-tarjeta', 'pago-transferencia'].forEach(function (id) { $(id).addEventListener('input', recalcular); });
  $('pos-rapidos').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) { return; }
    var t = totales().total, p = pagos();
    $('pago-efectivo').value = b.dataset.exacto ? (Math.max(t - p.tarjeta - p.transferencia, 0) / 100).toFixed(2) : b.dataset.billete;
    recalcular();
  });
  $('pos-cobrar').addEventListener('click', cobrar);
  $('pos-limpiar').addEventListener('click', function () { if (!lineas.length || window.confirm('¿Vaciar la venta?')) { limpiar(); } });
  $('pos-formato').addEventListener('change', function () { try { localStorage.setItem('rv-pos-formato', this.value); } catch (e) { /* */ } });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'F2') { e.preventDefault(); buscar.focus(); buscar.select(); }
    if (e.key === 'F9') { e.preventDefault(); cobrar(); }
  });

  try {
    var formato = localStorage.getItem('rv-pos-formato');
    if (formato !== null) { $('pos-formato').value = formato; }
    lineas = JSON.parse(localStorage.getItem(ALMACEN) || '[]') || [];
  } catch (e) { lineas = []; }
  pintar();
})();
