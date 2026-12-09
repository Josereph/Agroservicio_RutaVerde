# Modelo de datos multiempresa

Estrategia: [ADR-0008](adr/0008-estrategia-multiempresa.md) (base compartida con `empresa_id`, compatible con una
instalación por cliente). Clasificación de tablas: [ADR-0015](adr/0015-alcance-de-tablas-multiempresa.md).

**Actualización H1 ([ADR-0016](adr/0016-una-empresa-por-instalacion.md)).** Existen `empresas`, `sucursales`,
`bodegas` y `puntos_venta`; cada instalación atiende a una empresa. El resto de este documento (columnas
`empresa_id`, FK compuestas, filtro ORM) se aplicará cuando exista la plataforma central compartida.

**Estado.** En la Fase 2 **no se agregó `empresa_id`** a ninguna tabla. Lo implementado es la **clasificación**
de cada tabla (declarada en `app/arquitectura.py → TABLAS` y verificada por
`test_cada_tabla_esta_declarada_con_dominio_y_alcance`) y las piezas que no dependen de ella (identidad global,
eventos con `empresa_id`/`sucursal_id` tomados del contexto). La separación funcional es la **Fase 3**.

## 1. Los dos modelos de despliegue con un solo esquema

| Despliegue | Empresas en la base | Cómo funciona |
|---|---|---|
| Una instalación por agroservicio | 1 (con N sucursales) | Mismo esquema; todas las filas con la misma `empresa_id`. La instalación local sincroniza con el central si se contrata |
| Plataforma central compartida | N | Filtro obligatorio por `empresa_id`; consolidación de los eventos de cada instalación por `uuid` |

No se crean dos esquemas: la diferencia es configuración, no código.

## 2. Alcances

| Alcance | Significado | Columna(s) en Fase 3 |
|---|---|---|
| `global` | Igual para todas las empresas; datos oficiales o identidad de personas | Ninguna |
| `empresa` | Pertenece a una empresa; visible en todas sus sucursales | `empresa_id NOT NULL` |
| `sucursal` | Hecho ocurrido en una sucursal (documentos, movimientos) | `empresa_id` y `sucursal_id NOT NULL` |
| `heredada` | Detalle de una cabecera; hereda empresa/sucursal de ella | Ninguna: se accede siempre por la cabecera |
| `instalacion` | Técnica de esta instalación concreta | Ninguna (el evento lleva sus propios `empresa_id`/`sucursal_id`) |

## 3. Clasificación de las 28 tablas actuales

| Alcance | Tablas | Justificación |
|---|---|---|
| global (4) | `departamentos`, `municipios`, `unidades_medida`, `usuarios` | Catálogos oficiales y físicos. **Usuarios**: una persona puede trabajar para varias empresas (consultor, técnico); el acceso se da por membresía `usuarios_empresas` con rol por empresa |
| empresa (16) | `clientes`, `ubicaciones`, `vehiculos`, `conductores`, `tipos_vehiculo`, `tipos_servicio`, `niveles_fragilidad`, `inventario_items`, `mantenimientos`, `incidencias`, `archivos`, `roles`, `configuracion`, `alertas`, `auditoria`, `claves_idempotencia` | Maestros compartidos por las sucursales de la empresa; catálogos que cada empresa personaliza; mantenimientos e incidencias se ligan a vehículos de la empresa (la flota se mueve entre sucursales) |
| sucursal (4) | `servicios`, `inventario_movimientos`, `cobros`, `gastos` | Hechos con lugar: numeración, caja y existencias por sucursal |
| heredada (2) | `servicio_eventos` (de `servicios`), `mantenimiento_repuestos` (de `mantenimientos`) | Nunca se consultan sin su cabecera |
| instalacion (2) | `instalacion`, `eventos_salida` | Identidad y bandeja de salida de esta instalación |

La prueba exige que cada tabla `heredada` tenga una FK a su cabecera.

