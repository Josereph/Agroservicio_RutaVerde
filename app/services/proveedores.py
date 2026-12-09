"""Proveedores: ficha comercial de quienes abastecen al agroservicio."""
from app.extensions import db
from app.models import Proveedor
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria

CAMPOS = ('nombre', 'documento', 'nrc', 'contacto_nombre', 'telefono', 'correo', 'direccion', 'notas', 'activo')


def _validar(datos: dict, proveedor: Proveedor | None):
    if not (datos.get('nombre') or '').strip():
        raise ReglaNegocioError('Indica el nombre del proveedor.')
    documento = datos.get('documento')
    if documento:
        repetido = Proveedor.query.filter(Proveedor.documento == documento)
        if proveedor is not None:
            repetido = repetido.filter(Proveedor.id != proveedor.id)
        if repetido.count():
            raise ReglaNegocioError('Ya existe un proveedor con ese documento.')


def guardar(datos: dict, proveedor: Proveedor | None = None) -> Proveedor:
    _validar(datos, proveedor)
    valores = {c: datos[c] for c in CAMPOS if c in datos}
    valores['nombre'] = valores['nombre'].strip()
    if proveedor is None:
        proveedor = Proveedor(**valores)
        db.session.add(proveedor)
        db.session.flush()
        auditoria.registrar('crear', 'proveedor', proveedor.id, f'Proveedor {proveedor.nombre} creado')
        return proveedor
    auditoria.registrar_cambios(proveedor, valores, 'proveedor', f'Proveedor {proveedor.nombre} editado')
    return proveedor

