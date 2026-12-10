# app/arquitectura.py
"""Arquitectura declarada del ERP (fuente única, verificada por pruebas).

Este módulo no contiene lógica de ejecución: describe los dominios de negocio,
las capas y las dependencias permitidas. ``tests/architecture`` lo usa para
comprobar que el código real respeta lo declarado. Cambiar una regla aquí es
una decisión de arquitectura: debe acompañarse de un ADR (``docs/adr``).

Documentación: docs/ARCHITECTURE.md, docs/MODULES.md, docs/DEPENDENCIES.md.
"""
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Dominios de negocio (28). «existente» = hay código en producción hoy.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Dominio:
    codigo: str
    nombre: str
    responsabilidad: str
    fase: str                                   # fase del plan en que se construye o completa
    existente: bool = False
    depende_de: frozenset = field(default_factory=frozenset)


def _d(codigo, nombre, responsabilidad, fase, existente=False, depende_de=()):
    return Dominio(codigo, nombre, responsabilidad, fase, existente, frozenset(depende_de))


# Dominios transversales: cualquier dominio puede depender de ellos.
TRANSVERSALES = frozenset({'administracion', 'seguridad', 'auditoria', 'sincronizacion'})

DOMINIOS: dict[str, Dominio] = {d.codigo: d for d in (
    _d('administracion', 'Administración y configuración',
       'Parámetros generales, catálogos base, instalación inicial.', '1-3', True, ['productos', 'empresas']),
    _d('seguridad', 'Usuarios, roles y permisos',
       'Autenticación, autorización por permiso, sesiones, bloqueo por intentos.', '1-3', True),
    _d('empresas', 'Empresas y sucursales',
       'Empresa, sucursal, bodega, punto de venta. Una empresa por instalación (ADR-0016).', 'H1', True),
    _d('clientes', 'Clientes y CRM',
       'Ficha del cliente, identificación fiscal, contactos, segmentación, historial.', '4+', True,
       ['empresas']),
    _d('proveedores', 'Proveedores', 'Ficha del proveedor, condiciones comerciales.', 'H3', True,
       ['empresas']),
    _d('productos', 'Productos y catálogo',
       'Productos agroinsumos, presentaciones, unidades, precios, registros sanitarios.',
       '2 (unidades) / H2', True,
       ['empresas', 'proveedores']),
    _d('inventario', 'Inventario y almacenes',
       'Existencias por bodega, kardex, lotes, vencimientos, costeo promedio; repuestos de flota.', 'H3', True,
       ['empresas', 'productos']),
    _d('compras', 'Compras y abastecimiento',
       'Recepción de mercadería con documento del proveedor; anulación. Órdenes de compra: posterior.', 'H3', True,
       ['proveedores', 'productos', 'inventario', 'cxp', 'empresas']),
    _d('pos', 'Punto de venta', 'Pantalla de venta rápida de la caja (solo presentación: usa ventas y caja).', 'H4',
       True, ['ventas', 'tesoreria']),
    _d('ventas', 'Ventas', 'Venta de contado con correlativo por caja, anulación y devoluciones. Cotizaciones: '
       'posterior.', 'H4', True,
       ['clientes', 'productos', 'inventario', 'tesoreria', 'cxc', 'facturacion', 'empresas', 'logistica']),
    _d('facturacion', 'Facturación electrónica',
       'DTE de El Salvador: generación, firma, transmisión, contingencia, estados fiscales.', '4+', False,
       ['clientes', 'empresas']),
    _d('cxc', 'Cuentas por cobrar', 'Créditos, saldos, abonos, estado de cuenta del cliente.', '4+', False,
       ['clientes', 'tesoreria']),
    _d('cxp', 'Cuentas por pagar', 'Obligaciones con proveedores, pagos, vencimientos.', '4+', False,
       ['proveedores', 'tesoreria']),
    _d('tesoreria', 'Tesorería y caja',
       'Turnos de caja, arqueo, movimientos de efectivo; cobros y gastos de la logística.', 'H4', True,
       ['empresas']),
    _d('contabilidad', 'Contabilidad',
       'Catálogo de cuentas, partidas generadas desde eventos de otros dominios.', '4+', False,
       ['tesoreria', 'cxc', 'cxp']),
    _d('agricultores', 'Gestión de agricultores', 'Perfil productivo del cliente agricultor.', '4+', False,
       ['clientes']),
    _d('fincas', 'Fincas y parcelas', 'Fincas, parcelas, superficie, georreferencia.', '4+', False,
       ['agricultores']),
    _d('cultivos', 'Cultivos y ciclos agrícolas', 'Cultivos, variedades, ciclos y etapas por parcela.', '4+',
       False, ['fincas']),
    _d('asistencia_tecnica', 'Asistencia técnica', 'Visitas, diagnósticos y recomendaciones técnicas.', '4+',
       False, ['agricultores', 'fincas', 'cultivos', 'productos']),
    _d('aplicaciones_agricolas', 'Aplicaciones agrícolas',
       'Aplicaciones de insumos por parcela y ciclo, dosis, carencias.', '4+', False,
       ['cultivos', 'fincas', 'productos', 'inventario']),
    _d('rrhh', 'Recursos humanos', 'Empleados, puestos, asistencia, planilla.', '4+', False, ['empresas']),
    _d('logistica', 'Logística y distribución',
       'Servicios de transporte, ubicaciones, flota, conductores, incidencias, mantenimiento.', '0 (recuperado)',
       True, ['clientes', 'inventario', 'tesoreria', 'empresas']),
    _d('reportes', 'Reportes e inteligencia de negocios',
       'Consultas de solo lectura, indicadores y exportaciones.', 'continua', True,
       ['logistica', 'tesoreria', 'clientes', 'inventario', 'ventas', 'compras', 'cxc', 'cxp', 'contabilidad']),
    _d('automatizacion', 'Automatización e inteligencia agrícola',
       'Reglas automáticas y alertas; más adelante, recomendaciones agrícolas.', 'continua', True,
       ['logistica', 'inventario', 'clientes', 'cultivos']),
    _d('sincronizacion', 'Sincronización y funcionamiento offline',
       'Bandeja de salida de cambios, identificadores globales, conflictos, idempotencia.',
       '2 (estructura) / posterior', True,
       ['empresas']),
    _d('api', 'API e integraciones', 'API REST versionada y conectores externos.', 'posterior', False),
    _d('respaldos', 'Respaldos y recuperación', 'Copias verificables, restauración segura, respaldo automático.',
       '0 (recuperado)', True),
    _d('auditoria', 'Auditoría y trazabilidad',
       'Bitácora de solo inserción y evidencias con huella SHA-256.', '0 (recuperado)', True),
)}

