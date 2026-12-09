from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import BooleanField, DateTimeLocalField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

from app.models import Conductor, Incidencia, Servicio, Usuario, Vehiculo
from app.modulos.comun import SelectId, errores_formulario, obtener_o_404, paginar
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import ReglaNegocioError
from app.services import incidencias as svc
from app.utils.fechas import ahora

bp = Blueprint('incidencias', __name__, url_prefix='/incidencias')
FORMATO_DT = '%Y-%m-%dT%H:%M'


class IncidenciaForm(FlaskForm):
    servicio_id = SelectId('Servicio relacionado')
    vehiculo_id = SelectId('Vehículo')
    conductor_id = SelectId('Conductor')
    tipo = SelectField('Tipo', choices=list(Incidencia.TIPOS.items()))
    prioridad = SelectField('Prioridad', choices=list(Incidencia.PRIORIDADES.items()), default='media')
    titulo = StringField('Título', validators=[DataRequired(), Length(max=150)])
    descripcion = TextAreaField('Descripción de lo ocurrido', validators=[DataRequired(), Length(max=4000)])
    fecha_ocurrencia = DateTimeLocalField('Fecha y hora de ocurrencia', format=FORMATO_DT, validators=[DataRequired()])
    marcar_servicio = BooleanField('Marcar el servicio «con incidencia» (solo servicios en tránsito)')


class SeguimientoIncidenciaForm(FlaskForm):
    responsable_id = SelectId('Responsable')
    prioridad = SelectField('Prioridad', choices=list(Incidencia.PRIORIDADES.items()))
    acciones_correctivas = TextAreaField('Acciones correctivas', validators=[Optional(), Length(max=4000)])
    solucion = TextAreaField('Solución aplicada', validators=[Optional(), Length(max=4000)])


class EstadoIncidenciaForm(FlaskForm):
    nuevo = SelectField('Nuevo estado', validators=[DataRequired()])
    nota = StringField('Nota', validators=[Optional(), Length(max=255)])


def _opciones(form):
    form.servicio_id.choices = [(0, '— Ninguno —')] + [
        (s.id, f'{s.codigo} · {s.cliente.nombre}') for s in Servicio.query.order_by(Servicio.id.desc()).limit(300)]
    form.vehiculo_id.choices = [(0, '— Ninguno / del servicio —')] + [(v.id, v.etiqueta) for v in Vehiculo.query.order_by(Vehiculo.codigo_unidad)]
    form.conductor_id.choices = [(0, '— Ninguno / del servicio —')] + [(c.id, c.nombre) for c in Conductor.query.order_by(Conductor.nombre)]


@bp.route('/')
@permiso_requerido('incidencias.ver')
def listado():
    consulta = Incidencia.query
    estado = request.args.get('estado', 'pendientes')
    if estado == 'pendientes':
        consulta = consulta.filter(Incidencia.estado.in_(['abierta', 'en_proceso']))
    elif estado in Incidencia.ESTADOS:
        consulta = consulta.filter(Incidencia.estado == estado)
    if request.args.get('tipo') in Incidencia.TIPOS:
        consulta = consulta.filter(Incidencia.tipo == request.args['tipo'])
    if request.args.get('prioridad') in Incidencia.PRIORIDADES:
        consulta = consulta.filter(Incidencia.prioridad == request.args['prioridad'])
    pag = paginar(consulta.order_by(Incidencia.fecha_ocurrencia.desc()))
    return render_template('incidencias/listado.html', pag=pag, Incidencia=Incidencia)


