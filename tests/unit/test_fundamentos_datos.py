"""Fundamentos de datos de la Fase 2: precisión, conversiones, identidad, integridad,
versionado, bandeja de salida e idempotencia."""
import json
from datetime import date
from decimal import Decimal

import pytest
from flask import Blueprint
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.extensions import db
from app.models import (Cliente, ClaveIdempotencia, EventoSalida, Gasto, Instalacion, InventarioItem,
                        InventarioMovimiento, Servicio, UnidadMedida)
from app.nucleo.contexto import ContextoOperacion, establecer_contexto
from app.nucleo.errores import OperacionDuplicada, ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import inventario, sincronizacion, unidades
from app.utils import identificadores
from app.utils.tipos import a_decimal
from tests.conftest import datos_servicio, login


# ------------------------------------------------------------------ precisión numérica

def test_dinero_exacto_y_redondeo_mitad_hacia_arriba(app, admin):
    with unidad_de_trabajo():
        gastos = [Gasto(fecha=date.today(), categoria='otro', descripcion='x', monto=Decimal('0.10'))
                  for _ in range(3)]
        db.session.add_all(gastos)
    db.session.expire_all()
    assert sum(g.monto for g in Gasto.query) == Decimal('0.30')          # en float sería 0.30000000000000004
    assert a_decimal('2.345') == Decimal('2.35') and a_decimal('2.344') == Decimal('2.34')
    assert a_decimal('-2.345') == Decimal('-2.35')
    with pytest.raises(ValueError):
        a_decimal('doce')


def test_cantidades_con_tres_decimales_exactos(app):
    item = InventarioItem(codigo='X-1', descripcion='Prueba', stock_actual=Decimal('0.001'))
    db.session.add(item)
    db.session.commit()
    db.session.expire_all()
    assert db.session.get(InventarioItem, item.id).stock_actual == Decimal('0.001')
    almacenado = db.session.execute(text('SELECT stock_actual FROM inventario_items WHERE id = :i'),
                                    {'i': item.id}).scalar()
    assert almacenado == 1                                                 # entero escalado ×1000


# ------------------------------------------------------------------ unidades y conversiones

@pytest.mark.parametrize('cantidad, de, a, esperado', [
    ('1', 'lb', 'kg', '0.454'), ('1', 'qq', 'kg', '45.359'), ('100', 'lb', 'qq', '1.000'),
    ('2.5', 'kg', 'g', '2500.000'), ('1', 'gal', 'l', '3.785'), ('1', 'ha', 'm2', '10000.000'),
    ('1', 'docena', 'u', '12.000'), ('1', 'arroba', 'lb', '25.000'), ('0', 'kg', 'lb', '0.000'),
])
def test_conversiones_exactas(app, cantidad, de, a, esperado):
    assert unidades.convertir(cantidad, de, a) == Decimal(esperado)


def test_conversion_redondea_una_sola_vez(app):
    # 1 oz = 28.349523125 g → en kg con 6 decimales: 0.028350 (no 0.028 por redondeos intermedios)
    assert unidades.convertir('1', 'oz', 'kg', escala=6) == Decimal('0.028350')
    ida = unidades.convertir('7', 'lb', 'g', escala=9)
    assert unidades.convertir(ida, 'g', 'lb', escala=9) == Decimal('7.000000000')


def test_conversion_entre_magnitudes_distintas_se_rechaza(app):
    with pytest.raises(ReglaNegocioError, match='No se puede convertir'):
        unidades.convertir('1', 'kg', 'l')
    with pytest.raises(ReglaNegocioError, match='desconocida'):
        unidades.convertir('1', 'kg', 'saco')


def test_unidades_convencionales_se_identifican(app):
    assert unidades.conversion_exacta('kg', 'lb') is True
    assert unidades.conversion_exacta('mz', 'ha') is False
    assert UnidadMedida.query.count() == len(unidades.UNIDADES)


def test_catalogo_de_unidades_es_idempotente(app):
    antes = UnidadMedida.query.count()
    unidades.asegurar_catalogo()
    db.session.commit()
    assert UnidadMedida.query.count() == antes


# ------------------------------------------------------------------ identificadores

