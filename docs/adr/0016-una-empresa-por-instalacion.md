# ADR-0016 — Una empresa por instalación (multiempresa mínima)

**Estado:** Aceptado (implementado en H1) · **Fecha:** 2026-12-09 · **Hito:** H1 · Ajusta el calendario de [ADR-0015](0015-alcance-de-tablas-multiempresa.md)

## Contexto
El responsable decidió (2026-12-09) comercializar el sistema como **una instalación por cliente** y dejar la
plataforma central para después. El piloto es un agroservicio con una sola sucursal (casa matriz) y 3 cajas.
ADR-0015 preveía agregar `empresa_id` a todas las tablas y filtros automáticos en la Fase 3.

## Problema
Las ventas, el inventario y el DTE necesitan ya la empresa (datos fiscales), la sucursal (establecimiento),
la caja (numeración, punto de venta de Hacienda) y la bodega. El aislamiento entre empresas no aporta nada
mientras cada base tenga una sola empresa, pero cuesta una migración de todas las tablas y riesgo de errores.

## Alternativas consideradas
1. Implementar ADR-0015 completo ahora (`empresa_id` en todo, FK compuestas, filtro ORM).
2. **Solo la estructura**: `empresas`, `sucursales`, `bodegas`, `puntos_venta`; las tablas nuevas referencian
   sucursal/bodega/caja cuando su naturaleza lo exige; sin `empresa_id` en el resto.
3. Guardar la empresa solo en `configuracion` (sin tablas): no soporta varias sucursales ni cajas.

## Decisión
Opción 2. La aplicación usa la empresa activa (`empresa.empresa_actual()`); la tabla `empresas` admite más
filas para el futuro. Los documentos operativos nuevos (ventas, movimientos, turnos de caja) llevan FK a la
caja, sucursal o bodega donde ocurren. La clasificación de ADR-0015 se mantiene en `TABLAS` y se aplicará
cuando exista la plataforma central compartida.

## Justificación
Entrega lo que el piloto y el DTE necesitan sin pagar ahora el costo del aislamiento. La migración futura es
mecánica: con una sola empresa por base, poblar `empresa_id` es asignar la única fila.

## Consecuencias y limitaciones
- Una base de datos no debe contener dos empresas hasta implementar ADR-0015; la interfaz no permite crear otra.
- Los `UNIQUE` de negocio siguen siendo globales en la base (correcto con una empresa).
- El correlativo de venta es por caja (`puntos_venta.ultimo_numero`, incremento en SQL, prefijo único).
