# Pruebas

```powershell
pip install -r requirements-dev.txt
python -m pytest                                        # toda la suite
python -m coverage run --source=app -m pytest; python -m coverage report
```

Cada prueba crea su propia carpeta `instance` y base SQLite temporales: nunca toca los datos reales.

## Resultado medido (2026-12-09, Python 3.14.6, Fase 2)

- **211 pruebas, 211 aprobadas** (155 de las fases 0–1, sin cambios en sus aserciones, + 56 nuevas: 37 de
  fundamentos de datos, 8 del modelo de datos, 6 de migración con datos, 5 de importación de módulos nuevos).
- **Cobertura de líneas: 83 %** (4 070 sentencias, 707 sin cubrir). Fase 1: 82 %. Módulos nuevos: `models/base`
  100 %, `models/sincronizacion` 100 %, `utils/identificadores` 100 %, `services/unidades` 97 %,
  `services/sincronizacion` 90 %, `services/respaldos` 89 %.

## Resultado medido (Fase 1)

- **155 pruebas, 155 aprobadas** (44 de la Fase 0 + 111 nuevas: 78 de arquitectura —65 de ellas son la prueba de importación, una por módulo—, 21 de núcleo y configuración, 12 de servicios de dominio).
- **Cobertura de líneas: 82 %** (3 839 sentencias, 699 sin cubrir), medida con coverage 7.18.0. Fase 0: 78 %.
- Áreas con menor cobertura: administración web (55 %), mantenimiento web (57 %), servicio de usuarios (60 %),
  edición web de flota (60 %).

## Contenido de la suite

| Archivo | Qué comprueba |
|---|---|
| `integration/test_auth_y_seguridad.py` | Instalación inicial, contraseñas débiles, login auditado, bloqueo por intentos, usuario inactivo, redirección abierta, cambio obligatorio de contraseña, **permisos en backend (403)**, logout por POST, **CSRF activo**, cabeceras |
| `unit/test_reglas_servicios.py` | Código correlativo, validaciones de fechas y ruta, asignación (capacidad, licencia, vencimiento, choques de horario, mantenimiento), flujo completo hasta entrega, transiciones inválidas, motivos obligatorios, edición bloqueada y reapertura |
| `unit/test_inventario_finanzas.py` | Decimal exacto en SQLite, kardex, **sin existencias negativas**, **sin cobros por encima del saldo**, anulación conservando historial, mantenimiento que consume inventario y genera gasto |
| `integration/test_flujos_web.py` | Flujo completo por HTTP (cliente → ubicación → servicio → asignación → entrega → evidencia → cobro → reporte CSV/PDF), baja lógica de clientes, cierre de incidencias con evidencia, ajustes restringidos, **48 pantallas sin errores**, alertas |
| `integration/test_respaldos_y_migraciones.py` | **Respaldo y restauración** (ida y vuelta), respaldo alterado rechazado, rutas seguras, **migraciones reproducibles** |
| `architecture/test_arquitectura.py` | Importación de cada módulo, **sin ciclos** (grafo y arranque limpio), reglas de capas, servicios sin objetos web, núcleo aislado, **rutas sin escrituras directas**, commits solo en servicios declarados, 28 dominios y grafo acíclico, dependencias entre dominios, registro de módulos/menú/permisos, rutas protegidas por sesión |
| `unit/test_nucleo_y_configuracion.py` | Selección de entorno, configuración insegura rechazada, clave generada, una sola instancia de extensiones, jerarquía de errores, manejo centralizado (rollback, conflicto sin detalles, sin redirección externa), contexto web/consola/sistema, unidad de trabajo |
| `unit/test_fundamentos_datos.py` | Dinero y cantidades exactos, redondeo, **conversión de unidades** (exacta, redondeo único, magnitudes distintas rechazadas), UUID v7, `CHECK` por SQL directo, FK activas, borrado con historial impedido, **sin cambios parciales tras un fallo**, **edición concurrente** (409), bandeja de salida (se confirma y se revierte con la operación), **idempotencia** |
| `architecture/test_modelo_datos.py` | Cada tabla declarada (dominio, alcance), `uuid` y versión donde corresponde, **sin cascadas**, **sin FLOAT**, FK indexadas, **diagrama ER = FK reales**, diccionario cubre cada columna |
| `integration/test_migracion_fase2.py` | Migración sobre base poblada (24 tablas) **sin perder ningún valor**, servicios sobre datos migrados, detención sin cambios ante datos inválidos, ida y vuelta, **restaurar respaldo anterior lo migra**, respaldo de versión más nueva rechazado |
| `unit/test_servicios_de_dominio.py` | Reglas movidas de las rutas a servicios: documento de cliente único, bajas, municipios, kilometraje y baja de vehículos, DUI único, gastos, mantenimiento → gasto vía finanzas, inventario, seguimiento de incidencias, alertas, configuración |

## Verificación manual realizada

Servidor waitress real sobre base temporal: instalación inicial y login por HTTP con token CSRF, panel y
pantallas principales con respuesta 200, fuentes de iconos servidas localmente y respaldo automático diario
creado al abrir el panel.

Fase 1 (configuración `produccion`, carpeta `instance` temporal): instalación y login 302; panel, clientes,
vehículos, configuración y reportes 200; URL inexistente 404 con página propia; alta de cliente 302; documento
duplicado rechazado con su mensaje; POST sin CSRF 400; menú generado desde el registro. `flask db check`: sin
diferencias entre modelos y migraciones.

Fase 2: servidor waitress con base creada **solo por migraciones** (`a7f3c2d91b40`): instalación y login
302; alta y edición de cliente (versión 1 → 2, `uuid` v7 asignado); alta de ubicación; panel, cliente,
servicios, vehículos, inventario, finanzas y respaldos 200; 20 unidades de medida cargadas.

## Pendiente

Pruebas de interfaz en navegador, concurrencia (doble envío simultáneo en PostgreSQL), aislamiento multiempresa
(Fase 3), sincronización offline y rendimiento con volumen.
