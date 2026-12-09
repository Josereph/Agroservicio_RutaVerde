# app/models/sincronizacion.py
"""Fundamentos de sincronización: instalación, bandeja de salida e idempotencia.

Diseño: docs/OFFLINE_DATA_MODEL.md y ADR-0014. El motor de envío/recepción no
forma parte de la Fase 2; estas tablas fijan la estructura y las garantías
transaccionales sobre las que se construirá.
"""
from app.extensions import db
from app.models.base import valores_permitidos
from app.utils.fechas import ahora
from app.utils.identificadores import nuevo_uuid


class Instalacion(db.Model):
    """Identidad de esta instalación (una sola fila). Origen de todos sus eventos."""
    __tablename__ = 'instalacion'
    __table_args__ = (db.CheckConstraint('id = 1', name='fila_unica'),)

    id = db.Column(db.Integer, primary_key=True, default=1)
    uuid = db.Column(db.String(36), nullable=False, unique=True, default=nuevo_uuid)
    nombre = db.Column(db.String(120))
    creada_en = db.Column(db.DateTime, nullable=False, default=ahora)


class EventoSalida(db.Model):
    """Bandeja de salida (outbox). Se escribe en la misma transacción que la operación.

    El ``uuid`` del evento es su clave de idempotencia en el receptor. Un evento
    confirmado no se modifica ni se elimina: es historial.
    """
    __tablename__ = 'eventos_salida'

    ESTADOS = {
        'pendiente': 'Pendiente de envío',
        'enviando': 'En envío',
        'confirmado': 'Confirmado por el receptor',
        'error': 'Error (se reintentará)',
        'rechazado': 'Rechazado por validación (requiere revisión)',
    }
    __table_args__ = (
        valores_permitidos('estado', ESTADOS),
        db.CheckConstraint('intentos >= 0', name='intentos_no_negativos'),
        db.CheckConstraint('version_contrato >= 1', name='contrato_valido'),
        db.Index('ix_eventos_salida_pendientes', 'estado', 'proximo_intento'),
        db.Index('ix_eventos_salida_entidad', 'entidad_tipo', 'entidad_uuid'),
    )

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), nullable=False, unique=True, default=nuevo_uuid)
    tipo = db.Column(db.String(60), nullable=False)
    version_contrato = db.Column(db.Integer, nullable=False, default=1)
    entidad_tipo = db.Column(db.String(40), nullable=False)
    entidad_uuid = db.Column(db.String(36), nullable=False)
    entidad_version = db.Column(db.Integer)
    carga = db.Column(db.Text, nullable=False)          # JSON con los datos para reaplicar
    instalacion_uuid = db.Column(db.String(36), nullable=False)
    # Contexto multiempresa: sin clave foránea hasta que existan las tablas (Fase 3).
    empresa_id = db.Column(db.Integer, index=True)
    sucursal_id = db.Column(db.Integer)
    origen = db.Column(db.String(20), nullable=False)
    usuario_nombre = db.Column(db.String(50))
    ocurrido_en = db.Column(db.DateTime, nullable=False, default=ahora)
    estado = db.Column(db.String(12), nullable=False, default='pendiente')
    intentos = db.Column(db.Integer, nullable=False, default=0)
    proximo_intento = db.Column(db.DateTime)
    ultimo_error = db.Column(db.Text)
    enviado_en = db.Column(db.DateTime)
    confirmado_en = db.Column(db.DateTime)


class ClaveIdempotencia(db.Model):
    """Registro de operaciones ya ejecutadas para impedir duplicados por reintento.

    La clave la genera el cliente (formulario, terminal o integración) una vez por
    intención de operación; repetirla devuelve el resultado original.
    """
    __tablename__ = 'claves_idempotencia'
    __table_args__ = (db.UniqueConstraint('operacion', 'clave', name='uq_claves_idempotencia_operacion_clave'),)

    id = db.Column(db.Integer, primary_key=True)
    clave = db.Column(db.String(64), nullable=False)
    operacion = db.Column(db.String(60), nullable=False)
    entidad_tipo = db.Column(db.String(40))
    entidad_uuid = db.Column(db.String(36))
    empresa_id = db.Column(db.Integer)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id', ondelete='SET NULL'))
    creado_en = db.Column(db.DateTime, nullable=False, default=ahora)
