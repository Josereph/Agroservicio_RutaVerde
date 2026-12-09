# app/services/archivos.py
"""Evidencias y documentos adjuntos.

- Solo se aceptan JPG, PNG, WEBP y PDF, comprobando la firma real del
  contenido y no solo la extensión.
- El nombre en disco se genera (no se usa el nombre que envía el usuario), por
  lo que no hay rutas manipulables ni sobrescrituras.
- Si el mismo contenido ya existe (mismo SHA-256) se reutiliza el archivo
  físico; al eliminar un registro, el archivo solo se borra del disco cuando
  ningún otro registro activo lo referencia.
"""
import hashlib
import uuid
from pathlib import Path

from flask import current_app

from app.extensions import db
from app.models import Archivo, Conductor, Incidencia, Mantenimiento, Servicio, Vehiculo, Cliente
from app.services import ReglaNegocioError, auditoria
from app.utils.fechas import ahora

FIRMAS = {
    'jpg': (b'\xff\xd8\xff', 'image/jpeg'),
    'jpeg': (b'\xff\xd8\xff', 'image/jpeg'),
    'png': (b'\x89PNG\r\n\x1a\n', 'image/png'),
    'pdf': (b'%PDF-', 'application/pdf'),
}

MODELOS_ENTIDAD = {
    'servicio': Servicio, 'vehiculo': Vehiculo, 'conductor': Conductor,
    'incidencia': Incidencia, 'mantenimiento': Mantenimiento, 'cliente': Cliente,
}

CATEGORIAS_POR_ENTIDAD = {
    'servicio': ['foto_carga', 'foto_entrega', 'comprobante_firmado', 'documento_transporte', 'otro'],
    'vehiculo': ['documento_vehiculo', 'foto_vehiculo', 'otro'],
    'conductor': ['documento_conductor', 'otro'],
    'incidencia': ['informe_incidencia', 'foto_carga', 'otro'],
    'mantenimiento': ['documento_mantenimiento', 'otro'],
    'cliente': ['otro'],
}

# Carpeta física según la naturaleza del archivo.
CARPETAS = {
    'foto_carga': 'evidencias', 'foto_entrega': 'evidencias', 'comprobante_firmado': 'evidencias',
    'informe_incidencia': 'evidencias', 'foto_vehiculo': 'fotografias',
}


def _detectar_tipo(cabecera: bytes, extension: str) -> str:
    if extension == 'webp':
        if cabecera[:4] == b'RIFF' and cabecera[8:12] == b'WEBP':
            return 'image/webp'
    elif extension in FIRMAS:
        firma, mime = FIRMAS[extension]
        if cabecera.startswith(firma):
            return mime
    raise ReglaNegocioError('El contenido del archivo no corresponde a su extensión o el formato no está permitido.')


def obtener_entidad(entidad_tipo: str, entidad_id: int):
    modelo = MODELOS_ENTIDAD.get(entidad_tipo)
    if modelo is None:
        raise ReglaNegocioError('Tipo de registro no válido para adjuntar archivos.')
    entidad = db.session.get(modelo, entidad_id)
    if entidad is None:
        raise ReglaNegocioError('El registro al que intentas adjuntar el archivo no existe.')
    return entidad


def ruta_absoluta(archivo: Archivo) -> Path:
    base = Path(current_app.config['UPLOAD_DIR']).resolve()
    ruta = (base / archivo.ruta_relativa).resolve()
    if base not in ruta.parents:
        raise ReglaNegocioError('Ruta de archivo no válida.')
    return ruta


