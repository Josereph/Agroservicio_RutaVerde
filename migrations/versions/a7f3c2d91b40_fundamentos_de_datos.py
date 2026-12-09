"""Fase 2 - fundamentos de datos: identidad global, versionado, restricciones,
unidades de medida, instalación, bandeja de salida e idempotencia.

Transformación de datos (sin pérdida):
- Cada fila existente recibe un ``uuid`` v7 nuevo (orden de creación = orden de ``id``).
- Las tablas versionadas reciben ``version = 1``.
- Se crea la fila única de ``instalacion`` y el catálogo de unidades de medida.
- Antes de añadir cualquier CHECK se verifica que ningún dato existente lo viole;
  si alguno lo viola, la migración se detiene sin modificar nada y lista los casos.

Revision ID: a7f3c2d91b40
Revises: 83136e2cd7a5
Create Date: 2026-12-09 11:00:00
"""
import os
import time
import uuid as _uuid
from datetime import datetime
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

import app.utils.tipos  # noqa: F401  (tipos de columna propios)

revision = 'a7f3c2d91b40'
down_revision = '83136e2cd7a5'
branch_labels = None
depends_on = None

# Definiciones congeladas en esta revisión (no se importan de los modelos, que pueden cambiar).
TABLAS_UUID = ['archivos', 'auditoria', 'clientes', 'cobros', 'conductores', 'gastos', 'incidencias',
               'inventario_items', 'inventario_movimientos', 'mantenimiento_repuestos', 'mantenimientos',
               'niveles_fragilidad', 'roles', 'servicio_eventos', 'servicios', 'tipos_servicio', 'tipos_vehiculo',
               'ubicaciones', 'usuarios', 'vehiculos']
TABLAS_VERSION = ['archivos', 'clientes', 'cobros', 'conductores', 'gastos', 'incidencias', 'inventario_items',
                  'mantenimientos', 'niveles_fragilidad', 'roles', 'servicios', 'tipos_servicio', 'tipos_vehiculo',
                  'ubicaciones', 'usuarios', 'vehiculos']