# ---------------------------------------------------------------------------
# Servicios existentes (app/services/<modulo>.py) → dominio al que pertenecen.
# ---------------------------------------------------------------------------
SERVICIOS = {
    'configuracion': 'administracion',
    'inicializacion': 'administracion',
    'usuarios': 'seguridad',
    'auditoria': 'auditoria',
    'archivos': 'auditoria',
    'respaldos': 'respaldos',
    'clientes': 'clientes',
    'ubicaciones': 'logistica',
    'flota': 'logistica',
    'servicios': 'logistica',
    'incidencias': 'logistica',
    'mantenimiento': 'logistica',
    'inventario': 'inventario',
    'finanzas': 'tesoreria',
    'alertas': 'automatizacion',
    'reportes': 'reportes',
    'sincronizacion': 'sincronizacion',
    'unidades': 'productos',
    'empresa': 'empresas',
    'productos': 'productos',
    'existencias': 'inventario',
    'conteos': 'inventario',
    'proveedores': 'proveedores',
    'compras': 'compras',
    'caja': 'tesoreria',
    'importacion': 'inventario',
    'ventas': 'ventas',
    'entregas': 'ventas',
    'devoluciones': 'ventas',
    'precios': 'ventas',
}

# Servicios autorizados a confirmar su propia transacción. Toda excepción debe
# justificarse en su docstring; el resto deja el commit a quien los invoca
# (``app.nucleo.transaccion.unidad_de_trabajo``).
SERVICIOS_CON_COMMIT = {
    'usuarios': 'Los intentos fallidos y el bloqueo deben persistir aunque el inicio de sesión falle.',
    'alertas': 'Recalculo en segundo plano al abrir el panel; no forma parte de la operación del usuario.',
    'respaldos': 'Registra en la auditoría la creación/restauración, que ocurre fuera de cualquier caso de uso.',
}