## 4. Garantías de pertenencia a la misma empresa (diseño para la Fase 3)

Agregar `empresa_id` a cada tabla no basta: hay que impedir que un servicio de la empresa A apunte a un
cliente de la empresa B.

1. **FK compuestas.** Cada tabla de alcance empresa/sucursal tendrá `UNIQUE(empresa_id, id)`; las referencias
   entre tablas de empresa serán `FOREIGN KEY (empresa_id, cliente_id) REFERENCES clientes (empresa_id, id)`.
   Así la base, no solo el servicio, rechaza una referencia cruzada. Funciona en SQLite y PostgreSQL.
   Las referencias a tablas `global` siguen siendo FK simples.
2. **Sucursal coherente.** `sucursales` tendrá `UNIQUE(empresa_id, id)`; las tablas de alcance sucursal
   referencian `(empresa_id, sucursal_id)` → `sucursales(empresa_id, id)`.
3. **Filtro automático** en el ORM (`do_orm_execute` + `with_loader_criteria`) con `ContextoOperacion.empresa_id`,
   para tablas marcadas `empresa`/`sucursal` en `TABLAS`. Las tablas `heredada` se filtran por su cabecera.
4. **Validación en servicios**: todo identificador recibido de un formulario se busca dentro de la empresa
   activa (`RecursoNoEncontrado` si no pertenece; nunca revela que existe en otra empresa).
5. **Pruebas de aislamiento**: acceso por URL directa, formularios manipulados, reportes y exportaciones.

## 5. Únicos por empresa

Los `UNIQUE` actuales son globales porque hay una sola empresa. En la Fase 3 pasan a compuestos:

| Actual | Fase 3 |
|---|---|
| `clientes.documento` | `UNIQUE(empresa_id, documento)` |
| `vehiculos.placa`, `vehiculos.codigo_unidad`, `vehiculos.vin` | `UNIQUE(empresa_id, …)` (la placa es nacional, pero dos empresas pueden registrar el mismo vehículo arrendado) |
| `conductores.documento` | `UNIQUE(empresa_id, documento)` |
| `servicios.codigo` | `UNIQUE(empresa_id, sucursal_id, codigo)` con prefijo de sucursal |
| `inventario_items.codigo` | `UNIQUE(empresa_id, codigo)` |
| `roles.nombre`, `tipos_vehiculo.nombre`, `tipos_servicio.nombre`, `niveles_fragilidad.nombre` | `UNIQUE(empresa_id, nombre)` |
| `alertas.clave` | `UNIQUE(empresa_id, clave)` |
| `claves_idempotencia (operacion, clave)` | `UNIQUE(empresa_id, operacion, clave)` |
| `configuracion` PK `clave` | PK `(empresa_id, clave)` |
| `usuarios.username` | **Sigue global** (identidad de la persona) |
| `uuid` | **Sigue global** (es identidad universal) |

## 6. Migración prevista (Fase 3)

1. Crear `empresas` y `sucursales`; insertar la empresa existente (datos de `configuracion`) y una sucursal
   «Principal».
2. Agregar `empresa_id`/`sucursal_id` nulos, poblarlos con esa empresa/sucursal, volverlos `NOT NULL`
   (mismo patrón que `uuid` en `a7f3c2d91b40`).
3. Reemplazar los `UNIQUE` del §5 y crear las FK compuestas del §4.
4. Crear membresías para los usuarios existentes con su rol actual.

Sin pérdida de datos; validación previa como en la Fase 2.

## 7. Columnas ya preparadas

| Dónde | Qué |
|---|---|
| `ContextoOperacion` | `empresa_id`, `sucursal_id` reservados (Fase 1) |
| `eventos_salida` | `empresa_id` (indexado) y `sucursal_id`, tomados del contexto al registrar el evento |
| `claves_idempotencia` | `empresa_id` |

Estas columnas no tienen FK todavía porque `empresas`/`sucursales` no existen; se agregará en la Fase 3.
