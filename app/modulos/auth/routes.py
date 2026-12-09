from flask import abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.modulos.auth import bp
from app.modulos.auth.forms import CambiarPasswordForm, InstalacionForm, LoginForm
from app.modulos.comun import destino_seguro, errores_formulario
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import usuarios
from app.services.inicializacion import instalar


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('panel.inicio'))
    if not usuarios.hay_usuarios():
        return redirect(url_for('auth.instalacion'))
    form = LoginForm()
    if form.validate_on_submit():
        try:
            usuario = usuarios.autenticar(form.username.data, form.password.data)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            session.clear()
            login_user(usuario)
            session.permanent = True
            return redirect(destino_seguro(request.args.get('next'), url_for('panel.inicio')))
    return render_template('auth/login.html', form=form)


@bp.route('/logout', methods=['POST'])
@login_required
def logout():
    with unidad_de_trabajo():
        usuarios.registrar_cierre_sesion(current_user)
    logout_user()
    session.clear()
    flash('Sesión cerrada.', 'info')
    return redirect(url_for('auth.login'))


@bp.route('/instalacion', methods=['GET', 'POST'])
def instalacion():
    """Configuración inicial: solo disponible mientras no exista ningún usuario."""
    if usuarios.hay_usuarios():
        abort(404)
    form = InstalacionForm()
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                instalar(form.empresa_nombre.data, form.username.data, form.nombre.data, form.password.data)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Instalación completada. Inicia sesión con el usuario administrador.', 'success')
            return redirect(url_for('auth.login'))
    else:
        errores_formulario(form)
    return render_template('auth/instalacion.html', form=form)


@bp.route('/cambiar-password', methods=['GET', 'POST'])
@login_required
def cambiar_password():
    form = CambiarPasswordForm()
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                usuarios.cambiar_password_propia(current_user, form.actual.data, form.nueva.data)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Contraseña actualizada.', 'success')
            return redirect(url_for('panel.inicio'))
    else:
        errores_formulario(form)
    return render_template('auth/cambiar_password.html', form=form)
