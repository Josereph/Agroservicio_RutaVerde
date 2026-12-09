# Registro de decisiones de arquitectura (ADR)

Cada ADR documenta contexto, problema, alternativas, decisión, justificación y consecuencias. Un ADR aceptado no
se edita: si la decisión cambia, se escribe uno nuevo que lo **sustituye** y se marca el anterior.

| # | Título | Estado | Fecha |
|---|---|---|---|
| [0001](0001-monolito-modular.md) | Monolito modular por dominios | Aceptado | 2026-12-09 |
| [0002](0002-capas-y-reglas-de-dependencia.md) | Cuatro capas y reglas de dependencia | Aceptado | 2026-12-09 |
| [0003](0003-comunicacion-entre-modulos.md) | Comunicación entre dominios y contexto de operación | Aceptado | 2026-12-09 |
| [0004](0004-unidad-de-trabajo.md) | Unidad de trabajo: la presentación delimita la transacción | Aceptado (puntos de guardado sustituidos por 0014) | 2026-12-09 |
| [0005](0005-manejo-centralizado-de-errores.md) | Jerarquía de errores y manejo centralizado | Aceptado | 2026-12-09 |
| [0006](0006-configuracion-por-entorno.md) | Configuración por entorno validada al arrancar | Aceptado | 2026-12-09 |
| [0007](0007-offline-first-e-identificadores.md) | Offline-first: UUID, bandeja de salida e idempotencia | Aceptado (implementado en parte por 0011 y 0014) | 2026-12-09 |
| [0008](0008-estrategia-multiempresa.md) | Multiempresa: base compartida con discriminador `empresa_id` | Aceptado (diseño; clasificación en 0015; columnas en Fase 3) | 2026-12-09 |
| [0009](0009-arquitectura-de-seguridad.md) | Arquitectura de seguridad | Aceptado | 2026-12-09 |
| [0010](0010-reglas-verificadas-por-pruebas.md) | Reglas de arquitectura verificadas por pruebas | Aceptado | 2026-12-09 |
| [0011](0011-identificadores-y-versionado.md) | Identificadores globales (UUID v7) y versionado optimista | Aceptado (implementado) | 2026-12-09 |
| [0012](0012-fechas-y-zona-horaria.md) | Fechas y zona horaria | Aceptado | 2026-12-09 |
| [0013](0013-precision-numerica-y-unidades.md) | Precisión numérica, redondeo y unidades de medida | Aceptado (implementado) | 2026-12-09 |
| [0014](0014-bandeja-de-salida-e-idempotencia.md) | Bandeja de salida e idempotencia: implementación | Aceptado (implementado) | 2026-12-09 |
| [0015](0015-alcance-de-tablas-multiempresa.md) | Alcance de cada tabla para multiempresa | Aceptado (clasificación implementada; columnas diferidas por 0016) | 2026-12-09 |
| [0016](0016-una-empresa-por-instalacion.md) | Una empresa por instalación (multiempresa mínima) | Aceptado (implementado) | 2026-12-09 |

Plantilla: copiar cualquier ADR y mantener las secciones.
