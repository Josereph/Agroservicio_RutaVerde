# app/services/inventario.py
from decimal import Decimal

from sqlalchemy import BigInteger, literal

from app.extensions import db
from app.models import InventarioItem, InventarioMovimiento
from app.services import ReglaNegocioError, auditoria
from app.utils.tipos import a_decimal


def registrar_movimiento(item: InventarioItem, tipo: str, cantidad, motivo: str, usuario,
                         costo_unitario=None, mantenimiento=None) -> InventarioMovimiento:
    """Entrada (+), salida (−) o ajuste (±). Nunca deja existencias negativas.

    El stock se actualiza con una sentencia condicional para que dos
    operaciones simultáneas no puedan dejarlo por debajo de cero.
    """
    if tipo not in InventarioMovimiento.TIPOS:
        raise ReglaNegocioError('Tipo de movimiento no válido.')
    cantidad = a_decimal(cantidad, 3)
    if cantidad is None or cantidad == 0:
        raise ReglaNegocioError('La cantidad debe ser distinta de cero.')
    if tipo in {'entrada', 'salida'} and cantidad < 0:
        raise ReglaNegocioError('La cantidad debe ser positiva.')
    if not (motivo or '').strip():
        raise ReglaNegocioError('Indica el motivo del movimiento.')
    if not item.activo:
        raise ReglaNegocioError('El artículo está inactivo.')
    delta = -cantidad if tipo == 'salida' else cantidad

    # La columna guarda milésimas; el literal se tipa como entero para que no se reescale.
    delta_entero = literal(int(delta * Decimal(1000)), BigInteger)
    tabla = InventarioItem.__table__
    db.session.flush()
    resultado = db.session.execute(
        tabla.update()
        .where(tabla.c.id == item.id, tabla.c.stock_actual + delta_entero >= literal(0, BigInteger))
        .values(stock_actual=tabla.c.stock_actual + delta_entero)
    )
    if resultado.rowcount != 1:
        db.session.refresh(item)
        raise ReglaNegocioError(f'Existencias insuficientes de {item.codigo}: disponible '
                                f'{item.stock_actual} {item.unidad}, solicitado {abs(delta)}.')
    db.session.refresh(item)
    costo = a_decimal(costo_unitario, 2)
    if tipo == 'entrada' and costo is not None and costo > 0:
        item.costo_unitario = costo
    movimiento = InventarioMovimiento(
        item_id=item.id, tipo=tipo, cantidad=delta, stock_resultante=item.stock_actual,
        costo_unitario=costo if costo is not None else item.costo_unitario,
        motivo=motivo.strip()[:255], usuario_id=usuario.id,
        mantenimiento_id=getattr(mantenimiento, 'id', None),
    )
    db.session.add(movimiento)
    db.session.flush()
    auditoria.registrar(f'inventario_{tipo}', 'inventario_item', item.id,
                        f'{item.codigo}: {InventarioMovimiento.TIPOS[tipo]} de {delta} {item.unidad}. {motivo}')
    return movimiento


CAMPOS_ITEM = ('codigo', 'descripcion', 'categoria', 'unidad', 'stock_minimo', 'costo_unitario', 'activo')


def guardar_item(item: InventarioItem | None, datos: dict) -> InventarioItem:
    """Crea (``item`` None) o actualiza un artículo del catálogo. El stock solo cambia con movimientos."""
    datos = {c: datos[c] for c in CAMPOS_ITEM if c in datos}
    duplicado = InventarioItem.query.filter(InventarioItem.codigo == datos['codigo'])
    if item is not None:
        duplicado = duplicado.filter(InventarioItem.id != item.id)
    if duplicado.first():
        raise ReglaNegocioError('Ya existe un artículo con ese código.')
    if item is None:
        item = InventarioItem(**datos)
        db.session.add(item)
        db.session.flush()
        auditoria.registrar('crear', 'inventario_item', item.id, f'Artículo {item.codigo} creado')
    else:
        auditoria.registrar_cambios(item, datos, 'inventario_item', f'Artículo {item.codigo} editado')
    return item
