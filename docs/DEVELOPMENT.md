# Desarrollo

## Entorno

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:FLASK_APP = "run.py"
flask rv inicializar
python run.py --dev
```

- La base de desarrollo es `instance/ruta_verde.db` (SQLite). Para usar otra: `$env:DATABASE_URL = "sqlite:///C:/ruta/otra.db"`.
- `instance/` no se versiona: contiene la base, la clave secreta, archivos subidos, respaldos y registros.
- Nunca se escriben contraseñas ni claves en el código. La clave de sesión se toma de `SECRET_KEY` o se genera en `instance/secret_key`.

## Flujo de ramas Git

Cada cosa va en su rama, y cada rama tiene un propósito único.

| Rama | Propósito | Quién escribe | Se fusiona en |
|---|---|---|---|
| `main` | Versión estable, la que se instala en el agroservicio | Solo mediante PR desde `develop` | — |
| `develop` | Integración de todo el trabajo terminado y probado | Solo mediante PR desde ramas de trabajo | `main` |
| `ERP_Desarrollo` | **Única rama de trabajo del ERP.** Un commit por hito terminado (ver docs/ROADMAP.md) | Responsable del ERP | `develop` (PR por hito o grupo de hitos) |
| `Gestion_*` | Ramas históricas de los módulos logísticos originales | Solo lectura | Ya integradas (ver abajo) |
| `hotfix/<descripcion>` | Corrección urgente sobre producción | Responsable | `main` **y** `develop` |

Reglas:

1. **Nunca** se trabaja ni se hace commit directamente en `main` ni en `develop`.
2. No se crean ramas por fase o módulo: el trabajo del ERP va en `ERP_Desarrollo`, con un commit por hito.
   Una rama adicional solo se justifica para un `hotfix` o un experimento que podría descartarse.
3. Antes de abrir un PR: `python -m pytest` en verde y `flask db check` sin diferencias.
4. Un PR por fase o módulo; la descripción enumera cambios, migraciones y pruebas.
5. Un `hotfix` que entra en `main` se lleva también a `develop` en el mismo día.
6. No se versionan: `.venv/`, `__pycache__/`, `instance/`, `.env`, bases de datos ni respaldos (ver `.gitignore`).

### Estado de las ramas al 2026-12-09

- `ERP_Desarrollo`: contiene las fases 0, 1 y 2 en un commit. Nace de `7491b6d` (`main`), que incluye todo
  `develop` más un commit hecho directamente en `main`; el PR hacia `develop` deja ambas sincronizadas.
- Las ramas locales `ERP_Fase0_Recuperacion`, `ERP_Fase1_Arquitectura` y `ERP_Fase2_BaseDatos` se eliminaron:
  no tenían commits propios (el trabajo estaba sin confirmar y pasó a `ERP_Desarrollo`).
- `Gestion_Conductores`: línea antigua con historial reescrito (114 commits divergentes). Su contenido ya está
  superado; **no fusionar**. Puede archivarse cuando el equipo lo decida.
- `Gestion_Evidencia_Documentacion`: 1 commit pendiente que solo contiene `.pyc` y un ajuste de CSS ya presente. No requiere fusión.
- `base`, `Gestion_Servicio`, `Gestion_Ubicaciones`, `Gestion_Vehiculos`: completamente integradas.

## Estructura del código

```
app/
  __init__.py        fábrica create_app (configuración por entorno, extensiones, módulos, errores, cabeceras)
  arquitectura.py    dominios, capas y dependencias permitidas (verificado por tests/architecture)
  config.py          configuración por entorno (RUTAVERDE_ENV) y validación; rutas derivadas de instance/
  nucleo/            errores, contexto de operación, unidad_de_trabajo, manejo centralizado de errores
  extensions.py      db, migrate, csrf, login_manager; PRAGMAs de SQLite
  permisos.py        catálogo de permisos, roles predeterminados, decorador permiso_requerido
  plantillas.py      filtros (fecha, dinero) y variables globales de plantillas
  cli.py             comandos «flask rv …»
  models/            modelos SQLAlchemy por dominio
  services/          reglas de negocio (sin HTTP, sin commit); lanzan ReglaNegocioError
  modulos/registro.py módulos web y menú lateral (fuente única)
  modulos/<modulo>/  blueprint: rutas y formularios del módulo
  templates/<modulo>/ plantillas del módulo; _macros.html con componentes comunes
  static/vendor/     Bootstrap, Bootstrap Icons y Chart.js locales (sin CDN)
migrations/          Alembic
tests/unit|integration|architecture
```

### Cómo agregar un módulo

1. Modelos en `app/models/<dominio>.py` y exportarlos en `app/models/__init__.py`.
2. Reglas en `app/services/<dominio>.py` y su dominio en `SERVICIOS` de `app/arquitectura.py`. Las funciones no
   hacen `commit`; la ruta envuelve la llamada en `with unidad_de_trabajo():`.
3. Permisos nuevos en `app/permisos.py` (el rol Administrador los recibe automáticamente al iniciar).
4. Blueprint en `app/modulos/<modulo>/` y entrada en `MODULOS` (y en `MENU` si aparece en el menú) de
   `app/modulos/registro.py`.
5. Plantillas en `app/templates/<modulo>/` usando `_macros.html`.
6. Migración: `flask db migrate -m "descripcion"`, revisar el archivo generado y `flask db upgrade`.
7. Pruebas en `tests/`. `python -m pytest tests/architecture` indica si se rompió alguna regla de capas o dominios.

### Convenciones

- Código y textos de interfaz en español; nombres sin tildes en el código.
- Importes con `Dinero()` / `Cantidad()` (decimal exacto); nunca `float` para dinero.
- Fechas con `app.utils.fechas.ahora()` / `hoy()`.
- Correcciones de inventario y finanzas mediante operaciones compensatorias (ajuste, anulación), nunca editando históricos.
- Toda operación que cambie datos registra `auditoria.registrar(...)` en el servicio, no en la ruta (salvo
  eventos propios de la interfaz: exportaciones, descargas).
- Errores de negocio: `ReglaNegocioError` (o la subclase de `app/nucleo/errores.py` que corresponda) con un
  mensaje para el usuario final.
