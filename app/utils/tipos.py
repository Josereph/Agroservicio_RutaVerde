# app/utils/tipos.py
"""Tipos de columna propios.

SQLite no tiene un tipo decimal exacto: SQLAlchemy guarda Numeric como REAL y
eso introduce errores de redondeo en importes. ``DecimalEscalado`` almacena el
valor como entero escalado (por ejemplo, centavos) y lo devuelve como
``decimal.Decimal``, de modo que los cálculos son exactos en SQLite y en
PostgreSQL. Redondeo: mitad hacia arriba (ROUND_HALF_UP) al guardar.

Precisiones estándar (docs/DATA_INTEGRITY.md §Números):

=================  ======  ======================================================
Tipo               Escala  Uso
=================  ======  ======================================================
``Dinero``         2       Importes, totales, saldos, impuestos ya calculados
``PrecioUnitario`` 4       Precios y costos unitarios (costo promedio, por gramo)
``Cantidad``       3       Existencias, cantidades de documento, kg, dosis
``Superficie``     4       Superficies en hectáreas o m²
``Porcentaje``     4       Tasas e impuestos (13.0000 = 13 %)
``Factor``         9       Factores de conversión entre unidades
=================  ======  ======================================================
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from sqlalchemy.types import BigInteger, TypeDecorator


def a_decimal(valor, escala: int = 2) -> Decimal | None:
    if valor is None or valor == '':
        return None
    try:
        d = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except InvalidOperation as exc:
        raise ValueError(f'Valor numérico inválido: {valor!r}') from exc
    return d.quantize(Decimal(1).scaleb(-escala), rounding=ROUND_HALF_UP)


class DecimalEscalado(TypeDecorator):
    impl = BigInteger
    cache_ok = True

    def __init__(self, escala: int = 2):
        super().__init__()
        self.escala = escala

    def process_bind_param(self, value, dialect):
        d = a_decimal(value, self.escala)
        if d is None:
            return None
        return int(d.scaleb(self.escala))

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return Decimal(int(value)).scaleb(-self.escala)


def Dinero():
    return DecimalEscalado(2)


def Cantidad():
    return DecimalEscalado(3)


def PrecioUnitario():
    return DecimalEscalado(4)


def Superficie():
    return DecimalEscalado(4)


def Porcentaje():
    return DecimalEscalado(4)


def Factor():
    return DecimalEscalado(9)
