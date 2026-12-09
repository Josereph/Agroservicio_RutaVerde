# app/__init__.py
"""Fábrica de la aplicación Agroservicio Ruta Verde."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask

from app.config import (MIGRATIONS_DIR, configuracion_por_entorno, obtener_secret_key, rutas_instancia,
                        validar_configuracion)
from app.extensions import csrf, db, login_manager, migrate

# Compatibilidad: código antiguo importaba ``from app import db``.
__all__ = ['create_app', 'db']


def _configurar_rutas(app: Flask, instance_dir: Path):
    rutas = rutas_instancia(instance_dir)
    for clave, valor in rutas.items():
        app.config.setdefault(clave, str(valor))
    for clave in ('UPLOAD_DIR', 'BACKUP_DIR', 'LOG_DIR', 'EXPORT_DIR', 'TMP_DIR'):
        Path(app.config[clave]).mkdir(parents=True, exist_ok=True)
    if not app.config.get('SQLALCHEMY_DATABASE_URI'):
        app.config['SQLALCHEMY_DATABASE_URI'] = (
            os.environ.get('DATABASE_URL') or f"sqlite:///{Path(app.config['DATABASE_PATH']).as_posix()}"
        )
    if not app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'):
        # Las opciones de conexión de SQLite no aplican a otros motores.
        app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_pre_ping': True}


def _configurar_registro(app: Flask):
    if app.testing:
        return
    manejador = RotatingFileHandler(Path(app.config['LOG_DIR']) / 'rutaverde.log',
                                    maxBytes=2 * 1024 * 1024, backupCount=10, encoding='utf-8')
    manejador.setFormatter(logging.Formatter('%(asctime)s %(levelname)s [%(name)s] %(message)s'))
    manejador.setLevel(logging.INFO)
    app.logger.addHandler(manejador)
    app.logger.setLevel(logging.INFO)


def create_app(config_class=None, instance_dir: Path | None = None) -> Flask:
    """Crea la aplicación. Sin ``config_class`` se usa el entorno de RUTAVERDE_ENV (producción por defecto)."""
    app = Flask(__name__)
    app.config.from_object(config_class or configuracion_por_entorno())
    instance_dir = Path(instance_dir or app.config['INSTANCE_DIR'])
    app.config['INSTANCE_DIR'] = str(instance_dir)
    _configurar_rutas(app, instance_dir)
    app.config['SECRET_KEY'] = app.config.get('SECRET_KEY') or obtener_secret_key(instance_dir)
    _configurar_registro(app)
    for advertencia in validar_configuracion(app.config):
        app.logger.warning(advertencia)

    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR), render_as_batch=True)
    csrf.init_app(app)
    login_manager.init_app(app)

    from app import models  # noqa: F401  (registra los modelos en el metadata)

    @login_manager.user_loader
    def cargar_usuario(usuario_id):
        return db.session.get(models.Usuario, int(usuario_id))

    from app.modulos import registrar_modulos
    registrar_modulos(app)

    from app import cli, plantillas
    cli.registrar(app)
    plantillas.registrar(app)

    from app.nucleo import manejo_errores
    manejo_errores.registrar(app)

    @app.after_request
    def cabeceras_seguridad(respuesta):
        respuesta.headers.setdefault('X-Content-Type-Options', 'nosniff')
        respuesta.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        respuesta.headers.setdefault('Referrer-Policy', 'same-origin')
        return respuesta

    return app