# ---------------------------------------------------------------------------
# Capas y reglas de importación.
# ---------------------------------------------------------------------------
CAPAS = {
    'nucleo': ('app.nucleo',),
    'dominio': ('app.models', 'app.utils'),
    'aplicacion': ('app.services',),
    'presentacion': ('app.modulos', 'app.plantillas', 'app.cli'),
}

# Qué capas puede importar cada capa (además de sí misma, ``app.extensions``,
# ``app.config``, ``app.permisos`` y ``app.arquitectura``).
CAPAS_PERMITIDAS = {
    'nucleo': set(),
    'dominio': {'nucleo'},
    'aplicacion': {'nucleo', 'dominio'},
    'presentacion': {'nucleo', 'dominio', 'aplicacion'},
}

# Objetos de Flask propios de la presentación: los servicios no deben usarlos.
# (``current_app`` y ``g`` sí se permiten: configuración, registro y caché de petición.)
FLASK_SOLO_PRESENTACION = {'request', 'session', 'flash', 'render_template', 'redirect', 'url_for', 'Blueprint',
                           'abort', 'make_response', 'send_file', 'Response', 'jsonify'}
MODULOS_SOLO_PRESENTACION = {'flask_login', 'flask_wtf', 'wtforms'}
# Excepciones justificadas: (módulo, importación) → motivo.
EXCEPCIONES_PRESENTACION = {
    ('app.models.usuarios', 'flask_login'): 'El modelo Usuario hereda UserMixin (interfaz de identidad, sin lógica web).',
}

# Operaciones de escritura que la presentación no puede invocar directamente.
ESCRITURAS_PROHIBIDAS_EN_PRESENTACION = {'add', 'add_all', 'delete', 'flush', 'commit', 'merge', 'execute'}


def dependencias_permitidas(dominio: str) -> set[str]:
    """Dominios de los que ``dominio`` puede depender (directos + transversales + él mismo)."""
    return set(DOMINIOS[dominio].depende_de) | TRANSVERSALES | {dominio}


# ---------------------------------------------------------------------------
# Tablas: dominio dueño, alcance multiempresa (Fase 3) y sincronización.
# Verificado por tests/architecture/test_modelo_datos.py.
# ---------------------------------------------------------------------------
# Alcances:
#   global       — compartida por todas las empresas (catálogos oficiales o técnicos).
#   empresa      — recibirá ``empresa_id NOT NULL`` en la Fase 3.
#   sucursal     — recibirá ``empresa_id`` y ``sucursal_id`` (opera en una sucursal concreta).
#   heredada     — detalle de otra tabla: pertenece a la empresa de su cabecera.
#   instalacion  — propia de cada instalación; nunca se sincroniza como dato de negocio.
ALCANCES = ('global', 'empresa', 'sucursal', 'heredada', 'instalacion')


@dataclass(frozen=True)
class Tabla:
    dominio: str
    alcance: str
    sincronizable: bool     # tiene uuid y viaja entre instalaciones
    versionada: bool        # control optimista de versión (registros que se editan)
    cabecera: str | None = None   # para alcance «heredada»


