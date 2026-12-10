# Changelog

## [Sin publicar] — Menú lateral (rama `ERP_Desarrollo`)

### Corregido
- El menú lateral conserva su desplazamiento al cambiar de página: elegir una de las últimas opciones ya no lo
  devuelve al inicio. Sin posición guardada, muestra la opción activa.

## [Sin publicar] — Conteo físico de inventario (rama `ERP_Desarrollo`)

### Agregado
- **Conteo físico** por bodega, completo o por categoría (Existencias → Conteos físicos):
  - Al iniciar se guarda lo que el sistema tiene de cada producto y lote. Un solo conteo en curso por bodega.
  - Hoja de conteo para imprimir, sin las cantidades del sistema.
  - Captura que se puede guardar a medias, con la diferencia y su valor al costo.
  - Al aplicar, cada diferencia se suma a la existencia actual (movimientos de ajuste con documento `conteo`):
    lo vendido o comprado mientras se contaba no se pierde. Las líneas sin contar exigen confirmación y quedan
    igual. Si un faltante ya no cabe en la existencia actual, no se aplica nada.
  - Cancelación con motivo. Usa el permiso `existencias.ajustar`; migración `b952e003fa73`.
- El botón que envía un formulario puede pedir su propia confirmación (`data-confirmar`).

## [Sin publicar] — Precios mayoristas, descuentos y precios especiales (rama `ERP_Desarrollo`)

### Agregado
- **Precio mayorista** por presentación, con cantidad mínima opcional (`mayoreo_desde`). Lo paga el cliente
  marcado como mayorista siempre, o cualquier cliente que llegue a la cantidad mínima en la línea.
- **Descuento general del cliente** (porcentaje), aplicado solo sobre el precio normal o mayorista.
- **Precios especiales** por cliente y presentación, desde la ficha del cliente. Tienen prioridad y no reciben
  el descuento general.
- **Punto de venta**: búsqueda de clientes registrados; el carrito se cotiza en el servidor con las condiciones
  del cliente y muestra la tarifa de cada línea. La venta recalcula los precios al registrarse, sin depender del
  navegador, y guarda la tarifa aplicada en cada línea (`venta_lineas.tarifa`).
- Permiso `clientes.precios`, que la migración `2f58a4439d90` concede a los roles Administrador y Supervisor.
- Importación del catálogo: columnas opcionales `precio_mayoreo` y `mayoreo_desde`.

### Cambiado
- El descuento de una línea de venta suma el descuento del cliente y el manual. El manual sigue exigiendo
  permiso; el del cliente no.
- Actualizar precios por importación conserva el precio mayorista existente si las columnas vienen vacías.

## [Sin publicar] — Devoluciones de clientes (rama `ERP_Desarrollo`)

### Agregado
- **Devoluciones** desde el detalle de la venta, parciales o totales, **haya o no caja abierta**. Las registra el
  vendedor (rol Cajero) o el administrador: permiso `ventas.devolver`, que la migración `c93c6ba5ecbd` concede a
  los roles existentes.
  - El reintegro es proporcional a lo cobrado en cada línea, con sus descuentos. El último saldo de una línea se
    reintegra exacto.
  - Formas de reintegro: efectivo, reverso a tarjeta o transferencia. El efectivo sale de la caja de quien la
    registra si tiene su turno abierto (cuenta en el arqueo); si no, queda como entregado fuera de caja.
  - Lo que reingresa vuelve a la existencia, a su lote y con el costo de la venta (movimiento `devolucion_venta`).
    Lo marcado como dañado no reingresa.
  - Comprobante de 80 mm con espacio para la firma del cliente, y lista Ventas → Devoluciones.
- El panel, el reporte por producto y el arqueo de caja descuentan las devoluciones.

### Cambiado
- Una venta con devoluciones ya no se puede anular.

## [Sin publicar] — H9: producción comercial, versión 1.0.0 (rama `ERP_Desarrollo`)

