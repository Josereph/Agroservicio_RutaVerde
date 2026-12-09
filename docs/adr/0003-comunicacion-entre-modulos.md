# ADR-0003 — Comunicación entre dominios y contexto de operación

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
Los casos de uso del ERP cruzan dominios: una venta coordina clientes, inventario, caja y facturación; completar
un mantenimiento genera un gasto. Además, los servicios necesitan saber *quién* y *desde dónde* opera (auditoría,
y luego empresa y sucursal).

## Problema
Definir cómo se llaman los dominios entre sí sin acoplarse a las tablas ajenas, y cómo llega el contexto
(usuario, origen, empresa) a los servicios sin leer la petición web.

## Alternativas consideradas
1. **Escritura directa en tablas ajenas** (lo que hacía `mantenimiento` con `Gasto`): simple, pero duplica reglas.
2. **Bus de eventos en memoria** para todo: desacopla, pero rompe la atomicidad o la vuelve implícita y difícil de
   depurar en un monolito pequeño.
3. **Llamada directa al servicio del dominio dueño**, dentro de la misma transacción, siguiendo dependencias
   declaradas; eventos persistidos (bandeja de salida) solo para lo asíncrono o externo.
4. Contexto pasado como **parámetro en cada función** vs. **objeto de contexto** resuelto por petición/comando.

## Decisión
- Opción 3 para la comunicación: el dominio dueño expone funciones de servicio; los demás las llaman. Contratos
  documentados en DATA_FLOW.md; dependencias permitidas en `app/arquitectura.py`.
- `ContextoOperacion` (`app/nucleo/contexto.py`): inmutable, con `usuario_id`, `usuario_nombre`, `origen`, `ip`,
  `empresa_id`, `sucursal_id`. Se deriva de la petición web o se fija explícitamente (`establecer_contexto`) en
  consola, API y sincronización. Las funciones que ya recibían `usuario` lo conservan (compatibilidad).

## Justificación
Atomicidad garantizada, trazas legibles, y un único lugar por el que pasará la empresa activa en multiempresa
sin cambiar la firma de cada servicio.

## Consecuencias y limitaciones
- El orden de llamadas del coordinador es parte del contrato.
- El contexto vive en `flask.g`: fuera de un contexto de aplicación se usa `CONTEXTO_SISTEMA`.
- Primer caso migrado: `mantenimiento.completar` → `finanzas.registrar_gasto`.
