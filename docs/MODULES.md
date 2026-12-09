# Módulos y dominios

> Declaración verificable: `DOMINIOS` en [`app/arquitectura.py`](../app/arquitectura.py). Dependencias:
> [DEPENDENCIES.md](DEPENDENCIES.md). Contratos entre dominios: [DATA_FLOW.md](DATA_FLOW.md).

## 1. Mapa de los 28 dominios

«Existe» indica código en producción hoy. Ningún dominio nuevo se implementó en la Fase 1: aquí se fijan su
responsabilidad, sus límites y sus relaciones para que las fases siguientes construyan sobre reglas conocidas.

Regla general de límites: **cada dominio es dueño de sus tablas**. Solo su servicio crea o modifica esos registros;
los demás dominios lo hacen a través de ese servicio (p. ej., Mantenimiento registra su gasto llamando a
`finanzas.registrar_gasto`). Leer tablas ajenas para consultas está permitido; escribirlas, no.

| # | Dominio (código) | Responsabilidad | Límite (no le corresponde) | Depende de | Existe |
|---|---|---|---|---|---|
| 1 | Administración y configuración (`administracion`) | Parámetros generales, catálogos base, instalación inicial | Datos de una empresa concreta (→ `empresas`) | — (transversal) | Sí |
| 2 | Usuarios, roles y permisos (`seguridad`) | Autenticación, sesiones, roles, permisos por acción, bloqueo | Qué datos ve cada empresa (→ `empresas`) | — (transversal) | Sí |
| 3 | Empresas y sucursales (`empresas`) | Empresa, datos fiscales, sucursal, bodega, terminal; contexto de empresa | Existencias de bodega (→ `inventario`) | — | No (fases 2–3) |
| 4 | Clientes y CRM (`clientes`) | Ficha, identificación fiscal, contactos, segmentación, historial de atención | Saldos y crédito (→ `cxc`) | empresas | Parcial |
| 5 | Proveedores (`proveedores`) | Ficha del proveedor, condiciones comerciales | Deudas con proveedores (→ `cxp`) | empresas | No |
| 6 | Productos y catálogo (`productos`) | Producto, presentaciones, unidades y conversiones, precios, registro sanitario | Existencias (→ `inventario`) | empresas, proveedores | No |
| 7 | Inventario y almacenes (`inventario`) | Existencias por bodega, kardex, lotes, vencimientos, costeo | Precio de venta (→ `productos`) | empresas, productos | Parcial (repuestos de flota) |
| 8 | Compras y abastecimiento (`compras`) | Orden de compra, recepción, devolución a proveedor | Pago al proveedor (→ `cxp`/`tesoreria`) | proveedores, productos, inventario, cxp | No |
| 9 | Punto de venta (`pos`) | Interfaz de venta rápida, turno de terminal, arqueo de terminal | Reglas de la venta (→ `ventas`) | ventas, tesoreria | No |
| 10 | Ventas (`ventas`) | Documento de venta, cotización, devolución de cliente | Documento fiscal (→ `facturacion`) | clientes, productos, inventario, tesoreria, cxc, facturacion | No |
| 11 | Facturación electrónica (`facturacion`) | DTE: generación, firma, transmisión, contingencia, estados fiscales | Totales y precios (los recibe de `ventas`) | clientes, empresas | No |
| 12 | Cuentas por cobrar (`cxc`) | Créditos, límites, saldos, abonos, mora, estado de cuenta | Movimiento de efectivo (→ `tesoreria`) | clientes, tesoreria | No |
| 13 | Cuentas por pagar (`cxp`) | Obligaciones con proveedores, vencimientos, pagos | Recepción de mercadería (→ `compras`) | proveedores, tesoreria | No |
| 14 | Tesorería y caja (`tesoreria`) | Cajas, ingresos y egresos, bancos | Asientos contables (→ `contabilidad`) | empresas | Parcial (cobros y gastos operativos) |
| 15 | Contabilidad (`contabilidad`) | Catálogo de cuentas, partidas desde eventos de otros dominios, periodos | Operar caja o inventario | tesoreria, cxc, cxp | No |
| 16 | Gestión de agricultores (`agricultores`) | Perfil productivo del cliente agricultor | Datos comerciales (→ `clientes`) | clientes | No |
| 17 | Fincas y parcelas (`fincas`) | Finca, parcela, superficie, georreferencia | Cultivo sembrado (→ `cultivos`) | agricultores | No |
| 18 | Cultivos y ciclos (`cultivos`) | Cultivo, variedad, ciclo y etapas por parcela | Tratamientos (→ `aplicaciones_agricolas`) | fincas | No |
| 19 | Asistencia técnica (`asistencia_tecnica`) | Visitas, diagnósticos, recomendaciones con responsable | Venta de lo recomendado (→ `ventas`) | agricultores, fincas, cultivos, productos | No |
| 20 | Aplicaciones agrícolas (`aplicaciones_agricolas`) | Aplicación de insumos por parcela y ciclo; dosis, carencia, reingreso | Descontar existencias (pide a `inventario`) | cultivos, fincas, productos, inventario | No |
| 21 | Recursos humanos (`rrhh`) | Empleados, puestos, asistencia, planilla | Usuarios del sistema (→ `seguridad`) | empresas | No |
| 22 | Logística y distribución (`logistica`) | Servicios de transporte, ubicaciones, flota, conductores, incidencias, mantenimiento | Cobro del servicio (→ `tesoreria`) | clientes, inventario, tesoreria, empresas | Sí |
| 23 | Reportes e inteligencia (`reportes`) | Consultas de solo lectura, indicadores, exportaciones | Escribir datos de negocio | lectura de todos | Sí |
| 24 | Automatización e inteligencia agrícola (`automatizacion`) | Reglas automáticas, alertas; luego recomendaciones | Decidir dosis sin información técnica validada | logistica, inventario, clientes, cultivos | Sí (alertas) |
| 25 | Sincronización y offline (`sincronizacion`) | Bandeja de salida, identificadores globales, conflictos, idempotencia | Reglas de negocio (reaplica casos de uso) | empresas | No |
| 26 | API e integraciones (`api`) | API REST versionada, conectores | Reglas de negocio (llama a servicios) | — | No |
| 27 | Respaldos y recuperación (`respaldos`) | Copias verificables, restauración segura, respaldo automático | Sincronizar instalaciones | — | Sí |
| 28 | Auditoría y trazabilidad (`auditoria`) | Bitácora de solo inserción, evidencias con SHA-256 | Decidir si una operación es válida | — (transversal) | Sí |

