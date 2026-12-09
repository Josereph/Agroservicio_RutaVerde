# Integridad de datos

Reglas que garantizan que los datos sean exactos y coherentes. Cada regla indica **dónde** se aplica (base de
datos, servicio o ambos) y **qué prueba** la verifica. Decisión de precisión: [ADR-0013](adr/0013-precision-numerica-y-unidades.md).

## 1. Capas de protección

| Capa | Qué garantiza | Ejemplo |
|---|---|---|
| Base de datos | Lo que nunca puede ser falso, venga de donde venga el dato (servicio, SQL, importador, sincronización) | `CHECK`, `UNIQUE`, `NOT NULL`, FK |
| Servicio (`app/services`) | Reglas que dependen de varios registros o del contexto, con mensaje claro al usuario | Saldo de un servicio antes de cobrar; licencia vigente al asignar |
| Transacción (`unidad_de_trabajo`) | Que una operación de varios pasos sea todo o nada | Mantenimiento: repuestos + movimientos + gasto + evento |

Las restricciones de la base son la **última línea**: el servicio valida primero para dar un mensaje legible;
la base impide el dato inválido aunque el servicio tenga un error.

## 2. Números exactos

### 2.1 Representación

Ningún importe ni cantidad usa `FLOAT`. `DecimalEscalado(escala)` (`app/utils/tipos.py`) guarda
`int(valor × 10^escala)` en una columna `BIGINT` y devuelve `Decimal`. Es exacto en SQLite (que no tiene
`DECIMAL` real) y en PostgreSQL, y permite `CHECK` y sumas en SQL sobre enteros.

| Tipo | Escala | Rango con BIGINT | Uso |
|---|---|---|---|
| `Dinero()` | 2 | ±92 233 720 368 547 758.07 | Importes, saldos |
| `PrecioUnitario()` | 4 | ±922 337 203 685 477.5807 | Precio/costo unitario |
| `Cantidad()` | 3 | ±9.2 × 10^15 | Existencias, kg, m³, cantidades |
| `Superficie()` | 4 | ±9.2 × 10^14 | Áreas |
| `Porcentaje()` | 4 | — | 13.0000 % |
| `Factor()` | 9 | ±9 223 372 036.854775807 | Conversiones, dosis por área |

Columnas existentes: los importes logísticos (`precio_acordado`, `monto`, `costo_*`) son `Dinero` y las
cantidades `Cantidad`. Los costos unitarios del inventario de flota siguen en escala 2 (sin cambio de datos en
esta fase); los productos comerciales usarán `PrecioUnitario`.

Prueba: `test_sin_punto_flotante_y_dinero_exacto` (ninguna columna `Float`; toda columna con nombre de
importe usa `DecimalEscalado`), `test_dinero_exacto_y_redondeo_mitad_hacia_arriba`,
`test_cantidades_con_tres_decimales_exactos`.

### 2.2 Redondeo

- Modo **ROUND_HALF_UP** (0.005 → 0.01), el habitual en comercio y en documentos al público.
- Se redondea **una sola vez**, al guardar o al final del cálculo. Los cálculos intermedios usan `Decimal`
  con precisión suficiente (40 dígitos en conversiones).
- Total de documento = suma de líneas ya redondeadas (regla a confirmar contra la especificación DTE vigente
  en la fase fiscal; DATABASE_DESIGN §7).
- Al convertir a escala menor, el valor de entrada se redondea (no se trunca): `a_decimal('1.005', 2) == 1.01`.

## 3. Unidades de medida y conversión

Catálogo global `unidades_medida` (20 unidades, cargadas por la migración y por `inicializacion`):

| Magnitud | Unidad base | Unidades |
|---|---|---|
| masa | g | g, kg, t, lb (453.59237 g), oz (28.349523125 g), arroba (25 lb = 11 339.80925 g), qq (100 lb = 45 359.237 g) |
| volumen | ml | ml, l, gal (3 785.411784 ml) |
| superficie | m² | m2, ha, **mz** (6 987.37 m²), **v2** (0.698737 m²) |
| longitud | m | m, cm, km |
| conteo | u | u, docena, ciento |

- `factor_base` es `Factor()` (9 decimales). Las definiciones legales (libra internacional, galón EE. UU.)
  son exactas. **Manzana y vara cuadrada** dependen de la vara usada y están marcadas `exacta = False`;
  `conversion_exacta()` lo informa para que la interfaz lo indique. Valor pendiente de confirmar.
- `app/services/unidades.convertir(cantidad, origen, destino, escala=3)`: multiplica por el factor de origen,
  divide por el de destino con 40 dígitos y redondea una vez. Rechaza magnitudes distintas (masa ↔ volumen
  exige densidad del producto, que no se asume).
- Presentaciones comerciales (saco 50 kg, galón) serán factores por producto (DATABASE_DESIGN §5.4).

Pruebas: `test_conversiones_exactas` (9 casos: lb→kg, qq→kg, lb→qq, kg→g, gal→l, ha→m², docena→u, arroba→lb, cero),
`test_conversion_redondea_una_sola_vez`, `test_conversion_entre_magnitudes_distintas_se_rechaza`,
`test_unidades_convencionales_se_identifican`, `test_catalogo_de_unidades_es_idempotente`.

## 4. Restricciones de la base

51 `CHECK` en total; 38 agregadas en esta fase sobre 17 tablas existentes. Lista completa por tabla en
[DATA_DICTIONARY.md](DATA_DICTIONARY.md).

