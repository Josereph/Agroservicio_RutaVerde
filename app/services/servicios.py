# app/services/servicios.py
"""Servicios logísticos: código, flujo de estados, asignaciones y seguimiento."""
from sqlalchemy import or_

from app.extensions import db
from app.models import Mantenimiento, Servicio, ServicioEvento, Vehiculo
from app.services import ReglaNegocioError, auditoria, configuracion
from app.utils.fechas import ahora

# Transiciones permitidas en el flujo normal. Entregado y cancelado solo se
# abandonan mediante ``reabrir`` (permiso específico y motivo obligatorio).
TRANSICIONES = {
    'pendiente': {'programado', 'cancelado'},
    'programado': {'asignado', 'pendiente', 'suspendido', 'cancelado'},
    'asignado': {'en_transito', 'programado', 'suspendido', 'cancelado'},
    'en_transito': {'entregado', 'con_incidencia'},
    'con_incidencia': {'en_transito', 'entregado', 'suspendido', 'cancelado'},
    'suspendido': {'programado', 'cancelado'},
    'entregado': set(),
    'cancelado': set(),
}
ESTADOS_REQUIEREN_MOTIVO = {'cancelado', 'suspendido', 'con_incidencia'}


def transiciones_disponibles(servicio: Servicio) -> list[str]:
    return [e for e in Servicio.ESTADOS if e in TRANSICIONES[servicio.estado]]


def generar_codigo() -> str:
    prefijo = f"{configuracion.obtener('prefijo_servicio')}-{ahora().year}-"
    ultimo = (db.session.query(Servicio.codigo)
              .filter(Servicio.codigo.like(f'{prefijo}%'))
              .order_by(Servicio.codigo.desc()).first())
    siguiente = int(ultimo[0].rsplit('-', 1)[1]) + 1 if ultimo else 1
    return f'{prefijo}{siguiente:05d}'


def registrar_evento(servicio, tipo, descripcion=None, usuario=None, estado_anterior=None,
                     estado_nuevo=None, fecha=None):
    evento = ServicioEvento(
        servicio=servicio, tipo=tipo, descripcion=descripcion, fecha=fecha or ahora(),
        usuario_id=getattr(usuario, 'id', None),
        estado_anterior=estado_anterior, estado_nuevo=estado_nuevo,
    )
    db.session.add(evento)
    return evento


def _validar_fechas(inicio, fin):
    if inicio is None or fin is None:
        raise ReglaNegocioError('Indica la fecha y hora programadas de inicio y de fin.')
    if fin <= inicio:
        raise ReglaNegocioError('La fecha programada de fin debe ser posterior a la de inicio.')


def crear(datos: dict, usuario) -> Servicio:
    if datos['origen_id'] == datos['destino_id']:
        raise ReglaNegocioError('El origen y el destino no pueden ser la misma ubicación.')
    inicio, fin = datos.get('fecha_programada_inicio'), datos.get('fecha_programada_fin')
    if inicio or fin:
        _validar_fechas(inicio, fin)
    servicio = Servicio(**datos)
    servicio.codigo = generar_codigo()
    servicio.moneda = configuracion.obtener('moneda')
    servicio.creado_por_id = usuario.id
    servicio.estado = 'programado' if inicio else 'pendiente'
    db.session.add(servicio)
    db.session.flush()
    registrar_evento(servicio, 'creacion', 'Servicio registrado', usuario, estado_nuevo=servicio.estado)
    auditoria.registrar('crear', 'servicio', servicio.id, f'Servicio {servicio.codigo} creado')
    return servicio


