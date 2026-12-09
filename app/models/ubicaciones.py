# app/models/ubicaciones.py
from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos


class Departamento(db.Model):
    __tablename__ = 'departamentos'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    municipios = db.relationship('Municipio', back_populates='departamento',
                                 order_by='Municipio.nombre')

    def __repr__(self):
        return f'<Departamento {self.nombre}>'


class Municipio(db.Model):
    __tablename__ = 'municipios'
    __table_args__ = (db.UniqueConstraint('departamento_id', 'nombre', name='uq_municipio_departamento'),)

    id = db.Column(db.Integer, primary_key=True)
    departamento_id = db.Column(db.Integer, db.ForeignKey('departamentos.id'), nullable=False, index=True)
    nombre = db.Column(db.String(100), nullable=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    departamento = db.relationship('Departamento', back_populates='municipios')

    @property
    def nombre_completo(self):
        return f'{self.nombre}, {self.departamento.nombre}'

    def __repr__(self):
        return f'<Municipio {self.nombre}>'


class Ubicacion(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Dirección concreta usada como origen o destino de servicios.

    El departamento se deriva del municipio, por lo que no puede existir una
    ubicación con un municipio asociado a un departamento incorrecto.
    """
    __tablename__ = 'ubicaciones'

    TIPOS = {'origen': 'Origen', 'destino': 'Destino', 'ambos': 'Origen y destino'}
    __table_args__ = (valores_permitidos('tipo', TIPOS),)

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    municipio_id = db.Column(db.Integer, db.ForeignKey('municipios.id'), nullable=False, index=True)
    direccion = db.Column(db.String(255), nullable=False)
    referencia = db.Column(db.String(255))
    tipo = db.Column(db.String(10), nullable=False, default='ambos')
    frecuente = db.Column(db.Boolean, nullable=False, default=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey('clientes.id'), index=True)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    municipio = db.relationship('Municipio')
    cliente = db.relationship('Cliente', back_populates='ubicaciones')

    @property
    def departamento(self):
        return self.municipio.departamento

    @property
    def descripcion_corta(self):
        return f'{self.nombre} — {self.municipio.nombre}, {self.municipio.departamento.nombre}'

    def __repr__(self):
        return f'<Ubicacion {self.nombre}>'
