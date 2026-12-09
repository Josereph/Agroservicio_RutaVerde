from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy import or_
from wtforms import BooleanField, PasswordField, StringField
from wtforms.validators import DataRequired, Email, Length, Optional, Regexp

from app.extensions import db
from app.models import Auditoria, Rol, Usuario
from app.modulos.comun import SelectId, errores_formulario, obtener_o_404, paginar, rango_fechas
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import PERMISOS, permiso_requerido
from app.services import ReglaNegocioError, auditoria, configuracion, respaldos, usuarios

bp = Blueprint('admin', __name__, url_prefix='/admin')


class UsuarioForm(FlaskForm):
    username = StringField('Usuario', validators=[DataRequired(), Length(min=3, max=50),
                                                  Regexp(r'^[A-Za-z0-9_.-]+$', message='Solo letras, números, punto, guion o guion bajo.')])
    nombre = StringField('Nombre completo', validators=[DataRequired(), Length(max=120)])
    email = StringField('Correo', validators=[Optional(), Email(message='Correo no válido.'), Length(max=120)])
    rol_id = SelectId('Rol', validators=[DataRequired(message='Selecciona el rol.')])
    activo = BooleanField('Activo', default=True)
    password = PasswordField('Contraseña inicial', validators=[Optional(), Length(max=128)])


class PasswordForm(FlaskForm):
    password = PasswordField('Nueva contraseña temporal', validators=[DataRequired(), Length(max=128)])


# ------------------------------------------------------------------ usuarios y roles

@bp.route('/usuarios', endpoint='usuarios')
@permiso_requerido('usuarios.admin')
def usuarios_listado():
    return render_template('admin/usuarios.html', usuarios=Usuario.query.order_by(Usuario.nombre).all(),
                           roles=Rol.query.order_by(Rol.nombre).all())



def _form_usuario(usuario=None):
    form = UsuarioForm(obj=usuario)
    form.rol_id.choices = [(0, '— Selecciona —')] + [(r.id, r.nombre) for r in Rol.query.order_by(Rol.nombre)]
    return form


