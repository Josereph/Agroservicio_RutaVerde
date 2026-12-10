# MASTER PROGRESS — Agroservicio Ruta Verde ERP

> Al retomar: lee este archivo, ejecuta `git status`, `git branch -vv` y `python -m pytest`,
> y continúa desde **"Siguiente paso exacto"**.

Estados: `NOT STARTED` · `IN PROGRESS` · `IMPLEMENTED` · `TESTED` · `VERIFIED` · `BLOCKED`

- **IMPLEMENTED**: existe interfaz, lógica, base de datos, validaciones y permisos.
- **TESTED**: además tiene pruebas automatizadas que pasan.
- **VERIFIED**: además se comprobó en ejecución real (servidor + HTTP) y cumple los criterios de aceptación.

Última actualización: **2026-12-09** · Rama de trabajo: **`ERP_Desarrollo`** (única rama del ERP; un commit por hito).

**Estado Git.** Las fases 0, 1 y 2 están confirmadas en un commit de `ERP_Desarrollo`, que nace de `7491b6d`
(`main`) y se publicó en `origin`. Las ramas locales por fase se eliminaron (no tenían commits propios).
`main` y `develop` no se modificaron; el PR hacia `develop` queda a decisión del responsable.

---

## Siguiente paso exacto

1. Abrir el PR de `ERP_Desarrollo` hacia `develop` cuando el responsable lo decida.
2. Rotar la contraseña de MySQL que quedó publicada en el historial (SECURITY.md → H-01).
3. Confirmar el factor de la manzana (Decisiones pendientes, punto 6).
4. Seguir los **hitos** de docs/ROADMAP.md (enfoque decidido el 2026-12-09: producto comercial, piloto en el agro
   propio, venta primero, logística como complemento). H1–H4, H6 y H9 terminados; H5 preparado; H7 (créditos) descartado: no hay ventas ni compras al
   crédito. Siguiente: **poner en marcha el piloto** según [docs/PILOTO.md](docs/PILOTO.md), instalado con
   [docs/INSTALACION.md](docs/INSTALACION.md), y ajustar lo observado. Probar el instalador en una PC limpia.
   En paralelo, gestionar las credenciales de Hacienda para H8. Al final: revisiones de documentación del
   responsable (recibidas el 2026-12-09).

---

## Resumen por fase (plan de 32 fases; ver docs/ROADMAP.md)

