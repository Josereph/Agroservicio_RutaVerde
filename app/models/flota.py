# app/models/flota.py
"""Vehículos y conductores."""
from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos
from app.utils.tipos import Cantidad

# Jerarquía de licencias de El Salvador usada para validar asignaciones.
# Motociclista es independiente; el resto es acumulativo.
LICENCIAS = {
    'Motociclista': 0,
    'Particular': 1,
    'Liviana': 2,
    'Pesada': 3,
    'Pesada T': 4,
}


class TipoVehiculo(IdentidadGlobal, Versionado, db.Model):
    __tablename__ = 'tipos_vehiculo'
    __table_args__ = (valores_permitidos('licencia_requerida', LICENCIAS, nulo=True),)

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(40), nullable=False, unique=True)
    descripcion = db.Column(db.String(150))
    # Licencia mínima exigida al conductor; configurable por la empresa.
    licencia_requerida = db.Column(db.String(20))
    activo = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f'<TipoVehiculo {self.nombre}>'


class Vehiculo(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'vehiculos'

    ESTADOS = {
        'disponible': 'Disponible',
        'en_servicio': 'En servicio',
        'en_mantenimiento': 'En mantenimiento',
        'fuera_de_servicio': 'Fuera de servicio',
    }
    ESTADOS_NO_ASIGNABLES = {'en_mantenimiento', 'fuera_de_servicio'}
    __table_args__ = (
        db.CheckConstraint('capacidad_kg > 0', name='capacidad_positiva'),
        db.CheckConstraint('km_actual >= 0', name='km_no_negativo'),
        db.CheckConstraint('volumen_m3 IS NULL OR volumen_m3 > 0', name='volumen_positivo'),
        valores_permitidos('estado', ESTADOS),
    )

    id = db.Column(db.Integer, primary_key=True)
    codigo_unidad = db.Column(db.String(20), nullable=False, unique=True)
    placa = db.Column(db.String(15), nullable=False, unique=True)
    vin = db.Column(db.String(17), unique=True)
    tipo_id = db.Column(db.Integer, db.ForeignKey('tipos_vehiculo.id'), nullable=False, index=True)
    marca = db.Column(db.String(40))
    modelo = db.Column(db.String(40))
    anio = db.Column(db.Integer)
    capacidad_kg = db.Column(Cantidad(), nullable=False)
    volumen_m3 = db.Column(Cantidad())
    estado = db.Column(db.String(20), nullable=False, default='disponible', index=True)
    km_actual = db.Column(db.Integer, nullable=False, default=0)
    aseguradora = db.Column(db.String(80))
    poliza_numero = db.Column(db.String(40))
    fecha_venc_seguro = db.Column(db.Date)
    fecha_venc_circulacion = db.Column(db.Date)
    observaciones = db.Column(db.Text)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    tipo = db.relationship('TipoVehiculo')
    servicios = db.relationship('Servicio', back_populates='vehiculo', lazy='dynamic')
    mantenimientos = db.relationship('Mantenimiento', back_populates='vehiculo', lazy='dynamic')

    @property
    def asignable(self):
        return self.activo and self.estado not in self.ESTADOS_NO_ASIGNABLES

    @property
    def etiqueta(self):
        return f'{self.codigo_unidad} · {self.placa}'

    def __repr__(self):
        return f'<Vehiculo {self.placa}>'


class Conductor(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'conductores'

    ESTADOS = {
        'activo': 'Activo',
        'vacaciones': 'De vacaciones',
        'suspendido': 'Suspendido',
        'inactivo': 'Inactivo (baja)',
    }
    __table_args__ = (valores_permitidos('estado', ESTADOS), valores_permitidos('licencia_categoria', LICENCIAS))

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False, index=True)
    documento = db.Column(db.String(20), nullable=False, unique=True)
    telefono = db.Column(db.String(30))
    correo = db.Column(db.String(120))
    licencia_numero = db.Column(db.String(30))
    licencia_categoria = db.Column(db.String(20), nullable=False)
    licencia_vencimiento = db.Column(db.Date, nullable=False)
    estado = db.Column(db.String(15), nullable=False, default='activo', index=True)
    notas = db.Column(db.String(255))

    servicios = db.relationship('Servicio', back_populates='conductor', lazy='dynamic')

    def licencia_vigente(self, fecha) -> bool:
        return self.licencia_vencimiento is not None and self.licencia_vencimiento >= fecha

    def licencia_cubre(self, requerida: str | None) -> bool:
        if not requerida:
            return True
        if requerida == 'Motociclista':
            return self.licencia_categoria == 'Motociclista'
        return LICENCIAS.get(self.licencia_categoria, -1) >= LICENCIAS.get(requerida, 99)

    def __repr__(self):
        return f'<Conductor {self.nombre}>'
