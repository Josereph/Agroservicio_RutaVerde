# app/services/alertas.py
"""Alertas internas.

Cada condición detectada genera una clave estable (por ejemplo
``licencia:7:2026-11-30``). Mientras la condición persiste, la alerta se
actualiza en lugar de duplicarse; si el usuario la descarta, no reaparece
para esa misma clave. Cuando la condición desaparece, la alerta activa se
marca como resuelta automáticamente.
"""
from datetime import timedelta

from flask import current_app

from app.extensions import db
from app.models import Alerta, Conductor, Incidencia, InventarioItem, Servicio, Vehiculo
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria, configuracion
from app.services import mantenimiento as svc_mant
from app.utils.fechas import ahora, hoy

_INTERVALO_MINIMO = timedelta(seconds=60)


def _condiciones():
    momento, dia = ahora(), hoy()
    cfg = configuracion.obtener_int

    # Servicios atrasados y entregas próximas
    abiertos = Servicio.query.filter(Servicio.estado.in_(Servicio.ESTADOS_ABIERTOS),
                                     Servicio.fecha_programada_fin.isnot(None)).all()
    limite_entrega = momento + timedelta(hours=cfg('alerta_horas_entrega'))
    limite_asignar = momento + timedelta(hours=cfg('alerta_horas_sin_asignar'))
    for s in abiertos:
        if s.fecha_programada_fin < momento:
            yield (f'servicio_atrasado:{s.id}:{s.fecha_programada_fin:%Y%m%d%H%M}', 'servicio_atrasado',
                   'critica' if s.prioridad in {'alta', 'urgente'} else 'alta',
                   f'Servicio {s.codigo} atrasado',
                   f'Debía finalizar el {s.fecha_programada_fin:%d/%m/%Y %H:%M}. Estado: {Servicio.ESTADOS[s.estado]}.',
                   'servicio', s.id)
        elif s.fecha_programada_fin <= limite_entrega and s.estado in {'asignado', 'en_transito'}:
            yield (f'entrega_proxima:{s.id}:{s.fecha_programada_fin:%Y%m%d%H%M}', 'entrega_proxima', 'media',
                   f'Entrega próxima: {s.codigo}',
                   f'Finalización programada {s.fecha_programada_fin:%d/%m/%Y %H:%M} — {s.cliente.nombre}.',
                   'servicio', s.id)
        if s.sin_asignar and s.fecha_programada_inicio and s.fecha_programada_inicio <= limite_asignar:
            yield (f'sin_asignar:{s.id}:{s.fecha_programada_inicio:%Y%m%d%H%M}', 'servicio_sin_asignar', 'alta',
                   f'Servicio {s.codigo} sin vehículo o conductor',
                   f'Inicia el {s.fecha_programada_inicio:%d/%m/%Y %H:%M} y aún no tiene recursos asignados.',
                   'servicio', s.id)

    # Licencias
    limite = dia + timedelta(days=cfg('alerta_dias_licencia'))
    for c in Conductor.query.filter(Conductor.estado != 'inactivo', Conductor.licencia_vencimiento <= limite):
        vencida = c.licencia_vencimiento < dia
        yield (f'licencia:{c.id}:{c.licencia_vencimiento}', 'licencia_vencida' if vencida else 'licencia_por_vencer',
               'critica' if vencida else 'alta',
               f'Licencia {"vencida" if vencida else "por vencer"}: {c.nombre}',
               f'Vence el {c.licencia_vencimiento:%d/%m/%Y}.', 'conductor', c.id)

    # Documentos de vehículos
    limite = dia + timedelta(days=cfg('alerta_dias_documentos'))
    for v in Vehiculo.query.filter(Vehiculo.activo.is_(True)):
        for campo, nombre in (('fecha_venc_seguro', 'Seguro'), ('fecha_venc_circulacion', 'Tarjeta de circulación')):
            fecha = getattr(v, campo)
            if fecha and fecha <= limite:
                vencido = fecha < dia
                yield (f'{campo}:{v.id}:{fecha}', 'documento_vehiculo', 'critica' if vencido else 'alta',
                       f'{nombre} {"vencido" if vencido else "por vencer"}: {v.placa}',
                       f'Fecha de vencimiento: {fecha:%d/%m/%Y}.', 'vehiculo', v.id)
        # Mantenimiento por fecha o kilometraje
        ultimo = svc_mant.proximos(v)
        if ultimo:
            if ultimo.proximo_fecha and ultimo.proximo_fecha <= dia + timedelta(days=cfg('alerta_dias_mantenimiento')):
                yield (f'mant_fecha:{v.id}:{ultimo.id}', 'mantenimiento_proximo',
                       'alta' if ultimo.proximo_fecha < dia else 'media',
                       f'Mantenimiento {"vencido" if ultimo.proximo_fecha < dia else "próximo"}: {v.placa}',
                       f'Programado por fecha para el {ultimo.proximo_fecha:%d/%m/%Y}.', 'vehiculo', v.id)
            if ultimo.proximo_km and v.km_actual >= ultimo.proximo_km - cfg('alerta_km_mantenimiento'):
                yield (f'mant_km:{v.id}:{ultimo.id}', 'mantenimiento_proximo',
                       'alta' if v.km_actual >= ultimo.proximo_km else 'media',
                       f'Mantenimiento por kilometraje: {v.placa}',
                       f'Kilometraje actual {v.km_actual:,} km; próximo mantenimiento a {ultimo.proximo_km:,} km.',
                       'vehiculo', v.id)

    # Incidencias abiertas
    limite_inc = momento - timedelta(days=cfg('alerta_dias_incidencia'))
    for i in Incidencia.query.filter(Incidencia.estado.in_(['abierta', 'en_proceso'])):
        if i.prioridad in {'alta', 'critica'} or i.fecha_ocurrencia < limite_inc:
            yield (f'incidencia:{i.id}', 'incidencia_abierta', 'critica' if i.prioridad == 'critica' else 'alta',
                   f'Incidencia sin resolver: {i.titulo}',
                   f'{Incidencia.TIPOS[i.tipo]} — registrada el {i.fecha_ocurrencia:%d/%m/%Y}.', 'incidencia', i.id)

    # Existencias bajas
    for item in InventarioItem.query.filter(InventarioItem.activo.is_(True), InventarioItem.stock_minimo > 0):
        if item.stock_bajo:
            yield (f'stock:{item.id}', 'stock_bajo', 'media', f'Existencias bajas: {item.codigo}',
                   f'{item.descripcion}: {item.stock_actual} {item.unidad} (mínimo {item.stock_minimo}).',
                   'inventario_item', item.id)


