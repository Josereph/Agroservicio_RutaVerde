# Instalación y despliegue

## Instalación en el agroservicio (un servidor en la red local)

> Para instalar en un cliente use el **instalador** ([INSTALACION.md](INSTALACION.md)): hace todos estos pasos,
> incluido el firewall y el inicio automático. Lo siguiente describe la instalación manual equivalente.

1. Equipo servidor: Windows 10/11 con Python 3.12+ (verificado con 3.14), siempre encendido en horario laboral.
2. Seguir los pasos de instalación del [README](../README.md).
3. Permitir el acceso desde la red local:
   ```powershell
   $env:RUTAVERDE_HOST = "0.0.0.0"
   $env:RUTAVERDE_PORT = "5000"
   python run.py
   ```
   Abrir el puerto 5000 en el Firewall de Windows **solo para la red privada**.
4. En las demás PC o tabletas: `http://<IP-del-servidor>:5000`. Conviene fijar la IP del servidor en el router.
5. Inicio automático: crear una tarea en el *Programador de tareas* que ejecute
   `C:\ruta\.venv\Scripts\python.exe C:\ruta\run.py` al iniciar sesión, con las variables de entorno anteriores.

`run.py` sin `--dev` usa **waitress** (servidor de producción, 8 hilos). Nunca usar `--dev` en el agroservicio.

### Variables de entorno

Se leen del sistema o de un archivo `.env` en la carpeta del proyecto (no versionado; el sistema tiene prioridad).

| Variable | Valor por defecto | Uso |
|---|---|---|
| `RUTAVERDE_ENV` | `produccion` | `produccion` · `desarrollo` · `pruebas` |
| `RUTAVERDE_HOST` / `RUTAVERDE_PORT` | `127.0.0.1` / `5000` | Interfaz y puerto de escucha |
| `RUTAVERDE_HTTPS` | `0` | `1` cuando hay proxy HTTPS delante: cookies `Secure` |
| `SECRET_KEY` | generada en `instance/secret_key` | Si se define, mínimo 32 caracteres (si no, el sistema no arranca en producción) |
| `DATABASE_URL` | SQLite en `instance/ruta_verde.db` | PostgreSQL u otra ruta |

Al arrancar se valida la configuración: con `DEBUG` en producción o una clave corta el sistema se detiene con un
mensaje claro; si escucha en la red sin HTTPS deja una advertencia en `instance/logs/`.

## Actualización a una nueva versión

Con el instalador: `instalador\actualizar.ps1 -Instalacion C:\RutaVerde` ([INSTALACION.md](INSTALACION.md) §5).
Manualmente, en una instalación desde git:

```powershell
flask rv respaldo                  # 1. respaldo previo
git pull                           # 2. código nuevo (rama main)
pip install -r requirements.txt    # 3. dependencias
flask rv inicializar               # 4. migraciones + catálogos
python run.py                      # 5. reiniciar
```

## Respaldo y restauración

- `flask rv respaldo` · `flask rv verificar-respaldo RUTA` · `flask rv restaurar RUTA`
- O desde *Administración → Respaldos*. Ver [OFFLINE.md](OFFLINE.md).

## PostgreSQL (opcional)

Recomendado si varias sucursales comparten un servidor central o el volumen crece.

```powershell
pip install "psycopg[binary]"
$env:DATABASE_URL = "postgresql+psycopg://usuario:clave@localhost:5432/rutaverde"
flask rv inicializar
```

Respaldos: `pg_dump -Fc rutaverde > rutaverde.dump` / `pg_restore -d rutaverde rutaverde.dump`
(los respaldos integrados de la aplicación son solo para SQLite).

## HTTPS en la red local (recomendado)

Colocar un proxy inverso (Caddy o nginx) con certificado interno delante de waitress, y establecer
`RUTAVERDE_HTTPS=1`.

## Pendiente

Instalador para Windows (empaquetado con PyInstaller; `config.py` ya soporta la ejecución congelada) — bloque «Calidad y producción» del ROADMAP.
