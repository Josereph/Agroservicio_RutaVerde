# Diseño de la base de datos — Fase 2

Documento rector del modelo de datos del ERP. Complementos:

| Documento | Contenido |
|---|---|
| [ENTITY_RELATIONSHIP_MODEL.md](ENTITY_RELATIONSHIP_MODEL.md) | Diagramas entidad-relación (implementado y diseñado) y cardinalidades |
| [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | Cada tabla implementada: columnas, tipos, PK, FK, índices, CHECK (generado de los modelos) |
| [DATA_INTEGRITY.md](DATA_INTEGRITY.md) | Precisión numérica, redondeo, unidades, restricciones, reglas de borrado, kardex, transacciones |
| [DATABASE_MIGRATIONS.md](DATABASE_MIGRATIONS.md) | Revisiones, transformación de datos, procedimiento y verificación |
| [MULTITENANT_DATA_MODEL.md](MULTITENANT_DATA_MODEL.md) | Alcance de cada tabla (global / empresa / sucursal) y garantías entre empresas |
| [OFFLINE_DATA_MODEL.md](OFFLINE_DATA_MODEL.md) | Identidad global, versionado, bandeja de salida, idempotencia, conflictos |
| ADR [0011](adr/0011-identificadores-y-versionado.md)–[0015](adr/0015-alcance-de-tablas-multiempresa.md) | Decisiones de esta fase |

**Estado honesto.** La Fase 2 implementa los **fundamentos** (identidad, versionado, precisión, restricciones,
unidades de medida, bandeja de salida, idempotencia) sobre las 24 tablas existentes y crea 4 tablas nuevas.
Los dominios comerciales, fiscales y agrícolas quedan **diseñados** (§5), no implementados: cada uno se
crea en su fase, con su migración y sus pruebas. Multiempresa funcional es la **Fase 3**.

---

## 1. Diagnóstico de la base anterior (revisión `83136e2cd7a5`)

### 1.1 Inventario

24 tablas, todas con PK entera autoincremental. Sin datos reales en el repositorio (solo bases de prueba); el
script MySQL antiguo (`Base de datos.txt`, conservado en la raíz) solo aporta catálogos que ya carga `app/services/inicializacion.py`.

| Grupo | Tablas | Tipo |
|---|---|---|
| Catálogos | `departamentos`, `municipios`, `tipos_vehiculo`, `tipos_servicio`, `niveles_fragilidad`, `roles` | Catálogo |
| Maestros | `clientes`, `ubicaciones`, `vehiculos`, `conductores`, `usuarios`, `inventario_items` | Maestro |
| Transaccionales | `servicios`, `servicio_eventos`, `incidencias`, `mantenimientos`, `mantenimiento_repuestos`, `inventario_movimientos`, `cobros`, `gastos`, `archivos` | Transacción / historial |
| Sistema | `configuracion`, `alertas`, `auditoria` | Técnicas |

### 1.2 Hallazgos

| # | Hallazgo | Riesgo | Resolución |
|---|---|---|---|
| H-1 | Los valores permitidos (estados, tipos, categorías) solo existían en diccionarios Python | Datos inválidos por SQL directo, importadores o sincronización | **Resuelto:** 22 `CHECK` de valores permitidos generados desde esos mismos diccionarios (`valores_permitidos`) |
| H-2 | Sin identidad estable entre instalaciones (`id` local) | Imposible sincronizar o consolidar sin colisiones | **Resuelto:** `uuid` v7 en 21 tablas (ADR-0011) |
| H-3 | Sin control de concurrencia en ediciones | Última escritura silenciosa pierde cambios | **Resuelto:** `version` + bloqueo optimista en 16 tablas maestras/documentos; error 409 legible |
| H-4 | Reglas numéricas solo en servicios (kilometraje, capacidad, costos, cantidades) | Valores negativos o cero por otras vías | **Resuelto:** 16 `CHECK` de rango y coherencia; kardex con signo coherente con su tipo |
| H-5 | `servicios.origen_id` podía ser igual a `destino_id` | Servicio sin recorrido | **Resuelto:** `ck_servicios_origen_distinto_destino` |
| H-6 | No existía catálogo de unidades de medida (`inventario_items.unidad` es texto libre) | Conversiones imposibles; productos agrícolas lo exigen | **Parcial:** catálogo `unidades_medida` con conversión exacta; enlace del artículo en la fase de Productos |
| H-7 | Restaurar un respaldo de esquema anterior dejaba la base sin migrar; uno de esquema más nuevo la rompía | Pérdida de servicio tras restaurar | **Resuelto:** restauración migra hacia adelante y rechaza revisiones desconocidas |
| H-8 | `archivos` y `alertas` referencian entidades de forma polimórfica (`entidad_tipo`, `entidad_id`) sin FK | Huérfanos posibles | **Aceptado y acotado:** `CHECK` sobre `entidad_tipo`; borrado físico de entidades prohibido (§4.5), por lo que no se generan huérfanos |
| H-9 | `clientes` guarda dirección y municipio propios, además de `ubicaciones` | Duplicación parcial | **Conservado:** es la dirección fiscal; `ubicaciones` son puntos operativos. Se separará en CRM |
| H-10 | `inventario_items.stock_actual` es un saldo almacenado junto al kardex | Divergencia posible | **Controlado:** saldo y movimiento en la misma transacción con actualización condicional; `stock_resultante` permite auditar (DATA_INTEGRITY §6) |
| H-11 | `cobros` y `gastos` son caja operativa de logística, no tesorería completa | Mezcla de dominios cuando llegue CxC | **Conservado;** migrarán a tesorería/CxC (§5.8) |
| H-12 | Únicos globales (`clientes.documento`, `vehiculos.placa`, `servicios.codigo`…) | En plataforma compartida, dos empresas no podrían tener el mismo cliente | **Diseñado:** pasan a `UNIQUE(empresa_id, …)` en la Fase 3 ([MULTITENANT_DATA_MODEL.md](MULTITENANT_DATA_MODEL.md) §4) |
| H-13 | `configuracion` tiene PK natural `clave` | No admite valores por empresa | **Diseñado:** PK `(empresa_id, clave)` en la Fase 3 |
| H-14 | Ninguna FK con `CASCADE`; borrado de padres con historial impedido por FK | — (correcto) | **Verificado por prueba** `test_sin_eliminaciones_en_cascada_sobre_historial` |
| H-15 | Sin `FLOAT`: importes y cantidades ya eran enteros escalados | — (correcto) | **Verificado por prueba** `test_sin_punto_flotante_y_dinero_exacto` y ampliado con nuevas escalas |

### 1.3 Clasificación de entidades existentes

| Entidad | Decisión | Motivo |
|---|---|---|
| `departamentos`, `municipios` | **Conservar** | Catálogo oficial global; sin cambios |
| `configuracion` | **Modificar** (Fase 3) | PK `(empresa_id, clave)` |
| `usuarios`, `roles` | **Modificar** (hecho: uuid, versión, CHECK) | Fase 3: membresía usuario↔empresa/sucursal; roles por empresa |
| `auditoria` | **Modificar** (hecho: uuid) | Solo inserción; añadirá `empresa_id` |
| `clientes` | **Modificar** (hecho) → **Dividir** (CRM) | Contactos y direcciones múltiples; segmentación; crédito pasa a CxC |
| `ubicaciones` | **Modificar** (hecho) | Base de las direcciones de cliente/finca |
| `tipos_vehiculo`, `vehiculos`, `conductores` | **Modificar** (hecho) | Logística; `conductores` podrá enlazar a empleados (RR. HH.) |
| `tipos_servicio`, `niveles_fragilidad`, `servicios`, `servicio_eventos` | **Modificar** (hecho) | Logística recuperada intacta; enlace futuro a pedidos de venta |
| `incidencias`, `mantenimientos`, `mantenimiento_repuestos` | **Modificar** (hecho) | Logística |
| `inventario_items`, `inventario_movimientos` | **Modificar** (hecho) → **Reemplazar** gradualmente | El inventario comercial (§5.4) generaliza este kardex con bodegas, lotes y unidades; los repuestos de flota pasarán a ser productos de tipo «repuesto» con migración de datos |
| `archivos` | **Modificar** (hecho) | Evidencias de cualquier dominio |
| `cobros` | **Modificar** (hecho) → **Fusionar** con CxC/tesorería | Ver §5.8 |
| `gastos` | **Modificar** (hecho) → **Fusionar** con CxP/tesorería | Ver §5.8 |
| `alertas` | **Conservar** (CHECK añadidos) | Derivadas localmente; no se sincronizan |
| `unidades_medida`, `instalacion`, `eventos_salida`, `claves_idempotencia` | **Crear** (hecho) | Fundamentos |
| Dominios de §5 | **Crear posteriormente** | Cada uno en su fase |

No se eliminó ningún modelo, columna ni dato.

---

## 2. Modelo implementado en esta fase

28 tablas (24 + 4 nuevas). Se resumen por dominio; el detalle está en [DATA_DICTIONARY.md](DATA_DICTIONARY.md)
y la declaración ejecutable en `app/arquitectura.py → TABLAS` (dominio, alcance, sincronizable, versionada,
cabecera), que las pruebas de `tests/architecture/test_modelo_datos.py` contrastan con los modelos.

| Tabla nueva | Propósito |
|---|---|
| `unidades_medida` | Catálogo global de unidades (masa, volumen, superficie, longitud, conteo) con factor exacto a la unidad base |
| `instalacion` | Una sola fila: identidad (`uuid`) de esta instalación, origen de sus eventos |
| `eventos_salida` | Bandeja de salida transaccional para sincronización futura |
| `claves_idempotencia` | Operaciones ya ejecutadas, para que un reintento no duplique |

| Cambio en tablas existentes | Tablas |
|---|---|
| `uuid` v7 único y obligatorio | 20 (todas las sincronizables existentes) |
| `version` con bloqueo optimista | 16 (maestros y documentos editables) |
| `CHECK` de dominio y de rango | 17 tablas, 38 restricciones (22 de valores permitidos, 16 de rango/coherencia); 6 más en las tablas nuevas; 51 en total |
| Índice `ix_servicios_programacion` | `servicios (vehiculo_id, fecha_programada_inicio)` para detectar choques de agenda |

---

## 3. Estándares obligatorios para toda tabla nueva

### 3.1 Identificadores (ADR-0011)

| Identificador | Uso | Regla |
|---|---|---|
| `id` INTEGER | PK local, FK, URL internas | Siempre. Nunca viaja entre instalaciones |
| `uuid` CHAR(36) v7 | Identidad global | Solo en tablas **sincronizables** (`TABLAS[…].sincronizable`). No en catálogos oficiales, tablas técnicas locales ni derivadas. No se usa como FK |
| Código comercial | Visible al usuario (`SRV-…`, SKU, número de documento) | Único por empresa (y por sucursal/terminal en documentos), nunca reutilizado |
| Código oficial | Catálogos de Hacienda/MAG (departamento, municipio, actividad económica) | Clave natural `codigo`, global |
| Identificadores fiscales | Código de generación DTE, número de control, sello | Columnas propias del documento fiscal; jamás se generan como `uuid` del registro |

### 3.2 Fechas y horas (ADR-0012)

- `DateTime` sin zona, en **hora local de El Salvador** (UTC−6, sin horario de verano), generado con
  `app.utils.fechas.ahora()` (segundos, sin microsegundos). `Date` para fechas de calendario (vencimientos,
  fecha contable).
- `creado_en` / `actualizado_en` (`MarcasTiempo`) son técnicas; los hechos del negocio llevan su propia fecha
  (`fecha`, `fecha_programada_inicio`, `fecha_emision`…), que puede diferir de la de registro.
- En la bandeja de salida, `ocurrido_en` es local y el evento lleva `instalacion_uuid`; el central normaliza.
  Documentos DTE guardan fecha y hora de emisión **tal como se transmitieron** (formato que exija la normativa
  vigente, a validar en la fase fiscal).

### 3.3 Números (ADR-0013)

Prohibido `FLOAT`/`REAL`. Tipos de `app/utils/tipos.py` (entero escalado, exacto en SQLite y PostgreSQL):

| Tipo | Escala | Uso |
|---|---|---|
| `Dinero()` | 2 | Importes, saldos, totales |
| `PrecioUnitario()` | 4 | Precio y costo unitario (evita error acumulado en totales) |
| `Cantidad()` | 3 | Existencias, cantidades de documentos, kg, m³ |
| `Superficie()` | 4 | Hectáreas, manzanas, m² de parcelas |
| `Porcentaje()` | 4 | Impuestos, descuentos, comisiones (13.0000) |
| `Factor()` | 9 | Factores de conversión de unidades, dosis por área |

Redondeo **ROUND_HALF_UP** una sola vez al final del cálculo; reglas fiscales de redondeo por línea o por
documento se fijarán con la especificación DTE vigente. Detalle en [DATA_INTEGRITY.md](DATA_INTEGRITY.md).

### 3.4 Integridad

- FK declaradas siempre; **sin `ON DELETE CASCADE`**. `SET NULL` solo para referencias opcionales técnicas
  (p. ej. `claves_idempotencia.usuario_id`). Lo demás impide el borrado.
- Los registros con historia **no se borran**: se desactivan (`activo`) o se anulan/compensan con motivo.
- Todo enumerado lleva `CHECK` generado con `valores_permitidos()` desde el diccionario del modelo.
- Rangos: importes ≥ 0, cantidades > 0 (o con signo coherente en kardex), factores > 0.
- Índices en toda FK usada para filtrar, y compuestos para las consultas frecuentes.
- Nombres de restricciones por convención (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`) desde `app/extensions.py`.

### 3.5 Columnas comunes

| Mezcla (`app/models/base.py`) | Columnas | Cuándo |
|---|---|---|
| `MarcasTiempo` | `creado_en`, `actualizado_en` | Toda tabla de negocio |
| `IdentidadGlobal` | `uuid` | Tablas sincronizables |
| `Versionado` | `version` (`version_id_col`) | Maestros y documentos que se editan |
| (Fase 3) `PorEmpresa` / `PorSucursal` | `empresa_id`, `sucursal_id` | Según alcance de [MULTITENANT_DATA_MODEL.md](MULTITENANT_DATA_MODEL.md) |

Tablas de solo inserción (kardex, eventos, auditoría) **no** llevan `version`: no se editan.

---

## 4. Reglas transversales

1. **Una operación = una transacción** (`unidad_de_trabajo`, ADR-0004). Si falla cualquier paso no queda nada:
   ni el documento, ni el movimiento, ni el evento de salida, ni la clave de idempotencia (probado).
2. **Valores históricos se copian** al documento: precio, costo, impuesto, nombre del cliente y del producto
   en el momento de la venta. Cambiar el catálogo no altera documentos emitidos.
3. **Saldos derivados**: existencias y saldos de cuentas se derivan de movimientos; si se almacenan (por
   rendimiento) se actualizan en la misma transacción que el movimiento y se pueden recalcular.
4. **Documentos con estado**: borrador → emitido → anulado; nunca se edita un documento emitido.
5. **Fiscal**: un documento generado localmente **no** se considera autorizado hasta recibir el sello de
   Hacienda; el estado lo refleja (§5.9).

---

## 5. Diseño de los dominios futuros

Diseño lógico (entidades, claves, cardinalidades y alcance). Los nombres son definitivos salvo cambio
justificado en su fase; columnas detalladas se fijarán al implementarlos. Diagramas en
[ENTITY_RELATIONSHIP_MODEL.md](ENTITY_RELATIONSHIP_MODEL.md) §3. Todos siguen §3.

### 5.1 Administración y estructura empresarial (Fase 3)

| Entidad | Alcance | Claves y reglas |
|---|---|---|
| `empresas` | global | `uuid`; NIT y NRC únicos; nombre comercial y razón social; actividad económica (catálogo oficial); moneda |
| `sucursales` | empresa | `UNIQUE(empresa_id, codigo)`; código de establecimiento asignado por Hacienda (para DTE) |
| `puntos_venta` (terminales) | sucursal | `UNIQUE(sucursal_id, codigo)`; código de punto de venta de Hacienda; base de la numeración por terminal |
| `usuarios_empresas` | empresa | (usuario, empresa, rol); `UNIQUE(usuario_id, empresa_id)` |
| `usuarios_sucursales` | sucursal | sucursales permitidas por membresía |
| `roles`, `configuracion` | empresa | Añaden `empresa_id`; configuración con PK `(empresa_id, clave)` |
| `secuencias_documento` | sucursal | (punto_venta, tipo_documento, serie) → último número; actualización condicional en la transacción del documento |

### 5.2 Clientes y CRM

`clientes` (empresa) se conserva como entidad central. Se agregan: `cliente_contactos` (1:N),
`cliente_direcciones` (1:N, reutiliza municipios), `segmentos_cliente` (catálogo empresa) y datos fiscales
para DTE (tipo de documento de identificación, actividad económica, NRC). Un **agricultor** (§5.10) es un cliente
con perfil agrícola (1:0..1), no una tabla duplicada. Crédito (límite, plazo) vive en CxC, no en el cliente.

### 5.3 Proveedores

`proveedores` (empresa): `uuid`, documento `UNIQUE(empresa_id, documento)`, NRC, condiciones de pago;
`proveedor_contactos` (1:N); `proveedor_productos` (N:M con código del proveedor y último costo).

### 5.4 Catálogo de productos

| Entidad | Alcance | Reglas |
|---|---|---|
| `categorias_producto` | empresa | Árbol (`padre_id`), `UNIQUE(empresa_id, codigo)` |
| `marcas` | empresa | |
| `tipos_producto_agricola` | global | Catálogo: fertilizante, insecticida, fungicida, herbicida, semilla, veterinario, herramienta, repuesto, servicio… |
| `productos` | empresa | `uuid`, `version`, SKU `UNIQUE(empresa_id, sku)`, unidad base (FK `unidades_medida`), tipo, `controla_lote`, `controla_vencimiento`, `es_servicio`, impuesto aplicable |
| `presentaciones` | heredada (producto) | Saco 50 kg, litro, galón…: unidad (FK), **factor a unidad base** (`Factor`), precio por presentación |
| `codigos_barra` | heredada | `UNIQUE(empresa_id, codigo)`; un código apunta a una presentación |
| `listas_precio`, `precios` | empresa | Precio por presentación y lista con vigencia; el documento copia el precio usado |
| `ingredientes_activos` | global | Catálogo técnico (nombre, grupo químico) |
| `producto_ingredientes` | heredada | Concentración (`Porcentaje` o g/l con `Factor`) |

**Conversión:** la de magnitud física usa `unidades_medida` (implementado, `app/services/unidades.py`);
la de empaque usa `presentaciones.factor`. Nunca se mezclan magnitudes distintas (masa ↔ volumen requiere
densidad declarada por producto; no se asume).

### 5.5 Inventario (reglas estrictas)

| Entidad | Alcance | Reglas |
|---|---|---|
| `bodegas` | sucursal | `UNIQUE(sucursal_id, codigo)`; una bodega pertenece a una sucursal |
| `lotes` | empresa | (producto, número de lote) único por empresa; fecha de fabricación y **vencimiento** |
| `movimientos_inventario` | sucursal | **Solo inserción.** producto, lote (si aplica), bodega origen y/o destino, cantidad en unidad base (`Cantidad` > 0), unidad y cantidad originales, tipo (entrada, salida, transferencia, ajuste, devolución, consumo), documento origen (`documento_tipo`, `documento_uuid`), usuario, fecha, motivo, costo unitario (`PrecioUnitario`) |
| `existencias` | sucursal | Saldo (producto, lote, bodega); `UNIQUE` sobre la terna; `CHECK cantidad >= 0`; se actualiza **solo** en la transacción del movimiento con actualización condicional (`cantidad + delta >= 0`). Recalculable desde movimientos |
| `reservas` | sucursal | Cantidad comprometida por pedido; disponible = existencia − reservas |
| `conteos`, `conteo_lineas` | sucursal | Conteo físico; el ajuste genera movimientos, nunca edita saldos |
| `costos_producto` | empresa | Costo promedio ponderado por producto (método a confirmar; PEPS si se exige por lote) |

Consistencia: una transferencia es **un** documento con dos movimientos (salida de origen, entrada en destino)
en la misma transacción; si una falla, no queda ninguna. El kardex actual de flota ya aplica este esquema
(saldo condicional + `stock_resultante`) y servirá de referencia.

### 5.6 Compras

`ordenes_compra` + líneas → `recepciones` + líneas (generan movimientos de entrada con lote y costo) →
`compras` (documento del proveedor, crea CxP). Devoluciones a proveedor generan salida. Precios y costos se
copian en las líneas.

### 5.7 Ventas y punto de venta

`cotizaciones`, `pedidos`, `ventas` (cabecera: número por punto de venta, cliente, condiciones, totales
copiados) + `venta_lineas` (producto, presentación, lote, cantidad, precio, descuento, impuesto, costo
**copiados**); `pagos_venta` (forma de pago); `devoluciones_venta`. Caja: `cajas`, `turnos_caja`
(apertura, cierre, arqueo), `movimientos_caja`. Una venta confirmada genera: movimientos de inventario,
movimientos de caja o CxC, documento fiscal pendiente y evento de salida — todo en una transacción.

### 5.8 Finanzas y contabilidad

| Entidad | Notas |
|---|---|
| `cuentas_por_cobrar` + `abonos_cxc` | Documento origen (venta, servicio logístico); saldo derivado de abonos. `cobros` actual migra a abonos |
| `cuentas_por_pagar` + `abonos_cxp` | Origen compra o gasto. `gastos` actual migra a CxP/gasto pagado |
| `bancos`, `cuentas_bancarias`, `movimientos_bancarios` | Conciliación |
| `centros_costo` | empresa; dimensión en líneas de partida |
| `catalogo_cuentas` | empresa; árbol, cuenta de detalle vs. mayor |
| `periodos_contables` | empresa; abierto/cerrado; cerrado impide registrar |
| `partidas` + `partida_lineas` | Solo inserción; `CHECK` debe XOR haber; suma de debe = suma de haber validada en el servicio y en prueba; origen (documento) trazable |

### 5.9 DTE El Salvador (bloqueado por documentación oficial)

Estructura de **almacenamiento** prevista, sin afirmar cumplimiento normativo:

| Entidad | Contenido |
|---|---|
| `documentos_fiscales` | Documento comercial origen (venta, nota), tipo DTE, versión del esquema, código de generación, número de control, fecha/hora de emisión, ambiente, **estado** |
| `dte_transmisiones` | Cada intento: JSON firmado enviado, respuesta íntegra, código y mensaje, sello de recepción, fecha |
| `dte_eventos` | Invalidación, contingencia, con su JSON y respuesta |
| `dte_estados_historial` | Cambios de estado con usuario y fecha |

Estados mínimos: `generado` → `firmado` → `pendiente_transmision` → `transmitido` → `procesado` (con sello) /
`rechazado`; `en_contingencia`; `invalidado`. **Solo `procesado` con sello equivale a autorizado.** Formatos,
catálogos y validaciones se tomarán de la documentación técnica vigente del Ministerio de Hacienda en la fase
fiscal; ninguna estructura de JSON se inventa aquí.

### 5.10 Agricultura

| Entidad | Alcance | Cardinalidad |
|---|---|---|
| `agricultores` | empresa | 1:0..1 con `clientes` |
| `fincas` | empresa | agricultor 1:N; municipio; superficie (`Superficie`), unidad (FK `unidades_medida`); coordenadas opcionales |
| `parcelas` | heredada (finca) | finca 1:N; superficie; Σ parcelas ≤ finca (validado en servicio) |
| `cultivos`, `variedades` | global | cultivo 1:N variedades |
| `temporadas` | empresa | p. ej. «Primera 2027», «Postrera 2027», con fechas |
| `ciclos_cultivo` | empresa | parcela + variedad + temporada; siembra, cosecha estimada/real, rendimiento |
| `actividades_agricolas` | heredada (ciclo) | siembra, fertilización, riego, cosecha…; fecha, responsable, insumos |

### 5.11 Asistencia técnica y aplicaciones

| Entidad | Notas |
|---|---|
| `visitas_tecnicas` | técnico (usuario), agricultor, finca/parcela, fecha, observaciones; evidencias en `archivos` |
| `plagas`, `enfermedades` | catálogos globales |
| `diagnosticos` | visita 1:N; plaga/enfermedad, severidad, área afectada (`Superficie`) |
| `recomendaciones` | diagnóstico 1:N; producto, ingrediente activo, **dosis por área** (cantidad + unidad + unidad de área, `Factor`), intervalo, período de carencia |
| `aplicaciones` | ciclo/parcela, producto, lote, dosis real, área aplicada, fecha, responsable; puede consumir inventario |

**Regla de seguridad:** el sistema **no calcula ni sugiere dosis automáticamente** sin información técnica
validada (etiqueta registrada del producto). Solo registra lo que el técnico indica y convierte unidades.

### 5.12 Logística (existente)

Se conserva íntegra (servicios, eventos, flota, incidencias, mantenimiento). Enlaces futuros: `servicios`
con pedido/venta (N:0..1), conductores con empleados (RR. HH.), repuestos con productos.

---

## 6. Dependencias entre dominios (orden de creación)

```
administración(empresas, sucursales) → productos(unidades*) → inventario → compras → ventas/POS → CxC/CxP → contabilidad
                                   ↘ clientes/CRM ↗          ↘ agricultura → asistencia técnica / aplicaciones
ventas → DTE (bloqueado)       logística (existente) ← ventas (pedidos)        (* ya implementado)
```

Coincide con `app/arquitectura.py` (dependencias declaradas y verificadas acíclicas).

## 7. Decisiones pendientes del responsable

1. Factor de la **manzana**: se usa 6 987.37 m² (vara de 0.8359 m, convención usual en El Salvador) marcado
   como **inexacto**; confirmar el valor que usan los clientes. Igual para la vara cuadrada.
2. Método de costeo del inventario comercial (promedio ponderado vs. PEPS por lote).
3. Redondeo fiscal (por línea o por documento) — se fijará con la documentación DTE vigente.
4. Si existen datos reales en la base MySQL antigua que deban importarse (P-02).
