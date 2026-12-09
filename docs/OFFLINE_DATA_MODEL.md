# Modelo de datos offline y sincronización

Principios: [OFFLINE_FIRST.md](OFFLINE_FIRST.md) y [ADR-0007](adr/0007-offline-first-e-identificadores.md).
Implementación de esta fase: [ADR-0011](adr/0011-identificadores-y-versionado.md) (identidad y versión) y
[ADR-0014](adr/0014-bandeja-de-salida-e-idempotencia.md) (bandeja de salida e idempotencia).

## 1. Qué está implementado y qué no

| Pieza | Estado |
|---|---|
| `uuid` v7 en 21 tablas sincronizables | **Implementado y probado** |
| `version` con bloqueo optimista en 16 tablas | **Implementado y probado** (conflicto 409 en la web) |
| `instalacion` (identidad de la instalación) | **Implementado** (creada por migración y por `inicializar_datos`) |
| `eventos_salida` + `sincronizacion.registrar_evento()` | **Implementado y probado** (se confirma y se revierte con la operación) |
| `claves_idempotencia` + `registrar_operacion()` | **Implementado y probado** |
| Emitir eventos desde las operaciones de negocio existentes | **No implementado** (intencional, §6) |
| Motor de envío, receptor, bandeja de entrada, resolución de conflictos | **No implementado** (fase de integración y sincronización) |

## 2. Identidad

| Campo | Regla |
|---|---|
| `id` | Entero local. Nunca sale de la instalación |
| `uuid` | UUID **v7** (RFC 9562): 48 bits de milisegundos + aleatorio. Ordenable por tiempo (buen índice), sin coordinación entre instalaciones. Generado por `app/utils/identificadores.nuevo_uuid()` (usa `uuid.uuid7` de Python si existe; si no, un generador compatible probado). Único, `NOT NULL`, **inmutable** |
| `instalacion.uuid` | Generado una vez; origen de todos los eventos de esta instalación |

Las referencias entre instalaciones usan `uuid`, nunca `id`. En el receptor, un registro se localiza por `uuid`.

Qué tablas lo tienen: las marcadas `sincronizable` en `TABLAS` (ver índice de [DATA_DICTIONARY.md](DATA_DICTIONARY.md)).
No lo tienen: catálogos oficiales (`departamentos`, `municipios`: código oficial), `configuracion` (clave
natural, dueño único), `alertas` (se derivan localmente de los datos), y las tablas técnicas locales
(`instalacion` tiene el suyo como identidad; `eventos_salida` tiene `uuid` propio de evento;
`claves_idempotencia` no viaja).

## 3. Versión

- `version` empieza en 1 y SQLAlchemy la incrementa en cada `UPDATE` (`version_id_col`), comprobando en la
  misma sentencia que nadie la cambió: `UPDATE … SET version = 2 WHERE id = ? AND version = 1`.
- Si no coincide → `StaleDataError` → el manejador central responde **409**: «Otra persona modificó este
  registro mientras lo editabas…», con `rollback` completo.
- Para la sincronización, la versión es la **versión base** que viaja en el evento (`entidad_version`): el
  receptor detecta si el registro cambió desde entonces.
- Tablas de solo inserción no tienen versión: nunca se actualizan.

## 4. Bandeja de salida (`eventos_salida`)

Se escribe **en la misma transacción** que la operación de negocio: si la operación se revierte, el evento
también; si se confirma, el evento existe con certeza. No hay doble escritura con riesgo de quedar a medias.

| Campo | Contenido |
|---|---|
| `uuid` | Identidad del evento: clave de idempotencia en el receptor |
| `tipo`, `version_contrato` | Tipo declarado en `TIPOS_EVENTO` (p. ej. `servicio.creado`) y versión de su formato (≥ 1) |
| `entidad_tipo`, `entidad_uuid`, `entidad_version` | Registro afectado y su versión resultante |
| `carga` | JSON (claves ordenadas; `Decimal` como texto exacto, fechas ISO 8601) con lo necesario para reaplicar |
| `instalacion_uuid`, `empresa_id`, `sucursal_id` | Origen (empresa/sucursal desde `ContextoOperacion`) |
| `origen`, `usuario_nombre`, `ocurrido_en` | Canal (web, consola, sistema), autor, hora local |
| `estado`, `intentos`, `proximo_intento`, `ultimo_error` | Control de envío |
| `enviado_en`, `confirmado_en` | Seguimiento |

Índices: `ix_eventos_salida_pendientes (estado, proximo_intento)` para que el futuro emisor tome los
pendientes sin recorrer la tabla; `ix_eventos_salida_entidad (entidad_tipo, entidad_uuid)` para ver la
historia de un registro.

