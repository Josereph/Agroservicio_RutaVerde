# ADR-0004 — Unidad de trabajo: la presentación delimita la transacción

**Estado:** Aceptado; la previsión de `begin_nested()` queda **sustituida por [ADR-0014](0014-bandeja-de-salida-e-idempotencia.md)** · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
Cada ruta repetía `try: … db.session.commit() except: db.session.rollback()`. Algunas no hacían rollback; otras
hacían commit a mitad de la operación.

## Problema
Garantizar que cada acción del usuario sea una transacción completa, aunque coordine varios servicios.

## Alternativas consideradas
1. **Commit dentro de cada servicio**: impide combinar servicios en una sola transacción (venta + inventario + caja).
2. **Commit automático al final de cada petición** (`after_request`): oculta los límites y confirma también
   peticiones que debían fallar.
3. **Administrador de contexto explícito** usado por quien inicia el caso de uso (ruta, comando, API).

## Decisión
`app.nucleo.transaccion.unidad_de_trabajo()`: confirma al salir del bloque y revierte ante cualquier excepción.
Los servicios nunca confirman, salvo las excepciones de `SERVICIOS_CON_COMMIT` (usuarios.autenticar, alertas,
respaldos), justificadas en su docstring y verificadas por prueba.

## Justificación
Límite visible en el código, imposible olvidar el rollback, composición libre de servicios.

## Consecuencias y limitaciones
- `inicializacion.inicializar_datos` dejó de confirmar por sí misma; la CLI y la instalación la envuelven.
- Sin transacciones anidadas por ahora; si se necesitan puntos de guardado se usará `db.session.begin_nested()`
  dentro del servicio.
