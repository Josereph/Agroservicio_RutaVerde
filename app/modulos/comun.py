# app/modulos/comun.py
"""Utilidades compartidas por las rutas."""
from datetime import datetime, time, timedelta
from urllib.parse import urlsplit

from flask import abort, flash, request
from wtforms import SelectField

from app.extensions import db
from app.services import configuracion


def obtener_o_404(modelo, id_):
    registro = db.session.get(modelo, id_)
    if registro is None:
        abort(404)
    return registro


def paginar(consulta):
    pagina = request.args.get('pagina', 1, type=int)
    por_pagina = configuracion.obtener_int('registros_por_pagina')
    if hasattr(consulta, 'paginate'):  # Query clásica (Model.query) o relación dinámica
        return consulta.paginate(page=max(pagina, 1), per_page=por_pagina, error_out=False)
    return db.paginate(consulta, page=max(pagina, 1), per_page=por_pagina, error_out=False)


def destino_seguro(destino: str | None, por_defecto: str) -> str:
    """Evita redirecciones abiertas: solo rutas relativas del mismo sitio."""
    if not destino:
        return por_defecto
    partes = urlsplit(destino)
    if partes.scheme or partes.netloc or not destino.startswith('/') or destino.startswith('//'):
        return por_defecto
    return destino


def errores_formulario(form):
    for campo, mensajes in form.errors.items():
        etiqueta = getattr(form, campo).label.text if hasattr(form, campo) else campo
        for mensaje in mensajes:
            flash(f'{etiqueta}: {mensaje}', 'danger')


def opciones(modelo, etiqueta='nombre', filtro=None, vacia: str | None = None, orden=None):
    consulta = modelo.query
    if filtro is not None:
        consulta = consulta.filter(filtro)
    consulta = consulta.order_by(orden if orden is not None else getattr(modelo, etiqueta))
    lista = [(r.id, getattr(r, etiqueta)) for r in consulta]
    return ([(0, vacia)] if vacia is not None else []) + lista


def rango_fechas(desde, hasta):
    """Convierte fechas del filtro en un rango [desde, hasta+1día)."""
    inicio = datetime.combine(desde, time.min) if desde else None
    fin = datetime.combine(hasta, time.min) + timedelta(days=1) if hasta else None
    return inicio, fin


class SelectId(SelectField):
    """Select con valores enteros donde 0 representa «ninguno»."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('coerce', int)
        kwargs.setdefault('validate_choice', True)
        super().__init__(*args, **kwargs)

    @property
    def id_o_none(self):
        return self.data or None


class RevertirTransaccion(Exception):
    """Lanzada dentro de ``unidad_de_trabajo`` para revertirla a propósito (p. ej. revisar sin guardar)."""
