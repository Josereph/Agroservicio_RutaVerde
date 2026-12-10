"""Compatibilidad de la migración de la Fase 2 con una base existente (revisión de las fases 0 y 1).

No existe una base de producción en el repositorio ni en ``instance/``: se construye una
base en la revisión anterior con datos realistas insertados directamente (como los dejaría
la versión anterior del programa) y se comprueba que la migración los conserva íntegros.
"""
import hashlib
import json
import sqlite3
import zipfile
from datetime import date
from decimal import Decimal

import pytest
from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect, text

from app import create_app
from app.config import TestConfig
from app.extensions import db as _db
from app.models import Cliente, Cobro, InventarioItem, Servicio, UnidadMedida, Usuario
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.utils.identificadores import es_uuid

REV_ANTERIOR = '83136e2cd7a5'
REV_FASE2 = 'a7f3c2d91b40'
TS = '2026-12-01 08:00:00.000000'

# Datos tal como los guardaba la versión anterior (decimales escalados: dinero ×100, cantidad ×1000).
FILAS = [
    ('roles', dict(id=1, nombre='Administrador', permisos_json='["clientes.ver"]', es_sistema=1,
                   creado_en=TS, actualizado_en=TS)),
    ('usuarios', dict(id=1, username='admin', nombre='Admin', password_hash='x', rol_id=1, activo=1,
                      debe_cambiar_password=0, intentos_fallidos=0, creado_en=TS, actualizado_en=TS)),
    ('departamentos', dict(id=1, nombre='Ahuachapán', activo=1)),
    ('municipios', dict(id=101, departamento_id=1, nombre='Ahuachapán Centro', activo=1)),
    ('clientes', dict(id=1, tipo='empresa', nombre='Cooperativa El Progreso', documento='0614-010190-101-1',
                      activo=1, creado_en=TS, actualizado_en=TS)),
    ('ubicaciones', dict(id=1, nombre='Bodega', municipio_id=101, direccion='Km 5', tipo='ambos', frecuente=0,
                         activo=1, creado_en=TS, actualizado_en=TS)),
    ('ubicaciones', dict(id=2, nombre='Finca', municipio_id=101, direccion='Cantón', tipo='destino', frecuente=1,
                         cliente_id=1, activo=1, creado_en=TS, actualizado_en=TS)),
    ('tipos_vehiculo', dict(id=1, nombre='Camión', licencia_requerida='Pesada', activo=1)),
    ('tipos_servicio', dict(id=1, nombre='Entrega', activo=1)),
    ('niveles_fragilidad', dict(id=1, nombre='Frágil', orden=1)),
    ('vehiculos', dict(id=1, codigo_unidad='U-01', placa='C123456', tipo_id=1, capacidad_kg=5000000,
                       estado='disponible', km_actual=1200, activo=1, creado_en=TS, actualizado_en=TS)),
    ('conductores', dict(id=1, nombre='Juan Pérez', documento='01234567-8', licencia_categoria='Pesada',
                         licencia_vencimiento='2027-12-31', estado='activo', creado_en=TS, actualizado_en=TS)),
    ('servicios', dict(id=1, codigo='RV-2026-00001', cliente_id=1, tipo_servicio_id=1, origen_id=1, destino_id=2,
                       descripcion_carga='40 sacos', fragilidad_id=1, peso_kg=2000000, precio_acordado=15000,
                       moneda='USD',
                       prioridad='normal', estado='asignado', vehiculo_id=1, conductor_id=1,
                       fecha_programada_inicio=TS, fecha_programada_fin='2026-12-01 12:00:00.000000',
                       creado_en=TS, actualizado_en=TS)),
    ('servicio_eventos', dict(id=1, servicio_id=1, fecha=TS, tipo='creacion', usuario_id=1)),
    ('cobros', dict(id=1, servicio_id=1, fecha='2026-12-01', monto=5000, metodo='efectivo', anulado=0, creado_en=TS)),
    ('gastos', dict(id=1, fecha='2026-12-01', categoria='combustible', descripcion='Diésel', monto=3050, anulado=0,
                    servicio_id=1, creado_en=TS)),
    ('inventario_items', dict(id=1, codigo='FIL-1', descripcion='Filtro', categoria='repuesto', unidad='unidad',
                              stock_actual=3000, stock_minimo=1000, costo_unitario=1250, activo=1,
                              creado_en=TS, actualizado_en=TS)),
    ('inventario_movimientos', dict(id=1, item_id=1, tipo='entrada', cantidad=5000, stock_resultante=5000,
                                    motivo='Compra', fecha=TS)),
    ('inventario_movimientos', dict(id=2, item_id=1, tipo='salida', cantidad=-2000, stock_resultante=3000,
                                    motivo='Mantenimiento', fecha=TS)),
    ('mantenimientos', dict(id=1, vehiculo_id=1, tipo='preventivo', estado='programado', descripcion='10 000 km',
                            fecha_programada='2026-12-20', costo_mano_obra=2000, bloquea_vehiculo=1,
                            creado_en=TS, actualizado_en=TS)),
    ('mantenimiento_repuestos', dict(id=1, mantenimiento_id=1, item_id=1, cantidad=2000, costo_unitario=1250,
                                     movimiento_id=2)),
    ('incidencias', dict(id=1, servicio_id=1, vehiculo_id=1, conductor_id=1, tipo='retraso', prioridad='media',
                         titulo='Lluvia', descripcion='Camino cerrado', fecha_ocurrencia=TS, estado='abierta',
                         creado_por_id=1, creado_en=TS, actualizado_en=TS)),
    ('archivos', dict(id=1, entidad_tipo='servicio', entidad_id=1, categoria='foto_entrega', nombre_original='a.jpg',
                      ruta_relativa='2026/12/a.jpg', mime='image/jpeg', tamano=1024, sha256='0' * 64, es_legible=1,
                      subido_en=TS, eliminado=0)),
    ('alertas', dict(id=1, clave='lic:1', tipo='licencia', prioridad='media', titulo='Licencia', estado='activa',
                     creada_en=TS, actualizada_en=TS)),
    ('auditoria', dict(id=1, fecha=TS, usuario_id=1, usuario_nombre='admin', accion='crear', entidad_tipo='cliente',
                       entidad_id=1)),
    ('configuracion', dict(clave='empresa_nombre', valor='Agroservicio Ruta Verde', actualizado_en=TS)),
]


