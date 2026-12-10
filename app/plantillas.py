# app/plantillas.py
"""Filtros y variables globales disponibles en todas las plantillas."""
from decimal import Decimal

from flask_login import current_user

from app.models import Alerta
from app.permisos import PERMISOS
from app.services import configuracion
from app.utils.fechas import ahora
from app.version import VERSION


def _fecha(valor, con_hora=False):
    if valor is None:
        return '—'
    formato = configuracion.obtener('formato_fecha')
    if con_hora and hasattr(valor, 'hour'):
        formato += ' %H:%M'
    return valor.strftime(formato)


def _dinero(valor):
    if valor is None:
        return '—'
    valor = Decimal(valor)
    signo = '-' if valor < 0 else ''
    return f"{signo}{configuracion.obtener('simbolo_moneda')}{abs(valor):,.2f}"


def _numero(valor, decimales=0):
    if valor is None:
        return '—'
    return f'{Decimal(valor):,.{decimales}f}'


def registrar(app):
    app.add_template_filter(_fecha, 'fecha')
    app.add_template_filter(lambda v: _fecha(v, True), 'fecha_hora')
    app.add_template_filter(_dinero, 'dinero')
    app.add_template_filter(_numero, 'numero')

    @app.context_processor
    def globales():
        def puede(permiso):
            return current_user.is_authenticated and current_user.puede(permiso)

        def menu_visible(seccion):
            return [e for e in seccion.entradas if e.permiso is None or puede(e.permiso)]
        activas = 0
        if puede('alertas.ver'):
            activas = Alerta.query.filter_by(estado='activa').count()
        return {
            'puede': puede,
            'menu_visible': menu_visible,
            'alertas_activas': activas,
            'ahora': ahora(),
            'empresa_nombre': configuracion.obtener('empresa_nombre'),
            'PERMISOS': PERMISOS,
            'VERSION': VERSION,
        }
