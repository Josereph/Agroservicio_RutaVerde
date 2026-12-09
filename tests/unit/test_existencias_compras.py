"""H3 — Inventario comercial (existencias, lotes, kardex) y compras."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Bodega, Compra, Existencia, MovimientoInventario, Presentacion, UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import compras, existencias, proveedores
from app.services import productos as productos_svc
from tests.conftest import crear_usuario, login


def _bodega():
    return Bodega.query.order_by(Bodega.id).first()


def _producto(nombre='Urea 46%', lote=False, vence=False, factor='100', precio='40.00', impuesto='gravado'):
    datos = {'nombre': nombre, 'tipo': 'fertilizante', 'impuesto': impuesto, 'controla_lote': lote,
             'controla_vencimiento': vence,
             'unidad_base_id': UnidadMedida.query.filter_by(codigo='lb').one().id}
    with unidad_de_trabajo():
        return productos_svc.crear(datos, {'nombre': f'Saco {factor} lb', 'factor': factor, 'precio': precio})


def _proveedor(nombre='Distribuidora del Campo', documento='0614-010190-101-1'):
    with unidad_de_trabajo():
        return proveedores.guardar({'nombre': nombre, 'documento': documento})


def _compra(admin, producto, cantidad='2', costo='30.00', numero='CCF-1', lote=None, vencimiento=None, tipo='ccf'):
    proveedor = _proveedor() if not proveedores_existentes() else proveedores_existentes()[0]
    with unidad_de_trabajo():
        return compras.registrar(
            {'proveedor_id': proveedor.id, 'bodega_id': _bodega().id, 'tipo_documento': tipo,
             'numero_documento': numero},
            [{'presentacion_id': producto.presentacion_principal.id, 'cantidad': cantidad, 'costo_unitario': costo,
              'lote': lote, 'vencimiento': vencimiento}], admin)


def proveedores_existentes():
    from app.models import Proveedor
    return Proveedor.query.all()


# ------------------------------------------------------------------ compras

def test_compra_entra_en_unidad_base_con_costo_por_libra_e_iva_de_ccf(app, admin):
    urea = _producto()
    compra = _compra(admin, urea, cantidad='3', costo='30.00')
    assert existencias.disponible(urea) == Decimal('300')                  # 3 sacos de 100 lb
    assert urea.costo_promedio == Decimal('0.3000')                         # $30 / 100 lb, sin IVA
    assert (compra.subtotal, compra.iva, compra.total) == (Decimal('90.00'), Decimal('11.70'), Decimal('101.70'))
    mov = MovimientoInventario.query.filter_by(documento_tipo='compra', documento_id=compra.id).one()
    assert mov.tipo == 'compra' and mov.cantidad == Decimal('300') and mov.existencia_resultante == Decimal('300')
    assert existencias.por_producto([urea.id]) == {urea.id: Decimal('300')}


def test_factura_de_consumidor_final_no_genera_credito_fiscal(app, admin):
    compra = _compra(admin, _producto(), tipo='factura', numero='F-9')
    assert compra.iva == 0 and compra.total == compra.subtotal


def test_costo_promedio_ponderado(app, admin):
    urea = _producto()
    _compra(admin, urea, cantidad='1', costo='30.00', numero='A')           # 100 lb a 0.30
    _compra(admin, urea, cantidad='3', costo='34.00', numero='B')           # 300 lb a 0.34
    assert urea.costo_promedio == Decimal('0.3300')
    assert existencias.valor_inventario() == Decimal('132.00')


def test_documento_duplicado_y_validaciones(app, admin):
    urea = _producto()
    _compra(admin, urea, numero='CCF-7')
    with pytest.raises(ReglaNegocioError, match='Ya se registró'):
        _compra(admin, urea, numero='CCF-7')
    with pytest.raises(ReglaNegocioError, match='número'):
        _compra(admin, urea, numero='')
    with pytest.raises(ReglaNegocioError, match='mayor que cero'):
        _compra(admin, urea, numero='X', cantidad='0')
    proveedor = proveedores_existentes()[0]
    with pytest.raises(ReglaNegocioError, match='futura'):
        compras.registrar({'proveedor_id': proveedor.id, 'bodega_id': _bodega().id, 'numero_documento': 'Z',
                           'fecha': date.today() + timedelta(days=1)},
                          [{'presentacion_id': urea.presentacion_principal.id, 'cantidad': 1,
                            'costo_unitario': 1}], admin)
    with pytest.raises(ReglaNegocioError, match='al menos un producto'):
        compras.registrar({'proveedor_id': proveedor.id, 'bodega_id': _bodega().id, 'numero_documento': 'Z'},
                          [], admin)


def test_anular_compra_devuelve_existencia_y_costo(app, admin):
    urea = _producto()
    _compra(admin, urea, cantidad='1', costo='30.00', numero='A')
    segunda = _compra(admin, urea, cantidad='3', costo='34.00', numero='B')
    with unidad_de_trabajo():
        compras.anular(segunda, 'Documento equivocado', admin)
    assert segunda.estado == 'anulada' and segunda.anulada_por_id == admin.id
    assert existencias.disponible(urea) == Decimal('100')
    assert urea.costo_promedio == Decimal('0.3000')
    assert MovimientoInventario.query.filter_by(tipo='anulacion_compra').count() == 1
    with pytest.raises(ReglaNegocioError):
        compras.anular(segunda, 'otra vez', admin)
    _compra(admin, urea, numero='B')                                        # el número vuelve a estar libre


def test_no_se_anula_compra_ya_vendida(app, admin):
    urea = _producto()
    compra = _compra(admin, urea, cantidad='1')
    with unidad_de_trabajo():
        existencias.salida(urea, _bodega(), '60', 'venta', admin, 'Venta')
    with pytest.raises(ReglaNegocioError, match='insuficiente'):
        compras.anular(compra, 'Error', admin)


# ------------------------------------------------------------------ existencias

def test_salida_no_deja_negativos(app, admin):
    urea = _producto()
    with unidad_de_trabajo():
        existencias.inventario_inicial(urea, _bodega(), '50', '0.30', admin)
    with pytest.raises(ReglaNegocioError, match='insuficiente'):
        existencias.salida(urea, _bodega(), '50.001', 'venta', admin, 'Venta')
    db.session.rollback()
    with unidad_de_trabajo():
        existencias.salida(urea, _bodega(), '50', 'venta', admin, 'Venta')
    assert existencias.disponible(urea) == 0


def test_la_base_rechaza_existencia_negativa(app, admin):
    urea = _producto()
    with unidad_de_trabajo():
        existencias.inventario_inicial(urea, _bodega(), '5', '1', admin)
    with pytest.raises(IntegrityError):
        db.session.execute(text('UPDATE existencias SET cantidad = -1'))
        db.session.flush()


def test_fila_sin_lote_es_unica(app, admin):
    urea = _producto()
    with unidad_de_trabajo():
        existencias.inventario_inicial(urea, _bodega(), '5', '1', admin)
    db.session.add(Existencia(producto_id=urea.id, bodega_id=_bodega().id, lote_id=None, cantidad=Decimal('1')))
    with pytest.raises(IntegrityError):
        db.session.flush()


def test_fefo_y_lotes_vencidos_no_se_venden(app, admin):
    insecticida = _producto('Cipermetrina 1 L', lote=True, vence=True, factor='1', precio='9.00')
    hoy = date.today()
    _compra(admin, insecticida, cantidad='5', costo='6', numero='L1', lote='VIEJO', vencimiento=hoy - timedelta(days=1))
    _compra(admin, insecticida, cantidad='4', costo='6', numero='L2', lote='TARDE', vencimiento=hoy + timedelta(days=200))
    _compra(admin, insecticida, cantidad='3', costo='6', numero='L3', lote='PRONTO', vencimiento=hoy + timedelta(days=20))
    assert existencias.disponible(insecticida) == Decimal('12')
    assert existencias.disponible(insecticida, incluir_vencidos=False) == Decimal('7')
    with unidad_de_trabajo():
        movimientos = existencias.salida(insecticida, _bodega(), '5', 'venta', admin, 'Venta')
    assert [(m.lote.numero, m.cantidad) for m in movimientos] == [('PRONTO', Decimal('-3')), ('TARDE', Decimal('-2'))]
    with pytest.raises(ReglaNegocioError, match='vencidos'):
        existencias.salida(insecticida, _bodega(), '3', 'venta', admin, 'Venta')
    db.session.rollback()
    vencidos = [e for e in existencias.por_vencer(30) if e.lote.numero == 'VIEJO']
    assert vencidos and vencidos[0].cantidad == Decimal('5')


def test_producto_con_lote_exige_lote(app, admin):
    insecticida = _producto('Cipermetrina', lote=True, factor='1')
    with pytest.raises(ReglaNegocioError, match='lote'):
        existencias.inventario_inicial(insecticida, _bodega(), '1', '1', admin)


def test_ajuste_lleva_a_lo_contado(app, admin):
    urea = _producto()
    with unidad_de_trabajo():
        existencias.inventario_inicial(urea, _bodega(), '100', '0.30', admin)
    with unidad_de_trabajo():
        mov = existencias.ajustar(urea, _bodega(), '97.5', 'Saco roto', admin)
    assert mov.tipo == 'ajuste_salida' and mov.cantidad == Decimal('-2.5')
    assert existencias.ajustar(urea, _bodega(), '97.5', 'Sin cambio', admin) is None
    with unidad_de_trabajo():
        mov = existencias.ajustar(urea, _bodega(), '100', 'Recuento', admin)
    assert mov.tipo == 'ajuste_entrada' and existencias.disponible(urea) == Decimal('100')
    with pytest.raises(ReglaNegocioError, match='motivo'):
        existencias.ajustar(urea, _bodega(), '1', ' ', admin)
    assert [m.tipo for m in existencias.kardex(urea)][-1] == 'inventario_inicial'


def test_bajo_minimo(app, admin):
    urea = _producto()
    with unidad_de_trabajo():
        urea.existencia_minima = Decimal('200')
        existencias.inventario_inicial(urea, _bodega(), '150', '0.30', admin)
    assert [(p.id, cantidad) for p, cantidad in existencias.bajo_minimo()] == [(urea.id, Decimal('150'))]


def test_factor_no_cambia_con_movimientos(app, admin):
    urea = _producto()
    with unidad_de_trabajo():
        existencias.inventario_inicial(urea, _bodega(), '1', '1', admin)
    principal: Presentacion = urea.presentacion_principal
    with pytest.raises(ReglaNegocioError):
        productos_svc.guardar_presentacion(urea, {'nombre': principal.nombre, 'factor': '50', 'precio': '1'},
                                           principal)


# ------------------------------------------------------------------ pantallas

def test_pantallas_de_compras_y_existencias(cliente_admin, admin):
    urea = _producto()
    _proveedor()
    for url in ('/existencias/', '/existencias/vencimientos', f'/existencias/producto/{urea.id}', '/compras/',
                '/compras/nueva', '/compras/proveedores', '/compras/proveedores/nuevo'):
        assert cliente_admin.get(url).status_code == 200, url
    proveedor = proveedores_existentes()[0]
    r = cliente_admin.post('/compras/nueva', data={
        'proveedor_id': proveedor.id, 'bodega_id': _bodega().id, 'tipo_documento': 'ccf',
        'numero_documento': 'W-1', 'fecha': date.today().isoformat(),
        'presentacion_id[]': [urea.presentacion_principal.id], 'cantidad[]': ['2'], 'costo_unitario[]': ['30'],
        'lote[]': [''], 'vencimiento[]': ['']}, follow_redirects=True)
    assert r.status_code == 200
    compra = Compra.query.one()
    assert existencias.disponible(urea) == Decimal('200')
    for url in (f'/compras/{compra.id}', f'/compras/proveedores/{proveedor.id}'):
        assert cliente_admin.get(url).status_code == 200, url
    r = cliente_admin.post(f'/existencias/producto/{urea.id}/ajuste',
                           data={'bodega_id': _bodega().id, 'cantidad': '199', 'motivo': 'Conteo'},
                           follow_redirects=True)
    assert r.status_code == 200 and existencias.disponible(urea) == Decimal('199')
    r = cliente_admin.post(f'/compras/{compra.id}/anular', data={'motivo': 'Prueba'}, follow_redirects=True)
    assert r.status_code == 200
    assert 'insuficiente' in r.get_data(as_text=True) and compra.estado == 'registrada'


def test_permisos_de_compras(client, app):
    crear_usuario('consulta', rol='Consulta')
    login(client, 'consulta')
    assert client.get('/compras/').status_code == 200
    assert client.get('/existencias/').status_code == 200
    assert client.get('/compras/nueva').status_code == 403
    assert client.get('/compras/proveedores/nuevo').status_code == 403


def test_operador_logistico_no_ve_compras(client, app):
    crear_usuario('operador', rol='Operador logístico')
    login(client, 'operador')
    assert client.get('/compras/').status_code == 403
    assert client.get('/existencias/').status_code == 403