def _insertar(filas):
    for tabla, valores in filas:
        columnas = ', '.join(valores)
        marcadores = ', '.join(f':{c}' for c in valores)
        _db.session.execute(text(f'INSERT INTO {tabla} ({columnas}) VALUES ({marcadores})'), valores)
    _db.session.commit()


def _foto(tablas):
    """Contenido de las tablas (solo columnas anteriores a la Fase 2), ordenado."""
    resultado = {}
    for tabla in tablas:
        filas = _db.session.execute(text(f'SELECT * FROM {tabla}')).mappings().all()
        resultado[tabla] = sorted((tuple(sorted((k, v) for k, v in f.items() if k not in ('uuid', 'version')))
                                   for f in filas), key=repr)
    return resultado


@pytest.fixture
def app_migrada(tmp_path):
    class Config(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'existente.db').as_posix()}"

    aplicacion = create_app(Config, instance_dir=tmp_path / 'inst')
    with aplicacion.app_context():
        upgrade(revision=REV_ANTERIOR)
        yield aplicacion
        _db.session.remove()
        _db.engine.dispose()


def _revision():
    return _db.session.execute(text('SELECT version_num FROM alembic_version')).scalar()


def test_migracion_conserva_todos_los_datos_existentes(app_migrada):
    _insertar(FILAS)
    tablas = sorted({t for t, _ in FILAS})
    antes = _foto(tablas)
    esquema_anterior = set(inspect(_db.engine).get_table_names()) - {'alembic_version'}
    assert set(tablas) == esquema_anterior                         # se puebla cada tabla del esquema anterior

    upgrade(revision=REV_FASE2)

    assert _revision() == REV_FASE2
    assert _foto(tablas) == antes                                  # ningún valor anterior cambió ni se perdió
    for tabla in ('clientes', 'servicios', 'servicio_eventos', 'inventario_movimientos', 'auditoria', 'usuarios'):
        uuids = [u for (u,) in _db.session.execute(text(f'SELECT uuid FROM {tabla} ORDER BY id'))]
        assert uuids and all(es_uuid(u) and u[14] == '7' for u in uuids), tabla   # UUID versión 7
        assert len(set(uuids)) == len(uuids)
    assert _db.session.execute(text('SELECT DISTINCT version FROM servicios')).scalars().all() == [1]
    assert _db.session.execute(text('SELECT COUNT(*) FROM instalacion')).scalar() == 1
    assert UnidadMedida.query.filter_by(codigo='qq').one().factor_base == Decimal('45359.237')
    assert _db.session.execute(text('PRAGMA integrity_check')).scalar() == 'ok'
    assert _db.session.execute(text('PRAGMA foreign_key_check')).all() == []


