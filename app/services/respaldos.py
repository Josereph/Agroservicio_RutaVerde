# app/services/respaldos.py
"""Copias de seguridad y restauración (instalación local con SQLite).

Un respaldo es un ZIP con:
- ``base_datos.sqlite``: instantánea consistente obtenida con la API de
  respaldo de SQLite (segura aunque la aplicación esté en uso).
- ``uploads/``: archivos adjuntos (evidencias y documentos).
- ``manifiesto.json``: fecha, motivo, revisión de esquema y SHA-256 de la base.

La restauración siempre crea antes un respaldo de seguridad del estado actual
y verifica la integridad del archivo a restaurar. Para PostgreSQL se deben
usar ``pg_dump``/``pg_restore`` (ver DEPLOYMENT.md).
"""
import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from flask import current_app
from sqlalchemy import text

from app.extensions import db
from app.services import ReglaNegocioError, auditoria
from app.utils.fechas import ahora

NOMBRE_BD = 'base_datos.sqlite'
MANIFIESTO = 'manifiesto.json'


def _ruta_sqlite() -> Path:
    uri = current_app.config['SQLALCHEMY_DATABASE_URI']
    if not uri.startswith('sqlite:///'):
        raise ReglaNegocioError('Los respaldos integrados solo están disponibles para bases SQLite. '
                                'Para PostgreSQL usa pg_dump (ver DEPLOYMENT.md).')
    return Path(uri.removeprefix('sqlite:///'))


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b''):
            h.update(bloque)
    return h.hexdigest()


def _revision_esquema() -> str | None:
    try:
        return db.session.execute(text('SELECT version_num FROM alembic_version')).scalar()
    except Exception:  # noqa: BLE001  (tabla inexistente en bases sin migrar)
        db.session.rollback()
        return None


def _integridad(ruta_bd: Path) -> str:
    con = sqlite3.connect(ruta_bd)
    try:
        return con.execute('PRAGMA integrity_check').fetchone()[0]
    finally:
        con.close()


def crear(motivo: str = 'manual', usuario=None) -> Path:
    origen = _ruta_sqlite()
    destino_dir = Path(current_app.config['BACKUP_DIR'])
    destino_dir.mkdir(parents=True, exist_ok=True)
    momento = ahora()
    nombre = f'respaldo_{momento:%Y%m%d_%H%M%S}_{motivo}.zip'
    destino = destino_dir / nombre
    contador = 1
    while destino.exists():
        destino = destino_dir / f'respaldo_{momento:%Y%m%d_%H%M%S}_{motivo}_{contador}.zip'
        contador += 1

    with tempfile.TemporaryDirectory(dir=current_app.config['TMP_DIR']) as tmp:
        copia = Path(tmp) / NOMBRE_BD
        fuente = sqlite3.connect(origen)
        objetivo = sqlite3.connect(copia)
        try:
            fuente.backup(objetivo)
        finally:
            objetivo.close()
            fuente.close()
        manifiesto = {
            'aplicacion': 'Agroservicio Ruta Verde',
            'creado_en': momento.isoformat(),
            'motivo': motivo,
            'revision_esquema': _revision_esquema(),
            'sha256_base_datos': _sha256(copia),
        }
        uploads = Path(current_app.config['UPLOAD_DIR'])
        with zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(copia, NOMBRE_BD)
            if uploads.exists():
                for archivo in uploads.rglob('*'):
                    if archivo.is_file():
                        zf.write(archivo, Path('uploads') / archivo.relative_to(uploads))
            zf.writestr(MANIFIESTO, json.dumps(manifiesto, ensure_ascii=False, indent=2))

    if usuario is not None:
        auditoria.registrar('crear_respaldo', 'sistema', None, f'Respaldo {destino.name}', usuario=usuario)
        db.session.commit()
    current_app.logger.info('Respaldo creado: %s', destino)
    return destino


def verificar(ruta_zip: Path) -> dict:
    """Comprueba manifiesto, hash e integridad de la base contenida."""
    ruta_zip = Path(ruta_zip)
    if not ruta_zip.is_file():
        raise ReglaNegocioError('El archivo de respaldo no existe.')
    try:
        with zipfile.ZipFile(ruta_zip) as zf:
            nombres = set(zf.namelist())
            if NOMBRE_BD not in nombres or MANIFIESTO not in nombres:
                raise ReglaNegocioError('El archivo no es un respaldo válido de Ruta Verde.')
            for nombre in nombres:
                if nombre.startswith('/') or '..' in Path(nombre).parts:
                    raise ReglaNegocioError('El respaldo contiene rutas no permitidas.')
            manifiesto = json.loads(zf.read(MANIFIESTO))
            with tempfile.TemporaryDirectory(dir=current_app.config['TMP_DIR']) as tmp:
                extraida = Path(zf.extract(NOMBRE_BD, tmp))
                if _sha256(extraida) != manifiesto.get('sha256_base_datos'):
                    raise ReglaNegocioError('La base de datos del respaldo está alterada o dañada (hash distinto).')
                resultado = _integridad(extraida)
                if resultado != 'ok':
                    raise ReglaNegocioError(f'Falló la verificación de integridad: {resultado}')
    except zipfile.BadZipFile as exc:
        raise ReglaNegocioError('El archivo de respaldo está dañado.') from exc
    return manifiesto