| Fase | Nombre | Estado | Evidencia |
|---|---|---|---|
| 0 | Auditoría y recuperación | **VERIFIED** | 44 pruebas, 78 % cobertura, ejecución real con waitress, migración reproducible |
| 1 | Arquitectura empresarial | **VERIFIED** (sin commit, pendiente de autorización) | 155 pruebas (78 de arquitectura), 82 % cobertura, ejecución real en configuración de producción, `flask db check` sin diferencias, ADR 0001–0010 |
| 2 | Diseño y fundamentos de la base de datos | **VERIFIED** (sin commit, pendiente de autorización) | 211 pruebas (56 nuevas), 83 % cobertura, migración con datos sin pérdida, servidor real sobre base migrada, `flask db check` sin diferencias, ADR 0011–0015, 7 documentos de datos |
| H1 | Estructura empresarial (multiempresa mínima) | **TESTED** | Empresa, sucursales, bodegas, cajas con correlativo propio; 10 pruebas; ADR-0016 |
| H2 | Catálogo de productos | **TESTED** | Productos, presentaciones, precios con IVA, códigos de barra, búsqueda; 13 pruebas |
| H3 | Inventario comercial y compras | **TESTED** | Existencias por bodega y lote, kardex, FEFO, vencidos no vendibles, sin negativos (CHECK + UPDATE condicional), costo promedio ponderado, inventario inicial, ajustes por conteo, proveedores, compras con IVA de CCF y anulación; 18 pruebas |
| H6 | Entregas de ventas | **TESTED** | La entrega es un servicio de la logística enlazado a la venta: cliente y dirección (existentes o nuevos), punto de despacho de la sucursal, carga con peso calculado, lista de entregas, anulación coordinada; prueba de migración H1–H6 con datos reales; 8 pruebas |
| H5 | Preparación del piloto | **TESTED** (código) · piloto real pendiente | Panel comercial, reporte de ventas por producto con margen (CSV), importación del catálogo, precios e inventario inicial desde CSV con revisión previa, pie del ticket configurable, guía docs/PILOTO.md; 10 pruebas |
| H4 | Punto de venta y caja | **TESTED** | Ventas de contado con correlativo por caja, IVA incluido desglosado, pagos mixtos sin crédito, descuentos con permiso, venta sin duplicados (clave de idempotencia), anulación con turno abierto, turnos con arqueo por denominación, ticket 80 mm y hoja carta, rol Cajero; 15 pruebas. Pantalla del POS sin prueba en navegador |
| H9 | Producción comercial (1.0.0) | **TESTED** · instalador **VERIFIED** en esta PC | Instalador de Windows (instalar, iniciar, detener, diagnóstico, actualizar, desinstalar) probado de punta a punta sobre el zip extraído; empaquetador con SHA-256 y modo sin internet; `flask rv diagnostico`; importación de clientes desde CSV; docs/MANUAL.md y docs/INSTALACION.md; 13 pruebas. Falta probar en una PC limpia |
| H4b | Devoluciones de clientes | **TESTED** | Parciales o totales, con o sin caja abierta, reintegro proporcional exacto, reingreso al lote con el costo de venta o dañado, arqueo y reportes netos, comprobante; migración `c93c6ba5ecbd` probada en ida y vuelta; 12 pruebas |
| H4c | Precios mayoristas, descuentos y especiales | **TESTED** | Prioridad especial > mayoreo (cliente mayorista o cantidad mínima) > normal, descuento % del cliente, cotización en el POS (probada en Chrome sin interfaz) y recálculo en el servidor, tarifa en la línea, importación del mayoreo; migración `2f58a4439d90` probada en ida y vuelta; 16 pruebas |
| H3b | Conteo físico | **TESTED** | Instantánea por bodega y categoría, hoja a ciegas, captura parcial, ajuste por diferencia sobre la existencia actual (respeta ventas durante el conteo), por lote, todo o nada, cancelación; migración `b952e003fa73` probada en ida y vuelta; 11 pruebas |
| H7 | Créditos | **DESCARTADO** | El negocio no vende ni compra al crédito (decisión 2026-12-09) |
| 4–32 | Dominios comerciales, fiscales, agrícolas, integración, calidad | NOT STARTED | Bloques y orden en docs/ROADMAP.md |

---

## Fase 2 — Diseño y fundamentos de la base de datos

| Tarea | Estado | Evidencia |
|---|---|---|
| Auditoría del modelo (24 tablas, 15 hallazgos, clasificación por entidad) | VERIFIED | docs/DATABASE_DESIGN.md §1 |
| Estándares: identificadores, fechas, precisión, integridad | VERIFIED | DATABASE_DESIGN §3; ADR 0011–0013; `test_modelo_datos.py` |
| `uuid` v7 (21 tablas) y versión optimista (16 tablas) | VERIFIED | `test_tablas_sincronizables_…`, `test_edicion_concurrente_…` (409 en la web) |
| 51 `CHECK` (38 nuevos), sin cascadas, sin FLOAT | VERIFIED | `test_restricciones_check_…` por SQL directo; `test_sin_eliminaciones_en_cascada_…`; `test_sin_punto_flotante_…` |
| Unidades de medida y conversión exacta | TESTED | `unidades_medida` (20), `test_conversiones_exactas` y relacionadas |
| Bandeja de salida transaccional | TESTED | `test_evento_se_confirma/revierte_con_la_operacion`; **sin emisión desde servicios** (OFFLINE_DATA_MODEL §6) |
| Idempotencia | TESTED | `test_clave_de_idempotencia_…`, `test_clave_queda_libre_si_la_operacion_se_revierte` |
| Clasificación multiempresa de cada tabla | VERIFIED | `TABLAS`; `test_cada_tabla_esta_declarada_…`; MULTITENANT_DATA_MODEL.md |
| Diseño de dominios futuros (productos, inventario, compras, ventas/POS, finanzas, DTE, agricultura, asistencia técnica) | IMPLEMENTED (diseño) | DATABASE_DESIGN §5; ER §3. **Sin tablas**: cada uno en su fase |
| Migración `a7f3c2d91b40` sin pérdida de datos | VERIFIED | `test_migracion_conserva_todos_los_datos_existentes` (24 tablas pobladas, cada valor comparado), ida y vuelta, detención ante datos inválidos |
| Respaldos de esquema anterior/posterior | VERIFIED | `test_restaurar_respaldo_anterior_…`, `test_respaldo_de_version_mas_nueva_…` |
| Logística preservada | VERIFIED | 155 pruebas previas sin cambios de aserciones; servidor real sobre base creada por migraciones |
| Documentación ↔ modelo | VERIFIED | `test_diagrama_er_coincide_con_las_claves_foraneas`, `test_documentacion_cubre_todas_las_tablas` |