def actualizar(servicio: Servicio, datos: dict, usuario, puede_reprogramar: bool) -> dict:
    if servicio.estado in Servicio.ESTADOS_FINALES:
        raise ReglaNegocioError('Un servicio entregado o cancelado no puede editarse.')
    if datos['origen_id'] == datos['destino_id']:
        raise ReglaNegocioError('El origen y el destino no pueden ser la misma ubicación.')

    inicio, fin = datos.pop('fecha_programada_inicio'), datos.pop('fecha_programada_fin')
    fechas_cambian = (inicio, fin) != (servicio.fecha_programada_inicio, servicio.fecha_programada_fin)
    if fechas_cambian:
        if not puede_reprogramar and servicio.fecha_programada_inicio is not None:
            raise ReglaNegocioError('No tienes permiso para reprogramar servicios.')
        reprogramar(servicio, inicio, fin, 'Fechas modificadas desde la edición del servicio', usuario)

    diferencias = auditoria.cambios(servicio, datos)
    if diferencias and servicio.vehiculo_id and ('peso_kg' in diferencias or 'volumen_m3' in diferencias):
        errores = validar_asignacion(servicio, servicio.vehiculo, servicio.conductor,
                                     servicio.fecha_programada_inicio, servicio.fecha_programada_fin)
        if errores:
            raise ReglaNegocioError(' '.join(errores))
    if diferencias:
        campos = ', '.join(diferencias)
        registrar_evento(servicio, 'edicion', f'Campos modificados: {campos}', usuario)
        auditoria.registrar('editar', 'servicio', servicio.id, f'Servicio {servicio.codigo} editado',
                            detalle=diferencias)
    return diferencias


def reprogramar(servicio: Servicio, inicio, fin, motivo: str, usuario):
    if servicio.estado in Servicio.ESTADOS_FINALES or servicio.estado in {'en_transito', 'con_incidencia'}:
        raise ReglaNegocioError('Solo se pueden reprogramar servicios que aún no han salido.')
    if inicio is None and fin is None:
        if servicio.estado != 'pendiente':
            raise ReglaNegocioError('Un servicio programado debe conservar sus fechas.')
        return
    _validar_fechas(inicio, fin)
    if servicio.vehiculo_id or servicio.conductor_id:
        errores = validar_asignacion(servicio, servicio.vehiculo, servicio.conductor, inicio, fin)
        if errores:
            raise ReglaNegocioError('No se puede reprogramar: ' + ' '.join(errores))
    anterior = (servicio.fecha_programada_inicio, servicio.fecha_programada_fin)
    servicio.fecha_programada_inicio, servicio.fecha_programada_fin = inicio, fin
    if servicio.estado == 'pendiente':
        _aplicar_estado(servicio, 'programado', usuario, 'Fechas programadas asignadas')
    descripcion = f'{motivo}. Antes: {_fmt(anterior[0])} – {_fmt(anterior[1])}; ahora: {_fmt(inicio)} – {_fmt(fin)}'
    registrar_evento(servicio, 'reprogramacion', descripcion, usuario)
    auditoria.registrar('reprogramar', 'servicio', servicio.id, descripcion)


def _fmt(fecha):
    return fecha.strftime('%d/%m/%Y %H:%M') if fecha else 'sin fecha'


# ----------------------------------------------------------------- asignación

def conflictos_horario(servicio, campo: str, recurso_id: int, inicio, fin):
    """Servicios activos que usan el mismo recurso en un intervalo solapado."""
    columna = getattr(Servicio, campo)
    consulta = Servicio.query.filter(
        columna == recurso_id,
        Servicio.estado.in_(Servicio.ESTADOS_OCUPAN_RECURSOS),
        Servicio.fecha_programada_inicio < fin,
        Servicio.fecha_programada_fin > inicio,
    )
    if servicio is not None and servicio.id is not None:
        consulta = consulta.filter(Servicio.id != servicio.id)
    return consulta.all()