def actualizar(forzar: bool = False) -> int:
    """Sincroniza las alertas con el estado actual. Devuelve las alertas activas.

    Excepción declarada a la regla de servicios sin commit (``app.arquitectura.SERVICIOS_CON_COMMIT``):
    se ejecuta como tarea de fondo al abrir el panel y confirma su propia transacción.
    """
    ultima = current_app.extensions.get('rutaverde_alertas_ts')
    momento = ahora()
    if not forzar and ultima and momento - ultima < _INTERVALO_MINIMO:
        return Alerta.query.filter_by(estado='activa').count()

    existentes = {a.clave: a for a in Alerta.query.filter(Alerta.estado.in_(['activa', 'descartada']))}
    vigentes = set()
    for clave, tipo, prioridad, titulo, descripcion, entidad_tipo, entidad_id in _condiciones():
        vigentes.add(clave)
        alerta = existentes.get(clave)
        if alerta is None:
            alerta = Alerta.query.filter_by(clave=clave).first()
            if alerta is None:
                db.session.add(Alerta(clave=clave, tipo=tipo, prioridad=prioridad, titulo=titulo,
                                      descripcion=descripcion, entidad_tipo=entidad_tipo, entidad_id=entidad_id))
                continue
            # Estaba resuelta y la condición reaparece: se reactiva.
            alerta.estado = 'activa'
            alerta.resuelta_en = None
            alerta.nota_resolucion = None
        if alerta.estado == 'activa':
            alerta.prioridad, alerta.titulo, alerta.descripcion = prioridad, titulo, descripcion
            alerta.actualizada_en = momento
    for clave, alerta in existentes.items():
        if alerta.estado == 'activa' and clave not in vigentes:
            alerta.estado = 'resuelta'
            alerta.resuelta_en = momento
            alerta.nota_resolucion = 'Resuelta automáticamente: la condición ya no se cumple.'
    db.session.commit()
    current_app.extensions['rutaverde_alertas_ts'] = momento
    return Alerta.query.filter_by(estado='activa').count()


ACCIONES = {'resolver': 'resuelta', 'descartar': 'descartada'}


def gestionar(alerta: Alerta, accion: str, nota: str | None, usuario) -> Alerta:
    """Resuelve o descarta manualmente una alerta activa."""
    if accion not in ACCIONES:
        raise ReglaNegocioError('Acción no válida.')
    if alerta.estado != 'activa':
        raise ReglaNegocioError('La alerta ya no está activa.')
    alerta.estado = ACCIONES[accion]
    alerta.resuelta_en = ahora()
    alerta.resuelta_por_id = getattr(usuario, 'id', None)
    alerta.nota_resolucion = (nota or '').strip()[:255] or None
    auditoria.registrar(f'{accion}_alerta', 'alerta', alerta.id, alerta.titulo)
    return alerta


def actualizar_sin_interrumpir() -> int | None:
    """Recalcula las alertas sin propagar errores (uso desde el panel). Devuelve None si falló."""
    try:
        return actualizar()
    except Exception:  # noqa: BLE001  (las alertas no deben impedir abrir el panel)
        db.session.rollback()
        current_app.logger.exception('No se pudieron actualizar las alertas')
        return None
