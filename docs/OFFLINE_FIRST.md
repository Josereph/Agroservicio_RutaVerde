# Arquitectura offline-first

Complementa [OFFLINE.md](OFFLINE.md) (qué funciona hoy sin internet y cómo se respalda). Este documento fija
los **principios** que todo dominio nuevo debe cumplir. Decisión: [ADR-0007](adr/0007-offline-first-e-identificadores.md).

## 1. Principios

1. **El servidor local es la fuente de verdad de la sucursal.** La aplicación, la base de datos y todos los
   recursos de interfaz están en la red local. Ninguna operación crítica espera una respuesta de internet.
2. **Toda operación se confirma localmente** en una transacción (`unidad_de_trabajo`) antes de cualquier envío.
3. **Lo externo es asíncrono.** Hacienda (DTE), plataforma central, correo o pasarelas se atienden con una bandeja
   de salida y reintentos; su indisponibilidad nunca bloquea vender, cobrar o recibir mercadería.
4. **Estados honestos.** Una operación pendiente de un tercero se muestra como pendiente (p. ej., DTE
   «Pendiente de transmisión»); nunca como confirmada.
5. **Sin reemplazo de bases completas** para sincronizar: se intercambian eventos con identidad propia.

## 2. Operaciones locales y dependencias externas

| Operación | Local | Dependencia externa | Comportamiento sin internet |
|---|---|---|---|
| Inicio de sesión, permisos, auditoría | Sí | — | Normal |
| Logística, clientes, flota, inventario, caja operativa, reportes (hoy) | Sí | — | Normal |
| Ventas, compras, cobros, cierres de caja (futuro) | Sí | — | Normal |
| Facturación electrónica (futuro) | Registro local | Hacienda | Documento en «Pendiente de transmisión»; contingencia según normativa vigente |
| Sincronización con plataforma central (futuro) | Bandeja de salida | Servidor central | Se acumula y se envía al volver la conexión |
| Respaldos | Sí | — | Normal; copia externa manual recomendada |

## 3. Persistencia local

SQLite en WAL con `foreign_keys=ON`, `synchronous=NORMAL` y `busy_timeout`; transacciones cortas; respaldo
automático diario con verificación SHA-256 e `integrity_check`. PostgreSQL local para sucursales con mucha carga
concurrente (mismo código).

## 4. Identificadores únicos (a introducir con cada dominio sincronizable)

- Se conserva el `id` entero local (claves foráneas, rendimiento, URL actuales).
- Se añade `uuid` (UUID v7, ordenable por tiempo) inmutable, único, generado al crear el registro, en toda tabla
  cuyos datos viajen entre instalaciones. Los demás nodos referencian por `uuid`, nunca por `id`.
- Cada instalación tiene un `instalacion_id` (UUID) generado una vez y guardado en la base.
- Numeración de documentos visible (facturas, ventas): correlativo **por sucursal/terminal** con prefijo, para
  que dos instalaciones desconectadas no generen el mismo número.

## 5. Registro de cambios (bandeja de salida)

Tabla `eventos_salida` escrita **en la misma transacción** que la operación (patrón *outbox*):

| Campo | Contenido |
|---|---|
| `uuid` | Identidad del evento (idempotencia) |
| `tipo` | `venta_registrada`, `cliente_actualizado`, … (contrato versionado) |
| `entidad`, `entidad_uuid`, `version` | Registro afectado y su versión resultante |
| `carga` | JSON con los datos necesarios para reaplicar |
| `instalacion_id`, `empresa_id`, `sucursal_id`, `usuario`, `creado_en` | Origen |
| `estado`, `intentos`, `ultimo_error`, `enviado_en` | Control de envío |

El contexto de operación (`app/nucleo/contexto.py`) ya transporta usuario y origen, y reserva `empresa_id` y
`sucursal_id` para completar estos campos sin cambiar las firmas de los servicios.

## 6. Estrategia futura de sincronización

1. Envío por lotes ordenados; el receptor aplica cada evento **una sola vez** (tabla de eventos recibidos por `uuid`).
2. Reintentos con espera exponencial; un evento rechazado por validación queda en revisión, no se descarta.
3. El receptor **reaplica casos de uso** (llama a los servicios con origen `sincronizacion`), no escribe tablas
   directamente: las reglas de negocio se cumplen también en el central.
4. Registro de sincronizaciones (inicio, fin, enviados, recibidos, errores) visible para el administrador.

## 7. Resolución de conflictos

| Tipo de dato | Estrategia |
|---|---|
| Hechos de solo inserción (movimientos de inventario, ventas, cobros, gastos, auditoría) | No hay conflicto: se agregan. Las correcciones son registros compensatorios |
| Datos maestros (clientes, productos, precios) | Versión por registro; si la versión base no coincide, gana la última escritura **por campo** y el conflicto queda registrado para revisión |
| Existencias | Se recalculan desde los movimientos; nunca se sincroniza un saldo |
| Documentos fiscales | Nunca se resuelven automáticamente; los emite y numera solo la instalación de origen |
| Configuración y permisos | Dueño único (central o sucursal según el parámetro); el otro lado es de solo lectura |

## 8. Protección contra duplicados

- **Doble envío del formulario:** `app/static/js/app.js` deshabilita el botón al enviar (ya implementado).
- **Reintento de red o del usuario:** clave de idempotencia por operación que crea documentos (formulario oculto
  o dispositivo); índice único `(empresa_id, clave_idempotencia)`. Pendiente con el primer documento comercial.
- **Reenvío de sincronización:** `uuid` del evento con índice único en el receptor.
- **Concurrencia en saldos y existencias:** validación dentro de la transacción; en PostgreSQL, bloqueo de fila
  (`SELECT … FOR UPDATE`) en el registro de saldo (problema conocido P-04).

## 9. Estado de implementación

Fase 1: solo diseño. **Fase 2:** implementados `uuid` v7, `version`, `instalacion`, `eventos_salida` y
`claves_idempotencia`, con pruebas; los servicios todavía no emiten eventos y no hay motor de sincronización.
Detalle: [OFFLINE_DATA_MODEL.md](OFFLINE_DATA_MODEL.md).
