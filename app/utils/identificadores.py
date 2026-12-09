# app/utils/identificadores.py
"""Identificadores globales (UUID v7).

UUID v7 (RFC 9562) empieza con la marca de tiempo en milisegundos, por lo que es
ordenable por creación y produce índices compactos. Se usa la implementación de
la biblioteca estándar cuando existe (Python 3.14+) y una equivalente si no.
"""
import os
import time
import uuid


def _uuid7_compatible() -> uuid.UUID:
    milisegundos = time.time_ns() // 1_000_000
    aleatorio = int.from_bytes(os.urandom(10), 'big')
    valor = (milisegundos & ((1 << 48) - 1)) << 80
    valor |= 0x7 << 76                                   # versión 7
    valor |= ((aleatorio >> 62) & 0xFFF) << 64           # rand_a (12 bits)
    valor |= 0b10 << 62                                  # variante RFC 9562
    valor |= aleatorio & ((1 << 62) - 1)                 # rand_b (62 bits)
    return uuid.UUID(int=valor)


def nuevo_uuid() -> str:
    """UUID v7 en texto canónico (36 caracteres, minúsculas)."""
    generador = getattr(uuid, 'uuid7', None) or _uuid7_compatible
    return str(generador())


def es_uuid(valor) -> bool:
    try:
        return str(uuid.UUID(str(valor))) == str(valor).lower()
    except (ValueError, AttributeError, TypeError):
        return False
