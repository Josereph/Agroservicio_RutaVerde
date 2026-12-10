"""Precios mayoristas, descuento general del cliente y precios especiales por cliente."""
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Cliente, PrecioEspecial, Presentacion, Rol
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import clientes as clientes_svc
from app.services import importacion, precios
from app.services import productos as productos_svc
from tests.conftest import crear_usuario, login
from tests.unit.test_ventas_caja import _abrir, _caja, _producto, _vender


def _mayoreo(presentacion, precio='40.00', desde=None):
    with unidad_de_trabajo():
        productos_svc.guardar_presentacion(presentacion.producto, {
            'nombre': presentacion.nombre, 'factor': presentacion.factor, 'precio': presentacion.precio,
            'activo': presentacion.activo, 'codigo_barras': presentacion.codigo_barras,
            'precio_mayoreo': precio, 'mayoreo_desde': desde}, presentacion)


def _cliente(nombre='Finca El Roble', mayorista=False, descuento='0'):
    with unidad_de_trabajo():
        cliente = clientes_svc.crear({'tipo': 'particular', 'nombre': nombre, 'activo': True})
        precios.condiciones(cliente, mayorista, descuento)
    return cliente


def _importar_catalogo(texto, usuario):
    with unidad_de_trabajo():
        resultado = importacion.importar(importacion.leer(texto.encode()), _caja().bodega, usuario)
    assert resultado['errores'] == []
    return resultado


def _especial(cliente, presentacion, precio):
    with unidad_de_trabajo():
        return precios.guardar_especial(cliente, presentacion, precio)


# ------------------------------------------------------------------ reglas de precio

def test_sin_cliente_ni_mayoreo_se_cobra_el_precio_normal(app, admin):
    _, saco, _ = _producto()
    cotizacion = precios.linea(saco, Decimal('2'), None)
    assert (cotizacion['precio'], cotizacion['tarifa'], cotizacion['bruto']) == (Decimal('45.20'), 'normal',
                                                                                 Decimal('90.40'))
    assert cotizacion['descuento_cliente'] == Decimal('0.00')


def test_mayoreo_por_cantidad_minima(app, admin):
    _, saco, _ = _producto()
    _mayoreo(saco, '40.00', '10')
    assert precios.precio_unitario(saco, Decimal('9'), None) == (Decimal('45.20'), 'normal')
    assert precios.precio_unitario(saco, Decimal('10'), None) == (Decimal('40.00'), 'mayoreo')


def test_cliente_mayorista_paga_mayoreo_desde_la_primera_unidad(app, admin):
    _, saco, libra = _producto()
    _mayoreo(saco, '40.00', '10')
    mayorista = _cliente(mayorista=True)
    assert precios.precio_unitario(saco, Decimal('1'), mayorista) == (Decimal('40.00'), 'mayoreo')
    # Sin precio mayorista definido, el mayorista paga el normal.
    assert precios.precio_unitario(libra, Decimal('1'), mayorista) == (Decimal('0.50'), 'normal')


def test_sin_minimo_el_mayoreo_es_solo_para_clientes_mayoristas(app, admin):
    _, saco, _ = _producto()
    _mayoreo(saco, '40.00')
    assert precios.precio_unitario(saco, Decimal('500'), None) == (Decimal('45.20'), 'normal')
    assert precios.precio_unitario(saco, Decimal('500'), _cliente()) == (Decimal('45.20'), 'normal')


def test_precio_especial_gana_y_no_recibe_el_descuento_general(app, admin):
    _, saco, _ = _producto()
    _mayoreo(saco, '40.00', '1')
    cliente = _cliente(mayorista=True, descuento='10')
    _especial(cliente, saco, '38.00')
    cotizacion = precios.linea(saco, Decimal('2'), cliente)
    assert (cotizacion['precio'], cotizacion['tarifa'], cotizacion['bruto']) == (Decimal('38.00'), 'especial',
                                                                                 Decimal('76.00'))
    assert cotizacion['descuento_cliente'] == Decimal('0.00')


def test_descuento_general_del_cliente_sobre_normal_y_mayoreo(app, admin):
    _, saco, _ = _producto()
    _mayoreo(saco, '40.00', '10')
    cliente = _cliente(descuento='5')
    normal = precios.linea(saco, Decimal('3'), cliente)
    assert normal['bruto'] == Decimal('135.60') and normal['descuento_cliente'] == Decimal('6.78')
    mayoreo = precios.linea(saco, Decimal('10'), cliente)
    assert mayoreo['tarifa'] == 'mayoreo' and mayoreo['descuento_cliente'] == Decimal('20.00')


