from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import DateField, DecimalField, SelectField, StringField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.models import Cobro, Conductor, Gasto, Servicio, Vehiculo
from app.modulos.comun import SelectId, errores_formulario, obtener_o_404, rango_fechas
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import ReglaNegocioError
from app.services import finanzas as svc
from app.utils.fechas import hoy

bp = Blueprint('finanzas', __name__, url_prefix='/finanzas')


class CobroForm(FlaskForm):
    fecha = DateField('Fecha de pago', validators=[DataRequired()])
    monto = DecimalField('Monto', places=2, validators=[DataRequired(), NumberRange(min=0.01)])
    metodo = SelectField('Método', choices=list(Cobro.METODOS.items()))
    referencia = StringField('Referencia / comprobante', validators=[Optional(), Length(max=80)])
    notas = StringField('Notas', validators=[Optional(), Length(max=255)])


class GastoForm(FlaskForm):
    fecha = DateField('Fecha', validators=[DataRequired()])
    categoria = SelectField('Categoría', choices=[(k, v) for k, v in Gasto.CATEGORIAS.items() if k != 'mantenimiento'])
    descripcion = StringField('Descripción', validators=[DataRequired(), Length(max=255)])
    monto = DecimalField('Monto', places=2, validators=[DataRequired(), NumberRange(min=0.01)])
    servicio_id = SelectId('Servicio')
    vehiculo_id = SelectId('Vehículo')
    conductor_id = SelectId('Conductor')
    comprobante = StringField('Comprobante', validators=[Optional(), Length(max=80)])


def _fecha(nombre, defecto=None):
    try:
        return date.fromisoformat(request.args[nombre]) if request.args.get(nombre) else defecto
    except ValueError:
        return defecto


@bp.route('/')
@permiso_requerido('finanzas.ver')
def inicio():
    dia = hoy()
    desde = _fecha('desde', date(dia.year, dia.month, 1))
    hasta = _fecha('hasta', dia)
    inicio_dt, fin_dt = rango_fechas(desde, hasta)
    servicio_id = request.args.get('servicio_id', type=int)
    cobros = Cobro.query.filter(Cobro.fecha >= desde, Cobro.fecha <= hasta)
    gastos = Gasto.query.filter(Gasto.fecha >= desde, Gasto.fecha <= hasta)
    servicio = None
    if servicio_id:
        servicio = obtener_o_404(Servicio, servicio_id)
        cobros = Cobro.query.filter_by(servicio_id=servicio_id)
        gastos = Gasto.query.filter_by(servicio_id=servicio_id)
    return render_template('finanzas/inicio.html', resumen=svc.resumen(inicio_dt.date(), fin_dt.date()),
                           cobros=cobros.order_by(Cobro.fecha.desc(), Cobro.id.desc()).limit(300).all(),
                           gastos=gastos.order_by(Gasto.fecha.desc(), Gasto.id.desc()).limit(300).all(),
                           desde=desde, hasta=hasta, servicio=servicio, Cobro=Cobro, Gasto=Gasto)


@bp.route('/cobros/nuevo', methods=['GET', 'POST'])
@permiso_requerido('finanzas.editar')
def cobro_nuevo():
    servicio = obtener_o_404(Servicio, request.args.get('servicio_id', type=int) or 0)
    form = CobroForm()
    if request.method == 'GET':
        form.fecha.data = hoy()
        form.monto.data = svc.saldo_servicio(servicio)
    if form.validate_on_submit():
        if form.fecha.data > hoy():
            flash('La fecha del pago no puede ser futura.', 'danger')
        else:
            try:
                with unidad_de_trabajo():
                    svc.registrar_cobro(servicio, {'fecha': form.fecha.data, 'monto': form.monto.data,
                                                   'metodo': form.metodo.data,
                                                   'referencia': (form.referencia.data or '').strip() or None,
                                                   'notas': (form.notas.data or '').strip() or None}, current_user)
            except ReglaNegocioError as exc:
                flash(str(exc), 'danger')
            else:
                flash('Cobro registrado.', 'success')
                return redirect(url_for('servicios.detalle', id=servicio.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('finanzas/cobro_form.html', form=form, servicio=servicio,
                           saldo=svc.saldo_servicio(servicio))


@bp.route('/gastos/nuevo', methods=['GET', 'POST'])
@permiso_requerido('finanzas.editar')
def gasto_nuevo():
    form = GastoForm()
    form.servicio_id.choices = [(0, '— Ninguno —')] + [(s.id, f'{s.codigo} · {s.cliente.nombre}') for s in Servicio.query.order_by(Servicio.id.desc()).limit(300)]
    form.vehiculo_id.choices = [(0, '— Ninguno —')] + [(v.id, v.etiqueta) for v in Vehiculo.query.order_by(Vehiculo.codigo_unidad)]
    form.conductor_id.choices = [(0, '— Ninguno —')] + [(c.id, c.nombre) for c in Conductor.query.order_by(Conductor.nombre)]
    if request.method == 'GET':
        form.fecha.data = hoy()
        form.servicio_id.data = request.args.get('servicio_id', 0, type=int)
    if form.validate_on_submit():
        datos = {'fecha': form.fecha.data, 'categoria': form.categoria.data,
                 'descripcion': form.descripcion.data.strip(), 'monto': form.monto.data,
                 'servicio_id': form.servicio_id.id_o_none, 'vehiculo_id': form.vehiculo_id.id_o_none,
                 'conductor_id': form.conductor_id.id_o_none,
                 'comprobante': (form.comprobante.data or '').strip() or None}
        try:
            with unidad_de_trabajo():
                svc.registrar_gasto(datos, current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Gasto registrado.', 'success')
            return redirect(url_for('finanzas.inicio'))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('finanzas/gasto_form.html', form=form)


@bp.route('/<tipo>/<int:id>/anular', methods=['POST'])
@permiso_requerido('finanzas.editar')
def anular(tipo, id):
    modelo = {'cobro': Cobro, 'gasto': Gasto}.get(tipo)
    if modelo is None:
        abort(404)
    registro = obtener_o_404(modelo, id)
    try:
        with unidad_de_trabajo():
            svc.anular(registro, request.form.get('motivo', ''), current_user)
        flash('Registro anulado. Se conserva en el historial.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url)
                    else url_for('finanzas.inicio'))
