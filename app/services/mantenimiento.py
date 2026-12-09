# app/services/mantenimiento.py
"""Mantenimiento vehicular.

Un mantenimiento con ``bloquea_vehiculo`` pone el vehículo en estado
«en mantenimiento» al iniciarse y lo mantiene así hasta que un usuario con el
permiso ``mantenimiento.liberar`` lo libera expresamente.
"""
from app.extensions import db
from app.models import Mantenimiento, MantenimientoRepuesto, Servicio
from app.services import ReglaNegocioError, auditoria, finanzas, inventario
from app.utils.fechas import ahora


CAMPOS_PROGRAMAR = ('vehiculo_id', 'tipo', 'fecha_programada', 'descripcion', 'taller', 'responsable',
                    'costo_mano_obra', 'bloquea_vehiculo')


def programar(datos: dict, usuario) -> Mantenimiento:
    mant = Mantenimiento(creado_por_id=getattr(usuario, 'id', None),
                         **{c: datos[c] for c in CAMPOS_PROGRAMAR if c in datos})
    if mant.vehiculo_id is None:
        raise ReglaNegocioError('Selecciona el vehículo.')
    db.session.add(mant)
    db.session.flush()
    auditoria.registrar('crear', 'mantenimiento', mant.id, f'Mantenimiento programado para {mant.vehiculo.placa}')
    return mant


def iniciar(mant: Mantenimiento, usuario):
    if mant.estado != 'programado':
        raise ReglaNegocioError('Solo se inician mantenimientos programados.')
    vehiculo = mant.vehiculo
    if mant.bloquea_vehiculo:
        en_curso = vehiculo.servicios.filter(Servicio.estado.in_(['en_transito', 'con_incidencia'])).count()
        if en_curso:
            raise ReglaNegocioError('El vehículo está en un servicio en curso; finalízalo antes de iniciar el mantenimiento.')
        vehiculo.estado = 'en_mantenimiento'
    mant.estado = 'en_proceso'
    mant.fecha_inicio = ahora()
    auditoria.registrar('iniciar_mantenimiento', 'mantenimiento', mant.id,
                        f'Mantenimiento iniciado en {vehiculo.placa}')


def agregar_repuesto(mant: Mantenimiento, item, cantidad, usuario) -> MantenimientoRepuesto:
    if mant.estado not in {'programado', 'en_proceso'}:
        raise ReglaNegocioError('Solo se agregan repuestos a mantenimientos programados o en proceso.')
    movimiento = inventario.registrar_movimiento(
        item, 'salida', cantidad, f'Consumo en mantenimiento #{mant.id} ({mant.vehiculo.placa})',
        usuario, mantenimiento=mant)
    repuesto = MantenimientoRepuesto(mantenimiento=mant, item=item, cantidad=-movimiento.cantidad,
                                     costo_unitario=item.costo_unitario, movimiento_id=movimiento.id)
    db.session.add(repuesto)
    return repuesto


def completar(mant: Mantenimiento, km_registro, observaciones, proximo_fecha, proximo_km, usuario):
    if mant.estado not in {'programado', 'en_proceso'}:
        raise ReglaNegocioError('El mantenimiento ya fue cerrado.')
    vehiculo = mant.vehiculo
    if km_registro is not None:
        if km_registro < vehiculo.km_actual:
            raise ReglaNegocioError(f'El kilometraje ({km_registro}) no puede ser menor que el actual del vehículo '
                                    f'({vehiculo.km_actual}).')
        vehiculo.km_actual = km_registro
        mant.km_registro = km_registro
    if proximo_km is not None and proximo_km <= (mant.km_registro or vehiculo.km_actual):
        raise ReglaNegocioError('El próximo kilometraje de mantenimiento debe ser mayor que el actual.')
    if proximo_fecha is not None and proximo_fecha <= ahora().date():
        raise ReglaNegocioError('La próxima fecha de mantenimiento debe ser futura.')
    if mant.fecha_inicio is None:
        mant.fecha_inicio = ahora()
    mant.estado = 'completado'
    mant.fecha_realizada = ahora()
    if observaciones:
        mant.observaciones = observaciones
    mant.proximo_fecha, mant.proximo_km = proximo_fecha, proximo_km
    if mant.bloquea_vehiculo and vehiculo.estado == 'disponible':
        # Mantenimiento completado sin haberse iniciado: el vehículo sigue requiriendo liberación.
        vehiculo.estado = 'en_mantenimiento'

    total = mant.costo_total
    if total > 0:
        # El gasto pertenece al dominio Finanzas: se registra a través de su servicio.
        finanzas.registrar_gasto({
            'fecha': mant.fecha_realizada.date(), 'categoria': 'mantenimiento', 'monto': total,
            'descripcion': f'Mantenimiento {Mantenimiento.TIPOS[mant.tipo].lower()} #{mant.id}: {mant.descripcion[:150]}',
            'vehiculo_id': vehiculo.id, 'mantenimiento_id': mant.id,
        }, usuario)
    auditoria.registrar('completar_mantenimiento', 'mantenimiento', mant.id,
                        f'Mantenimiento completado en {vehiculo.placa}. Costo total {total}')


def cancelar(mant: Mantenimiento, motivo: str, usuario):
    if mant.estado not in {'programado', 'en_proceso'}:
        raise ReglaNegocioError('El mantenimiento ya fue cerrado.')
    if not (motivo or '').strip():
        raise ReglaNegocioError('Indica el motivo de la cancelación.')
    if mant.repuestos:
        raise ReglaNegocioError('El mantenimiento tiene repuestos consumidos; complétalo en lugar de cancelarlo.')
    mant.estado = 'cancelado'
    mant.observaciones = ((mant.observaciones or '') + f'\nCancelado: {motivo}').strip()
    auditoria.registrar('cancelar_mantenimiento', 'mantenimiento', mant.id, f'Cancelado: {motivo}')


def liberar_vehiculo(vehiculo, nota: str, usuario):
    if vehiculo.estado != 'en_mantenimiento':
        raise ReglaNegocioError('El vehículo no está en mantenimiento.')
    pendientes = vehiculo.mantenimientos.filter(Mantenimiento.estado == 'en_proceso',
                                                Mantenimiento.bloquea_vehiculo.is_(True)).count()
    if pendientes:
        raise ReglaNegocioError('El vehículo tiene mantenimientos en proceso; complétalos antes de liberarlo.')
    vehiculo.estado = 'disponible'
    for mant in vehiculo.mantenimientos.filter(Mantenimiento.estado == 'completado',
                                               Mantenimiento.liberado_en.is_(None)):
        mant.liberado_en = ahora()
        mant.liberado_por_id = usuario.id
    auditoria.registrar('liberar_vehiculo', 'vehiculo', vehiculo.id,
                        f'Vehículo {vehiculo.placa} liberado tras mantenimiento. {nota or ""}'.strip())


def proximos(vehiculo):
    """Último mantenimiento completado con próxima fecha o kilometraje definidos."""
    return (vehiculo.mantenimientos
            .filter(Mantenimiento.estado == 'completado',
                    (Mantenimiento.proximo_fecha.isnot(None)) | (Mantenimiento.proximo_km.isnot(None)))
            .order_by(Mantenimiento.fecha_realizada.desc()).first())
