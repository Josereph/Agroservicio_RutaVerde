"""Conteo físico: instantánea al iniciar, captura y ajuste por diferencia."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import CategoriaProducto, ConteoFisico, MovimientoInventario, UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import conteos, existencias
from app.services import productos as productos_svc
from tests.conftest import crear_usuario, login
from tests.unit.test_ventas_caja import _abrir, _caja, _producto, _vender


def _bodega():
    return _caja().bodega


def _iniciar(usuario, categoria=None, descripcion=''):
    with unidad_de_trabajo():
        return conteos.iniciar(_bodega(), categoria, descripcion, usuario)


def _capturar(conteo, por_producto: dict):
    with unidad_de_trabajo():
        return conteos.capturar(conteo, {l.id: por_producto[l.producto.nombre] for l in conteo.lineas
                                         if l.producto.nombre in por_producto})


def _aplicar(conteo, usuario, incluir=False):
    with unidad_de_trabajo():
        return conteos.aplicar(conteo, usuario, incluir)


def _con_lote(nombre='Cipermetrina 25 EC'):
    datos = {'nombre': nombre, 'tipo': 'insecticida', 'impuesto': 'gravado', 'controla_lote': True,
             'unidad_base_id': UnidadMedida.query.filter_by(codigo='lb').one().id}
    with unidad_de_trabajo():
        producto = productos_svc.crear(datos, {'nombre': 'Unidad', 'factor': '1', 'precio': '9.75'})
        for numero, dias, cantidad in (('L-A', 30, '5'), ('L-B', 200, '8')):
            lote = existencias.obtener_lote(producto, numero, date.today() + timedelta(days=dias))
            existencias.inventario_inicial(producto, _bodega(), cantidad, '6.00', None, lote)
    return producto


def test_iniciar_guarda_la_existencia_del_sistema_por_producto_y_lote(app, admin):
    urea, _, _ = _producto()                           # 500 lb, sin lote
    _producto(nombre='Sulfato', existencia=None)       # sin existencia: se cuenta igual (0)
    _con_lote()
    conteo = _iniciar(admin)
    filas = [(l.producto.nombre, l.lote.numero if l.lote else None, l.sistema) for l in conteo.lineas]
    assert filas == [('Cipermetrina 25 EC', 'L-A', Decimal('5')), ('Cipermetrina 25 EC', 'L-B', Decimal('8')),
                     ('Sulfato', None, Decimal('0')), ('Urea 46%', None, Decimal('500'))]
    assert conteo.codigo == 'CF-00001' and conteo.estado == 'abierto' and conteo.contadas == 0
    with pytest.raises(ReglaNegocioError, match='ya tiene el conteo CF-00001'):
        _iniciar(admin)


def test_aplicar_suma_la_diferencia_y_respeta_lo_vendido_mientras_se_contaba(app, admin):
    urea, saco, _ = _producto(existencia='500')
    conteo = _iniciar(admin)
    # Mientras se cuenta se venden 2 sacos (200 lb): el sistema queda en 300.
    _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '2'}], [{'forma': 'efectivo', 'monto': '90.40'}])
    _capturar(conteo, {'Urea 46%': '480'})             # al iniciar había 480 en la bodega: faltaban 20
    assert conteos.valor_diferencias(conteo) == Decimal('-6.00')
    ajustadas = _aplicar(conteo, admin)
    assert [l.ajuste for l in ajustadas] == [Decimal('-20')]
    assert existencias.disponible(urea) == Decimal('280')                     # 300 − 20, no 480
    movimiento = MovimientoInventario.query.filter_by(documento_tipo='conteo').one()
    assert (movimiento.tipo, movimiento.cantidad, movimiento.documento_id) == ('ajuste_salida', Decimal('-20'),
                                                                               conteo.id)
    assert conteo.estado == 'aplicado' and conteo.cerrado_por_id == admin.id
    with pytest.raises(ReglaNegocioError, match='aplicado'):
        _aplicar(conteo, admin)


def test_sobrante_entra_al_costo_promedio_y_por_lote(app, admin):
    producto = _con_lote()
    conteo = _iniciar(admin)
    with unidad_de_trabajo():
        conteos.capturar(conteo, {conteo.lineas[0].id: '5', conteo.lineas[1].id: '10.5'})
    _aplicar(conteo, admin)
    entrada = MovimientoInventario.query.filter_by(documento_tipo='conteo').one()
    assert (entrada.tipo, entrada.cantidad, entrada.lote.numero) == ('ajuste_entrada', Decimal('2.5'), 'L-B')
    assert entrada.costo_unitario == Decimal('6.0000') and existencias.disponible(producto) == Decimal('15.5')


def test_lineas_sin_contar_exigen_confirmacion_y_quedan_igual(app, admin):
    urea, _, _ = _producto()
    sulfato, _, _ = _producto(nombre='Sulfato', existencia='40')
    conteo = _iniciar(admin)
    _capturar(conteo, {'Urea 46%': '510'})
    with pytest.raises(ReglaNegocioError, match='Faltan 1 línea'):
        _aplicar(conteo, admin)
    assert conteo.estado == 'abierto'
    _aplicar(conteo, admin, incluir=True)
    assert existencias.disponible(urea) == Decimal('510') and existencias.disponible(sulfato) == Decimal('40')


def test_faltante_mayor_que_lo_que_queda_no_aplica_nada(app, admin):
    urea, saco, _ = _producto(existencia='300')
    conteo = _iniciar(admin)
    _vender(_abrir(admin), admin, [{'presentacion_id': saco.id, 'cantidad': '3'}], [{'forma': 'efectivo', 'monto': '135.60'}])
    _capturar(conteo, {'Urea 46%': '100'})            # faltan 200, pero ya solo quedan 0
    with pytest.raises(ReglaNegocioError, match='Urea 46%: no se puede restar 200'):
        _aplicar(conteo, admin)
    assert conteo.estado == 'abierto' and existencias.disponible(urea) == Decimal('0')


def test_captura_valida_y_permite_borrar(app, admin):
    _producto()
    conteo = _iniciar(admin)
    linea = conteo.lineas[0]
    for malo in ('-1', 'abc'):
        with pytest.raises(ReglaNegocioError), unidad_de_trabajo():
            conteos.capturar(conteo, {linea.id: malo})
    assert _capturar(conteo, {'Urea 46%': '1,250.5'}) == 1 and linea.contada == Decimal('1250.5')
    assert _capturar(conteo, {'Urea 46%': '1250.500'}) == 0
    assert _capturar(conteo, {'Urea 46%': ''}) == 1 and linea.contada is None


def test_conteo_por_categoria_y_cancelacion(app, admin):
    urea, _, _ = _producto()
    _producto(nombre='Sulfato')
    with unidad_de_trabajo():
        categoria = CategoriaProducto(nombre='Fertilizantes nitrogenados')
        db.session.add(categoria)
        db.session.flush()
        urea.categoria_id = categoria.id
    conteo = _iniciar(admin, categoria)
    assert [l.producto.nombre for l in conteo.lineas] == ['Urea 46%']
    assert conteo.descripcion == 'Conteo de Fertilizantes nitrogenados'
    with pytest.raises(ReglaNegocioError, match='motivo|por qué'), unidad_de_trabajo():
        conteos.cancelar(conteo, ' ', admin)
    with unidad_de_trabajo():
        conteos.cancelar(conteo, 'Se contará otro día', admin)
    assert conteo.estado == 'cancelado' and MovimientoInventario.query.filter_by(documento_tipo='conteo').count() == 0
    assert _iniciar(admin).numero == 2                       # la bodega quedó libre


def test_ajuste_individual_sigue_funcionando(app, admin):
    urea, _, _ = _producto()
    with unidad_de_trabajo():
        movimiento = existencias.ajustar(urea, _bodega(), '450', 'Saco roto', admin)
    assert movimiento.documento_tipo == 'ajuste' and existencias.disponible(urea) == Decimal('450')


def test_flujo_web_del_conteo(cliente_admin, admin):
    urea, _, _ = _producto()
    assert cliente_admin.get('/existencias/conteos').status_code == 200
    assert cliente_admin.get('/existencias/conteos/nuevo').status_code == 200
    r = cliente_admin.post('/existencias/conteos/nuevo', data={'bodega_id': _bodega().id, 'descripcion': 'Fin de mes'})
    conteo = ConteoFisico.query.one()
    assert r.status_code == 302 and r.headers['Location'].endswith(f'/existencias/conteos/{conteo.id}')
    hoja = cliente_admin.get(f'/existencias/conteos/{conteo.id}/hoja').get_data(as_text=True)
    assert 'Urea 46%' in hoja and '500.000' not in hoja                   # hoja a ciegas
    campo = f'contada_{conteo.lineas[0].id}'
    cliente_admin.post(f'/existencias/conteos/{conteo.id}', data={campo: '495'})
    pagina = cliente_admin.get(f'/existencias/conteos/{conteo.id}').get_data(as_text=True)
    assert '495.000' in pagina and '-5.000' in pagina
    cliente_admin.post(f'/existencias/conteos/{conteo.id}/aplicar', data={campo: '490'})
    db.session.refresh(conteo)
    assert conteo.estado == 'aplicado' and existencias.disponible(urea) == Decimal('490')


def test_aplicar_fallido_conserva_lo_capturado(cliente_admin, admin):
    _producto()
    _producto(nombre='Sulfato')
    cliente_admin.post('/existencias/conteos/nuevo', data={'bodega_id': _bodega().id})
    conteo = ConteoFisico.query.one()
    urea = next(l for l in conteo.lineas if l.producto.nombre == 'Urea 46%')
    r = cliente_admin.post(f'/existencias/conteos/{conteo.id}/aplicar', data={f'contada_{urea.id}': '499'},
                           follow_redirects=True)
    assert 'Faltan 1 línea' in r.get_data(as_text=True)
    db.session.refresh(urea)
    assert urea.contada == Decimal('499') and conteo.estado == 'abierto'


def test_cajero_no_hace_conteos(client, admin):
    crear_usuario('cajero', rol='Cajero')
    login(client, 'cajero')
    assert client.get('/existencias/conteos').status_code == 403
    assert client.post('/existencias/conteos/nuevo', data={'bodega_id': _bodega().id}).status_code == 403
