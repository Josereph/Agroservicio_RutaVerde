"""Inventario (sin existencias negativas) y finanzas operativas (sin cobros en exceso)."""
from datetime import date
from decimal import Decimal

import pytest

from app.models import Gasto, InventarioItem, InventarioMovimiento, Mantenimiento
from app.services import ReglaNegocioError, finanzas, inventario
from app.services import mantenimiento as svc_mant
from app.utils.tipos import a_decimal


def _item(db):
    item = InventarioItem(codigo='FIL-01', descripcion='Filtro de aceite', unidad='unidad',
                          costo_unitario=Decimal('12.50'), stock_minimo=Decimal('2'))
    db.session.add(item)
    db.session.commit()
    return item


def test_decimal_exacto_en_sqlite(db, admin):
    item = InventarioItem(codigo='X', descripcion='x', costo_unitario=Decimal('0.10') + Decimal('0.20'))
    db.session.add(item)
    db.session.commit()
    db.session.expire_all()
    assert db.session.get(InventarioItem, item.id).costo_unitario == Decimal('0.30')
    assert a_decimal('2.345') == Decimal('2.35')


def test_entrada_y_salida(db, admin):
    item = _item(db)
    inventario.registrar_movimiento(item, 'entrada', '10', 'Compra factura 001', admin, costo_unitario='13.00')
    inventario.registrar_movimiento(item, 'salida', '3', 'Consumo', admin)
    db.session.commit()
    assert item.stock_actual == Decimal('7.000')
    assert item.costo_unitario == Decimal('13.00')
    movimientos = InventarioMovimiento.query.filter_by(item_id=item.id).order_by(InventarioMovimiento.id).all()
    assert [m.stock_resultante for m in movimientos] == [Decimal('10'), Decimal('7')]


def test_no_permite_existencias_negativas(db, admin):
    item = _item(db)
    inventario.registrar_movimiento(item, 'entrada', '1', 'Inicial', admin)
    db.session.commit()
    with pytest.raises(ReglaNegocioError, match='insuficientes'):
        inventario.registrar_movimiento(item, 'salida', '2', 'Consumo', admin)
    db.session.rollback()
    assert db.session.get(InventarioItem, item.id).stock_actual == Decimal('1')


def test_movimiento_requiere_motivo(db, admin):
    with pytest.raises(ReglaNegocioError):
        inventario.registrar_movimiento(_item(db), 'entrada', '1', '  ', admin)


def test_cobro_no_supera_saldo(servicio, datos, db):
    with pytest.raises(ReglaNegocioError, match='saldo'):
        finanzas.registrar_cobro(servicio, {'fecha': date.today(), 'monto': Decimal('150.01'), 'metodo': 'efectivo'},
                                 datos['admin'])
    finanzas.registrar_cobro(servicio, {'fecha': date.today(), 'monto': Decimal('100'), 'metodo': 'efectivo'}, datos['admin'])
    db.session.commit()
    assert finanzas.saldo_servicio(servicio) == Decimal('50.00')
    assert finanzas.estado_cobro(servicio) == 'parcial'


def test_anulacion_conserva_registro(servicio, datos, db):
    cobro = finanzas.registrar_cobro(servicio, {'fecha': date.today(), 'monto': Decimal('150'), 'metodo': 'transferencia'},
                                     datos['admin'])
    db.session.commit()
    assert finanzas.estado_cobro(servicio) == 'pagado'
    with pytest.raises(ReglaNegocioError):
        finanzas.anular(cobro, '', datos['admin'])
    finanzas.anular(cobro, 'Transferencia rechazada por el banco', datos['admin'])
    db.session.commit()
    assert cobro.anulado and finanzas.saldo_servicio(servicio) == Decimal('150.00')


def test_mantenimiento_consume_inventario_y_genera_gasto(datos, db):
    admin = datos['admin']
    item = _item(db)
    inventario.registrar_movimiento(item, 'entrada', '5', 'Compra', admin)
    mant = Mantenimiento(vehiculo=datos['vehiculo'], tipo='preventivo', descripcion='Servicio 10,000 km',
                         fecha_programada=date.today(), costo_mano_obra=Decimal('20'))
    db.session.add(mant)
    db.session.flush()
    svc_mant.iniciar(mant, admin)
    assert datos['vehiculo'].estado == 'en_mantenimiento'
    svc_mant.agregar_repuesto(mant, item, '2', admin)
    svc_mant.completar(mant, 1000, None, None, None, admin)
    db.session.commit()
    assert item.stock_actual == Decimal('3')
    gasto = Gasto.query.filter_by(mantenimiento_id=mant.id).one()
    assert gasto.monto == Decimal('45.00')  # 20 + 2 × 12.50
    # El vehículo sigue bloqueado hasta su liberación explícita.
    assert datos['vehiculo'].estado == 'en_mantenimiento'
    svc_mant.liberar_vehiculo(datos['vehiculo'], 'Revisado', admin)
    assert datos['vehiculo'].estado == 'disponible'
    with pytest.raises(ReglaNegocioError):
        finanzas.anular(gasto, 'No corresponde', admin)
