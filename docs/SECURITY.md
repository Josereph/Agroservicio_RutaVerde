# Seguridad

Criterios y modelo de amenazas: [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md).

## Controles implementados

| Control | Implementación |
|---|---|
| Contraseñas | Hash de Werkzeug (scrypt/pbkdf2); mínimo 8 caracteres combinando letras y números o símbolos |
| Fuerza bruta | Bloqueo de 15 minutos tras 5 intentos fallidos; mensaje genérico de error |
| Sesión | Cookie `HttpOnly`, `SameSite=Lax`, duración 8 h; la sesión se regenera al iniciar; cierre solo por POST |
| CSRF | `Flask-WTF CSRFProtect` en todas las peticiones POST (probado: sin token → 400) |
| XSS | Autoescape de Jinja2; no se usa `|safe` con datos de usuario |
| SQL injection | Solo consultas parametrizadas de SQLAlchemy |
| Permisos | `permiso_requerido` en cada ruta; probado que el servidor responde 403 aunque la petición se construya a mano |
| Redirecciones | `next` solo admite rutas relativas del mismo sitio |
| Archivos | Fuera de `static/`, nombre aleatorio, extensión + firma de contenido verificadas, límite de tamaño, servidos solo con sesión y permiso |
| Cabeceras | `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: same-origin` |
| Secretos | Ninguno en el código. `SECRET_KEY` por entorno o generada en `instance/secret_key` (no versionada) |
| Auditoría | Accesos (incluidos fallidos), creaciones, ediciones con valores antes/después, cambios de estado, anulaciones, exportaciones, respaldos y restauraciones; campos sensibles enmascarados |
| Errores | Manejo centralizado (`app/nucleo/manejo_errores.py`): páginas propias para 400/403/404/405/413/500, rollback ante cualquier error, conflictos de integridad sin detalles internos, registro en `instance/logs/` |
| Configuración | Validada al arrancar: en producción se rechaza `SECRET_KEY` < 32 caracteres y `DEBUG`; aviso si se escucha en la red sin HTTPS (`RUTAVERDE_HTTPS`) |
| Respaldos | Verificación de hash e integridad antes de restaurar; respaldo previo automático; protección contra rutas maliciosas en el ZIP |

## Hallazgos de la auditoría de Fase 0

| ID | Severidad | Hallazgo | Estado |
|---|---|---|---|
| H-01 | **Alta** | `app/config.py` en `main` y otras ramas contiene la contraseña del usuario `root` de MySQL. Está publicada en el historial de GitHub. | Eliminada del código en `ERP_Fase0_Recuperacion`. **Acción requerida:** cambiar esa contraseña en todo servidor MySQL donde se use. Reescribir el historial es destructivo y requiere autorización expresa. |
| H-02 | Alta | La aplicación anterior no tenía autenticación: cualquier persona en la red podía ver y modificar datos. | Corregido |
| H-03 | Media | Evidencias guardadas en `app/static/uploads/` accesibles sin sesión. | Corregido para archivos nuevos; las 3 imágenes antiguas siguen ahí (MASTER_PROGRESS P-03) |
| H-04 | Media | Sin protección CSRF; eliminación por enlaces. | Corregido |
| H-05 | Baja | Archivos `.pyc` y base de datos versionados. | Corregido con `.gitignore` |
| H-06 | Baja | Dependencias de CDN (Lottie, Bootstrap Icons): fuga de navegación a terceros y fallo sin internet. | Corregido: recursos locales |

## Pendiente (fases siguientes)

- Aislamiento multiempresa con pruebas de acceso cruzado (fases 2–3).
- HTTPS en la red local con certificado propio o proxy (DEPLOYMENT).
- Almacenamiento cifrado del certificado de firma de DTE y su contraseña (dominio `facturacion`).
- Política de caducidad/rotación de contraseñas configurable y 2FA opcional para administradores.
- Limitación de tasa por IP además del bloqueo por cuenta.

## Reporte de vulnerabilidades

Comunicar en privado al responsable del repositorio; no abrir issues públicos con detalles explotables.
