# Arquitectura

> Fuente única verificable: [`app/arquitectura.py`](../app/arquitectura.py). Las pruebas de
> `tests/architecture/` fallan si el código se aparta de lo declarado. Decisiones: [adr/](adr/README.md).

## 1. Arquitectura encontrada (inicio de la Fase 1)

La Fase 0 dejó un **monolito Flask por capas** que funcionaba y estaba probado (44 pruebas, 78 % de cobertura):
`app/models` (SQLAlchemy 2), `app/services` (reglas de negocio) y `app/modulos` (14 blueprints con formularios).
La auditoría de la Fase 1 encontró estas debilidades estructurales:

| Hallazgo | Consecuencia |
|---|---|
| 12 de 14 módulos web hacían `db.session.add/flush/commit` y auditaban directamente en las rutas | Reglas de negocio (duplicados, bajas, kilometraje) solo accesibles por la web; imposible reutilizarlas desde una API o la sincronización |
| `services/mantenimiento.py` creaba registros `Gasto` (dominio Finanzas) | Dos puntos de alta de gastos con validaciones distintas |
| `services/auditoria.py` leía `request` y `current_user` | La auditoría solo funcionaba dentro de una petición web |
| Manejo de errores repetido en cada ruta (`try/commit/except/rollback`) | Riesgo de olvidar el `rollback`; errores no previstos sin respuesta uniforme |
| Una sola configuración; `.env` sin cargar; sin validación al arrancar | Se podía arrancar en red con `DEBUG` o una clave débil sin aviso |
| Menú lateral escrito a mano en `base.html` | Entradas desalineadas con rutas o permisos sin que nada lo detecte |
| Ninguna regla de dependencias escrita ni comprobada | Nada impedía ciclos o que un servicio importara la capa web |

Se conservó todo lo que funcionaba: tecnologías, modelo de datos (sin migraciones nuevas), permisos, CSRF,
auditoría, respaldos, plantillas y URL.

## 2. Arquitectura definida

**Monolito modular por dominios, local-first** ([ADR-0001](adr/0001-monolito-modular.md)). Un proceso
(waitress) sirve la aplicación en la red local; la base es SQLite en `instance/` (PostgreSQL opcional).

```
Navegador (LAN) ──HTTP──► waitress ──► create_app()
                                         │
  PRESENTACIÓN   app/modulos/<módulo>    rutas, formularios WTForms, plantillas, permisos, unidad_de_trabajo
                 app/modulos/registro.py módulos web y menú (fuente única)
                 app/plantillas.py · app/cli.py
                                         │ llama
  APLICACIÓN     app/services/<dominio>  casos de uso y reglas de negocio; auditoría; sin commit
                                         │ usa
  DOMINIO        app/models · app/utils  entidades, restricciones, tipos exactos (DecimalEscalado)
                                         │
  NÚCLEO         app/nucleo              errores, contexto de operación, transacción, manejo de errores
  INFRAESTRUCT.  app/extensions · config · instance/ (BD, archivos, respaldos, registros)
```

### 2.1 Capas y reglas ([ADR-0002](adr/0002-capas-y-reglas-de-dependencia.md))

| Capa | Paquetes | Puede importar | Responsabilidad | Prohibido |
|---|---|---|---|---|
| Núcleo | `app.nucleo` | stdlib, Flask, SQLAlchemy, `app.extensions` | Errores, contexto, transacción, manejo de errores | Importar modelos, servicios o módulos |
| Dominio | `app.models`, `app.utils` | núcleo | Estructura, restricciones (`CHECK`, `UNIQUE`, FK), propiedades derivadas | Lógica que modifique otros registros |
| Aplicación | `app.services` | núcleo, dominio, otros servicios permitidos | Reglas de negocio, coordinación, auditoría; lanzan `ReglaNegocioError` | `commit` (salvo excepciones declaradas), `request`, `flash`, `render_template`, `url_for`, Flask-Login, WTForms |
| Presentación | `app.modulos`, `app.plantillas`, `app.cli` | todas | Leer la entrada, validar formato, comprobar permisos, delimitar la transacción, mostrar el resultado | `db.session.add/delete/flush/commit/merge/execute` |

Comunes a todas las capas: `app.extensions`, `app.config`, `app.permisos`, `app.arquitectura`.

Los servicios pueden usar `current_app` (configuración y registro) y `g` (caché de la petición). Una única
excepción declarada: `app.models.usuarios` hereda `UserMixin` de Flask-Login (interfaz de identidad).

### 2.2 Transacciones ([ADR-0004](adr/0004-unidad-de-trabajo.md))

Cada acción del usuario es **una transacción** delimitada por la capa que la origina:

```python
try:
    with unidad_de_trabajo():                 # commit al salir; rollback ante cualquier excepción
        cliente = svc_clientes.crear(datos)   # el servicio valida, escribe y audita (sin commit)
except ReglaNegocioError as exc:
    flash(str(exc), 'danger')                 # el formulario se vuelve a mostrar con lo escrito
```

