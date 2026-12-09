# app/nucleo/manejo_errores.py
"""Manejo centralizado de errores.

- Errores HTTP (400, 403, 404, 405, 413, 500): página de error propia.
- ``ErrorAplicacion`` no capturado por la ruta: se revierte la transacción; en
  peticiones que modifican datos se muestra el mensaje y se vuelve a la página
  anterior; en consultas se muestra la página de error con el código adecuado.
- ``IntegrityError`` (por ejemplo, dos usuarios guardando el mismo código a la
  vez): se revierte y se informa como conflicto, sin exponer detalles internos.
- ``StaleDataError`` (control optimista de versión): se informa como conflicto.
- Base de datos bloqueada: se informa como servicio no disponible momentáneamente.
"""
from flask import flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm.exc import StaleDataError

from app.extensions import db
from app.nucleo.errores import ConflictoDatos, ErrorAplicacion, ServicioNoDisponible

PLANTILLA = 'errores/error.html'
MENSAJES_HTTP = {
    400: 'La solicitud no es válida. Recarga la página e inténtalo de nuevo.',
    403: 'No tienes permiso para realizar esta acción.',
    404: 'La página o el registro solicitado no existe.',
    405: 'Esta acción no está permitida de esa forma.',
    413: 'El archivo enviado supera el tamaño permitido.',
    500: 'Ocurrió un error inesperado. La operación no se guardó.',
}


def _volver():
    """Página anterior si es del mismo sitio; si no, el panel."""
    anterior = request.referrer or ''
    if anterior.startswith(request.host_url):
        return anterior
    return url_for('panel.inicio')


def _responder(error: ErrorAplicacion):
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and error.codigo_http not in (403, 404):
        flash(error.mensaje, 'danger')
        return redirect(_volver())
    return render_template(PLANTILLA, codigo=error.codigo_http, mensaje=error.mensaje), error.codigo_http


def registrar(app):
    def http(codigo):
        def vista(error):
            if codigo == 500:
                db.session.rollback()
                app.logger.exception('Error interno: %s', error)
            return render_template(PLANTILLA, codigo=codigo, mensaje=MENSAJES_HTTP[codigo]), codigo
        return vista

    for codigo in MENSAJES_HTTP:
        app.register_error_handler(codigo, http(codigo))

    @app.errorhandler(ErrorAplicacion)
    def error_aplicacion(error):
        db.session.rollback()
        return _responder(error)

    @app.errorhandler(IntegrityError)
    def integridad(error):
        db.session.rollback()
        app.logger.warning('Conflicto de integridad: %s', error.orig)
        return _responder(ConflictoDatos())

    @app.errorhandler(StaleDataError)
    def version_obsoleta(error):
        db.session.rollback()
        app.logger.warning('Edición concurrente detectada: %s', error)
        return _responder(ConflictoDatos('Otra persona modificó este registro mientras lo editabas. '
                                         'Vuelve a abrirlo y repite el cambio.'))

    @app.errorhandler(OperationalError)
    def operacional(error):
        db.session.rollback()
        if 'locked' in str(error.orig).lower():
            app.logger.warning('Base de datos ocupada: %s', error.orig)
            return _responder(ServicioNoDisponible('La base de datos está ocupada. Espera unos segundos y reintenta.'))
        app.logger.exception('Error de base de datos: %s', error)
        return render_template(PLANTILLA, codigo=500, mensaje=MENSAJES_HTTP[500]), 500
