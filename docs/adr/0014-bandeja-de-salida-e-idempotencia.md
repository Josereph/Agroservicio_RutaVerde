# ADR-0014 — Bandeja de salida e idempotencia: implementación

**Estado:** Aceptado (implementado; sin emisión desde servicios todavía) · **Fecha:** 2026-12-09 · **Fase:** 2 · Desarrolla [ADR-0007](0007-offline-first-e-identificadores.md)

## Contexto
ADR-0007 eligió el patrón *outbox*. ADR-0004 previó `begin_nested()` para puntos de guardado. Al implementar
la idempotencia se comprobó que, con el controlador `sqlite3` en modo heredado, un `SAVEPOINT` abierto fuera
de un `BEGIN` explícito **se confirma al liberarse**: la clave de idempotencia sobrevivía al `rollback` de la
operación (detectado por `test_clave_queda_libre_si_la_operacion_se_revierte`).

## Problema
Implementar bandeja de salida e idempotencia sin perder atomicidad en SQLite.

## Alternativas consideradas
1. `begin_nested()` para capturar el duplicado: rompe la atomicidad en SQLite (arriba).
2. Configurar el controlador en modo `autocommit=False` de Python 3.12+: cambia el comportamiento transaccional
   de toda la aplicación; riesgo alto para esta fase.
3. **Sin puntos de guardado**: `flush` normal; la violación de `UNIQUE` invalida la transacción completa y se
   traduce a `OperacionDuplicada`.

## Decisión
- Opción 3. **Prohibido `begin_nested()`/`SAVEPOINT`** mientras se use SQLite con el controlador por defecto
  (sustituye esa previsión de ADR-0004).
- `eventos_salida` con estados `pendiente/enviando/confirmado/error/rechazado`, contrato versionado, origen
  desde `ContextoOperacion`, escrita con `registrar_evento()` en la transacción en curso.
- `claves_idempotencia` con `UNIQUE(operacion, clave)`; `registrar_operacion()` consulta primero (mensaje con la
  entidad original) y confía en el `UNIQUE` para carreras.
- Los servicios existentes **no** emiten eventos aún (ver OFFLINE_DATA_MODEL.md §6).

## Justificación
Mantiene la regla «todo o nada» de la unidad de trabajo, verificada por pruebas, sin cambiar la configuración
del controlador.

## Consecuencias y limitaciones
- Un duplicado detectado por carrera revierte toda la operación (correcto: el usuario ve la original).
- Si en el futuro se necesitan puntos de guardado, primero habrá que cambiar el modo transaccional del
  controlador con su propio ADR y pruebas.