@bp.route('/nueva', methods=['GET', 'POST'])
@permiso_requerido('incidencias.editar')
def nueva():
    form = IncidenciaForm()
    _opciones(form)
    if request.method == 'GET':
        form.servicio_id.data = request.args.get('servicio_id', 0, type=int)
        form.vehiculo_id.data = request.args.get('vehiculo_id', 0, type=int)
        form.fecha_ocurrencia.data = ahora()
    if form.validate_on_submit():
        if form.fecha_ocurrencia.data > ahora():
            flash('La fecha de ocurrencia no puede ser futura.', 'danger')
        elif form.marcar_servicio.data and not current_user.puede('servicios.estado'):
            flash('No tienes permiso para cambiar el estado del servicio.', 'danger')
        else:
            datos = {'servicio_id': form.servicio_id.id_o_none, 'vehiculo_id': form.vehiculo_id.id_o_none,
                     'conductor_id': form.conductor_id.id_o_none, 'tipo': form.tipo.data,
                     'prioridad': form.prioridad.data, 'titulo': form.titulo.data.strip(),
                     'descripcion': form.descripcion.data.strip(), 'fecha_ocurrencia': form.fecha_ocurrencia.data}
            try:
                with unidad_de_trabajo():
                    incidencia = svc.crear(datos, current_user, marcar_servicio=form.marcar_servicio.data)
            except ReglaNegocioError as exc:
                flash(str(exc), 'danger')
            else:
                flash('Incidencia registrada.', 'success')
                return redirect(url_for('incidencias.detalle', id=incidencia.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('incidencias/form.html', form=form)


def _form_estado(incidencia):
    form = EstadoIncidenciaForm(prefix='est')
    form.nuevo.choices = [(e, Incidencia.ESTADOS[e]) for e in Incidencia.ESTADOS if e in svc.TRANSICIONES[incidencia.estado]]
    return form


def _form_seguimiento(incidencia):
    form = SeguimientoIncidenciaForm(prefix='seg', obj=incidencia if request.method == 'GET' else None)
    form.responsable_id.choices = [(0, '— Sin asignar —')] + [(u.id, u.nombre) for u in Usuario.query.filter_by(activo=True).order_by(Usuario.nombre)]
    if request.method == 'GET':
        form.responsable_id.data = incidencia.responsable_id or 0
    return form


@bp.route('/<int:id>')
@permiso_requerido('incidencias.ver')
def detalle(id):
    incidencia = obtener_o_404(Incidencia, id)
    return render_template('incidencias/detalle.html', i=incidencia, Incidencia=Incidencia,
                           form_estado=_form_estado(incidencia), form_seg=_form_seguimiento(incidencia),
                           faltantes=svc.condiciones_cierre(incidencia))


@bp.route('/<int:id>/seguimiento', methods=['POST'])
@permiso_requerido('incidencias.editar')
def seguimiento(id):
    incidencia = obtener_o_404(Incidencia, id)
    if incidencia.estado == 'cerrada':
        flash('La incidencia está cerrada.', 'warning')
        return redirect(url_for('incidencias.detalle', id=id))
    form = _form_seguimiento(incidencia)
    if form.validate():
        datos = {'responsable_id': form.responsable_id.id_o_none, 'prioridad': form.prioridad.data,
                 'acciones_correctivas': (form.acciones_correctivas.data or '').strip() or None,
                 'solucion': (form.solucion.data or '').strip() or None}
        try:
            with unidad_de_trabajo():
                svc.actualizar_seguimiento(incidencia, datos)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Seguimiento guardado.', 'success')
    else:
        errores_formulario(form)
    return redirect(url_for('incidencias.detalle', id=id))


@bp.route('/<int:id>/estado', methods=['POST'])
@permiso_requerido('incidencias.editar')
def cambiar_estado(id):
    incidencia = obtener_o_404(Incidencia, id)
    form = _form_estado(incidencia)
    if not form.validate():
        flash('Selecciona un estado válido.', 'danger')
    elif form.nuevo.data == 'cerrada' and not current_user.puede('incidencias.cerrar'):
        flash('No tienes permiso para cerrar incidencias.', 'danger')
    else:
        try:
            with unidad_de_trabajo():
                svc.cambiar_estado(incidencia, form.nuevo.data, current_user, form.nota.data)
            flash('Estado actualizado.', 'success')
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
    return redirect(url_for('incidencias.detalle', id=id))
