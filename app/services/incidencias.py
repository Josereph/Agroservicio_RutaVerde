# app/services/incidencias.py
from app.extensions import db
from app.models import Archivo, Incidencia
from app.services import ReglaNegocioError, auditoria
from app.services import servicios as svc_servicios
from app.utils.fechas import ahora

TRANSICIONES = {
    'abierta': {'en_proceso', 'resuelta'},
    'en_proceso': {'abierta', 'resuelta'},
    'resuelta': {'en_proceso', 'cerrada'},
    'cerrada': set(),
}


def crear(datos: dict, usuario, marcar_servicio: bool = False) -> Incidencia:
    incidencia = Incidencia(**datos, creado_por_id=usuario.id)
    servicio = incidencia.servicio
    if servicio is not None:
        # Hereda vehículo y conductor del servicio si no se indicaron.
        incidencia.vehiculo_id = incidencia.vehiculo_id or servicio.vehiculo_id
        incidencia.conductor_id = incidencia.conductor_id or servicio.conductor_id
    db.session.add(incidencia)
    db.session.flush()
    if servicio is not None:
        svc_servicios.registrar_evento(servicio, 'incidencia',
                                       f'Incidencia #{incidencia.id}: {incidencia.titulo}', usuario)
        if marcar_servicio:
            if servicio.estado != 'en_transito':
                raise ReglaNegocioError('Solo un servicio en tránsito puede marcarse «con incidencia».')
            svc_servicios.cambiar_estado(servicio, 'con_incidencia', usuario,
                                         f'Incidencia #{incidencia.id}: {incidencia.titulo}')
    auditoria.registrar('crear', 'incidencia', incidencia.id, f'Incidencia «{incidencia.titulo}» registrada')
    return incidencia


def condiciones_cierre(incidencia: Incidencia) -> list[str]:
    faltantes = []
    if not (incidencia.acciones_correctivas or '').strip():
        faltantes.append('registrar las acciones correctivas')
    if not (incidencia.solucion or '').strip():
        faltantes.append('describir la solución aplicada')
    if incidencia.responsable_id is None:
        faltantes.append('asignar un responsable')
    if incidencia.tipo in Incidencia.TIPOS_REQUIEREN_EVIDENCIA:
        evidencias = Archivo.query.filter_by(entidad_tipo='incidencia', entidad_id=incidencia.id,
                                             eliminado=False).count()
        if evidencias == 0:
            faltantes.append('adjuntar al menos una evidencia')
    if incidencia.servicio is not None and incidencia.servicio.estado == 'con_incidencia':
        faltantes.append('resolver el estado del servicio asociado (sigue «con incidencia»)')
    return faltantes


def cambiar_estado(incidencia: Incidencia, nuevo: str, usuario, nota: str | None = None):
    if nuevo not in TRANSICIONES[incidencia.estado]:
        raise ReglaNegocioError(f'No se puede pasar de «{Incidencia.ESTADOS[incidencia.estado]}» a '
                                f'«{Incidencia.ESTADOS.get(nuevo, nuevo)}».')
    if nuevo in {'resuelta', 'cerrada'}:
        faltantes = condiciones_cierre(incidencia)
        if faltantes:
            raise ReglaNegocioError('Para continuar debes: ' + '; '.join(faltantes) + '.')
    anterior = incidencia.estado
    incidencia.estado = nuevo
    if nuevo == 'cerrada':
        incidencia.fecha_cierre = ahora()
        incidencia.cerrada_por_id = usuario.id
    auditoria.registrar('cambiar_estado', 'incidencia', incidencia.id,
                        f'Incidencia #{incidencia.id}: {anterior} → {nuevo}' + (f'. {nota}' if nota else ''))


CAMPOS_SEGUIMIENTO = ('responsable_id', 'prioridad', 'acciones_correctivas', 'solucion')


def actualizar_seguimiento(incidencia: Incidencia, datos: dict) -> dict:
    if incidencia.estado == 'cerrada':
        raise ReglaNegocioError('La incidencia está cerrada.')
    return auditoria.registrar_cambios(incidencia, {c: datos[c] for c in CAMPOS_SEGUIMIENTO if c in datos},
                                       'incidencia', f'Seguimiento de incidencia #{incidencia.id}')
