# app/models/catalogo.py
"""Catálogos fundacionales del dominio Productos: unidades de medida.

Las conversiones genéricas (kg ↔ lb, l ↔ gal, ha ↔ m²) se resuelven con el
factor de cada unidad respecto a la unidad base de su magnitud. Las
conversiones propias de un producto (un saco de 45.36 kg, una caja de 12
frascos) pertenecen a sus presentaciones (diseño en docs/ENTITY_RELATIONSHIP_MODEL.md).
"""
from app.extensions import db
from app.models.base import IdentidadGlobal, valores_permitidos
from app.utils.tipos import Factor


class UnidadMedida(IdentidadGlobal, db.Model):
    __tablename__ = 'unidades_medida'

    MAGNITUDES = {
        'masa': 'Masa (base: gramo)',
        'volumen': 'Volumen (base: mililitro)',
        'superficie': 'Superficie (base: metro cuadrado)',
        'longitud': 'Longitud (base: metro)',
        'conteo': 'Conteo (base: unidad)',
    }
    __table_args__ = (
        valores_permitidos('magnitud', MAGNITUDES),
        db.CheckConstraint('factor_base > 0', name='factor_positivo'),
    )

    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(10), nullable=False, unique=True)
    nombre = db.Column(db.String(40), nullable=False)
    magnitud = db.Column(db.String(12), nullable=False, index=True)
    # Cuántas unidades base equivalen a 1 de esta unidad (1 kg = 1000 g).
    factor_base = db.Column(Factor(), nullable=False)
    # Falso cuando el factor es una equivalencia convencional (p. ej., la manzana).
    exacta = db.Column(db.Boolean, nullable=False, default=True)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f'<UnidadMedida {self.codigo}>'
