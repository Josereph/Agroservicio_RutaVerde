# app/services/usuarios.py
"""Usuarios, autenticación y roles."""
from datetime import timedelta

from app.extensions import db
from app.models import Rol, Usuario
from app.permisos import PERMISOS
from app.services import ReglaNegocioError, auditoria
from app.utils.fechas import ahora

MAX_INTENTOS = 5
BLOQUEO = timedelta(minutes=15)
LONGITUD_MINIMA = 8


def validar_password(password: str):
    if len(password or '') < LONGITUD_MINIMA:
        raise ReglaNegocioError(f'La contraseña debe tener al menos {LONGITUD_MINIMA} caracteres.')
    if password.isdigit() or password.isalpha():
        raise ReglaNegocioError('La contraseña debe combinar letras y números o símbolos.')


def hay_usuarios() -> bool:
    return db.session.query(Usuario.id).first() is not None


def autenticar(username: str, password: str) -> Usuario:
    """Devuelve el usuario autenticado o lanza ReglaNegocioError (mensaje genérico).

    Excepción declarada a la regla de servicios sin commit (``app.arquitectura.SERVICIOS_CON_COMMIT``):
    los intentos fallidos y el bloqueo deben quedar guardados aunque la operación termine en error.
    """
    username = (username or '').strip().lower()
    usuario = Usuario.query.filter_by(username=username).first()
    momento = ahora()
    error = ReglaNegocioError('Usuario o contraseña incorrectos.')
    if usuario is None:
        auditoria.registrar('login_fallido', 'usuario', None, f'Usuario inexistente: {username[:50]}')
        db.session.commit()
        raise error
    if usuario.bloqueado_hasta and usuario.bloqueado_hasta > momento:
        auditoria.registrar('login_bloqueado', 'usuario', usuario.id, 'Intento durante bloqueo', usuario=usuario)
        db.session.commit()
        raise ReglaNegocioError('La cuenta está bloqueada temporalmente por intentos fallidos. '
                                'Inténtalo más tarde o contacta al administrador.')
    if not usuario.check_password(password or ''):
        usuario.intentos_fallidos += 1
        if usuario.intentos_fallidos >= MAX_INTENTOS:
            usuario.bloqueado_hasta = momento + BLOQUEO
            usuario.intentos_fallidos = 0
        auditoria.registrar('login_fallido', 'usuario', usuario.id, 'Contraseña incorrecta', usuario=usuario)
        db.session.commit()
        raise error
    if not usuario.activo:
        auditoria.registrar('login_inactivo', 'usuario', usuario.id, 'Usuario desactivado', usuario=usuario)
        db.session.commit()
        raise ReglaNegocioError('El usuario está desactivado.')
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    usuario.ultimo_acceso = momento
    auditoria.registrar('login', 'usuario', usuario.id, 'Inicio de sesión', usuario=usuario)
    db.session.commit()
    return usuario


def crear(datos: dict, password: str, actor) -> Usuario:
    username = datos['username'].strip().lower()
    if Usuario.query.filter_by(username=username).first():
        raise ReglaNegocioError('Ya existe un usuario con ese nombre de usuario.')
    validar_password(password)
    usuario = Usuario(username=username, nombre=datos['nombre'].strip(), email=datos.get('email') or None,
                      rol_id=datos['rol_id'], activo=datos.get('activo', True),
                      debe_cambiar_password=datos.get('debe_cambiar_password', True))
    usuario.set_password(password)
    db.session.add(usuario)
    db.session.flush()
    auditoria.registrar('crear', 'usuario', usuario.id, f'Usuario {username} creado', usuario=actor)
    return usuario


def _administradores_activos(excluir_id=None) -> int:
    consulta = Usuario.query.join(Rol).filter(Rol.nombre == 'Administrador', Usuario.activo.is_(True))
    if excluir_id is not None:
        consulta = consulta.filter(Usuario.id != excluir_id)
    return consulta.count()


def actualizar(usuario: Usuario, datos: dict, actor) -> dict:
    deja_de_ser_admin = (usuario.rol.nombre == 'Administrador' and usuario.activo and
                         (not datos['activo'] or db.session.get(Rol, datos['rol_id']).nombre != 'Administrador'))
    if deja_de_ser_admin and _administradores_activos(excluir_id=usuario.id) == 0:
        raise ReglaNegocioError('Debe existir al menos un administrador activo.')
    if usuario.id == actor.id and not datos['activo']:
        raise ReglaNegocioError('No puedes desactivar tu propio usuario.')
    diferencias = auditoria.cambios(usuario, datos)
    if diferencias:
        auditoria.registrar('editar', 'usuario', usuario.id, f'Usuario {usuario.username} editado',
                            detalle=diferencias, usuario=actor)
    return diferencias


def restablecer_password(usuario: Usuario, password: str, actor, exigir_cambio=True):
    validar_password(password)
    usuario.set_password(password)
    usuario.debe_cambiar_password = exigir_cambio
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    auditoria.registrar('restablecer_password', 'usuario', usuario.id,
                        f'Contraseña de {usuario.username} restablecida', usuario=actor)


def cambiar_password_propia(usuario: Usuario, actual: str, nueva: str):
    if not usuario.check_password(actual or ''):
        raise ReglaNegocioError('La contraseña actual no es correcta.')
    if actual == nueva:
        raise ReglaNegocioError('La nueva contraseña debe ser distinta de la actual.')
    validar_password(nueva)
    usuario.set_password(nueva)
    usuario.debe_cambiar_password = False
    auditoria.registrar('cambiar_password', 'usuario', usuario.id, 'Cambio de contraseña propia', usuario=usuario)


def guardar_rol(rol: Rol | None, nombre: str, descripcion: str, permisos: set, actor) -> Rol:
    permisos = {p for p in permisos if p in PERMISOS}
    nombre = (nombre or '').strip()
    if not nombre:
        raise ReglaNegocioError('Indica el nombre del rol.')
    duplicado = Rol.query.filter(Rol.nombre == nombre)
    if rol is not None:
        duplicado = duplicado.filter(Rol.id != rol.id)
    if duplicado.first():
        raise ReglaNegocioError('Ya existe un rol con ese nombre.')
    if rol is None:
        rol = Rol(nombre=nombre)
        db.session.add(rol)
        accion = 'crear'
    else:
        if rol.nombre == 'Administrador':
            raise ReglaNegocioError('El rol Administrador no se modifica: siempre tiene todos los permisos.')
        accion = 'editar'
    antes = sorted(rol.permisos) if rol.id else []
    rol.nombre, rol.descripcion = nombre, (descripcion or '').strip() or None
    rol.permisos = permisos
    db.session.flush()
    auditoria.registrar(accion, 'rol', rol.id, f'Rol {nombre} guardado',
                        detalle={'permisos': [antes, sorted(permisos)]}, usuario=actor)
    return rol


def registrar_cierre_sesion(usuario):
    auditoria.registrar('logout', 'usuario', usuario.id, 'Cierre de sesión', usuario=usuario)


def crear_administrador(username: str, nombre: str, password: str) -> Usuario:
    """Alta de un administrador desde la consola (sin cambio de contraseña obligatorio)."""
    rol = Rol.query.filter_by(nombre='Administrador').first()
    if rol is None:
        raise ReglaNegocioError('Ejecuta primero «flask rv inicializar».')
    return crear({'username': username, 'nombre': nombre, 'rol_id': rol.id, 'debe_cambiar_password': False},
                 password, actor=None)
