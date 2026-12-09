# Hoja de ruta

El plan tiene **32 fases**. Cada fase se desarrolla en su propia rama (ver [DEVELOPMENT.md](DEVELOPMENT.md)) y
solo se da por terminada con pruebas y evidencias registradas en [MASTER_PROGRESS.md](../MASTER_PROGRESS.md).
El alcance exacto de cada fase lo fija su propia especificación; esta hoja de ruta ordena los bloques de trabajo
conocidos según las dependencias entre dominios ([DEPENDENCIES.md](DEPENDENCIES.md)).

## Fase 0 — Auditoría y recuperación · VERIFIED
Rama `ERP_Fase0_Recuperacion`. Aplicación estable, ejecutable, probada y documentada.

## Fase 1 — Arquitectura empresarial · rama `ERP_Fase1_Arquitectura`
Monolito modular por dominios, cuatro capas con reglas verificadas por pruebas, unidad de trabajo, manejo
centralizado de errores, configuración por entorno, contexto de operación, registro de módulos, 28 dominios
definidos, contratos entre dominios, principios offline-first, estrategia multiempresa y de seguridad (ADR 0001–0010).

## Fase 2 — Diseño y fundamentos de la base de datos · rama `ERP_Fase2_BaseDatos`
Auditoría del modelo, estándares (identificadores, fechas, precisión, integridad), `uuid` v7 y versión optimista,
51 `CHECK`, unidades de medida, bandeja de salida e idempotencia, clasificación multiempresa de cada tabla y
diseño de todos los dominios futuros ([DATABASE_DESIGN.md](DATABASE_DESIGN.md), ADR 0011–0015).

## Fase 3 — Multiempresa y sucursales
Según [ADR-0008](adr/0008-estrategia-multiempresa.md):
1. Modelo `Empresa` (NIT, NRC, actividad económica, dirección) y `Sucursal`, `Bodega`, `Terminal`.
2. Migración que añade `empresa_id` (NOT NULL) a toda tabla operativa y asigna la empresa existente.
3. `ContextoOperacion.empresa_id/sucursal_id` resueltos al iniciar sesión; filtro automático por empresa en
   consultas ORM y validación de pertenencia en servicios.
4. Usuario ↔ empresas y sucursales permitidas; selector de sucursal.
5. **Pruebas de aislamiento**: ningún usuario lee ni modifica datos de otra empresa (URL directa, formularios,
   exportaciones).
6. Parámetros por empresa (moneda, documentos, prefijos).
7. FK compuestas `(empresa_id, id)` y `UNIQUE` por empresa según [MULTITENANT_DATA_MODEL.md](MULTITENANT_DATA_MODEL.md)
   (`uuid` y bandeja de salida ya existen desde la Fase 2).
8. Importador opcional de la base MySQL antigua (si hay datos reales).

## Enfoque del producto (decidido el 2026-12-09)

- **Producto comercial**, listo para instalar cuando aparezca un cliente.
- **Piloto:** el agroservicio propio, con uso diario real. Ahí se valida todo antes de darlo por terminado.
- **Núcleo:** venta de insumos. La entrega (logística existente) es un complemento distintivo, integrado como
  «entrega de una venta», no como el centro del sistema.
- **Sin fecha límite:** se avanza por hitos, cada uno usable de punta a punta (datos, servicio, pantalla,
  pruebas y revisión en navegador) y confirmado con commit y PR propio.

## Hitos en orden de prioridad

| # | Hito | Contenido | Criterio de terminado |
|---|---|---|---|
| H0 | Proteger el trabajo | Commits de las fases 0–2 en sus ramas, PR por fase hacia `develop` | Ramas con su historial; nada pendiente sin confirmar |
| H1 | Multiempresa mínima (Fase 3) | Una empresa por instalación con sus sucursales y bodegas; `empresa_id`/`sucursal_id`, FK compuestas y `UNIQUE` por empresa | Pruebas de aislamiento; **sin** plataforma central |
| H2 | Catálogo | Productos, categorías, marcas, presentaciones (saco, galón…), códigos de barra, listas de precio | Catálogo real del agro cargado |
| H3 | Inventario | Existencias por bodega, lotes y **vencimientos**, entradas, ajustes, conteo físico, kardex | Inventario físico del agro cuadra con el sistema |
| H4 | Punto de venta y caja | Venta rápida, formas de pago, apertura/cierre/arqueo de caja, devoluciones | Un día completo de ventas registrado sin incidentes |
| **H5** | **Piloto en el agro propio** | Uso diario real; respaldos; ajustes según lo observado | Semanas de operación sin pérdida de datos |
| H6 | Entrega de ventas | Venta → servicio logístico (flota existente) | Entregas reales registradas desde la venta |
| H7 | Compras y proveedores; crédito (CxC/CxP) | Según prioridad observada en el piloto | |
| H8 | Facturación electrónica DTE | **Bloqueado**: credenciales y documentación vigente de Hacienda (gestionar desde ya, en paralelo) | Documentos procesados con sello en ambiente de pruebas |
| H9 | Producción comercial | Instalador Windows, manual, importación de datos de un cliente nuevo | Instalación en un equipo limpio en menos de una hora |
| Después | Agricultura y asistencia técnica, contabilidad, reportes/BI, RR. HH., sincronización con plataforma central | Solo cuando un cliente o el piloto lo justifique | |

El diseño de todos los dominios ya existe ([DATABASE_DESIGN.md](DATABASE_DESIGN.md) §5); el orden anterior decide
**cuándo** se construyen, no cambia el diseño.
