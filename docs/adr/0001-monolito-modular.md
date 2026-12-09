# ADR-0001 — Monolito modular por dominios

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
La aplicación recuperada en la Fase 0 es un único proceso Flask con capas (`models`, `services`, `modulos`). El
producto debe crecer a 28 dominios (ventas, inventario, contabilidad, agricultura…), instalarse en agroservicios
sin personal técnico y funcionar sin internet en una red local.

## Problema
Elegir una forma de organizar el sistema que permita añadir dominios sin romper los existentes, sin exigir
infraestructura que el cliente no puede operar.

## Alternativas consideradas
1. **Microservicios** por dominio: despliegue independiente, pero exige orquestación, red interna, consistencia
   distribuida y monitoreo; inviable en un servidor de mostrador sin internet.
2. **Monolito sin estructura** (seguir añadiendo rutas): rápido al principio; acoplamiento creciente, imposible
   de verificar.
3. **Monolito modular**: un proceso y una base, con límites de dominio explícitos y verificados.

## Decisión
Monolito modular: un despliegue (waitress + Flask), una base de datos, código organizado por dominios con
dueños de datos, servicios como única puerta de escritura y reglas de dependencia comprobadas por pruebas.

## Justificación
Transacciones ACID entre dominios (una venta toca inventario, caja y facturación en una sola transacción), una
sola instalación que respaldar, cero dependencias de red, y la misma separación lógica que daría un sistema
distribuido. Si un dominio llegara a necesitar escalar aparte (p. ej., la plataforma central de sincronización),
sus límites ya están definidos.

## Consecuencias y limitaciones
- Todo el sistema comparte versión y ciclo de despliegue.
- La disciplina de límites depende de las pruebas de arquitectura (ADR-0010), no del entorno de ejecución.
- La plataforma central multi-sucursal (futura) será otra instalación del mismo monolito, no un servicio distinto.
