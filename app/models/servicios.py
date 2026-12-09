# app/models/servicios.py
from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos
from app.utils.fechas import ahora
from app.utils.tipos import Cantidad, Dinero


class TipoServicio(IdentidadGlobal, Versionado, db.Model):
    __tablename__ = 'tipos_servicio'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(40), nullable=False, unique=True)
    activo = db.Column(db.Boolean, nullable=False, default=True)


class NivelFragilidad(IdentidadGlobal, Versionado, db.Model):
    __tablename__ = 'niveles_fragilidad'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(30), nullable=False, unique=True)
    descripcion = db.Column(db.Text)
    orden = db.Column(db.Integer, nullable=False, default=0)


class Servicio(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Servicio logístico (tabla central)."""
    __tablename__ = 'servicios'

    ESTADOS = {
        'pendiente': 'Pendiente',
        'programado': 'Programado',
        'asignado': 'Asignado',
        'en_transito': 'En tránsito',
        'con_incidencia': 'Con incidencia',
        'suspendido': 'Suspendido',
        'entregado': 'Entregado',
        'cancelado': 'Cancelado',
    }
    # Estados en los que el servicio ocupa su vehículo y conductor.
    ESTADOS_OCUPAN_RECURSOS = {'programado', 'asignado', 'en_transito', 'con_incidencia'}
    ESTADOS_ABIERTOS = {'pendiente', 'programado', 'asignado', 'en_transito', 'con_incidencia', 'suspendido'}
    ESTADOS_FINALES = {'entregado', 'cancelado'}
    PRIORIDADES = {'baja': 'Baja', 'normal': 'Normal', 'alta': 'Alta', 'urgente': 'Urgente'}
    __table_args__ = (
        db.CheckConstraint('peso_kg IS NULL OR peso_kg > 0', name='peso_positivo'),
        db.CheckConstraint('precio_acordado >= 0', name='precio_no_negativo'),
        db.CheckConstraint('volumen_m3 IS NULL OR volumen_m3 > 0', name='volumen_positivo'),
        db.CheckConstraint('unidades IS NULL OR unidades > 0', name='unidades_positivas'),
        db.CheckConstraint('origen_id <> destino_id', name='origen_distinto_destino'),
        valores_permitidos('estado', ESTADOS),
        valores_permitidos('prioridad', PRIORIDADES),
        db.Index('ix_servicios_programacion', 'fecha_programada_inicio', 'fecha_programada_fin'),
    )

    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(20), nullable=False, unique=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('clientes.id'), nullable=False, index=True)
    tipo_servicio_id = db.Column(db.Integer, db.ForeignKey('tipos_servicio.id'), nullable=False)
    fragilidad_id = db.Column(db.Integer, db.ForeignKey('niveles_fragilidad.id'))
    origen_id = db.Column(db.Integer, db.ForeignKey('ubicaciones.id'), nullable=False)
    destino_id = db.Column(db.Integer, db.ForeignKey('ubicaciones.id'), nullable=False)

    descripcion_carga = db.Column(db.Text, nullable=False)
    peso_kg = db.Column(Cantidad())
    volumen_m3 = db.Column(Cantidad())
    unidades = db.Column(db.Integer)
    precio_acordado = db.Column(Dinero(), nullable=False, default=0)
    moneda = db.Column(db.String(3), nullable=False, default='USD')
    prioridad = db.Column(db.String(10), nullable=False, default='normal')
    observaciones = db.Column(db.Text)

    fecha_programada_inicio = db.Column(db.DateTime)
    fecha_programada_fin = db.Column(db.DateTime)
    fecha_inicio = db.Column(db.DateTime)
    fecha_fin = db.Column(db.DateTime)

    vehiculo_id = db.Column(db.Integer, db.ForeignKey('vehiculos.id'), index=True)
    conductor_id = db.Column(db.Integer, db.ForeignKey('conductores.id'), index=True)
    asignado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    asignado_en = db.Column(db.DateTime)

    estado = db.Column(db.String(20), nullable=False, default='pendiente', index=True)
    receptor_nombre = db.Column(db.String(120))
    receptor_documento = db.Column(db.String(30))
    creado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    venta_id = db.Column(db.Integer, db.ForeignKey('ventas.id'), index=True)     # entrega de una venta (H6)

    cliente = db.relationship('Cliente', back_populates='servicios')
    tipo_servicio = db.relationship('TipoServicio')
    fragilidad = db.relationship('NivelFragilidad')
    origen = db.relationship('Ubicacion', foreign_keys=[origen_id])
    destino = db.relationship('Ubicacion', foreign_keys=[destino_id])
    vehiculo = db.relationship('Vehiculo', back_populates='servicios')
    conductor = db.relationship('Conductor', back_populates='servicios')
    creado_por = db.relationship('Usuario', foreign_keys=[creado_por_id])
    asignado_por = db.relationship('Usuario', foreign_keys=[asignado_por_id])
    venta = db.relationship('Venta')
    eventos = db.relationship('ServicioEvento', back_populates='servicio',
                              order_by='ServicioEvento.fecha', lazy='dynamic')
    cobros = db.relationship('Cobro', back_populates='servicio', lazy='dynamic')
    gastos = db.relationship('Gasto', back_populates='servicio', lazy='dynamic')
    incidencias = db.relationship('Incidencia', back_populates='servicio', lazy='dynamic')

    @property
    def atrasado(self) -> bool:
        return (self.estado in self.ESTADOS_ABIERTOS and self.fecha_programada_fin is not None
                and self.fecha_programada_fin < ahora())

    @property
    def sin_asignar(self) -> bool:
        return self.estado in {'pendiente', 'programado'} and (self.vehiculo_id is None or self.conductor_id is None)

    def __repr__(self):
        return f'<Servicio {self.codigo}>'


class ServicioEvento(IdentidadGlobal, db.Model):
    """Historial cronológico del servicio: estados, ediciones, asignaciones y
    eventos de seguimiento (salida, llegada, entrega, observaciones)."""
    __tablename__ = 'servicio_eventos'

    TIPOS = {
        'creacion': 'Creación',
        'estado': 'Cambio de estado',
        'edicion': 'Edición',
        'asignacion': 'Asignación',
        'reprogramacion': 'Reprogramación',
        'salida': 'Salida registrada',
        'llegada': 'Llegada a destino',
        'entrega': 'Entrega confirmada',
        'observacion': 'Observación',
        'incidencia': 'Incidencia',
        'reapertura': 'Reapertura autorizada',
    }
    __table_args__ = (valores_permitidos('tipo', TIPOS),)

    id = db.Column(db.Integer, primary_key=True)
    servicio_id = db.Column(db.Integer, db.ForeignKey('servicios.id'), nullable=False, index=True)
    fecha = db.Column(db.DateTime, nullable=False, default=ahora, index=True)
    tipo = db.Column(db.String(20), nullable=False)
    estado_anterior = db.Column(db.String(20))
    estado_nuevo = db.Column(db.String(20))
    descripcion = db.Column(db.Text)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))

    servicio = db.relationship('Servicio', back_populates='eventos')
    usuario = db.relationship('Usuario')
