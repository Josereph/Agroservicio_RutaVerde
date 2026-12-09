# app/models/sistema.py
"""Finanzas operativas, alertas y auditoría."""
from app.extensions import db
from app.models.base import IdentidadGlobal, Versionado, valores_permitidos
from app.utils.fechas import ahora
from app.utils.tipos import Dinero


class Gasto(IdentidadGlobal, Versionado, db.Model):
    __tablename__ = 'gastos'

    CATEGORIAS = {'combustible': 'Combustible', 'peaje': 'Peaje', 'viaticos': 'Viáticos',
                  'mantenimiento': 'Mantenimiento', 'otro': 'Otro gasto operativo'}
    __table_args__ = (db.CheckConstraint('monto > 0', name='monto_positivo'), valores_permitidos('categoria', CATEGORIAS))

    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.Date, nullable=False, index=True)
    categoria = db.Column(db.String(15), nullable=False)
    descripcion = db.Column(db.String(255), nullable=False)
    monto = db.Column(Dinero(), nullable=False)
    servicio_id = db.Column(db.Integer, db.ForeignKey('servicios.id'), index=True)
    vehiculo_id = db.Column(db.Integer, db.ForeignKey('vehiculos.id'), index=True)
    conductor_id = db.Column(db.Integer, db.ForeignKey('conductores.id'))
    mantenimiento_id = db.Column(db.Integer, db.ForeignKey('mantenimientos.id'), unique=True)
    comprobante = db.Column(db.String(80))
    anulado = db.Column(db.Boolean, nullable=False, default=False)
    motivo_anulacion = db.Column(db.String(255))
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    creado_en = db.Column(db.DateTime, nullable=False, default=ahora)

    servicio = db.relationship('Servicio', back_populates='gastos')
    vehiculo = db.relationship('Vehiculo')
    conductor = db.relationship('Conductor')
    mantenimiento = db.relationship('Mantenimiento')
    usuario = db.relationship('Usuario')


class Cobro(IdentidadGlobal, Versionado, db.Model):
    """Pago efectivamente recibido de un cliente por un servicio."""
    __tablename__ = 'cobros'

    METODOS = {'efectivo': 'Efectivo', 'transferencia': 'Transferencia',
               'cheque': 'Cheque', 'tarjeta': 'Tarjeta', 'otro': 'Otro'}
    __table_args__ = (db.CheckConstraint('monto > 0', name='monto_positivo'), valores_permitidos('metodo', METODOS))

    id = db.Column(db.Integer, primary_key=True)
    servicio_id = db.Column(db.Integer, db.ForeignKey('servicios.id'), nullable=False, index=True)
    fecha = db.Column(db.Date, nullable=False, index=True)
    monto = db.Column(Dinero(), nullable=False)
    metodo = db.Column(db.String(15), nullable=False)
    referencia = db.Column(db.String(80))
    notas = db.Column(db.String(255))
    anulado = db.Column(db.Boolean, nullable=False, default=False)
    motivo_anulacion = db.Column(db.String(255))
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    creado_en = db.Column(db.DateTime, nullable=False, default=ahora)

    servicio = db.relationship('Servicio', back_populates='cobros')
    usuario = db.relationship('Usuario')


class Alerta(db.Model):
    """Alerta interna. ``clave`` identifica la condición que la origina para no
    duplicarla mientras la condición persista."""
    __tablename__ = 'alertas'

    PRIORIDADES = {'baja': 'Baja', 'media': 'Media', 'alta': 'Alta', 'critica': 'Crítica'}
    ESTADOS = {'activa': 'Activa', 'resuelta': 'Resuelta', 'descartada': 'Descartada'}
    __table_args__ = (valores_permitidos('prioridad', PRIORIDADES), valores_permitidos('estado', ESTADOS))

    id = db.Column(db.Integer, primary_key=True)
    clave = db.Column(db.String(120), nullable=False, unique=True)
    tipo = db.Column(db.String(40), nullable=False, index=True)
    prioridad = db.Column(db.String(10), nullable=False)
    titulo = db.Column(db.String(200), nullable=False)
    descripcion = db.Column(db.String(500))
    entidad_tipo = db.Column(db.String(20))
    entidad_id = db.Column(db.Integer)
    estado = db.Column(db.String(12), nullable=False, default='activa', index=True)
    creada_en = db.Column(db.DateTime, nullable=False, default=ahora)
    actualizada_en = db.Column(db.DateTime, nullable=False, default=ahora)
    resuelta_en = db.Column(db.DateTime)
    resuelta_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    nota_resolucion = db.Column(db.String(255))

    resuelta_por = db.relationship('Usuario')


class Auditoria(IdentidadGlobal, db.Model):
    """Registro inmutable de operaciones relevantes (solo inserción)."""
    __tablename__ = 'auditoria'

    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.DateTime, nullable=False, default=ahora, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id', ondelete='SET NULL'), index=True)
    usuario_nombre = db.Column(db.String(50))
    accion = db.Column(db.String(40), nullable=False, index=True)
    entidad_tipo = db.Column(db.String(30), index=True)
    entidad_id = db.Column(db.Integer)
    descripcion = db.Column(db.String(500))
    detalle = db.Column(db.Text)
    ip = db.Column(db.String(45))

    usuario = db.relationship('Usuario')
