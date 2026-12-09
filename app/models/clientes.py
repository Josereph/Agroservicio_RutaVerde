# app/models/clientes.py
from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos


class Cliente(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'clientes'

    TIPOS = {'particular': 'Particular', 'empresa': 'Empresa'}
    __table_args__ = (valores_permitidos('tipo', TIPOS),)

    id = db.Column(db.Integer, primary_key=True)
    tipo = db.Column(db.String(12), nullable=False, default='particular')
    nombre = db.Column(db.String(150), nullable=False, index=True)
    # DUI (particular) o NIT (empresa). Se guarda normalizado y es único.
    documento = db.Column(db.String(30), unique=True)
    nrc = db.Column(db.String(30))
    contacto_nombre = db.Column(db.String(120))
    telefono = db.Column(db.String(30))
    correo = db.Column(db.String(150))
    direccion = db.Column(db.String(255))
    municipio_id = db.Column(db.Integer, db.ForeignKey('municipios.id'))
    notas = db.Column(db.Text)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    municipio = db.relationship('Municipio')
    servicios = db.relationship('Servicio', back_populates='cliente', lazy='dynamic')
    ubicaciones = db.relationship('Ubicacion', back_populates='cliente')

    def __repr__(self):
        return f'<Cliente {self.nombre}>'
