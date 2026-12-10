"""Inventario comercial: proveedores, lotes, existencias, kardex y compras.

Reglas (docs/DATA_INTEGRITY.md §6):
- ``movimientos_inventario`` es de solo inserción; las correcciones son movimientos nuevos.
- ``existencias`` es el saldo por (producto, bodega, lote); se actualiza solo en la
  transacción del movimiento, con una sentencia condicional que impide negativos.
- Las cantidades están en la **unidad base** del producto.
- Costeo: promedio ponderado por producto (``productos.costo_promedio``, sin IVA).
"""
from datetime import date
from decimal import Decimal

from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos
from app.utils.fechas import ahora
from app.utils.tipos import Cantidad, Dinero, Factor, PrecioUnitario


class Proveedor(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'proveedores'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False, index=True)
    documento = db.Column(db.String(30), unique=True)        # NIT o DUI
    nrc = db.Column(db.String(30))
    contacto_nombre = db.Column(db.String(120))
    telefono = db.Column(db.String(30))
    correo = db.Column(db.String(150))
    direccion = db.Column(db.String(255))
    notas = db.Column(db.Text)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f'<Proveedor {self.nombre}>'


class Lote(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'lotes'
    __table_args__ = (db.UniqueConstraint('producto_id', 'numero', name='uq_lotes_producto_numero'),)

    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False, index=True)
    numero = db.Column(db.String(40), nullable=False)
    vencimiento = db.Column(db.Date, index=True)

    producto = db.relationship('Producto')

    @property
    def vencido(self):
        return self.vencimiento is not None and self.vencimiento < date.today()

    def __repr__(self):
        return f'<Lote {self.producto_id}:{self.numero}>'


class Existencia(db.Model):
    """Saldo derivado del kardex por producto, bodega y lote (sin lote: ``lote_id`` nulo)."""
    __tablename__ = 'existencias'
    __table_args__ = (
        db.UniqueConstraint('producto_id', 'bodega_id', 'lote_id', name='uq_existencias_producto_bodega_lote'),
        # En SQL, NULL ≠ NULL: este índice parcial impide dos saldos «sin lote» del mismo producto y bodega.
        db.Index('uq_existencias_sin_lote', 'producto_id', 'bodega_id', unique=True,
                 sqlite_where=db.text('lote_id IS NULL'), postgresql_where=db.text('lote_id IS NULL')),
        db.CheckConstraint('cantidad >= 0', name='cantidad_no_negativa'),
    )

    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False, index=True)
    bodega_id = db.Column(db.Integer, db.ForeignKey('bodegas.id'), nullable=False, index=True)
    lote_id = db.Column(db.Integer, db.ForeignKey('lotes.id'))
    cantidad = db.Column(Cantidad(), nullable=False, default=Decimal('0'))
    actualizado_en = db.Column(db.DateTime, nullable=False, default=ahora, onupdate=ahora)

    producto = db.relationship('Producto')
    bodega = db.relationship('Bodega')
    lote = db.relationship('Lote')