### Agregado
- **Instalación con doble clic**:
  - `INSTALAR.bat` pide permiso de administrador e instala todo. Sin permiso, instala igual pero sin firewall.
  - `DESINSTALAR.bat` pregunta si conservar los datos (recomendado) o borrar todo. Borrar todo exige escribir
    `BORRAR`, deja un respaldo final en el escritorio y elimina la carpeta. Si el respaldo falla, no borra nada.
- Durante las pruebas técnicas «Borrar todo» está desactivado (`$PermitirBorrarTodo = $false`): `DESINSTALAR.bat`
  solo quita la instalación y conserva el programa y los datos.
- **Instalador para Windows** (`instalador/`, PowerShell 5.1):
  - `instalar.ps1`: detecta o instala Python, crea el entorno, instala dependencias (también sin internet
    desde `paquetes/`), crea `.env` y la base, abre el firewall solo en red privada, configura el arranque
    automático, crea accesos al sistema y al punto de venta e inicia el servidor;
  - `iniciar.ps1`, `detener.ps1`, `diagnostico.ps1`, `desinstalar.ps1` (no borra datos);
  - `actualizar.ps1 -Instalacion`: detiene, respalda, reemplaza el programa, migra y reinicia, sin tocar
    `instance\`, `.env` ni `.venv\`.
- `scripts/empaquetar.py`: genera `dist/AgroservicioRutaVerde-<versión>[-sin-internet].zip` con su SHA-256,
  sin datos, secretos, entornos ni pruebas.
- `flask rv diagnostico`: versión, base, esquema (al día o pendiente; sale con error si faltan migraciones),
  integridad, último respaldo, espacio libre y dirección de escucha.
- Número de versión (`app/version.py`, 1.0.0) visible en el menú del usuario.
- Servidor sin consola (`pythonw`): el registro va a `instance/logs/servidor.log`.
- **Importación de clientes** desde CSV de Excel con revisión previa:
  - encabezados flexibles («Razón social», «DUI/NIT», «Celular», «E-mail»…);
  - municipio sin importar tildes;
  - se omiten los clientes que ya existen;
  - si hay un error no se guarda nada.
- `docs/MANUAL.md` (uso por rol) y `docs/INSTALACION.md` (paquete, instalación, red, actualización,
  problemas frecuentes).

### Corregido
- Menú lateral ilegible en pantallas grandes: Bootstrap 5.3 vuelve transparente `.offcanvas-lg` y el texto
  claro quedaba sobre el fondo de la página (contraste 1.2:1). Ahora tiene fondo verde propio y títulos y enlace
  activo con más contraste (≥ 5.3:1).

### Cambiado
- La lectura de CSV es común a productos y clientes (`app/utils/hoja.py`).
- Un cliente con ventas tiene historial: se desactiva en lugar de eliminarse.
- `docs/PILOTO.md`: la carpeta de respaldos es `instance/backups`.

## [Sin publicar] — H6: entregas de ventas (rama `ERP_Desarrollo`)

### Agregado
- La entrega a domicilio de una venta se registra como un **servicio de la logística** existente:
  vehículo, conductor, estados, seguimiento, evidencias e incidencias. Enlace `servicios.venta_id`
  (migración `346403bce7c8`).
- Pantalla *Programar entrega* desde la venta o desde el aviso tras cobrar en el punto de venta.
  - Cliente: el de la venta, uno existente o uno nuevo.
  - Dirección: una guardada del cliente o una nueva.
  - También se indican fecha, duración, prioridad, cargo e indicaciones.
- La descripción de la carga, los bultos y el peso en kg (productos medidos en masa) se calculan con la venta.
- El punto de despacho se crea con el municipio y la dirección de la sucursal y sigue sus cambios.
- Lista *Entregas* (menú Comercial) y entregas pendientes en el panel. El servicio muestra su venta y la venta
  muestra su entrega.
- Anular una venta cancela su entrega si no ha salido; si ya salió o se entregó, la anulación se rechaza.
- Permiso `entregas.programar` (Cajero, Supervisor y Administrador; la migración lo concede a los roles
  existentes).
- Prueba de migración de toda la cadena H1–H6 sobre una base con datos de la versión original.

## [Sin publicar] — H5: preparación del piloto (rama `ERP_Desarrollo`)

### Agregado
- Panel comercial:
  - vendido hoy y en el mes, ticket promedio, ganancia y margen (solo para quien ve costos);
  - lo más vendido del día, formas de pago, cajas abiertas y alertas de inventario.
- El cajero ve su turno en el panel, pero no los totales de la tienda.
- La sección de logística del panel solo aparece con `servicios.ver`.
- Reporte *Ventas por producto*: cantidad, importe con y sin IVA, costo, ganancia y margen. Se puede descargar
  como CSV para Excel.
- Importación desde CSV (Excel en español: `;` o `,`, UTF-8 o Windows-1252):
  - catálogo, presentaciones, precios, existencia inicial con lote y vencimiento, y mínimos;
  - revisión sin guardar;
  - todo o nada, con errores por número de fila;
  - plantilla descargable;
  - sirve también para actualizar precios en lote.
- Parámetro «Mensaje al pie del ticket».
- Guía [docs/PILOTO.md](docs/PILOTO.md): servidor en la red local, configuración, importación, impresora
  térmica, el día de trabajo, respaldos y qué observar.

## [Sin publicar] — H4: punto de venta y caja (rama `ERP_Desarrollo`)

### Agregado
- Tablas `turnos_caja`, `movimientos_caja`, `ventas`, `venta_lineas`, `venta_pagos` (migración `be6b77974db3`).
  La migración también crea el rol «Cajero» y concede los permisos de H2–H4 a los roles existentes.
- Punto de venta: búsqueda por lector de código de barras o por nombre, con la existencia vendible de la bodega
  de la caja. Atajos F2 y F9, carrito que sobrevive a una recarga y cambio calculado.
- Solo ventas de contado (efectivo, tarjeta, transferencia o combinados). Los descuentos requieren
  `ventas.descontar`. Correlativo por caja (`C1-000001`). Una venta repetida por doble clic o reintento no se
  duplica: se usa la clave de idempotencia.
- La venta copia precio, impuesto y costo. Descuenta existencias por FEFO sin lotes vencidos. El IVA incluido
  se desglosa por documento.
- Anulación con motivo mientras el turno sigue abierto: la mercadería vuelve al mismo lote y con el mismo costo.
- Caja: apertura con fondo, ingresos y retiros de efectivo, arqueo por denominaciones, y cierre con diferencia
  que exige observación. Incluye historial de turnos y corte imprimible.
- Comprobantes: ticket de 80 mm y hoja carta, con impresión automática desde el punto de venta. Por ahora son
  comprobantes internos, no documentos tributarios: el DTE llega en H8.
- Permisos `ventas.*` y `caja.*`. El menú «Comercial» empieza por Punto de venta, Caja y Ventas.

## [Sin publicar] — H3: inventario comercial y compras (rama `ERP_Desarrollo`)

### Agregado
- Tablas `proveedores`, `lotes`, `existencias`, `movimientos_inventario`, `compras`, `compra_lineas`
  (migración `b8b1099fd4d9`).
- Existencia por producto, bodega y lote en unidad base. Nunca negativa: `CHECK` en la base y `UPDATE`
  condicional en el servicio. Índice único parcial para las filas sin lote.
- Kardex de solo inserción con existencia resultante y costo; costo promedio ponderado por producto.
- Salidas por FEFO; los lotes vencidos no se venden. Inventario inicial, ajustes por conteo con motivo, alertas
  de bajo mínimo y por vencer.
- Módulos web *Existencias* (`existencias.ver` / `existencias.ajustar`) y *Compras*
  (`compras.ver` / `compras.editar` / `compras.anular`) con proveedores.
- Las compras registran el crédito fiscal (IVA 13 %) solo en CCF. La anulación revierte las existencias y el
  costo, y se rechaza si la mercadería ya salió.
- Existencia y costo promedio en el listado y la ficha de productos.

## [Sin publicar] — H2: catálogo de productos (rama `ERP_Desarrollo`)

### Agregado
- Tablas `categorias_producto`, `marcas`, `productos`, `presentaciones` (migración `680da370adce`).
- Existencia controlada en una unidad base por producto; presentaciones con factor exacto, código de barras
  único y precio de venta con IVA incluido; desglose de IVA (13 %) con redondeo único.
- Búsqueda para el punto de venta por código de barras, SKU, nombre o ingrediente activo.
- Módulo web *Productos* (permisos `productos.ver` / `productos.editar`), categorías y marcas.
- El inventario de flota se muestra en el menú como «Repuestos de flota».

## [Sin publicar] — H1: estructura empresarial (rama `ERP_Desarrollo`)

### Agregado
- Tablas `empresas`, `sucursales`, `bodegas`, `puntos_venta` (migración `cfb46d7c3d5b`, crea empresa, casa matriz,
  bodega principal y «Caja 1» a partir de la configuración existente).
- Módulo web *Empresa y cajas* (permiso `empresa.admin`): datos fiscales, sucursales, bodegas y cajas con
  prefijo y correlativo propio.
- ADR-0016: una empresa por instalación.

## [Sin publicar] — Fase 2: diseño y fundamentos de la base de datos (rama `ERP_Fase2_BaseDatos`, 2026-12-09)

### Agregado
- Migración `a7f3c2d91b40` (sin pérdida de datos, con validación previa y `downgrade`).
- `uuid` v7 único e inmutable en 20 tablas existentes (`app/utils/identificadores.py`, mezcla `IdentidadGlobal`).
- `version` con bloqueo optimista en 16 tablas (mezcla `Versionado`); conflicto de edición → 409 con mensaje claro.
- 38 restricciones `CHECK` nuevas (valores permitidos generados desde los diccionarios de los modelos, rangos,
  `origen <> destino`, signo del kardex); índice `ix_servicios_programacion`.
- Tablas `unidades_medida` (20 unidades con conversión exacta, `app/services/unidades.py`), `instalacion`,
  `eventos_salida` (bandeja de salida transaccional) y `claves_idempotencia` (`app/services/sincronizacion.py`).
- Tipos numéricos `PrecioUnitario` (4), `Superficie` (4), `Porcentaje` (4), `Factor` (9).
- Error `OperacionDuplicada`; manejador de `StaleDataError`.
- `TABLAS` en `app/arquitectura.py`: dominio, alcance multiempresa, sincronizable, versionada y cabecera de cada tabla.
- 56 pruebas nuevas (211 en total, 83 % de cobertura).
- Documentación: `DATABASE_DESIGN.md`, `ENTITY_RELATIONSHIP_MODEL.md`, `DATA_DICTIONARY.md`, `DATA_INTEGRITY.md`,
  `DATABASE_MIGRATIONS.md`, `MULTITENANT_DATA_MODEL.md`, `OFFLINE_DATA_MODEL.md`; ADR 0011–0015.

### Cambiado
- `migrations/env.py`: en SQLite desactiva las claves foráneas solo durante la migración y verifica
  `foreign_key_check` al terminar (necesario para recrear tablas con datos).
- Restaurar un respaldo de una revisión anterior lo migra automáticamente; uno de una revisión desconocida
  (más nueva) se rechaza sin tocar datos.
- `inicializar_datos` carga las unidades de medida y la identidad de la instalación.
- Ninguna aserción de las pruebas de las fases 0–1 se modificó.

## [Sin publicar] — Fase 1: arquitectura empresarial (rama `ERP_Fase1_Arquitectura`, 2026-12-09)

### Agregado
- `app/nucleo/`: jerarquía de errores (`ErrorAplicacion`, `ReglaNegocioError`, `RecursoNoEncontrado`,
  `PermisoDenegado`, `ConflictoDatos`, `ServicioNoDisponible`), `ContextoOperacion` (usuario, origen, IP;
  empresa y sucursal reservados), `unidad_de_trabajo()` y manejo centralizado de errores.
- `app/arquitectura.py`: 28 dominios con responsabilidad y dependencias, capas, reglas de importación y
  servicios autorizados a confirmar transacciones.
- `app/modulos/registro.py`: registro único de módulos web y del menú lateral.
- Servicios nuevos `clientes`, `ubicaciones`, `flota`; funciones nuevas `finanzas.registrar_gasto`,
  `inventario.guardar_item`, `mantenimiento.programar`, `incidencias.actualizar_seguimiento`,
  `alertas.gestionar`, `alertas.actualizar_sin_interrumpir`, `configuracion.validar/actualizar`,
  `usuarios.registrar_cierre_sesion`, `usuarios.crear_administrador`, `inicializacion.instalar`,
  `auditoria.registrar_cambios`.
- Configuración por entorno (`RUTAVERDE_ENV`, `.env`, `RUTAVERDE_HTTPS`) y validación al arrancar.
- 111 pruebas nuevas (arquitectura, núcleo, configuración, servicios): 155 en total, 82 % de cobertura.
- Documentación: `ARCHITECTURE.md` (reescrito), `MODULES.md` (28 dominios), `DEPENDENCIES.md`, `DATA_FLOW.md`,
  `OFFLINE_FIRST.md`, `SECURITY_ARCHITECTURE.md`, `docs/adr/` (ADR 0001–0010).

### Cambiado
- Las rutas ya no escriben en la base: delegan en servicios y delimitan la transacción con `unidad_de_trabajo`.
- `mantenimiento.completar` registra el gasto mediante `finanzas.registrar_gasto` (antes creaba `Gasto` directamente).
- La auditoría toma autor, origen e IP del contexto de operación (funciona desde web y consola); los comandos
  `flask rv` quedan auditados con origen «consola».
- `inicializacion.inicializar_datos` ya no confirma por sí misma; `flask rv crear-admin` usa el servicio de usuarios.
- `create_app()` sin argumentos elige la configuración por entorno (producción por defecto); `run.py` también.
- El menú lateral se genera desde el registro de módulos.

### Sin cambios
- Modelo de datos y migraciones (sin revisiones nuevas; `flask db check` sin diferencias), URL, plantillas de
  pantallas, permisos y dependencias de `requirements.txt`.

## [Sin publicar] — Fase 0: recuperación (rama `ERP_Fase0_Recuperacion`, 2026-12-09)

### Agregado
- Capa web modular: 14 blueprints (`auth`, `panel`, `clientes`, `ubicaciones`, `flota`, `servicios`, `archivos`,
  `incidencias`, `mantenimiento`, `inventario`, `finanzas`, `alertas`, `reportes`, `admin`) con formularios validados.
- Autenticación (Flask-Login), instalación inicial, bloqueo por intentos fallidos, cambio obligatorio de contraseña.
- Usuarios, roles editables y permisos por acción validados en el servidor; auditoría filtrable.
- Protección CSRF global y cabeceras de seguridad.
- Respaldos: creación, verificación, restauración (CLI y web) y respaldo automático diario.
- Reportes con exportación CSV y PDF; exportación CSV de servicios.
- Migraciones Alembic (revisión `83136e2cd7a5`) y comandos `flask rv …`.
- Servidor de producción waitress (`python run.py`).
- 44 pruebas automatizadas (78 % de cobertura).
- `.gitignore`, `requirements-dev.txt`, `pytest.ini` y documentación (`docs/`, `MASTER_PROGRESS.md`).

### Cambiado
- Modelo de datos reorganizado en `app/models/` y reglas de negocio en `app/services/` (trabajo recuperado de la refactorización del 23-10-2026).
- Base de datos por defecto: SQLite local en `instance/` (antes MySQL con credenciales en el código).
- Interfaz nueva con Bootstrap 5 e iconos locales; sin dependencias de internet.
- Dependencias fijadas a versiones verificadas.

### Eliminado
- `app/routes.py`, plantillas `layouts/` y `Modules/`, CSS/JS y animaciones asociadas: no funcionaban con el modelo
  actual y su funcionalidad fue reimplementada. Se conservan en `main`, en el historial y en
  `instance/backups/codigo_original_2026-10-23.zip`.
- Credenciales de MySQL del código (siguen en el historial: ver SECURITY.md H-01).
- Del control de versiones: archivos `.pyc`, `instance/app.db` y el duplicado vacío `Base De Datos.txt`.
