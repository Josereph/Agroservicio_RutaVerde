# app/models/__init__.py
from app.models.catalogo import UnidadMedida
from app.models.clientes import Cliente, PrecioEspecial
from app.models.configuracion import Configuracion
from app.models.empresa import Bodega, Empresa, PuntoVenta, Sucursal
from app.models.existencias import (Compra, CompraLinea, ConteoFisico, ConteoLinea, Existencia, Lote,
                                    MovimientoInventario, Proveedor)
from app.models.flota import LICENCIAS, Conductor, TipoVehiculo, Vehiculo
from app.models.operacion import (Archivo, Incidencia, InventarioItem, InventarioMovimiento,
                                  Mantenimiento, MantenimientoRepuesto)
from app.models.productos import CategoriaProducto, Marca, Presentacion, Producto
from app.models.servicios import NivelFragilidad, Servicio, ServicioEvento, TipoServicio
from app.models.sincronizacion import ClaveIdempotencia, EventoSalida, Instalacion
from app.models.sistema import Alerta, Auditoria, Cobro, Gasto
from app.models.ubicaciones import Departamento, Municipio, Ubicacion
from app.models.usuarios import Rol, Usuario
from app.models.ventas import Devolucion, DevolucionLinea, MovimientoCaja, TurnoCaja, Venta, VentaLinea, VentaPago

__all__ = [
    'Alerta', 'Archivo', 'Auditoria', 'Bodega', 'CategoriaProducto', 'ClaveIdempotencia', 'Cliente', 'PrecioEspecial', 'Cobro', 'Compra', 'CompraLinea', 'Conductor', 'ConteoFisico', 'ConteoLinea', 'Configuracion',
    'Departamento', 'Empresa', 'EventoSalida', 'Existencia', 'Gasto', 'Incidencia', 'Instalacion', 'InventarioItem', 'InventarioMovimiento',
    'LICENCIAS', 'Lote', 'Mantenimiento', 'Marca', 'MovimientoInventario', 'MantenimientoRepuesto', 'Municipio', 'NivelFragilidad', 'Presentacion', 'Producto', 'Proveedor', 'PuntoVenta', 'Rol', 'Servicio',
    'ServicioEvento', 'Sucursal', 'TipoServicio', 'TipoVehiculo', 'Ubicacion', 'UnidadMedida', 'Usuario', 'Vehiculo',
    'Devolucion', 'DevolucionLinea', 'MovimientoCaja', 'TurnoCaja', 'Venta', 'VentaLinea', 'VentaPago',
]
