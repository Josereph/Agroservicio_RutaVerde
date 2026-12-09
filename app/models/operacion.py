# app/models/operacion.py
"""Archivos adjuntos, incidencias, mantenimiento e inventario."""
from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado, valores_permitidos
from app.utils.fechas import ahora
from app.utils.tipos import Cantidad, Dinero


class Archivo(IdentidadGlobal, Versionado, db.Model):
    """Evidencia o documento asociado a una entidad del sistema.

    El archivo físico se guarda en instance/uploads con un nombre generado; el
    nombre original solo se conserva como metadato.
    """
    __tablename__ = 'archivos'
    ENTIDADES = {
        'servicio': 'Servicio', 'vehiculo': 'Vehículo', 'conductor': 'Conductor',
        'incidencia': 'Incidencia', 'mantenimiento': 'Mantenimiento', 'cliente': 'Cliente',
    }
    CATEGORIAS = {
        'foto_carga': 'Fotografía de la carga',
        'foto_entrega': 'Fotografía de entrega',
        'comprobante_firmado': 'Comprobante firmado',
        'documento_transporte': 'Documento de transporte',
        'documento_vehiculo': 'Documento del vehículo',
        'foto_vehiculo': 'Fotografía del vehículo',
        'documento_conductor': 'Documento del conductor',
        'informe_incidencia': 'Informe / evidencia de incidencia',
        'documento_mantenimiento': 'Documento de mantenimiento',
        'otro': 'Otro',
    }
    __table_args__ = (
        db.Index('ix_archivos_entidad', 'entidad_tipo', 'entidad_id'),
        valores_permitidos('entidad_tipo', ENTIDADES),
        valores_permitidos('categoria', CATEGORIAS),
        db.CheckConstraint('tamano > 0', name='tamano_positivo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    entidad_tipo = db.Column(db.String(20), nullable=False)
    entidad_id = db.Column(db.Integer, nullable=False)
    categoria = db.Column(db.String(30), nullable=False)
    descripcion = db.Column(db.String(255))
    nombre_original = db.Column(db.String(255), nullable=False)
    ruta_relativa = db.Column(db.String(255), nullable=False, index=True)
    mime = db.Column(db.String(60), nullable=False)
    tamano = db.Column(db.Integer, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False, index=True)
    es_legible = db.Column(db.Boolean, nullable=False, default=True)
    subido_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    subido_en = db.Column(db.DateTime, nullable=False, default=ahora)
    eliminado = db.Column(db.Boolean, nullable=False, default=False, index=True)
    eliminado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    eliminado_en = db.Column(db.DateTime)
    motivo_eliminacion = db.Column(db.String(255))

    subido_por = db.relationship('Usuario', foreign_keys=[subido_por_id])
    eliminado_por = db.relationship('Usuario', foreign_keys=[eliminado_por_id])

    @property
    def es_imagen(self):
        return self.mime.startswith('image/')


class Incidencia(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'incidencias'

    TIPOS = {
        'entrega_fallida': 'Entrega fallida',
        'danio_carga': 'Daño en la carga',
        'retraso': 'Retraso',
        'documentacion': 'Problema de documentación',
        'mecanica': 'Falla mecánica',
        'accidente': 'Accidente de tránsito',
        'calidad': 'Control de calidad rechazado',
        'otro': 'Otro',
    }
    # Tipos que exigen al menos una evidencia adjunta para poder cerrarse.
    TIPOS_REQUIEREN_EVIDENCIA = {'danio_carga', 'entrega_fallida', 'accidente'}
    ESTADOS = {'abierta': 'Abierta', 'en_proceso': 'En proceso', 'resuelta': 'Resuelta', 'cerrada': 'Cerrada'}
    PRIORIDADES = {'baja': 'Baja', 'media': 'Media', 'alta': 'Alta', 'critica': 'Crítica'}
    __table_args__ = (valores_permitidos('tipo', TIPOS), valores_permitidos('estado', ESTADOS),
                      valores_permitidos('prioridad', PRIORIDADES))

    id = db.Column(db.Integer, primary_key=True)
    servicio_id = db.Column(db.Integer, db.ForeignKey('servicios.id'), index=True)
    vehiculo_id = db.Column(db.Integer, db.ForeignKey('vehiculos.id'), index=True)
    conductor_id = db.Column(db.Integer, db.ForeignKey('conductores.id'), index=True)
    tipo = db.Column(db.String(20), nullable=False)
    prioridad = db.Column(db.String(10), nullable=False, default='media')
    titulo = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text, nullable=False)
    fecha_ocurrencia = db.Column(db.DateTime, nullable=False, default=ahora)
    responsable_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    acciones_correctivas = db.Column(db.Text)
    solucion = db.Column(db.Text)
    estado = db.Column(db.String(12), nullable=False, default='abierta', index=True)
    fecha_cierre = db.Column(db.DateTime)
    cerrada_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    creado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))

    servicio = db.relationship('Servicio', back_populates='incidencias')
    vehiculo = db.relationship('Vehiculo')
    conductor = db.relationship('Conductor')
    responsable = db.relationship('Usuario', foreign_keys=[responsable_id])
    cerrada_por = db.relationship('Usuario', foreign_keys=[cerrada_por_id])
    creado_por = db.relationship('Usuario', foreign_keys=[creado_por_id])


