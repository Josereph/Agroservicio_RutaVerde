# ADR-0006 — Configuración por entorno validada al arrancar

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
Había una sola clase `Config` y `DevConfig` elegida por `--dev`; `python-dotenv` estaba instalado pero no se
usaba; nada impedía arrancar en la red con `DEBUG` o una clave débil.

## Problema
Seleccionar la configuración sin editar código y evitar arranques inseguros.

## Alternativas consideradas
1. Archivo de configuración YAML/INI propio: otra dependencia y otro formato que mantener.
2. **Clases por entorno + variables de entorno / `.env`** (convención de Flask).
3. Servicio de configuración remoto: incompatible con offline-first.

## Decisión
`RUTAVERDE_ENV` ∈ {`produccion` (por defecto), `desarrollo`, `pruebas`} → `ProdConfig`, `DevConfig`, `TestConfig`.
`.env` en la raíz se carga sin sobrescribir variables del sistema. `validar_configuracion` se ejecuta en
`create_app`: error si `SECRET_KEY` < 32 caracteres o `DEBUG` en producción; advertencia en el registro si se
escucha fuera de `127.0.0.1` sin HTTPS. `RUTAVERDE_HTTPS=1` activa cookies `Secure`.

## Justificación
Cero dependencias nuevas, valores seguros por defecto, errores de configuración detectados antes de atender
peticiones.

## Consecuencias y limitaciones
- El valor por defecto es producción: en desarrollo hay que usar `--dev` o `RUTAVERDE_ENV=desarrollo`.
- Los parámetros de negocio (moneda, prefijos, umbrales) siguen en la tabla `configuracion`, no en el entorno.