class MovimientoInventario(IdentidadGlobal, db.Model):
    """Kardex comercial: solo inserción. Cantidad con signo, en unidad base."""
    __tablename__ = 'movimientos_inventario'

    ENTRADAS = {'compra': 'Compra', 'anulacion_venta': 'Anulación de venta', 'ajuste_entrada': 'Ajuste (entrada)',
                'inventario_inicial': 'Inventario inicial', 'devolucion_venta': 'Devolución de cliente'}
    SALIDAS = {'venta': 'Venta', 'anulacion_compra': 'Anulación de compra', 'ajuste_salida': 'Ajuste (salida)'}
    TIPOS = {**ENTRADAS, **SALIDAS}
    __table_args__ = (
        valores_permitidos('tipo', TIPOS),
        db.CheckConstraint('cantidad <> 0', name='cantidad_no_cero'),
        db.CheckConstraint('existencia_resultante >= 0', name='resultante_no_negativa'),
        db.CheckConstraint('costo_unitario >= 0', name='costo_no_negativo'),
        db.CheckConstraint(f"tipo NOT IN ({', '.join(repr(t) for t in sorted(ENTRADAS))}) OR cantidad > 0",
                           name='entrada_positiva'),
        db.CheckConstraint(f"tipo NOT IN ({', '.join(repr(t) for t in sorted(SALIDAS))}) OR cantidad < 0",
                           name='salida_negativa'),
        db.Index('ix_movimientos_inventario_producto_fecha', 'producto_id', 'fecha'),
        db.Index('ix_movimientos_inventario_documento', 'documento_tipo', 'documento_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.DateTime, nullable=False, default=ahora)
    tipo = db.Column(db.String(20), nullable=False)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    bodega_id = db.Column(db.Integer, db.ForeignKey('bodegas.id'), nullable=False, index=True)
    lote_id = db.Column(db.Integer, db.ForeignKey('lotes.id'), index=True)
    cantidad = db.Column(Cantidad(), nullable=False)
    existencia_resultante = db.Column(Cantidad(), nullable=False)    # saldo del producto en la bodega y lote
    costo_unitario = db.Column(PrecioUnitario(), nullable=False, default=Decimal('0'))   # por unidad base, sin IVA
    documento_tipo = db.Column(db.String(20))                         # compra, venta, ajuste, conteo…
    documento_id = db.Column(db.Integer)
    motivo = db.Column(db.String(255), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))

    producto = db.relationship('Producto')
    bodega = db.relationship('Bodega')
    lote = db.relationship('Lote')
    usuario = db.relationship('Usuario')

    @property
    def es_entrada(self):
        return self.tipo in self.ENTRADAS


class Compra(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Recepción de mercadería de un proveedor; al registrarse genera las entradas de inventario."""
    __tablename__ = 'compras'

    TIPOS_DOCUMENTO = {'ccf': 'Comprobante de crédito fiscal', 'factura': 'Factura',
                       'nota_remision': 'Nota de remisión', 'sin_documento': 'Sin documento'}
    ESTADOS = {'registrada': 'Registrada', 'anulada': 'Anulada'}
    __table_args__ = (
        valores_permitidos('tipo_documento', TIPOS_DOCUMENTO),
        valores_permitidos('estado', ESTADOS),
        db.CheckConstraint('subtotal >= 0 AND iva >= 0 AND total >= 0', name='importes_no_negativos'),
        db.Index('ix_compras_proveedor_documento', 'proveedor_id', 'numero_documento'),
    )

    id = db.Column(db.Integer, primary_key=True)
    proveedor_id = db.Column(db.Integer, db.ForeignKey('proveedores.id'), nullable=False)
    bodega_id = db.Column(db.Integer, db.ForeignKey('bodegas.id'), nullable=False)
    tipo_documento = db.Column(db.String(15), nullable=False, default='ccf')
    numero_documento = db.Column(db.String(60))
    fecha = db.Column(db.Date, nullable=False, index=True)
    subtotal = db.Column(Dinero(), nullable=False, default=Decimal('0'))    # sin IVA
    iva = db.Column(Dinero(), nullable=False, default=Decimal('0'))
    total = db.Column(Dinero(), nullable=False, default=Decimal('0'))
    estado = db.Column(db.String(12), nullable=False, default='registrada')
    observaciones = db.Column(db.Text)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    anulada_en = db.Column(db.DateTime)
    anulada_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    motivo_anulacion = db.Column(db.String(255))

    proveedor = db.relationship('Proveedor')
    bodega = db.relationship('Bodega')
    usuario = db.relationship('Usuario', foreign_keys=[usuario_id])
    anulada_por = db.relationship('Usuario', foreign_keys=[anulada_por_id])
    lineas = db.relationship('CompraLinea', back_populates='compra', order_by='CompraLinea.id')


class CompraLinea(IdentidadGlobal, db.Model):
    __tablename__ = 'compra_lineas'
    __table_args__ = (
        db.CheckConstraint('cantidad > 0', name='cantidad_positiva'),
        db.CheckConstraint('factor > 0', name='factor_positivo'),
        db.CheckConstraint('costo_unitario >= 0 AND total >= 0', name='importes_no_negativos'),
    )

    id = db.Column(db.Integer, primary_key=True)
    compra_id = db.Column(db.Integer, db.ForeignKey('compras.id'), nullable=False, index=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False, index=True)
    presentacion_id = db.Column(db.Integer, db.ForeignKey('presentaciones.id'))
    descripcion = db.Column(db.String(220), nullable=False)          # copiada al registrar
    cantidad = db.Column(Cantidad(), nullable=False)                 # en la presentación comprada
    factor = db.Column(Factor(), nullable=False)                     # unidades base por presentación (copiado)
    costo_unitario = db.Column(PrecioUnitario(), nullable=False)     # por presentación, sin IVA
    total = db.Column(Dinero(), nullable=False)                      # sin IVA
    lote_id = db.Column(db.Integer, db.ForeignKey('lotes.id'))

    compra = db.relationship('Compra', back_populates='lineas')
    producto = db.relationship('Producto')
    presentacion = db.relationship('Presentacion')
    lote = db.relationship('Lote')

    @property
    def cantidad_base(self) -> Decimal:
        return self.cantidad * self.factor


class ConteoFisico(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Conteo físico de una bodega (completa o de una categoría).

    Al iniciarlo se guarda lo que el sistema tenía de cada producto y lote (``ConteoLinea.sistema``). Al aplicarlo,
    cada diferencia (contado − sistema al iniciar) se suma a la existencia **actual**: lo vendido o comprado mientras
    se contaba no se pierde.
    """
    __tablename__ = 'conteos_fisicos'

    ESTADOS = {'abierto': 'En curso', 'aplicado': 'Aplicado', 'cancelado': 'Cancelado'}
    __table_args__ = (
        valores_permitidos('estado', ESTADOS),
        db.CheckConstraint('numero > 0', name='numero_positivo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    numero = db.Column(db.Integer, nullable=False, unique=True)
    bodega_id = db.Column(db.Integer, db.ForeignKey('bodegas.id'), nullable=False, index=True)
    categoria_id = db.Column(db.Integer, db.ForeignKey('categorias_producto.id'))     # nulo: toda la bodega
    descripcion = db.Column(db.String(150), nullable=False)
    estado = db.Column(db.String(10), nullable=False, default='abierto', index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    cerrado_en = db.Column(db.DateTime)                                               # aplicado o cancelado
    cerrado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    observaciones = db.Column(db.Text)

    bodega = db.relationship('Bodega')
    categoria = db.relationship('CategoriaProducto')
    usuario = db.relationship('Usuario', foreign_keys=[usuario_id])
    cerrado_por = db.relationship('Usuario', foreign_keys=[cerrado_por_id])
    lineas = db.relationship('ConteoLinea', back_populates='conteo', order_by='ConteoLinea.id')

    @property
    def codigo(self):
        return f'CF-{self.numero:05d}'

    @property
    def abierto(self):
        return self.estado == 'abierto'

    @property
    def contadas(self):
        return sum(1 for l in self.lineas if l.contada is not None)

    @property
    def con_diferencia(self):
        return [l for l in self.lineas if l.diferencia]


class ConteoLinea(IdentidadGlobal, db.Model):
    """Un producto (y lote) del conteo, en unidad base."""
    __tablename__ = 'conteo_lineas'
    __table_args__ = (
        db.UniqueConstraint('conteo_id', 'producto_id', 'lote_id', name='uq_conteo_lineas_conteo_producto_lote'),
        db.Index('uq_conteo_lineas_sin_lote', 'conteo_id', 'producto_id', unique=True,
                 sqlite_where=db.text('lote_id IS NULL'), postgresql_where=db.text('lote_id IS NULL')),
        db.CheckConstraint('sistema >= 0', name='sistema_no_negativo'),
        db.CheckConstraint('contada IS NULL OR contada >= 0', name='contada_no_negativa'),
    )

    id = db.Column(db.Integer, primary_key=True)
    conteo_id = db.Column(db.Integer, db.ForeignKey('conteos_fisicos.id'), nullable=False, index=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    lote_id = db.Column(db.Integer, db.ForeignKey('lotes.id'))
    sistema = db.Column(Cantidad(), nullable=False)          # existencia al iniciar el conteo
    contada = db.Column(Cantidad())                            # nulo: todavía sin contar
    ajuste = db.Column(Cantidad())                             # diferencia aplicada al kardex

    conteo = db.relationship('ConteoFisico', back_populates='lineas')
    producto = db.relationship('Producto')
    lote = db.relationship('Lote')

    @property
    def diferencia(self) -> Decimal | None:
        return None if self.contada is None else self.contada - self.sistema