Servicios autorizados a confirmar por sí mismos (`SERVICIOS_CON_COMMIT`, comprobado por prueba):
`usuarios.autenticar` (los intentos fallidos deben persistir aunque el login falle), `alertas.actualizar`
(recálculo en segundo plano) y `respaldos` (operan fuera de cualquier caso de uso).

### 2.3 Errores ([ADR-0005](adr/0005-manejo-centralizado-de-errores.md))

Jerarquía en `app/nucleo/errores.py`: `ErrorAplicacion` → `ReglaNegocioError` (422), `RecursoNoEncontrado`
(404), `PermisoDenegado` (403), `ConflictoDatos` (409), `ServicioNoDisponible` (503). `app/nucleo/manejo_errores.py`
registra un único conjunto de manejadores: revierte la transacción, responde con la página de error o, en un POST,
muestra el mensaje y vuelve a la página anterior **del mismo sitio**. `IntegrityError` se informa como conflicto sin
detalles internos; «database is locked» como servicio ocupado.

### 2.4 Contexto de operación ([ADR-0003](adr/0003-comunicacion-entre-modulos.md))

`app/nucleo/contexto.py` define `ContextoOperacion` (usuario, origen `web|consola|api|sincronizacion|sistema`,
IP y, reservados, `empresa_id`/`sucursal_id`). Los servicios lo consultan en lugar de leer `request`; los comandos
`flask rv` fijan el origen «consola». Es el punto donde la multiempresa (fases 2–3) inyectará la empresa activa.

### 2.5 Configuración por entorno ([ADR-0006](adr/0006-configuracion-por-entorno.md))

`RUTAVERDE_ENV` = `produccion` (por defecto) · `desarrollo` · `pruebas`, más variables opcionales en `.env`
(no versionado). Al arrancar, `validar_configuracion` **impide** iniciar con `SECRET_KEY` < 32 caracteres o
`DEBUG` en producción, y **advierte** si se escucha en la red sin HTTPS. `python run.py --dev` fuerza desarrollo.

### 2.6 Registro de módulos

`app/modulos/registro.py` declara los 14 módulos web (con su dominio) y el menú. `registrar_modulos` registra los
blueprints desde esa lista y `base.html` dibuja el menú filtrando por permiso. Las pruebas comprueban que cada
paquete esté registrado, que cada entrada del menú apunte a una ruta existente y a un permiso definido, y que toda
ruta sin sesión redirija al inicio de sesión.

## 3. Dominios

28 dominios con responsabilidad, límites y relaciones: [MODULES.md](MODULES.md). Dependencias permitidas y grafo:
[DEPENDENCIES.md](DEPENDENCIES.md). Contratos entre dominios (venta, compra, cobro, devolución, aplicación
agrícola): [DATA_FLOW.md](DATA_FLOW.md).

## 4. Atributos transversales

- **Offline-first:** [OFFLINE_FIRST.md](OFFLINE_FIRST.md) ([ADR-0007](adr/0007-offline-first-e-identificadores.md)).
- **Multiempresa:** [ADR-0008](adr/0008-estrategia-multiempresa.md) (BD compartida + discriminador `empresa_id`).
- **Seguridad:** [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) ([ADR-0009](adr/0009-arquitectura-de-seguridad.md)).
- **Verificación automática:** [ADR-0010](adr/0010-reglas-verificadas-por-pruebas.md).

## 5. Decisiones técnicas previas (Fase 0, vigentes)

| Decisión | Motivo |
|---|---|
| SQLite por defecto; PostgreSQL vía `DATABASE_URL` | Instalación sin servidor y operación offline |
| Importes y cantidades como entero escalado (`DecimalEscalado`) | Decimal exacto también en SQLite |
| SQLite con `WAL`, `foreign_keys=ON`, `busy_timeout` | Integridad referencial y concurrencia en la LAN |
| Permisos por acción comprobados en el servidor | Ocultar botones no es control de acceso |
| Auditoría de solo inserción con antes/después | Trazabilidad |
| Archivos fuera de `static/`, nombre aleatorio, firma verificada, SHA-256 | Sin acceso anónimo ni archivos disfrazados |
| Respaldo con la API `backup` de SQLite + ZIP con manifiesto y hash | Copia consistente y verificable |
| Alembic con `render_as_batch` y convención de nombres | Migraciones reproducibles en SQLite |

## 6. Convenciones de desarrollo

- Nombres de dominio en español, sin abreviaturas crípticas; un archivo de servicio por dominio o subdominio.
- Un servicio recibe datos ya convertidos (tipos Python), nunca el formulario ni la petición.
- Mensajes de `ReglaNegocioError` redactados para el usuario final.
- Toda escritura relevante se audita en el mismo servicio que la realiza.
- Nuevo módulo web: paquete en `app/modulos/<nombre>` con `bp`, entrada en `registro.MODULOS` (y en `MENU` si
  aplica), permisos en `app/permisos.py`, dominio en `app/arquitectura.py`, pruebas.
- Cambiar una regla de `app/arquitectura.py` exige un ADR.
- Ramas y commits: [DEVELOPMENT.md](DEVELOPMENT.md).