TABLAS = {
    # administración y seguridad
    'configuracion': Tabla('administracion', 'empresa', False, False),
    'roles': Tabla('seguridad', 'empresa', True, True),
    'usuarios': Tabla('seguridad', 'global', True, True),   # identidad global + membresía por empresa (Fase 3)
    # estructura empresarial (ADR-0016: una empresa por instalación)
    'empresas': Tabla('empresas', 'global', True, True),
    'sucursales': Tabla('empresas', 'empresa', True, True),
    'bodegas': Tabla('empresas', 'sucursal', True, True),
    'puntos_venta': Tabla('empresas', 'sucursal', True, True),
    # catálogo comercial
    'categorias_producto': Tabla('productos', 'empresa', True, True),
    'marcas': Tabla('productos', 'empresa', True, True),
    'productos': Tabla('productos', 'empresa', True, True),
    'presentaciones': Tabla('productos', 'heredada', True, True, 'productos'),
    # inventario comercial y compras
    'proveedores': Tabla('proveedores', 'empresa', True, True),
    'lotes': Tabla('inventario', 'empresa', True, True),
    'existencias': Tabla('inventario', 'sucursal', False, False),   # saldo derivado del kardex: se recalcula
    'movimientos_inventario': Tabla('inventario', 'sucursal', True, False),
    'conteos_fisicos': Tabla('inventario', 'sucursal', True, True),
    'conteo_lineas': Tabla('inventario', 'heredada', True, False, 'conteos_fisicos'),
    'compras': Tabla('compras', 'sucursal', True, True),
    'compra_lineas': Tabla('compras', 'heredada', True, False, 'compras'),
    # punto de venta y caja (H4)
    'turnos_caja': Tabla('tesoreria', 'sucursal', True, True),
    'movimientos_caja': Tabla('tesoreria', 'heredada', True, False, 'turnos_caja'),
    'ventas': Tabla('ventas', 'sucursal', True, True),
    'venta_lineas': Tabla('ventas', 'heredada', True, False, 'ventas'),
    'venta_pagos': Tabla('ventas', 'heredada', True, False, 'ventas'),
    'devoluciones': Tabla('ventas', 'sucursal', True, False),
    'devolucion_lineas': Tabla('ventas', 'heredada', True, False, 'devoluciones'),
    # catálogos geográficos oficiales y técnicos
    'departamentos': Tabla('administracion', 'global', False, False),
    'municipios': Tabla('administracion', 'global', False, False),
    'unidades_medida': Tabla('productos', 'global', True, False),
    # clientes
    'clientes': Tabla('clientes', 'empresa', True, True),
    'precios_especiales': Tabla('ventas', 'empresa', True, True),
    # logística
    'ubicaciones': Tabla('logistica', 'empresa', True, True),
    'tipos_vehiculo': Tabla('logistica', 'empresa', True, True),
    'vehiculos': Tabla('logistica', 'empresa', True, True),
    'conductores': Tabla('logistica', 'empresa', True, True),
    'tipos_servicio': Tabla('logistica', 'empresa', True, True),
    'niveles_fragilidad': Tabla('logistica', 'empresa', True, True),
    'servicios': Tabla('logistica', 'sucursal', True, True),
    'servicio_eventos': Tabla('logistica', 'heredada', True, False, 'servicios'),
    'incidencias': Tabla('logistica', 'empresa', True, True),
    'mantenimientos': Tabla('logistica', 'empresa', True, True),
    'mantenimiento_repuestos': Tabla('logistica', 'heredada', True, False, 'mantenimientos'),
    # inventario
    'inventario_items': Tabla('inventario', 'empresa', True, True),
    'inventario_movimientos': Tabla('inventario', 'sucursal', True, False),
    # tesorería
    'cobros': Tabla('tesoreria', 'sucursal', True, True),
    'gastos': Tabla('tesoreria', 'sucursal', True, True),
    # auditoría y evidencias
    'auditoria': Tabla('auditoria', 'empresa', True, False),
    'archivos': Tabla('auditoria', 'empresa', True, True),
    # automatización: derivadas localmente de los datos, se recalculan en cada instalación
    'alertas': Tabla('automatizacion', 'empresa', False, False),
    # sincronización
    'instalacion': Tabla('sincronizacion', 'instalacion', False, False),
    'eventos_salida': Tabla('sincronizacion', 'instalacion', False, False),
    'claves_idempotencia': Tabla('sincronizacion', 'empresa', False, False),
}
