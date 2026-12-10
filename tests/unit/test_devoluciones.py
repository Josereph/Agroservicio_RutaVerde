"""Devoluciones de clientes: parciales o totales, con o sin caja abierta."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Devolucion, MovimientoInventario
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import caja, devoluciones, existencias, reportes, ventas
from tests.conftest import crear_usuario, login
from tests.unit.test_ventas_caja import _abrir, _caja, _producto, _vender


def _devolver(venta, usuario, lineas, **datos):
    datos.setdefault('motivo', 'No le sirvió')
    with unidad_de_trabajo():
        return devoluciones.registrar(venta, lineas, datos, usuario)


def _cerrar(turno, usuario):
    with unidad_de_trabajo():
        caja.cerrar(turno, caja.resumen(turno)['efectivo_esperado'], '', usuario)


def _hoy():
    inicio = datetime.combine(date.today(), time.min)
    return inicio, inicio + timedelta(days=1)


def test_devolucion_parcial_en_efectivo_sale_de_la_caja_y_reingresa(app, admin):
    urea, saco, _ = _producto()
    turno = _abrir(admin, fondo='100.00')
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '3'}], [{'forma': 'efectivo', 'monto': '135.60'}])
    linea = venta.lineas[0]
    devolucion = _devolver(venta, admin, [{'venta_linea_id': linea.id, 'cantidad': '1'}])
    assert devolucion.codigo == f'{venta.codigo}-D1' and devolucion.turno_id == turno.id
    assert devolucion.total == Decimal('45.20') and devolucion.iva == Decimal('5.20')
    assert devolucion.costo_total == Decimal('30.00')                          # 100 lb × 0.30
    assert existencias.disponible(urea) == Decimal('300')                        # 500 − 300 + 100
    resumen = caja.resumen(turno)
    assert resumen['devoluciones'] == Decimal('45.20')
    assert resumen['efectivo_esperado'] == Decimal('190.40')                    # 100 + 135.60 − 45.20
    assert linea.cantidad_devuelta == Decimal('1') and venta.total_devuelto == Decimal('45.20')
    entrada = MovimientoInventario.query.filter_by(tipo='devolucion_venta').one()
    assert entrada.cantidad == Decimal('100') and entrada.documento_id == devolucion.id


def test_devolucion_sin_caja_abierta_no_toca_ningun_arqueo(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '45.20'}])
    _cerrar(turno, admin)
    vendedor = crear_usuario('vendedor', rol='Cajero')
    devolucion = _devolver(venta, vendedor, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1'}])
    assert devolucion.turno_id is None and devolucion.total == Decimal('45.20')
    assert caja.resumen(turno)['efectivo_esperado'] == turno.efectivo_esperado == Decimal('65.20')   # 20 + 45.20


def test_turno_cerrado_conserva_su_arqueo(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin, fondo='10.00')
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '45.20'}])
    _cerrar(turno, admin)
    esperado = turno.efectivo_esperado
    _devolver(venta, admin, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1'}])
    assert caja.resumen(turno)['efectivo_esperado'] == esperado == Decimal('55.20')


def test_saldo_completo_reintegra_lo_que_falta_sin_centavos_de_mas(app, admin):
    _, _, libra = _producto()
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': libra.id, 'cantidad': '3', 'descuento': '0.50'}],
                    [{'forma': 'efectivo', 'monto': '1.00'}])
    linea = venta.lineas[0]
    assert linea.total == Decimal('1.00')
    primeras = [_devolver(venta, admin, [{'venta_linea_id': linea.id, 'cantidad': '1'}]).total for _ in range(2)]
    ultima = _devolver(venta, admin, [{'venta_linea_id': linea.id, 'cantidad': '1'}]).total
    assert primeras == [Decimal('0.33'), Decimal('0.33')] and ultima == Decimal('0.34')
    assert venta.total_devuelto == venta.total
    with pytest.raises(ReglaNegocioError, match='quedan 0'):
        _devolver(venta, admin, [{'venta_linea_id': linea.id, 'cantidad': '1'}])


def test_no_se_devuelve_mas_de_lo_vendido_ni_sin_motivo(app, admin):
    _, saco, _ = _producto()
    venta = _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '2'}],
                    [{'forma': 'efectivo', 'monto': '90.40'}])
    linea = venta.lineas[0]
    with pytest.raises(ReglaNegocioError, match='quedan 2'):
        _devolver(venta, admin, [{'venta_linea_id': linea.id, 'cantidad': '3'}])
    with pytest.raises(ReglaNegocioError, match='motivo'):
        _devolver(venta, admin, [{'venta_linea_id': linea.id, 'cantidad': '1'}], motivo=' ')
    with pytest.raises(ReglaNegocioError, match='cantidad'):
        _devolver(venta, admin, [{'venta_linea_id': linea.id, 'cantidad': '0'}])
    assert Devolucion.query.count() == 0


def test_producto_danado_no_vuelve_al_inventario(app, admin):
    urea, saco, _ = _producto()
    venta = _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '1'}],
                    [{'forma': 'efectivo', 'monto': '45.20'}])
    devolucion = _devolver(venta, admin, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1', 'reingresa': False}])
    assert devolucion.costo_total == Decimal('0.00') and not devolucion.lineas[0].reingresa
    assert existencias.disponible(urea) == Decimal('400')
    assert MovimientoInventario.query.filter_by(tipo='devolucion_venta').count() == 0


def test_efectivo_insuficiente_en_caja(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin, fondo='0')
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'tarjeta', 'monto': '45.20'}])
    with pytest.raises(ReglaNegocioError, match='No hay 45.20 en efectivo'):
        _devolver(venta, admin, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1'}])
    devolucion = _devolver(venta, admin, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1'}],
                           forma='tarjeta', referencia='R-1')
    assert devolucion.turno_id is None and caja.resumen(turno)['efectivo_esperado'] == Decimal('0.00')


def test_anulacion_y_devolucion_se_excluyen(app, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '2'}], [{'forma': 'efectivo', 'monto': '90.40'}])
    _devolver(venta, admin, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1'}])
    with pytest.raises(ReglaNegocioError, match='tiene devoluciones'):
        with unidad_de_trabajo():
            ventas.anular(venta, 'error', admin)
    otra = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '1'}], [{'forma': 'efectivo', 'monto': '45.20'}])
    with unidad_de_trabajo():
        ventas.anular(otra, 'error', admin)
    with pytest.raises(ReglaNegocioError, match='ventas completadas'):
        _devolver(otra, admin, [{'venta_linea_id': otra.lineas[0].id, 'cantidad': '1'}])


def test_producto_con_lote_regresa_a_su_lote(app, admin):
    insecticida, frasco, _ = _producto('Cipermetrina', precio='9.00', lote=True)
    lote = existencias.obtener_lote(insecticida, 'L-7', date.today() + timedelta(days=90))
    with unidad_de_trabajo():
        existencias.inventario_inicial(insecticida, _caja().bodega, '1000', '0.05', admin, lote)
    venta = _vender(_abrir(admin), admin, [{'presentacion_id': frasco.id, 'cantidad': '2'}],
                    [{'forma': 'efectivo', 'monto': '18'}])
    _devolver(venta, admin, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1'}])
    assert MovimientoInventario.query.filter_by(tipo='devolucion_venta').one().lote_id == lote.id


def test_reportes_restan_las_devoluciones(app, admin):
    urea, saco, _ = _producto()
    venta = _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '2'}],
                    [{'forma': 'efectivo', 'monto': '90.40'}])
    _devolver(venta, admin, [{'venta_linea_id': venta.lineas[0].id, 'cantidad': '1'}])
    resumen = reportes.ventas_resumen(*_hoy())
    assert resumen['total'] == Decimal('45.20') and resumen['devoluciones'] == Decimal('45.20')
    assert resumen['iva'] == Decimal('5.20') and resumen['costo'] == Decimal('30.00')
    assert resumen['ganancia'] == Decimal('10.00') and resumen['formas']['efectivo'] == Decimal('45.20')
    [fila] = reportes.ventas_por_producto(*_hoy())
    assert fila['cantidad_base'] == Decimal('100') and fila['total'] == Decimal('45.20')
    assert fila['costo'] == Decimal('30.00') and fila['ganancia'] == Decimal('10.00')


def test_pantalla_de_devolucion_para_el_vendedor(client, admin):
    _, saco, _ = _producto()
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '2'}], [{'forma': 'efectivo', 'monto': '90.40'}])
    _cerrar(turno, admin)
    crear_usuario('vendedor', rol='Cajero')
    login(client, 'vendedor')
    assert 'Registrar devolución' in client.get(f'/ventas/{venta.id}').get_data(as_text=True)
    assert client.get(f'/ventas/{venta.id}/devolver').status_code == 200
    linea = venta.lineas[0]
    r = client.post(f'/ventas/{venta.id}/devolver', data={f'cantidad_{linea.id}': '1', 'forma': 'efectivo',
                                                          'motivo': 'Saco roto', f'danado_{linea.id}': '1'})
    assert r.status_code == 302
    devolucion = Devolucion.query.one()
    assert devolucion.total == Decimal('45.20') and devolucion.turno_id is None and not devolucion.lineas[0].reingresa
    html = client.get(r.headers['Location']).get_data(as_text=True)
    assert 'Imprimir comprobante' in html and devolucion.codigo in html
    ticket = client.get(f'/ventas/devoluciones/{devolucion.id}/ticket').get_data(as_text=True)
    assert 'DEVOLUCIÓN' in ticket and '(dañado)' in ticket and 'Saco roto' in ticket
    assert devolucion.codigo in client.get('/ventas/devoluciones').get_data(as_text=True)


def test_consulta_no_puede_registrar_devoluciones(client, admin):
    _, saco, _ = _producto()
    venta = _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '1'}],
                    [{'forma': 'efectivo', 'monto': '45.20'}])
    crear_usuario('lector', rol='Consulta')
    login(client, 'lector')
    assert client.get(f'/ventas/{venta.id}/devolver').status_code == 403
    assert 'Registrar devolución' not in client.get(f'/ventas/{venta.id}').get_data(as_text=True)