Pruebas existentes modificadas: ninguna aserción. `tests/integration/test_migracion_fase2.py` es nuevo.

## Fase 1 — Arquitectura empresarial

| Tarea | Estado | Evidencia |
|---|---|---|
| Auditoría de la arquitectura recuperada | VERIFIED | docs/ARCHITECTURE.md §1 (7 hallazgos) |
| Monolito modular, 4 capas y reglas de dependencia | VERIFIED | `app/arquitectura.py`; `test_capas_respetan_dependencias_permitidas`, `test_servicios_no_usan_objetos_de_presentacion`, `test_nucleo_solo_depende_…` |
| Lógica y persistencia fuera de las rutas (12 módulos) | VERIFIED | `test_presentacion_no_escribe_en_la_base_de_datos`; prueba negativa: una escritura inyectada la hace fallar |
| Unidad de trabajo / transacciones | VERIFIED | `app/nucleo/transaccion.py`; `test_unidad_de_trabajo_*`, `test_solo_los_servicios_declarados_confirman_transacciones` |
| Manejo centralizado de errores | VERIFIED | `app/nucleo/manejo_errores.py`; 3 pruebas (rollback, conflicto sin detalles, redirección segura) + 404 propio en ejecución real |
| Configuración por entorno validada | VERIFIED | `RUTAVERDE_ENV`, `.env`; 7 pruebas; arranque real con `produccion` |
| Contexto de operación (auditoría web/consola) | VERIFIED | `app/nucleo/contexto.py`; `test_comandos_de_consola_se_auditan_con_origen_consola` |
| Corrección de escritura entre dominios (mantenimiento → finanzas) | VERIFIED | `test_mantenimiento_programado_y_gasto_a_traves_de_finanzas` |
| Registro de módulos y menú | VERIFIED | `app/modulos/registro.py`; `test_registro_…`, `test_menu_…`, menú verificado por HTTP |
| Sin dependencias circulares | VERIFIED | `test_grafo_de_importaciones_internas_sin_ciclos`, `test_sin_importaciones_circulares_en_nivel_superior` |
| 28 dominios: responsabilidad, límites, relaciones | VERIFIED | docs/MODULES.md §1; `test_veintiocho_dominios_…`, `test_grafo_de_dominios_sin_ciclos` |
| Contratos entre dominios | IMPLEMENTED (documentados; los existentes probados) | docs/DATA_FLOW.md |
| Principios offline-first | IMPLEMENTED (diseño) | docs/OFFLINE_FIRST.md, ADR-0007 |
| Preparación multiempresa | IMPLEMENTED (diseño + campos reservados en el contexto) | ADR-0008 |
| Arquitectura de seguridad | VERIFIED | docs/SECURITY_ARCHITECTURE.md, ADR-0009; pruebas listadas en su §10 |
| Funcionalidad de la Fase 0 preservada | VERIFIED | 44 pruebas originales aprobadas sin cambios de comportamiento; mismas URL y pantallas |

Cambios en pruebas existentes: `tests/conftest.py` confirma tras `inicializar_datos()` (que ya no confirma por sí
misma). Ninguna aserción de la Fase 0 se modificó.

## Fase 0 — Auditoría y recuperación