CHECKS = {
    'alertas': [
        ('ck_alertas_estado_valido', "estado IN ('activa', 'descartada', 'resuelta')"),
        ('ck_alertas_prioridad_valido', "prioridad IN ('alta', 'baja', 'critica', 'media')"),
    ],
    'archivos': [
        ('ck_archivos_entidad_tipo_valido', "entidad_tipo IN ('cliente', 'conductor', 'incidencia', 'mantenimiento', 'servicio', 'vehiculo')"),
        ('ck_archivos_categoria_valido', "categoria IN ('comprobante_firmado', 'documento_conductor', 'documento_mantenimiento', 'documento_transporte', 'documento_vehiculo', 'foto_carga', 'foto_entrega', 'foto_vehiculo', 'informe_incidencia', 'otro')"),
        ('ck_archivos_tamano_positivo', 'tamano > 0'),
    ],
    'clientes': [('ck_clientes_tipo_valido', "tipo IN ('empresa', 'particular')")],
    'cobros': [('ck_cobros_metodo_valido', "metodo IN ('cheque', 'efectivo', 'otro', 'tarjeta', 'transferencia')")],
    'conductores': [
        ('ck_conductores_estado_valido', "estado IN ('activo', 'inactivo', 'suspendido', 'vacaciones')"),
        ('ck_conductores_licencia_categoria_valido', "licencia_categoria IN ('Liviana', 'Motociclista', 'Particular', 'Pesada', 'Pesada T')"),
    ],
    'gastos': [('ck_gastos_categoria_valido', "categoria IN ('combustible', 'mantenimiento', 'otro', 'peaje', 'viaticos')")],
    'incidencias': [
        ('ck_incidencias_tipo_valido', "tipo IN ('accidente', 'calidad', 'danio_carga', 'documentacion', 'entrega_fallida', 'mecanica', 'otro', 'retraso')"),
        ('ck_incidencias_estado_valido', "estado IN ('abierta', 'cerrada', 'en_proceso', 'resuelta')"),
        ('ck_incidencias_prioridad_valido', "prioridad IN ('alta', 'baja', 'critica', 'media')"),
    ],
    'inventario_items': [
        ('ck_inventario_items_costo_no_negativo', 'costo_unitario >= 0'),
        ('ck_inventario_items_minimo_no_negativo', 'stock_minimo >= 0'),
        ('ck_inventario_items_categoria_valido', "categoria IN ('herramienta', 'insumo', 'llanta', 'lubricante', 'otro', 'repuesto')"),
    ],
    'inventario_movimientos': [
        ('ck_inventario_movimientos_resultante_no_negativo', 'stock_resultante >= 0'),
        ('ck_inventario_movimientos_cantidad_no_cero', 'cantidad <> 0'),
        ('ck_inventario_movimientos_entrada_positiva', "tipo <> 'entrada' OR cantidad > 0"),
        ('ck_inventario_movimientos_tipo_valido', "tipo IN ('ajuste', 'entrada', 'salida')"),
        ('ck_inventario_movimientos_salida_negativa', "tipo <> 'salida' OR cantidad < 0"),
    ],
    'mantenimiento_repuestos': [
        ('ck_mantenimiento_repuestos_costo_no_negativo', 'costo_unitario >= 0'),
        ('ck_mantenimiento_repuestos_cantidad_positiva', 'cantidad > 0'),
    ],
    'mantenimientos': [
        ('ck_mantenimientos_km_no_negativo', 'km_registro IS NULL OR km_registro >= 0'),
        ('ck_mantenimientos_estado_valido', "estado IN ('cancelado', 'completado', 'en_proceso', 'programado')"),
        ('ck_mantenimientos_costo_no_negativo', 'costo_mano_obra >= 0'),
        ('ck_mantenimientos_tipo_valido', "tipo IN ('correctivo', 'inspeccion', 'preventivo')"),
    ],
    'servicio_eventos': [('ck_servicio_eventos_tipo_valido', "tipo IN ('asignacion', 'creacion', 'edicion', 'entrega', 'estado', 'incidencia', 'llegada', 'observacion', 'reapertura', 'reprogramacion', 'salida')")],
    'servicios': [
        ('ck_servicios_volumen_positivo', 'volumen_m3 IS NULL OR volumen_m3 > 0'),
        ('ck_servicios_unidades_positivas', 'unidades IS NULL OR unidades > 0'),
        ('ck_servicios_origen_distinto_destino', 'origen_id <> destino_id'),
        ('ck_servicios_estado_valido', "estado IN ('asignado', 'cancelado', 'con_incidencia', 'en_transito', 'entregado', 'pendiente', 'programado', 'suspendido')"),
        ('ck_servicios_prioridad_valido', "prioridad IN ('alta', 'baja', 'normal', 'urgente')"),
    ],
    'tipos_vehiculo': [('ck_tipos_vehiculo_licencia_requerida_valido', "licencia_requerida IS NULL OR licencia_requerida IN ('Liviana', 'Motociclista', 'Particular', 'Pesada', 'Pesada T')")],
    'ubicaciones': [('ck_ubicaciones_tipo_valido', "tipo IN ('ambos', 'destino', 'origen')")],
    'usuarios': [('ck_usuarios_intentos_no_negativos', 'intentos_fallidos >= 0')],
    'vehiculos': [
        ('ck_vehiculos_estado_valido', "estado IN ('disponible', 'en_mantenimiento', 'en_servicio', 'fuera_de_servicio')"),
        ('ck_vehiculos_volumen_positivo', 'volumen_m3 IS NULL OR volumen_m3 > 0'),
    ],
}
UNIDADES = [
    ('g', 'Gramo', 'masa', '1', True), ('kg', 'Kilogramo', 'masa', '1000', True),
    ('t', 'Tonelada métrica', 'masa', '1000000', True), ('lb', 'Libra', 'masa', '453.59237', True),
    ('oz', 'Onza', 'masa', '28.349523125', True), ('arroba', 'Arroba (25 lb)', 'masa', '11339.80925', True),
    ('qq', 'Quintal (100 lb)', 'masa', '45359.237', True), ('ml', 'Mililitro', 'volumen', '1', True),
    ('l', 'Litro', 'volumen', '1000', True), ('gal', 'Galón (EE. UU.)', 'volumen', '3785.411784', True),
    ('m2', 'Metro cuadrado', 'superficie', '1', True), ('ha', 'Hectárea', 'superficie', '10000', True),
    ('mz', 'Manzana', 'superficie', '6987.37', False), ('v2', 'Vara cuadrada', 'superficie', '0.698737', False),
    ('m', 'Metro', 'longitud', '1', True), ('cm', 'Centímetro', 'longitud', '0.01', True),
    ('km', 'Kilómetro', 'longitud', '1000', True), ('u', 'Unidad', 'conteo', '1', True),
    ('docena', 'Docena', 'conteo', '12', True), ('ciento', 'Ciento', 'conteo', '100', True),
]


