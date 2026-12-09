"""Punto de venta: turnos de caja, movimientos de efectivo, ventas, líneas y pagos.

Reglas (docs/DATA_INTEGRITY.md §7):
- Solo ventas de contado: la suma de los pagos cubre el total (no hay crédito).
- La venta copia precio, impuesto y costo de cada línea: cambios posteriores del
  catálogo no alteran ventas registradas.
- Correlativo por caja (``puntos_venta.ultimo_numero``), reservado en la transacción.
- Una caja y un cajero tienen como máximo **un** turno abierto (índices únicos parciales).
- Una venta no se edita: se **anula** con motivo mientras su turno siga abierto.
"""
from decimal import Decimal

from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos
from app.utils.fechas import ahora
from app.utils.tipos import Cantidad, Dinero, Factor, PrecioUnitario

CERO = Decimal('0')


class TurnoCaja(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Periodo de trabajo de un cajero en una caja, desde la apertura con fondo hasta el arqueo."""
    __tablename__ = 'turnos_caja'

    ESTADOS = {'abierto': 'Abierto', 'cerrado': 'Cerrado'}
    __table_args__ = (
        valores_permitidos('estado', ESTADOS),
        db.CheckConstraint('fondo_inicial >= 0', name='fondo_no_negativo'),
        db.CheckConstraint('efectivo_contado IS NULL OR efectivo_contado >= 0', name='contado_no_negativo'),
        db.CheckConstraint("estado = 'abierto' OR (cerrado_en IS NOT NULL AND efectivo_contado IS NOT NULL)",
                           name='cierre_completo'),
        db.Index('uq_turnos_caja_abierto_por_caja', 'punto_venta_id', unique=True,
                 sqlite_where=db.text("estado = 'abierto'"), postgresql_where=db.text("estado = 'abierto'")),
        db.Index('uq_turnos_caja_abierto_por_usuario', 'usuario_id', unique=True,
                 sqlite_where=db.text("estado = 'abierto'"), postgresql_where=db.text("estado = 'abierto'")),
    )

    id = db.Column(db.Integer, primary_key=True)
    punto_venta_id = db.Column(db.Integer, db.ForeignKey('puntos_venta.id'), nullable=False, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    estado = db.Column(db.String(10), nullable=False, default='abierto')
    abierto_en = db.Column(db.DateTime, nullable=False, default=ahora, index=True)
    fondo_inicial = db.Column(Dinero(), nullable=False, default=CERO)
    cerrado_en = db.Column(db.DateTime)
    cerrado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    # Fotografía del arqueo al cerrar (no se recalcula después).
    total_ventas = db.Column(Dinero())
    efectivo_esperado = db.Column(Dinero())
    efectivo_contado = db.Column(Dinero())
    diferencia = db.Column(Dinero())                       # contado - esperado (negativo = faltante)
    observaciones = db.Column(db.Text)

    punto_venta = db.relationship('PuntoVenta')
    usuario = db.relationship('Usuario', foreign_keys=[usuario_id])
    cerrado_por = db.relationship('Usuario', foreign_keys=[cerrado_por_id])
    movimientos = db.relationship('MovimientoCaja', back_populates='turno', order_by='MovimientoCaja.id')

    @property
    def abierto(self) -> bool:
        return self.estado == 'abierto'


class MovimientoCaja(IdentidadGlobal, db.Model):
    """Entrada o salida de efectivo que no es una venta (cambio adicional, retiro a bóveda, pago menor)."""
    __tablename__ = 'movimientos_caja'

    TIPOS = {'ingreso': 'Ingreso de efectivo', 'retiro': 'Retiro de efectivo'}
    __table_args__ = (
        valores_permitidos('tipo', TIPOS),
        db.CheckConstraint('monto > 0', name='monto_positivo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    turno_id = db.Column(db.Integer, db.ForeignKey('turnos_caja.id'), nullable=False, index=True)
    tipo = db.Column(db.String(10), nullable=False)
    monto = db.Column(Dinero(), nullable=False)
    motivo = db.Column(db.String(255), nullable=False)
    fecha = db.Column(db.DateTime, nullable=False, default=ahora)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))

    turno = db.relationship('TurnoCaja', back_populates='movimientos')
    usuario = db.relationship('Usuario')


class Venta(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    """Venta de contado en una caja. El total incluye IVA; ``gravado`` y ``exento`` lo desglosan."""
    __tablename__ = 'ventas'

    TIPOS_DOCUMENTO = {'ticket': 'Ticket de venta'}         # DTE (factura, CCF): hito H8
    ESTADOS = {'completada': 'Completada', 'anulada': 'Anulada'}
    __table_args__ = (
        valores_permitidos('tipo_documento', TIPOS_DOCUMENTO),
        valores_permitidos('estado', ESTADOS),
        db.UniqueConstraint('punto_venta_id', 'numero', name='uq_ventas_punto_numero'),
        db.CheckConstraint('numero > 0', name='numero_positivo'),
        db.CheckConstraint('gravado >= 0 AND exento >= 0 AND iva >= 0 AND descuento >= 0 AND costo_total >= 0',
                           name='importes_no_negativos'),
        db.CheckConstraint('total = gravado + exento', name='total_cuadra'),
        db.CheckConstraint('recibido >= 0 AND cambio >= 0', name='efectivo_no_negativo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    punto_venta_id = db.Column(db.Integer, db.ForeignKey('puntos_venta.id'), nullable=False)
    turno_id = db.Column(db.Integer, db.ForeignKey('turnos_caja.id'), nullable=False, index=True)
    bodega_id = db.Column(db.Integer, db.ForeignKey('bodegas.id'), nullable=False)
    numero = db.Column(db.Integer, nullable=False)
    codigo = db.Column(db.String(30), nullable=False, unique=True)          # prefijo-correlativo, p. ej. C1-000123
    tipo_documento = db.Column(db.String(10), nullable=False, default='ticket')
    fecha = db.Column(db.DateTime, nullable=False, default=ahora, index=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('clientes.id'))
    cliente_nombre = db.Column(db.String(150), nullable=False, default='Consumidor final')
    cliente_documento = db.Column(db.String(30))
    gravado = db.Column(Dinero(), nullable=False, default=CERO)      # ventas gravadas, IVA incluido
    exento = db.Column(Dinero(), nullable=False, default=CERO)
    iva = db.Column(Dinero(), nullable=False, default=CERO)          # IVA contenido en ``gravado``
    descuento = db.Column(Dinero(), nullable=False, default=CERO)    # informativo: ya restado en las líneas
    total = db.Column(Dinero(), nullable=False, default=CERO)
    costo_total = db.Column(Dinero(), nullable=False, default=CERO)  # costo promedio al momento de vender
    recibido = db.Column(Dinero(), nullable=False, default=CERO)     # efectivo entregado por el cliente
    cambio = db.Column(Dinero(), nullable=False, default=CERO)
    estado = db.Column(db.String(12), nullable=False, default='completada')
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    anulada_en = db.Column(db.DateTime)
    anulada_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    motivo_anulacion = db.Column(db.String(255))

    punto_venta = db.relationship('PuntoVenta')
    turno = db.relationship('TurnoCaja')
    bodega = db.relationship('Bodega')
    cliente = db.relationship('Cliente')
    usuario = db.relationship('Usuario', foreign_keys=[usuario_id])
    anulada_por = db.relationship('Usuario', foreign_keys=[anulada_por_id])
    lineas = db.relationship('VentaLinea', back_populates='venta', order_by='VentaLinea.id')
    pagos = db.relationship('VentaPago', back_populates='venta', order_by='VentaPago.id')

    @property
    def subtotal_sin_iva(self) -> Decimal:
        return self.total - self.iva

    @property
    def ganancia(self) -> Decimal:
        return self.total - self.iva - self.costo_total


class VentaLinea(IdentidadGlobal, db.Model):
    __tablename__ = 'venta_lineas'

    IMPUESTOS = {'gravado': 'Gravado', 'exento': 'Exento'}
    __table_args__ = (
        valores_permitidos('impuesto', IMPUESTOS),
        db.CheckConstraint('cantidad > 0', name='cantidad_positiva'),
        db.CheckConstraint('factor > 0', name='factor_positivo'),
        db.CheckConstraint('precio_unitario >= 0 AND descuento >= 0 AND total >= 0 AND costo_unitario >= 0',
                           name='importes_no_negativos'),
    )

    id = db.Column(db.Integer, primary_key=True)
    venta_id = db.Column(db.Integer, db.ForeignKey('ventas.id'), nullable=False, index=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False, index=True)
    presentacion_id = db.Column(db.Integer, db.ForeignKey('presentaciones.id'), nullable=False)
    descripcion = db.Column(db.String(220), nullable=False)
    cantidad = db.Column(Cantidad(), nullable=False)                # en presentaciones
    factor = db.Column(Factor(), nullable=False)                    # unidades base por presentación
    precio_unitario = db.Column(Dinero(), nullable=False)           # IVA incluido, copiado del catálogo
    descuento = db.Column(Dinero(), nullable=False, default=CERO)   # monto de la línea
    total = db.Column(Dinero(), nullable=False)                     # cantidad × precio − descuento
    impuesto = db.Column(db.String(10), nullable=False)
    costo_unitario = db.Column(PrecioUnitario(), nullable=False)    # por unidad base, sin IVA

    venta = db.relationship('Venta', back_populates='lineas')
    producto = db.relationship('Producto')
    presentacion = db.relationship('Presentacion')

    @property
    def cantidad_base(self) -> Decimal:
        return self.cantidad * self.factor


class VentaPago(IdentidadGlobal, db.Model):
    __tablename__ = 'venta_pagos'

    FORMAS = {'efectivo': 'Efectivo', 'tarjeta': 'Tarjeta', 'transferencia': 'Transferencia'}
    __table_args__ = (
        valores_permitidos('forma', FORMAS),
        db.CheckConstraint('monto > 0', name='monto_positivo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    venta_id = db.Column(db.Integer, db.ForeignKey('ventas.id'), nullable=False, index=True)
    forma = db.Column(db.String(15), nullable=False)
    monto = db.Column(Dinero(), nullable=False)                     # importe aplicado a la venta
    referencia = db.Column(db.String(60))                           # voucher o número de transferencia

    venta = db.relationship('Venta', back_populates='pagos')
