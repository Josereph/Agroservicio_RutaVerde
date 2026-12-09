from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_wtf import FlaskForm
from sqlalchemy import or_
from wtforms import BooleanField, SelectField, StringField
from wtforms.validators import DataRequired, Length, Optional

from app.models import Cliente, Departamento, Municipio, Servicio, Ubicacion
from app.modulos.comun import SelectId, errores_formulario, obtener_o_404, paginar
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import ubicaciones as svc_ubicaciones

bp = Blueprint('ubicaciones', __name__, url_prefix='/ubicaciones')


class UbicacionForm(FlaskForm):
    nombre = StringField('Nombre', validators=[DataRequired(), Length(max=120)])
    municipio_id = SelectId('Municipio', validators=[DataRequired(message='Selecciona el municipio.')])
    direccion = StringField('Dirección', validators=[DataRequired(), Length(max=255)])
    referencia = StringField('Punto de referencia', validators=[Optional(), Length(max=255)])
    tipo = SelectField('Uso', choices=list(Ubicacion.TIPOS.items()))
    cliente_id = SelectId('Cliente asociado')
    frecuente = BooleanField('Ubicación frecuente')
    activo = BooleanField('Activa', default=True)


class MunicipioForm(FlaskForm):
    departamento_id = SelectId('Departamento', validators=[DataRequired()])
    nombre = StringField('Municipio / distrito', validators=[DataRequired(), Length(max=100)])


CAMPOS = ('nombre', 'direccion', 'referencia', 'tipo', 'frecuente', 'activo')


def _opciones(form):
    form.municipio_id.choices = [(0, '— Selecciona —')] + [
        (m.id, m.nombre_completo) for m in Municipio.query.filter_by(activo=True)
        .order_by(Municipio.departamento_id, Municipio.nombre)]
    form.cliente_id.choices = [(0, '— Ninguno (uso general) —')] + [
        (c.id, c.nombre) for c in Cliente.query.filter_by(activo=True).order_by(Cliente.nombre)]


def _datos(form):
    datos = {c: getattr(form, c).data for c in CAMPOS}
    datos['nombre'], datos['direccion'] = datos['nombre'].strip(), datos['direccion'].strip()
    datos['referencia'] = (datos['referencia'] or '').strip() or None
    datos['municipio_id'] = form.municipio_id.data
    datos['cliente_id'] = form.cliente_id.id_o_none
    return datos


@bp.route('/')
@permiso_requerido('ubicaciones.ver')
def listado():
    consulta = Ubicacion.query.join(Municipio)
    q = request.args.get('q', '').strip()
    if q:
        p = f'%{q}%'
        consulta = consulta.filter(or_(Ubicacion.nombre.ilike(p), Ubicacion.direccion.ilike(p), Municipio.nombre.ilike(p)))
    if request.args.get('departamento', type=int):
        consulta = consulta.filter(Municipio.departamento_id == request.args.get('departamento', type=int))
    if request.args.get('tipo') in Ubicacion.TIPOS:
        consulta = consulta.filter(Ubicacion.tipo == request.args['tipo'])
    if request.args.get('estado', 'activas') == 'activas':
        consulta = consulta.filter(Ubicacion.activo.is_(True))
    pag = paginar(consulta.order_by(Ubicacion.frecuente.desc(), Ubicacion.nombre))
    return render_template('ubicaciones/listado.html', pag=pag, departamentos=Departamento.query.order_by(Departamento.nombre).all(),
                           Ubicacion=Ubicacion)


@bp.route('/nueva', methods=['GET', 'POST'])
@permiso_requerido('ubicaciones.editar')
def nueva():
    form = UbicacionForm()
    _opciones(form)
    if request.method == 'GET' and request.args.get('cliente_id', type=int):
        form.cliente_id.data = request.args.get('cliente_id', type=int)
    if form.validate_on_submit():
        with unidad_de_trabajo():
            ubicacion = svc_ubicaciones.crear(_datos(form))
        flash('Ubicación registrada.', 'success')
        return redirect(url_for('ubicaciones.detalle', id=ubicacion.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('ubicaciones/form.html', form=form, ubicacion=None)


@bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('ubicaciones.editar')
def editar(id):
    ubicacion = obtener_o_404(Ubicacion, id)
    form = UbicacionForm(obj=ubicacion)
    _opciones(form)
    if request.method == 'GET':
        form.cliente_id.data = ubicacion.cliente_id or 0
    if form.validate_on_submit():
        with unidad_de_trabajo():
            svc_ubicaciones.actualizar(ubicacion, _datos(form))
        flash('Ubicación actualizada.', 'success')
        return redirect(url_for('ubicaciones.detalle', id=ubicacion.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('ubicaciones/form.html', form=form, ubicacion=ubicacion)


@bp.route('/<int:id>')
@permiso_requerido('ubicaciones.ver')
def detalle(id):
    ubicacion = obtener_o_404(Ubicacion, id)
    servicios = (Servicio.query.filter(or_(Servicio.origen_id == id, Servicio.destino_id == id))
                 .order_by(Servicio.id.desc()).limit(30).all())
    return render_template('ubicaciones/detalle.html', ubicacion=ubicacion, servicios=servicios, Servicio=Servicio)


@bp.route('/municipios', methods=['GET', 'POST'])
@permiso_requerido('ubicaciones.editar')
def municipios():
    form = MunicipioForm()
    form.departamento_id.choices = [(0, '— Selecciona —')] + [(d.id, d.nombre) for d in Departamento.query.order_by(Departamento.nombre)]
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                svc_ubicaciones.agregar_municipio(form.departamento_id.data, form.nombre.data)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Municipio agregado.', 'success')
            return redirect(url_for('ubicaciones.municipios'))
    elif request.method == 'POST':
        errores_formulario(form)
    departamentos = Departamento.query.order_by(Departamento.nombre).all()
    return render_template('ubicaciones/municipios.html', form=form, departamentos=departamentos)