| Tarea | Estado | Evidencia |
|---|---|---|
| Auditoría de código, ramas, historial y respaldos | VERIFIED | Ver "Diagnóstico de Fase 0" abajo |
| Mover trabajo sin commitear fuera de `main` | VERIFIED | Rama local `ERP_Fase0_Recuperacion` |
| `.gitignore` (venv, pycache, BD, secretos, uploads) | VERIFIED | `.pyc` y `instance/app.db` dejaron de versionarse |
| Colisión `Base De Datos.txt` / `Base de datos.txt` | VERIFIED | Se quitó del índice el duplicado vacío; el script SQL se conserva |
| Fábrica de la app, extensiones, configuración sin secretos | VERIFIED | `create_app` arranca; clave secreta en `instance/secret_key` o `SECRET_KEY` |
| Migraciones Alembic reproducibles | VERIFIED | `test_migraciones_reproducibles`, `flask db check` sin diferencias |
| Capa web modular (14 blueprints) | VERIFIED | `test_todas_las_pantallas_responden` (48 URL) + prueba HTTP real |
| Pruebas automatizadas iniciales | VERIFIED | 44 pruebas, 78 % de cobertura (coverage 7.18.0) |
| Respaldo y restauración | VERIFIED | `test_respaldo_y_restauracion`, `test_respaldo_alterado_se_rechaza` |
| Documentación base | IMPLEMENTED | README + docs/ |

## Módulos recuperados (dominio logístico original)

| Módulo | Estado | Pruebas principales |
|---|---|---|
| Autenticación, instalación inicial, bloqueo por intentos | VERIFIED | `test_auth_y_seguridad.py` |
| Usuarios, roles y permisos por acción (backend) | TESTED | `test_permisos_validados_en_backend` |
| Auditoría de operaciones y accesos | TESTED | `test_login_correcto_y_auditado` |
| Configuración general | TESTED | recorrido de pantallas |
| Clientes (DUI/NIT normalizado, baja lógica con historial) | TESTED | `test_flujo_logistico_completo`, `test_cliente_con_historial_se_desactiva` |
| Ubicaciones y catálogo geográfico | TESTED | `test_flujo_logistico_completo` |
| Vehículos y conductores (licencias, documentos) | TESTED | `test_reglas_servicios.py` |
| Servicios logísticos (estados, asignación, seguimiento, reapertura) | VERIFIED | `test_reglas_servicios.py` (15 pruebas) + flujo web |
| Evidencias/documentos (firma real del archivo, SHA-256) | TESTED | flujo web: rechaza contenido falso |
| Incidencias (cierre con condiciones) | TESTED | `test_incidencia_requiere_evidencia_para_cerrar` |
| Mantenimiento (bloqueo y liberación del vehículo) | TESTED | `test_mantenimiento_consume_inventario_y_genera_gasto` |
| Inventario operativo de flota (kardex, sin negativos) | TESTED | `test_inventario_finanzas.py` |
| Cobros y gastos operativos (anulación con motivo) | TESTED | `test_cobro_no_supera_saldo`, `test_anulacion_conserva_registro` |
| Alertas automáticas | TESTED | `test_alertas_licencia_y_vehiculo` |
| Reportes con exportación CSV y PDF | TESTED | flujo web (PDF válido) |
| Respaldos (crear, verificar, restaurar, automático diario) | VERIFIED | pruebas + respaldo automático observado en ejecución real |

## Dominios del ERP objetivo

Los 28 dominios, con responsabilidad, límites, dependencias y estado, están en
[docs/MODULES.md](docs/MODULES.md) §1 y declarados en `app/arquitectura.py`. Existen hoy (total o parcialmente):
administración, seguridad, clientes, inventario (flota), tesorería (caja operativa), logística, reportes,
automatización (alertas), respaldos y auditoría. Facturación electrónica: **BLOCKED** hasta contar con
documentación técnica vigente, credenciales del ambiente de pruebas y certificado de Hacienda.

---

## Diagnóstico de Fase 0 (2026-12-09)

**Ramas.** `main` (estable) ← `develop` (integración) ← `Gestion_*` (módulos). `develop` estaba 1 commit detrás de `main`
(commit `7491b6d` hecho directamente en `main`). `Gestion_Conductores` es una línea antigua con historial reescrito
(114 commits divergentes) cuyo contenido ya fue superado: **no debe fusionarse**. `Gestion_Evidencia_Documentacion`
solo aporta `.pyc` y un ajuste de sidebar ya presente. `base`, `Gestion_Servicio`, `Gestion_Ubicaciones`, `Gestion_Vehiculos`
están totalmente integradas.

