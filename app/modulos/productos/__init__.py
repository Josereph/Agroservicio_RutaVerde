from decimal import Decimal

from flask import Blueprint, Response, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from app.extensions import db
from app.models import Bodega, CategoriaProducto, Marca, Presentacion, Producto, UnidadMedida
from app.modulos.comun import RevertirTransaccion, errores_formulario, obtener_o_404, paginar
from app.modulos.productos.forms import NombreForm, NuevoProductoForm, PresentacionForm, ProductoForm
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import empresa as svc_empresa
from app.services import existencias as svc_existencias
from app.services import importacion
from app.services import productos as svc

bp = Blueprint('productos', __name__, url_prefix='/productos')


def _legible(valor: Decimal | None):
    """Decimal sin ceros sobrantes para mostrarlo en un formulario (100.000000000 → 100)."""
    return None if valor is None else Decimal(format(valor.normalize(), 'f'))


def _opciones(form):
    form.categoria_id.choices = [(0, '— Sin categoría —')] + [
        (c.id, c.nombre) for c in CategoriaProducto.query.filter_by(activo=True).order_by(CategoriaProducto.nombre)]
    form.marca_id.choices = [(0, '— Sin marca —')] + [
        (m.id, m.nombre) for m in Marca.query.filter_by(activo=True).order_by(Marca.nombre)]
    form.unidad_base_id.choices = [(u.id, f'{u.nombre} ({u.codigo})') for u in
                                   UnidadMedida.query.filter_by(activo=True).order_by(UnidadMedida.magnitud,
                                                                                       UnidadMedida.factor_base)]


def _datos_producto(form) -> dict:
    return {'sku': form.sku.data, 'nombre': form.nombre.data, 'tipo': form.tipo.data,
            'categoria_id': form.categoria_id.id_o_none, 'marca_id': form.marca_id.id_o_none,
            'unidad_base_id': form.unidad_base_id.data, 'impuesto': form.impuesto.data,
            'ingrediente_activo': (form.ingrediente_activo.data or '').strip() or None,
            'registro_sanitario': (form.registro_sanitario.data or '').strip() or None,
            'existencia_minima': form.existencia_minima.data or 0,
            'controla_lote': form.controla_lote.data, 'controla_vencimiento': form.controla_vencimiento.data,
            'descripcion': (form.descripcion.data or '').strip() or None, 'activo': form.activo.data}


@bp.route('/')
@permiso_requerido('productos.ver')
def listado():
    consulta = Producto.query
    q = request.args.get('q', '').strip()
    if q:
        patron = f'%{q}%'
        consulta = consulta.filter(or_(Producto.nombre.ilike(patron), Producto.sku.ilike(patron),
                                       Producto.ingrediente_activo.ilike(patron),
                                       Producto.presentaciones.any(Presentacion.codigo_barras == q)))
    if request.args.get('categoria', type=int):
        consulta = consulta.filter(Producto.categoria_id == request.args.get('categoria', type=int))
    if request.args.get('tipo') in Producto.TIPOS:
        consulta = consulta.filter(Producto.tipo == request.args['tipo'])
    if request.args.get('inactivos') != '1':
        consulta = consulta.filter(Producto.activo.is_(True))
    pag = paginar(consulta.order_by(Producto.nombre))
    categorias = CategoriaProducto.query.order_by(CategoriaProducto.nombre).all()
    extra = {}
    if current_user.puede('existencias.ver'):
        extra['existencias'] = svc_existencias.por_producto([p.id for p in pag.items])
    return render_template('productos/listado.html', pag=pag, Producto=Producto, categorias=categorias, **extra)


def presentacion_json(p: Presentacion) -> dict:
    producto = p.producto
    return {'id': p.id, 'producto_id': producto.id, 'sku': producto.sku, 'producto': producto.nombre,
            'presentacion': p.nombre, 'descripcion': p.descripcion, 'factor': str(p.factor.normalize()),
            'precio': str(p.precio), 'impuesto': producto.impuesto, 'unidad': producto.unidad_base.codigo,
            'controla_lote': producto.controla_lote, 'controla_vencimiento': producto.controla_vencimiento,
            'costo_presentacion': str((producto.costo_promedio * p.factor).quantize(Decimal('0.0001')))}


@bp.route('/buscar')
@permiso_requerido('productos.ver')
def buscar():
    """Presentaciones activas que coinciden con ``q`` (código de barras, SKU o nombre), en JSON."""
    return jsonify([presentacion_json(p) for p in svc.buscar(request.args.get('q', ''), limite=15)])


