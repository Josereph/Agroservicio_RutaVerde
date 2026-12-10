# Modelo entidad-relación

Notación Mermaid `erDiagram`: `||--o{` uno (obligatorio) a muchos · `|o--o{` cero o uno (FK opcional) a muchos ·
`|o--o|` cero o uno a cero o uno. La etiqueta es la columna FK del lado hijo.

- **§1–2 (implementado):** corresponde exactamente a la última revisión de `migrations/`. La prueba
  `test_diagrama_er_coincide_con_las_claves_foraneas` compara cada relación de esta sección con las FK reales
  de los modelos: si se agrega, quita o cambia una FK sin actualizar el diagrama, la prueba falla.
- **§3 (diseñado):** dominios futuros de [DATABASE_DESIGN.md](DATABASE_DESIGN.md) §5. No existen todavía.

Columnas completas en [DATA_DICTIONARY.md](DATA_DICTIONARY.md).

<!-- implementado:inicio -->

## 1. Modelo implementado

### 1.1 Logística: servicios, clientes y ubicaciones

```mermaid
erDiagram
    clientes ||--o{ servicios : "cliente_id"
    tipos_servicio ||--o{ servicios : "tipo_servicio_id"
    niveles_fragilidad |o--o{ servicios : "fragilidad_id"
    ubicaciones ||--o{ servicios : "origen_id"
    ubicaciones ||--o{ servicios : "destino_id"
    vehiculos |o--o{ servicios : "vehiculo_id"
    conductores |o--o{ servicios : "conductor_id"
    servicios ||--o{ servicio_eventos : "servicio_id"
    clientes |o--o{ ubicaciones : "cliente_id"
    municipios ||--o{ ubicaciones : "municipio_id"
    municipios |o--o{ clientes : "municipio_id"
    departamentos ||--o{ municipios : "departamento_id"
    tipos_vehiculo ||--o{ vehiculos : "tipo_id"

    servicios {
        int id PK
        string uuid UK
        int version
        string codigo UK
        int cliente_id FK
        int origen_id FK "distinto de destino_id (CHECK)"
        int destino_id FK
        int vehiculo_id FK
        int conductor_id FK
        decimal precio_acordado "Dinero >= 0"
        decimal peso_kg "Cantidad > 0"
        string estado "CHECK"
    }
    servicio_eventos {
        int id PK
        string uuid UK
        int servicio_id FK
        string tipo "CHECK"
    }
    clientes {
        int id PK
        string uuid UK
        int version
        string documento UK
        string tipo "CHECK"
    }
    ubicaciones {
        int id PK
        string uuid UK
        int version
        string tipo "CHECK"
    }
    vehiculos {
        int id PK
        string uuid UK
        int version
        string placa UK
        decimal capacidad_kg "> 0"
        string estado "CHECK"
    }
    conductores {
        int id PK
        string uuid UK
        int version
        string estado "CHECK"
    }
```

### 1.2 Operación: incidencias, mantenimiento, inventario de flota y caja operativa

```mermaid
erDiagram
    servicios |o--o{ incidencias : "servicio_id"
    vehiculos |o--o{ incidencias : "vehiculo_id"
    conductores |o--o{ incidencias : "conductor_id"
    vehiculos ||--o{ mantenimientos : "vehiculo_id"
    mantenimientos ||--o{ mantenimiento_repuestos : "mantenimiento_id"
    inventario_items ||--o{ mantenimiento_repuestos : "item_id"
    inventario_movimientos |o--o{ mantenimiento_repuestos : "movimiento_id"
    inventario_items ||--o{ inventario_movimientos : "item_id"
    mantenimientos |o--o{ inventario_movimientos : "mantenimiento_id"
    servicios ||--o{ cobros : "servicio_id"
    servicios |o--o{ gastos : "servicio_id"
    vehiculos |o--o{ gastos : "vehiculo_id"
    conductores |o--o{ gastos : "conductor_id"
    mantenimientos |o--o| gastos : "mantenimiento_id"

    inventario_items {
        int id PK
        string uuid UK
        int version
        string codigo UK
        decimal stock_actual "Cantidad >= 0, saldo derivado"
        string unidad "texto; enlace a unidades_medida en Productos"
    }
    inventario_movimientos {
        int id PK
        string uuid UK
        int item_id FK
        string tipo "entrada > 0, salida < 0 (CHECK)"
        decimal cantidad "<> 0"
        decimal stock_resultante ">= 0"
    }
    mantenimientos {
        int id PK
        string uuid UK
        int version
        string estado "CHECK"
    }
    cobros {
        int id PK
        string uuid UK
        int version
        decimal monto "Dinero > 0"
        string metodo "CHECK"
    }
    gastos {
        int id PK
        string uuid UK
        int version
        decimal monto "Dinero > 0"
        int mantenimiento_id FK "UK: un gasto por mantenimiento"
    }
```

