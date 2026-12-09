"""H6 — Entrega a domicilio de una venta como servicio logístico."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Cliente, Municipio, PuntoVenta, Servicio, UnidadMedida, Venta
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import caja, entregas, existencias, ventas
from app.services import productos as productos_svc
from tests.conftest import crear_usuario, login


def _caja():
    return PuntoVenta.query.order_by(PuntoVenta.id).first()


def _municipio(indice=0):
    return Municipio.query.order_by(Municipio.id).offset(indice).first()


def _preparar(usuario, direccion='Barrio El Centro, frente al parque'):
    sucursal = _caja().sucursal
    sucursal.municipio_id, sucursal.direccion = _municipio().id, direccion
    datos = {'nombre': 'Urea 46%', 'tipo': 'fertilizante', 'impuesto': 'gravado',
             'unidad_base_id': UnidadMedida.query.filter_by(codigo='lb').one().id}
    with unidad_de_trabajo():
        producto = productos_svc.crear(datos, {'nombre': 'Saco 100 lb', 'factor': '100', 'precio': '45.20'})
        existencias.inventario_inicial(producto, _caja().bodega, '1000', '0.30', usuario)
        turno = caja.abrir(_caja(), '0', usuario)
    with unidad_de_trabajo():
        return ventas.registrar(turno, {}, [{'presentacion_id': producto.presentacion_principal.id, 'cantidad': '2'}],
                                [{'forma': 'efectivo', 'monto': '100'}], usuario)


def _nueva(**extra):
    datos = {'cliente_nombre': 'Juan Pérez', 'telefono': '7777-0000', 'municipio_id': _municipio(1).id,
             'direccion': 'Cantón Las Flores, km 12', 'referencia': 'Portón verde'}
    datos.update(extra)
    return datos


def test_programar_entrega_crea_servicio_cliente_y_direcciones(app, admin):
    venta = _preparar(admin)
    inicio = datetime.now().replace(microsecond=0) + timedelta(days=1)
    with unidad_de_trabajo():
        servicio = entregas.programar(venta, _nueva(inicio=inicio.isoformat(), cargo='3.50'), admin)
    assert servicio.venta_id == venta.id and servicio.estado == 'programado'
    assert servicio.tipo_servicio.nombre == 'Entrega' and servicio.precio_acordado == Decimal('3.50')
    assert servicio.fecha_programada_fin == inicio + timedelta(hours=2)
    assert servicio.unidades == 2 and servicio.peso_kg == Decimal('90.718')       # 200 lb
    assert servicio.descripcion_carga == f'Venta C1-000001: 2 × {venta.lineas[0].descripcion}'
    sucursal = _caja().sucursal
    assert servicio.origen_id == sucursal.ubicacion_id and servicio.origen.tipo == 'origen'
    assert servicio.destino.cliente_id == servicio.cliente_id and servicio.destino.referencia == 'Portón verde'
    cliente = db.session.get(Cliente, servicio.cliente_id)
    assert cliente.nombre == 'Juan Pérez' and venta.cliente_id == cliente.id
    assert entregas.de_venta(venta) == servicio and entregas.pendientes().count() == 1
    with pytest.raises(ReglaNegocioError, match='ya tiene la entrega'):
        entregas.programar(venta, _nueva(), admin)


def test_sin_fecha_queda_pendiente_y_reutiliza_cliente_y_direccion(app, admin):
    venta = _preparar(admin)
    with unidad_de_trabajo():
        primera = entregas.programar(venta, _nueva(), admin)
    assert primera.estado == 'pendiente' and primera.fecha_programada_inicio is None
    with unidad_de_trabajo():
        servicios_svc_cancelar(primera, admin)
    with unidad_de_trabajo():
        segunda = entregas.programar(venta, {'destino_id': primera.destino_id}, admin)    # cliente ya enlazado
    assert segunda.cliente_id == primera.cliente_id and segunda.destino_id == primera.destino_id
    assert segunda.origen_id == primera.origen_id                                # el punto de despacho se reutiliza


def servicios_svc_cancelar(servicio, usuario):
    from app.services import servicios
    servicios.cambiar_estado(servicio, 'cancelado', usuario, 'Cliente cambió de idea')


def test_validaciones(app, admin):
    venta = _preparar(admin, direccion='')
    with pytest.raises(ReglaNegocioError, match='municipio y la dirección'):
        entregas.programar(venta, _nueva(), admin)
    db.session.rollback()
    _caja().sucursal.direccion = 'Centro'
    with pytest.raises(ReglaNegocioError, match='cliente registrado'):
        entregas.programar(venta, _nueva(cliente_nombre='Consumidor final'), admin)
    db.session.rollback()
    _caja().sucursal.direccion = 'Centro'
    with pytest.raises(ReglaNegocioError, match='dirección y el municipio'):
        entregas.programar(venta, _nueva(direccion=''), admin)
    db.session.rollback()


def test_punto_de_despacho_sigue_a_la_sucursal(app, admin):
    venta = _preparar(admin)
    with unidad_de_trabajo():
        servicio = entregas.programar(venta, _nueva(), admin)
    sucursal = _caja().sucursal
    sucursal.direccion = 'Nueva dirección de la tienda'
    db.session.commit()
    with unidad_de_trabajo():
        entregas.punto_despacho(sucursal)
    assert servicio.origen.direccion == 'Nueva dirección de la tienda'


def test_anular_venta_cancela_entrega_que_no_ha_salido(app, admin):
    venta = _preparar(admin)
    with unidad_de_trabajo():
        servicio = entregas.programar(venta, _nueva(), admin)
    with unidad_de_trabajo():
        ventas.anular(venta, 'Cliente canceló', admin)
    assert venta.estado == 'anulada' and servicio.estado == 'cancelado'
    assert entregas.de_venta(venta) is None


def test_no_se_anula_venta_cuya_entrega_ya_salio(app, admin):
    venta = _preparar(admin)
    with unidad_de_trabajo():
        servicio = entregas.programar(venta, _nueva(), admin)
    servicio.estado = 'en_transito'
    db.session.commit()
    with pytest.raises(ReglaNegocioError, match='ya salió'):
        ventas.anular(venta, 'tarde', admin)
    db.session.rollback()
    assert db.session.get(Venta, venta.id).estado == 'completada'


def test_flujo_web(cliente_admin, admin):
    venta = _preparar(admin)
    assert cliente_admin.get(f'/ventas/{venta.id}/entrega').status_code == 200
    r = cliente_admin.post(f'/ventas/{venta.id}/entrega', data={
        'cliente_nombre': 'María López', 'telefono': '7000-1111', 'municipio_id': _municipio(2).id,
        'direccion': 'Colonia Santa Rosa #4', 'inicio_fecha': (datetime.now() + timedelta(days=1)).date().isoformat(),
        'inicio_hora': '09:30', 'duracion_horas': '1.5', 'prioridad': 'alta'}, follow_redirects=True)
    texto = r.get_data(as_text=True)
    servicio = Servicio.query.filter_by(venta_id=venta.id).one()
    assert servicio.codigo in texto and servicio.prioridad == 'alta'
    assert servicio.fecha_programada_inicio.strftime('%H:%M') == '09:30'
    assert (servicio.fecha_programada_fin - servicio.fecha_programada_inicio) == timedelta(minutes=90)
    assert cliente_admin.get(f'/ventas/{venta.id}/entrega', follow_redirects=True).status_code == 200
    lista = cliente_admin.get('/ventas/entregas').get_data(as_text=True)
    assert servicio.codigo in lista and 'María López' in lista
    assert venta.codigo in cliente_admin.get(f'/servicios/{servicio.id}').get_data(as_text=True)
    assert '1 entrega pendiente' in cliente_admin.get('/').get_data(as_text=True)


def test_cajero_programa_entregas_desde_el_punto_de_venta(client, app, admin):
    cajero = crear_usuario('cajero', rol='Cajero')
    sucursal = _caja().sucursal
    sucursal.municipio_id, sucursal.direccion = _municipio().id, 'Centro'
    datos = {'nombre': 'Sal', 'tipo': 'otro', 'impuesto': 'gravado',
             'unidad_base_id': UnidadMedida.query.filter_by(codigo='lb').one().id}
    with unidad_de_trabajo():
        producto = productos_svc.crear(datos, {'nombre': 'Bolsa', 'factor': '1', 'precio': '1.00'})
        existencias.inventario_inicial(producto, _caja().bodega, '10', '0.5', admin)
        caja.abrir(_caja(), '0', cajero)
    login(client, 'cajero')
    r = client.post('/pos/venta', json={'lineas': [{'presentacion_id': producto.presentacion_principal.id,
                                                    'cantidad': '1'}],
                                        'pagos': [{'forma': 'efectivo', 'monto': '1'}]}).get_json()
    assert r['entrega'].endswith('/entrega')
    assert client.get(r['entrega']).status_code == 200
    assert client.get('/ventas/entregas').status_code == 200
