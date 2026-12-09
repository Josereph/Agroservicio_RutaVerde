# app/services/sincronizacion.py
"""Fundamentos de sincronización (dominio transversal ``sincronizacion``).

- ``instalacion_actual``: identidad única de esta instalación.
- ``registrar_evento``: añade un evento a la bandeja de salida **en la transacción
  en curso** (sin commit). Si la operación de negocio se revierte, el evento
  también; si se confirma, el evento queda confirmado con ella.
- ``registrar_operacion`` / ``operacion_registrada``: claves de idempotencia.

El motor que envía, reintenta y confirma eventos no forma parte de esta fase
(docs/OFFLINE_DATA_MODEL.md §Pendiente).
"""
import json
import re
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import ClaveIdempotencia, EventoSalida, Instalacion
from app.nucleo.contexto import contexto_actual
from app.nucleo.errores import OperacionDuplicada, ReglaNegocioError

# Catálogo de eventos (contrato versión 1). Ver docs/OFFLINE_DATA_MODEL.md §Eventos candidatos.
TIPOS_EVENTO = {
    'cliente.creado': 'Alta de cliente',
    'cliente.actualizado': 'Cambio en datos de cliente',
    'ubicacion.creada': 'Alta de ubicación',
    'ubicacion.actualizada': 'Cambio de ubicación',
    'vehiculo.actualizado': 'Alta o cambio de vehículo',
    'conductor.actualizado': 'Alta o cambio de conductor',
    'servicio.creado': 'Alta de servicio logístico',
    'servicio.actualizado': 'Edición, asignación o cambio de estado del servicio',
    'servicio.evento_registrado': 'Evento de seguimiento del servicio',
    'incidencia.registrada': 'Alta o cambio de incidencia',
    'mantenimiento.actualizado': 'Alta o cambio de mantenimiento',
    'inventario.movimiento_registrado': 'Movimiento de kardex (solo inserción)',
    'cobro.registrado': 'Cobro recibido',
    'cobro.anulado': 'Anulación de cobro',
    'gasto.registrado': 'Gasto registrado',
    'gasto.anulado': 'Anulación de gasto',
    'archivo.registrado': 'Metadatos de evidencia (el archivo viaja aparte)',
}

_FORMATO_CLAVE = re.compile(r'^[A-Za-z0-9_.:-]{8,64}$')


def _serializar(valor):
    if isinstance(valor, Decimal):
        return str(valor)            # exacto, nunca float
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    raise TypeError(f'No serializable: {type(valor).__name__}')


# ------------------------------------------------------------------ instalación

def instalacion_actual() -> Instalacion:
    """Devuelve la identidad de la instalación; la crea si aún no existe (sin commit)."""
    instalacion = db.session.get(Instalacion, 1)
    if instalacion is None:
        instalacion = Instalacion(id=1)
        db.session.add(instalacion)
        db.session.flush()
    return instalacion


# ------------------------------------------------------------------ bandeja de salida

def registrar_evento(tipo: str, objeto, carga: dict, entidad_tipo: str | None = None) -> EventoSalida:
    """Añade un evento a la bandeja de salida dentro de la transacción en curso."""
    if tipo not in TIPOS_EVENTO:
        raise ReglaNegocioError(f'Tipo de evento no declarado: {tipo}.')
    entidad_uuid = getattr(objeto, 'uuid', None)
    if not entidad_uuid:
        raise ReglaNegocioError('Solo se registran eventos de entidades con identidad global (uuid).')
    contexto = contexto_actual()
    evento = EventoSalida(
        tipo=tipo,
        entidad_tipo=entidad_tipo or tipo.split('.', 1)[0],
        entidad_uuid=entidad_uuid,
        entidad_version=getattr(objeto, 'version', None),
        carga=json.dumps(carga, ensure_ascii=False, sort_keys=True, default=_serializar),
        instalacion_uuid=instalacion_actual().uuid,
        empresa_id=contexto.empresa_id,
        sucursal_id=contexto.sucursal_id,
        origen=contexto.origen,
        usuario_nombre=contexto.usuario_nombre,
    )
    db.session.add(evento)
    return evento


def pendientes(limite: int = 100) -> list[EventoSalida]:
    """Eventos por enviar en orden de creación (lectura para el futuro motor de envío)."""
    return (EventoSalida.query.filter(EventoSalida.estado.in_(('pendiente', 'error')))
            .order_by(EventoSalida.id).limit(limite).all())


# ------------------------------------------------------------------ idempotencia

def operacion_registrada(operacion: str, clave: str) -> ClaveIdempotencia | None:
    return ClaveIdempotencia.query.filter_by(operacion=operacion, clave=clave).first()


def registrar_operacion(operacion: str, clave: str, entidad, usuario=None) -> ClaveIdempotencia:
    """Asocia la clave a la entidad creada. Si la clave ya se usó, lanza ``OperacionDuplicada``.

    Debe llamarse en la misma transacción que crea la entidad: si se revierte, la
    clave queda libre; si dos peticiones compiten, la restricción única impide la segunda.
    """
    if not clave or not _FORMATO_CLAVE.match(clave):
        raise ReglaNegocioError('Clave de idempotencia no válida (8 a 64 caracteres alfanuméricos).')
    previa = operacion_registrada(operacion, clave)
    if previa is not None:
        raise OperacionDuplicada('Esta operación ya fue registrada.', entidad_tipo=previa.entidad_tipo,
                                 entidad_uuid=previa.entidad_uuid)
    registro = ClaveIdempotencia(operacion=operacion, clave=clave,
                                 entidad_tipo=entidad.__tablename__, entidad_uuid=entidad.uuid,
                                 empresa_id=contexto_actual().empresa_id,
                                 usuario_id=getattr(usuario, 'id', None))
    db.session.add(registro)
    try:
        # Sin SAVEPOINT a propósito: con el controlador sqlite3 en modo heredado, un SAVEPOINT
        # abierto fuera de BEGIN se confirma al liberarlo (docs/DATABASE_MIGRATIONS.md §SQLite).
        # Si la restricción única falla, la transacción completa se revierte en la unidad de trabajo.
        db.session.flush()
    except IntegrityError as exc:
        raise OperacionDuplicada('Esta operación ya fue registrada (registro simultáneo).') from exc
    return registro
