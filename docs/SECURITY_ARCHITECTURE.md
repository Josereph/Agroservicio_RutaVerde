# Arquitectura de seguridad

Criterios que todo módulo debe cumplir. Los controles concretos ya implementados y los hallazgos están en
[SECURITY.md](SECURITY.md). Decisión: [ADR-0009](adr/0009-arquitectura-de-seguridad.md).

## 1. Modelo de amenazas (resumen)

| Activo | Amenaza principal | Defensa |
|---|---|---|
| Datos de clientes, ventas y caja | Empleado con más acceso del debido; equipo compartido en mostrador | Permisos por acción en el servidor, sesiones de 8 h, auditoría |
| Credenciales | Fuerza bruta en la LAN; contraseñas débiles | Bloqueo por cuenta, política de contraseña, hash scrypt/pbkdf2 |
| Integridad de documentos y saldos | Edición o borrado de registros ya emitidos | Solo inserción + registros compensatorios + auditoría |
| Datos de otra empresa (multiempresa) | Acceso cruzado por URL, formulario o exportación | Contexto de empresa obligatorio y filtro automático (fases 2–3), pruebas de aislamiento |
| Secretos (clave de sesión, certificado DTE) | Publicación en el repositorio | Fuera del código; `instance/` y `.env` no versionados |
| Respaldos | Restauración de un archivo manipulado | Manifiesto con SHA-256, `integrity_check`, respaldo previo |

## 2. Autenticación

- Credenciales locales (funciona sin internet). Hash de Werkzeug; mínimo 8 caracteres combinando clases.
- Bloqueo de 15 min tras 5 intentos; mensaje genérico; todo intento queda auditado (por eso
  `usuarios.autenticar` confirma su propia transacción).
- La sesión se regenera al iniciar; cierre solo por POST; contraseña temporal obliga a cambiarla.
- Futuro: 2FA opcional para administradores; limitación de tasa por IP; tokens para la API.

## 3. Autorización

- **Permiso por acción** (`clientes.editar`, `inventario.ajustar`, …) declarado en `app/permisos.py` y exigido en el
  servidor por `@permiso_requerido`. La interfaz solo oculta lo que el servidor ya niega.
- Guardia global (`app/modulos/__init__.py`): toda ruta exige sesión salvo las públicas declaradas; probado para
  todas las rutas (`test_rutas_protegidas_por_sesion_o_publicas_declaradas`).
- El menú solo muestra entradas cuyo permiso existe y el usuario tiene (registro único, probado).
- **Alcance multiempresa (fases 2–3):** el permiso dice *qué* puede hacer; el contexto dice *dónde*. Un usuario
  pertenece a una o varias empresas y sucursales; `ContextoOperacion.empresa_id/sucursal_id` se resuelve al iniciar
  sesión y se valida en cada petición. Los servicios nunca reciben `empresa_id` desde el formulario.
- Datos personales sensibles con permiso aparte (precedente: `conductores.datos_personales`).

## 4. Operaciones sensibles

Requieren permiso específico, **motivo** obligatorio y quedan auditadas: anulaciones, ajustes de inventario,
reapertura de servicios, restauración de respaldos, cambios de roles, liberación de vehículos. Para los dominios
comerciales se añadirán: descuentos sobre el límite, ventas a crédito sobre el límite, anulación de documentos
fiscales y cierres de caja con diferencia (con autorización de un segundo usuario cuando el negocio lo exija).

## 5. Auditoría

- Tabla de solo inserción; nunca se edita ni se borra desde la aplicación.
- Autor, origen e IP vienen del `ContextoOperacion` (web, consola, API o sincronización): la misma regla para
  todos los canales. Valores antes/después en ediciones; campos sensibles enmascarados (`password`, `token`, …).
- Se audita en el mismo servicio que escribe, dentro de la misma transacción: si la operación se revierte, su
  registro también.

## 6. Manejo de secretos

- Ningún secreto en el código ni en el repositorio (`.gitignore`: `instance/`, `.env`, bases de datos).
- `SECRET_KEY`: variable de entorno o `instance/secret_key` generada (64 hex). Al arrancar en producción se
  rechaza una clave de menos de 32 caracteres.
- `DATABASE_URL` con credenciales: solo por entorno o `.env`.
- Futuro: certificado y contraseña de firma DTE cifrados en reposo, fuera de la base de datos, con acceso solo
  desde el adaptador de facturación.
- Hallazgo vigente H-01 (contraseña MySQL en el historial remoto): ver SECURITY.md.

## 7. Validación de entradas

Tres niveles, de afuera hacia adentro:
1. **Formato** (WTForms): tipos, longitudes, obligatorios, opciones válidas.
2. **Reglas de negocio** (servicios): duplicados, estados, saldos, existencias, fechas coherentes. Son las que
   cuentan: se ejecutan igual desde la web, la consola, la API o la sincronización.
3. **Restricciones de la base** (`CHECK`, `UNIQUE`, FK): última barrera; si se violan, el manejo centralizado
   revierte e informa un conflicto sin mostrar detalles internos.

Archivos: extensión permitida + firma real del contenido + límite de tamaño + nombre aleatorio fuera de `static/`.

## 8. Sesiones

Cookie `HttpOnly`, `SameSite=Lax`, duración 8 h, `Secure` cuando `RUTAVERDE_HTTPS=1`. CSRF en todo POST.
Cabeceras `nosniff`, `SAMEORIGIN`, `same-origin`. Redirecciones (`next`, página anterior tras un error) solo
dentro del mismo sitio (probado). Al escuchar en la red sin HTTPS, el arranque lo advierte en el registro.

## 9. Integraciones

- Toda integración vive en la capa de infraestructura detrás de un adaptador con contrato propio; los dominios
  no conocen URL ni credenciales.
- Llamadas salientes solo asíncronas (bandeja de salida), con tiempo límite, reintentos acotados y registro.
- Entradas desde integraciones (API, sincronización) pasan por los mismos servicios y permisos que la web, con
  `origen` propio en el contexto y credenciales distintas de las de usuario.
- Respuestas de terceros se validan antes de cambiar un estado (p. ej., sello de recepción del DTE).

## 10. Verificación

| Control | Prueba |
|---|---|
| Permisos en backend | `test_permisos_validados_en_backend` |
| CSRF | `test_csrf_activo_fuera_de_pruebas` |
| Bloqueo por intentos, login auditado | `test_auth_y_seguridad.py` |
| Rutas protegidas por sesión | `test_rutas_protegidas_por_sesion_o_publicas_declaradas` |
| Configuración insegura rechazada | `test_validacion_rechaza_clave_corta_y_debug_en_produccion`, `test_create_app_en_produccion_rechaza_clave_debil` |
| Errores sin detalles internos y sin redirección externa | `test_conflicto_de_integridad_se_informa_sin_detalles_internos`, `test_redireccion_tras_error_no_sale_del_sitio` |
| Servicios sin acceso a la petición | `test_servicios_no_usan_objetos_de_presentacion` |