`archivos` (evidencias) y `alertas` referencian cualquier entidad mediante `(entidad_tipo, entidad_id)` sin FK
(polimórfico; `entidad_tipo` restringido por CHECK). Ver DATABASE_DESIGN H-8.

### 1.3 Seguridad, autoría y fundamentos

```mermaid
erDiagram
    roles ||--o{ usuarios : "rol_id"
    usuarios |o--o{ auditoria : "usuario_id"
    usuarios |o--o{ claves_idempotencia : "usuario_id"
    usuarios |o--o{ alertas : "resuelta_por_id"
    usuarios |o--o{ archivos : "subido_por_id"
    usuarios |o--o{ archivos : "eliminado_por_id"
    usuarios |o--o{ servicios : "creado_por_id"
    usuarios |o--o{ servicios : "asignado_por_id"
    usuarios |o--o{ servicio_eventos : "usuario_id"
    usuarios |o--o{ incidencias : "creado_por_id"
    usuarios |o--o{ incidencias : "responsable_id"
    usuarios |o--o{ incidencias : "cerrada_por_id"
    usuarios |o--o{ mantenimientos : "creado_por_id"
    usuarios |o--o{ mantenimientos : "liberado_por_id"
    usuarios |o--o{ inventario_movimientos : "usuario_id"
    usuarios |o--o{ cobros : "usuario_id"
    usuarios |o--o{ gastos : "usuario_id"

    usuarios {
        int id PK
        string uuid UK
        int version
        string username UK
        int intentos_fallidos ">= 0"
    }
    instalacion {
        int id PK "siempre 1 (CHECK)"
        string uuid UK
    }
    eventos_salida {
        int id PK
        string uuid UK "idempotencia en el receptor"
        string tipo
        string entidad_uuid
        string estado "CHECK"
        int intentos ">= 0"
    }
    claves_idempotencia {
        int id PK
        string operacion "UK con clave"
        string clave
        int usuario_id FK "ON DELETE SET NULL"
    }
    unidades_medida {
        int id PK
        string uuid UK
        string codigo UK
        string magnitud "CHECK"
        decimal factor_base "Factor > 0"
    }
```

`instalacion`, `eventos_salida` y `unidades_medida` no tienen FK: `eventos_salida` referencia la entidad por
`entidad_uuid` (identidad global, no `id` local) y la instalación por `instalacion_uuid`; `configuracion`
tampoco tiene relaciones.

### 1.4 Estructura empresarial (H1)

```mermaid
erDiagram
    empresas ||--o{ sucursales : "empresa_id"
    sucursales ||--o{ bodegas : "sucursal_id"
    sucursales ||--o{ puntos_venta : "sucursal_id"
    bodegas ||--o{ puntos_venta : "bodega_id"
    municipios |o--o{ empresas : "municipio_id"
    municipios |o--o{ sucursales : "municipio_id"

    empresas {
        int id PK
        string uuid UK
        int version
        string nit UK
        string nrc
        string actividad_codigo
    }
    sucursales {
        int id PK
        string uuid UK
        int empresa_id FK "UK con nombre"
        string tipo "CHECK"
        string codigo_establecimiento "Hacienda"
    }
    bodegas {
        int id PK
        string uuid UK
        int sucursal_id FK "UK con nombre"
    }
    puntos_venta {
        int id PK
        string uuid UK
        int sucursal_id FK
        int bodega_id FK "de dónde descuenta"
        string prefijo
        int ultimo_numero ">= 0, correlativo propio"
    }
```

