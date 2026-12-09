# app/utils/fechas.py
"""Fecha y hora local. El sistema funciona en un único equipo, por lo que se
usa la hora local sin zona horaria de forma consistente en toda la aplicación."""
from datetime import date, datetime


def ahora() -> datetime:
    return datetime.now().replace(microsecond=0)


def hoy() -> date:
    return date.today()