def _uuid7() -> str:
    generador = getattr(_uuid, 'uuid7', None)
    if generador:
        return str(generador())
    ms = time.time_ns() // 1_000_000
    r = int.from_bytes(os.urandom(10), 'big')
    v = (ms << 80) | (0x7 << 76) | (((r >> 62) & 0xFFF) << 64) | (0b10 << 62) | (r & ((1 << 62) - 1))
    return str(_uuid.UUID(int=v))


def _ahora():
    return datetime.now().replace(microsecond=0)


def _verificar_datos_existentes(conexion):
    """Detiene la migración (sin cambios) si algún dato existente violaría un CHECK nuevo."""
    problemas = []
    for tabla, restricciones in CHECKS.items():
        for nombre, condicion in restricciones:
            filas = conexion.execute(sa.text(f'SELECT id FROM {tabla} WHERE NOT ({condicion}) LIMIT 20')).fetchall()
            if filas:
                problemas.append(f'{tabla}: {nombre} incumplida por id {[f[0] for f in filas]}')
    if problemas:
        raise RuntimeError('Migración detenida: hay datos que deben corregirse antes de aplicar las '
                           'restricciones nuevas (no se modificó nada):\n  ' + '\n  '.join(problemas))


def upgrade():
    conexion = op.get_bind()
    _verificar_datos_existentes(conexion)

    # 1. Tablas nuevas ------------------------------------------------------
    op.create_table('unidades_medida',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('codigo', sa.String(length=10), nullable=False),
        sa.Column('nombre', sa.String(length=40), nullable=False),
        sa.Column('magnitud', sa.String(length=12), nullable=False),
        sa.Column('factor_base', app.utils.tipos.DecimalEscalado(9), nullable=False),
        sa.Column('exacta', sa.Boolean(), nullable=False),
        sa.Column('activo', sa.Boolean(), nullable=False),
        sa.Column('uuid', sa.String(length=36), nullable=False),
        sa.CheckConstraint("magnitud IN ('conteo', 'longitud', 'masa', 'superficie', 'volumen')",
                           name=op.f('ck_unidades_medida_magnitud_valido')),
        sa.CheckConstraint('factor_base > 0', name=op.f('ck_unidades_medida_factor_positivo')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_unidades_medida')),
        sa.UniqueConstraint('codigo', name=op.f('uq_unidades_medida_codigo')),
        sa.UniqueConstraint('uuid', name=op.f('uq_unidades_medida_uuid')),
    )
    with op.batch_alter_table('unidades_medida') as batch_op:
        batch_op.create_index(batch_op.f('ix_unidades_medida_magnitud'), ['magnitud'], unique=False)

    op.create_table('instalacion',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('uuid', sa.String(length=36), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=True),
        sa.Column('creada_en', sa.DateTime(), nullable=False),
        sa.CheckConstraint('id = 1', name=op.f('ck_instalacion_fila_unica')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_instalacion')),
        sa.UniqueConstraint('uuid', name=op.f('uq_instalacion_uuid')),
    )

    op.create_table('eventos_salida',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('uuid', sa.String(length=36), nullable=False),
        sa.Column('tipo', sa.String(length=60), nullable=False),
        sa.Column('version_contrato', sa.Integer(), nullable=False),
        sa.Column('entidad_tipo', sa.String(length=40), nullable=False),
        sa.Column('entidad_uuid', sa.String(length=36), nullable=False),
        sa.Column('entidad_version', sa.Integer(), nullable=True),
        sa.Column('carga', sa.Text(), nullable=False),
        sa.Column('instalacion_uuid', sa.String(length=36), nullable=False),
        sa.Column('empresa_id', sa.Integer(), nullable=True),
        sa.Column('sucursal_id', sa.Integer(), nullable=True),
        sa.Column('origen', sa.String(length=20), nullable=False),
        sa.Column('usuario_nombre', sa.String(length=50), nullable=True),
        sa.Column('ocurrido_en', sa.DateTime(), nullable=False),
        sa.Column('estado', sa.String(length=12), nullable=False),
        sa.Column('intentos', sa.Integer(), nullable=False),
        sa.Column('proximo_intento', sa.DateTime(), nullable=True),
        sa.Column('ultimo_error', sa.Text(), nullable=True),
        sa.Column('enviado_en', sa.DateTime(), nullable=True),
        sa.Column('confirmado_en', sa.DateTime(), nullable=True),
        sa.CheckConstraint("estado IN ('confirmado', 'enviando', 'error', 'pendiente', 'rechazado')",
                           name=op.f('ck_eventos_salida_estado_valido')),
        sa.CheckConstraint('intentos >= 0', name=op.f('ck_eventos_salida_intentos_no_negativos')),
        sa.CheckConstraint('version_contrato >= 1', name=op.f('ck_eventos_salida_contrato_valido')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_eventos_salida')),
        sa.UniqueConstraint('uuid', name=op.f('uq_eventos_salida_uuid')),
    )
    with op.batch_alter_table('eventos_salida') as batch_op:
        batch_op.create_index('ix_eventos_salida_pendientes', ['estado', 'proximo_intento'], unique=False)
        batch_op.create_index('ix_eventos_salida_entidad', ['entidad_tipo', 'entidad_uuid'], unique=False)
        batch_op.create_index(batch_op.f('ix_eventos_salida_empresa_id'), ['empresa_id'], unique=False)

    op.create_table('claves_idempotencia',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('clave', sa.String(length=64), nullable=False),
        sa.Column('operacion', sa.String(length=60), nullable=False),
        sa.Column('entidad_tipo', sa.String(length=40), nullable=True),
        sa.Column('entidad_uuid', sa.String(length=36), nullable=True),
        sa.Column('empresa_id', sa.Integer(), nullable=True),
        sa.Column('usuario_id', sa.Integer(), nullable=True),
        sa.Column('creado_en', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='SET NULL',
                                name=op.f('fk_claves_idempotencia_usuario_id_usuarios')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_claves_idempotencia')),
        sa.UniqueConstraint('operacion', 'clave', name='uq_claves_idempotencia_operacion_clave'),
    )

    # 2. Identidad global y versión en tablas existentes ---------------------
    for tabla in TABLAS_UUID:
        with op.batch_alter_table(tabla) as batch_op:
            batch_op.add_column(sa.Column('uuid', sa.String(length=36), nullable=True))
            if tabla in TABLAS_VERSION:
                batch_op.add_column(sa.Column('version', sa.Integer(), server_default='1', nullable=False))
        for (id_,) in conexion.execute(sa.text(f'SELECT id FROM {tabla} ORDER BY id')).fetchall():
            conexion.execute(sa.text(f'UPDATE {tabla} SET uuid = :u WHERE id = :i'), {'u': _uuid7(), 'i': id_})
        with op.batch_alter_table(tabla) as batch_op:
            batch_op.alter_column('uuid', existing_type=sa.String(length=36), nullable=False)
            batch_op.create_unique_constraint(batch_op.f(f'uq_{tabla}_uuid'), ['uuid'])

    # 3. Restricciones de valores y rangos -----------------------------------
    for tabla, restricciones in CHECKS.items():
        with op.batch_alter_table(tabla) as batch_op:
            for nombre, condicion in restricciones:
                batch_op.create_check_constraint(op.f(nombre), condicion)

    # 4. Datos iniciales ----------------------------------------------------
    conexion.execute(sa.text('INSERT INTO instalacion (id, uuid, creada_en) VALUES (1, :u, :f)'),
                     {'u': _uuid7(), 'f': _ahora()})
    for codigo, nombre, magnitud, factor, exacta in UNIDADES:
        conexion.execute(sa.text(
            'INSERT INTO unidades_medida (codigo, nombre, magnitud, factor_base, exacta, activo, uuid) '
            'VALUES (:c, :n, :m, :f, :e, 1, :u)'),
            {'c': codigo, 'n': nombre, 'm': magnitud, 'f': int(Decimal(factor).scaleb(9)), 'e': exacta, 'u': _uuid7()})


def downgrade():
    for tabla, restricciones in CHECKS.items():
        with op.batch_alter_table(tabla) as batch_op:
            for nombre, _ in restricciones:
                batch_op.drop_constraint(op.f(nombre), type_='check')
    for tabla in TABLAS_UUID:
        with op.batch_alter_table(tabla) as batch_op:
            batch_op.drop_constraint(batch_op.f(f'uq_{tabla}_uuid'), type_='unique')
            batch_op.drop_column('uuid')
            if tabla in TABLAS_VERSION:
                batch_op.drop_column('version')
    op.drop_table('claves_idempotencia')
    with op.batch_alter_table('eventos_salida') as batch_op:
        batch_op.drop_index(batch_op.f('ix_eventos_salida_empresa_id'))
        batch_op.drop_index('ix_eventos_salida_entidad')
        batch_op.drop_index('ix_eventos_salida_pendientes')
    op.drop_table('eventos_salida')
    op.drop_table('instalacion')
    with op.batch_alter_table('unidades_medida') as batch_op:
        batch_op.drop_index(batch_op.f('ix_unidades_medida_magnitud'))
    op.drop_table('unidades_medida')