Transversales (cualquier dominio puede usarlos): `administracion`, `seguridad`, `auditoria`.

### Correspondencia con el código actual

| Servicio (`app/services/`) | Dominio | Módulo web (`app/modulos/`) |
|---|---|---|
| `configuracion`, `inicializacion` | administracion | `admin`, `auth` (instalación) |
| `usuarios` | seguridad | `auth`, `admin` |
| `auditoria`, `archivos` | auditoria | `admin` (auditoría), `archivos` |
| `respaldos` | respaldos | `admin` (respaldos) |
| `clientes` | clientes | `clientes` |
| `ubicaciones`, `flota`, `servicios`, `incidencias`, `mantenimiento` | logistica | `ubicaciones`, `flota`, `servicios`, `incidencias`, `mantenimiento` |
| `inventario` | inventario | `inventario` |
| `finanzas` | tesoreria | `finanzas` |
| `alertas` | automatizacion | `alertas`, `panel` |
| `reportes` | reportes | `reportes`, `panel` |

### Ubicación futura del código

Mientras un dominio tenga pocos archivos se mantiene la estructura actual (`app/models/<dominio>.py`,
`app/services/<dominio>.py`, `app/modulos/<dominio>/`). Cuando un dominio supere ~3 servicios o ~5 modelos se
agrupará en subpaquetes (`app/services/ventas/…`) sin cambiar las reglas de capa. Los nombres de tabla no cambian.

## 2. Módulos implementados (detalle funcional)

Permisos entre corchetes. El rol **Administrador** tiene todos; **Supervisor** todos menos administración del
sistema; **Operador logístico** opera servicios, evidencias e incidencias; **Consulta** solo lectura.

