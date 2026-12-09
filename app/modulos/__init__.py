# app/modulos/__init__.py
"""Capa de presentación: módulos web (blueprints).

Cada módulo tiene sus rutas y formularios; las reglas de negocio viven en
``app/services``. Los módulos se declaran en ``app.modulos.registro``.
"""
from flask import redirect, request, url_for
from flask_login import current_user

# Endpoints accesibles sin sesión.
PUBLICOS = {'auth.login', 'auth.instalacion', 'static'}


def registrar_modulos(app):
    from app.modulos.registro import MODULOS, MENU
    for modulo in MODULOS:
        app.register_blueprint(modulo.blueprint())
    app.jinja_env.globals['MENU_PRINCIPAL'] = MENU

    @app.before_request
    def exigir_sesion():
        if request.endpoint in PUBLICOS or request.endpoint is None:
            return None
        from app.services.usuarios import hay_usuarios
        if not current_user.is_authenticated:
            if not hay_usuarios():
                return redirect(url_for('auth.instalacion'))
            return redirect(url_for('auth.login', next=request.full_path))
        if current_user.debe_cambiar_password and request.endpoint not in {'auth.cambiar_password', 'auth.logout'}:
            return redirect(url_for('auth.cambiar_password'))
        return None
