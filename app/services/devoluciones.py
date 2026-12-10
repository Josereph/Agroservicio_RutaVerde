"""Devoluciones de clientes sobre ventas completadas.

Reglas:
- Se puede devolver todo o parte de cada línea, sin superar lo vendido menos lo ya devuelto.
- Se puede registrar **haya o no un turno de caja abierto**. El reintegro en efectivo sale de la
  caja solo si quien la registra tiene su turno abierto (cuenta en el arqueo); si no, sale fuera
  de caja y queda registrado igual.
- El reintegro es proporcional al importe cobrado en la línea (incluye sus descuentos). Al
  devolver el saldo completo de una línea se reintegra exactamente lo que falta, sin centavos de más.
- Lo que «reingresa» vuelve a la existencia con el mismo costo con que se vendió; lo dañado no.
- Una venta con devoluciones ya no se anula.
"""
from decimal import ROUND_HALF_UP, Decimal

from app.extensions import db
from app.models import Devolucion, DevolucionLinea, MovimientoInventario, Venta, VentaLinea
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria, caja, existencias
from app.services.ventas import desglose
from app.utils.tipos import a_decimal

CERO = Decimal('0.00')


def _cantidad(valor, descripcion: str) -> Decimal:
    try:
        cantidad = a_decimal(valor, 3)
    except ValueError as exc:
        raise ReglaNegocioError(f'{descripcion}: cantidad no válida.') from exc
    if cantidad is None or cantidad < 0:
        raise ReglaNegocioError(f'{descripcion}: la cantidad no puede ser negativa.')
    return cantidad


def _lote_vendido(venta: Venta, linea: VentaLinea):
    """Lote al que regresa la mercadería: el último del que salió en esa venta."""
    movimiento = (MovimientoInventario.query
                  .filter_by(documento_tipo='venta', documento_id=venta.id, producto_id=linea.producto_id,
                             tipo='venta')
                  .order_by(MovimientoInventario.id.desc()).first())
    return movimiento.lote if movimiento else None


def registrar(venta: Venta, lineas: list[dict], datos: dict, usuario) -> Devolucion:
    """``lineas``: venta_linea_id, cantidad (en presentaciones), reingresa. ``datos``: motivo, forma, referencia."""
    if venta.estado != 'completada':
        raise ReglaNegocioError('Solo se pueden devolver productos de ventas completadas.')
    motivo = (datos.get('motivo') or '').strip()
    if not motivo:
        raise ReglaNegocioError('Indica el motivo de la devolución.')
    forma = datos.get('forma') or 'efectivo'
    if forma not in Devolucion.FORMAS:
        raise ReglaNegocioError('Forma de reintegro no válida.')

    propias = {linea.id: linea for linea in venta.lineas}
    detalle = []
    for dato in lineas:
        linea = propias.get(int(dato.get('venta_linea_id') or 0))
        if linea is None:
            raise ReglaNegocioError('Una de las líneas no pertenece a esta venta.')
        cantidad = _cantidad(dato.get('cantidad'), linea.descripcion)
        if cantidad == 0:
            continue
        restante = linea.cantidad - linea.cantidad_devuelta
        if cantidad > restante:
            raise ReglaNegocioError(f'{linea.descripcion}: se vendieron {linea.cantidad:f} y quedan '
                                    f'{restante:f} por devolver.')
        saldo = linea.total - linea.total_devuelto
        total = saldo if cantidad == restante else min(
            (linea.total * cantidad / linea.cantidad).quantize(Decimal('0.01'), ROUND_HALF_UP), saldo)
        detalle.append((linea, cantidad, total, bool(dato.get('reingresa', True))))
    if not detalle:
        raise ReglaNegocioError('Indica la cantidad que el cliente devuelve.')

    gravado = sum((t for l, _, t, _ in detalle if l.impuesto == 'gravado'), start=CERO)
    exento = sum((t for l, _, t, _ in detalle if l.impuesto != 'gravado'), start=CERO)
    total = gravado + exento
    if total <= 0:
        raise ReglaNegocioError('La devolución no tiene importe que reintegrar.')

    turno = caja.turno_abierto(usuario) if forma == 'efectivo' else None
    if turno is not None and total > caja.resumen(turno)['efectivo_esperado']:
        raise ReglaNegocioError(f'No hay {total} en efectivo en tu caja: reintegra con otra forma o registra '
                                'antes un ingreso de efectivo.')

    devolucion = Devolucion(venta=venta, codigo=f'{venta.codigo}-D{len(venta.devoluciones) + 1}', turno=turno,
                            forma_reintegro=forma, referencia=(datos.get('referencia') or '').strip()[:60] or None,
                            gravado=gravado, exento=exento, iva=desglose(gravado), total=total,
                            motivo=motivo[:255], usuario_id=usuario.id)
    db.session.add(devolucion)
    db.session.flush()
    costo = Decimal('0')
    for linea, cantidad, importe, reingresa in detalle:
        db.session.add(DevolucionLinea(devolucion=devolucion, venta_linea=linea, cantidad=cantidad, total=importe,
                                       costo_unitario=linea.costo_unitario, reingresa=reingresa))
        if reingresa:
            base = a_decimal(cantidad * linea.factor, 3)
            existencias.entrada(linea.producto, venta.bodega, base, linea.costo_unitario, 'devolucion_venta',
                                usuario, f'Devolución {devolucion.codigo}: {motivo}', _lote_vendido(venta, linea),
                                ('devolucion', devolucion.id))
            costo += base * linea.costo_unitario
    devolucion.costo_total = costo.quantize(Decimal('0.01'), ROUND_HALF_UP)
    db.session.flush()
    fuera = ' (fuera de caja)' if forma == 'efectivo' and turno is None else ''
    auditoria.registrar('devolver', 'venta', venta.id,
                        f'Devolución {devolucion.codigo} de {total} en {Devolucion.FORMAS[forma].lower()}{fuera}: '
                        f'{motivo}')
    return devolucion

