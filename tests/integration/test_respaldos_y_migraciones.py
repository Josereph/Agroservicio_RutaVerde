"""Respaldo y restauración comprobados; migraciones reproducibles."""
import zipfile

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from flask_migrate import upgrade

from app import create_app
from app.config import TestConfig
from app.extensions import db as _db
from app.models import Cliente
from app.services import ReglaNegocioError, respaldos


def test_respaldo_y_restauracion(app, db, datos):
    ruta = respaldos.crear('prueba')
    assert respaldos.verificar(ruta)['sha256_base_datos']

    # Cambios posteriores al respaldo
    db.session.add(Cliente(nombre='Cliente posterior'))
    datos['cliente'].nombre = 'Nombre modificado'
    db.session.commit()

    previo = respaldos.restaurar(ruta)
    assert previo.exists()
    nombres = {c.nombre for c in Cliente.query.all()}
    assert 'Cliente posterior' not in nombres
    assert 'Cooperativa El Progreso' in nombres
    # El estado anterior a la restauración también puede recuperarse.
    respaldos.restaurar(previo)
    assert 'Cliente posterior' in {c.nombre for c in Cliente.query.all()}


def test_respaldo_alterado_se_rechaza(app, admin, tmp_path):
    ruta = respaldos.crear('prueba')
    alterado = tmp_path / 'alterado.zip'
    with zipfile.ZipFile(ruta) as origen, zipfile.ZipFile(alterado, 'w') as destino:
        for nombre in origen.namelist():
            contenido = origen.read(nombre)
            if nombre == respaldos.NOMBRE_BD:
                contenido = contenido[:-10] + b'0' * 10
            destino.writestr(nombre, contenido)
    with pytest.raises(ReglaNegocioError):
        respaldos.verificar(alterado)


def test_ruta_de_respaldo_no_escapa(app):
    with pytest.raises(ReglaNegocioError):
        respaldos.ruta_de('../prueba.db')


def test_migraciones_reproducibles(tmp_path):
    """La migración crea desde cero un esquema idéntico al de los modelos."""
    class Config(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'mig.db').as_posix()}"

    app = create_app(Config, instance_dir=tmp_path / 'inst')
    with app.app_context():
        upgrade()
        with _db.engine.connect() as conexion:
            diferencias = compare_metadata(MigrationContext.configure(conexion), _db.metadata)
        _db.session.remove()
        _db.engine.dispose()
    assert diferencias == []
