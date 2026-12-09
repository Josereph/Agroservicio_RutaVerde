from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy import or_
from wtforms import BooleanField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, Optional

from app.models import Compra, Proveedor
from app.modulos.clientes.forms import validar_documento
from app.modulos.comun import errores_formulario, obtener_o_404, paginar
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import compras as svc
from app.services import empresa as svc_empresa
from app.services import proveedores as svc_proveedores

bp = Blueprint('compras', __name__, url_prefix='/compras')


class ProveedorForm(FlaskForm):
    nombre = StringField('Nombre o razón social', validators=[DataRequired(), Length(max=150)])
    documento = StringField('NIT / DUI', validators=[Optional(), Length(max=30), validar_documento])
    nrc = StringField('NRC', validators=[Optional(), Length(max=30)])
    contacto_nombre = StringField('Persona de contacto', validators=[Optional(), Length(max=120)])
    telefono = StringField('Teléfono', validators=[Optional(), Length(max=30)])
    correo = StringField('Correo', validators=[Optional(), Email(message='Correo no válido.'), Length(max=150)])
    direccion = StringField('Dirección', validators=[Optional(), Length(max=255)])
    notas = TextAreaField('Notas', validators=[Optional(), Length(max=2000)])
    activo = BooleanField('Activo', default=True)


def _bodegas():
    return [b for s in svc_empresa.empresa_actual().sucursales if s.activo for b in s.bodegas if b.activo]


# ------------------------------------------------------------------ compras

@bp.route('/')
@permiso_requerido('compras.ver')
def listado():
    consulta = Compra.query
    if request.args.get('proveedor', type=int):
        consulta = consulta.filter(Compra.proveedor_id == request.args.get('proveedor', type=int))
    if request.args.get('estado') in Compra.ESTADOS:
        consulta = consulta.filter(Compra.estado == request.args['estado'])
    q = request.args.get('q', '').strip()
    if q:
        consulta = consulta.join(Proveedor).filter(or_(Compra.numero_documento.ilike(f'%{q}%'),
                                                       Proveedor.nombre.ilike(f'%{q}%')))
    pag = paginar(consulta.order_by(Compra.fecha.desc(), Compra.id.desc()))
    return render_template('compras/listado.html', pag=pag, Compra=Compra,
                           proveedores=Proveedor.query.order_by(Proveedor.nombre).all())


def _lineas_formulario() -> list[dict]:
    campos = ('presentacion_id', 'cantidad', 'costo_unitario', 'lote', 'vencimiento')
    columnas = {c: request.form.getlist(f'{c}[]') for c in campos}
    lineas = []
    for i in range(len(columnas['presentacion_id'])):
        fila = {c: (columnas[c][i] if i < len(columnas[c]) else '') for c in campos}
        if not fila['presentacion_id']:
            continue
        try:
            fila['presentacion_id'] = int(fila['presentacion_id'])
            fila['vencimiento'] = date.fromisoformat(fila['vencimiento']) if fila['vencimiento'] else None
        except ValueError:
            raise ReglaNegocioError(f'Línea {i + 1}: datos no válidos.')
        lineas.append(fila)
    return lineas


@bp.route('/nueva', methods=['GET', 'POST'])
@permiso_requerido('compras.editar')
def nueva():
    if request.method == 'POST':
        try:
            fecha = date.fromisoformat(request.form.get('fecha') or date.today().isoformat())
            datos = {'proveedor_id': request.form.get('proveedor_id', type=int),
                     'bodega_id': request.form.get('bodega_id', type=int),
                     'tipo_documento': request.form.get('tipo_documento'),
                     'numero_documento': request.form.get('numero_documento'), 'fecha': fecha,
                     'observaciones': request.form.get('observaciones')}
            with unidad_de_trabajo():
                compra = svc.registrar(datos, _lineas_formulario(), current_user)
        except (ReglaNegocioError, ValueError) as exc:
            flash(str(exc) if isinstance(exc, ReglaNegocioError) else 'Fecha no válida.', 'danger')
        else:
            flash(f'Compra registrada: entraron {len(compra.lineas)} productos al inventario.', 'success')
            return redirect(url_for('compras.detalle', id=compra.id))
    return render_template('compras/form.html', Compra=Compra, bodegas=_bodegas(), hoy=date.today(),
                           proveedores=Proveedor.query.filter_by(activo=True).order_by(Proveedor.nombre).all())


@bp.route('/<int:id>')
@permiso_requerido('compras.ver')
def detalle(id):
    return render_template('compras/detalle.html', compra=obtener_o_404(Compra, id), Compra=Compra)


@bp.route('/<int:id>/anular', methods=['POST'])
@permiso_requerido('compras.anular')
def anular(id):
    compra = obtener_o_404(Compra, id)
    try:
        with unidad_de_trabajo():
            svc.anular(compra, request.form.get('motivo', ''), current_user)
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    else:
        flash('Compra anulada: la mercadería se retiró del inventario.', 'success')
    return redirect(url_for('compras.detalle', id=compra.id))


# ------------------------------------------------------------------ proveedores

@bp.route('/proveedores')
@permiso_requerido('compras.ver')
def proveedores():
    consulta = Proveedor.query
    q = request.args.get('q', '').strip()
    if q:
        consulta = consulta.filter(or_(Proveedor.nombre.ilike(f'%{q}%'), Proveedor.documento.ilike(f'%{q}%')))
    if request.args.get('inactivos') != '1':
        consulta = consulta.filter(Proveedor.activo.is_(True))
    return render_template('compras/proveedores.html', pag=paginar(consulta.order_by(Proveedor.nombre)))


def _datos_proveedor(form):
    datos = {c: getattr(form, c).data for c in svc_proveedores.CAMPOS}
    for c in ('documento', 'nrc', 'contacto_nombre', 'telefono', 'correo', 'direccion', 'notas'):
        datos[c] = (datos[c] or '').strip() or None
    return datos


def _formulario_proveedor(proveedor=None):
    form = ProveedorForm(obj=proveedor)
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                proveedor = svc_proveedores.guardar(_datos_proveedor(form), proveedor)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Proveedor guardado.', 'success')
            return redirect(url_for('compras.proveedor', id=proveedor.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('compras/proveedor_form.html', form=form, proveedor=proveedor)


@bp.route('/proveedores/nuevo', methods=['GET', 'POST'])
@permiso_requerido('compras.editar')
def proveedor_nuevo():
    return _formulario_proveedor()


@bp.route('/proveedores/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('compras.editar')
def proveedor_editar(id):
    return _formulario_proveedor(obtener_o_404(Proveedor, id))


@bp.route('/proveedores/<int:id>')
@permiso_requerido('compras.ver')
def proveedor(id):
    p = obtener_o_404(Proveedor, id)
    return render_template('compras/proveedor.html', proveedor=p, compras=svc.del_proveedor(p), Compra=Compra)
