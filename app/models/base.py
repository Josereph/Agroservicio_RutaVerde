# app/models/base.py
"""Piezas comunes de los modelos (estándares de docs/DATABASE_DESIGN.md)."""
from sqlalchemy.orm import declared_attr

from app.extensions import db
from app.utils.fechas import ahora
from app.utils.identificadores import nuevo_uuid


class MarcasTiempo:
    """Marcas técnicas de creación y última modificación (hora local, ver ADR-0012)."""
    creado_en = db.Column(db.DateTime, nullable=False, default=ahora)
    actualizado_en = db.Column(db.DateTime, nullable=False, default=ahora, onupdate=ahora)


class IdentidadGlobal:
    """``uuid`` v7 inmutable: identidad del registro entre instalaciones (ADR-0011).

    El ``id`` entero sigue siendo la clave primaria y la referencia de las claves
    foráneas locales; el ``uuid`` es la referencia en sincronización e integraciones.
    """
    uuid = db.Column(db.String(36), nullable=False, unique=True, default=nuevo_uuid)


class Versionado:
    """Número de versión con control optimista de concurrencia (ADR-0011).

    SQLAlchemy incluye ``WHERE version = :leída`` en cada UPDATE y lo incrementa;
    si otro proceso modificó el registro, la actualización falla con
    ``StaleDataError`` (se informa como conflicto). La versión también sirve para
    detectar conflictos en la sincronización.
    """
    version = db.Column(db.Integer, nullable=False, default=1, server_default='1')

    @declared_attr.directive
    def __mapper_args__(cls):
        return {'version_id_col': cls.version}


def valores_permitidos(columna: str, valores, nulo: bool = False) -> db.CheckConstraint:
    """CHECK que limita ``columna`` a los valores del catálogo del modelo.

    El nombre final sigue la convención: ``ck_<tabla>_<columna>_valido``.
    """
    lista = ', '.join("'" + str(v).replace("'", "''") + "'" for v in sorted(valores))
    condicion = f'{columna} IN ({lista})'
    if nulo:
        condicion = f'{columna} IS NULL OR {condicion}'
    return db.CheckConstraint(condicion, name=f'{columna}_valido')
