# Diccionario de datos

> **Generado a partir de los modelos SQLAlchemy** (`app/models/`) y de la declaración `TABLAS` de
> `app/arquitectura.py`. Refleja exactamente la revisión de esquema `b952e003fa73`. Si cambias un modelo,
> regenéralo con `python scripts/generar_diccionario_datos.py`; la prueba `test_documentacion_cubre_todas_las_tablas` falla si falta una tabla.

Convenciones: **PK** clave primaria · **FK** clave foránea (`ON DELETE` indicado; sin indicación = `NO ACTION`,
es decir, el borrado se impide) · **U** único · **I** indexado · **NN** obligatorio.
Los tipos `Decimal(n)` se guardan como entero escalado (`BIGINT` = valor × 10^n) mediante
`DecimalEscalado`; ver [DATA_INTEGRITY.md](DATA_INTEGRITY.md). Las fechas son hora local de El Salvador
(ADR-0012). `uuid` y `version` se describen en [OFFLINE_DATA_MODEL.md](OFFLINE_DATA_MODEL.md).

## Índice

| Tabla | Dominio | Alcance | Sincronizable | Versionada | Columnas |
|---|---|---|---|---|---|
| [`configuracion`](#configuracion) | administracion | empresa | no | no | 3 |
| [`departamentos`](#departamentos) | administracion | global | no | no | 3 |
| [`municipios`](#municipios) | administracion | global | no | no | 4 |
| [`archivos`](#archivos) | auditoria | empresa | sí | sí | 19 |
| [`auditoria`](#auditoria) | auditoria | empresa | sí | no | 11 |
| [`alertas`](#alertas) | automatizacion | empresa | no | no | 14 |
| [`clientes`](#clientes) | clientes | empresa | sí | sí | 18 |
| [`compra_lineas`](#compra_lineas) | compras | heredada | sí | no | 11 |
| [`compras`](#compras) | compras | sucursal | sí | sí | 19 |
| [`bodegas`](#bodegas) | empresas | sucursal | sí | sí | 8 |
| [`empresas`](#empresas) | empresas | global | sí | sí | 16 |
| [`puntos_venta`](#puntos_venta) | empresas | sucursal | sí | sí | 12 |
| [`sucursales`](#sucursales) | empresas | empresa | sí | sí | 14 |
| [`conteo_lineas`](#conteo_lineas) | inventario | heredada | sí | no | 8 |
| [`conteos_fisicos`](#conteos_fisicos) | inventario | sucursal | sí | sí | 14 |
| [`existencias`](#existencias) | inventario | sucursal | no | no | 6 |
| [`inventario_items`](#inventario_items) | inventario | empresa | sí | sí | 13 |
| [`inventario_movimientos`](#inventario_movimientos) | inventario | sucursal | sí | no | 11 |
| [`lotes`](#lotes) | inventario | empresa | sí | sí | 8 |
| [`movimientos_inventario`](#movimientos_inventario) | inventario | sucursal | sí | no | 14 |
| [`conductores`](#conductores) | logistica | empresa | sí | sí | 14 |
| [`incidencias`](#incidencias) | logistica | empresa | sí | sí | 20 |
| [`mantenimiento_repuestos`](#mantenimiento_repuestos) | logistica | heredada | sí | no | 7 |
| [`mantenimientos`](#mantenimientos) | logistica | empresa | sí | sí | 23 |
| [`niveles_fragilidad`](#niveles_fragilidad) | logistica | empresa | sí | sí | 6 |
| [`servicio_eventos`](#servicio_eventos) | logistica | heredada | sí | no | 9 |
| [`servicios`](#servicios) | logistica | sucursal | sí | sí | 32 |
| [`tipos_servicio`](#tipos_servicio) | logistica | empresa | sí | sí | 5 |
| [`tipos_vehiculo`](#tipos_vehiculo) | logistica | empresa | sí | sí | 7 |
| [`ubicaciones`](#ubicaciones) | logistica | empresa | sí | sí | 13 |
| [`vehiculos`](#vehiculos) | logistica | empresa | sí | sí | 22 |
| [`categorias_producto`](#categorias_producto) | productos | empresa | sí | sí | 7 |
| [`marcas`](#marcas) | productos | empresa | sí | sí | 7 |
| [`presentaciones`](#presentaciones) | productos | heredada | sí | sí | 14 |
| [`productos`](#productos) | productos | empresa | sí | sí | 20 |
| [`unidades_medida`](#unidades_medida) | productos | global | sí | no | 8 |
| [`proveedores`](#proveedores) | proveedores | empresa | sí | sí | 14 |
| [`roles`](#roles) | seguridad | empresa | sí | sí | 9 |
| [`usuarios`](#usuarios) | seguridad | global | sí | sí | 15 |
| [`claves_idempotencia`](#claves_idempotencia) | sincronizacion | empresa | no | no | 8 |
| [`eventos_salida`](#eventos_salida) | sincronizacion | instalacion | no | no | 20 |
| [`instalacion`](#instalacion) | sincronizacion | instalacion | no | no | 4 |
| [`cobros`](#cobros) | tesoreria | sucursal | sí | sí | 13 |
| [`gastos`](#gastos) | tesoreria | sucursal | sí | sí | 16 |
| [`movimientos_caja`](#movimientos_caja) | tesoreria | heredada | sí | no | 8 |
| [`turnos_caja`](#turnos_caja) | tesoreria | sucursal | sí | sí | 17 |
| [`devolucion_lineas`](#devolucion_lineas) | ventas | heredada | sí | no | 8 |
| [`devoluciones`](#devoluciones) | ventas | sucursal | sí | no | 15 |
| [`precios_especiales`](#precios_especiales) | ventas | empresa | sí | sí | 8 |
| [`venta_lineas`](#venta_lineas) | ventas | heredada | sí | no | 14 |
| [`venta_pagos`](#venta_pagos) | ventas | heredada | sí | no | 6 |
| [`ventas`](#ventas) | ventas | sucursal | sí | sí | 28 |

---

## configuracion

**Modelo:** `Configuracion` · **Dominio:** administracion · **Alcance:** empresa  
Parámetros generales clave/valor editables desde la interfaz.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `clave` | STRING(60) | PK |  |
| `valor` | TEXT |  |  |
| `actualizado_en` | DATETIME | NN | `ahora()` |

---

## departamentos

**Modelo:** `Departamento` · **Dominio:** administracion · **Alcance:** global  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(100) | NN · U |  |
| `activo` | BOOLEAN | NN | `True` |

---

## municipios

**Modelo:** `Municipio` · **Dominio:** administracion · **Alcance:** global  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `departamento_id` | INTEGER | NN · I · FK → `departamentos.id` |  |
| `nombre` | STRING(100) | NN |  |
| `activo` | BOOLEAN | NN | `True` |

**Únicos compuestos**

- `uq_municipio_departamento`: (departamento_id, nombre)

---

## archivos

**Modelo:** `Archivo` · **Dominio:** auditoria · **Alcance:** empresa  
Evidencia o documento asociado a una entidad del sistema.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `entidad_tipo` | STRING(20) | NN |  |
| `entidad_id` | INTEGER | NN |  |
| `categoria` | STRING(30) | NN |  |
| `descripcion` | STRING(255) |  |  |
| `nombre_original` | STRING(255) | NN |  |
| `ruta_relativa` | STRING(255) | NN · I |  |
| `mime` | STRING(60) | NN |  |
| `tamano` | INTEGER | NN |  |
| `sha256` | STRING(64) | NN · I |  |
| `es_legible` | BOOLEAN | NN | `True` |
| `subido_por_id` | INTEGER | FK → `usuarios.id` |  |
| `subido_en` | DATETIME | NN | `ahora()` |
| `eliminado` | BOOLEAN | NN · I | `False` |
| `eliminado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `eliminado_en` | DATETIME |  |  |
| `motivo_eliminacion` | STRING(255) |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |

**Restricciones CHECK**

- `ck_archivos_categoria_valido`: `categoria IN ('comprobante_firmado', 'documento_conductor', 'documento_mantenimiento', 'documento_transporte', 'documento_vehiculo', 'foto_carga', 'foto_entrega', 'foto_vehiculo', 'informe_incidencia', 'otro')`
- `ck_archivos_entidad_tipo_valido`: `entidad_tipo IN ('cliente', 'conductor', 'incidencia', 'mantenimiento', 'servicio', 'vehiculo')`
- `ck_archivos_tamano_positivo`: `tamano > 0`

**Índices compuestos**

- `ix_archivos_entidad`: (entidad_tipo, entidad_id)

---

## auditoria

**Modelo:** `Auditoria` · **Dominio:** auditoria · **Alcance:** empresa  
Registro inmutable de operaciones relevantes (solo inserción).

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `fecha` | DATETIME | NN · I | `ahora()` |
| `usuario_id` | INTEGER | I · FK → `usuarios.id` ON DELETE SET NULL |  |
| `usuario_nombre` | STRING(50) |  |  |
| `accion` | STRING(40) | NN · I |  |
| `entidad_tipo` | STRING(30) | I |  |
| `entidad_id` | INTEGER |  |  |
| `descripcion` | STRING(500) |  |  |
| `detalle` | TEXT |  |  |
| `ip` | STRING(45) |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

---

## alertas

**Modelo:** `Alerta` · **Dominio:** automatizacion · **Alcance:** empresa  
Alerta interna. ``clave`` identifica la condición que la origina para no duplicarla mientras la condición persista.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `clave` | STRING(120) | NN · U |  |
| `tipo` | STRING(40) | NN · I |  |
| `prioridad` | STRING(10) | NN |  |
| `titulo` | STRING(200) | NN |  |
| `descripcion` | STRING(500) |  |  |
| `entidad_tipo` | STRING(20) |  |  |
| `entidad_id` | INTEGER |  |  |
| `estado` | STRING(12) | NN · I | `'activa'` |
| `creada_en` | DATETIME | NN | `ahora()` |
| `actualizada_en` | DATETIME | NN | `ahora()` |
| `resuelta_en` | DATETIME |  |  |
| `resuelta_por_id` | INTEGER | FK → `usuarios.id` |  |
| `nota_resolucion` | STRING(255) |  |  |

**Restricciones CHECK**

- `ck_alertas_estado_valido`: `estado IN ('activa', 'descartada', 'resuelta')`
- `ck_alertas_prioridad_valido`: `prioridad IN ('alta', 'baja', 'critica', 'media')`

---

## clientes

**Modelo:** `Cliente` · **Dominio:** clientes · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `tipo` | STRING(12) | NN | `'particular'` |
| `nombre` | STRING(150) | NN · I |  |
| `documento` | STRING(30) | U |  |
| `nrc` | STRING(30) |  |  |
| `contacto_nombre` | STRING(120) |  |  |
| `telefono` | STRING(30) |  |  |
| `correo` | STRING(150) |  |  |
| `direccion` | STRING(255) |  |  |
| `municipio_id` | INTEGER | FK → `municipios.id` |  |
| `notas` | TEXT |  |  |
| `activo` | BOOLEAN | NN | `True` |
| `mayorista` | BOOLEAN | NN | servidor `false`, `False` |
| `descuento` | Decimal(2) → BIGINT ×10^2 | NN | servidor `0`, `Decimal('0')` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_clientes_descuento_valido`: `descuento >= 0 AND descuento < 10000`
- `ck_clientes_tipo_valido`: `tipo IN ('empresa', 'particular')`

---

## compra_lineas

**Modelo:** `CompraLinea` · **Dominio:** compras · **Alcance:** heredada (cabecera `compras`)  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `compra_id` | INTEGER | NN · I · FK → `compras.id` |  |
| `producto_id` | INTEGER | NN · I · FK → `productos.id` |  |
| `presentacion_id` | INTEGER | FK → `presentaciones.id` |  |
| `descripcion` | STRING(220) | NN |  |
| `cantidad` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `factor` | Decimal(9) → BIGINT ×10^9 | NN |  |
| `costo_unitario` | Decimal(4) → BIGINT ×10^4 | NN |  |
| `total` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `lote_id` | INTEGER | FK → `lotes.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_compra_lineas_cantidad_positiva`: `cantidad > 0`
- `ck_compra_lineas_factor_positivo`: `factor > 0`
- `ck_compra_lineas_importes_no_negativos`: `costo_unitario >= 0 AND total >= 0`

---

## compras

**Modelo:** `Compra` · **Dominio:** compras · **Alcance:** sucursal  
Recepción de mercadería de un proveedor; al registrarse genera las entradas de inventario.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `proveedor_id` | INTEGER | NN · FK → `proveedores.id` |  |
| `bodega_id` | INTEGER | NN · FK → `bodegas.id` |  |
| `tipo_documento` | STRING(15) | NN | `'ccf'` |
| `numero_documento` | STRING(60) |  |  |
| `fecha` | DATE | NN · I |  |
| `subtotal` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `iva` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `total` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `estado` | STRING(12) | NN | `'registrada'` |
| `observaciones` | TEXT |  |  |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `anulada_en` | DATETIME |  |  |
| `anulada_por_id` | INTEGER | FK → `usuarios.id` |  |
| `motivo_anulacion` | STRING(255) |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_compras_estado_valido`: `estado IN ('anulada', 'registrada')`
- `ck_compras_importes_no_negativos`: `subtotal >= 0 AND iva >= 0 AND total >= 0`
- `ck_compras_tipo_documento_valido`: `tipo_documento IN ('ccf', 'factura', 'nota_remision', 'sin_documento')`

**Índices compuestos**

- `ix_compras_proveedor_documento`: (proveedor_id, numero_documento)

---

## bodegas

**Modelo:** `Bodega` · **Dominio:** empresas · **Alcance:** sucursal  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `sucursal_id` | INTEGER | NN · I · FK → `sucursales.id` |  |
| `nombre` | STRING(80) | NN |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Únicos compuestos**

- `uq_bodegas_sucursal_nombre`: (sucursal_id, nombre)

---

## empresas

**Modelo:** `Empresa` · **Dominio:** empresas · **Alcance:** global  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre_comercial` | STRING(150) | NN |  |
| `razon_social` | STRING(200) |  |  |
| `nit` | STRING(20) | U |  |
| `nrc` | STRING(20) |  |  |
| `actividad_codigo` | STRING(10) |  |  |
| `actividad_descripcion` | STRING(200) |  |  |
| `municipio_id` | INTEGER | FK → `municipios.id` |  |
| `direccion` | STRING(255) |  |  |
| `telefono` | STRING(30) |  |  |
| `correo` | STRING(150) |  |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

---

## puntos_venta

**Modelo:** `PuntoVenta` · **Dominio:** empresas · **Alcance:** sucursal  
Caja o terminal de venta. Numera sus propios documentos.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `sucursal_id` | INTEGER | NN · I · FK → `sucursales.id` |  |
| `bodega_id` | INTEGER | NN · FK → `bodegas.id` |  |
| `nombre` | STRING(60) | NN |  |
| `codigo_hacienda` | STRING(10) |  |  |
| `prefijo` | STRING(10) | NN |  |
| `ultimo_numero` | INTEGER | NN | servidor `0`, `0` |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_puntos_venta_ultimo_numero_no_negativo`: `ultimo_numero >= 0`

**Únicos compuestos**

- `uq_puntos_venta_sucursal_nombre`: (sucursal_id, nombre)

---

## sucursales

**Modelo:** `Sucursal` · **Dominio:** empresas · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `empresa_id` | INTEGER | NN · I · FK → `empresas.id` |  |
| `nombre` | STRING(100) | NN |  |
| `tipo` | STRING(12) | NN | `'casa_matriz'` |
| `codigo_establecimiento` | STRING(10) |  |  |
| `municipio_id` | INTEGER | FK → `municipios.id` |  |
| `direccion` | STRING(255) |  |  |
| `telefono` | STRING(30) |  |  |
| `activo` | BOOLEAN | NN | `True` |
| `ubicacion_id` | INTEGER | FK → `ubicaciones.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_sucursales_tipo_valido`: `tipo IN ('bodega', 'casa_matriz', 'sucursal')`

**Únicos compuestos**

- `uq_sucursales_empresa_nombre`: (empresa_id, nombre)

---

## conteo_lineas

**Modelo:** `ConteoLinea` · **Dominio:** inventario · **Alcance:** heredada (cabecera `conteos_fisicos`)  
Un producto (y lote) del conteo, en unidad base.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `conteo_id` | INTEGER | NN · I · FK → `conteos_fisicos.id` |  |
| `producto_id` | INTEGER | NN · FK → `productos.id` |  |
| `lote_id` | INTEGER | FK → `lotes.id` |  |
| `sistema` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `contada` | Decimal(3) → BIGINT ×10^3 |  |  |
| `ajuste` | Decimal(3) → BIGINT ×10^3 |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_conteo_lineas_contada_no_negativa`: `contada IS NULL OR contada >= 0`
- `ck_conteo_lineas_sistema_no_negativo`: `sistema >= 0`

**Únicos compuestos**

- `uq_conteo_lineas_conteo_producto_lote`: (conteo_id, producto_id, lote_id)

**Índices compuestos**

- `uq_conteo_lineas_sin_lote`: (conteo_id, producto_id)

---

## conteos_fisicos

**Modelo:** `ConteoFisico` · **Dominio:** inventario · **Alcance:** sucursal  
Conteo físico de una bodega (completa o de una categoría).

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `numero` | INTEGER | NN · U |  |
| `bodega_id` | INTEGER | NN · I · FK → `bodegas.id` |  |
| `categoria_id` | INTEGER | FK → `categorias_producto.id` |  |
| `descripcion` | STRING(150) | NN |  |
| `estado` | STRING(10) | NN · I | `'abierto'` |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `cerrado_en` | DATETIME |  |  |
| `cerrado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `observaciones` | TEXT |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_conteos_fisicos_estado_valido`: `estado IN ('abierto', 'aplicado', 'cancelado')`
- `ck_conteos_fisicos_numero_positivo`: `numero > 0`

---

## existencias

**Modelo:** `Existencia` · **Dominio:** inventario · **Alcance:** sucursal  
Saldo derivado del kardex por producto, bodega y lote (sin lote: ``lote_id`` nulo).

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `producto_id` | INTEGER | NN · I · FK → `productos.id` |  |
| `bodega_id` | INTEGER | NN · I · FK → `bodegas.id` |  |
| `lote_id` | INTEGER | FK → `lotes.id` |  |
| `cantidad` | Decimal(3) → BIGINT ×10^3 | NN | `Decimal('0')` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_existencias_cantidad_no_negativa`: `cantidad >= 0`

**Únicos compuestos**

- `uq_existencias_producto_bodega_lote`: (producto_id, bodega_id, lote_id)

**Índices compuestos**

- `uq_existencias_sin_lote`: (producto_id, bodega_id)

---

## inventario_items

**Modelo:** `InventarioItem` · **Dominio:** inventario · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `codigo` | STRING(30) | NN · U |  |
| `descripcion` | STRING(200) | NN |  |
| `categoria` | STRING(20) | NN | `'repuesto'` |
| `unidad` | STRING(20) | NN | `'unidad'` |
| `stock_actual` | Decimal(3) → BIGINT ×10^3 | NN | `0` |
| `stock_minimo` | Decimal(3) → BIGINT ×10^3 | NN | `0` |
| `costo_unitario` | Decimal(2) → BIGINT ×10^2 | NN | `0` |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_inventario_items_categoria_valido`: `categoria IN ('herramienta', 'insumo', 'llanta', 'lubricante', 'otro', 'repuesto')`
- `ck_inventario_items_costo_no_negativo`: `costo_unitario >= 0`
- `ck_inventario_items_minimo_no_negativo`: `stock_minimo >= 0`
- `ck_inventario_items_stock_no_negativo`: `stock_actual >= 0`

---

## inventario_movimientos

**Modelo:** `InventarioMovimiento` · **Dominio:** inventario · **Alcance:** sucursal  
Kardex: solo inserción. La existencia del artículo es la suma de sus movimientos.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `item_id` | INTEGER | NN · I · FK → `inventario_items.id` |  |
| `tipo` | STRING(10) | NN |  |
| `cantidad` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `stock_resultante` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `costo_unitario` | Decimal(2) → BIGINT ×10^2 |  |  |
| `motivo` | STRING(255) | NN |  |
| `mantenimiento_id` | INTEGER | FK → `mantenimientos.id` |  |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `fecha` | DATETIME | NN · I | `ahora()` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_inventario_movimientos_cantidad_no_cero`: `cantidad <> 0`
- `ck_inventario_movimientos_entrada_positiva`: `tipo <> 'entrada' OR cantidad > 0`
- `ck_inventario_movimientos_resultante_no_negativo`: `stock_resultante >= 0`
- `ck_inventario_movimientos_salida_negativa`: `tipo <> 'salida' OR cantidad < 0`
- `ck_inventario_movimientos_tipo_valido`: `tipo IN ('ajuste', 'entrada', 'salida')`

---

## lotes

**Modelo:** `Lote` · **Dominio:** inventario · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `producto_id` | INTEGER | NN · I · FK → `productos.id` |  |
| `numero` | STRING(40) | NN |  |
| `vencimiento` | DATE | I |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Únicos compuestos**

- `uq_lotes_producto_numero`: (producto_id, numero)

---

## movimientos_inventario

**Modelo:** `MovimientoInventario` · **Dominio:** inventario · **Alcance:** sucursal  
Kardex comercial: solo inserción. Cantidad con signo, en unidad base.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `fecha` | DATETIME | NN | `ahora()` |
| `tipo` | STRING(20) | NN |  |
| `producto_id` | INTEGER | NN · FK → `productos.id` |  |
| `bodega_id` | INTEGER | NN · I · FK → `bodegas.id` |  |
| `lote_id` | INTEGER | I · FK → `lotes.id` |  |
| `cantidad` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `existencia_resultante` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `costo_unitario` | Decimal(4) → BIGINT ×10^4 | NN | `Decimal('0')` |
| `documento_tipo` | STRING(20) |  |  |
| `documento_id` | INTEGER |  |  |
| `motivo` | STRING(255) | NN |  |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_movimientos_inventario_cantidad_no_cero`: `cantidad <> 0`
- `ck_movimientos_inventario_costo_no_negativo`: `costo_unitario >= 0`
- `ck_movimientos_inventario_entrada_positiva`: `tipo NOT IN ('ajuste_entrada', 'anulacion_venta', 'compra', 'devolucion_venta', 'inventario_inicial') OR cantidad > 0`
- `ck_movimientos_inventario_resultante_no_negativa`: `existencia_resultante >= 0`
- `ck_movimientos_inventario_salida_negativa`: `tipo NOT IN ('ajuste_salida', 'anulacion_compra', 'venta') OR cantidad < 0`
- `ck_movimientos_inventario_tipo_valido`: `tipo IN ('ajuste_entrada', 'ajuste_salida', 'anulacion_compra', 'anulacion_venta', 'compra', 'devolucion_venta', 'inventario_inicial', 'venta')`

**Índices compuestos**

- `ix_movimientos_inventario_documento`: (documento_tipo, documento_id)
- `ix_movimientos_inventario_producto_fecha`: (producto_id, fecha)

---

## conductores

**Modelo:** `Conductor` · **Dominio:** logistica · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(120) | NN · I |  |
| `documento` | STRING(20) | NN · U |  |
| `telefono` | STRING(30) |  |  |
| `correo` | STRING(120) |  |  |
| `licencia_numero` | STRING(30) |  |  |
| `licencia_categoria` | STRING(20) | NN |  |
| `licencia_vencimiento` | DATE | NN |  |
| `estado` | STRING(15) | NN · I | `'activo'` |
| `notas` | STRING(255) |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_conductores_estado_valido`: `estado IN ('activo', 'inactivo', 'suspendido', 'vacaciones')`
- `ck_conductores_licencia_categoria_valido`: `licencia_categoria IN ('Liviana', 'Motociclista', 'Particular', 'Pesada', 'Pesada T')`

---

## incidencias

**Modelo:** `Incidencia` · **Dominio:** logistica · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `servicio_id` | INTEGER | I · FK → `servicios.id` |  |
| `vehiculo_id` | INTEGER | I · FK → `vehiculos.id` |  |
| `conductor_id` | INTEGER | I · FK → `conductores.id` |  |
| `tipo` | STRING(20) | NN |  |
| `prioridad` | STRING(10) | NN | `'media'` |
| `titulo` | STRING(150) | NN |  |
| `descripcion` | TEXT | NN |  |
| `fecha_ocurrencia` | DATETIME | NN | `ahora()` |
| `responsable_id` | INTEGER | FK → `usuarios.id` |  |
| `acciones_correctivas` | TEXT |  |  |
| `solucion` | TEXT |  |  |
| `estado` | STRING(12) | NN · I | `'abierta'` |
| `fecha_cierre` | DATETIME |  |  |
| `cerrada_por_id` | INTEGER | FK → `usuarios.id` |  |
| `creado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_incidencias_estado_valido`: `estado IN ('abierta', 'cerrada', 'en_proceso', 'resuelta')`
- `ck_incidencias_prioridad_valido`: `prioridad IN ('alta', 'baja', 'critica', 'media')`
- `ck_incidencias_tipo_valido`: `tipo IN ('accidente', 'calidad', 'danio_carga', 'documentacion', 'entrega_fallida', 'mecanica', 'otro', 'retraso')`

---

## mantenimiento_repuestos

**Modelo:** `MantenimientoRepuesto` · **Dominio:** logistica · **Alcance:** heredada (cabecera `mantenimientos`)  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `mantenimiento_id` | INTEGER | NN · I · FK → `mantenimientos.id` |  |
| `item_id` | INTEGER | NN · FK → `inventario_items.id` |  |
| `cantidad` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `costo_unitario` | Decimal(2) → BIGINT ×10^2 | NN | `0` |
| `movimiento_id` | INTEGER | FK → `inventario_movimientos.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_mantenimiento_repuestos_cantidad_positiva`: `cantidad > 0`
- `ck_mantenimiento_repuestos_costo_no_negativo`: `costo_unitario >= 0`

---

## mantenimientos

**Modelo:** `Mantenimiento` · **Dominio:** logistica · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `vehiculo_id` | INTEGER | NN · I · FK → `vehiculos.id` |  |
| `tipo` | STRING(12) | NN |  |
| `estado` | STRING(12) | NN · I | `'programado'` |
| `descripcion` | TEXT | NN |  |
| `fecha_programada` | DATE | NN |  |
| `fecha_inicio` | DATETIME |  |  |
| `fecha_realizada` | DATETIME |  |  |
| `km_registro` | INTEGER |  |  |
| `taller` | STRING(120) |  |  |
| `responsable` | STRING(120) |  |  |
| `costo_mano_obra` | Decimal(2) → BIGINT ×10^2 | NN | `0` |
| `observaciones` | TEXT |  |  |
| `proximo_fecha` | DATE |  |  |
| `proximo_km` | INTEGER |  |  |
| `bloquea_vehiculo` | BOOLEAN | NN | `True` |
| `liberado_en` | DATETIME |  |  |
| `liberado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `creado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_mantenimientos_costo_no_negativo`: `costo_mano_obra >= 0`
- `ck_mantenimientos_estado_valido`: `estado IN ('cancelado', 'completado', 'en_proceso', 'programado')`
- `ck_mantenimientos_km_no_negativo`: `km_registro IS NULL OR km_registro >= 0`
- `ck_mantenimientos_tipo_valido`: `tipo IN ('correctivo', 'inspeccion', 'preventivo')`

---

## niveles_fragilidad

**Modelo:** `NivelFragilidad` · **Dominio:** logistica · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(30) | NN · U |  |
| `descripcion` | TEXT |  |  |
| `orden` | INTEGER | NN | `0` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |

---

## servicio_eventos

**Modelo:** `ServicioEvento` · **Dominio:** logistica · **Alcance:** heredada (cabecera `servicios`)  
Historial cronológico del servicio: estados, ediciones, asignaciones y eventos de seguimiento (salida, llegada, entrega, observaciones).

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `servicio_id` | INTEGER | NN · I · FK → `servicios.id` |  |
| `fecha` | DATETIME | NN · I | `ahora()` |
| `tipo` | STRING(20) | NN |  |
| `estado_anterior` | STRING(20) |  |  |
| `estado_nuevo` | STRING(20) |  |  |
| `descripcion` | TEXT |  |  |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_servicio_eventos_tipo_valido`: `tipo IN ('asignacion', 'creacion', 'edicion', 'entrega', 'estado', 'incidencia', 'llegada', 'observacion', 'reapertura', 'reprogramacion', 'salida')`

---

## servicios

**Modelo:** `Servicio` · **Dominio:** logistica · **Alcance:** sucursal  
Servicio logístico (tabla central).

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `codigo` | STRING(20) | NN · U |  |
| `cliente_id` | INTEGER | NN · I · FK → `clientes.id` |  |
| `tipo_servicio_id` | INTEGER | NN · FK → `tipos_servicio.id` |  |
| `fragilidad_id` | INTEGER | FK → `niveles_fragilidad.id` |  |
| `origen_id` | INTEGER | NN · FK → `ubicaciones.id` |  |
| `destino_id` | INTEGER | NN · FK → `ubicaciones.id` |  |
| `descripcion_carga` | TEXT | NN |  |
| `peso_kg` | Decimal(3) → BIGINT ×10^3 |  |  |
| `volumen_m3` | Decimal(3) → BIGINT ×10^3 |  |  |
| `unidades` | INTEGER |  |  |
| `precio_acordado` | Decimal(2) → BIGINT ×10^2 | NN | `0` |
| `moneda` | STRING(3) | NN | `'USD'` |
| `prioridad` | STRING(10) | NN | `'normal'` |
| `observaciones` | TEXT |  |  |
| `fecha_programada_inicio` | DATETIME |  |  |
| `fecha_programada_fin` | DATETIME |  |  |
| `fecha_inicio` | DATETIME |  |  |
| `fecha_fin` | DATETIME |  |  |
| `vehiculo_id` | INTEGER | I · FK → `vehiculos.id` |  |
| `conductor_id` | INTEGER | I · FK → `conductores.id` |  |
| `asignado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `asignado_en` | DATETIME |  |  |
| `estado` | STRING(20) | NN · I | `'pendiente'` |
| `receptor_nombre` | STRING(120) |  |  |
| `receptor_documento` | STRING(30) |  |  |
| `creado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `venta_id` | INTEGER | I · FK → `ventas.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_servicios_estado_valido`: `estado IN ('asignado', 'cancelado', 'con_incidencia', 'en_transito', 'entregado', 'pendiente', 'programado', 'suspendido')`
- `ck_servicios_origen_distinto_destino`: `origen_id <> destino_id`
- `ck_servicios_peso_positivo`: `peso_kg IS NULL OR peso_kg > 0`
- `ck_servicios_precio_no_negativo`: `precio_acordado >= 0`
- `ck_servicios_prioridad_valido`: `prioridad IN ('alta', 'baja', 'normal', 'urgente')`
- `ck_servicios_unidades_positivas`: `unidades IS NULL OR unidades > 0`
- `ck_servicios_volumen_positivo`: `volumen_m3 IS NULL OR volumen_m3 > 0`

**Índices compuestos**

- `ix_servicios_programacion`: (fecha_programada_inicio, fecha_programada_fin)

---

## tipos_servicio

**Modelo:** `TipoServicio` · **Dominio:** logistica · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(40) | NN · U |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |

---

## tipos_vehiculo

**Modelo:** `TipoVehiculo` · **Dominio:** logistica · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(40) | NN · U |  |
| `descripcion` | STRING(150) |  |  |
| `licencia_requerida` | STRING(20) |  |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |

**Restricciones CHECK**

- `ck_tipos_vehiculo_licencia_requerida_valido`: `licencia_requerida IS NULL OR licencia_requerida IN ('Liviana', 'Motociclista', 'Particular', 'Pesada', 'Pesada T')`

---

## ubicaciones

**Modelo:** `Ubicacion` · **Dominio:** logistica · **Alcance:** empresa  
Dirección concreta usada como origen o destino de servicios.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(120) | NN |  |
| `municipio_id` | INTEGER | NN · I · FK → `municipios.id` |  |
| `direccion` | STRING(255) | NN |  |
| `referencia` | STRING(255) |  |  |
| `tipo` | STRING(10) | NN | `'ambos'` |
| `frecuente` | BOOLEAN | NN | `False` |
| `cliente_id` | INTEGER | I · FK → `clientes.id` |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_ubicaciones_tipo_valido`: `tipo IN ('ambos', 'destino', 'origen')`

---

## vehiculos

**Modelo:** `Vehiculo` · **Dominio:** logistica · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `codigo_unidad` | STRING(20) | NN · U |  |
| `placa` | STRING(15) | NN · U |  |
| `vin` | STRING(17) | U |  |
| `tipo_id` | INTEGER | NN · I · FK → `tipos_vehiculo.id` |  |
| `marca` | STRING(40) |  |  |
| `modelo` | STRING(40) |  |  |
| `anio` | INTEGER |  |  |
| `capacidad_kg` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `volumen_m3` | Decimal(3) → BIGINT ×10^3 |  |  |
| `estado` | STRING(20) | NN · I | `'disponible'` |
| `km_actual` | INTEGER | NN | `0` |
| `aseguradora` | STRING(80) |  |  |
| `poliza_numero` | STRING(40) |  |  |
| `fecha_venc_seguro` | DATE |  |  |
| `fecha_venc_circulacion` | DATE |  |  |
| `observaciones` | TEXT |  |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_vehiculos_capacidad_positiva`: `capacidad_kg > 0`
- `ck_vehiculos_estado_valido`: `estado IN ('disponible', 'en_mantenimiento', 'en_servicio', 'fuera_de_servicio')`
- `ck_vehiculos_km_no_negativo`: `km_actual >= 0`
- `ck_vehiculos_volumen_positivo`: `volumen_m3 IS NULL OR volumen_m3 > 0`

---

## categorias_producto

**Modelo:** `CategoriaProducto` · **Dominio:** productos · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(80) | NN · U |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

---

## marcas

**Modelo:** `Marca` · **Dominio:** productos · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(80) | NN · U |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

---

## presentaciones

**Modelo:** `Presentacion` · **Dominio:** productos · **Alcance:** heredada (cabecera `productos`)  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `producto_id` | INTEGER | NN · I · FK → `productos.id` |  |
| `nombre` | STRING(60) | NN |  |
| `factor` | Decimal(9) → BIGINT ×10^9 | NN | `Decimal('1')` |
| `codigo_barras` | STRING(40) | U |  |
| `precio` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `precio_mayoreo` | Decimal(2) → BIGINT ×10^2 |  |  |
| `mayoreo_desde` | Decimal(3) → BIGINT ×10^3 |  |  |
| `es_principal` | BOOLEAN | NN | `False` |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_presentaciones_factor_positivo`: `factor > 0`
- `ck_presentaciones_mayoreo_desde_con_precio`: `mayoreo_desde IS NULL OR (precio_mayoreo IS NOT NULL AND mayoreo_desde > 0)`
- `ck_presentaciones_mayoreo_no_negativo`: `precio_mayoreo IS NULL OR precio_mayoreo >= 0`
- `ck_presentaciones_precio_no_negativo`: `precio >= 0`

**Únicos compuestos**

- `uq_presentaciones_producto_nombre`: (producto_id, nombre)

---

## productos

**Modelo:** `Producto` · **Dominio:** productos · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `sku` | STRING(30) | NN · U |  |
| `nombre` | STRING(150) | NN · I |  |
| `descripcion` | TEXT |  |  |
| `tipo` | STRING(20) | NN | `'otro'` |
| `categoria_id` | INTEGER | I · FK → `categorias_producto.id` |  |
| `marca_id` | INTEGER | FK → `marcas.id` |  |
| `unidad_base_id` | INTEGER | NN · FK → `unidades_medida.id` |  |
| `ingrediente_activo` | STRING(200) |  |  |
| `registro_sanitario` | STRING(60) |  |  |
| `impuesto` | STRING(10) | NN | `'gravado'` |
| `controla_lote` | BOOLEAN | NN | `False` |
| `controla_vencimiento` | BOOLEAN | NN | `False` |
| `existencia_minima` | Decimal(3) → BIGINT ×10^3 | NN | `Decimal('0')` |
| `costo_promedio` | Decimal(4) → BIGINT ×10^4 | NN | `Decimal('0')` |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_productos_costo_no_negativo`: `costo_promedio >= 0`
- `ck_productos_impuesto_valido`: `impuesto IN ('exento', 'gravado')`
- `ck_productos_minimo_no_negativo`: `existencia_minima >= 0`
- `ck_productos_tipo_valido`: `tipo IN ('alimento_animal', 'equipo', 'fertilizante', 'fungicida', 'herbicida', 'herramienta', 'insecticida', 'otro', 'semilla', 'veterinario')`
- `ck_productos_vencimiento_requiere_lote`: `controla_vencimiento = 0 OR controla_lote = 1`

---

## unidades_medida

**Modelo:** `UnidadMedida` · **Dominio:** productos · **Alcance:** global  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `codigo` | STRING(10) | NN · U |  |
| `nombre` | STRING(40) | NN |  |
| `magnitud` | STRING(12) | NN · I |  |
| `factor_base` | Decimal(9) → BIGINT ×10^9 | NN |  |
| `exacta` | BOOLEAN | NN | `True` |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_unidades_medida_factor_positivo`: `factor_base > 0`
- `ck_unidades_medida_magnitud_valido`: `magnitud IN ('conteo', 'longitud', 'masa', 'superficie', 'volumen')`

---

## proveedores

**Modelo:** `Proveedor` · **Dominio:** proveedores · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(150) | NN · I |  |
| `documento` | STRING(30) | U |  |
| `nrc` | STRING(30) |  |  |
| `contacto_nombre` | STRING(120) |  |  |
| `telefono` | STRING(30) |  |  |
| `correo` | STRING(150) |  |  |
| `direccion` | STRING(255) |  |  |
| `notas` | TEXT |  |  |
| `activo` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

---

## roles

**Modelo:** `Rol` · **Dominio:** seguridad · **Alcance:** empresa  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `nombre` | STRING(50) | NN · U |  |
| `descripcion` | STRING(200) |  |  |
| `permisos_json` | TEXT | NN | `'[]'` |
| `es_sistema` | BOOLEAN | NN | `False` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

---

## usuarios

**Modelo:** `Usuario` · **Dominio:** seguridad · **Alcance:** global  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `username` | STRING(50) | NN · U |  |
| `nombre` | STRING(120) | NN |  |
| `email` | STRING(120) |  |  |
| `password_hash` | STRING(255) | NN |  |
| `rol_id` | INTEGER | NN · FK → `roles.id` |  |
| `activo` | BOOLEAN | NN | `True` |
| `debe_cambiar_password` | BOOLEAN | NN | `False` |
| `intentos_fallidos` | INTEGER | NN | `0` |
| `bloqueado_hasta` | DATETIME |  |  |
| `ultimo_acceso` | DATETIME |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_usuarios_intentos_no_negativos`: `intentos_fallidos >= 0`

---

## claves_idempotencia

**Modelo:** `ClaveIdempotencia` · **Dominio:** sincronizacion · **Alcance:** empresa  
Registro de operaciones ya ejecutadas para impedir duplicados por reintento.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `clave` | STRING(64) | NN |  |
| `operacion` | STRING(60) | NN |  |
| `entidad_tipo` | STRING(40) |  |  |
| `entidad_uuid` | STRING(36) |  |  |
| `empresa_id` | INTEGER |  |  |
| `usuario_id` | INTEGER | FK → `usuarios.id` ON DELETE SET NULL |  |
| `creado_en` | DATETIME | NN | `ahora()` |

**Únicos compuestos**

- `uq_claves_idempotencia_operacion_clave`: (operacion, clave)

---

## eventos_salida

**Modelo:** `EventoSalida` · **Dominio:** sincronizacion · **Alcance:** instalacion  
Bandeja de salida (outbox). Se escribe en la misma transacción que la operación.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `tipo` | STRING(60) | NN |  |
| `version_contrato` | INTEGER | NN | `1` |
| `entidad_tipo` | STRING(40) | NN |  |
| `entidad_uuid` | STRING(36) | NN |  |
| `entidad_version` | INTEGER |  |  |
| `carga` | TEXT | NN |  |
| `instalacion_uuid` | STRING(36) | NN |  |
| `empresa_id` | INTEGER | I |  |
| `sucursal_id` | INTEGER |  |  |
| `origen` | STRING(20) | NN |  |
| `usuario_nombre` | STRING(50) |  |  |
| `ocurrido_en` | DATETIME | NN | `ahora()` |
| `estado` | STRING(12) | NN | `'pendiente'` |
| `intentos` | INTEGER | NN | `0` |
| `proximo_intento` | DATETIME |  |  |
| `ultimo_error` | TEXT |  |  |
| `enviado_en` | DATETIME |  |  |
| `confirmado_en` | DATETIME |  |  |

**Restricciones CHECK**

- `ck_eventos_salida_contrato_valido`: `version_contrato >= 1`
- `ck_eventos_salida_estado_valido`: `estado IN ('confirmado', 'enviando', 'error', 'pendiente', 'rechazado')`
- `ck_eventos_salida_intentos_no_negativos`: `intentos >= 0`

**Índices compuestos**

- `ix_eventos_salida_entidad`: (entidad_tipo, entidad_uuid)
- `ix_eventos_salida_pendientes`: (estado, proximo_intento)

---

## instalacion

**Modelo:** `Instalacion` · **Dominio:** sincronizacion · **Alcance:** instalacion  
Identidad de esta instalación (una sola fila). Origen de todos sus eventos.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK | `1` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `nombre` | STRING(120) |  |  |
| `creada_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_instalacion_fila_unica`: `id = 1`

---

## cobros

**Modelo:** `Cobro` · **Dominio:** tesoreria · **Alcance:** sucursal  
Pago efectivamente recibido de un cliente por un servicio.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `servicio_id` | INTEGER | NN · I · FK → `servicios.id` |  |
| `fecha` | DATE | NN · I |  |
| `monto` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `metodo` | STRING(15) | NN |  |
| `referencia` | STRING(80) |  |  |
| `notas` | STRING(255) |  |  |
| `anulado` | BOOLEAN | NN | `False` |
| `motivo_anulacion` | STRING(255) |  |  |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `creado_en` | DATETIME | NN | `ahora()` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |

**Restricciones CHECK**

- `ck_cobros_metodo_valido`: `metodo IN ('cheque', 'efectivo', 'otro', 'tarjeta', 'transferencia')`
- `ck_cobros_monto_positivo`: `monto > 0`

---

## gastos

**Modelo:** `Gasto` · **Dominio:** tesoreria · **Alcance:** sucursal  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `fecha` | DATE | NN · I |  |
| `categoria` | STRING(15) | NN |  |
| `descripcion` | STRING(255) | NN |  |
| `monto` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `servicio_id` | INTEGER | I · FK → `servicios.id` |  |
| `vehiculo_id` | INTEGER | I · FK → `vehiculos.id` |  |
| `conductor_id` | INTEGER | FK → `conductores.id` |  |
| `mantenimiento_id` | INTEGER | U · FK → `mantenimientos.id` |  |
| `comprobante` | STRING(80) |  |  |
| `anulado` | BOOLEAN | NN | `False` |
| `motivo_anulacion` | STRING(255) |  |  |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `creado_en` | DATETIME | NN | `ahora()` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |

**Restricciones CHECK**

- `ck_gastos_categoria_valido`: `categoria IN ('combustible', 'mantenimiento', 'otro', 'peaje', 'viaticos')`
- `ck_gastos_monto_positivo`: `monto > 0`

---

## movimientos_caja

**Modelo:** `MovimientoCaja` · **Dominio:** tesoreria · **Alcance:** heredada (cabecera `turnos_caja`)  
Entrada o salida de efectivo que no es una venta (cambio adicional, retiro a bóveda, pago menor).

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `turno_id` | INTEGER | NN · I · FK → `turnos_caja.id` |  |
| `tipo` | STRING(10) | NN |  |
| `monto` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `motivo` | STRING(255) | NN |  |
| `fecha` | DATETIME | NN | `ahora()` |
| `usuario_id` | INTEGER | FK → `usuarios.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_movimientos_caja_monto_positivo`: `monto > 0`
- `ck_movimientos_caja_tipo_valido`: `tipo IN ('ingreso', 'retiro')`

---

## turnos_caja

**Modelo:** `TurnoCaja` · **Dominio:** tesoreria · **Alcance:** sucursal  
Periodo de trabajo de un cajero en una caja, desde la apertura con fondo hasta el arqueo.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `punto_venta_id` | INTEGER | NN · I · FK → `puntos_venta.id` |  |
| `usuario_id` | INTEGER | NN · FK → `usuarios.id` |  |
| `estado` | STRING(10) | NN | `'abierto'` |
| `abierto_en` | DATETIME | NN · I | `ahora()` |
| `fondo_inicial` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `cerrado_en` | DATETIME |  |  |
| `cerrado_por_id` | INTEGER | FK → `usuarios.id` |  |
| `total_ventas` | Decimal(2) → BIGINT ×10^2 |  |  |
| `efectivo_esperado` | Decimal(2) → BIGINT ×10^2 |  |  |
| `efectivo_contado` | Decimal(2) → BIGINT ×10^2 |  |  |
| `diferencia` | Decimal(2) → BIGINT ×10^2 |  |  |
| `observaciones` | TEXT |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_turnos_caja_cierre_completo`: `estado = 'abierto' OR (cerrado_en IS NOT NULL AND efectivo_contado IS NOT NULL)`
- `ck_turnos_caja_contado_no_negativo`: `efectivo_contado IS NULL OR efectivo_contado >= 0`
- `ck_turnos_caja_estado_valido`: `estado IN ('abierto', 'cerrado')`
- `ck_turnos_caja_fondo_no_negativo`: `fondo_inicial >= 0`

---

## devolucion_lineas

**Modelo:** `DevolucionLinea` · **Dominio:** ventas · **Alcance:** heredada (cabecera `devoluciones`)  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `devolucion_id` | INTEGER | NN · I · FK → `devoluciones.id` |  |
| `venta_linea_id` | INTEGER | NN · I · FK → `venta_lineas.id` |  |
| `cantidad` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `total` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `costo_unitario` | Decimal(4) → BIGINT ×10^4 | NN |  |
| `reingresa` | BOOLEAN | NN | `True` |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_devolucion_lineas_cantidad_positiva`: `cantidad > 0`
- `ck_devolucion_lineas_importes_no_negativos`: `total >= 0 AND costo_unitario >= 0`

---

## devoluciones

**Modelo:** `Devolucion` · **Dominio:** ventas · **Alcance:** sucursal  
Mercadería que un cliente regresa de una venta completada; se le reintegra el importe proporcional.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `venta_id` | INTEGER | NN · I · FK → `ventas.id` |  |
| `codigo` | STRING(40) | NN · U |  |
| `fecha` | DATETIME | NN · I | `ahora()` |
| `turno_id` | INTEGER | I · FK → `turnos_caja.id` |  |
| `forma_reintegro` | STRING(15) | NN | `'efectivo'` |
| `referencia` | STRING(60) |  |  |
| `gravado` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `exento` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `iva` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `total` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `costo_total` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `motivo` | STRING(255) | NN |  |
| `usuario_id` | INTEGER | NN · FK → `usuarios.id` |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_devoluciones_forma_reintegro_valido`: `forma_reintegro IN ('efectivo', 'tarjeta', 'transferencia')`
- `ck_devoluciones_importes_no_negativos`: `gravado >= 0 AND exento >= 0 AND iva >= 0 AND costo_total >= 0`
- `ck_devoluciones_total_cuadra`: `total = gravado + exento AND total > 0`

---

## precios_especiales

**Modelo:** `PrecioEspecial` · **Dominio:** ventas · **Alcance:** empresa  
Precio pactado con un cliente para una presentación (IVA incluido). Tiene prioridad sobre los demás.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `cliente_id` | INTEGER | NN · I · FK → `clientes.id` |  |
| `presentacion_id` | INTEGER | NN · I · FK → `presentaciones.id` |  |
| `precio` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_precios_especiales_precio_no_negativo`: `precio >= 0`

**Únicos compuestos**

- `uq_precios_especiales_cliente_presentacion`: (cliente_id, presentacion_id)

---

## venta_lineas

**Modelo:** `VentaLinea` · **Dominio:** ventas · **Alcance:** heredada (cabecera `ventas`)  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `venta_id` | INTEGER | NN · I · FK → `ventas.id` |  |
| `producto_id` | INTEGER | NN · I · FK → `productos.id` |  |
| `presentacion_id` | INTEGER | NN · FK → `presentaciones.id` |  |
| `descripcion` | STRING(220) | NN |  |
| `cantidad` | Decimal(3) → BIGINT ×10^3 | NN |  |
| `factor` | Decimal(9) → BIGINT ×10^9 | NN |  |
| `precio_unitario` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `tarifa` | STRING(10) | NN | servidor `normal`, `'normal'` |
| `descuento` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `total` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `impuesto` | STRING(10) | NN |  |
| `costo_unitario` | Decimal(4) → BIGINT ×10^4 | NN |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_venta_lineas_cantidad_positiva`: `cantidad > 0`
- `ck_venta_lineas_factor_positivo`: `factor > 0`
- `ck_venta_lineas_importes_no_negativos`: `precio_unitario >= 0 AND descuento >= 0 AND total >= 0 AND costo_unitario >= 0`
- `ck_venta_lineas_impuesto_valido`: `impuesto IN ('exento', 'gravado')`
- `ck_venta_lineas_tarifa_valido`: `tarifa IN ('especial', 'mayoreo', 'normal')`

---

## venta_pagos

**Modelo:** `VentaPago` · **Dominio:** ventas · **Alcance:** heredada (cabecera `ventas`)  

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `venta_id` | INTEGER | NN · I · FK → `ventas.id` |  |
| `forma` | STRING(15) | NN |  |
| `monto` | Decimal(2) → BIGINT ×10^2 | NN |  |
| `referencia` | STRING(60) |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |

**Restricciones CHECK**

- `ck_venta_pagos_forma_valido`: `forma IN ('efectivo', 'tarjeta', 'transferencia')`
- `ck_venta_pagos_monto_positivo`: `monto > 0`

---

## ventas

**Modelo:** `Venta` · **Dominio:** ventas · **Alcance:** sucursal  
Venta de contado en una caja. El total incluye IVA; ``gravado`` y ``exento`` lo desglosan.

| Columna | Tipo | Restricciones | Predeterminado |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `punto_venta_id` | INTEGER | NN · FK → `puntos_venta.id` |  |
| `turno_id` | INTEGER | NN · I · FK → `turnos_caja.id` |  |
| `bodega_id` | INTEGER | NN · FK → `bodegas.id` |  |
| `numero` | INTEGER | NN |  |
| `codigo` | STRING(30) | NN · U |  |
| `tipo_documento` | STRING(10) | NN | `'ticket'` |
| `fecha` | DATETIME | NN · I | `ahora()` |
| `cliente_id` | INTEGER | FK → `clientes.id` |  |
| `cliente_nombre` | STRING(150) | NN | `'Consumidor final'` |
| `cliente_documento` | STRING(30) |  |  |
| `gravado` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `exento` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `iva` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `descuento` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `total` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `costo_total` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `recibido` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `cambio` | Decimal(2) → BIGINT ×10^2 | NN | `Decimal('0')` |
| `estado` | STRING(12) | NN | `'completada'` |
| `usuario_id` | INTEGER | NN · FK → `usuarios.id` |  |
| `anulada_en` | DATETIME |  |  |
| `anulada_por_id` | INTEGER | FK → `usuarios.id` |  |
| `motivo_anulacion` | STRING(255) |  |  |
| `uuid` | STRING(36) | NN · U | `nuevo_uuid()` |
| `version` | INTEGER | NN | servidor `1`, `1` |
| `creado_en` | DATETIME | NN | `ahora()` |
| `actualizado_en` | DATETIME | NN | `ahora()` |

**Restricciones CHECK**

- `ck_ventas_efectivo_no_negativo`: `recibido >= 0 AND cambio >= 0`
- `ck_ventas_estado_valido`: `estado IN ('anulada', 'completada')`
- `ck_ventas_importes_no_negativos`: `gravado >= 0 AND exento >= 0 AND iva >= 0 AND descuento >= 0 AND costo_total >= 0`
- `ck_ventas_numero_positivo`: `numero > 0`
- `ck_ventas_tipo_documento_valido`: `tipo_documento IN ('ticket')`
- `ck_ventas_total_cuadra`: `total = gravado + exento`

**Únicos compuestos**

- `uq_ventas_punto_numero`: (punto_venta_id, numero)