### 1.5 Catálogo comercial (H2)

```mermaid
erDiagram
    categorias_producto |o--o{ productos : "categoria_id"
    marcas |o--o{ productos : "marca_id"
    unidades_medida ||--o{ productos : "unidad_base_id"
    productos ||--o{ presentaciones : "producto_id"

    productos {
        int id PK
        string uuid UK
        int version
        string sku UK
        string tipo "CHECK"
        string impuesto "gravado | exento"
        decimal existencia_minima "Cantidad, unidad base"
        decimal costo_promedio "PrecioUnitario, sin IVA"
    }
    presentaciones {
        int id PK
        string uuid UK
        int producto_id FK "UK con nombre"
        decimal factor "Factor > 0, unidades base"
        string codigo_barras UK
        decimal precio "Dinero >= 0, IVA incluido"
        decimal precio_mayoreo "Dinero, menor que precio"
        decimal mayoreo_desde "Cantidad mínima, requiere precio_mayoreo"
        bool es_principal
    }
```

### 1.6 Inventario comercial y compras (H3)

Existencia por (producto, bodega, lote) en unidad base; el kardex (`movimientos_inventario`) es de solo
inserción y guarda la existencia resultante. `CHECK cantidad >= 0` y un `UPDATE` condicional impiden
existencias negativas; un índice único parcial cubre las filas sin lote.

```mermaid
erDiagram
    productos ||--o{ lotes : "producto_id"
    bodegas ||--o{ existencias : "bodega_id"
    lotes |o--o{ existencias : "lote_id"
    productos ||--o{ existencias : "producto_id"
    bodegas ||--o{ movimientos_inventario : "bodega_id"
    lotes |o--o{ movimientos_inventario : "lote_id"
    productos ||--o{ movimientos_inventario : "producto_id"
    usuarios |o--o{ movimientos_inventario : "usuario_id"
    usuarios |o--o{ compras : "anulada_por_id"
    bodegas ||--o{ compras : "bodega_id"
    proveedores ||--o{ compras : "proveedor_id"
    usuarios |o--o{ compras : "usuario_id"
    compras ||--o{ compra_lineas : "compra_id"
    lotes |o--o{ compra_lineas : "lote_id"
    presentaciones |o--o{ compra_lineas : "presentacion_id"
    productos ||--o{ compra_lineas : "producto_id"

    existencias {
        int id PK
        int producto_id FK "UK con bodega y lote"
        int bodega_id FK
        int lote_id FK "NULL = sin lote (índice parcial)"
        decimal cantidad "Cantidad >= 0"
    }
    movimientos_inventario {
        int id PK
        string uuid UK
        string tipo "entradas > 0, salidas < 0"
        decimal cantidad
        decimal existencia_resultante ">= 0"
        decimal costo_unitario "por unidad base, sin IVA"
        string documento_tipo
        int documento_id
    }
    compras {
        int id PK
        string uuid UK
        string tipo_documento "ccf | factura | nota_remision | sin_documento"
        string numero_documento
        decimal total
        string estado "registrada | anulada"
    }
```

### 1.7 Punto de venta y caja (H4)

Solo ventas de contado: los pagos (efectivo, tarjeta, transferencia) cubren el total. La venta copia precio,
impuesto y costo de cada línea y descuenta existencias en la misma transacción. Correlativo por caja; un turno
abierto como máximo por caja y por cajero (índices únicos parciales).

