# app/modulos/registro.py
"""Registro único de los módulos web y del menú principal.

Agregar un módulo al sistema = crear su paquete en ``app/modulos/<nombre>``
(con un ``bp``) y declararlo aquí. El menú lateral, el registro de blueprints
y las pruebas de arquitectura leen esta misma lista, de modo que no puede
existir un módulo registrado sin dominio declarado ni una entrada de menú que
apunte a una ruta inexistente o a un permiso sin definir.
"""
from dataclasses import dataclass
from importlib import import_module


@dataclass(frozen=True)
class ModuloWeb:
    nombre: str        # paquete dentro de app/modulos y nombre del blueprint
    dominio: str       # dominio de negocio al que pertenece (ver app/arquitectura.py)
    descripcion: str

    def blueprint(self):
        return import_module(f'app.modulos.{self.nombre}').bp


@dataclass(frozen=True)
class EntradaMenu:
    endpoint: str
    icono: str         # nombre de Bootstrap Icons sin el prefijo «bi-»
    texto: str
    prefijo: str | tuple[str, ...]   # prefijo(s) de endpoint que marcan la entrada como activa
    permiso: str | None = None


@dataclass(frozen=True)
class SeccionMenu:
    titulo: str | None
    entradas: tuple[EntradaMenu, ...]

    def permisos(self) -> set[str]:
        return {e.permiso for e in self.entradas if e.permiso}


MODULOS: tuple[ModuloWeb, ...] = (
    ModuloWeb('auth', 'seguridad', 'Inicio de sesión, instalación inicial y cambio de contraseña'),
    ModuloWeb('panel', 'reportes', 'Panel principal con indicadores del día'),
    ModuloWeb('productos', 'productos', 'Catálogo de productos, presentaciones y precios'),
    ModuloWeb('pos', 'pos', 'Punto de venta'),
    ModuloWeb('caja', 'tesoreria', 'Turnos de caja, arqueo y cierre'),
    ModuloWeb('ventas', 'ventas', 'Consulta, anulación y reimpresión de ventas'),
    ModuloWeb('existencias', 'inventario', 'Existencias, lotes, kardex, inventario inicial y ajustes'),
    ModuloWeb('compras', 'compras', 'Compras a proveedores'),
    ModuloWeb('clientes', 'clientes', 'Clientes (CRM básico)'),
    ModuloWeb('ubicaciones', 'logistica', 'Ubicaciones operativas y catálogo geográfico'),
    ModuloWeb('flota', 'logistica', 'Vehículos y conductores'),
    ModuloWeb('servicios', 'logistica', 'Servicios de transporte y su ciclo de vida'),
    ModuloWeb('archivos', 'auditoria', 'Evidencias y documentos adjuntos'),
    ModuloWeb('incidencias', 'logistica', 'Incidencias operativas'),
    ModuloWeb('mantenimiento', 'logistica', 'Mantenimiento de flota'),
    ModuloWeb('inventario', 'inventario', 'Repuestos e insumos de flota'),
    ModuloWeb('finanzas', 'tesoreria', 'Cobros y gastos operativos'),
    ModuloWeb('alertas', 'automatizacion', 'Alertas internas'),
    ModuloWeb('reportes', 'reportes', 'Reportes y exportaciones'),
    ModuloWeb('empresa', 'empresas', 'Empresa, sucursales, bodegas y cajas'),
    ModuloWeb('admin', 'administracion', 'Usuarios, roles, configuración, auditoría y respaldos'),
)

MENU: tuple[SeccionMenu, ...] = (
    SeccionMenu(None, (
        EntradaMenu('panel.inicio', 'speedometer2', 'Panel', 'panel.'),
    )),
    SeccionMenu('Comercial', (
        EntradaMenu('pos.inicio', 'shop', 'Punto de venta', 'pos.', 'ventas.vender'),
        EntradaMenu('caja.inicio', 'cash-stack', 'Caja', 'caja.', 'caja.operar'),
        EntradaMenu('ventas.listado', 'receipt', 'Ventas', ('ventas.listado', 'ventas.detalle', 'ventas.reporte',
                                                            'ventas.anular', 'ventas.devolver',
                                                            'ventas.lista_devoluciones'), 'ventas.ver'),
        EntradaMenu('ventas.lista_entregas', 'truck', 'Entregas', ('ventas.lista_entregas', 'ventas.entrega'),
                    'ventas.ver'),
        EntradaMenu('productos.listado', 'basket', 'Productos', 'productos.', 'productos.ver'),
        EntradaMenu('existencias.listado', 'boxes', 'Existencias', 'existencias.', 'existencias.ver'),
        EntradaMenu('compras.listado', 'cart-plus', 'Compras', 'compras.', 'compras.ver'),
    )),
    SeccionMenu('Operación logística', (
        EntradaMenu('servicios.listado', 'truck', 'Servicios', 'servicios.', 'servicios.ver'),
        EntradaMenu('incidencias.listado', 'exclamation-octagon', 'Incidencias', 'incidencias.', 'incidencias.ver'),
        EntradaMenu('archivos.listado', 'paperclip', 'Evidencias', 'archivos.', 'archivos.ver'),
    )),
    SeccionMenu('Recursos', (
        EntradaMenu('clientes.listado', 'people', 'Clientes', 'clientes.', 'clientes.ver'),
        EntradaMenu('ubicaciones.listado', 'geo-alt', 'Ubicaciones', 'ubicaciones.', 'ubicaciones.ver'),
        EntradaMenu('flota.vehiculos', 'truck-front', 'Vehículos', 'flota.vehiculo', 'vehiculos.ver'),
        EntradaMenu('flota.conductores', 'person-badge', 'Conductores', 'flota.conductor', 'conductores.ver'),
        EntradaMenu('mantenimiento.listado', 'wrench-adjustable', 'Mantenimiento', 'mantenimiento.',
                    'mantenimiento.ver'),
        EntradaMenu('inventario.listado', 'box-seam', 'Repuestos de flota', 'inventario.', 'inventario.ver'),
    )),
    SeccionMenu('Control', (
        EntradaMenu('finanzas.inicio', 'cash-coin', 'Cobros y gastos', 'finanzas.', 'finanzas.ver'),
        EntradaMenu('alertas.listado', 'bell', 'Alertas', 'alertas.', 'alertas.ver'),
        EntradaMenu('reportes.inicio', 'bar-chart-line', 'Reportes', 'reportes.', 'reportes.ver'),
    )),
    SeccionMenu('Administración', (
        EntradaMenu('admin.usuarios', 'person-gear', 'Usuarios y roles', 'admin.usuario', 'usuarios.admin'),
        EntradaMenu('empresa.inicio', 'building', 'Empresa y cajas', 'empresa.', 'empresa.admin'),
        EntradaMenu('admin.configuracion', 'sliders', 'Configuración', 'admin.config', 'config.admin'),
        EntradaMenu('admin.auditoria', 'journal-text', 'Auditoría', 'admin.auditoria', 'auditoria.ver'),
        EntradaMenu('admin.respaldos', 'database-check', 'Respaldos', 'admin.respaldo', 'respaldos.admin'),
    )),
)


def entradas_menu():
    for seccion in MENU:
        yield from seccion.entradas
