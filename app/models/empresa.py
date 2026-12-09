"""Estructura empresarial: empresa, sucursales, puntos de venta y bodegas.

Una instalación atiende a **una** empresa (ADR-0016); la tabla admite más filas
para la futura plataforma central, pero la aplicación usa la empresa activa.
Los códigos de establecimiento y de punto de venta son los que asigna el
Ministerio de Hacienda para la facturación electrónica; se registran tal cual.
"""
from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos


class Empresa(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'empresas'

    id = db.Column(db.Integer, primary_key=True)
    nombre_comercial = db.Column(db.String(150), nullable=False)
    razon_social = db.Column(db.String(200))
    nit = db.Column(db.String(20), unique=True)
    nrc = db.Column(db.String(20))
    actividad_codigo = db.Column(db.String(10))           # código de actividad económica (catálogo de Hacienda)
    actividad_descripcion = db.Column(db.String(200))
    municipio_id = db.Column(db.Integer, db.ForeignKey('municipios.id'))
    direccion = db.Column(db.String(255))
    telefono = db.Column(db.String(30))
    correo = db.Column(db.String(150))
    activo = db.Column(db.Boolean, nullable=False, default=True)

    municipio = db.relationship('Municipio')
    sucursales = db.relationship('Sucursal', back_populates='empresa', order_by='Sucursal.id')

    def __repr__(self):
        return f'<Empresa {self.nombre_comercial}>'


class Sucursal(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'sucursales'

    TIPOS = {'casa_matriz': 'Casa matriz', 'sucursal': 'Sucursal', 'bodega': 'Bodega'}
    __table_args__ = (
        db.UniqueConstraint('empresa_id', 'nombre', name='uq_sucursales_empresa_nombre'),
        valores_permitidos('tipo', TIPOS),
    )

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey('empresas.id'), nullable=False, index=True)
    nombre = db.Column(db.String(100), nullable=False)
    tipo = db.Column(db.String(12), nullable=False, default='casa_matriz')
    codigo_establecimiento = db.Column(db.String(10))      # asignado por Hacienda
    municipio_id = db.Column(db.Integer, db.ForeignKey('municipios.id'))
    direccion = db.Column(db.String(255))
    telefono = db.Column(db.String(30))
    activo = db.Column(db.Boolean, nullable=False, default=True)
    # Punto de despacho de las entregas (H6); se crea desde municipio y dirección la primera vez.
    ubicacion_id = db.Column(db.Integer, db.ForeignKey('ubicaciones.id'))

    empresa = db.relationship('Empresa', back_populates='sucursales')
    municipio = db.relationship('Municipio')
    ubicacion = db.relationship('Ubicacion')
    puntos_venta = db.relationship('PuntoVenta', back_populates='sucursal', order_by='PuntoVenta.id')
    bodegas = db.relationship('Bodega', back_populates='sucursal', order_by='Bodega.id')

    def __repr__(self):
        return f'<Sucursal {self.nombre}>'


class Bodega(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'bodegas'
    __table_args__ = (db.UniqueConstraint('sucursal_id', 'nombre', name='uq_bodegas_sucursal_nombre'),)

    id = db.Column(db.Integer, primary_key=True)
    sucursal_id = db.Column(db.Integer, db.ForeignKey('sucursales.id'), nullable=False, index=True)
    nombre = db.Column(db.String(80), nullable=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    sucursal = db.relationship('Sucursal', back_populates='bodegas')

    def __repr__(self):
        return f'<Bodega {self.nombre}>'


class PuntoVenta(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Caja o terminal de venta. Numera sus propios documentos."""
    __tablename__ = 'puntos_venta'
    __table_args__ = (
        db.UniqueConstraint('sucursal_id', 'nombre', name='uq_puntos_venta_sucursal_nombre'),
        db.CheckConstraint('ultimo_numero >= 0', name='ultimo_numero_no_negativo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    sucursal_id = db.Column(db.Integer, db.ForeignKey('sucursales.id'), nullable=False, index=True)
    bodega_id = db.Column(db.Integer, db.ForeignKey('bodegas.id'), nullable=False)  # de dónde descuenta lo vendido
    nombre = db.Column(db.String(60), nullable=False)
    codigo_hacienda = db.Column(db.String(10))             # código de punto de venta asignado por Hacienda
    prefijo = db.Column(db.String(10), nullable=False)     # prefijo visible del correlativo (p. ej. «C1»)
    ultimo_numero = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    activo = db.Column(db.Boolean, nullable=False, default=True)

    sucursal = db.relationship('Sucursal', back_populates='puntos_venta')
    bodega = db.relationship('Bodega')

    def __repr__(self):
        return f'<PuntoVenta {self.nombre}>'