def guardar(archivo_subido, entidad_tipo: str, entidad_id: int, categoria: str, descripcion: str,
            usuario, es_legible: bool = True) -> Archivo:
    obtener_entidad(entidad_tipo, entidad_id)
    if categoria not in CATEGORIAS_POR_ENTIDAD[entidad_tipo]:
        raise ReglaNegocioError('La categoría no corresponde al tipo de registro.')
    if archivo_subido is None or not archivo_subido.filename:
        raise ReglaNegocioError('Selecciona un archivo.')

    nombre_original = Path(archivo_subido.filename).name[:255]
    extension = nombre_original.rsplit('.', 1)[-1].lower() if '.' in nombre_original else ''
    if extension not in current_app.config['EXTENSIONES_PERMITIDAS']:
        raise ReglaNegocioError('Formato no permitido. Usa JPG, PNG, WEBP o PDF.')

    contenido = archivo_subido.read(current_app.config['TAMANO_MAXIMO_ARCHIVO'] + 1)
    if len(contenido) > current_app.config['TAMANO_MAXIMO_ARCHIVO']:
        limite = current_app.config['TAMANO_MAXIMO_ARCHIVO'] // (1024 * 1024)
        raise ReglaNegocioError(f'El archivo supera el tamaño máximo de {limite} MB.')
    if not contenido:
        raise ReglaNegocioError('El archivo está vacío.')
    mime = _detectar_tipo(contenido[:16], extension)
    sha = hashlib.sha256(contenido).hexdigest()

    existente = Archivo.query.filter_by(sha256=sha, eliminado=False).first()
    if existente is not None and ruta_absoluta(existente).exists():
        ruta_relativa = existente.ruta_relativa
    else:
        carpeta = CARPETAS.get(categoria, 'documentos')
        momento = ahora()
        ruta_relativa = f'{carpeta}/{momento:%Y}/{momento:%m}/{uuid.uuid4().hex}.{extension}'
        destino = Path(current_app.config['UPLOAD_DIR']) / ruta_relativa
        destino.parent.mkdir(parents=True, exist_ok=True)
        with open(destino, 'xb') as f:  # 'x' impide sobrescribir
            f.write(contenido)

    registro = Archivo(
        entidad_tipo=entidad_tipo, entidad_id=entidad_id, categoria=categoria,
        descripcion=(descripcion or '').strip()[:255] or None, nombre_original=nombre_original,
        ruta_relativa=ruta_relativa, mime=mime, tamano=len(contenido), sha256=sha,
        es_legible=es_legible, subido_por_id=usuario.id,
    )
    db.session.add(registro)
    db.session.flush()
    auditoria.registrar('subir_archivo', entidad_tipo, entidad_id,
                        f'Archivo «{nombre_original}» ({Archivo.CATEGORIAS[categoria]}) adjuntado',
                        detalle={'archivo_id': registro.id, 'sha256': sha})
    return registro


def eliminar(archivo: Archivo, motivo: str, usuario) -> Path | None:
    """Baja lógica. Devuelve la ruta física a borrar si ya nadie la referencia."""
    motivo = (motivo or '').strip()
    if len(motivo) < 5:
        raise ReglaNegocioError('Indica el motivo de la eliminación.')
    if archivo.eliminado:
        raise ReglaNegocioError('El archivo ya fue eliminado.')
    archivo.eliminado = True
    archivo.eliminado_por_id = usuario.id
    archivo.eliminado_en = ahora()
    archivo.motivo_eliminacion = motivo[:255]
    db.session.flush()
    otros = Archivo.query.filter(Archivo.ruta_relativa == archivo.ruta_relativa,
                                 Archivo.eliminado.is_(False)).count()
    ruta_a_borrar = ruta_absoluta(archivo) if otros == 0 else None
    auditoria.registrar('eliminar_archivo', archivo.entidad_tipo, archivo.entidad_id,
                        f'Archivo «{archivo.nombre_original}» eliminado: {motivo}',
                        detalle={'archivo_id': archivo.id, 'borrado_fisico': ruta_a_borrar is not None})
    return ruta_a_borrar


def borrar_fisico(ruta: Path | None):
    """Se llama después del commit para no perder el archivo si la transacción falla."""
    if ruta is not None and ruta.exists():
        ruta.unlink()


def de_entidad(entidad_tipo: str, entidad_id: int):
    return (Archivo.query.filter_by(entidad_tipo=entidad_tipo, entidad_id=entidad_id, eliminado=False)
            .order_by(Archivo.subido_en.desc()).all())
