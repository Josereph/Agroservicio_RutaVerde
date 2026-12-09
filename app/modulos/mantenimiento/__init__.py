from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, DecimalField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.extensions import db
from app.models import InventarioItem, Mantenimiento, Vehiculo
from app.modulos.comun import SelectId, errores_formulario, obtener_o_404, paginar
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import ReglaNegocioError
from app.services import mantenimiento as svc
from app.utils.fechas import hoy

bp = Blueprint('mantenimiento', __name__, url_prefix='/mantenimiento')
DETALLE = 'mantenimiento.detalle'


class MantenimientoForm(FlaskForm):
    vehiculo_id = SelectId('Vehículo', validators=[DataRequired(message='Selecciona el vehículo.')])
    tipo = SelectField('Tipo', choices=list(Mantenimiento.TIPOS.items()))
    fecha_programada = DateField('Fecha programada', validators=[DataRequired()])
    descripcion = TextAreaField('Trabajo a realizar', validators=[DataRequired(), Length(max=2000)])
    taller = StringField('Taller', validators=[Optional(), Length(max=120)])
    responsable = StringField('Responsable / mecánico', validators=[Optional(), Length(max=120)])
    costo_mano_obra = DecimalField('Costo de mano de obra', places=2, default=0, validators=[Optional(), NumberRange(min=0)])
    bloquea_vehiculo = BooleanField('Bloquea el vehículo mientras dure (requiere liberación)', default=True)


class RepuestoForm(FlaskForm):
    item_id = SelectId('Artículo de inventario', validators=[DataRequired(message='Selecciona el artículo.')])
    cantidad = DecimalField('Cantidad', places=3, validators=[DataRequired(), NumberRange(min=0.001)])


class CompletarForm(FlaskForm):
    km_registro = IntegerField('Kilometraje al completar', validators=[Optional(), NumberRange(min=0)])
    costo_mano_obra = DecimalField('Costo final de mano de obra', places=2, validators=[Optional(), NumberRange(min=0)])
    observaciones = TextAreaField('Observaciones', validators=[Optional(), Length(max=2000)])
    proximo_fecha = DateField('Próximo mantenimiento (fecha)', validators=[Optional()])
    proximo_km = IntegerField('Próximo mantenimiento (km)', validators=[Optional(), NumberRange(min=1)])


class CancelarForm(FlaskForm):
    motivo = StringField('Motivo de cancelación', validators=[DataRequired(), Length(max=255)])


@bp.route('/')
@permiso_requerido('mantenimiento.ver')
def listado():
    consulta = Mantenimiento.query.join(Vehiculo)
    estado = request.args.get('estado', 'pendientes')
    if estado == 'pendientes':
        consulta = consulta.filter(Mantenimiento.estado.in_(['programado', 'en_proceso']))
    elif estado in Mantenimiento.ESTADOS:
        consulta = consulta.filter(Mantenimiento.estado == estado)
    if request.args.get('vehiculo_id', type=int):
        consulta = consulta.filter(Mantenimiento.vehiculo_id == request.args.get('vehiculo_id', type=int))
    pag = paginar(consulta.order_by(Mantenimiento.fecha_programada.desc()))
    return render_template('mantenimiento/listado.html', pag=pag, Mantenimiento=Mantenimiento,
                           vehiculos=Vehiculo.query.order_by(Vehiculo.codigo_unidad).all(), hoy=hoy())