def validar_asignacion(servicio, vehiculo, conductor, inicio, fin) -> list[str]:
    errores = []
    if inicio is None or fin is None:
        return ['El servicio debe tener fecha y hora programadas antes de asignar recursos.']
    if vehiculo is not None:
        if not vehiculo.asignable:
            errores.append(f'El vehículo {vehiculo.placa} está {Vehiculo.ESTADOS[vehiculo.estado].lower()} '
                           'o dado de baja y no puede asignarse.')
        if servicio.peso_kg is not None and servicio.peso_kg > vehiculo.capacidad_kg:
            errores.append(f'La carga ({servicio.peso_kg} kg) supera la capacidad del vehículo '
                           f'({vehiculo.capacidad_kg} kg).')
        if (servicio.volumen_m3 is not None and vehiculo.volumen_m3 is not None
                and servicio.volumen_m3 > vehiculo.volumen_m3):
            errores.append(f'El volumen ({servicio.volumen_m3} m³) supera el del vehículo ({vehiculo.volumen_m3} m³).')
        for otro in conflictos_horario(servicio, 'vehiculo_id', vehiculo.id, inicio, fin):
            errores.append(f'El vehículo {vehiculo.placa} ya está asignado al servicio {otro.codigo} '
                           f'({_fmt(otro.fecha_programada_inicio)} – {_fmt(otro.fecha_programada_fin)}).')
        mant = Mantenimiento.query.filter(
            Mantenimiento.vehiculo_id == vehiculo.id,
            Mantenimiento.estado.in_(['programado', 'en_proceso']),
            Mantenimiento.bloquea_vehiculo.is_(True),
            Mantenimiento.fecha_programada >= inicio.date(),
            Mantenimiento.fecha_programada <= fin.date(),
        ).first()
        if mant:
            errores.append(f'El vehículo tiene un mantenimiento programado el '
                           f'{mant.fecha_programada.strftime("%d/%m/%Y")}.')
    if conductor is not None:
        if conductor.estado != 'activo':
            errores.append(f'El conductor {conductor.nombre} no está activo.')
        if not conductor.licencia_vigente(fin.date()):
            errores.append(f'La licencia de {conductor.nombre} vence el '
                           f'{conductor.licencia_vencimiento.strftime("%d/%m/%Y")}, antes de terminar el servicio.')
        requerida = vehiculo.tipo.licencia_requerida if vehiculo is not None else None
        if not conductor.licencia_cubre(requerida):
            errores.append(f'La licencia {conductor.licencia_categoria} de {conductor.nombre} '
                           f'no habilita para conducir {vehiculo.tipo.nombre} (requiere {requerida}).')
        for otro in conflictos_horario(servicio, 'conductor_id', conductor.id, inicio, fin):
            errores.append(f'{conductor.nombre} ya está asignado al servicio {otro.codigo} '
                           f'({_fmt(otro.fecha_programada_inicio)} – {_fmt(otro.fecha_programada_fin)}).')
    return errores


def asignar(servicio: Servicio, vehiculo, conductor, usuario):
    if servicio.estado not in {'pendiente', 'programado', 'asignado'}:
        raise ReglaNegocioError('Solo se asignan recursos a servicios pendientes, programados o asignados.')
    if vehiculo is None or conductor is None:
        raise ReglaNegocioError('Selecciona un vehículo y un conductor.')
    errores = validar_asignacion(servicio, vehiculo, conductor,
                                 servicio.fecha_programada_inicio, servicio.fecha_programada_fin)
    if errores:
        raise ReglaNegocioError(' '.join(errores))
    anterior = f'{servicio.vehiculo.placa if servicio.vehiculo else "—"} / ' \
               f'{servicio.conductor.nombre if servicio.conductor else "—"}'
    servicio.vehiculo, servicio.conductor = vehiculo, conductor
    servicio.asignado_por_id, servicio.asignado_en = usuario.id, ahora()
    descripcion = f'Vehículo {vehiculo.placa}, conductor {conductor.nombre} (antes: {anterior})'
    registrar_evento(servicio, 'asignacion', descripcion, usuario)
    if servicio.estado == 'pendiente':
        _aplicar_estado(servicio, 'programado', usuario, 'Programado al asignar recursos')
    if servicio.estado == 'programado':
        _aplicar_estado(servicio, 'asignado', usuario, 'Recursos asignados')
    auditoria.registrar('asignar', 'servicio', servicio.id, f'{servicio.codigo}: {descripcion}')


# ----------------------------------------------------------------- estados

def _aplicar_estado(servicio, nuevo, usuario, descripcion=None, fecha=None):
    anterior = servicio.estado
    servicio.estado = nuevo
    registrar_evento(servicio, 'estado', descripcion, usuario, anterior, nuevo, fecha)


