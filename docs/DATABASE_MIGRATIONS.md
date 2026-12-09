# Migraciones de base de datos

El esquema se versiona con **Alembic** (Flask-Migrate) en `migrations/`. Nunca se usa `db.create_all()` ni
`drop_all()` para crear o cambiar una base real: solo las pruebas unitarias crean bases temporales con
`create_all`, y `test_migraciones_reproducibles` verifica que las migraciones producen el mismo esquema.

## 1. Revisiones

| Revisión | Fase | Descripción | Datos |
|---|---|---|---|
| `83136e2cd7a5` | 0 | Esquema inicial logístico (24 tablas) | Crea tablas |
| `a7f3c2d91b40` | 2 | Fundamentos de datos: identidad global, versionado, restricciones, unidades, instalación, bandeja de salida, idempotencia | **Transforma datos existentes sin pérdida** (§2) |

Cadena lineal (`83136e2cd7a5 → a7f3c2d91b40`), una sola cabeza.

## 2. Revisión `a7f3c2d91b40` — transformación de datos

Pasos de `upgrade()` en orden:

1. **Validación previa sin cambios.** `_verificar_datos_existentes` ejecuta, para cada `CHECK` nuevo, un
   `SELECT id … WHERE NOT (condición)`. Si alguna fila existente lo violaría, la migración se detiene con un
   error que lista tabla, restricción e `id` afectados, **antes de modificar nada**. Los datos se corrigen a
   mano (con autorización del responsable) y se reintenta. Nunca se corrigen ni se borran automáticamente.
2. **Tablas nuevas:** `unidades_medida`, `instalacion`, `eventos_salida` (+2 índices), `claves_idempotencia`.
3. **Identidad y versión** en 20 tablas existentes: se agrega `uuid` (nulo al principio) y, en 16 de ellas,
   `version` con valor 1 para todas las filas; se asigna un UUID v7 a **cada fila existente** en orden de `id`;
   después `uuid` pasa a `NOT NULL` con `UNIQUE` (`uq_<tabla>_uuid`).
4. **38 restricciones `CHECK`** sobre 17 tablas (lista congelada en la propia migración).
5. **Datos fundacionales:** la fila de `instalacion` (UUID nuevo) y las 20 unidades de medida.

Ninguna columna ni fila existente se elimina o modifica (salvo agregar `uuid`/`version`). La prueba
`test_migracion_conserva_todos_los_datos_existentes` puebla una base en la revisión anterior con filas en las
24 tablas, migra y compara **cada columna anterior de cada fila** con la foto previa.

`downgrade()` revierte en orden inverso (quita `CHECK`, `uuid`, `version` y las 4 tablas). Se pierden solo
los datos que la revisión agregó (UUID, versiones, eventos, claves, unidades). Prueba de ida y vuelta:
`test_downgrade_y_upgrade_de_ida_y_vuelta`.

**Definiciones congeladas.** La migración copia sus listas (tablas, `CHECK`, unidades) y su generador de UUID
en lugar de importar los modelos: si los modelos cambian en el futuro, esta revisión sigue produciendo el
mismo resultado.

## 3. SQLite: claves foráneas durante las migraciones

SQLite no puede alterar columnas: Alembic recrea la tabla (modo *batch*: crear nueva, copiar, borrar la vieja,
renombrar). Con `foreign_keys=ON`, borrar una tabla referenciada por otras filas falla
(`FOREIGN KEY constraint failed`), aunque los datos sean correctos. Por eso `migrations/env.py`:

1. Desactiva las claves foráneas **solo durante la migración** (`PRAGMA foreign_keys=OFF`; tiene que ser fuera
   de una transacción).
2. Ejecuta las migraciones.
3. Ejecuta `PRAGMA foreign_key_check`; si encuentra referencias inválidas, termina con error.
4. Siempre (`finally`) las vuelve a activar.

La aplicación sigue con `foreign_keys=ON` en todas sus conexiones. En PostgreSQL no se aplica nada de esto.

