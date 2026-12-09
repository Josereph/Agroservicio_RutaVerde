# app/nucleo/errores.py
"""Jerarquía de errores de la aplicación.

Los servicios lanzan estas excepciones con un mensaje apto para mostrarse al
usuario. La capa de presentación decide cómo mostrarlo; si una ruta no lo
captura, el manejador centralizado (``app.nucleo.manejo_errores``) revierte la
transacción y responde de forma consistente.
"""


class ErrorAplicacion(Exception):
    """Base de los errores previstos por la aplicación (no son fallos del programa)."""

    codigo_http = 400

    def __init__(self, mensaje: str = '', **detalle):
        super().__init__(mensaje)
        self.mensaje = mensaje or self.__class__.__doc__ or 'Operación no válida.'
        self.detalle = detalle

    def __str__(self):
        return self.mensaje


class ReglaNegocioError(ErrorAplicacion):
    """Operación rechazada por una regla de negocio."""

    codigo_http = 422


class RecursoNoEncontrado(ErrorAplicacion):
    """El registro solicitado no existe."""

    codigo_http = 404


class PermisoDenegado(ErrorAplicacion):
    """No tienes permiso para realizar esta acción."""

    codigo_http = 403


class ConflictoDatos(ErrorAplicacion):
    """La información cambió o ya existe; recarga la página e inténtalo de nuevo."""

    codigo_http = 409


class ServicioNoDisponible(ErrorAplicacion):
    """Un recurso necesario no está disponible en este momento (base ocupada o integración externa)."""

    codigo_http = 503


class OperacionDuplicada(ConflictoDatos):
    """Esta operación ya se registró anteriormente."""