class Mantenimiento(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'mantenimientos'

    TIPOS = {'preventivo': 'Preventivo', 'correctivo': 'Correctivo', 'inspeccion': 'Inspección'}
    ESTADOS = {'programado': 'Programado', 'en_proceso': 'En proceso',
               'completado': 'Completado', 'cancelado': 'Cancelado'}
    __table_args__ = (
        valores_permitidos('tipo', TIPOS), valores_permitidos('estado', ESTADOS),
        db.CheckConstraint('costo_mano_obra >= 0', name='costo_no_negativo'),
        db.CheckConstraint('km_registro IS NULL OR km_registro >= 0', name='km_no_negativo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    vehiculo_id = db.Column(db.Integer, db.ForeignKey('vehiculos.id'), nullable=False, index=True)
    tipo = db.Column(db.String(12), nullable=False)
    estado = db.Column(db.String(12), nullable=False, default='programado', index=True)
    descripcion = db.Column(db.Text, nullable=False)
    fecha_programada = db.Column(db.Date, nullable=False)
    fecha_inicio = db.Column(db.DateTime)
    fecha_realizada = db.Column(db.DateTime)
    km_registro = db.Column(db.Integer)
    taller = db.Column(db.String(120))
    responsable = db.Column(db.String(120))
    costo_mano_obra = db.Column(Dinero(), nullable=False, default=0)
    observaciones = db.Column(db.Text)
    proximo_fecha = db.Column(db.Date)
    proximo_km = db.Column(db.Integer)
    # Si es verdadero, el vehículo queda bloqueado hasta su liberación autorizada.
    bloquea_vehiculo = db.Column(db.Boolean, nullable=False, default=True)
    liberado_en = db.Column(db.DateTime)
    liberado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    creado_por_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))

    vehiculo = db.relationship('Vehiculo', back_populates='mantenimientos')
    repuestos = db.relationship('MantenimientoRepuesto', back_populates='mantenimiento')
    liberado_por = db.relationship('Usuario', foreign_keys=[liberado_por_id])

    @property
    def costo_repuestos(self):
        return sum((r.cantidad * r.costo_unitario for r in self.repuestos), start=0)

    @property
    def costo_total(self):
        return (self.costo_mano_obra or 0) + self.costo_repuestos


class MantenimientoRepuesto(IdentidadGlobal, db.Model):
    __tablename__ = 'mantenimiento_repuestos'
    __table_args__ = (db.CheckConstraint('cantidad > 0', name='cantidad_positiva'),
                      db.CheckConstraint('costo_unitario >= 0', name='costo_no_negativo'))

    id = db.Column(db.Integer, primary_key=True)
    mantenimiento_id = db.Column(db.Integer, db.ForeignKey('mantenimientos.id'), nullable=False, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey('inventario_items.id'), nullable=False)
    cantidad = db.Column(Cantidad(), nullable=False)
    costo_unitario = db.Column(Dinero(), nullable=False, default=0)
    movimiento_id = db.Column(db.Integer, db.ForeignKey('inventario_movimientos.id'))

    mantenimiento = db.relationship('Mantenimiento', back_populates='repuestos')
    item = db.relationship('InventarioItem')


class InventarioItem(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'inventario_items'

    CATEGORIAS = {'repuesto': 'Repuesto', 'lubricante': 'Lubricante', 'llanta': 'Llanta',
                  'insumo': 'Insumo operativo', 'herramienta': 'Herramienta', 'otro': 'Otro'}
    __table_args__ = (
        db.CheckConstraint('stock_actual >= 0', name='stock_no_negativo'),
        db.CheckConstraint('stock_minimo >= 0', name='minimo_no_negativo'),
        db.CheckConstraint('costo_unitario >= 0', name='costo_no_negativo'),
        valores_permitidos('categoria', CATEGORIAS),
    )

    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), nullable=False, unique=True)
    descripcion = db.Column(db.String(200), nullable=False)
    categoria = db.Column(db.String(20), nullable=False, default='repuesto')
    unidad = db.Column(db.String(20), nullable=False, default='unidad')
    stock_actual = db.Column(Cantidad(), nullable=False, default=0)
    stock_minimo = db.Column(Cantidad(), nullable=False, default=0)
    costo_unitario = db.Column(Dinero(), nullable=False, default=0)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    movimientos = db.relationship('InventarioMovimiento', back_populates='item', lazy='dynamic')

    @property
    def stock_bajo(self):
        return self.activo and self.stock_minimo > 0 and self.stock_actual <= self.stock_minimo


class InventarioMovimiento(IdentidadGlobal, db.Model):
    """Kardex: solo inserción. La existencia del artículo es la suma de sus movimientos."""
    __tablename__ = 'inventario_movimientos'

    TIPOS = {'entrada': 'Entrada', 'salida': 'Salida', 'ajuste': 'Ajuste'}
    __table_args__ = (
        valores_permitidos('tipo', TIPOS),
        db.CheckConstraint('cantidad <> 0', name='cantidad_no_cero'),
        db.CheckConstraint('stock_resultante >= 0', name='resultante_no_negativo'),
        db.CheckConstraint("tipo <> 'entrada' OR cantidad > 0", name='entrada_positiva'),
        db.CheckConstraint("tipo <> 'salida' OR cantidad < 0", name='salida_negativa'),
    )

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('inventario_items.id'), nullable=False, index=True)
    tipo = db.Column(db.String(10), nullable=False)
    # Cantidad con signo: positiva incrementa el stock, negativa lo reduce.
    cantidad = db.Column(Cantidad(), nullable=False)
    stock_resultante = db.Column(Cantidad(), nullable=False)
    costo_unitario = db.Column(Dinero())
    motivo = db.Column(db.String(255), nullable=False)
    mantenimiento_id = db.Column(db.Integer, db.ForeignKey('mantenimientos.id'))
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha = db.Column(db.DateTime, nullable=False, default=ahora, index=True)

    item = db.relationship('InventarioItem', back_populates='movimientos')
    usuario = db.relationship('Usuario')
    mantenimiento = db.relationship('Mantenimiento')