```mermaid
erDiagram
    usuarios |o--o{ turnos_caja : "cerrado_por_id"
    puntos_venta ||--o{ turnos_caja : "punto_venta_id"
    usuarios ||--o{ turnos_caja : "usuario_id"
    turnos_caja ||--o{ movimientos_caja : "turno_id"
    usuarios |o--o{ movimientos_caja : "usuario_id"
    usuarios |o--o{ ventas : "anulada_por_id"
    bodegas ||--o{ ventas : "bodega_id"
    clientes |o--o{ ventas : "cliente_id"
    puntos_venta ||--o{ ventas : "punto_venta_id"
    turnos_caja ||--o{ ventas : "turno_id"
    usuarios ||--o{ ventas : "usuario_id"
    presentaciones ||--o{ venta_lineas : "presentacion_id"
    productos ||--o{ venta_lineas : "producto_id"
    ventas ||--o{ venta_lineas : "venta_id"
    ventas ||--o{ venta_pagos : "venta_id"

    turnos_caja {
        int id PK
        string estado "abierto | cerrado"
        decimal fondo_inicial
        decimal efectivo_esperado "fotografía al cerrar"
        decimal efectivo_contado
        decimal diferencia "contado - esperado"
    }
    ventas {
        int id PK
        string uuid UK
        string codigo UK "prefijo-correlativo"
        int numero "UK con punto_venta_id"
        decimal gravado "IVA incluido"
        decimal exento
        decimal iva
        decimal total "= gravado + exento"
        decimal costo_total
        string estado "completada | anulada"
    }
    venta_lineas {
        int id PK
        decimal cantidad "en presentaciones"
        decimal factor
        decimal precio_unitario "copiado, IVA incluido"
        decimal costo_unitario "copiado, por unidad base"
    }
    venta_pagos {
        int id PK
        string forma "efectivo | tarjeta | transferencia"
        decimal monto
    }
```

### 1.8 Entregas de ventas (H6)

La entrega a domicilio de una venta es un `servicio` de la logística, enlazado a la venta. El origen es el punto
de despacho de la sucursal (`sucursales.ubicacion_id`), que se crea con su municipio y dirección.

```mermaid
erDiagram
    ventas |o--o{ servicios : "venta_id"
    ubicaciones |o--o{ sucursales : "ubicacion_id"
```

### 1.9 Devoluciones de clientes

Lo que un cliente regresa de una venta completada, parcial o total, haya o no caja abierta. El reintegro es
proporcional a lo cobrado en cada línea. Si es en efectivo y quien la registra tiene turno abierto, sale de esa
caja (`turno_id`); si no, sale fuera de caja. Lo que reingresa vuelve al inventario con el costo de la venta.

```mermaid
erDiagram
    ventas ||--o{ devoluciones : "venta_id"
    turnos_caja |o--o{ devoluciones : "turno_id"
    usuarios ||--o{ devoluciones : "usuario_id"
    devoluciones ||--o{ devolucion_lineas : "devolucion_id"
    venta_lineas ||--o{ devolucion_lineas : "venta_linea_id"

    devoluciones {
        int id PK
        string codigo UK "código de la venta + -D1, -D2…"
        string forma_reintegro "efectivo | tarjeta | transferencia"
        decimal total "= gravado + exento, > 0"
        decimal costo_total "de lo que reingresa"
    }
    devolucion_lineas {
        int id PK
        decimal cantidad "en presentaciones"
        decimal total "reintegro proporcional"
        bool reingresa "falso: dañado"
    }
```

### 1.10 Precios mayoristas, descuentos y precios especiales

El precio de cada línea de venta se decide en este orden: precio especial pactado con el cliente para la
presentación; precio mayorista de la presentación (si el cliente es mayorista o la cantidad llega a
`mayoreo_desde`); precio normal. Sobre el mayorista y el normal se aplica el descuento general del cliente
(porcentaje). La línea guarda la tarifa aplicada (`venta_lineas.tarifa`: normal, mayoreo o especial).

```mermaid
erDiagram
    clientes ||--o{ precios_especiales : "cliente_id"
    presentaciones ||--o{ precios_especiales : "presentacion_id"

    clientes {
        bool mayorista "paga precio_mayoreo siempre"
        decimal descuento "porcentaje 0 a 99.99"
    }
    precios_especiales {
        int id PK
        string uuid UK
        int version
        int cliente_id FK "UK con presentacion_id"
        int presentacion_id FK
        decimal precio "Dinero >= 0, IVA incluido"
    }
```

### 1.11 Conteo físico de inventario

