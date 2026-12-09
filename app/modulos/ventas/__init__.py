"""Ventas: consulta, detalle, anulación y reimpresión (ticket 80 mm y hoja carta)."""
from datetime import date, datetime, time, timedelta

import csv
import io

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from app.extensions import db
from app.models import PuntoVenta, Venta, VentaPago
from app.modulos.comun import obtener_o_404, paginar
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import configuracion, empresa, reportes
from app.services import ventas as svc

bp = Blueprint('ventas', __name__, url_prefix='/ventas')


def _fecha(nombre: str, por_defecto: date) -> date:
    try:
        return date.fromisoformat(request.args.get(nombre) or '')
    except ValueError:
        return por_defecto


@bp.route('/')
@permiso_requerido('ventas.ver')
def listado():
    desde = _fecha('desde', date.today())
    hasta = _fecha('hasta', desde)
    filtro = [Venta.fecha >= datetime.combine(desde, time.min),
              Venta.fecha < datetime.combine(hasta + timedelta(days=1), time.min)]
    if request.args.get('caja', type=int):
        filtro.append(Venta.punto_venta_id == request.args.get('caja', type=int))
    if request.args.get('estado') in Venta.ESTADOS:
        filtro.append(Venta.estado == request.args['estado'])
    q = request.args.get('q', '').strip()
    if q:
        filtro.append(or_(Venta.codigo.ilike(f'%{q}%'), Venta.cliente_nombre.ilike(f'%{q}%'),
                          Venta.cliente_documento == q))
    pag = paginar(Venta.query.filter(*filtro).order_by(Venta.fecha.desc(), Venta.id.desc()))
    vigentes = [*filtro, Venta.estado == 'completada']
    total, iva, cantidad = db.session.query(func.coalesce(func.sum(Venta.total), 0),
                                            func.coalesce(func.sum(Venta.iva), 0), func.count(Venta.id)
                                            ).filter(*vigentes).one()
    por_forma = dict(db.session.query(VentaPago.forma, func.sum(VentaPago.monto)).join(Venta)
                     .filter(*vigentes).group_by(VentaPago.forma).all())
    return render_template('ventas/listado.html', pag=pag, Venta=Venta, desde=desde, hasta=hasta,
                           cajas=PuntoVenta.query.order_by(PuntoVenta.nombre).all(), FORMAS=VentaPago.FORMAS,
                           totales={'total': total, 'iva': iva, 'cantidad': cantidad, 'formas': por_forma})


@bp.route('/<int:id>')
@permiso_requerido('ventas.ver')
def detalle(id):
    return render_template('ventas/detalle.html', venta=obtener_o_404(Venta, id), Venta=Venta,
                           FORMAS=VentaPago.FORMAS)


@bp.route('/<int:id>/anular', methods=['POST'])
@permiso_requerido('ventas.anular')
def anular(id):
    venta = obtener_o_404(Venta, id)
    try:
        with unidad_de_trabajo():
            svc.anular(venta, request.form.get('motivo', ''), current_user)
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    else:
        flash(f'Venta {venta.codigo} anulada; la mercadería regresó al inventario.', 'success')
    return redirect(url_for('ventas.detalle', id=venta.id))


@bp.route('/reporte')
@permiso_requerido('ventas.ver', 'reportes.ver', 'compras.ver')
def reporte():
    """Ventas por producto con costo y ganancia (requiere ver costos: ``compras.ver``)."""
    desde = _fecha('desde', date.today())
    hasta = _fecha('hasta', date.today())
    if hasta < desde:
        desde, hasta = hasta, desde
    inicio, fin = datetime.combine(desde, time.min), datetime.combine(hasta + timedelta(days=1), time.min)
    filas = reportes.ventas_por_producto(inicio, fin)
    resumen = reportes.ventas_resumen(inicio, fin)
    if request.args.get('formato') == 'csv':
        return _csv_reporte(filas, desde, hasta)
    return render_template('ventas/reporte.html', filas=filas, resumen=resumen, desde=desde, hasta=hasta,
                           FORMAS=VentaPago.FORMAS)


def _csv_reporte(filas, desde, hasta):
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=';')
    escritor.writerow(['Código', 'Producto', 'Unidad', 'Cantidad', 'Ventas', 'Importe con IVA', 'Importe sin IVA',
                       'Costo', 'Ganancia', 'Margen %'])
    for f in filas:
        p = f['producto']
        escritor.writerow([p.sku, p.nombre, p.unidad_base.codigo, f['cantidad_base'], f['ventas'], f['total'],
                           f['neto'], f['costo'], f['ganancia'], f['margen']])
    nombre = f'ventas_por_producto_{desde.isoformat()}_{hasta.isoformat()}.csv'
    # BOM para que Excel en Windows reconozca los acentos.
    return Response('\ufeff' + salida.getvalue(), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename={nombre}'})


def _imprimible(plantilla: str, id: int):
    return render_template(plantilla, venta=obtener_o_404(Venta, id), empresa=empresa.empresa_actual(),
                           FORMAS=VentaPago.FORMAS, imprimir=request.args.get('imprimir') == '1',
                           pie=configuracion.obtener('ticket_pie'))


@bp.route('/<int:id>/ticket')
@permiso_requerido('ventas.ver')
def ticket(id):
    return _imprimible('ventas/ticket.html', id)


@bp.route('/<int:id>/comprobante')
@permiso_requerido('ventas.ver')
def comprobante(id):
    return _imprimible('ventas/comprobante.html', id)