def test_validaciones_de_condiciones_y_presentacion(app, admin):
    _, saco, _ = _producto()
    cliente = _cliente()
    for malo in ('100', '-1', 'abc'):
        with pytest.raises(ReglaNegocioError), unidad_de_trabajo():
            precios.condiciones(cliente, False, malo)
    with pytest.raises(ReglaNegocioError, match='menor'):
        _mayoreo(saco, '50.00')
    with pytest.raises(ReglaNegocioError):
        _mayoreo(saco, None, '10')
    with pytest.raises(ReglaNegocioError):
        _especial(cliente, None, '10')
    with pytest.raises(ReglaNegocioError):
        _especial(cliente, saco, '-1')


def test_guardar_especial_dos_veces_actualiza_y_quitar_lo_elimina(app, admin):
    _, saco, _ = _producto()
    cliente = _cliente()
    primero = _especial(cliente, saco, '42.00')
    segundo = _especial(cliente, saco, '41.00')
    assert primero.id == segundo.id and PrecioEspecial.query.count() == 1 and segundo.precio == Decimal('41.00')
    with unidad_de_trabajo():
        precios.quitar_especial(segundo)
    assert PrecioEspecial.query.count() == 0
    assert precios.precio_unitario(saco, Decimal('1'), cliente) == (Decimal('45.20'), 'normal')


# ------------------------------------------------------------------ venta

def test_venta_con_cliente_guarda_tarifa_y_suma_descuento_manual(app, admin):
    _, saco, libra = _producto()
    _mayoreo(saco, '40.00')
    cliente = _cliente(mayorista=True, descuento='5')
    _especial(cliente, libra, '0.40')
    turno = _abrir(admin)
    venta = _vender(turno, admin, [{'presentacion_id': saco.id, 'cantidad': '2', 'descuento': '1.00'},
                                   {'presentacion_id': libra.id, 'cantidad': '10'}],
                    [{'forma': 'efectivo', 'monto': '100'}], cliente_id=cliente.id)
    saco_linea, libra_linea = venta.lineas
    assert (saco_linea.tarifa, saco_linea.precio_unitario) == ('mayoreo', Decimal('40.00'))
    assert saco_linea.descuento == Decimal('5.00') and saco_linea.total == Decimal('75.00')   # 80 − 4 − 1
    assert (libra_linea.tarifa, libra_linea.precio_unitario, libra_linea.total) == ('especial', Decimal('0.40'),
                                                                                    Decimal('4.00'))
    assert venta.total == Decimal('79.00') and venta.descuento == Decimal('5.00')
    assert venta.cliente_id == cliente.id and venta.cliente_nombre == cliente.nombre


def test_descuento_del_cliente_no_exige_permiso_de_descontar(app, admin):
    _, saco, _ = _producto()
    cliente = _cliente(descuento='10')
    cajero = crear_usuario('cajero', rol='Cajero')
    rol = db.session.get(Rol, cajero.rol_id)
    with unidad_de_trabajo():
        rol.permisos = sorted(set(rol.permisos) - {'ventas.descontar'})
    turno = _abrir(cajero)
    venta = _vender(turno, cajero, [{'presentacion_id': saco.id, 'cantidad': '1'}],
                    [{'forma': 'efectivo', 'monto': '50'}], cliente_id=cliente.id)
    assert venta.total == Decimal('40.68')                                        # 45.20 − 4.52
    with pytest.raises(ReglaNegocioError, match='permiso'):
        _vender(turno, cajero, [{'presentacion_id': saco.id, 'cantidad': '1', 'descuento': '1'}],
                [{'forma': 'efectivo', 'monto': '50'}])


def test_precio_especial_cero_se_acepta_como_obsequio(app, admin):
    _, saco, _ = _producto()
    cliente = _cliente()
    _especial(cliente, saco, '0')
    cotizacion = precios.linea(saco, Decimal('1'), cliente)
    assert (cotizacion['precio'], cotizacion['tarifa'], cotizacion['bruto']) == (Decimal('0.00'), 'especial',
                                                                                 Decimal('0.00'))


# ------------------------------------------------------------------ pantallas

