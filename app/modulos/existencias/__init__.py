from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from app.models import Bodega, CategoriaProducto, Lote, MovimientoInventario, Presentacion, Producto
from app.modulos.comun import obtener_o_404, paginar
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import empresa as svc_empresa
from app.services import existencias as svc

bp = Blueprint('existencias', __name__, url_prefix='/existencias')


def _bodegas():
    return [b for s in svc_empresa.empresa_actual().sucursales if s.activo for b in s.bodegas if b.activo]


def _decimal(valor):
    try:
        return Decimal(str(valor).replace(',', '').strip()) if str(valor or '').strip() else None
    except InvalidOperation:
        raise ReglaNegocioError(f'«{valor}» no es un número válido.')


def _fecha(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        raise ReglaNegocioError('Fecha de vencimiento no válida.')


@bp.route('/')
@permiso_requerido('existencias.ver')
def listado():
    consulta = Producto.query.filter(Producto.activo.is_(True))
    q = request.args.get('q', '').strip()
    if q:
        patron = f'%{q}%'
        consulta = consulta.filter(or_(Producto.nombre.ilike(patron), Producto.sku.ilike(patron),
                                       Producto.presentaciones.any(Presentacion.codigo_barras == q)))
    if request.args.get('categoria', type=int):
        consulta = consulta.filter(Producto.categoria_id == request.args.get('categoria', type=int))
    if request.args.get('bajo') == '1':
        consulta = consulta.filter(Producto.id.in_([p.id for p, _ in svc.bajo_minimo()] or [0]))
    pag = paginar(consulta.order_by(Producto.nombre))
    totales = svc.por_producto([p.id for p in pag.items])
    return render_template('existencias/listado.html', pag=pag, totales=totales, valor=svc.valor_inventario(),
                           bajos=len(svc.bajo_minimo()), por_vencer=len(svc.por_vencer(30)),
                           categorias=CategoriaProducto.query.order_by(CategoriaProducto.nombre).all())


@bp.route('/producto/<int:id>')
@permiso_requerido('existencias.ver')
def producto(id):
    p = obtener_o_404(Producto, id)
    return render_template('existencias/producto.html', producto=p, filas=svc.detalle(p), total=svc.disponible(p),
                           kardex=svc.kardex(p), bodegas=_bodegas(), Movimiento=MovimientoInventario,
                           lotes=Lote.query.filter_by(producto_id=p.id).order_by(Lote.vencimiento).all(),
                           con_movimientos=svc.tiene_movimientos(p))


@bp.route('/producto/<int:id>/<any(inicial, ajuste):operacion>', methods=['POST'])
@permiso_requerido('existencias.ajustar')
def registrar(id, operacion):
    p = obtener_o_404(Producto, id)
    try:
        bodega = obtener_o_404(Bodega, request.form.get('bodega_id', type=int))
        with unidad_de_trabajo():
            if request.form.get('lote_id', type=int):
                lote = obtener_o_404(Lote, request.form.get('lote_id', type=int))
            else:
                lote = svc.obtener_lote(p, request.form.get('lote'), _fecha(request.form.get('vencimiento')))
            if operacion == 'inicial':
                if svc.tiene_movimientos(p) and request.form.get('confirmar') != '1':
                    raise ReglaNegocioError('El producto ya tiene movimientos: usa un ajuste por conteo.')
                svc.inventario_inicial(p, bodega, _decimal(request.form.get('cantidad')),
                                       _decimal(request.form.get('costo')), current_user, lote)
                mensaje = 'Inventario inicial registrado.'
            else:
                movimiento = svc.ajustar(p, bodega, _decimal(request.form.get('cantidad')),
                                         request.form.get('motivo', ''), current_user, lote,
                                         _decimal(request.form.get('costo')))
                mensaje = 'Existencia ajustada.' if movimiento else 'La existencia ya coincidía con el conteo.'
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    else:
        flash(mensaje, 'success')
    return redirect(url_for('existencias.producto', id=p.id))


@bp.route('/vencimientos')
@permiso_requerido('existencias.ver')
def vencimientos():
    dias = request.args.get('dias', 60, type=int)
    return render_template('existencias/vencimientos.html', filas=svc.por_vencer(dias), dias=dias, hoy=date.today())