@bp.route('/usuarios/nuevo', methods=['GET', 'POST'])
@permiso_requerido('usuarios.admin')
def usuario_nuevo():
    form = _form_usuario()
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                usuarios.crear({'username': form.username.data, 'nombre': form.nombre.data, 'email': form.email.data,
                                'rol_id': form.rol_id.data, 'activo': form.activo.data, 'debe_cambiar_password': True},
                               form.password.data or '', current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Usuario creado. Deberá cambiar la contraseña en su primer ingreso.', 'success')
            return redirect(url_for('admin.usuarios'))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('admin/usuario_form.html', form=form, usuario=None)


@bp.route('/usuarios/<int:id>', methods=['GET', 'POST'])
@permiso_requerido('usuarios.admin')
def usuario_editar(id):
    usuario = obtener_o_404(Usuario, id)
    form = _form_usuario(usuario)
    form_pw = PasswordForm(prefix='pw')
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                usuarios.actualizar(usuario, {'nombre': form.nombre.data.strip(), 'email': form.email.data or None,
                                              'rol_id': form.rol_id.data, 'activo': form.activo.data}, current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Usuario actualizado.', 'success')
            return redirect(url_for('admin.usuarios'))
    return render_template('admin/usuario_form.html', form=form, usuario=usuario, form_pw=form_pw)


@bp.route('/usuarios/<int:id>/password', methods=['POST'])
@permiso_requerido('usuarios.admin')
def usuario_password(id):
    usuario = obtener_o_404(Usuario, id)
    form = PasswordForm(prefix='pw')
    try:
        with unidad_de_trabajo():
            if not form.validate():
                raise ReglaNegocioError('Indica la nueva contraseña.')
            usuarios.restablecer_password(usuario, form.password.data, current_user)
        flash('Contraseña restablecida. El usuario deberá cambiarla al ingresar.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('admin.usuario_editar', id=id))


@bp.route('/roles/nuevo', methods=['GET', 'POST'])
@bp.route('/roles/<int:id>', methods=['GET', 'POST'])
@permiso_requerido('usuarios.admin')
def usuario_rol(id=None):
    rol = obtener_o_404(Rol, id) if id else None
    if request.method == 'POST':
        try:
            with unidad_de_trabajo():
                rol = usuarios.guardar_rol(rol, request.form.get('nombre', ''), request.form.get('descripcion', ''),
                                           set(request.form.getlist('permisos')), current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Rol guardado.', 'success')
            return redirect(url_for('admin.usuarios'))
    grupos = {}
    for clave, descripcion in PERMISOS.items():
        grupos.setdefault(clave.split('.')[0], []).append((clave, descripcion))
    return render_template('admin/rol_form.html', rol=rol, grupos=grupos)


# ------------------------------------------------------------------ configuración

@bp.route('/configuracion', methods=['GET', 'POST'], endpoint='configuracion')
@permiso_requerido('config.admin')
def configuracion_general():
    if request.method == 'POST':
        try:
            with unidad_de_trabajo():
                configuracion.actualizar(request.form)
        except ReglaNegocioError as exc:
            for error in exc.detalle.get('errores', [exc.mensaje]):
                flash(error, 'danger')
        else:
            flash('Configuración guardada.', 'success')
            return redirect(url_for('admin.configuracion'))
    return render_template('admin/configuracion.html', parametros=configuracion.PARAMETROS,
                           obtener=configuracion.obtener, FORMATOS=configuracion.FORMATOS_FECHA)



# ------------------------------------------------------------------ auditoría

@bp.route('/auditoria', endpoint='auditoria')
@permiso_requerido('auditoria.ver')
def auditoria_listado():
    from datetime import date
    consulta = Auditoria.query
    q = request.args.get('q', '').strip()
    if q:
        consulta = consulta.filter(or_(Auditoria.descripcion.ilike(f'%{q}%'), Auditoria.usuario_nombre.ilike(f'%{q}%')))
    if request.args.get('accion'):
        consulta = consulta.filter(Auditoria.accion == request.args['accion'])
    if request.args.get('entidad'):
        consulta = consulta.filter(Auditoria.entidad_tipo == request.args['entidad'])
    try:
        desde = date.fromisoformat(request.args['desde']) if request.args.get('desde') else None
        hasta = date.fromisoformat(request.args['hasta']) if request.args.get('hasta') else None
    except ValueError:
        desde = hasta = None
    inicio, fin = rango_fechas(desde, hasta)
    if inicio:
        consulta = consulta.filter(Auditoria.fecha >= inicio)
    if fin:
        consulta = consulta.filter(Auditoria.fecha < fin)
    pag = paginar(consulta.order_by(Auditoria.id.desc()))
    acciones = [a for (a,) in db.session.query(Auditoria.accion).distinct().order_by(Auditoria.accion)]
    entidades = [e for (e,) in db.session.query(Auditoria.entidad_tipo).distinct().order_by(Auditoria.entidad_tipo) if e]
    return render_template('admin/auditoria.html', pag=pag, acciones=acciones, entidades=entidades)



# ------------------------------------------------------------------ respaldos

@bp.route('/respaldos', endpoint='respaldos')
@permiso_requerido('respaldos.admin')
def respaldos_listado():
    try:
        lista = respaldos.listar()
    except ReglaNegocioError as exc:
        flash(str(exc), 'warning')
        lista = []
    return render_template('admin/respaldos.html', respaldos=lista)



@bp.route('/respaldos/crear', methods=['POST'])
@permiso_requerido('respaldos.admin')
def respaldo_crear():
    try:
        ruta = respaldos.crear('manual', usuario=current_user)
        flash(f'Respaldo creado: {ruta.name}', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('admin.respaldos'))


@bp.route('/respaldos/<nombre>/descargar')
@permiso_requerido('respaldos.admin')
def respaldo_descargar(nombre):
    try:
        ruta = respaldos.ruta_de(nombre)
    except ReglaNegocioError:
        from flask import abort
        abort(404)
    with unidad_de_trabajo():
        auditoria.registrar('descargar_respaldo', 'sistema', None, f'Descarga de {ruta.name}')
    return send_file(ruta, as_attachment=True, download_name=ruta.name)


@bp.route('/respaldos/<nombre>/verificar', methods=['POST'])
@permiso_requerido('respaldos.admin')
def respaldo_verificar(nombre):
    try:
        manifiesto = respaldos.verificar(respaldos.ruta_de(nombre))
        flash(f'Respaldo íntegro. Creado {manifiesto["creado_en"]}, esquema {manifiesto["revision_esquema"]}.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('admin.respaldos'))


@bp.route('/respaldos/<nombre>/restaurar', methods=['POST'])
@permiso_requerido('respaldos.admin')
def respaldo_restaurar(nombre):
    if request.form.get('confirmacion') != 'RESTAURAR':
        flash('Escribe RESTAURAR para confirmar la operación.', 'danger')
        return redirect(url_for('admin.respaldos'))
    try:
        actor_id = current_user.id
        previo = respaldos.restaurar(respaldos.ruta_de(nombre), usuario=db.session.get(Usuario, actor_id))
        flash(f'Restauración completada. Se guardó el estado anterior en {previo.name}. '
              'Vuelve a iniciar sesión si tu usuario cambió.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('admin.respaldos'))