@bp.route('/nuevo', methods=['GET', 'POST'])
@permiso_requerido('productos.editar')
def nuevo():
    form = NuevoProductoForm()
    _opciones(form)
    if request.method == 'GET':
        form.pres_nombre.data = 'Unidad'
        form.unidad_base_id.data = next((v for v, t in form.unidad_base_id.choices if t.endswith('(u)')), None)
    if form.validate_on_submit():
        principal = {'nombre': form.pres_nombre.data, 'factor': form.pres_factor.data, 'precio': form.pres_precio.data,
                     'codigo_barras': form.pres_codigo_barras.data}
        try:
            with unidad_de_trabajo():
                producto = svc.crear(_datos_producto(form), principal)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash(f'Producto {producto.sku} registrado.', 'success')
            return redirect(url_for('productos.detalle', id=producto.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('productos/form.html', form=form, producto=None)


@bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('productos.editar')
def editar(id):
    producto = obtener_o_404(Producto, id)
    form = ProductoForm(obj=producto)
    _opciones(form)
    if request.method == 'GET':
        form.categoria_id.data = producto.categoria_id or 0
        form.marca_id.data = producto.marca_id or 0
        form.existencia_minima.data = _legible(producto.existencia_minima)
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                svc.actualizar(producto, _datos_producto(form))
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Producto actualizado.', 'success')
            return redirect(url_for('productos.detalle', id=producto.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('productos/form.html', form=form, producto=producto)


@bp.route('/<int:id>')
@permiso_requerido('productos.ver')
def detalle(id):
    producto = obtener_o_404(Producto, id)
    existencia = svc_existencias.disponible(producto) if current_user.puede('existencias.ver') else None
    return render_template('productos/detalle.html', producto=producto, Producto=Producto,
                           desglose=svc.desglose_iva, existencia=existencia)


def _guardar_presentacion(producto, presentacion=None):
    form = PresentacionForm(obj=presentacion)
    if request.method == 'GET' and presentacion is not None:
        form.factor.data = _legible(presentacion.factor)
        if presentacion.mayoreo_desde is not None:
            form.mayoreo_desde.data = _legible(presentacion.mayoreo_desde)
    if form.validate_on_submit():
        datos = {'nombre': form.nombre.data, 'factor': form.factor.data, 'precio': form.precio.data,
                 'codigo_barras': form.codigo_barras.data, 'activo': form.activo.data,
                 'precio_mayoreo': form.precio_mayoreo.data, 'mayoreo_desde': form.mayoreo_desde.data}
        try:
            with unidad_de_trabajo():
                svc.guardar_presentacion(producto, datos, presentacion)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Presentación guardada.', 'success')
            return redirect(url_for('productos.detalle', id=producto.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('productos/presentacion_form.html', form=form, producto=producto,
                           presentacion=presentacion)


@bp.route('/<int:id>/presentaciones/nueva', methods=['GET', 'POST'])
@permiso_requerido('productos.editar')
def presentacion_nueva(id):
    return _guardar_presentacion(obtener_o_404(Producto, id))


@bp.route('/presentaciones/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('productos.editar')
def presentacion_editar(id):
    presentacion = obtener_o_404(Presentacion, id)
    return _guardar_presentacion(presentacion.producto, presentacion)


@bp.route('/presentaciones/<int:id>/principal', methods=['POST'])
@permiso_requerido('productos.editar')
def presentacion_principal(id):
    presentacion = obtener_o_404(Presentacion, id)
    try:
        with unidad_de_trabajo():
            svc.marcar_principal(presentacion)
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    else:
        flash(f'«{presentacion.nombre}» es ahora la presentación principal.', 'success')
    return redirect(url_for('productos.detalle', id=presentacion.producto_id))


# ------------------------------------------------------------------ categorías y marcas

CATALOGOS = {
    'categorias': (CategoriaProducto, svc.guardar_categoria, 'Categorías de producto', 'tags'),
    'marcas': (Marca, svc.guardar_marca, 'Marcas', 'award'),
}


@bp.route('/<any(categorias, marcas):catalogo>', methods=['GET', 'POST'])
@permiso_requerido('productos.ver')
def catalogo(catalogo):
    modelo, guardar, titulo, icono = CATALOGOS[catalogo]
    form = NombreForm()
    if request.method == 'POST':
        if not current_user.puede('productos.editar'):
            abort(403)
        registro = obtener_o_404(modelo, request.form.get('id', type=int)) if request.form.get('id') else None
        if form.validate_on_submit():
            try:
                with unidad_de_trabajo():
                    guardar(form.nombre.data, registro, form.activo.data)
            except ReglaNegocioError as exc:
                flash(str(exc), 'danger')
            else:
                flash('Guardado.', 'success')
            return redirect(url_for('productos.catalogo', catalogo=catalogo))
        errores_formulario(form)
    registros = modelo.query.order_by(modelo.nombre).all()
    return render_template('productos/catalogo.html', form=form, registros=registros, titulo=titulo,
                           icono=icono, catalogo=catalogo)



# ------------------------------------------------------------------ importación desde CSV

@bp.route('/importar', methods=['GET', 'POST'])
@permiso_requerido('productos.editar')
def importar():
    bodegas = [b for s in svc_empresa.empresa_actual().sucursales if s.activo for b in s.bodegas if b.activo]
    resultado, guardado = None, False
    if request.method == 'POST':
        archivo = request.files.get('archivo')
        bodega = db.session.get(Bodega, request.form.get('bodega_id', type=int) or 0) or (bodegas[0] if bodegas else None)
        simular = request.form.get('accion') != 'importar'
        try:
            if archivo is None or not archivo.filename:
                raise ReglaNegocioError('Elige el archivo CSV.')
            filas = importacion.leer(archivo.read())
            with unidad_de_trabajo():
                resultado = importacion.importar(filas, bodega, current_user,
                                                 permitir_existencias=current_user.puede('existencias.ajustar'))
                resultado['filas'] = len(filas)
                if simular or resultado['errores']:
                    raise RevertirTransaccion
            guardado = True
            flash('Importación terminada.', 'success')
        except RevertirTransaccion:
            pass
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
    return render_template('productos/importar.html', bodegas=bodegas, resultado=resultado, guardado=guardado,
                           columnas=importacion.COLUMNAS, obligatorias=importacion.OBLIGATORIAS,
                           unidades=UnidadMedida.query.order_by(UnidadMedida.codigo).all(), Producto=Producto)


@bp.route('/importar/plantilla.csv')
@permiso_requerido('productos.editar')
def plantilla():
    return Response('\ufeff' + importacion.plantilla_csv(), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename=plantilla_productos.csv'})