| Tipo | Regla | Ejemplos |
|---|---|---|
| Valores permitidos (22) | Generados con `valores_permitidos(columna, Modelo.DICCIONARIO)`: el `CHECK` y la lista de la interfaz salen del **mismo** diccionario | `servicios.estado`, `vehiculos.estado`, `cobros.metodo`, `archivos.entidad_tipo` |
| Rango | Importes ≥ 0 o > 0; capacidades y tamaños > 0; contadores ≥ 0 | `servicios.precio_acordado >= 0`, `vehiculos.km_actual >= 0`, `archivos.tamano > 0` |
| Coherencia | Relación entre columnas de la misma fila | `servicios.origen_id <> destino_id`; kardex: entrada > 0, salida < 0, cantidad ≠ 0 |
| Estructurales | Tablas técnicas | `instalacion.id = 1`; `eventos_salida.intentos >= 0` |

`UNIQUE`: códigos y documentos (placa, VIN, código de servicio y de artículo, documento de cliente y
conductor, usuario), `uuid` en las 21 tablas sincronizables, `(operacion, clave)` en idempotencia,
`gastos.mantenimiento_id` (un gasto por mantenimiento).

**Al agregar un valor a un diccionario de estados** hay que crear una migración que reemplace el `CHECK`; si no,
la base rechazará el nuevo valor (es intencional: el cambio queda versionado). `flask db check` no detecta
cambios de `CHECK`, por eso lo cubre el procedimiento de [DATABASE_MIGRATIONS.md](DATABASE_MIGRATIONS.md) §4.

Pruebas: `test_restricciones_check_rechazan_datos_invalidos` (6 casos por SQL directo, saltándose los
servicios), `test_movimiento_de_salida_debe_ser_negativo`, `test_instalacion_es_unica`.

## 5. Integridad referencial y borrado

- SQLite con `PRAGMA foreign_keys=ON` en cada conexión (`app/extensions.py`). Prueba:
  `test_integridad_referencial_activa`.
- **Ninguna FK con `CASCADE`** y ninguna relación ORM con `delete`/`delete-orphan`: borrar un padre con
  historial falla. Prueba: `test_sin_eliminaciones_en_cascada_sobre_historial`,
  `test_borrar_un_cliente_con_historial_lo_impide_la_base`.
- Única `ON DELETE SET NULL`: `claves_idempotencia.usuario_id` (dato técnico; la clave sigue siendo válida).
- Bajas: maestros con `activo = False`; documentos con estado `anulado`/`cancelado` y motivo; archivos con
  baja lógica (`eliminado_por_id`). La interfaz no ofrece borrado físico de registros con historia.
- Referencias polimórficas (`archivos`, `alertas`) no tienen FK; su integridad depende de lo anterior (no hay
  borrados físicos) y del `CHECK` de `entidad_tipo`.

## 6. Kardex y existencias

El inventario de flota es el modelo de referencia para el inventario comercial:

1. `inventario_movimientos` es de **solo inserción** (sin `version`, sin edición en servicios). Las
   correcciones son movimientos de ajuste con motivo.
2. `registrar_movimiento` (`app/services/inventario.py`) actualiza el saldo con **una sentencia condicional**:
   `UPDATE inventario_items SET stock_actual = stock_actual + Δ WHERE id = ? AND stock_actual + Δ >= 0`.
   Si no afecta una fila, no hay existencias y la operación se rechaza; dos salidas simultáneas no pueden
   dejar el saldo negativo.
3. El movimiento guarda `stock_resultante`; `CHECK stock_resultante >= 0` y `CHECK stock_actual >= 0`.
4. Saldo y movimiento están en la **misma transacción**: o existen ambos o ninguno.
5. Invariante auditable: `stock_actual = Σ cantidad` de sus movimientos, y el `stock_resultante` del último
   movimiento = `stock_actual`. Se puede recalcular el saldo desde el kardex.
6. La actualización condicional no incrementa `version` del artículo a propósito: el saldo no se edita desde
   formularios, de modo que un movimiento no invalida la edición del nombre o del mínimo.

Pruebas: `test_inventario_finanzas.py` (sin negativos, kardex), `test_movimiento_de_salida_debe_ser_negativo`,
`test_datos_migrados_funcionan_con_los_servicios_actuales`.

## 7. Transacciones y consistencia

- La capa de presentación abre `unidad_de_trabajo()`; los servicios hacen `flush`, no `commit` (salvo los
  declarados en `SERVICIOS_CON_COMMIT`), verificado por `test_solo_los_servicios_declarados_confirman_transacciones`.
- Si una operación falla a mitad, el `rollback` deshace **todo**, incluidos el evento de salida y la clave de
  idempotencia. Pruebas: `test_operacion_fallida_no_deja_cambios_parciales`, `test_evento_se_revierte_con_la_operacion`,
  `test_clave_queda_libre_si_la_operacion_se_revierte`.
- **Sin puntos de guardado en SQLite.** Con el controlador `sqlite3` en modo heredado, un `SAVEPOINT` abierto
  fuera de `BEGIN` se confirma al liberarlo; `begin_nested()` rompería la atomicidad. Se evita en todo el
  código (ADR-0014).
- **Concurrencia en ediciones:** las 16 tablas versionadas usan bloqueo optimista; si otro usuario guardó
  antes, el segundo recibe un conflicto (409) con un mensaje claro y nada se guarda. Pruebas:
  `test_edicion_concurrente_detectada`, `test_edicion_concurrente_en_la_web_se_informa_como_conflicto`.
- Pendiente conocido P-04: la validación del saldo antes de cobrar no bloquea la fila; en PostgreSQL se usará
  `SELECT … FOR UPDATE` o actualización condicional como en el kardex.

## 8. Fechas

Hora local de El Salvador sin zona (UTC−6, sin horario de verano), segundos exactos. Fechas de negocio
separadas de las marcas técnicas. Ver [ADR-0012](adr/0012-fechas-y-zona-horaria.md).