def test_uuid_v7_valido_unico_y_ordenado():
    valores = [identificadores.nuevo_uuid() for _ in range(200)]
    assert len(set(valores)) == 200 and all(identificadores.es_uuid(v) and v[14] == '7' for v in valores)
    compatible = [str(identificadores._uuid7_compatible()) for _ in range(50)]
    assert all(identificadores.es_uuid(v) and v[14] == '7' and v[19] in '89ab' for v in compatible)
    assert [v[:13] for v in compatible] == sorted(v[:13] for v in compatible)   # prefijo temporal ordenado
    assert not identificadores.es_uuid('no-es-uuid')


def test_registros_reciben_uuid_inmutable_y_unico(app, datos):
    cliente = datos['cliente']
    assert identificadores.es_uuid(cliente.uuid)
    otro = Cliente(tipo='particular', nombre='Otro', uuid=cliente.uuid)
    db.session.add(otro)
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()


# ------------------------------------------------------------------ integridad en la base

@pytest.mark.parametrize('sentencia', [
    "UPDATE servicios SET estado = 'perdido'",
    "UPDATE servicios SET destino_id = origen_id",
    "UPDATE vehiculos SET estado = 'volando'",
    "UPDATE clientes SET tipo = 'gobierno'",
    "UPDATE vehiculos SET km_actual = -1",
    "UPDATE servicios SET precio_acordado = -100",
])
def test_restricciones_check_rechazan_datos_invalidos(servicio, sentencia):
    with pytest.raises(IntegrityError):
        db.session.execute(text(sentencia))
    db.session.rollback()


def test_movimiento_de_salida_debe_ser_negativo(app, admin):
    item = InventarioItem(codigo='M-1', descripcion='x')
    db.session.add(item)
    db.session.flush()
    db.session.add(InventarioMovimiento(item_id=item.id, tipo='salida', cantidad=Decimal('2'),
                                        stock_resultante=Decimal('0'), motivo='x'))
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()


def test_integridad_referencial_activa(datos):
    with pytest.raises(IntegrityError):
        db.session.execute(text('UPDATE servicios SET cliente_id = 9999'))
        db.session.add(Servicio(**datos_servicio(datos, cliente_id=9999), codigo='RV-FK'))
        db.session.flush()
    db.session.rollback()


def test_borrar_un_cliente_con_historial_lo_impide_la_base(servicio):
    with pytest.raises(IntegrityError):
        db.session.execute(text('DELETE FROM clientes WHERE id = :i'), {'i': servicio.cliente_id})
    db.session.rollback()
    assert db.session.get(Servicio, servicio.id) is not None


def test_instalacion_es_unica(app):
    instalacion = db.session.get(Instalacion, 1)
    assert instalacion is not None and identificadores.es_uuid(instalacion.uuid)
    db.session.add(Instalacion(id=2))
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()


# ------------------------------------------------------------------ transacciones

def test_operacion_fallida_no_deja_cambios_parciales(app, admin):
    with unidad_de_trabajo():
        item = InventarioItem(codigo='T-1', descripcion='Filtro', costo_unitario=Decimal('5'))
        db.session.add(item)
        db.session.flush()
        inventario.registrar_movimiento(item, 'entrada', '3', 'Compra', admin)
    with pytest.raises(ReglaNegocioError):
        with unidad_de_trabajo():
            inventario.registrar_movimiento(item, 'salida', '1', 'Uso', admin)     # válida
            inventario.registrar_movimiento(item, 'salida', '5', 'Uso', admin)     # deja negativo: falla
    db.session.expire_all()
    assert item.stock_actual == Decimal('3.000')
    assert item.movimientos.count() == 1


# ------------------------------------------------------------------ control optimista de versión

def test_edicion_concurrente_detectada(app, datos):
    cliente = datos['cliente']
    assert cliente.version == 1
    # Otra sesión guarda un cambio sobre la misma fila.
    db.session.execute(text('UPDATE clientes SET nombre = :n, version = version + 1 WHERE id = :i'),
                       {'n': 'Cambio ajeno', 'i': cliente.id})
    cliente.telefono = '7777-0000'
    with pytest.raises(StaleDataError):
        db.session.flush()
    db.session.rollback()


