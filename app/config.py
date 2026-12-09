# app/config.py
"""Configuración de la aplicación.

Todas las rutas operativas (base de datos, archivos subidos, respaldos,
registros y exportaciones) se calculan a partir de la ubicación física del
proyecto, nunca del directorio de trabajo de la terminal.
"""
import os
import secrets
import sys
from datetime import timedelta
from pathlib import Path


def _carpeta_base() -> Path:
    """Carpeta raíz del proyecto (o del ejecutable si se empaqueta con PyInstaller)."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = _carpeta_base()

# Variables locales opcionales en BASE_DIR/.env (no versionado). Las variables
# ya definidas en el sistema tienen prioridad sobre el archivo.
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / '.env', override=False)
except ImportError:  # pragma: no cover  (python-dotenv es dependencia declarada)
    pass
# Recursos de solo lectura (plantillas, estáticos, migraciones). En un paquete
# PyInstaller viven en la carpeta temporal de extracción (_MEIPASS).
RECURSOS_DIR = Path(getattr(sys, '_MEIPASS', BASE_DIR))
MIGRATIONS_DIR = RECURSOS_DIR / 'migrations'


def rutas_instancia(instance_dir: Path) -> dict:
    """Devuelve las carpetas operativas que cuelgan de la carpeta instance."""
    uploads = instance_dir / 'uploads'
    return {
        'INSTANCE_DIR': instance_dir,
        'DATABASE_PATH': instance_dir / 'ruta_verde.db',
        'UPLOAD_DIR': uploads,
        'BACKUP_DIR': instance_dir / 'backups',
        'LOG_DIR': instance_dir / 'logs',
        'EXPORT_DIR': instance_dir / 'exports',
        'TMP_DIR': instance_dir / 'tmp',
    }


def obtener_secret_key(instance_dir: Path) -> str:
    """Clave secreta desde la variable de entorno o desde instance/secret_key.

    La clave nunca se escribe en el código fuente: si no existe, se genera una
    aleatoria la primera vez y se guarda dentro de la carpeta del proyecto.
    """
    clave = os.environ.get('SECRET_KEY')
    if clave:
        return clave
    archivo = instance_dir / 'secret_key'
    if archivo.exists():
        return archivo.read_text(encoding='utf-8').strip()
    instance_dir.mkdir(parents=True, exist_ok=True)
    clave = secrets.token_hex(32)
    archivo.write_text(clave, encoding='utf-8')
    return clave


class Config:
    """Configuración base (uso real en el equipo local)."""

    DEBUG = False
    TESTING = False

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {'connect_args': {'timeout': 15}}

    MAX_CONTENT_LENGTH = 15 * 1024 * 1024  # límite duro de la petición
    TAMANO_MAXIMO_ARCHIVO = 10 * 1024 * 1024
    EXTENSIONES_PERMITIDAS = {'jpg', 'jpeg', 'png', 'webp', 'pdf'}

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_HTTPONLY = True
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    WTF_CSRF_TIME_LIMIT = None  # el token vive lo que dure la sesión

    HOST = os.environ.get('RUTAVERDE_HOST', '127.0.0.1')
    PORT = int(os.environ.get('RUTAVERDE_PORT', '5000'))

    INSTANCE_DIR = BASE_DIR / 'instance'

    # Activar solo cuando el acceso sea por HTTPS (proxy con certificado).
    SESSION_COOKIE_SECURE = os.environ.get('RUTAVERDE_HTTPS', '0') == '1'
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE

    ENTORNO = 'produccion'


class ProdConfig(Config):
    """Uso real en el agroservicio (servidor waitress)."""


class DevConfig(Config):
    DEBUG = True
    ENTORNO = 'desarrollo'


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SECRET_KEY = 'clave-solo-para-pruebas'
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    ENTORNO = 'pruebas'


ENTORNOS = {'produccion': ProdConfig, 'desarrollo': DevConfig, 'pruebas': TestConfig}


def configuracion_por_entorno(nombre: str | None = None):
    """Clase de configuración según ``nombre`` o la variable RUTAVERDE_ENV (por defecto producción)."""
    nombre = (nombre or os.environ.get('RUTAVERDE_ENV') or 'produccion').strip().lower()
    if nombre not in ENTORNOS:
        raise RuntimeError(f'RUTAVERDE_ENV no válido: {nombre!r}. Usa uno de: {", ".join(ENTORNOS)}.')
    return ENTORNOS[nombre]


def validar_configuracion(config) -> list[str]:
    """Comprueba la configuración al arrancar. Devuelve advertencias; lanza error si es insegura."""
    advertencias = []
    if config.get('TESTING'):
        return advertencias
    clave = config.get('SECRET_KEY') or ''
    if len(clave) < 32:
        raise RuntimeError('SECRET_KEY debe tener al menos 32 caracteres. Elimina la variable para que se '
                           'genere una automáticamente en instance/secret_key.')
    if config.get('ENTORNO') == 'produccion' and config.get('DEBUG'):
        raise RuntimeError('El modo depuración no puede activarse en producción.')
    if config.get('HOST') not in ('127.0.0.1', 'localhost') and not config.get('SESSION_COOKIE_SECURE'):
        advertencias.append('El sistema acepta conexiones de la red sin HTTPS: las credenciales viajan sin cifrar '
                            'dentro de la red local. Ver docs/DEPLOYMENT.md (HTTPS).')
    return advertencias