@bp.route('/nuevo', methods=['GET', 'POST'])
@permiso_requerido('mantenimiento.editar')
def nuevo():
    form = MantenimientoForm()
    form.vehiculo_id.choices = [(0, '— Selecciona —')] + [(v.id, v.etiqueta) for v in Vehiculo.query.filter_by(activo=True).order_by(Vehiculo.codigo_unidad)]
    if request.method == 'GET':
        form.vehiculo_id.data = request.args.get('vehiculo_id', 0, type=int)
    if form.validate_on_submit():
        datos = {'vehiculo_id': form.vehiculo_id.data, 'tipo': form.tipo.data,
                 'fecha_programada': form.fecha_programada.data, 'descripcion': form.descripcion.data.strip(),
                 'taller': (form.taller.data or '').strip() or None,
                 'responsable': (form.responsable.data or '').strip() or None,
                 'costo_mano_obra': form.costo_mano_obra.data or 0, 'bloquea_vehiculo': form.bloquea_vehiculo.data}
        try:
            with unidad_de_trabajo():
                mant = svc.programar(datos, current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Mantenimiento programado.', 'success')
            return redirect(url_for(DETALLE, id=mant.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('mantenimiento/form.html', form=form)


def _form_repuesto():
    form = RepuestoForm(prefix='rep')
    form.item_id.choices = [(0, '— Selecciona —')] + [
        (i.id, f'{i.codigo} · {i.descripcion} (disp. {i.stock_actual:,.3f} {i.unidad})')
        for i in InventarioItem.query.filter(InventarioItem.activo.is_(True), InventarioItem.stock_actual > 0).order_by(InventarioItem.codigo)]
    return form


@bp.route('/<int:id>')
@permiso_requerido('mantenimiento.ver')
def detalle(id):
    mant = obtener_o_404(Mantenimiento, id)
    form_completar = CompletarForm(prefix='com')
    if request.method == 'GET':
        form_completar.km_registro.data = mant.vehiculo.km_actual
        form_completar.costo_mano_obra.data = mant.costo_mano_obra
    return render_template('mantenimiento/detalle.html', m=mant, Mantenimiento=Mantenimiento,
                           form_repuesto=_form_repuesto(), form_completar=form_completar,
                           form_cancelar=CancelarForm(prefix='can'))


def _ejecutar(id, accion):
    mant = obtener_o_404(Mantenimiento, id)
    try:
        with unidad_de_trabajo():
            mensaje = accion(mant)
        flash(mensaje, 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for(DETALLE, id=id))


@bp.route('/<int:id>/iniciar', methods=['POST'])
@permiso_requerido('mantenimiento.editar')
def iniciar(id):
    def accion(mant):
        svc.iniciar(mant, current_user)
        return 'Mantenimiento iniciado.'
    return _ejecutar(id, accion)


@bp.route('/<int:id>/repuesto', methods=['POST'])
@permiso_requerido('mantenimiento.editar', 'inventario.editar')
def repuesto(id):
    def accion(mant):
        form = _form_repuesto()
        if not form.validate():
            raise ReglaNegocioError('Selecciona un artículo con existencias y una cantidad válida.')
        svc.agregar_repuesto(mant, db.session.get(InventarioItem, form.item_id.data), form.cantidad.data, current_user)
        return 'Repuesto registrado y descontado del inventario.'
    return _ejecutar(id, accion)


@bp.route('/<int:id>/completar', methods=['POST'])
@permiso_requerido('mantenimiento.editar')
def completar(id):
    def accion(mant):
        form = CompletarForm(prefix='com')
        if not form.validate():
            raise ReglaNegocioError('Revisa los datos de cierre del mantenimiento.')
        if form.costo_mano_obra.data is not None:
            mant.costo_mano_obra = form.costo_mano_obra.data
        svc.completar(mant, form.km_registro.data, (form.observaciones.data or '').strip() or None,
                      form.proximo_fecha.data, form.proximo_km.data, current_user)
        return 'Mantenimiento completado. Si bloqueaba el vehículo, debe liberarse desde su ficha.'
    return _ejecutar(id, accion)


@bp.route('/<int:id>/cancelar', methods=['POST'])
@permiso_requerido('mantenimiento.editar')
def cancelar(id):
    def accion(mant):
        form = CancelarForm(prefix='can')
        svc.cancelar(mant, form.motivo.data, current_user)
        return 'Mantenimiento cancelado.'
    return _ejecutar(id, accion)
