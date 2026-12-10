"""Caja: turnos (apertura con fondo, arqueo y cierre) y movimientos de efectivo.

Efectivo esperado en caja = fondo inicial + ventas cobradas en efectivo (no anuladas)
+ ingresos − retiros − devoluciones reintegradas en efectivo desde la caja. Al cerrar se guarda
una fotografía del arqueo; la diferencia (contado − esperado) queda registrada y exige una
observación si no es cero.
"""
from decimal import Decimal

from sqlalchemy import func

from app.extensions import db
from app.models import Devolucion, MovimientoCaja, PuntoVenta, TurnoCaja, Venta, VentaPago
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria
from app.utils.fechas import ahora
from app.utils.tipos import a_decimal

CERO = Decimal('0.00')


def monto(valor, nombre: str, permitir_cero: bool = True) -> Decimal:
    try:
        cantidad = a_decimal(valor, 2)
    except ValueError as exc:
        raise ReglaNegocioError(f'{nombre}: escribe un número válido.') from exc
    if cantidad is None:
        cantidad = CERO
    if cantidad < 0 or (cantidad == 0 and not permitir_cero):
        raise ReglaNegocioError(f'{nombre}: el monto debe ser mayor que cero.' if not permitir_cero
                                else f'{nombre}: el monto no puede ser negativo.')
    return cantidad


# ------------------------------------------------------------------ consultas

def turno_abierto(usuario) -> TurnoCaja | None:
    return TurnoCaja.query.filter_by(usuario_id=usuario.id, estado='abierto').first()


def turno_de_caja(punto: PuntoVenta) -> TurnoCaja | None:
    return TurnoCaja.query.filter_by(punto_venta_id=punto.id, estado='abierto').first()


def cajas_disponibles() -> list[PuntoVenta]:
    """Cajas activas sin turno abierto."""
    ocupadas = db.session.query(TurnoCaja.punto_venta_id).filter(TurnoCaja.estado == 'abierto')
    return (PuntoVenta.query.filter(PuntoVenta.activo.is_(True), PuntoVenta.id.not_in(ocupadas))
            .order_by(PuntoVenta.nombre).all())


def resumen(turno: TurnoCaja) -> dict:
    """Totales del turno por forma de pago y efectivo que debería haber en la caja."""
    por_forma = dict(
        db.session.query(VentaPago.forma, func.coalesce(func.sum(VentaPago.monto), 0))
        .join(Venta, VentaPago.venta_id == Venta.id)
        .filter(Venta.turno_id == turno.id, Venta.estado == 'completada')
        .group_by(VentaPago.forma).all())
    formas = {forma: a_decimal(por_forma.get(forma, 0), 2) for forma in VentaPago.FORMAS}
    ventas = Venta.query.filter_by(turno_id=turno.id)
    completadas = ventas.filter(Venta.estado == 'completada')
    total = a_decimal(db.session.query(func.coalesce(func.sum(Venta.total), 0))
                      .filter(Venta.turno_id == turno.id, Venta.estado == 'completada').scalar(), 2)
    ingresos = sum((m.monto for m in turno.movimientos if m.tipo == 'ingreso'), start=CERO)
    retiros = sum((m.monto for m in turno.movimientos if m.tipo == 'retiro'), start=CERO)
    devoluciones = a_decimal(db.session.query(func.coalesce(func.sum(Devolucion.total), 0))
                             .filter(Devolucion.turno_id == turno.id, Devolucion.forma_reintegro == 'efectivo')
                             .scalar(), 2)
    esperado = turno.fondo_inicial + formas['efectivo'] + ingresos - retiros - devoluciones
    return {'formas': formas, 'total_ventas': total, 'cantidad_ventas': completadas.count(),
            'anuladas': ventas.filter(Venta.estado == 'anulada').count(), 'ingresos': ingresos, 'retiros': retiros,
            'devoluciones': devoluciones, 'fondo': turno.fondo_inicial, 'efectivo_esperado': esperado}


# ------------------------------------------------------------------ operaciones

def abrir(punto: PuntoVenta, fondo_inicial, usuario) -> TurnoCaja:
    if punto is None or not punto.activo:
        raise ReglaNegocioError('Elige una caja activa.')
    if turno_abierto(usuario):
        raise ReglaNegocioError('Ya tienes un turno abierto: ciérralo antes de abrir otro.')
    otro = turno_de_caja(punto)
    if otro:
        raise ReglaNegocioError(f'{punto.nombre} ya tiene un turno abierto por {otro.usuario.nombre}.')
    turno = TurnoCaja(punto_venta=punto, usuario_id=usuario.id, fondo_inicial=monto(fondo_inicial, 'Fondo inicial'))
    db.session.add(turno)
    db.session.flush()
    auditoria.registrar('abrir', 'turno_caja', turno.id,
                        f'Turno abierto en {punto.nombre} con fondo de {turno.fondo_inicial}')
    return turno


def registrar_movimiento(turno: TurnoCaja, tipo: str, valor, motivo: str, usuario) -> MovimientoCaja:
    if not turno.abierto:
        raise ReglaNegocioError('El turno ya está cerrado.')
    if tipo not in MovimientoCaja.TIPOS:
        raise ReglaNegocioError('Tipo de movimiento no válido.')
    motivo = (motivo or '').strip()
    if not motivo:
        raise ReglaNegocioError('Indica el motivo del movimiento de efectivo.')
    importe = monto(valor, 'Monto', permitir_cero=False)
    if tipo == 'retiro' and importe > resumen(turno)['efectivo_esperado']:
        raise ReglaNegocioError('No hay tanto efectivo en la caja para retirar.')
    movimiento = MovimientoCaja(turno=turno, tipo=tipo, monto=importe, motivo=motivo[:255], usuario_id=usuario.id)
    db.session.add(movimiento)
    db.session.flush()
    auditoria.registrar(tipo, 'turno_caja', turno.id, f'{MovimientoCaja.TIPOS[tipo]} de {importe}: {motivo}')
    return movimiento


def cerrar(turno: TurnoCaja, efectivo_contado, observaciones: str, usuario) -> TurnoCaja:
    if not turno.abierto:
        raise ReglaNegocioError('El turno ya está cerrado.')
    contado = monto(efectivo_contado, 'Efectivo contado')
    datos = resumen(turno)
    diferencia = contado - datos['efectivo_esperado']
    observaciones = (observaciones or '').strip() or None
    if diferencia != 0 and not observaciones:
        raise ReglaNegocioError(f'Hay una diferencia de {diferencia} entre lo contado y lo esperado: '
                                'explícala en las observaciones.')
    # Todo el cierre en un solo UPDATE: el CHECK ``cierre_completo`` exige estado y arqueo juntos.
    with db.session.no_autoflush:
        turno.estado = 'cerrado'
        turno.cerrado_en = ahora()
        turno.cerrado_por_id = usuario.id
        turno.total_ventas = datos['total_ventas']
        turno.efectivo_esperado = datos['efectivo_esperado']
        turno.efectivo_contado = contado
        turno.diferencia = diferencia
        turno.observaciones = observaciones
    db.session.flush()
    auditoria.registrar('cerrar', 'turno_caja', turno.id,
                        f'Turno de {turno.punto_venta.nombre} cerrado: ventas {datos["total_ventas"]}, esperado '
                        f'{datos["efectivo_esperado"]}, contado {contado}, diferencia {diferencia}')
    return turno
