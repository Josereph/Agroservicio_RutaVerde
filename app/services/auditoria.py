# app/services/auditoria.py
"""Auditoría de solo inserción.

El autor y el origen de cada registro se toman del contexto de la operación
(``app.nucleo.contexto``), no de la petición web, para que el mismo servicio
funcione desde la web, la consola, la API o la sincronización.
"""
import json

from app.extensions import db
from app.models import Auditoria
from app.nucleo.contexto import contexto_actual

_CAMPOS_SENSIBLES = {'password', 'password_hash', 'csrf_token', 'secret_key', 'token'}


def _limpiar(detalle):
    if isinstance(detalle, dict):
        return {k: ('***' if k in _CAMPOS_SENSIBLES else _limpiar(v)) for k, v in detalle.items()}
    if isinstance(detalle, (list, tuple)):
        return [_limpiar(v) for v in detalle]
    return detalle


def registrar(accion, entidad_tipo=None, entidad_id=None, descripcion=None, detalle=None, usuario=None):
    """Añade un registro de auditoría a la transacción en curso.

    ``usuario`` permite indicar explícitamente el autor (por ejemplo, durante el
    inicio de sesión, cuando aún no hay sesión abierta).
    """
    contexto = contexto_actual().con_usuario(usuario)
    registro = Auditoria(
        usuario_id=contexto.usuario_id,
        usuario_nombre=contexto.usuario_nombre or 'sistema',
        accion=accion,
        entidad_tipo=entidad_tipo,
        entidad_id=entidad_id,
        descripcion=(descripcion or '')[:500],
        detalle=json.dumps(_limpiar(detalle), ensure_ascii=False, default=str) if detalle else None,
        ip=contexto.ip,
    )
    db.session.add(registro)
    return registro


def cambios(objeto, datos: dict) -> dict:
    """Aplica ``datos`` sobre ``objeto`` y devuelve {campo: [antes, después]} de lo que cambió."""
    diferencias = {}
    for campo, nuevo in datos.items():
        anterior = getattr(objeto, campo)
        if anterior != nuevo:
            diferencias[campo] = [anterior, nuevo]
            setattr(objeto, campo, nuevo)
    return diferencias


def registrar_cambios(objeto, datos: dict, entidad_tipo: str, descripcion: str) -> dict:
    """Aplica cambios y, si hubo alguno, los audita con valores antes/después."""
    diferencias = cambios(objeto, datos)
    if diferencias:
        registrar('editar', entidad_tipo, objeto.id, descripcion, detalle=diferencias)
    return diferencias
