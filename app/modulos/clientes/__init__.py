from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from sqlalchemy import or_

from flask_login import current_user

from app.extensions import db
from app.models import Cliente, Municipio, PrecioEspecial, Presentacion, Producto, Servicio
from app.modulos.clientes.forms import ClienteForm
from app.modulos.comun import RevertirTransaccion, errores_formulario, obtener_o_404, paginar
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import archivos as svc_archivos
from app.services import clientes as svc_clientes
from app.services import finanzas as svc_finanzas
from app.services import precios as svc_precios

bp = Blueprint('clientes', __name__, url_prefix='/clientes')

CAMPOS = ('tipo', 'nombre', 'documento', 'nrc', 'contacto_nombre', 'telefono', 'correo', 'direccion', 'notas', 'activo')  # campos del formulario


def _opciones_municipio(form):
    form.municipio_id.choices = [(0, '— Sin especificar —')] + [
        (m.id, m.nombre_completo) for m in Municipio.query.join(Municipio.departamento)
        .order_by(Municipio.departamento_id, Municipio.nombre)]


def _datos(form) -> dict:
    datos = {c: getattr(form, c).data for c in CAMPOS}
    for c in ('documento', 'nrc', 'contacto_nombre', 'telefono', 'correo', 'direccion', 'notas'):
        datos[c] = (datos[c] or '').strip() or None
    datos['nombre'] = datos['nombre'].strip()
    datos['municipio_id'] = form.municipio_id.id_o_none
    return datos


def _condiciones(cliente, form):
    if current_user.puede('clientes.precios'):
        svc_precios.condiciones(cliente, form.mayorista.data, form.descuento.data)


@bp.route('/')
@permiso_requerido('clientes.ver')
def listado():
    consulta = Cliente.query
    q = request.args.get('q', '').strip()
    if q:
        patron = f'%{q}%'
        consulta = consulta.filter(or_(Cliente.nombre.ilike(patron), Cliente.documento.ilike(patron),
                                       Cliente.telefono.ilike(patron), Cliente.correo.ilike(patron)))
    if request.args.get('tipo') in Cliente.TIPOS:
        consulta = consulta.filter(Cliente.tipo == request.args['tipo'])
    estado = request.args.get('estado', 'activos')
    if estado == 'activos':
        consulta = consulta.filter(Cliente.activo.is_(True))
    elif estado == 'inactivos':
        consulta = consulta.filter(Cliente.activo.is_(False))
    pag = paginar(consulta.order_by(Cliente.nombre))
    return render_template('clientes/listado.html', pag=pag, Cliente=Cliente)


@bp.route('/nuevo', methods=['GET', 'POST'])
@permiso_requerido('clientes.editar')
def nuevo():
    form = ClienteForm()
    _opciones_municipio(form)
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                cliente = svc_clientes.crear(_datos(form))
                _condiciones(cliente, form)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Cliente registrado.', 'success')
            return redirect(url_for('clientes.detalle', id=cliente.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('clientes/form.html', form=form, cliente=None)


@bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('clientes.editar')
def editar(id):
    cliente = obtener_o_404(Cliente, id)
    form = ClienteForm(obj=cliente)
    _opciones_municipio(form)
    if request.method == 'GET':
        form.municipio_id.data = cliente.municipio_id or 0
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                svc_clientes.actualizar(cliente, _datos(form))
                _condiciones(cliente, form)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Cliente actualizado.', 'success')
            return redirect(url_for('clientes.detalle', id=cliente.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('clientes/form.html', form=form, cliente=cliente)


@bp.route('/<int:id>')
@permiso_requerido('clientes.ver')
def detalle(id):
    cliente = obtener_o_404(Cliente, id)
    servicios = cliente.servicios.order_by(Servicio.id.desc()).limit(50).all()
    saldo = sum((svc_finanzas.saldo_servicio(s) for s in cliente.servicios.filter(Servicio.estado != 'cancelado')),
                start=svc_finanzas.CERO)
    archivos = svc_archivos.de_entidad('cliente', cliente.id)
    presentaciones = (Presentacion.query.join(Producto).filter(Presentacion.activo.is_(True), Producto.activo.is_(True))
                      .order_by(Producto.nombre, Presentacion.nombre).all()
                      if current_user.puede('clientes.precios') else [])
    return render_template('clientes/detalle.html', cliente=cliente, servicios=servicios, saldo=saldo,
                           archivos=archivos, Servicio=Servicio, presentaciones=presentaciones)


@bp.route('/<int:id>/precios-especiales', methods=['POST'])
@permiso_requerido('clientes.precios')
def precio_especial(id):
    """Asigna o cambia el precio especial del cliente para una presentación."""
    cliente = obtener_o_404(Cliente, id)
    presentacion = db.session.get(Presentacion, request.form.get('presentacion_id', type=int) or 0)
    try:
        with unidad_de_trabajo():
            svc_precios.guardar_especial(cliente, presentacion, request.form.get('precio'))
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    else:
        flash('Precio especial guardado.', 'success')
    return redirect(url_for('clientes.detalle', id=cliente.id) + '#precios')


@bp.route('/precios-especiales/<int:id>/eliminar', methods=['POST'])
@permiso_requerido('clientes.precios')
def quitar_precio_especial(id):
    especial = obtener_o_404(PrecioEspecial, id)
    cliente_id = especial.cliente_id
    with unidad_de_trabajo():
        svc_precios.quitar_especial(especial)
    flash('Precio especial eliminado: el cliente vuelve a pagar el precio de lista.', 'success')
    return redirect(url_for('clientes.detalle', id=cliente_id) + '#precios')


@bp.route('/<int:id>/eliminar', methods=['POST'])
@permiso_requerido('clientes.editar')
def eliminar(id):
    """Elimina solo clientes sin historial; si lo tienen, se desactivan."""
    cliente = obtener_o_404(Cliente, id)
    with unidad_de_trabajo():
        eliminado = svc_clientes.eliminar(cliente)
    if not eliminado:
        flash('El cliente tiene historial (servicios, ubicaciones o documentos): se desactivó en lugar de '
              'eliminarse.', 'warning')
        return redirect(url_for('clientes.detalle', id=cliente.id))
    flash('Cliente eliminado.', 'success')
    return redirect(url_for('clientes.listado'))


@bp.route('/importar', methods=['GET', 'POST'])
@permiso_requerido('clientes.editar')
def importar():
    resultado, guardado = None, False
    if request.method == 'POST':
        archivo = request.files.get('archivo')
        try:
            if archivo is None or not archivo.filename:
                raise ReglaNegocioError('Elige el archivo CSV.')
            filas = svc_clientes.leer(archivo.read())
            with unidad_de_trabajo():
                resultado = svc_clientes.importar(filas)
                resultado['filas'] = len(filas)
                if request.form.get('accion') != 'importar' or resultado['errores']:
                    raise RevertirTransaccion
            guardado = True
            flash('Importación terminada.', 'success')
        except RevertirTransaccion:
            pass
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
    return render_template('clientes/importar.html', resultado=resultado, guardado=guardado,
                           columnas=svc_clientes.COLUMNAS_IMPORTACION)


@bp.route('/importar/plantilla.csv')
@permiso_requerido('clientes.editar')
def plantilla():
    return Response('\ufeff' + svc_clientes.plantilla_csv(), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename=plantilla_clientes.csv'})
