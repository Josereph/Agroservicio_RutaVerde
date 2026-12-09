"""H1 — Estructura empresarial: empresa, sucursales, bodegas y cajas."""
import pytest

from app.extensions import db
from app.models import Bodega, Empresa, PuntoVenta, Sucursal
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import configuracion
from app.services import empresa as svc
from app.services.inicializacion import inicializar_datos
from tests.conftest import crear_usuario, login


def test_la_instalacion_crea_la_estructura_minima(app):
    empresa = svc.empresa_actual()
    assert Empresa.query.count() == 1 and empresa.uuid
    sucursal = Sucursal.query.one()
    assert sucursal.tipo == 'casa_matriz' and sucursal.empresa_id == empresa.id
    caja = PuntoVenta.query.one()
    assert caja.nombre == 'Caja 1' and caja.prefijo == 'C1' and caja.bodega.sucursal_id == sucursal.id


def test_estructura_es_idempotente(app):
    inicializar_datos()
    svc.asegurar_estructura()
    db.session.commit()
    assert (Empresa.query.count(), Sucursal.query.count(), Bodega.query.count(), PuntoVenta.query.count()) == \
        (1, 1, 1, 1)


def test_datos_de_empresa_se_reflejan_en_la_configuracion(app, admin):
    with unidad_de_trabajo():
        svc.actualizar_empresa({'nombre_comercial': 'Agro El Surco', 'nit': '0614-010190-101-1',
                                'nrc': '123456-7', 'telefono': '2222-3333'})
    assert configuracion.obtener('empresa_nombre') == 'Agro El Surco'
    assert configuracion.obtener('empresa_telefono') == '2222-3333'
    assert svc.empresa_actual().version == 2


def test_nombre_comercial_obligatorio(app):
    with pytest.raises(ReglaNegocioError):
        svc.actualizar_empresa({'nombre_comercial': '  '})


def test_tres_cajas_con_prefijos_distintos(app):
    sucursal = Sucursal.query.one()
    bodega = sucursal.bodegas[0]
    with unidad_de_trabajo():
        svc.guardar_punto_venta(sucursal, {'nombre': 'Caja 2', 'prefijo': 'c2', 'bodega_id': bodega.id})
        svc.guardar_punto_venta(sucursal, {'nombre': 'Caja 3', 'prefijo': 'C3', 'bodega_id': bodega.id})
    assert sorted(p.prefijo for p in PuntoVenta.query) == ['C1', 'C2', 'C3']   # se normaliza a mayúsculas
    with pytest.raises(ReglaNegocioError, match='prefijo'):
        svc.guardar_punto_venta(sucursal, {'nombre': 'Caja 4', 'prefijo': 'C1', 'bodega_id': bodega.id})


def test_caja_no_descuenta_de_bodega_de_otra_sucursal(app):
    with unidad_de_trabajo():
        otra = svc.guardar_sucursal({'nombre': 'Sucursal Norte', 'tipo': 'sucursal'})
    assert len(otra.bodegas) == 1                                   # se crea con su bodega principal
    casa = Sucursal.query.filter_by(tipo='casa_matriz').one()
    with pytest.raises(ReglaNegocioError, match='misma sucursal'):
        svc.guardar_punto_venta(casa, {'nombre': 'Caja X', 'prefijo': 'X1', 'bodega_id': otra.bodegas[0].id})


def test_no_se_desactiva_la_ultima_sucursal_ni_una_bodega_en_uso(app):
    sucursal = Sucursal.query.one()
    with pytest.raises(ReglaNegocioError, match='al menos una sucursal'):
        svc.guardar_sucursal({'nombre': sucursal.nombre, 'tipo': sucursal.tipo, 'activo': False}, sucursal)
    with pytest.raises(ReglaNegocioError, match='caja activa'):
        svc.guardar_bodega(sucursal, {'nombre': 'Bodega principal', 'activo': False}, sucursal.bodegas[0])


def test_correlativo_por_caja_y_sin_consumir_si_se_revierte(app):
    caja = PuntoVenta.query.one()
    with unidad_de_trabajo():
        assert svc.siguiente_numero(caja) == 1
        assert svc.siguiente_numero(caja) == 2
    with pytest.raises(RuntimeError):
        with unidad_de_trabajo():
            assert svc.siguiente_numero(caja) == 3
            raise RuntimeError('falla la venta')
    db.session.expire_all()
    assert db.session.get(PuntoVenta, caja.id).ultimo_numero == 2


def test_pantallas_de_empresa(cliente_admin):
    for url in ('/empresa/', '/empresa/editar', '/empresa/sucursales/nueva', '/empresa/sucursales/1/editar',
                '/empresa/sucursales/1/bodegas/nueva', '/empresa/bodegas/1/editar',
                '/empresa/sucursales/1/cajas/nueva', '/empresa/cajas/1/editar'):
        assert cliente_admin.get(url).status_code == 200, url
    respuesta = cliente_admin.post('/empresa/sucursales/1/cajas/nueva',
                                   data={'nombre': 'Caja 2', 'prefijo': 'C2', 'bodega_id': 1, 'activo': 'y'})
    assert respuesta.status_code == 302
    assert 'Caja 2' in cliente_admin.get('/empresa/').get_data(as_text=True)


def test_solo_el_administrador_gestiona_la_empresa(client, app):
    crear_usuario('supervisor', rol='Supervisor')
    login(client, 'supervisor')
    assert client.get('/empresa/').status_code == 403
