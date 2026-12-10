"""Catálogo comercial: categorías, marcas, productos y presentaciones.

La existencia de un producto se controla en su **unidad base** (una unidad del
catálogo ``unidades_medida`` elegida por producto: libra, kilogramo, litro,
unidad…). Cada **presentación** es una forma de venderlo (saco de 100 lb,
libra suelta, galón) con su factor en unidades base, su código de barras y su
precio de venta **con IVA incluido** cuando el producto está gravado.
"""
from decimal import Decimal

from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos
from app.utils.tipos import Cantidad, Dinero, Factor, PrecioUnitario


class CategoriaProducto(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'categorias_producto'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(80), nullable=False, unique=True)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f'<CategoriaProducto {self.nombre}>'


class Marca(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'marcas'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(80), nullable=False, unique=True)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f'<Marca {self.nombre}>'


class Producto(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'productos'

    TIPOS = {
        'fertilizante': 'Fertilizante', 'insecticida': 'Insecticida', 'fungicida': 'Fungicida',
        'herbicida': 'Herbicida', 'semilla': 'Semilla', 'veterinario': 'Producto veterinario',
        'alimento_animal': 'Alimento para animales', 'herramienta': 'Herramienta', 'equipo': 'Equipo',
        'otro': 'Otro',
    }
    IMPUESTOS = {'gravado': 'Gravado (IVA 13 %)', 'exento': 'Exento de IVA'}
    __table_args__ = (
        valores_permitidos('tipo', TIPOS),
        valores_permitidos('impuesto', IMPUESTOS),
        db.CheckConstraint('existencia_minima >= 0', name='minimo_no_negativo'),
        db.CheckConstraint('costo_promedio >= 0', name='costo_no_negativo'),
        db.CheckConstraint('controla_vencimiento = 0 OR controla_lote = 1', name='vencimiento_requiere_lote'),
    )

    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(30), nullable=False, unique=True)
    nombre = db.Column(db.String(150), nullable=False, index=True)
    descripcion = db.Column(db.Text)
    tipo = db.Column(db.String(20), nullable=False, default='otro')
    categoria_id = db.Column(db.Integer, db.ForeignKey('categorias_producto.id'), index=True)
    marca_id = db.Column(db.Integer, db.ForeignKey('marcas.id'))
    unidad_base_id = db.Column(db.Integer, db.ForeignKey('unidades_medida.id'), nullable=False)
    ingrediente_activo = db.Column(db.String(200))
    registro_sanitario = db.Column(db.String(60))
    impuesto = db.Column(db.String(10), nullable=False, default='gravado')
    controla_lote = db.Column(db.Boolean, nullable=False, default=False)
    controla_vencimiento = db.Column(db.Boolean, nullable=False, default=False)
    existencia_minima = db.Column(Cantidad(), nullable=False, default=Decimal('0'))   # en unidad base
    costo_promedio = db.Column(PrecioUnitario(), nullable=False, default=Decimal('0'))  # por unidad base, sin IVA
    activo = db.Column(db.Boolean, nullable=False, default=True)

    categoria = db.relationship('CategoriaProducto')
    marca = db.relationship('Marca')
    unidad_base = db.relationship('UnidadMedida')
    presentaciones = db.relationship('Presentacion', back_populates='producto',
                                     order_by='Presentacion.factor')

    @property
    def presentacion_principal(self):
        return next((p for p in self.presentaciones if p.es_principal), None)

    @property
    def presentaciones_activas(self):
        return [p for p in self.presentaciones if p.activo]

    def __repr__(self):
        return f'<Producto {self.sku}>'


class Presentacion(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'presentaciones'
    __table_args__ = (
        db.UniqueConstraint('producto_id', 'nombre', name='uq_presentaciones_producto_nombre'),
        db.CheckConstraint('factor > 0', name='factor_positivo'),
        db.CheckConstraint('precio >= 0', name='precio_no_negativo'),
        db.CheckConstraint('precio_mayoreo IS NULL OR precio_mayoreo >= 0', name='mayoreo_no_negativo'),
        db.CheckConstraint('mayoreo_desde IS NULL OR (precio_mayoreo IS NOT NULL AND mayoreo_desde > 0)',
                           name='mayoreo_desde_con_precio'),
    )

    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False, index=True)
    nombre = db.Column(db.String(60), nullable=False)
    factor = db.Column(Factor(), nullable=False, default=Decimal('1'))    # unidades base por presentación
    codigo_barras = db.Column(db.String(40), unique=True)
    precio = db.Column(Dinero(), nullable=False, default=Decimal('0'))     # precio de venta final (IVA incluido)
    # Precio mayorista (IVA incluido): para clientes mayoristas siempre y, si hay ``mayoreo_desde``, para
    # cualquiera que compre al menos esa cantidad de esta presentación.
    precio_mayoreo = db.Column(Dinero())
    mayoreo_desde = db.Column(Cantidad())
    es_principal = db.Column(db.Boolean, nullable=False, default=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    producto = db.relationship('Producto', back_populates='presentaciones')

    @property
    def descripcion(self):
        return f'{self.producto.nombre} — {self.nombre}'

    def __repr__(self):
        return f'<Presentacion {self.producto_id}:{self.nombre}>'
