# ADR-0015 — Alcance de cada tabla para multiempresa

**Estado:** Aceptado (clasificación implementada; columnas en Fase 3) · **Fecha:** 2026-12-09 · **Fase:** 2 · Desarrolla [ADR-0008](0008-estrategia-multiempresa.md)

## Contexto
ADR-0008 decidió base compartida con `empresa_id`. Agregarlo indiscriminadamente a todas las tablas no
garantiza aislamiento (referencias cruzadas) y rompe datos que deben ser comunes (municipios, usuarios).

## Problema
Clasificar cada tabla y fijar cómo se garantiza que las relaciones no crucen empresas.

## Alternativas consideradas
1. `empresa_id` en todas las tablas: redundante en detalles, erróneo en catálogos oficiales.
2. **Clasificación explícita** por tabla (`global`, `empresa`, `sucursal`, `heredada`, `instalacion`) declarada en
   código y verificada por pruebas.
3. Usuarios por empresa (duplicados) vs. **usuarios globales con membresía**.

## Decisión
- Opción 2, declarada en `app/arquitectura.TABLAS` (dominio, alcance, sincronizable, versionada, cabecera).
- Usuarios globales; acceso por `usuarios_empresas`/`usuarios_sucursales` (Fase 3).
- Fase 3: FK compuestas `(empresa_id, x_id) → x(empresa_id, id)` para que la base rechace referencias cruzadas;
  `UNIQUE` de negocio pasan a incluir `empresa_id`; filtro ORM automático por alcance.

## Justificación
Cada tabla tiene una regla explícita y comprobable; las FK compuestas llevan el aislamiento a la base de datos,
no solo al código.

## Consecuencias y limitaciones
- Toda tabla nueva debe declararse en `TABLAS` (`test_cada_tabla_esta_declarada_con_dominio_y_alcance`).
- Las tablas `heredada` deben tener FK a su cabecera y nunca consultarse sin ella.
- Detalle y lista completa: [MULTITENANT_DATA_MODEL.md](../MULTITENANT_DATA_MODEL.md).