**Atomicidad.** En SQLite, las sentencias DDL de Alembic no son completamente transaccionales con el
controlador `sqlite3`. La garantía de «sin cambios parciales» se obtiene con la validación previa (paso 1) y
con el **respaldo obligatorio antes de migrar** (§5). Prueba:
`test_migracion_se_detiene_sin_cambios_si_hay_datos_invalidos` (la revisión y los datos quedan intactos).

## 4. Crear una migración nueva

```powershell
.venv\Scripts\python.exe -m flask --app run db migrate -m "descripcion"   # genera el borrador
```

1. **Revisar el archivo a mano.** El autogenerador no detecta cambios de `CHECK` ni de datos.
2. Si se cambia un diccionario de valores permitidos, agregar en la migración el reemplazo del `CHECK`
   (`batch_op.drop_constraint` + `create_check_constraint`).
3. Si se agrega una columna `NOT NULL` a una tabla con datos: agregarla nula o con `server_default`, poblarla,
   y después volverla obligatoria (como `uuid` en `a7f3c2d91b40`).
4. Si la transformación pudiera perder información: **detenerse y pedir autorización**. Validar antes de cambiar.
5. Congelar en la migración las constantes que use (no importar modelos ni servicios).
6. Escribir `downgrade()` y probar ida y vuelta.
7. Prueba con datos: poblar una base en la revisión anterior y verificar que la nueva la conserva (modelo:
   `tests/integration/test_migracion_fase2.py`).
8. `flask db upgrade` sobre base vacía y `flask db check` sin diferencias (`test_migraciones_reproducibles`).
9. Regenerar el diccionario (`python scripts/generar_diccionario_datos.py`), actualizar el diagrama ER y
   declarar las tablas nuevas en `app/arquitectura.TABLAS`; las pruebas de `test_modelo_datos.py` lo exigen.

## 5. Aplicar migraciones en una instalación

```powershell
# 1. Respaldo (Administración → Respaldos, o):
.venv\Scripts\python.exe -m flask --app run rv respaldo
# 2. Migrar
.venv\Scripts\python.exe -m flask --app run db upgrade
# 3. Verificar
.venv\Scripts\python.exe -m flask --app run db current
```

Si el paso 2 falla por la validación previa, la base no cambió: corregir los datos indicados y repetir. Si
falla por otro motivo, restaurar el respaldo del paso 1.

## 6. Respaldos y versión de esquema

Cada respaldo guarda en su manifiesto la `revision_esquema`. Al **restaurar** (`app/services/respaldos.py`):

| Revisión del respaldo | Comportamiento |
|---|---|
| Igual a la actual | Se restaura tal cual |
| Anterior y conocida (p. ej. respaldo de la Fase 0/1) | Se restaura y se **migra automáticamente** a la revisión actual |
| Desconocida (hecha con una versión más nueva del sistema) | Se **rechaza antes de tocar nada**: «actualiza el sistema primero» |
| Sin revisión (base no gestionada por Alembic) | Se restaura sin migrar (compatibilidad) |

Pruebas: `test_restaurar_respaldo_anterior_a_la_fase2_lo_actualiza`,
`test_respaldo_de_version_mas_nueva_se_rechaza_sin_tocar_datos`, `test_respaldo_y_restauracion`.

## 7. Verificación realizada en la Fase 2

| Escenario | Resultado |
|---|---|
| Base vacía → `upgrade` → `flask db check` | Sin diferencias entre modelos y esquema |
| Base con datos en `83136e2cd7a5` → `upgrade` | Todas las columnas anteriores intactas; UUID v7 válidos y únicos; `version = 1`; `integrity_check` y `foreign_key_check` correctos |
| Servicios actuales sobre datos migrados | Cobro, salida de inventario y edición de cliente (versión 1 → 2) funcionan |
| Datos que violarían un `CHECK` | Migración detenida, revisión y datos sin cambios |
| `downgrade` → `upgrade` | Esquema y datos restablecidos |
| Servidor real (waitress) con base creada solo por migraciones | Instalación, login, alta/edición de cliente, ubicación y pantallas principales correctas |

**Limitación:** no se dispone de una base de producción real; la compatibilidad se demostró con una base
sintética en la revisión anterior que cubre las 24 tablas. Antes de migrar la primera instalación real se
debe ejecutar el procedimiento del §5 sobre una **copia**.
