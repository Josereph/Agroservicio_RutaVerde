# Agroservicio Ruta Verde

Sistema de gestión para agroservicios, desarrollado en Python + Flask. Funciona **sin conexión a internet**:
se instala en un equipo de la red local y se usa desde el navegador.

Estado actual (versión 1.0.0): punto de venta con caja y turnos, catálogo con presentaciones y precios,
inventario comercial con lotes y costo promedio, compras y proveedores, clientes, entregas a domicilio, panel y
reportes de ventas; además el módulo logístico (servicios, vehículos, conductores, mantenimiento, incidencias,
evidencias, cobros y gastos), usuarios con roles y permisos, auditoría, respaldos e instalador para Windows.
La facturación electrónica (DTE) está pendiente. La hoja de ruta hacia el ERP completo está en [docs/ROADMAP.md](docs/ROADMAP.md) y el avance en
[MASTER_PROGRESS.md](MASTER_PROGRESS.md).

## Requisitos

- Windows 10/11 (o Linux), Python 3.12 o superior (verificado con 3.14).
- 4 GB de RAM. No requiere internet ni servidor de base de datos (usa SQLite local).

## Instalación en un agroservicio

Se genera el paquete con `scripts/empaquetar.py`, se descomprime en la PC servidor y se hace doble clic en
`INSTALAR.bat` (para quitarlo, `DESINSTALAR.bat`). Ver
[docs/INSTALACION.md](docs/INSTALACION.md). El uso diario está en [docs/MANUAL.md](docs/MANUAL.md).

## Instalación para desarrollo (PowerShell)

```powershell
git clone https://github.com/Josereph/Agroservicio_RutaVerde.git
cd Agroservicio_RutaVerde
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:FLASK_APP = "run.py"
flask rv inicializar        # crea la base de datos y los catálogos
python run.py               # abre http://127.0.0.1:5000
```

La primera vez, el sistema muestra la pantalla de **instalación inicial** para registrar la empresa y el
usuario administrador. También puede crearse por consola con `flask rv crear-admin`.

Para usarlo desde otros equipos de la red: `$env:RUTAVERDE_HOST = "0.0.0.0"` antes de `python run.py`
(ver [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).

## Comandos útiles

| Comando | Uso |
|---|---|
| `python run.py --dev` | Servidor de desarrollo con recarga automática (equivale a `RUTAVERDE_ENV=desarrollo`) |
| `flask rv inicializar` | Aplica migraciones pendientes y catálogos (seguro de repetir) |
| `flask rv crear-admin` | Crea un administrador |
| `flask rv respaldo` | Copia de seguridad completa (base + archivos) |
| `flask rv verificar-respaldo RUTA` | Comprueba la integridad de un respaldo |
| `flask rv restaurar RUTA` | Restaura un respaldo (antes guarda el estado actual) |
| `flask rv diagnostico` | Versión, esquema, integridad, último respaldo y espacio libre (sale con error si faltan migraciones) |
| `python scripts/empaquetar.py [--con-paquetes]` | Genera el zip de instalación en `dist/` |
| `python -m pytest` | Ejecuta las pruebas automatizadas |

## Documentación

| Documento | Contenido |
|---|---|
| [MASTER_PROGRESS.md](MASTER_PROGRESS.md) | Estado de fases y módulos, problemas conocidos, decisiones pendientes |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arquitectura: capas, transacciones, errores, configuración |
| [docs/adr/](docs/adr/README.md) | Decisiones de arquitectura (ADR) |
| [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) | Dependencias entre capas, dominios y paquetes |
| [docs/DATA_FLOW.md](docs/DATA_FLOW.md) | Flujo de una operación y contratos entre dominios |
| [docs/DATABASE.md](docs/DATABASE.md) | Resumen de la base de datos y comandos |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Diseño del modelo de datos del ERP (auditoría, estándares, dominios) |
| [docs/ENTITY_RELATIONSHIP_MODEL.md](docs/ENTITY_RELATIONSHIP_MODEL.md) | Diagramas entidad-relación |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Diccionario de datos (generado de los modelos) |
| [docs/DATA_INTEGRITY.md](docs/DATA_INTEGRITY.md) | Precisión, restricciones, kardex y transacciones |
| [docs/DATABASE_MIGRATIONS.md](docs/DATABASE_MIGRATIONS.md) | Migraciones: revisiones, procedimiento, respaldos |
| [docs/MULTITENANT_DATA_MODEL.md](docs/MULTITENANT_DATA_MODEL.md) | Alcance multiempresa de cada tabla |
| [docs/OFFLINE_DATA_MODEL.md](docs/OFFLINE_DATA_MODEL.md) | Identidad global, versión, bandeja de salida, idempotencia |
| [docs/MODULES.md](docs/MODULES.md) | Los 28 dominios del ERP y el funcionamiento de cada módulo |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Entorno de desarrollo y **flujo de ramas Git** |
| [docs/MANUAL.md](docs/MANUAL.md) | Manual de uso para cajeros, supervisores y administradores |
| [docs/INSTALACION.md](docs/INSTALACION.md) | Instalador de Windows: paquete, instalación, red local, actualización, diagnóstico |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Instalación en el agroservicio, red local, PostgreSQL |
| [docs/PILOTO.md](docs/PILOTO.md) | Puesta en marcha del piloto: cajas, usuarios, importación del catálogo, impresora térmica, día de trabajo |
| [docs/SECURITY.md](docs/SECURITY.md) | Controles de seguridad y hallazgos |
| [docs/SECURITY_ARCHITECTURE.md](docs/SECURITY_ARCHITECTURE.md) | Criterios de seguridad para todo módulo |
| [docs/OFFLINE.md](docs/OFFLINE.md) | Operación sin internet y respaldos |
| [docs/OFFLINE_FIRST.md](docs/OFFLINE_FIRST.md) | Principios offline-first y diseño de sincronización |
| [docs/API.md](docs/API.md) | Estado de la API de integración |
| [docs/TESTING.md](docs/TESTING.md) | Pruebas y cobertura |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Plan por fases |
| [CHANGELOG.md](CHANGELOG.md) | Historial de cambios |

## Equipo de desarrollo

| Integrante | Carnet |
|---|---|
| José Diego Centeno Cortez | 2023-CC-250 |
| René Arturo Hernández Pocasangre | 2023-HP-250 |
| Joseph Arnulfo Orellana Crespín | 2023-OC-250 |
| Emerson Manuel Hernández García | 2023-HG-250 |
| José Wilfredo Valle Escalante | 2023-VE-250 |

Proyecto iniciado con fines educativos — Universidad Católica de El Salvador, 2025.