def test_datos_migrados_funcionan_con_los_servicios_actuales(app_migrada):
    _insertar(FILAS)
    upgrade()
    from app.services import clientes, finanzas, inventario

    servicio = _db.session.get(Servicio, 1)
    assert servicio.precio_acordado == Decimal('150.00') and finanzas.saldo_servicio(servicio) == Decimal('100.00')
    admin = _db.session.get(Usuario, 1)
    with unidad_de_trabajo():
        finanzas.registrar_cobro(servicio, {'fecha': date.today(), 'monto': Decimal('100.00'), 'metodo': 'efectivo'},
                                 admin)
        inventario.registrar_movimiento(_db.session.get(InventarioItem, 1), 'salida', '1', 'Uso', admin)
        clientes.actualizar(_db.session.get(Cliente, 1), {'telefono': '2222-0000'})
    assert finanzas.estado_cobro(servicio) == 'pagado'
    assert _db.session.get(InventarioItem, 1).stock_actual == Decimal('2.000')
    assert _db.session.get(Cliente, 1).version == 2                # el control de versión funciona sobre datos migrados
    assert Cobro.query.count() == 2 and all(es_uuid(c.uuid) for c in Cobro.query)


def test_migracion_se_detiene_sin_cambios_si_hay_datos_invalidos(app_migrada):
    hasta = next(i for i, (t, _) in enumerate(FILAS) if t == 'servicios')
    _insertar(FILAS[:hasta + 1] + [('servicios', dict(FILAS[hasta][1], id=2, codigo='RV-X', estado='perdido'))])
    # Flask-Migrate registra el error y termina el comando con código 1.
    with pytest.raises(SystemExit):
        upgrade()
    _db.session.rollback()
    assert _revision() == REV_ANTERIOR
    columnas = {c['name'] for c in _db.session.execute(text("SELECT name FROM pragma_table_info('servicios')"))
                .mappings()}
    assert 'uuid' not in columnas                                     # nada se modificó
    assert _db.session.execute(text('SELECT COUNT(*) FROM servicios')).scalar() == 2


def test_downgrade_y_upgrade_de_ida_y_vuelta(app_migrada):
    _insertar(FILAS)
    upgrade(revision=REV_FASE2)
    downgrade(revision=REV_ANTERIOR)
    assert _revision() == REV_ANTERIOR
    assert _db.session.execute(text('SELECT COUNT(*) FROM servicios')).scalar() == 1
    upgrade(revision=REV_FASE2)
    assert _revision() == REV_FASE2
    assert _db.session.execute(text('SELECT COUNT(*) FROM unidades_medida')).scalar() == 20


