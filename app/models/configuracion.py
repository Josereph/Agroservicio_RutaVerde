# app/models/configuracion.py
from app.extensions import db
from app.utils.fechas import ahora


class Configuracion(db.Model):
    """Parámetros generales clave/valor editables desde la interfaz."""
    __tablename__ = 'configuracion'

    clave = db.Column(db.String(60), primary_key=True)
    valor = db.Column(db.Text)
    actualizado_en = db.Column(db.DateTime, nullable=False, default=ahora, onupdate=ahora)
