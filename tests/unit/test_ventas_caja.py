"""H4 — Punto de venta, ventas de contado y turnos de caja."""
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import MovimientoInventario, PuntoVenta, TurnoCaja, UnidadMedida, Venta
from app.nucleo.errores import OperacionDuplicada, ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import caja, existencias, ventas
from app.services import productos as productos_svc
from tests.conftest import crear_usuario, login


def _caja() -> PuntoVenta:
    return PuntoVenta.query.order_by(PuntoVenta.id).first()


def _producto(nombre='Urea 46%', precio='45.20', impuesto='gravado', existencia='500', lote=False):
    datos = {'nombre': nombre, 'tipo': 'fertilizante', 'impuesto': impuesto, 'controla_lote': lote,
             'unidad_base_id': UnidadMedida.query.filter_by(codigo='lb').one().id}
    with unidad_de_trabajo():
        producto = productos_svc.crear(datos, {'nombre': 'Saco 100 lb', 'factor': '100', 'precio': precio})
        libra = productos_svc.guardar_presentacion(producto, {'nombre': 'Libra', 'factor': '1', 'precio': '0.50'})
        if existencia and not lote:
            existencias.inventario_inicial(producto, _caja().bodega, existencia, '0.30', None)
    return producto, producto.presentacion_principal, libra


def _abrir(usuario, fondo='20.00'):
    with unidad_de_trabajo():
        return caja.abrir(_caja(), fondo, usuario)


def _vender(turno, usuario, lineas, pagos, clave=None, **cliente):
    with unidad_de_trabajo():
        return ventas.registrar(turno, cliente, lineas, pagos, usuario, clave)


# ------------------------------------------------------------------ ventas

def test_venta_descuenta_inventario_y_desglosa_iva(app, admin):
    urea, saco, libra = _producto()
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '2'},
                                   {'presentacion_id': libra.id, 'cantidad': '10'}],
                    [{'forma': 'efectivo', 'monto': '100'}])
    assert venta.codigo == 'C1-000001' and venta.numero == 1
    assert venta.total == Decimal('95.40') and venta.gravado == Decimal('95.40')
    assert venta.iva == Decimal('10.98')                               # 95.40 − 95.40/1.13 (84.42)
    assert (venta.recibido, venta.cambio) == (Decimal('100.00'), Decimal('4.60'))
    assert [(p.forma, p.monto) for p in venta.pagos] == [('efectivo', Decimal('95.40'))]
    assert existencias.disponible(urea) == Decimal('290')               # 500 − 200 − 10
    assert venta.costo_total == Decimal('63.00')                        # 210 lb × 0.30
    assert venta.lineas[0].precio_unitario == Decimal('45.20') and venta.lineas[0].costo_unitario == Decimal('0.3000')
    assert venta.cliente_nombre == 'Consumidor final'
    siguiente = _vender(turno, admin, [{'presentacion_id': libra.id, 'cantidad': '1'}],
                        [{'forma': 'efectivo', 'monto': '0.50'}])
    assert siguiente.codigo == 'C1-000002'


def test_exento_no_lleva_iva(app, admin):
    _, saco, _ = _producto('Semilla de maíz', precio='30.00', impuesto='exento')
    venta = _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '1'}],
                    [{'forma': 'tarjeta', 'monto': '30', 'referencia': '123456'}])
    assert venta.iva == 0 and venta.exento == Decimal('30.00') and venta.cambio == 0
    assert venta.pagos[0].referencia == '123456'


def test_no_hay_ventas_al_credito(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin)
    with pytest.raises(ReglaNegocioError, match='crédito'):
        _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '45'}])
    with pytest.raises(ReglaNegocioError, match='superan'):
        _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'tarjeta', 'monto': '50'}])
    with pytest.raises(ReglaNegocioError, match='Forma de pago'):
        _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'credito', 'monto': '45.20'}])
    assert Venta.query.count() == 0 and _caja().ultimo_numero == 0     # el correlativo no se consume


def test_pago_mixto(app, admin):
    _, saco, _ = _producto()
    venta = _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '1'}],
                    [{'forma': 'tarjeta', 'monto': '20'}, {'forma': 'efectivo', 'monto': '30'}])
    assert sorted((p.forma, p.monto) for p in venta.pagos) == [('efectivo', Decimal('25.20')),
                                                              ('tarjeta', Decimal('20.00'))]
    assert venta.cambio == Decimal('4.80')


def test_sin_existencia_no_se_vende(app, admin):
    _, saco, _ = _producto(existencia='150')
    with pytest.raises(ReglaNegocioError, match='insuficiente'):
        _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '2'}],
                [{'forma': 'efectivo', 'monto': '100'}])
    assert Venta.query.count() == 0