def test_edicion_concurrente_en_la_web_se_informa_como_conflicto(app, datos):
    bp = Blueprint('prueba_version', __name__)

    @bp.route('/prueba/version', methods=['POST'])
    def editar():
        cliente = db.session.get(Cliente, datos['cliente'].id)
        db.session.execute(text('UPDATE clientes SET version = version + 1 WHERE id = :i'), {'i': cliente.id})
        cliente.telefono = '1'
        db.session.flush()
        return 'no debe llegar'

    app.register_blueprint(bp)
    cliente_web = app.test_client()
    login(cliente_web)
    respuesta = cliente_web.post('/prueba/version', follow_redirects=True)
    assert 'Otra persona modificó este registro' in respuesta.get_data(as_text=True)


# ------------------------------------------------------------------ bandeja de salida

def test_evento_se_confirma_con_la_operacion(app, datos):
    establecer_contexto(ContextoOperacion(usuario_nombre='admin', origen='web'))
    with unidad_de_trabajo():
        cliente = datos['cliente']
        cliente.telefono = '2233-4455'
        db.session.flush()
        sincronizacion.registrar_evento('cliente.actualizado', cliente,
                                        {'telefono': cliente.telefono, 'saldo': Decimal('10.50')})
    evento = EventoSalida.query.one()
    assert (evento.estado, evento.entidad_tipo, evento.entidad_uuid, evento.entidad_version) == \
        ('pendiente', 'cliente', cliente.uuid, 2)
    assert evento.instalacion_uuid == db.session.get(Instalacion, 1).uuid
    assert evento.origen == 'web' and evento.usuario_nombre == 'admin' and evento.intentos == 0
    assert json.loads(evento.carga) == {'saldo': '10.50', 'telefono': '2233-4455'}   # decimal exacto como texto
    assert identificadores.es_uuid(evento.uuid)
    assert sincronizacion.pendientes() == [evento]


def test_evento_se_revierte_con_la_operacion(app, datos):
    with pytest.raises(ReglaNegocioError):
        with unidad_de_trabajo():
            sincronizacion.registrar_evento('cliente.creado', datos['cliente'], {'nombre': 'x'})
            raise ReglaNegocioError('falla la operación de negocio')
    assert EventoSalida.query.count() == 0


def test_evento_requiere_tipo_declarado_y_entidad_con_uuid(app, datos):
    with pytest.raises(ReglaNegocioError, match='no declarado'):
        sincronizacion.registrar_evento('cliente.borrado', datos['cliente'], {})
    with pytest.raises(ReglaNegocioError, match='identidad global'):
        sincronizacion.registrar_evento('cliente.creado', object(), {})


def test_estado_de_evento_restringido(app, datos):
    with unidad_de_trabajo():
        sincronizacion.registrar_evento('cliente.creado', datos['cliente'], {})
    with pytest.raises(IntegrityError):
        db.session.execute(text("UPDATE eventos_salida SET estado = 'perdido'"))
    db.session.rollback()


# ------------------------------------------------------------------ idempotencia

def test_clave_de_idempotencia_impide_duplicados(app, datos):
    clave = 'venta-0001-terminal-a'
    with unidad_de_trabajo():
        sincronizacion.registrar_operacion('cliente.crear', clave, datos['cliente'], datos['admin'])
    with pytest.raises(OperacionDuplicada) as info:
        sincronizacion.registrar_operacion('cliente.crear', clave, datos['cliente'])
    assert info.value.detalle['entidad_uuid'] == datos['cliente'].uuid
    assert info.value.codigo_http == 409
    # La misma clave en otra operación es independiente.
    with unidad_de_trabajo():
        sincronizacion.registrar_operacion('cobro.registrar', clave, datos['cliente'])
    assert ClaveIdempotencia.query.count() == 2


def test_clave_queda_libre_si_la_operacion_se_revierte(app, datos):
    with pytest.raises(ReglaNegocioError):
        with unidad_de_trabajo():
            sincronizacion.registrar_operacion('cliente.crear', 'clave-revertida', datos['cliente'])
            raise ReglaNegocioError('falla')
    assert sincronizacion.operacion_registrada('cliente.crear', 'clave-revertida') is None


def test_clave_con_formato_invalido(app, datos):
    with pytest.raises(ReglaNegocioError, match='no válida'):
        sincronizacion.registrar_operacion('cliente.crear', 'corta', datos['cliente'])