def sincronizar_vehiculo(vehiculo):
    """Marca el vehículo como en servicio o disponible según sus servicios en curso.
    No altera vehículos en mantenimiento o fuera de servicio."""
    if vehiculo is None or vehiculo.estado not in {'disponible', 'en_servicio'}:
        return
    db.session.flush()
    en_curso = vehiculo.servicios.filter(Servicio.estado.in_(['en_transito', 'con_incidencia'])).count()
    vehiculo.estado = 'en_servicio' if en_curso else 'disponible'


def cambiar_estado(servicio: Servicio, nuevo: str, usuario, motivo: str | None = None,
                   receptor_nombre: str | None = None, receptor_documento: str | None = None,
                   fecha=None):
    if nuevo not in Servicio.ESTADOS:
        raise ReglaNegocioError('Estado desconocido.')
    if nuevo not in TRANSICIONES[servicio.estado]:
        raise ReglaNegocioError(f'No se puede pasar de «{Servicio.ESTADOS[servicio.estado]}» a '
                                f'«{Servicio.ESTADOS[nuevo]}».')
    motivo = (motivo or '').strip() or None
    if nuevo in ESTADOS_REQUIEREN_MOTIVO and not motivo:
        raise ReglaNegocioError('Indica el motivo del cambio de estado.')
    fecha = fecha or ahora()
    vehiculo_previo = servicio.vehiculo

    if nuevo == 'programado' and servicio.estado == 'asignado':
        motivo = motivo or 'Recursos liberados'
        servicio.vehiculo = servicio.conductor = None
    if nuevo == 'programado':
        _validar_fechas(servicio.fecha_programada_inicio, servicio.fecha_programada_fin)
    if nuevo == 'asignado' and (servicio.vehiculo_id is None or servicio.conductor_id is None):
        raise ReglaNegocioError('Asigna un vehículo y un conductor antes de marcar el servicio como asignado.')
    if nuevo == 'en_transito':
        if servicio.vehiculo is None or servicio.conductor is None:
            raise ReglaNegocioError('El servicio no tiene vehículo y conductor asignados.')
        if servicio.estado == 'asignado' and not servicio.vehiculo.asignable:
            raise ReglaNegocioError('El vehículo asignado no está disponible para operar.')
        if servicio.fecha_inicio is None:
            servicio.fecha_inicio = fecha
    if nuevo == 'entregado':
        if not (receptor_nombre or '').strip():
            raise ReglaNegocioError('Indica el nombre de la persona que recibe la carga.')
        servicio.receptor_nombre = receptor_nombre.strip()
        servicio.receptor_documento = (receptor_documento or '').strip() or None
        servicio.fecha_fin = fecha
        motivo = motivo or f'Recibido por {servicio.receptor_nombre}'
    if nuevo == 'pendiente':
        servicio.vehiculo = servicio.conductor = None

    anterior = servicio.estado
    _aplicar_estado(servicio, nuevo, usuario, motivo, fecha)
    if nuevo == 'entregado':
        registrar_evento(servicio, 'entrega', motivo, usuario, fecha=fecha)
    sincronizar_vehiculo(vehiculo_previo)
    auditoria.registrar('cambiar_estado', 'servicio', servicio.id,
                        f'{servicio.codigo}: {anterior} → {nuevo}' + (f' ({motivo})' if motivo else ''))


