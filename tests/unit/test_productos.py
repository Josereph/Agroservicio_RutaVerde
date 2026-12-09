"""H2 — Catálogo de productos, presentaciones y precios."""
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Auditoria, Presentacion, Producto, UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import productos as svc
from tests.conftest import crear_usuario, login


def _unidad(codigo):
    return UnidadMedida.query.filter_by(codigo=codigo).one().id


def nuevo_producto(nombre='Fertilizante 15-15-15', unidad='lb', principal=None, **extra):
    datos = {'nombre': nombre, 'tipo': 'fertilizante', 'unidad_base_id': _unidad(unidad), 'impuesto': 'gravado'}
    datos.update(extra)
    principal = principal or {'nombre': 'Saco 100 lb', 'factor': '100', 'precio': '38.50',
                              'codigo_barras': '7401234500011'}
    with unidad_de_trabajo():
        return svc.crear(datos, principal)


def test_producto_con_presentacion_principal_y_sku_automatico(app, admin):
    producto = nuevo_producto()
    assert producto.sku == f'P{producto.id:05d}' and producto.uuid
    principal = producto.presentacion_principal
    assert principal.factor == Decimal('100') and principal.precio == Decimal('38.50')
    assert Auditoria.query.filter_by(entidad_tipo='producto', accion='crear').count() == 1


def test_libra_suelta_como_segunda_presentacion(app, admin):
    producto = nuevo_producto()
    with unidad_de_trabajo():
        libra = svc.guardar_presentacion(producto, {'nombre': 'Libra', 'factor': '1', 'precio': '0.45'})
    assert [p.nombre for p in producto.presentaciones] == ['Libra', 'Saco 100 lb']    # ordenadas por contenido
    assert not libra.es_principal
    with unidad_de_trabajo():
        svc.marcar_principal(libra)
    assert producto.presentacion_principal is libra


def test_codigos_unicos(app, admin):
    nuevo_producto()
    with pytest.raises(ReglaNegocioError, match='código de barras'):
        nuevo_producto('Otro', principal={'nombre': 'Saco', 'factor': '1', 'precio': '1',
                                          'codigo_barras': '7401234500011'})
    with pytest.raises(ReglaNegocioError, match='ya pertenece'):
        nuevo_producto('Otro', sku='p00001')                         # SKU sin distinguir mayúsculas


def test_presentacion_invalida(app, admin):
    producto = nuevo_producto()
    for datos, mensaje in (({'nombre': 'X', 'factor': '0', 'precio': '1'}, 'mayor que cero'),
                           ({'nombre': 'X', 'factor': '1', 'precio': '-1'}, 'negativo'),
                           ({'nombre': 'saco 100 LB', 'factor': '1', 'precio': '1'}, 'ya tiene')):
        with pytest.raises(ReglaNegocioError, match=mensaje):
            svc.guardar_presentacion(producto, datos)


def test_principal_no_se_desactiva(app, admin):
    producto = nuevo_producto()
    principal = producto.presentacion_principal
    with pytest.raises(ReglaNegocioError, match='principal'):
        svc.guardar_presentacion(producto, {'nombre': principal.nombre, 'factor': '100', 'precio': '38.50',
                                            'activo': False}, principal)


def test_vencimiento_exige_lote_en_servicio_y_en_la_base(app, admin):
    with pytest.raises(ReglaNegocioError, match='lotes'):
        nuevo_producto(controla_vencimiento=True, controla_lote=False)
    producto = nuevo_producto(controla_lote=True, controla_vencimiento=True)
    with pytest.raises(IntegrityError):
        db.session.execute(text('UPDATE productos SET controla_lote = 0 WHERE id = :i'), {'i': producto.id})
        db.session.flush()
    db.session.rollback()