**Estado encontrado.** Había una refactorización sin commitear sobre `main` (23-oct-2026, con respaldo
`instance/backups/codigo_original_2026-10-23.zip`): modelos nuevos en `app/models/`, servicios de negocio en
`app/services/`, permisos y recursos estáticos locales. Quedó a medias: `app/models.py` borrado pero `routes.py` y
`__init__.py` seguían usando el modelo antiguo → **la aplicación no arrancaba** (`SQLALCHEMY_DATABASE_URI` ausente e
importaciones rotas).

**Recuperado.** Toda la capa de dominio de la refactorización (modelos, servicios, permisos, tipos decimales exactos,
catálogos del script MySQL). Se construyó la capa web que faltaba y se retiró el código antiguo inutilizable
(`routes.py`, plantillas `layouts/` y `Modules/`, CSS/JS asociados), que sigue disponible en `main`, en el historial y en el zip.

**Problemas encontrados y corregidos.** Contraseña MySQL en el código; sin autenticación ni CSRF; `.pyc` y BD versionados;
colisión de nombres por mayúsculas; dependencias de CDN (no funcionaba sin internet); sin migraciones; sin pruebas;
evidencias guardadas en `static/` (públicas sin sesión).

## Problemas conocidos

| ID | Descripción | Impacto | Plan |
|---|---|---|---|
| P-01 | La contraseña de MySQL sigue en el historial de Git remoto | Seguridad | Rotarla; reescribir historial solo con autorización |
| P-02 | No hay importador de los datos del sistema MySQL antiguo | Migración de datos | Script de importación en Fase 1 si existen datos reales |
| P-03 | Las 3 evidencias antiguas siguen en `app/static/uploads/evidencias` (públicas) | Privacidad | Moverlas a `instance/uploads` con el importador |
| P-04 | Doble cobro simultáneo: la validación de saldo no bloquea la fila | Bajo en SQLite (escrituras serializadas); relevante en PostgreSQL | `SELECT … FOR UPDATE` / clave de idempotencia en Fase 3 |
| P-05 | Interfaz no revisada visualmente en navegador por el agente (solo HTTP) | UX | Revisión manual del equipo |
| P-06 | Sin aislamiento multiempresa todavía | Requisito comercial | Fase 3 (ADR-0008, ADR-0015) |
| P-07 | ~~Fases 0–2 sin commit~~ | Resuelto | Confirmadas en `ERP_Desarrollo` y publicadas en `origin` |
| P-08 | Cobertura baja en administración web (55 %), mantenimiento web (57 %), usuarios (60 %) | Regresiones no detectadas | Ampliar pruebas al tocar esos módulos |
| P-09 | Las pruebas de arquitectura son estáticas (no ven `getattr` ni importaciones dinámicas) | Violaciones ocultas | Revisión en PR; evitar importaciones dinámicas fuera de `registro.py` |
| P-10 | No hay base de producción real para probar la migración | La compatibilidad se probó con una base sintética de las 24 tablas | Ejecutar DATABASE_MIGRATIONS §5 sobre una copia antes de la primera instalación real |
| P-11 | Los servicios aún no emiten eventos a la bandeja de salida | Sin efecto hoy (no hay sincronización) | Conectar en la fase de sincronización, después de la Fase 3 |
| P-12 | En SQLite, las DDL de la migración no son totalmente transaccionales | Fallo a mitad exige restaurar respaldo | Validación previa + respaldo obligatorio antes de migrar (DATABASE_MIGRATIONS §3, §5) |

## Decisiones pendientes (requieren al responsable)

1. ~~Autorizar commit/push~~ **Decidido (2026-12-09):** una sola rama `ERP_Desarrollo`, un commit por hito, push
   autorizado. Pendiente: cuándo abrir el PR hacia `develop`.
2. **Rotar la contraseña** de MySQL expuesta; decidir si se reescribe el historial (operación destructiva).
3. ¿Existen datos reales en la base MySQL antigua que deban importarse?
4. Credenciales de ambiente de pruebas de Hacienda (DTE) para el dominio de facturación.
5. ~~Modelo de despliegue comercial~~ **Decidido (2026-12-09):** una instalación por cliente primero; la
   plataforma central compartida queda para después (el diseño la sigue soportando).
6. Factor de la **manzana** (6 987.37 m², marcado inexacto) y de la vara cuadrada: confirmar el valor usado.
7. Método de costeo del inventario comercial (promedio ponderado o PEPS por lote).
