# ADR-0005 — Jerarquía de errores y manejo centralizado

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
Solo existía `ReglaNegocioError` (en `app.services`) y manejadores HTTP básicos en la fábrica. Un error no previsto
en una ruta podía dejar la sesión de base de datos sucia; un `IntegrityError` mostraba un 500.

## Problema
Respuesta uniforme y segura ante cualquier error, sin repetir código en cada ruta y sin exponer detalles internos.

## Alternativas consideradas
1. Manejar cada error en cada ruta (lo existente).
2. Códigos de error devueltos por los servicios (tuplas resultado/error): verboso y fácil de ignorar.
3. **Excepciones tipadas + manejadores registrados una vez.**

## Decisión
`app/nucleo/errores.py`: `ErrorAplicacion` (base, con `mensaje`, `detalle`, `codigo_http`) y subclases
`ReglaNegocioError` 422, `RecursoNoEncontrado` 404, `PermisoDenegado` 403, `ConflictoDatos` 409,
`ServicioNoDisponible` 503. `app/nucleo/manejo_errores.py` registra los manejadores: rollback siempre; en POST
muestra el mensaje y vuelve a la página anterior del mismo sitio; en GET, página de error con el código.
`IntegrityError` → conflicto; «database is locked» → servicio ocupado; resto → 500 registrado.
`app.services.ReglaNegocioError` se mantiene como alias (compatibilidad).

## Justificación
Las rutas solo capturan lo que quieren mostrar dentro del formulario; todo lo demás tiene una respuesta correcta.

## Consecuencias y limitaciones
- Los mensajes de las excepciones se muestran al usuario: deben redactarse para él.
- La futura API reutilizará la jerarquía devolviendo JSON con el mismo `codigo_http`.
