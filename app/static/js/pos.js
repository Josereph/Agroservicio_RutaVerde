// Punto de venta: carrito, cobro y envío de la venta (JSON) con clave de idempotencia.
// Los importes se calculan en centavos enteros con el mismo redondeo que el servidor (mitad hacia arriba).
// El precio de cada línea (normal, mayorista o especial, con el descuento del cliente) lo cotiza el
// servidor; mientras una línea no tenga su cotización al día, «Cobrar» queda deshabilitado.
(function () {
  'use strict';
  var raiz = document.getElementById('pos');
  if (!raiz) { return; }
  var $ = function (id) { return document.getElementById(id); };
  var buscar = $('pos-buscar'), resultados = $('pos-resultados'), cuerpo = document.querySelector('#pos-lineas tbody');
  var puedeDescontar = raiz.dataset.descontar === '1';
  var csrf = document.querySelector('meta[name="csrf-token"]').content;
  var ALMACEN = 'rv-pos-carrito', ALMACEN_CLIENTE = 'rv-pos-cliente';
  var lineas = [], clave = nuevaClave(), enviando = false, temporizador = null;
  var cliente = null, versionCotizacion = 0, cotizando = false, temporizadorCotizar = null, temporizadorClientes = null;
  var TARIFAS = {mayoreo: 'Mayoreo', especial: 'Especial'};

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
  function cotizada(l) { return !!(l.q && l.q.cantidad === String(l.cantidad)); }
  function precioLinea(l) { return cotizada(l) ? l.q.precio : l.p.precio; }
  function descuentoCliente(l) { return cotizada(l) ? centavos(l.q.descuento_cliente) : 0; }
  function totalLinea(l) {
    var bruto = Math.floor((milesimas(l.cantidad) * centavos(precioLinea(l)) + 500) / 1000);
    return Math.max(bruto - descuentoCliente(l) - centavos(l.descuento), 0);
  }
  function guardar() {
    try {
      localStorage.setItem(ALMACEN, JSON.stringify(lineas));
      localStorage.setItem(ALMACEN_CLIENTE, JSON.stringify(cliente));
    } catch (e) { /* sin almacenamiento */ }
  }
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
    var pendiente = cotizando || lineas.some(function (l) { return !cotizada(l); });
    $('pos-cobrar').disabled = !lineas.length || falta > 0 || otros > t.total || enviando || pendiente;
    $('pos-vacio').style.display = lineas.length ? 'none' : '';
    lineas.forEach(function (l, i) {
      var fila = cuerpo.querySelector('tr[data-i="' + i + '"]');
      if (!fila) { return; }
      fila.querySelector('.total').textContent = dinero(totalLinea(l));
      var tarifa = cotizada(l) && TARIFAS[l.q.tarifa] ? ' <span class="badge text-bg-info">' + TARIFAS[l.q.tarifa] + '</span>' : '';
      var dc = descuentoCliente(l);
      fila.querySelector('.precio').innerHTML = dinero(centavos(precioLinea(l))) + tarifa +
        (dc ? '<div class="small text-success">−' + dinero(dc) + ' cliente</div>' : '');
    });
    guardar();
  }

  function cotizar() {
    clearTimeout(temporizadorCotizar);
    var version = ++versionCotizacion;
    if (!lineas.length) { cotizando = false; recalcular(); return; }
    var enviadas = lineas.map(function (l) { return String(l.cantidad); });
    cotizando = true; recalcular();
    fetch(raiz.dataset.cotizar, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf, 'Accept': 'application/json'},
                                 body: JSON.stringify({cliente_id: cliente ? cliente.id : null,
                                                       lineas: lineas.map(function (l, i) { return {presentacion_id: l.p.id, cantidad: enviadas[i]}; })})})
      .then(function (r) { if (!r.ok) { throw new Error(r.status); } return r.json(); })
      .then(function (d) {
        if (version !== versionCotizacion) { return; }          // llegó tarde: hay una cotización más nueva
        lineas.forEach(function (l, i) {
          var q = d.lineas[i];
          l.q = q ? {precio: q.precio, tarifa: q.tarifa, descuento_cliente: q.descuento_cliente, cantidad: enviadas[i]} : null;
        });
        cotizando = false; recalcular();
      })
      .catch(function () {
        if (version !== versionCotizacion) { return; }
        cotizando = false; recalcular();
        mensaje('No se pudieron calcular los precios. Revisa la conexión y vuelve a cambiar la cantidad.', 'warning');
      });
  }
  function cotizarPronto() { clearTimeout(temporizadorCotizar); temporizadorCotizar = setTimeout(cotizar, 250); }

  function mostrarCliente() {
    var elegido = $('pos-cliente-elegido');
    if (cliente) {
      var extra = (cliente.mayorista ? ' <span class="badge text-bg-primary">Mayorista</span>' : '') +
        (parseFloat(cliente.descuento) > 0 ? ' <span class="badge text-bg-success">−' + texto(cliente.descuento) + ' %</span>' : '');
      $('pos-cliente-texto').innerHTML = '<i class="bi bi-person-check"></i> <strong>' + texto(cliente.nombre) + '</strong>' +
        (cliente.documento ? ' <span class="small">' + texto(cliente.documento) + '</span>' : '') + extra;
      elegido.style.display = 'flex'; $('pos-cliente-libre').style.display = 'none';
    } else {
      elegido.style.display = 'none'; $('pos-cliente-libre').style.display = '';
    }
  }
  function elegirCliente(c) {
    cliente = c; $('pos-clientes').innerHTML = ''; $('pos-cliente-buscar').value = '';
    mostrarCliente(); cotizar();
  }
  function buscarClientes() {
    var q = $('pos-cliente-buscar').value.trim(), lista = $('pos-clientes');
    if (q.length < 2) { lista.innerHTML = ''; return; }
    fetch(raiz.dataset.clientes + '?q=' + encodeURIComponent(q), {headers: {'Accept': 'application/json'}})
      .then(function (r) { return r.json(); })
      .then(function (datos) {
        if (q !== $('pos-cliente-buscar').value.trim()) { return; }
        lista.innerHTML = datos.length ? '' : '<div class="list-group-item small text-muted">Ningún cliente coincide.</div>';
        datos.forEach(function (c) {
          var b = document.createElement('button');
          b.type = 'button'; b.className = 'list-group-item list-group-item-action small';
          b.innerHTML = '<strong>' + texto(c.nombre) + '</strong>' + (c.documento ? ' · ' + texto(c.documento) : '') +
            (c.mayorista ? ' <span class="badge text-bg-primary">Mayorista</span>' : '') +
            (parseFloat(c.descuento) > 0 ? ' <span class="badge text-bg-success">−' + texto(c.descuento) + ' %</span>' : '');
          b.addEventListener('click', function () { elegirCliente(c); });
          lista.appendChild(b);
        });
      })
      .catch(function () { lista.innerHTML = ''; });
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
        '<td class="text-end precio"></td>' +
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
    pintar(); cotizar();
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
    lineas = []; cliente = null; mostrarCliente(); ['pago-efectivo', 'pago-tarjeta', 'ref-tarjeta', 'pago-transferencia', 'ref-transferencia', 'pos-cliente', 'pos-documento']
      .forEach(function (id) { $(id).value = ''; });
    pintar(); cotizar(); buscar.focus();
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
      cliente: cliente ? {cliente_id: cliente.id} : {cliente_nombre: $('pos-cliente').value, cliente_documento: $('pos-documento').value},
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
    if (e.target.classList.contains('cantidad')) { lineas[i].cantidad = e.target.value; cotizarPronto(); }
    if (e.target.classList.contains('descuento')) { lineas[i].descuento = e.target.value; }
    recalcular();
  });
  cuerpo.addEventListener('click', function (e) {
    var b = e.target.closest('.quitar');
    if (b) { lineas.splice(Number(b.closest('tr').dataset.i), 1); pintar(); cotizar(); }
  });
  $('pos-cliente-buscar').addEventListener('input', function () { clearTimeout(temporizadorClientes); temporizadorClientes = setTimeout(buscarClientes, 250); });
  $('pos-cliente-buscar').addEventListener('keydown', function (e) { if (e.key === 'Escape') { $('pos-clientes').innerHTML = ''; } });
  $('pos-cliente-quitar').addEventListener('click', function () { cliente = null; mostrarCliente(); cotizar(); $('pos-cliente-buscar').focus(); });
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
    cliente = JSON.parse(localStorage.getItem(ALMACEN_CLIENTE) || 'null');
  } catch (e) { lineas = []; cliente = null; }
  mostrarCliente();
  pintar();
  cotizar();
})();
