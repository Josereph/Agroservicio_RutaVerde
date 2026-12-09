# app/services/ubicaciones.py
"""Reglas del dominio Ubicaciones (direcciones operativas y catálogo geográfico)."""
from app.extensions import db
from app.models import Municipio, Ubicacion
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria

CAMPOS = ('nombre', 'direccion', 'referencia', 'tipo', 'frecuente', 'activo', 'municipio_id', 'cliente_id')


def crear(datos: dict) -> Ubicacion:
    ubicacion = Ubicacion(**{c: datos[c] for c in CAMPOS if c in datos})
    db.session.add(ubicacion)
    db.session.flush()
    auditoria.registrar('crear', 'ubicacion', ubicacion.id, f'Ubicación {ubicacion.nombre} creada')
    return ubicacion


def actualizar(ubicacion: Ubicacion, datos: dict) -> dict:
    return auditoria.registrar_cambios(ubicacion, {c: datos[c] for c in CAMPOS if c in datos}, 'ubicacion',
                                       f'Ubicación {ubicacion.nombre} editada')


def agregar_municipio(departamento_id: int, nombre: str) -> Municipio:
    nombre = (nombre or '').strip()
    if not nombre:
        raise ReglaNegocioError('Indica el nombre del municipio.')
    if Municipio.query.filter_by(departamento_id=departamento_id, nombre=nombre).first():
        raise ReglaNegocioError('Ese municipio ya existe en el departamento.')
    municipio = Municipio(departamento_id=departamento_id, nombre=nombre)
    db.session.add(municipio)
    db.session.flush()
    auditoria.registrar('crear', 'municipio', municipio.id, f'Municipio {municipio.nombre_completo} agregado')
    return municipio