def _respaldo_de(ruta_bd, destino_zip, revision):
    contenido = ruta_bd.read_bytes()
    with zipfile.ZipFile(destino_zip, 'w') as zf:
        zf.writestr('base_datos.sqlite', contenido)
        zf.writestr('manifiesto.json', json.dumps({
            'creado_en': '2026-12-01T08:00:00', 'revision_esquema': revision,
            'sha256_base_datos': hashlib.sha256(contenido).hexdigest()}))
    return destino_zip


def test_restaurar_respaldo_anterior_a_la_fase2_lo_actualiza(tmp_path, app_migrada):
    from app.services import respaldos
    _insertar(FILAS)
    _db.session.remove()
    _db.engine.dispose()
    viejo = tmp_path / 'viejo.db'
    sqlite3.connect(tmp_path / 'existente.db').backup(destino := sqlite3.connect(viejo))
    destino.close()
    zip_viejo = _respaldo_de(viejo, tmp_path / 'viejo.zip', REV_ANTERIOR)

    upgrade()                                     # la instalación actual ya está en la última revisión
    respaldos.restaurar(zip_viejo)

    cabeza, _ = respaldos._historial_migraciones()
    assert _revision() == cabeza                  # migrado hasta la revisión actual (incluye la Fase 2)
    cliente = _db.session.get(Cliente, 1)
    assert cliente.nombre == 'Cooperativa El Progreso' and es_uuid(cliente.uuid)
    assert _db.session.execute(text("SELECT COUNT(*) FROM auditoria WHERE accion = 'restaurar_respaldo'")).scalar() == 1


def test_respaldo_de_version_mas_nueva_se_rechaza_sin_tocar_datos(tmp_path, app_migrada):
    from app.services import respaldos
    _insertar([FILAS[0], FILAS[1]])
    upgrade()
    _db.session.remove()
    _db.engine.dispose()
    zip_futuro = _respaldo_de(tmp_path / 'existente.db', tmp_path / 'futuro.zip', 'ffffffffffff')
    with pytest.raises(ReglaNegocioError, match='más reciente'):
        respaldos.restaurar(zip_futuro)
    assert _db.session.execute(text('SELECT COUNT(*) FROM usuarios')).scalar() == 1


def test_migracion_hasta_la_version_actual_conserva_los_datos(app_migrada):
    """Todas las migraciones posteriores (H1–H6, con pasos de datos y tablas reconstruidas) sobre datos reales."""
    _insertar(FILAS)
    tablas = sorted({t for t, _ in FILAS})
    antes = _foto(tablas)

    upgrade()

    from app.services import respaldos
    cabeza, _ = respaldos._historial_migraciones()
    assert _revision() == cabeza
    despues = _foto(tablas)
    nuevas = {'venta_id', 'mayorista', 'descuento'}               # columnas agregadas después, vacías o en 0
    permisos_antes = {f['nombre']: set(json.loads(f['permisos_json'])) for f in map(dict, antes['roles'])}
    for nombre, permisos in permisos_antes.items():               # roles: solo se agregan permisos (H4, H6)
        actuales = _db.session.execute(text('SELECT permisos_json FROM roles WHERE nombre = :n'), {'n': nombre}).scalar()
        assert permisos <= set(json.loads(actuales)), nombre
    for tabla in set(tablas) - {'roles'}:
        assert [tuple(c for c in fila if c[0] not in nuevas) for fila in despues[tabla]] == antes[tabla], tabla
    assert _db.session.execute(text('SELECT COUNT(*) FROM servicios WHERE venta_id IS NOT NULL')).scalar() == 0
    assert _db.session.execute(text('SELECT COUNT(*) FROM clientes WHERE mayorista <> 0 OR descuento <> 0')).scalar() == 0
    assert _db.session.execute(text("SELECT COUNT(*) FROM puntos_venta WHERE nombre = 'Caja 1'")).scalar() == 1
    assert _db.session.execute(text('PRAGMA integrity_check')).scalar() == 'ok'
    assert _db.session.execute(text('PRAGMA foreign_key_check')).all() == []
