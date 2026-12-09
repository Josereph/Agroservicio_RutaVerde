# ADR-0007 — Offline-first: UUID, bandeja de salida e idempotencia

**Estado:** Aceptado; identidad, bandeja de salida e idempotencia implementadas en la Fase 2 ([ADR-0011](0011-identificadores-y-versionado.md), [ADR-0014](0014-bandeja-de-salida-e-idempotencia.md)); motor de sincronización pendiente · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
Las operaciones críticas deben funcionar sin internet y, más adelante, sincronizarse con una plataforma central.
Hoy todo funciona en local; no hay sincronización.

## Problema
Elegir identidad de registros, registro de cambios y estrategia de conflictos antes de crear los dominios
comerciales, para no migrar dos veces.

## Alternativas consideradas
1. **Replicar la base completa** (copias/reemplazos): pierde datos ante cambios concurrentes; descartado por requisito.
2. **Replicación del motor** (PostgreSQL lógica): exige PostgreSQL en todos los nodos y conectividad estable.
3. **Captura de cambios por triggers**: acoplada al motor, difícil de razonar con reglas de negocio.
4. **Bandeja de salida (outbox) de eventos de dominio** escrita en la misma transacción, con UUID por registro y
   por evento, reaplicada mediante los servicios en el receptor.

## Decisión
Opción 4: `id` entero local + `uuid` v7 en tablas sincronizables; `eventos_salida` en la misma transacción;
receptor idempotente por `uuid` de evento; conflictos según tipo de dato (solo inserción / última escritura por
campo con registro / nunca automático en documentos fiscales); numeración visible por sucursal/terminal.
Detalle en OFFLINE_FIRST.md.

## Justificación
Independiente del motor, compatible con SQLite, respeta las reglas de negocio en ambos extremos y hace seguros
los reintentos.

## Consecuencias y limitaciones
- No se implementa en la Fase 1: se introducirá junto con `empresa_id` (fases 2–3) o el primer dominio comercial
  para no migrar las mismas tablas dos veces.
- Cada evento es un contrato versionado: cambiar su forma exige compatibilidad hacia atrás.