def registrar_seguimiento(servicio: Servicio, tipo: str, descripcion: str, usuario, fecha=None):
    """Eventos de seguimiento: salida, llegada u observación."""
    fecha = fecha or ahora()
    if tipo == 'salida':
        if servicio.estado != 'asignado':
            raise ReglaNegocioError('La salida solo se registra en servicios asignados.')
        registrar_evento(servicio, 'salida', descripcion or 'Salida del origen', usuario, fecha=fecha)
        cambiar_estado(servicio, 'en_transito', usuario, descripcion or 'Salida registrada', fecha=fecha)
    elif tipo == 'llegada':
        if servicio.estado not in {'en_transito', 'con_incidencia'}:
            raise ReglaNegocioError('La llegada solo se registra en servicios en tránsito.')
        registrar_evento(servicio, 'llegada', descripcion or 'Llegada a destino', usuario, fecha=fecha)
    elif tipo == 'observacion':
        if not (descripcion or '').strip():
            raise ReglaNegocioError('Escribe la observación.')
        registrar_evento(servicio, 'observacion', descripcion, usuario, fecha=fecha)
    else:
        raise ReglaNegocioError('Tipo de evento no válido.')
    auditoria.registrar('seguimiento', 'servicio', servicio.id, f'{servicio.codigo}: {tipo}')


def reabrir(servicio: Servicio, motivo: str, usuario):
    motivo = (motivo or '').strip()
    if len(motivo) < 10:
        raise ReglaNegocioError('La reapertura exige un motivo detallado (mínimo 10 caracteres).')
    if servicio.estado == 'entregado':
        nuevo = 'en_transito'
        servicio.fecha_fin = None
    elif servicio.estado == 'cancelado':
        nuevo = 'pendiente'
        servicio.vehiculo = servicio.conductor = None
    else:
        raise ReglaNegocioError('Solo se reabren servicios entregados o cancelados.')
    if nuevo == 'en_transito' and servicio.vehiculo is not None and not servicio.vehiculo.asignable:
        raise ReglaNegocioError('El vehículo del servicio no está operativo; no se puede reabrir en tránsito.')
    anterior = servicio.estado
    servicio.estado = nuevo
    registrar_evento(servicio, 'reapertura', motivo, usuario, anterior, nuevo)
    sincronizar_vehiculo(servicio.vehiculo)
    auditoria.registrar('reabrir', 'servicio', servicio.id, f'{servicio.codigo}: {anterior} → {nuevo}. {motivo}')


def buscar(filtros: dict):
    """Consulta de servicios con filtros de listado."""
    from app.models import Cliente
    consulta = Servicio.query.join(Cliente)
    texto = (filtros.get('q') or '').strip()
    if texto:
        patron = f'%{texto}%'
        consulta = consulta.filter(or_(Servicio.codigo.ilike(patron), Cliente.nombre.ilike(patron),
                                       Servicio.descripcion_carga.ilike(patron)))
    if filtros.get('estado') == 'atrasado':
        consulta = consulta.filter(Servicio.estado.in_(Servicio.ESTADOS_ABIERTOS),
                                   Servicio.fecha_programada_fin < ahora())
    elif filtros.get('estado') == 'sin_asignar':
        consulta = consulta.filter(Servicio.estado.in_(['pendiente', 'programado']),
                                   or_(Servicio.vehiculo_id.is_(None), Servicio.conductor_id.is_(None)))
    elif filtros.get('estado') == 'abiertos':
        consulta = consulta.filter(Servicio.estado.in_(Servicio.ESTADOS_ABIERTOS))
    elif filtros.get('estado') in Servicio.ESTADOS:
        consulta = consulta.filter(Servicio.estado == filtros['estado'])
    for campo in ('cliente_id', 'vehiculo_id', 'conductor_id'):
        if filtros.get(campo):
            consulta = consulta.filter(getattr(Servicio, campo) == filtros[campo])
    if filtros.get('prioridad') in Servicio.PRIORIDADES:
        consulta = consulta.filter(Servicio.prioridad == filtros['prioridad'])
    if filtros.get('desde'):
        consulta = consulta.filter(Servicio.fecha_programada_inicio >= filtros['desde'])
    if filtros.get('hasta'):
        consulta = consulta.filter(Servicio.fecha_programada_inicio < filtros['hasta'])
    orden = {
        'reciente': Servicio.id.desc(),
        'programacion': Servicio.fecha_programada_inicio.asc(),
        'codigo': Servicio.codigo.asc(),
        'precio': Servicio.precio_acordado.desc(),
    }.get(filtros.get('orden'), Servicio.id.desc())
    return consulta.order_by(orden)
