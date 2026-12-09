# Base de datos

Resumen operativo. El diseño completo está en [DATABASE_DESIGN.md](DATABASE_DESIGN.md) y sus documentos
complementarios (ER, diccionario, integridad, migraciones, multiempresa, offline).

- Motor por defecto: **SQLite** en `instance/ruta_verde.db` (WAL, claves foráneas activas).
- Producción multi-equipo o alto volumen: **PostgreSQL** mediante `DATABASE_URL=postgresql+psycopg://…` (requiere instalar el controlador).
- Esquema versionado con **Alembic** en `migrations/`. Revisión actual: **`a7f3c2d91b40`** (Fase 2, fundamentos
  de datos), sobre `83136e2cd7a5` (esquema inicial logístico).

## Tablas (28)

| Dominio | Tablas |
|---|---|
| Seguridad | `usuarios`, `roles` (permisos en JSON), `auditoria` |
| Configuración | `configuracion` (clave/valor) |
| Geografía | `departamentos`, `municipios`, `ubicaciones` |
| Comercial | `clientes` |
| Flota | `tipos_vehiculo`, `vehiculos`, `conductores` |
| Servicios | `tipos_servicio`, `niveles_fragilidad`, `servicios`, `servicio_eventos` |
| Operación | `incidencias`, `mantenimientos`, `mantenimiento_repuestos`, `inventario_items`, `inventario_movimientos`, `archivos` |
| Finanzas operativas | `cobros`, `gastos` |
| Sistema | `alertas` |
| Productos (Fase 2) | `unidades_medida` |
| Sincronización (Fase 2) | `instalacion`, `eventos_salida`, `claves_idempotencia` |

Relaciones: [ENTITY_RELATIONSHIP_MODEL.md](ENTITY_RELATIONSHIP_MODEL.md). Columnas:
[DATA_DICTIONARY.md](DATA_DICTIONARY.md). Dominio y alcance de cada tabla: `app/arquitectura.py → TABLAS`.

## Integridad (resumen de [DATA_INTEGRITY.md](DATA_INTEGRITY.md))

- Importes y cantidades exactos (enteros escalados, `DecimalEscalado`); nunca `FLOAT`.
- 51 `CHECK` (estados y tipos permitidos, rangos, coherencia); `UNIQUE` en códigos, documentos y `uuid`.
- Sin borrado en cascada: los registros con historia se desactivan o se anulan con motivo.
- `uuid` v7 en las tablas sincronizables y `version` con bloqueo optimista en maestros y documentos.
- Existencias: actualización condicional en SQL (`stock + delta >= 0`) en la misma transacción que el kardex.

## Migraciones

```powershell
flask db migrate -m "descripcion"   # genera; REVISAR el archivo antes de aplicarlo
flask db upgrade                    # aplica (hacer respaldo antes)
flask db check                      # verifica que modelos y esquema coincidan
```

Procedimiento completo, transformación de datos y restauración de respaldos de versiones anteriores:
[DATABASE_MIGRATIONS.md](DATABASE_MIGRATIONS.md).

## Base de datos antigua (MySQL)

`Base de datos.txt` conserva el script original MySQL (`RutaVerdeBD`).
Sus catálogos (departamentos, municipios, tipos de vehículo, fragilidades, tipos de servicio) se cargan en
`app/services/inicializacion.py`. Si existen datos operativos reales en esa base, se requiere un importador
(pendiente, ver MASTER_PROGRESS P-02).
