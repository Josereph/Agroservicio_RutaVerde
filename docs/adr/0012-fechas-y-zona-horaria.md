# ADR-0012 — Fechas y zona horaria

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 2

## Contexto
Todas las fechas existentes son `DateTime` sin zona generadas con `app.utils.fechas.ahora()` (hora local del
servidor, sin microsegundos). El sistema opera en El Salvador; la plataforma central consolidará datos de
varias instalaciones.

## Problema
Decidir si almacenar en UTC o en hora local, y cómo distinguir fechas técnicas de fechas de negocio.

## Alternativas consideradas
1. **UTC con zona** en todas las columnas: correcto para múltiples zonas; exige migrar todos los datos, convertir
   en cada pantalla y reporte, y SQLite no tiene tipo con zona.
2. **Hora local sin zona**, con zona fija documentada.
3. Mixto (técnicas en UTC, negocio en local): dos convenciones en la misma base, propenso a errores.

## Decisión
Opción 2: **hora local de El Salvador (America/El_Salvador, UTC−6, sin horario de verano)**, `DateTime` sin
zona, precisión de segundos, generada siempre con `ahora()`/`hoy()`. Fechas de calendario con `Date`. Las
marcas técnicas (`creado_en`, `actualizado_en`) se separan de las fechas del hecho de negocio.

## Justificación
Un único país y zona sin cambios estacionales: la conversión es una constante (−6 h), sin ambigüedad. Evita
una migración de todos los datos y conversiones en cada reporte. Los documentos fiscales y reportes se
expresan en hora local.

## Consecuencias y limitaciones
- Si el producto se vende fuera de El Salvador, se requerirá un ADR que lo sustituya (UTC + zona por empresa).
- Los eventos de sincronización llevan `ocurrido_en` local y `instalacion_uuid`; el central conoce la zona
  (fija) de cada instalación.
- El servidor debe tener la hora y zona correctas (DEPLOYMENT.md). Las fechas DTE se emitirán con el formato
  que exija la documentación vigente de Hacienda.
