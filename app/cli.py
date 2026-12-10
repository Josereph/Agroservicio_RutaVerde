# app/cli.py
"""Comandos de administración: ``flask --app run rv <comando>``."""
import functools
import shutil
from pathlib import Path

import click
from flask import current_app
from flask.cli import AppGroup
from flask_migrate import upgrade

from app.extensions import db
from app.nucleo.contexto import ContextoOperacion, establecer_contexto
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import ReglaNegocioError, respaldos
from app.services.inicializacion import inicializar_datos
from app.version import VERSION

CONTEXTO_CONSOLA = ContextoOperacion(origen='consola', usuario_nombre='consola')


class GrupoConsola(AppGroup):
    """Grupo de comandos que marca cada operación con origen «consola» para la auditoría."""

    def command(self, *args, **kwargs):
        def decorador(funcion):
            @functools.wraps(funcion)
            def envoltura(*a, **kw):
                establecer_contexto(CONTEXTO_CONSOLA)
                return funcion(*a, **kw)
            return AppGroup.command(self, *args, **kwargs)(envoltura)
        return decorador


grupo = GrupoConsola('rv', help='Administración de Agroservicio Ruta Verde.')


@grupo.command('inicializar')
def inicializar():
    """Aplica las migraciones pendientes y crea los catálogos iniciales."""
    upgrade()
    with unidad_de_trabajo():
        inicializar_datos()
    click.echo('Base de datos lista.')


@grupo.command('crear-admin')
@click.option('--usuario', prompt='Usuario')
@click.option('--nombre', prompt='Nombre completo')
@click.password_option('--password', prompt='Contraseña')
def crear_admin(usuario, nombre, password):
    """Crea un usuario con el rol Administrador."""
    from app.services import usuarios
    try:
        with unidad_de_trabajo():
            u = usuarios.crear_administrador(usuario, nombre, password)
    except ReglaNegocioError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f'Administrador «{u.username}» creado.')


@grupo.command('respaldo')
def respaldo():
    """Crea una copia de seguridad completa."""
    try:
        ruta = respaldos.crear('manual')
    except ReglaNegocioError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f'Respaldo creado: {ruta}')


@grupo.command('verificar-respaldo')
@click.argument('ruta', type=click.Path(exists=True, dir_okay=False, path_type=Path))
def verificar_respaldo(ruta):
    """Verifica la integridad de un respaldo sin restaurarlo."""
    try:
        manifiesto = respaldos.verificar(ruta)
    except ReglaNegocioError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Respaldo válido. Creado: {manifiesto['creado_en']}; esquema: {manifiesto['revision_esquema']}")


@grupo.command('restaurar')
@click.argument('ruta', type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.confirmation_option(prompt='Se reemplazarán los datos actuales (se hará un respaldo previo). ¿Continuar?')
def restaurar(ruta):
    """Restaura un respaldo (crea antes un respaldo del estado actual)."""
    try:
        previo = respaldos.restaurar(ruta)
    except ReglaNegocioError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f'Restauración completada. Respaldo previo guardado en: {previo}')


@grupo.command('diagnostico')
def diagnostico():
    """Estado de la instalación para soporte: versión, base de datos, respaldos y disco."""
    esquema = respaldos.estado_esquema()
    lineas = [('Versión', VERSION),
              ('Base de datos', current_app.config['SQLALCHEMY_DATABASE_URI'].split('///')[-1]),
              ('Esquema', f"{esquema['revision']} " +
               ('(al día)' if esquema['al_dia'] else f"(PENDIENTE: {esquema['cabeza']})"))]
    if esquema['integridad'] is not None:
        lineas.append(('Integridad', esquema['integridad']))
    copias = respaldos.listar()
    lineas.append(('Último respaldo', f"{copias[0]['nombre']}" if copias else 'NINGUNO'))
    carpeta = Path(current_app.instance_path)
    libre = shutil.disk_usage(carpeta).free / 1024 ** 3
    lineas.append(('Espacio libre', f'{libre:.1f} GB' + ('  (¡poco espacio!)' if libre < 2 else '')))
    lineas.append(('Escucha en', f"{current_app.config['HOST']}:{current_app.config['PORT']}"))
    for nombre, valor in lineas:
        click.echo(f'{nombre:<16} {valor}')
    if not esquema['al_dia']:
        raise SystemExit(1)


def registrar(app):
    app.cli.add_command(grupo)

    @app.shell_context_processor
    def contexto():
        from app import models
        return {'db': db, 'models': models, 'app': current_app}