def test_pos_busca_clientes_y_cotiza(cliente_admin, admin):
    _, saco, _ = _producto()
    _mayoreo(saco, '40.00', '10')
    cliente = _cliente(nombre='Agrícola Santa Rosa', descuento='5')
    _cliente(nombre='Otro inactivo')
    with unidad_de_trabajo():
        Cliente.query.filter_by(nombre='Otro inactivo').one().activo = False
    assert cliente_admin.get('/pos/clientes?q=a').get_json() == []
    encontrados = cliente_admin.get('/pos/clientes?q=santa').get_json()
    assert [c['nombre'] for c in encontrados] == ['Agrícola Santa Rosa'] and encontrados[0]['descuento'] == '5'
    assert cliente_admin.get('/pos/clientes?q=inactivo').get_json() == []
    r = cliente_admin.post('/pos/cotizar', json={'cliente_id': cliente.id, 'lineas': [
        {'presentacion_id': saco.id, 'cantidad': '10'}, {'presentacion_id': 999999, 'cantidad': '1'},
        {'presentacion_id': saco.id, 'cantidad': 'x'}]}).get_json()
    assert r['lineas'][0] == {'precio': '40.00', 'tarifa': 'mayoreo', 'bruto': '400.00', 'descuento_cliente': '20.00'}
    assert r['lineas'][1] is None and r['lineas'][2]['bruto'] == '0.00'


def test_venta_web_con_cliente_elegido(cliente_admin, admin):
    _, saco, _ = _producto()
    cliente = _cliente(mayorista=True)
    _mayoreo(saco, '40.00')
    cliente_admin.post('/caja/abrir', data={'punto_venta_id': _caja().id, 'fondo_inicial': '10'})
    r = cliente_admin.post('/pos/venta', json={'cliente': {'cliente_id': cliente.id},
                                               'lineas': [{'presentacion_id': saco.id, 'cantidad': '1'}],
                                               'pagos': [{'forma': 'efectivo', 'monto': '40'}]})
    assert r.get_json()['ok'] and r.get_json()['total'] == '40.00'


def test_formularios_de_presentacion_y_cliente(cliente_admin, admin):
    _, saco, _ = _producto()
    r = cliente_admin.post(f'/productos/presentaciones/{saco.id}/editar', data={
        'nombre': saco.nombre, 'factor': '100', 'precio': '45.20', 'activo': 'y',
        'precio_mayoreo': '41.00', 'mayoreo_desde': '5'})
    assert r.status_code == 302
    db.session.refresh(saco)
    assert (saco.precio_mayoreo, saco.mayoreo_desde) == (Decimal('41.00'), Decimal('5.000'))
    r = cliente_admin.post('/clientes/nuevo', data={'tipo': 'particular', 'nombre': 'Hacienda Nueva', 'activo': 'y',
                                                    'municipio_id': '0', 'mayorista': 'y', 'descuento': '3'})
    assert r.status_code == 302
    cliente = Cliente.query.filter_by(nombre='Hacienda Nueva').one()
    assert cliente.mayorista and cliente.descuento == Decimal('3.00')
    cliente_admin.post(f'/clientes/{cliente.id}/precios-especiales', data={'presentacion_id': saco.id, 'precio': '39'})
    especial = PrecioEspecial.query.one()
    assert especial.precio == Decimal('39.00')
    pagina = cliente_admin.get(f'/clientes/{cliente.id}').get_data(as_text=True)
    assert 'Condiciones comerciales' in pagina and '39.00' in pagina
    cliente_admin.post(f'/clientes/precios-especiales/{especial.id}/eliminar')
    assert PrecioEspecial.query.count() == 0


def test_cajero_no_cambia_condiciones_ni_precios_especiales(client, admin):
    _, saco, _ = _producto()
    cliente = _cliente(descuento='5')
    crear_usuario('cajero', rol='Cajero')
    login(client, 'cajero')
    r = client.post(f'/clientes/{cliente.id}/precios-especiales', data={'presentacion_id': saco.id, 'precio': '1'})
    assert r.status_code == 403 and PrecioEspecial.query.count() == 0
    assert 'clientes.precios' in db.session.get(Rol, admin.rol_id).permisos


# ------------------------------------------------------------------ importación del catálogo

def test_importar_catalogo_con_mayoreo_y_conservarlo_al_actualizar_precio(app, admin):
    encabezado = 'nombre,tipo,unidad_base,presentacion,factor,precio,precio_mayorista,mayoreo_desde\n'
    _importar_catalogo(encabezado + 'Urea 46%,fertilizante,lb,Saco 100 lb,100,38.50,36.00,10\n', admin)
    saco = Presentacion.query.filter_by(nombre='Saco 100 lb').one()
    assert (saco.precio, saco.precio_mayoreo, saco.mayoreo_desde) == (Decimal('38.50'), Decimal('36.00'),
                                                                      Decimal('10.000'))
    _importar_catalogo(encabezado + 'Urea 46%,fertilizante,lb,Saco 100 lb,100,39.00,,\n', admin)
    db.session.refresh(saco)
    assert (saco.precio, saco.precio_mayoreo, saco.mayoreo_desde) == (Decimal('39.00'), Decimal('36.00'),
                                                                      Decimal('10.000'))
