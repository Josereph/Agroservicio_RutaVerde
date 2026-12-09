# app/services/unidades.py
"""Unidades de medida y conversiones exactas (dominio Productos).

Reglas (docs/DATA_INTEGRITY.md §Conversiones):
- Solo se convierte entre unidades de la misma magnitud; nunca masa ↔ volumen
  (eso depende de la densidad del producto y se define en su presentación).
- El cálculo usa ``Decimal`` con 40 dígitos de precisión y se redondea una sola
  vez al final (mitad hacia arriba) a la escala pedida.
- Una conversión que usa un factor convencional (``exacta = False``) se informa.
"""
from decimal import ROUND_HALF_UP, Decimal, localcontext

from app.extensions import db
from app.models import UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.utils.tipos import a_decimal

# (código, nombre, magnitud, unidades base por unidad, exacta)
UNIDADES = (
    ('g', 'Gramo', 'masa', '1', True),
    ('kg', 'Kilogramo', 'masa', '1000', True),
    ('t', 'Tonelada métrica', 'masa', '1000000', True),
    ('lb', 'Libra', 'masa', '453.59237', True),               # definición internacional
    ('oz', 'Onza', 'masa', '28.349523125', True),
    ('arroba', 'Arroba (25 lb)', 'masa', '11339.80925', True),
    ('qq', 'Quintal (100 lb)', 'masa', '45359.237', True),
    ('ml', 'Mililitro', 'volumen', '1', True),
    ('l', 'Litro', 'volumen', '1000', True),
    ('gal', 'Galón (EE. UU.)', 'volumen', '3785.411784', True),
    ('m2', 'Metro cuadrado', 'superficie', '1', True),
    ('ha', 'Hectárea', 'superficie', '10000', True),
    ('mz', 'Manzana', 'superficie', '6987.37', False),         # equivalencia de uso común; confirmar
    ('v2', 'Vara cuadrada', 'superficie', '0.698737', False),
    ('m', 'Metro', 'longitud', '1', True),
    ('cm', 'Centímetro', 'longitud', '0.01', True),
    ('km', 'Kilómetro', 'longitud', '1000', True),
    ('u', 'Unidad', 'conteo', '1', True),
    ('docena', 'Docena', 'conteo', '12', True),
    ('ciento', 'Ciento', 'conteo', '100', True),
)


def asegurar_catalogo():
    """Crea las unidades que falten (sin commit). No modifica las existentes."""
    existentes = {u.codigo for u in UnidadMedida.query.all()}
    for codigo, nombre, magnitud, factor, exacta in UNIDADES:
        if codigo not in existentes:
            db.session.add(UnidadMedida(codigo=codigo, nombre=nombre, magnitud=magnitud,
                                        factor_base=Decimal(factor), exacta=exacta))


def obtener(codigo: str) -> UnidadMedida:
    unidad = UnidadMedida.query.filter_by(codigo=codigo).first()
    if unidad is None or not unidad.activo:
        raise ReglaNegocioError(f'Unidad de medida desconocida o inactiva: {codigo}.')
    return unidad


def convertir(cantidad, origen: str, destino: str, escala: int = 3) -> Decimal:
    """Convierte ``cantidad`` de la unidad ``origen`` a ``destino`` con redondeo único al final."""
    valor = a_decimal(cantidad, 12)
    if valor is None:
        raise ReglaNegocioError('Indica la cantidad a convertir.')
    de, a = obtener(origen), obtener(destino)
    if de.magnitud != a.magnitud:
        raise ReglaNegocioError(f'No se puede convertir {de.nombre.lower()} ({de.magnitud}) a '
                                f'{a.nombre.lower()} ({a.magnitud}).')
    with localcontext() as ctx:
        ctx.prec = 40
        resultado = valor * de.factor_base / a.factor_base
    return resultado.quantize(Decimal(1).scaleb(-escala), rounding=ROUND_HALF_UP)


def conversion_exacta(origen: str, destino: str) -> bool:
    return obtener(origen).exacta and obtener(destino).exacta
