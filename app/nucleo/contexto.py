# app/nucleo/contexto.py
"""Contexto de la operación en curso.

Reúne en un único objeto quién ejecuta la operación, desde dónde y, cuando
exista multiempresa (fases 2 y 3), en qué empresa y sucursal. Los servicios
consultan el contexto en lugar de leer ``request`` o ``current_user``
directamente, de modo que la misma lógica funciona desde la web, la consola,
la API o el motor de sincronización.
"""
from dataclasses import dataclass, replace

from flask import g, has_app_context, has_request_context, request

ORIGENES = ('web', 'consola', 'api', 'sincronizacion', 'sistema')


@dataclass(frozen=True)
class ContextoOperacion:
    usuario_id: int | None = None
    usuario_nombre: str = 'sistema'
    origen: str = 'sistema'
    ip: str | None = None
    # Reservados para multiempresa (fases 2 y 3). Hoy siempre None.
    empresa_id: int | None = None
    sucursal_id: int | None = None

    def con_usuario(self, usuario) -> 'ContextoOperacion':
        if usuario is None:
            return self
        return replace(self, usuario_id=getattr(usuario, 'id', None),
                       usuario_nombre=getattr(usuario, 'username', None) or self.usuario_nombre)


CONTEXTO_SISTEMA = ContextoOperacion()


def contexto_actual() -> ContextoOperacion:
    """Contexto explícito si se estableció; si no, se deriva de la petición web."""
    if has_app_context():
        explicito = g.get('_contexto_operacion')
        if explicito is not None:
            return explicito
    if has_request_context():
        from flask_login import current_user
        base = ContextoOperacion(origen='web', ip=request.remote_addr)
        if current_user and current_user.is_authenticated:
            return base.con_usuario(current_user)
        return base
    return CONTEXTO_SISTEMA


def establecer_contexto(contexto: ContextoOperacion):
    """Fija el contexto para el resto de la petición o del comando (consola, API, sincronización)."""
    g._contexto_operacion = contexto