### Panel
Indicadores calculados en tiempo real: servicios abiertos, en tránsito, atrasados, entregados del mes, vehículos
disponibles, conductores activos, incidencias abiertas, cobrado y gastado del mes; gráfico por estado y alertas
prioritarias. Al abrirlo se recalculan alertas y, si corresponde, se crea el respaldo automático diario.

### Servicios logísticos [servicios.*]
- Alta con cliente, tipo, prioridad, origen/destino, carga (peso, volumen, bultos, fragilidad), precio y programación.
- Código correlativo anual configurable (`RV-2026-00001`).
- Flujo: pendiente → programado → asignado → en tránsito → (con incidencia) → entregado; suspendido y cancelado con motivo.
- Asignación validada: vehículo operativo, capacidad, volumen, licencia según tipo de vehículo y vigente hasta el fin,
  choques de horario de vehículo y conductor, mantenimientos bloqueantes.
- Seguimiento: salida, llegada, observaciones; la entrega exige nombre de quien recibe.
- Servicios entregados/cancelados no se editan; reapertura con permiso específico y motivo detallado.
- Historial completo de eventos; exportación CSV con filtros.

### Clientes [clientes.*]
Persona natural o empresa, DUI/NIT normalizado y único, NRC, contacto, municipio. Ficha con servicios, saldo
pendiente, ubicaciones propias y documentos. Un cliente con historial no se elimina: se desactiva.

### Ubicaciones [ubicaciones.*]
Direcciones de origen/destino ligadas a un municipio (el departamento se deriva). Catálogo de municipios ampliable.

### Flota: vehículos y conductores [vehiculos.*, conductores.*]
Vehículos con capacidad, kilometraje (no puede disminuir), seguro y tarjeta de circulación; estados operativos
gestionados por servicios y mantenimiento. Conductores con licencia, categoría y vencimiento; los datos personales
requieren `conductores.datos_personales`.

### Mantenimiento [mantenimiento.*]
Programar, iniciar (bloquea el vehículo), consumir repuestos del inventario, completar (registra el gasto y el
próximo mantenimiento por fecha o km) y liberar el vehículo con permiso `mantenimiento.liberar`.

### Inventario operativo [inventario.*]
Repuestos e insumos de la flota. Existencias solo cambian por movimientos (entrada, salida, ajuste con permiso
`inventario.ajustar`); kardex con saldo resultante; nunca quedan negativas. *El inventario comercial de agroinsumos
con bodegas, lotes y vencimientos corresponde al dominio `inventario` ampliado (posterior a la multiempresa).*

### Incidencias [incidencias.*]
Registro ligado a servicio/vehículo/conductor; puede marcar el servicio «con incidencia». Para resolver/cerrar exige
acciones correctivas, solución, responsable y, en daños/entregas fallidas/accidentes, evidencia adjunta.

### Evidencias y documentos [archivos.*]
JPG, PNG, WEBP o PDF hasta 10 MB; se verifica la firma real del contenido; deduplicación por SHA-256; baja lógica con motivo.

### Cobros y gastos [finanzas.*]
Caja operativa: cobros por servicio (no pueden superar el saldo), gastos por categoría, anulación con motivo.
Distingue cotizado, devengado y cobrado. *No es contabilidad oficial ni facturación electrónica (dominios `contabilidad` y `facturacion`).*

### Alertas [alertas.*]
Atrasos, entregas próximas, servicios sin asignar, licencias, seguros y tarjetas por vencer, mantenimiento por fecha
o km, incidencias sin resolver y existencias bajas. Umbrales configurables. Sin duplicados; se resuelven solas
cuando desaparece la condición.

### Reportes [reportes.*]
Periodo configurable: servicios por estado, cumplimiento de entregas a tiempo, rankings por cliente, vehículo y
conductor, incidencias por tipo, resumen financiero. Exportación CSV y PDF.

### Administración [usuarios.admin, config.admin, auditoria.ver, respaldos.admin]
Usuarios (bloqueo temporal tras 5 intentos, cambio obligatorio de contraseña), roles con permisos editables,
configuración general, auditoría filtrable y respaldos (crear, descargar, verificar, restaurar).
