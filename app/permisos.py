# app/permisos.py
"""Catálogo de permisos y roles predeterminados.

Los permisos se comprueban siempre en el servidor (decorador
``permiso_requerido``); las plantillas solo los usan para ocultar botones.
"""
from functools import wraps

from flask import abort
from flask_login import current_user

PERMISOS = {
    'clientes.ver': 'Consultar clientes',
    'clientes.editar': 'Crear y editar clientes',
    'clientes.precios': 'Asignar a clientes precios especiales, descuento y condición de mayorista',
    'servicios.ver': 'Consultar servicios',
    'servicios.editar': 'Crear y editar servicios',
    'servicios.estado': 'Cambiar estado y registrar eventos de servicios',
    'servicios.asignar': 'Asignar vehículos/conductores y reprogramar',
    'servicios.reabrir': 'Reabrir servicios entregados o cancelados',
    'vehiculos.ver': 'Consultar vehículos',
    'vehiculos.editar': 'Crear y editar vehículos',
    'conductores.ver': 'Consultar conductores',
    'conductores.editar': 'Crear y editar conductores',
    'conductores.datos_personales': 'Ver documento, teléfono y correo de conductores',
    'ubicaciones.ver': 'Consultar ubicaciones',
    'ubicaciones.editar': 'Crear y editar ubicaciones y catálogos geográficos',
    'archivos.ver': 'Ver y descargar evidencias y documentos',
    'archivos.subir': 'Subir evidencias y documentos',
    'archivos.eliminar': 'Eliminar evidencias y documentos',
    'incidencias.ver': 'Consultar incidencias',
    'incidencias.editar': 'Registrar y actualizar incidencias',
    'incidencias.cerrar': 'Cerrar incidencias',
    'mantenimiento.ver': 'Consultar mantenimientos',
    'mantenimiento.editar': 'Programar y registrar mantenimientos',
    'mantenimiento.liberar': 'Liberar vehículos tras un mantenimiento',
    'productos.ver': 'Consultar productos y precios',
    'productos.editar': 'Crear y editar productos, presentaciones y precios',
    'existencias.ver': 'Consultar existencias, lotes y kardex de productos',
    'existencias.ajustar': 'Cargar inventario inicial y ajustar existencias por conteo',
    'compras.ver': 'Consultar compras y proveedores',
    'compras.editar': 'Registrar compras y proveedores',
    'compras.anular': 'Anular compras',
    'inventario.ver': 'Consultar inventario',
    'inventario.editar': 'Registrar artículos, entradas y salidas',
    'inventario.ajustar': 'Realizar ajustes de inventario',
    'finanzas.ver': 'Consultar gastos, cobros y saldos',
    'finanzas.editar': 'Registrar gastos y cobros',
    'reportes.ver': 'Consultar reportes',
    'reportes.exportar': 'Exportar reportes a CSV o PDF',
    'alertas.ver': 'Consultar alertas',
    'alertas.gestionar': 'Resolver o descartar alertas',
    'auditoria.ver': 'Consultar el registro de auditoría',
    'usuarios.admin': 'Administrar usuarios y roles',
    'config.admin': 'Modificar la configuración general y catálogos',
    'ventas.ver': 'Consultar ventas y reimprimir comprobantes',
    'ventas.vender': 'Vender en el punto de venta',
    'ventas.descontar': 'Aplicar descuentos en el punto de venta',
    'ventas.anular': 'Anular ventas del turno abierto',
    'ventas.devolver': 'Registrar devoluciones de clientes y reintegrar su dinero',
    'entregas.programar': 'Programar la entrega a domicilio de una venta',
    'caja.operar': 'Abrir, operar y cerrar su propio turno de caja',
    'caja.supervisar': 'Ver todos los turnos de caja y cerrar turnos ajenos',
    'empresa.admin': 'Administrar datos de la empresa, sucursales, bodegas y cajas',
    'respaldos.admin': 'Crear y restaurar copias de seguridad',
}

_SOLO_ADMIN = {'usuarios.admin', 'config.admin', 'respaldos.admin', 'empresa.admin'}

ROLES_PREDETERMINADOS = {
    'Administrador': ('Acceso total al sistema', set(PERMISOS)),
    'Supervisor': (
        'Supervisa la operación completa, sin administración del sistema',
        set(PERMISOS) - _SOLO_ADMIN,
    ),
    'Cajero': (
        'Vende en el punto de venta y cierra su propio turno de caja',
        {'ventas.ver', 'ventas.vender', 'caja.operar', 'productos.ver', 'existencias.ver', 'clientes.ver',
         'entregas.programar', 'ventas.devolver'},
    ),
    'Operador logístico': (
        'Registra y ejecuta servicios, evidencias e incidencias',
        {
            'clientes.ver', 'clientes.editar',
            'servicios.ver', 'servicios.editar', 'servicios.estado', 'servicios.asignar',
            'vehiculos.ver', 'conductores.ver', 'conductores.datos_personales',
            'ubicaciones.ver', 'ubicaciones.editar',
            'archivos.ver', 'archivos.subir',
            'incidencias.ver', 'incidencias.editar',
            'mantenimiento.ver', 'inventario.ver', 'inventario.editar',
            'reportes.ver', 'alertas.ver',
        },
    ),
    'Consulta': (
        'Solo lectura de la operación',
        {p for p in PERMISOS if p.endswith('.ver')} - {'auditoria.ver', 'finanzas.ver'},
    ),
}


def permiso_requerido(*permisos):
    """Exige que el usuario autenticado tenga todos los permisos indicados."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if not all(current_user.puede(p) for p in permisos):
                abort(403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador
