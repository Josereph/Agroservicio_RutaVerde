# app/models/clientes.py
from decimal import Decimal

from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos
from app.utils.tipos import Dinero


class Cliente(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'clientes'

    TIPOS = {'particular': 'Particular', 'empresa': 'Empresa'}
    __table_args__ = (
        valores_permitidos('tipo', TIPOS),
        # Dinero se guarda en centésimas: 10000 = 100 %.
        db.CheckConstraint('descuento >= 0 AND descuento < 10000', name='descuento_valido'),
    )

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
    # Condiciones comerciales (precios y descuentos: ver app/services/precios.py)
    mayorista = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    descuento = db.Column(Dinero(), nullable=False, default=Decimal('0'), server_default='0')   # % sobre el precio

    municipio = db.relationship('Municipio')
    precios_especiales = db.relationship('PrecioEspecial', back_populates='cliente',
                                         order_by='PrecioEspecial.id')
    servicios = db.relationship('Servicio', back_populates='cliente', lazy='dynamic')
    ubicaciones = db.relationship('Ubicacion', back_populates='cliente')

    def __repr__(self):
        return f'<Cliente {self.nombre}>'


class PrecioEspecial(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Precio pactado con un cliente para una presentación (IVA incluido). Tiene prioridad sobre los demás."""
    __tablename__ = 'precios_especiales'
    __table_args__ = (
        db.UniqueConstraint('cliente_id', 'presentacion_id', name='uq_precios_especiales_cliente_presentacion'),
        db.CheckConstraint('precio >= 0', name='precio_no_negativo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('clientes.id'), nullable=False, index=True)
    presentacion_id = db.Column(db.Integer, db.ForeignKey('presentaciones.id'), nullable=False, index=True)
    precio = db.Column(Dinero(), nullable=False)

    cliente = db.relationship('Cliente', back_populates='precios_especiales')
    presentacion = db.relationship('Presentacion')
