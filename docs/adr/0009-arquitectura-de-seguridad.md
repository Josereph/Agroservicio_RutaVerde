# ADR-0009 — Arquitectura de seguridad

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
La Fase 0 implementó autenticación local, permisos por acción, CSRF, auditoría, manejo de archivos y respaldos
verificados. Faltaba fijar los criterios para los dominios nuevos y para integraciones.

## Problema
Que cada módulo futuro aplique los mismos controles sin reinventarlos ni debilitarlos.

## Alternativas consideradas
1. Proveedor de identidad externo (OAuth/OIDC): no funciona sin internet.
2. Control por roles fijos: insuficiente para separar operaciones sensibles.
3. **Mantener y generalizar los mecanismos de la Fase 0**: permisos por acción, contexto de operación,
   auditoría desde el servicio, validación en tres niveles, secretos fuera del repositorio.

## Decisión
Opción 3, documentada en SECURITY_ARCHITECTURE.md: autenticación local con bloqueo; autorización = permiso por
acción (qué) + contexto de empresa/sucursal (dónde); operaciones sensibles con permiso propio y motivo; auditoría
de solo inserción alimentada por `ContextoOperacion`; validación formato → negocio → base; secretos solo en
entorno/`instance`; integraciones detrás de adaptadores asíncronos.

## Justificación
Reutiliza mecanismos probados, funciona offline y deja un único punto (el contexto) para la multiempresa.

## Consecuencias y limitaciones
- HTTPS en la LAN depende del despliegue (proxy con certificado); el sistema advierte si falta.
- 2FA y limitación por IP quedan pendientes.
