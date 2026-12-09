# ADR-0008 — Multiempresa: base compartida con discriminador `empresa_id`

**Estado:** Aceptado (diseño; clasificación de tablas en [ADR-0015](0015-alcance-de-tablas-multiempresa.md), Fase 2; columnas y aislamiento en Fase 3) · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
El producto se comercializará a otros agroservicios con «separación absoluta de sus datos», y una empresa puede
tener varias sucursales y bodegas. Hoy el sistema es monoempresa.

## Problema
Elegir el modelo de aislamiento antes de crear las tablas comerciales.

## Alternativas consideradas
| Estrategia | Aislamiento | Operación | Encaje |
|---|---|---|---|
| **Una instalación (base) por empresa** | Máximo (físico) | Un servidor/archivo por cliente; actualizaciones por instalación | Natural para el agroservicio que instala en su local |
| **Esquema por empresa** (PostgreSQL) | Alto | Migraciones por esquema; no existe en SQLite | Malo con SQLite |
| **Base compartida + `empresa_id`** | Lógico; depende de filtros y pruebas | Una sola base y migración; consultas entre sucursales | Necesario para la plataforma central y para empresas con varias sucursales |

## Decisión
**Base compartida con discriminador `empresa_id`** (y `sucursal_id` donde aplique) en el modelo de datos, más la
opción de despliegue de **una instalación por cliente**. Ambas no se excluyen: el código siempre filtra por
empresa; cada cliente puede tener su propia instalación.
Mecanismo: `ContextoOperacion.empresa_id` obligatorio en cada operación; filtro automático en consultas ORM
(`do_orm_execute` con `with_loader_criteria`) para modelos marcados como «por empresa»; validación en servicios
de que todo registro referenciado pertenece a la empresa activa; restricciones `UNIQUE` compuestas con
`empresa_id`; configuración por empresa; pruebas de acceso cruzado por URL, formulario y exportación.

## Justificación
Funciona igual en SQLite y PostgreSQL, permite la consolidación central y la sincronización por empresa, y
mantiene un único esquema que migrar.

## Consecuencias y limitaciones
- El aislamiento lógico exige disciplina: consultas con SQL crudo deben filtrar a mano (se prohibirán fuera de
  servicios de reportes revisados).
- Las tablas actuales recibirán `empresa_id NOT NULL` con migración que asigna la empresa existente (fases 2–3).
- Catálogos geográficos (departamentos, municipios) permanecen globales.