def test_descuento_requiere_permiso(app, admin):
    _, saco, _ = _producto()
    cajero = crear_usuario('cajero', rol='Cajero')
    with unidad_de_trabajo():
        turno = caja.abrir(_caja(), '0', cajero)
    with pytest.raises(ReglaNegocioError, match='permiso'):
        _vender(turno, cajero, [{'presentacion_id': saco.id, 'cantidad': '1', 'descuento': '5'}],
                [{'forma': 'efectivo', 'monto': '50'}])
    otro = PuntoVenta(sucursal_id=_caja().sucursal_id, bodega_id=_caja().bodega_id, nombre='Caja 2', prefijo='C2')
    db.session.add(otro)
    db.session.commit()
    with unidad_de_trabajo():
        turno_admin = caja.abrir(otro, '0', admin)
    venta = _vender(turno_admin, admin, [{'presentacion_id': saco.id, 'cantidad': '1', 'descuento': '5.20'}],
                    [{'forma': 'efectivo', 'monto': '40'}])
    assert venta.total == Decimal('40.00') and venta.descuento == Decimal('5.20') and venta.codigo == 'C2-000001'
    with pytest.raises(ReglaNegocioError, match='supera'):
        _vender(turno_admin, admin, [{'presentacion_id': saco.id, 'cantidad': '1', 'descuento': '50'}],
                [{'forma': 'efectivo', 'monto': '1'}])


def test_clave_repetida_no_duplica(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}],
                    [{'forma': 'efectivo', 'monto': '50'}], clave='pos0123456789abcdef')
    with pytest.raises(OperacionDuplicada):
        _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}],
                [{'forma': 'efectivo', 'monto': '50'}], clave='pos0123456789abcdef')
    assert ventas.por_clave('pos0123456789abcdef') == venta and Venta.query.count() == 1


def test_solo_el_cajero_del_turno_vende(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin)
    cajero = crear_usuario('cajero', rol='Cajero')
    with pytest.raises(ReglaNegocioError, match='Solo el cajero'):
        _vender(turno, cajero, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '50'}])
    with pytest.raises(ReglaNegocioError, match='Abre un turno'):
        _vender(None, cajero, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '50'}])


def test_anular_devuelve_mercaderia_al_mismo_lote(app, admin):
    from datetime import date, timedelta
    insecticida, frasco, _ = _producto('Cipermetrina', precio='9.00', lote=True)
    lote = existencias.obtener_lote(insecticida, 'L-1', date.today() + timedelta(days=90))
    with unidad_de_trabajo():
        existencias.inventario_inicial(insecticida, _caja().bodega, '1000', '0.05', admin, lote)
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': frasco.id, 'cantidad': '3'}],
                    [{'forma': 'efectivo', 'monto': '27'}])
    assert existencias.disponible(insecticida) == Decimal('700')
    with pytest.raises(ReglaNegocioError, match='motivo'):
        ventas.anular(venta, ' ', admin)
    with unidad_de_trabajo():
        ventas.anular(venta, 'Cliente se arrepintió', admin)
    assert venta.estado == 'anulada' and existencias.disponible(insecticida) == Decimal('1000')
    entrada = MovimientoInventario.query.filter_by(tipo='anulacion_venta').one()
    assert entrada.lote_id == lote.id and entrada.documento_id == venta.id
    with pytest.raises(ReglaNegocioError, match='ya está anulada'):
        ventas.anular(venta, 'otra vez', admin)
    assert caja.resumen(turno)['total_ventas'] == 0 and caja.resumen(turno)['anuladas'] == 1


def test_no_se_anula_con_turno_cerrado(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin, fondo='0')
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '45.20'}])
    with unidad_de_trabajo():
        caja.cerrar(turno, '45.20', '', admin)
    with pytest.raises(ReglaNegocioError, match='devolución'):
        ventas.anular(venta, 'tarde', admin)


# ------------------------------------------------------------------ caja

def test_un_turno_abierto_por_caja_y_por_cajero(app, admin):
    turno = _abrir(admin)
    with pytest.raises(ReglaNegocioError, match='Ya tienes'):
        _abrir(admin)
    cajero = crear_usuario('cajero', rol='Cajero')
    with pytest.raises(ReglaNegocioError, match='ya tiene un turno abierto'):
        _abrir(cajero)
    assert caja.cajas_disponibles() == []
    db.session.add(TurnoCaja(punto_venta_id=turno.punto_venta_id, usuario_id=cajero.id))
    with pytest.raises(IntegrityError):                                   # índice único parcial
        db.session.flush()


