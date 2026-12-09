from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy import or_
from wtforms import BooleanField, DecimalField, SelectField, StringField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.models import InventarioItem, InventarioMovimiento
from app.modulos.comun import errores_formulario, obtener_o_404, paginar
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import ReglaNegocioError
from app.services import inventario as svc

bp = Blueprint('inventario', __name__, url_prefix='/inventario')


class ItemForm(FlaskForm):
    codigo = StringField('Código', validators=[DataRequired(), Length(max=30)])
    descripcion = StringField('Descripción', validators=[DataRequired(), Length(max=200)])
    categoria = SelectField('Categoría', choices=list(InventarioItem.CATEGORIAS.items()))
    unidad = StringField('Unidad de medida', default='unidad', validators=[DataRequired(), Length(max=20)])
    stock_minimo = DecimalField('Existencia mínima', places=3, default=0, validators=[Optional(), NumberRange(min=0)])
    costo_unitario = DecimalField('Costo unitario', places=2, default=0, validators=[Optional(), NumberRange(min=0)])
    activo = BooleanField('Activo', default=True)


class MovimientoForm(FlaskForm):
    tipo = SelectField('Tipo', choices=list(InventarioMovimiento.TIPOS.items()))
    cantidad = DecimalField('Cantidad', places=3, validators=[DataRequired()])
    costo_unitario = DecimalField('Costo unitario (entradas)', places=2, validators=[Optional(), NumberRange(min=0)])
    motivo = StringField('Motivo / documento', validators=[DataRequired(), Length(max=255)])


@bp.route('/')
@permiso_requerido('inventario.ver')
def listado():
    consulta = InventarioItem.query
    q = request.args.get('q', '').strip()
    if q:
        consulta = consulta.filter(or_(InventarioItem.codigo.ilike(f'%{q}%'), InventarioItem.descripcion.ilike(f'%{q}%')))
    if request.args.get('categoria') in InventarioItem.CATEGORIAS:
        consulta = consulta.filter(InventarioItem.categoria == request.args['categoria'])
    if request.args.get('bajo') == '1':
        consulta = consulta.filter(InventarioItem.stock_minimo > 0, InventarioItem.stock_actual <= InventarioItem.stock_minimo)
    if request.args.get('inactivos') != '1':
        consulta = consulta.filter(InventarioItem.activo.is_(True))
    pag = paginar(consulta.order_by(InventarioItem.codigo))
    return render_template('inventario/listado.html', pag=pag, InventarioItem=InventarioItem)


def _guardar(item, form):
    datos = {'codigo': form.codigo.data.strip().upper(), 'descripcion': form.descripcion.data.strip(),
             'categoria': form.categoria.data, 'unidad': form.unidad.data.strip(),
             'stock_minimo': form.stock_minimo.data or 0, 'costo_unitario': form.costo_unitario.data or 0,
             'activo': form.activo.data}
    return svc.guardar_item(item, datos)


@bp.route('/nuevo', methods=['GET', 'POST'])
@bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('inventario.editar')
def formulario(id=None):
    item = obtener_o_404(InventarioItem, id) if id else None
    form = ItemForm(obj=item)
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                item = _guardar(item, form)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Artículo guardado. Las existencias se modifican solo con movimientos.', 'success')
            return redirect(url_for('inventario.detalle', id=item.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('inventario/form.html', form=form, item=item)


@bp.route('/<int:id>')
@permiso_requerido('inventario.ver')
def detalle(id):
    item = obtener_o_404(InventarioItem, id)
    pag = paginar(item.movimientos.order_by(InventarioMovimiento.fecha.desc(), InventarioMovimiento.id.desc()))
    return render_template('inventario/detalle.html', item=item, pag=pag, form=MovimientoForm(),
                           InventarioMovimiento=InventarioMovimiento)


@bp.route('/<int:id>/movimiento', methods=['POST'])
@permiso_requerido('inventario.editar')
def movimiento(id):
    item = obtener_o_404(InventarioItem, id)
    form = MovimientoForm()
    if not form.validate():
        errores_formulario(form)
        return redirect(url_for('inventario.detalle', id=id))
    if form.tipo.data == 'ajuste' and not current_user.puede('inventario.ajustar'):
        abort(403)
    try:
        with unidad_de_trabajo():
            svc.registrar_movimiento(item, form.tipo.data, form.cantidad.data, form.motivo.data, current_user,
                                     costo_unitario=form.costo_unitario.data)
        flash('Movimiento registrado.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('inventario.detalle', id=id))