Al iniciar un conteo se guarda lo que el sistema tenía de cada producto y lote de la bodega (`sistema`). Al
aplicarlo, cada diferencia (contado − sistema) se suma a la existencia actual con un movimiento
`ajuste_entrada` o `ajuste_salida` cuyo documento es `('conteo', id)`. Solo puede haber un conteo en curso por
bodega.

```mermaid
erDiagram
    bodegas ||--o{ conteos_fisicos : "bodega_id"
    categorias_producto |o--o{ conteos_fisicos : "categoria_id"
    usuarios |o--o{ conteos_fisicos : "usuario_id"
    usuarios |o--o{ conteos_fisicos : "cerrado_por_id"
    conteos_fisicos ||--o{ conteo_lineas : "conteo_id"
    productos ||--o{ conteo_lineas : "producto_id"
    lotes |o--o{ conteo_lineas : "lote_id"

    conteos_fisicos {
        int id PK
        string uuid UK
        int version
        int numero UK "CF-00001"
        string estado "abierto | aplicado | cancelado"
        string descripcion
    }
    conteo_lineas {
        int id PK
        decimal sistema "existencia al iniciar"
        decimal contada "nulo: sin contar"
        decimal ajuste "diferencia aplicada"
    }
```

<!-- implementado:fin -->

## 2. Cardinalidades clave (implementado)

| Relación | Cardinalidad | Regla de borrado |
|---|---|---|
| cliente → servicios | 1 : 0..N | Impedido si tiene servicios (se desactiva) |
| servicio → eventos / cobros | 1 : 0..N | Impedido; historial |
| servicio → origen, destino | N : 1 (dos FK a `ubicaciones`) | Impedido |
| vehículo → mantenimientos | 1 : 0..N | Impedido |
| mantenimiento → gasto | 1 : 0..1 | Impedido |
| artículo → movimientos | 1 : 0..N | Impedido; kardex inmutable |
| usuario → registros que creó | 1 : 0..N | Impedido (se desactiva); `claves_idempotencia` usa SET NULL |

## 3. Modelo diseñado (dominios futuros — no implementado)

### 3.1 Estructura empresarial (Fase 3)

```mermaid
erDiagram
    empresas ||--o{ sucursales : ""
    sucursales ||--o{ puntos_venta : ""
    sucursales ||--o{ bodegas : ""
    empresas ||--o{ usuarios_empresas : ""
    usuarios ||--o{ usuarios_empresas : ""
    roles ||--o{ usuarios_empresas : ""
    usuarios_empresas ||--o{ usuarios_sucursales : ""
    sucursales ||--o{ usuarios_sucursales : ""
    empresas ||--o{ roles : ""
    empresas ||--o{ configuracion : "PK (empresa_id, clave)"
    puntos_venta ||--o{ secuencias_documento : ""
```

### 3.2 Productos, inventario y compras

```mermaid
erDiagram
    categorias_producto |o--o{ categorias_producto : "padre"
    categorias_producto ||--o{ productos : ""
    marcas |o--o{ productos : ""
    tipos_producto_agricola ||--o{ productos : ""
    unidades_medida ||--o{ productos : "unidad base"
    productos ||--o{ presentaciones : ""
    unidades_medida ||--o{ presentaciones : ""
    presentaciones ||--o{ codigos_barra : ""
    listas_precio ||--o{ precios : ""
    presentaciones ||--o{ precios : ""
    productos ||--o{ producto_ingredientes : ""
    ingredientes_activos ||--o{ producto_ingredientes : ""
    productos ||--o{ lotes : ""
    productos ||--o{ movimientos_inventario : ""
    lotes |o--o{ movimientos_inventario : ""
    bodegas |o--o{ movimientos_inventario : "origen"
    bodegas |o--o{ movimientos_inventario : "destino"
    productos ||--o{ existencias : ""
    lotes |o--o{ existencias : ""
    bodegas ||--o{ existencias : ""
    productos ||--o{ reservas : ""
    bodegas ||--o{ conteos : ""
    conteos ||--o{ conteo_lineas : ""
    proveedores ||--o{ ordenes_compra : ""
    ordenes_compra ||--o{ orden_compra_lineas : ""
    ordenes_compra |o--o{ recepciones : ""
    recepciones ||--o{ recepcion_lineas : ""
    proveedores ||--o{ compras : ""
    compras ||--o{ compra_lineas : ""
    proveedores ||--o{ proveedor_productos : ""
    productos ||--o{ proveedor_productos : ""

    existencias {
        int producto_id FK "UK (producto, lote, bodega)"
        int lote_id FK
        int bodega_id FK
        decimal cantidad "Cantidad >= 0"
    }
    movimientos_inventario {
        string uuid UK
        string tipo
        decimal cantidad "unidad base, > 0"
        decimal costo_unitario "PrecioUnitario"
        string documento_tipo
        string documento_uuid
    }
```

