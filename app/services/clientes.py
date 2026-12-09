# app/services/clientes.py
"""Reglas del dominio Clientes (CRM básico).

Los servicios no confirman la transacción: la ruta (o el comando) que los
invoca la delimita con ``app.nucleo.transaccion.unidad_de_trabajo``.
"""
from app.extensions import db
from app.models import Cliente
from app.nucleo.errores import ReglaNegocioError
from app.services import archivos, auditoria

CAMPOS = ('tipo', 'nombre', 'documento', 'nrc', 'contacto_nombre', 'telefono', 'correo', 'direccion', 'notas',
          'activo', 'municipio_id')


def _validar_documento(documento, excluir_id=None):
    if not documento:
        return
    consulta = Cliente.query.filter(Cliente.documento == documento)
    if excluir_id:
        consulta = consulta.filter(Cliente.id != excluir_id)
    if db.session.query(consulta.exists()).scalar():
        raise ReglaNegocioError('Ya existe otro cliente con ese documento.' if excluir_id
                                else 'Ya existe un cliente con ese documento.')


def crear(datos: dict) -> Cliente:
    _validar_documento(datos.get('documento'))
    cliente = Cliente(**{c: datos[c] for c in CAMPOS if c in datos})
    db.session.add(cliente)
    db.session.flush()
    auditoria.registrar('crear', 'cliente', cliente.id, f'Cliente {cliente.nombre} creado')
    return cliente


def actualizar(cliente: Cliente, datos: dict) -> dict:
    _validar_documento(datos.get('documento'), cliente.id)
    return auditoria.registrar_cambios(cliente, {c: datos[c] for c in CAMPOS if c in datos}, 'cliente',
                                       f'Cliente {cliente.nombre} editado')


def tiene_historial(cliente: Cliente) -> bool:
    return bool(cliente.servicios.count() or cliente.ubicaciones or archivos.de_entidad('cliente', cliente.id))


def eliminar(cliente: Cliente) -> bool:
    """Elimina un cliente sin historial. Si tiene historial, lo desactiva. Devuelve True si se eliminó."""
    if tiene_historial(cliente):
        cliente.activo = False
        auditoria.registrar('desactivar', 'cliente', cliente.id, f'Cliente {cliente.nombre} desactivado')
        return False
    auditoria.registrar('eliminar', 'cliente', cliente.id, f'Cliente {cliente.nombre} eliminado',
                        detalle={c: getattr(cliente, c) for c in CAMPOS})
    db.session.delete(cliente)
    return True
