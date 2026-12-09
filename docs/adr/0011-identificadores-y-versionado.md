# ADR-0011 — Identificadores globales (UUID v7) y versionado optimista

**Estado:** Aceptado (implementado) · **Fecha:** 2026-12-09 · **Fase:** 2 · Desarrolla [ADR-0007](0007-offline-first-e-identificadores.md)

## Contexto
ADR-0007 decidió `id` local + `uuid` en tablas sincronizables, sin fijar la versión de UUID, qué tablas lo
llevan ni cómo se detectan ediciones concurrentes. Las ediciones simultáneas hoy se pisan sin aviso.

## Problema
Elegir el formato de identidad global, su alcance y el mecanismo de detección de cambios concurrentes.

## Alternativas consideradas
1. **UUID v4** (aleatorio): índices B-tree fragmentados; sin orden temporal.
2. **UUID v7** (tiempo + aleatorio): ordenable, sin coordinación, estándar RFC 9562.
3. **ULID / Snowflake**: no estándar en la biblioteca de Python o requieren un generador central.
4. **UUID como PK**: cambia todas las FK, URL y rendimiento en SQLite; migración masiva y riesgosa.
5. Concurrencia: sin control / marca de tiempo `actualizado_en` (resolución de 1 s, falla) / **entero de versión**.

## Decisión
- `id` entero sigue siendo la PK y la base de las FK. `uuid` **v7** `CHAR(36)` único, `NOT NULL`, inmutable,
  solo en tablas declaradas `sincronizable` en `app/arquitectura.TABLAS` (mezcla `IdentidadGlobal`).
- `version` entero con `version_id_col` de SQLAlchemy (mezcla `Versionado`) en maestros y documentos editables.
  `StaleDataError` se traduce a `ConflictoDatos` (409) en `app/nucleo/manejo_errores.py`.
- Generador `app/utils/identificadores.nuevo_uuid()`: `uuid.uuid7` de la biblioteca estándar si existe; si no,
  una implementación compatible probada.

## Justificación
Ordenable y local (funciona sin conexión), sin tocar FK ni URL. El entero de versión es exacto, portable
(SQLite y PostgreSQL) y sirve también de «versión base» en la sincronización.

## Consecuencias y limitaciones
- 20 tablas existentes recibieron `uuid` (asignado en orden de `id` a cada fila) y 16 `version` (revisión `a7f3c2d91b40`).
- Toda tabla sincronizable nueva debe usar las mezclas; lo verifica `test_tablas_sincronizables_tienen_uuid_unico_obligatorio`.
- Las actualizaciones en SQL directo (p. ej. saldo condicional del kardex) no incrementan `version`; es
  intencional solo para columnas que ningún formulario edita.
- El UUID v7 revela la hora aproximada de creación del registro (aceptable: no es dato sensible).