def _historial_migraciones():
    """(revisión actual del código, revisiones conocidas) según la carpeta de migraciones."""
    from alembic.config import Config as ConfigAlembic
    from alembic.script import ScriptDirectory

    from app.config import MIGRATIONS_DIR
    configuracion = ConfigAlembic()
    configuracion.set_main_option('script_location', str(MIGRATIONS_DIR))
    guion = ScriptDirectory.from_config(configuracion)
    return guion.get_current_head(), {r.revision for r in guion.walk_revisions()}


def estado_esquema() -> dict:
    """Para el diagnóstico: revisión aplicada, revisión del código e integridad (solo SQLite)."""
    cabeza, _ = _historial_migraciones()
    revision = db.session.execute(text('SELECT version_num FROM alembic_version')).scalar()
    integridad = (db.session.execute(text('PRAGMA integrity_check')).scalar()
                  if db.engine.dialect.name == 'sqlite' else None)
    return {'revision': revision, 'cabeza': cabeza, 'al_dia': revision == cabeza, 'integridad': integridad}


def restaurar(ruta_zip: Path, usuario=None) -> Path:
    """Restaura un respaldo verificado. Devuelve la ruta del respaldo de seguridad previo.

    Un respaldo de una versión anterior del esquema se actualiza con las migraciones
    tras restaurarlo (sin pérdida de datos). Uno de una versión desconocida (más nueva
    que este programa) se rechaza antes de tocar nada.
    """
    manifiesto = verificar(ruta_zip)
    actual, conocidas = _historial_migraciones()
    revision = manifiesto.get('revision_esquema')
    if revision and revision not in conocidas:
        raise ReglaNegocioError('El respaldo proviene de una versión más reciente del sistema. '
                                'Actualiza el programa antes de restaurarlo.')
    previo = crear('antes_de_restaurar')
    destino_bd = _ruta_sqlite()
    uploads = Path(current_app.config['UPLOAD_DIR'])

    db.session.remove()
    db.engine.dispose()
    with zipfile.ZipFile(ruta_zip) as zf, tempfile.TemporaryDirectory(dir=current_app.config['TMP_DIR']) as tmp:
        zf.extractall(tmp)
        fuente = sqlite3.connect(Path(tmp) / NOMBRE_BD)
        objetivo = sqlite3.connect(destino_bd)
        try:
            fuente.backup(objetivo)
        finally:
            objetivo.close()
            fuente.close()
        nuevos = Path(tmp) / 'uploads'
        if uploads.exists():
            shutil.rmtree(uploads)
        if nuevos.exists():
            shutil.copytree(nuevos, uploads)
        else:
            uploads.mkdir(parents=True, exist_ok=True)

    if revision and revision != actual:   # sin revisión: base no gestionada por migraciones (pruebas)
        from flask_migrate import upgrade

        from app.config import MIGRATIONS_DIR
        upgrade(directory=str(MIGRATIONS_DIR))
        db.session.remove()
        current_app.logger.warning('Respaldo con esquema %s actualizado a %s', revision, actual)

    # El usuario que restaura puede no existir en la base restaurada: se registra solo su nombre.
    from app.models import Usuario
    actor_id, actor_nombre = getattr(usuario, 'id', None), getattr(usuario, 'username', None)
    actor = db.session.get(Usuario, actor_id) if actor_id else None
    if actor is not None and actor.username != actor_nombre:
        actor = None
    registro = auditoria.registrar('restaurar_respaldo', 'sistema', None,
                                   f'Restaurado {Path(ruta_zip).name} (creado {manifiesto.get("creado_en")}) '
                                   f'por {actor_nombre or "consola"}. Respaldo previo: {previo.name}', usuario=actor)
    if actor is None:
        registro.usuario_id, registro.usuario_nombre = None, actor_nombre or 'sistema'
    db.session.commit()
    current_app.logger.warning('Respaldo restaurado: %s (previo: %s)', ruta_zip, previo)
    return previo


def listar() -> list[dict]:
    carpeta = Path(current_app.config['BACKUP_DIR'])
    if not carpeta.exists():
        return []
    return [{'nombre': p.name, 'tamano': p.stat().st_size, 'ruta': p}
            for p in sorted(carpeta.glob('respaldo_*.zip'), reverse=True)]


def ruta_de(nombre: str) -> Path:
    """Resuelve un nombre de respaldo evitando rutas fuera de la carpeta."""
    carpeta = Path(current_app.config['BACKUP_DIR']).resolve()
    ruta = (carpeta / Path(nombre).name).resolve()
    if ruta.parent != carpeta or not ruta.is_file():
        raise ReglaNegocioError('Respaldo no encontrado.')
    return ruta


def respaldo_automatico_si_corresponde():
    """Un respaldo automático al día como máximo; conserva los N más recientes."""
    from app.services import configuracion
    if not configuracion.obtener_bool('respaldo_automatico'):
        return None
    try:
        _ruta_sqlite()
    except ReglaNegocioError:
        return None
    carpeta = Path(current_app.config['BACKUP_DIR'])
    hoy = f'respaldo_{ahora():%Y%m%d}_'
    if any(p.name.startswith(hoy) and '_automatico' in p.name for p in carpeta.glob('respaldo_*.zip')):
        return None
    ruta = crear('automatico')
    conservar = configuracion.obtener_int('respaldos_automaticos_conservar')
    if conservar > 0:
        automaticos = sorted(carpeta.glob('respaldo_*_automatico*.zip'), reverse=True)
        for viejo in automaticos[conservar:]:
            viejo.unlink()
    return ruta