### 3.3 Ventas, caja y finanzas

```mermaid
erDiagram
    clientes ||--o{ ventas : ""
    puntos_venta ||--o{ ventas : "numeración"
    ventas ||--o{ venta_lineas : ""
    presentaciones ||--o{ venta_lineas : ""
    lotes |o--o{ venta_lineas : ""
    ventas ||--o{ pagos_venta : ""
    ventas ||--o{ devoluciones_venta : ""
    pedidos |o--o{ ventas : ""
    cotizaciones |o--o{ pedidos : ""
    pedidos |o--o{ servicios : "entrega logística"
    cajas ||--o{ turnos_caja : ""
    turnos_caja ||--o{ movimientos_caja : ""
    ventas |o--o| cuentas_por_cobrar : ""
    servicios |o--o| cuentas_por_cobrar : ""
    cuentas_por_cobrar ||--o{ abonos_cxc : ""
    compras |o--o| cuentas_por_pagar : ""
    cuentas_por_pagar ||--o{ abonos_cxp : ""
    bancos ||--o{ cuentas_bancarias : ""
    cuentas_bancarias ||--o{ movimientos_bancarios : ""
    catalogo_cuentas |o--o{ catalogo_cuentas : "padre"
    periodos_contables ||--o{ partidas : ""
    partidas ||--o{ partida_lineas : ""
    catalogo_cuentas ||--o{ partida_lineas : ""
    centros_costo |o--o{ partida_lineas : ""
    ventas ||--o{ documentos_fiscales : ""
    documentos_fiscales ||--o{ dte_transmisiones : ""
    documentos_fiscales ||--o{ dte_eventos : ""
    documentos_fiscales ||--o{ dte_estados_historial : ""
```

### 3.4 Agricultura y asistencia técnica

```mermaid
erDiagram
    clientes ||--o| agricultores : "perfil agrícola"
    agricultores ||--o{ fincas : ""
    municipios ||--o{ fincas : ""
    fincas ||--o{ parcelas : ""
    cultivos ||--o{ variedades : ""
    parcelas ||--o{ ciclos_cultivo : ""
    variedades ||--o{ ciclos_cultivo : ""
    temporadas ||--o{ ciclos_cultivo : ""
    ciclos_cultivo ||--o{ actividades_agricolas : ""
    agricultores ||--o{ visitas_tecnicas : ""
    usuarios ||--o{ visitas_tecnicas : "técnico"
    parcelas |o--o{ visitas_tecnicas : ""
    visitas_tecnicas ||--o{ diagnosticos : ""
    plagas |o--o{ diagnosticos : ""
    enfermedades |o--o{ diagnosticos : ""
    diagnosticos ||--o{ recomendaciones : ""
    productos |o--o{ recomendaciones : ""
    ingredientes_activos |o--o{ recomendaciones : ""
    ciclos_cultivo ||--o{ aplicaciones : ""
    productos ||--o{ aplicaciones : ""
    lotes |o--o{ aplicaciones : ""
    recomendaciones |o--o{ aplicaciones : ""

    recomendaciones {
        decimal dosis "Factor, registrada por el técnico"
        int unidad_dosis_id FK
        int unidad_area_id FK
        int periodo_carencia_dias
    }
    parcelas {
        decimal superficie "Superficie"
        int unidad_id FK
    }
```
