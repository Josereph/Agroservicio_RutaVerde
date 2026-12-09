# API de integración

**Estado: NOT STARTED.** La aplicación actual solo expone la interfaz web (HTML + formularios con CSRF).

## Diseño previsto

- Blueprint `app/modulos/api/` con prefijo versionado `/api/v1/`.
- Autenticación por token de integración (por empresa, con permisos propios y revocable); sin cookies de sesión.
- JSON, paginación por cursor, errores con código y mensaje estables.
- Reutiliza `app/services/*`: la API no contiene reglas de negocio propias.
- Idempotencia con cabecera `Idempotency-Key` en operaciones de creación (ventas, cobros, movimientos).
- Documentación OpenAPI generada a partir de los esquemas.

## Primeros recursos previstos

| Recurso | Dominio |
|---|---|
| `GET /api/v1/productos`, `GET /api/v1/existencias` | productos, inventario |
| `POST /api/v1/ventas` | ventas |
| `GET /api/v1/clientes/{id}/estado-cuenta` | cxc |
| `POST /api/v1/sync/eventos` (sincronización) | sincronizacion |

La API será otra capa de presentación: fija `ContextoOperacion(origen='api')`, usa `unidad_de_trabajo` y devuelve
los errores de `app/nucleo/errores.py` como JSON con su `codigo_http` ([ADR-0005](adr/0005-manejo-centralizado-de-errores.md)).