def test_arqueo_y_cierre(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin, fondo='20.00')
    _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '50'}])
    _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'tarjeta', 'monto': '45.20'}])
    with unidad_de_trabajo():
        caja.registrar_movimiento(turno, 'retiro', '30', 'Depósito al banco', admin)
        caja.registrar_movimiento(turno, 'ingreso', '5', 'Monedas para cambio', admin)
    with pytest.raises(ReglaNegocioError, match='No hay tanto'):
        caja.registrar_movimiento(turno, 'retiro', '1000', 'Exceso', admin)
    resumen = caja.resumen(turno)
    assert resumen['formas'] == {'efectivo': Decimal('45.20'), 'tarjeta': Decimal('45.20'),
                                 'transferencia': Decimal('0.00')}
    assert resumen['efectivo_esperado'] == Decimal('40.20')              # 20 + 45.20 − 30 + 5
    assert resumen['total_ventas'] == Decimal('90.40') and resumen['cantidad_ventas'] == 2
    with pytest.raises(ReglaNegocioError, match='diferencia'):
        caja.cerrar(turno, '40.00', '', admin)
    with unidad_de_trabajo():
        caja.cerrar(turno, '40.00', 'Faltaron 20 centavos', admin)
    assert turno.estado == 'cerrado' and turno.diferencia == Decimal('-0.20')
    assert turno.efectivo_esperado == Decimal('40.20') and turno.total_ventas == Decimal('90.40')
    with pytest.raises(ReglaNegocioError, match='cerrado'):
        caja.cerrar(turno, '0', '', admin)
    assert caja.turno_abierto(admin) is None
    _abrir(admin)                                                        # la caja quedó libre


# ------------------------------------------------------------------ pantallas

def test_flujo_web_completo(cliente_admin, admin):
    _, saco, _ = _producto()
    assert cliente_admin.get('/pos/').status_code == 302                 # sin turno → a la caja
    assert cliente_admin.get('/caja/').status_code == 200
    cliente_admin.post('/caja/abrir', data={'punto_venta_id': _caja().id, 'fondo_inicial': '10'})
    assert cliente_admin.get('/pos/').status_code == 200
    encontrados = {p['id']: p for p in cliente_admin.get('/pos/buscar?q=urea').get_json()}
    assert encontrados[saco.id]['existencia'] == '5.000' and 'costo_presentacion' not in encontrados[saco.id]
    carga = {'clave': 'pos-prueba-0001', 'cliente': {'cliente_nombre': 'Juan Pérez'},
             'lineas': [{'presentacion_id': saco.id, 'cantidad': '1'}], 'pagos': [{'forma': 'efectivo', 'monto': '50'}]}
    r = cliente_admin.post('/pos/venta', json=carga)
    assert r.status_code == 200 and r.get_json()['codigo'] == 'C1-000001' and r.get_json()['cambio'] == '4.80'
    repetida = cliente_admin.post('/pos/venta', json=carga).get_json()
    assert repetida['repetida'] and Venta.query.count() == 1
    error = cliente_admin.post('/pos/venta', json={**carga, 'clave': 'pos-prueba-0002',
                                                   'pagos': [{'forma': 'efectivo', 'monto': '1'}]})
    assert error.status_code == 422 and 'crédito' in error.get_json()['error']
    venta = Venta.query.one()
    for url in ('/ventas/', f'/ventas/{venta.id}', f'/ventas/{venta.id}/ticket', f'/ventas/{venta.id}/comprobante',
                '/caja/turnos', f'/caja/turnos/{venta.turno_id}', f'/caja/turnos/{venta.turno_id}?formato=ticket',
                f'/caja/turnos/{venta.turno_id}/cerrar'):
        r = cliente_admin.get(url)
        assert r.status_code == 200, url
    assert 'Juan Pérez' in cliente_admin.get(f'/ventas/{venta.id}/ticket').get_data(as_text=True)
    cliente_admin.post(f'/ventas/{venta.id}/anular', data={'motivo': 'Prueba'})
    assert venta.estado == 'anulada'
    r = cliente_admin.post(f'/caja/turnos/{venta.turno_id}/cerrar', data={'efectivo_contado': '10'},
                           follow_redirects=True)
    assert r.status_code == 200 and TurnoCaja.query.one().estado == 'cerrado'


def test_cajero_vende_pero_no_anula_ni_supervisa(client, app, admin):
    crear_usuario('cajero', rol='Cajero')
    login(client, 'cajero')
    assert client.get('/caja/').status_code == 200
    assert client.get('/ventas/').status_code == 200
    assert client.post('/ventas/1/anular', data={'motivo': 'x'}).status_code == 403
    assert client.get('/compras/').status_code == 403
    with unidad_de_trabajo():
        turno_ajeno = caja.abrir(_caja(), '0', admin)
    assert client.get(f'/caja/turnos/{turno_ajeno.id}').status_code == 403


def test_consulta_no_vende(client, app):
    crear_usuario('consulta', rol='Consulta')
    login(client, 'consulta')
    assert client.get('/ventas/').status_code == 200
    assert client.get('/pos/').status_code == 403
    assert client.get('/caja/').status_code == 403
