# Operación sin internet (local-first)

Principios y diseño completo de la sincronización: [OFFLINE_FIRST.md](OFFLINE_FIRST.md) ·
[ADR-0007](adr/0007-offline-first-e-identificadores.md).

## Lo que ya funciona sin internet

Todo el sistema actual. El servidor, la base de datos y todos los recursos de interfaz (Bootstrap, iconos,
Chart.js, tipografías) están en el equipo local. No existe ninguna llamada a servicios externos.

| Función | Offline |
|---|---|
| Inicio de sesión, permisos, auditoría | Sí |
| Servicios, clientes, ubicaciones, flota, mantenimiento, inventario, incidencias | Sí |
| Evidencias (subida y consulta) | Sí |
| Cobros, gastos, reportes y exportaciones CSV/PDF | Sí |
| Respaldo y restauración | Sí |

Persistencia ante reinicios: SQLite en modo WAL con `synchronous=NORMAL`; cada operación se confirma en una
transacción. Tras un corte de energía la base se recupera automáticamente al abrirla.

## Respaldos

- **Automático:** uno diario al abrir el panel (configurable; conserva los últimos N, 30 por defecto).
- **Manual:** desde *Administración → Respaldos* o `flask rv respaldo`.
- Contenido: instantánea consistente de la base, archivos adjuntos y manifiesto con hash SHA-256.
- **Restauración:** verifica hash e integridad (`PRAGMA integrity_check`), crea un respaldo del estado actual y
  luego restaura. Probado automáticamente (`test_respaldo_y_restauracion`).
- Recomendación: copiar `instance/backups/` a un disco externo o a otra PC al menos una vez por semana.

## Diseño de la sincronización (no implementada; resumen de OFFLINE_FIRST.md)

Objetivo: conectar instalaciones de sucursales con una plataforma central cuando haya internet, **sin** copiar ni
reemplazar bases completas.

1. **Identidad global:** cada registro sincronizable tendrá `uuid` (v4/v7) además de su `id` local.
2. **Outbox de eventos:** cada operación confirmada escribe en `eventos_sync` (uuid del evento, entidad, uuid del
   registro, operación, carga útil, versión, instalación de origen, fecha) dentro de la misma transacción.
3. **Envío idempotente:** el servidor central acepta cada evento una sola vez por su uuid; los reintentos son seguros.
4. **Versionado:** número de versión por registro; un evento con versión base distinta a la actual es un conflicto.
5. **Resolución de conflictos por tipo de dato:**
   - Movimientos de inventario, cobros, ventas: *solo inserción* → no hay conflicto, se suman.
   - Datos maestros (clientes, productos): última escritura por campo, con registro del conflicto para revisión.
   - Documentos fiscales: nunca se resuelven automáticamente.
6. **Registro de sincronizaciones** con resultado, reintentos con espera exponencial y panel de pendientes.

## Facturación electrónica sin internet (dominio `facturacion`, no implementado)

Una venta podrá registrarse sin internet, pero su documento fiscal quedará en estado **Pendiente de transmisión**.
Nunca se mostrará como autorizado sin el sello de recepción de Hacienda. El uso de contingencia se ajustará a la
normativa vigente del Ministerio de Hacienda de El Salvador.