### Estados (restringidos por `CHECK`)

```
pendiente ──envío──▶ enviando ──acuse──▶ confirmado
    ▲                   │
    └──reintento── error ◀─fallo de red/servidor (intentos += 1, proximo_intento con espera exponencial)
                        │
                        └─rechazo de validación──▶ rechazado  (queda para revisión; no se descarta ni se reintenta solo)
```

`sincronizacion.pendientes(limite)` devuelve `pendiente` y `error` en orden de `id` (orden de ocurrencia en
esta instalación). Un evento `confirmado` no se borra mientras no exista una política de archivo aprobada.

### Eventos candidatos

Declarados en `TIPOS_EVENTO` (`app/services/sincronizacion.py`); registrar un tipo no declarado falla:

`cliente.creado`, `cliente.actualizado`, `ubicacion.creada`, `ubicacion.actualizada`, `vehiculo.actualizado`,
`conductor.actualizado`, `servicio.creado`, `servicio.actualizado`, `servicio.evento_registrado`,
`incidencia.registrada`, `mantenimiento.actualizado`, `inventario.movimiento_registrado`, `cobro.registrado`,
`cobro.anulado`, `gasto.registrado`, `gasto.anulado`, `archivo.registrado` (el binario del archivo viaja por un
canal aparte, verificado por SHA-256).

Uso previsto en un servicio:

```python
servicio = Servicio(...)
db.session.add(servicio)
db.session.flush()                      # asigna id, uuid y versión
sincronizacion.registrar_evento('servicio.creado', servicio, {'codigo': servicio.codigo, ...})
```

Llamarlo **después del `flush`**, para que `entidad_version` refleje la versión resultante.

## 5. Idempotencia (`claves_idempotencia`)

Protege contra el reintento de una operación que crea algo (doble clic tras un error de red, reenvío del
navegador, dispositivo que reintenta):

1. El formulario o dispositivo genera una clave (8–64 caracteres `[A-Za-z0-9_.:-]`) al abrir la operación.
2. El servicio llama `registrar_operacion(operacion, clave, entidad, usuario)` dentro de la transacción.
3. Si ya existía → `OperacionDuplicada` (409) con el `uuid` de la entidad creada la primera vez, para mostrarla
   en lugar de crear otra. `UNIQUE(operacion, clave)` lo garantiza también ante dos peticiones simultáneas
   (la segunda recibe `IntegrityError`, convertido en el mismo error).
4. Si la operación falla y se revierte, la clave **también** se revierte y el usuario puede reintentar.

No se usa `SAVEPOINT` (ADR-0014): con `sqlite3` en modo heredado rompería la atomicidad. Tras un
`OperacionDuplicada` por carrera simultánea la transacción se revierte entera, que es el comportamiento correcto.

En el receptor de sincronización, la idempotencia es el `uuid` del evento (bandeja de entrada, §7).

## 6. Por qué los servicios aún no emiten eventos

Emitirlos hoy produciría eventos **sin `empresa_id`** (no existe hasta la Fase 3) que el central no podría
atribuir, y el contrato de cada evento (`carga`) debe fijarse junto con el receptor que lo reaplica. La
infraestructura está lista y probada; conectar cada operación es una tarea acotada de la fase de
sincronización, después de la Fase 3. Hasta entonces la bandeja permanece vacía y sin efecto en la operación.

## 7. Diseño pendiente: recepción y conflictos

| Pieza | Diseño |
|---|---|
| `eventos_entrada` | `uuid` del evento `UNIQUE` (aplicar una sola vez), instalación de origen, estado (`recibido`, `aplicado`, `conflicto`, `rechazado`), error, fechas |
| Aplicación | El receptor **llama a los servicios** con origen `sincronizacion` (las reglas se cumplen en ambos lados) |
| Orden | Por instalación de origen, en orden de `id` del emisor; dependencias por `uuid` (si falta el padre, se espera) |
| `conflictos_sincronizacion` | Entidad, versión base, versión actual, campos en disputa, resolución, usuario |

Resolución según el tipo de dato ([OFFLINE_FIRST.md](OFFLINE_FIRST.md) §7):

| Dato | Estrategia |
|---|---|
| Solo inserción (kardex, eventos de servicio, cobros, gastos, auditoría) | Sin conflicto: se agrega |
| Maestros versionados (clientes, ubicaciones, flota, catálogos) | Si `entidad_version` = versión actual: se aplica. Si no: última escritura **por campo**, conflicto registrado para revisión |
| Existencias | Nunca se sincroniza el saldo: se recalcula con los movimientos |
| Documentos fiscales | Nunca automático; solo la instalación de origen emite y numera |
| Configuración, roles | Dueño único; el otro lado es de solo lectura |