def test_cambio_de_precio_queda_auditado(app, admin):
    producto = nuevo_producto()
    principal = producto.presentacion_principal
    with unidad_de_trabajo():
        svc.guardar_presentacion(producto, {'nombre': principal.nombre, 'factor': '100', 'precio': '40.00',
                                            'codigo_barras': principal.codigo_barras}, principal)
    registro = Auditoria.query.filter_by(entidad_tipo='presentacion', accion='editar').one()
    assert '38.50' in registro.detalle and '40.00' in registro.detalle


def test_factor_de_presentacion_exacto(app, admin):
    producto = nuevo_producto('Abono', unidad='kg', principal={'nombre': 'Quintal', 'factor': '45.359237',
                                                               'precio': '30'})
    db.session.expire_all()
    assert db.session.get(Presentacion, producto.presentacion_principal.id).factor == Decimal('45.359237')


def test_desglose_de_iva(app):
    assert svc.desglose_iva(Decimal('11.30'), 'gravado') == (Decimal('10.00'), Decimal('1.30'))
    assert svc.desglose_iva(Decimal('38.50'), 'gravado') == (Decimal('34.07'), Decimal('4.43'))
    assert svc.desglose_iva(Decimal('5.00'), 'exento') == (Decimal('5.00'), Decimal('0.00'))


def test_busqueda_para_punto_de_venta(app, admin):
    nuevo_producto(ingrediente_activo='Nitrógeno, fósforo, potasio')
    nuevo_producto('Glifosato 35.6 SL', unidad='l', principal={'nombre': 'Litro', 'factor': '1', 'precio': '6.75',
                                                               'codigo_barras': '7409999'})
    assert [p.nombre for p in svc.buscar('7409999')] == ['Litro']              # código de barras exacto
    assert svc.buscar('p00001')[0].producto.nombre == 'Fertilizante 15-15-15'  # SKU
    assert {p.producto.nombre for p in svc.buscar('fósforo')} == {'Fertilizante 15-15-15'}
    assert svc.buscar('') == []


def test_categorias_y_marcas_sin_duplicados(app, admin):
    with unidad_de_trabajo():
        svc.guardar_categoria('Fertilizantes')
        svc.guardar_marca('Bayer')
    with pytest.raises(ReglaNegocioError, match='Ya existe'):
        svc.guardar_categoria('fertilizantes')


def test_pantallas_y_alta_por_formulario(cliente_admin):
    respuesta = cliente_admin.post('/productos/nuevo', data={
        'nombre': 'Urea 46 %', 'tipo': 'fertilizante', 'categoria_id': 0, 'marca_id': 0,
        'unidad_base_id': _unidad('lb'), 'impuesto': 'gravado', 'existencia_minima': '200', 'activo': 'y',
        'pres_nombre': 'Saco 100 lb', 'pres_factor': '100', 'pres_precio': '42.00', 'pres_codigo_barras': ''})
    assert respuesta.status_code == 302
    producto = Producto.query.filter_by(nombre='Urea 46 %').one()
    presentacion = producto.presentacion_principal
    for url in ('/productos/', '/productos/nuevo', f'/productos/{producto.id}', f'/productos/{producto.id}/editar',
                f'/productos/{producto.id}/presentaciones/nueva', f'/productos/presentaciones/{presentacion.id}/editar',
                '/productos/categorias', '/productos/marcas', '/productos/?q=urea'):
        assert cliente_admin.get(url).status_code == 200, url
    assert 'Urea 46 %' in cliente_admin.get('/productos/?q=urea').get_data(as_text=True)
    assert cliente_admin.post('/productos/categorias', data={'nombre': 'Fertilizantes', 'activo': 'y'}).status_code == 302


def test_consulta_no_edita_productos(client, app):
    crear_usuario('consulta', rol='Consulta')
    login(client, 'consulta')
    assert client.get('/productos/').status_code == 200
    assert client.get('/productos/nuevo').status_code == 403
    assert client.post('/productos/marcas', data={'nombre': 'X'}).status_code == 403
