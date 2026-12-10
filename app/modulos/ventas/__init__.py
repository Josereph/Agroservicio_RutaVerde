"""Ventas: consulta, detalle, anulación, devoluciones y reimpresión (ticket 80 mm y hoja carta)."""
from datetime import date, datetime, time, timedelta

import csv
import io

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from app.extensions import db
from app.models import Cliente, Devolucion, Municipio, PuntoVenta, Servicio, Ubicacion, Venta, VentaPago
from app.modulos.comun import obtener_o_404, paginar
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import caja, configuracion, devoluciones, empresa, entregas, reportes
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
    venta = obtener_o_404(Venta, id)
    recien = request.args.get('devolucion', type=int)
    return render_template('ventas/detalle.html', venta=venta, Venta=Venta, FORMAS=VentaPago.FORMAS,
                           entrega=entregas.de_venta(venta), Servicio=Servicio,
                           recien=recien if any(d.id == recien for d in venta.devoluciones) else None)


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


@bp.route('/<int:id>/devolver', methods=['GET', 'POST'])
@permiso_requerido('ventas.devolver')
def devolver(id):
    """Devolución parcial o total de una venta, haya o no caja abierta."""
    venta = obtener_o_404(Venta, id)
    if request.method == 'POST':
        lineas = [{'venta_linea_id': l.id, 'cantidad': request.form.get(f'cantidad_{l.id}') or '0',
                   'reingresa': request.form.get(f'danado_{l.id}') != '1'} for l in venta.lineas]
        try:
            with unidad_de_trabajo():
                devolucion = devoluciones.registrar(venta, lineas, request.form, current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash(f'Devolución {devolucion.codigo} registrada: reintegra {devolucion.total} al cliente.', 'success')
            return redirect(url_for('ventas.detalle', id=venta.id, devolucion=devolucion.id))
    return render_template('ventas/devolver.html', venta=venta, FORMAS=Devolucion.FORMAS,
                           turno=caja.turno_abierto(current_user))


@bp.route('/devoluciones')
@permiso_requerido('ventas.ver')
def lista_devoluciones():
    desde = _fecha('desde', date.today() - timedelta(days=30))
    hasta = _fecha('hasta', date.today())
    filtro = [Devolucion.fecha >= datetime.combine(desde, time.min),
              Devolucion.fecha < datetime.combine(hasta + timedelta(days=1), time.min)]
    pag = paginar(Devolucion.query.filter(*filtro).order_by(Devolucion.fecha.desc(), Devolucion.id.desc()))
    total = db.session.query(func.coalesce(func.sum(Devolucion.total), 0)).filter(*filtro).scalar()
    return render_template('ventas/devoluciones.html', pag=pag, desde=desde, hasta=hasta, total=total,
                           FORMAS=Devolucion.FORMAS)


@bp.route('/devoluciones/<int:id>/ticket')
@permiso_requerido('ventas.ver')
def ticket_devolucion(id):
    return render_template('ventas/devolucion_ticket.html', devolucion=obtener_o_404(Devolucion, id),
                           empresa=empresa.empresa_actual(), FORMAS=Devolucion.FORMAS,
                           imprimir=request.args.get('imprimir') == '1')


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


# ------------------------------------------------------------------ entregas a domicilio (H6)

@bp.route('/<int:id>/entrega', methods=['GET', 'POST'])
@permiso_requerido('entregas.programar')
def entrega(id):
    venta = obtener_o_404(Venta, id)
    vigente = entregas.de_venta(venta)
    if vigente is not None:
        flash(f'La venta ya tiene la entrega {vigente.codigo}.', 'info')
        return redirect(url_for('ventas.detalle', id=venta.id))
    if request.method == 'POST':
        datos = request.form.to_dict()
        if datos.get('inicio_fecha'):
            datos['inicio'] = f"{datos['inicio_fecha']}T{datos.get('inicio_hora') or '08:00'}"
        try:
            with unidad_de_trabajo():
                servicio = entregas.programar(venta, datos, current_user)
        except (ReglaNegocioError, ValueError) as exc:
            flash(str(exc) if isinstance(exc, ReglaNegocioError) else 'Datos de la entrega no válidos.', 'danger')
        else:
            flash(f'Entrega {servicio.codigo} programada. La logística asigna vehículo y conductor.', 'success')
            return redirect(url_for('ventas.detalle', id=venta.id))
    cliente = venta.cliente
    direcciones = Ubicacion.query.filter(Ubicacion.activo.is_(True), Ubicacion.tipo != 'origen',
                                         Ubicacion.cliente_id.isnot(None))
    if cliente is not None:
        direcciones = direcciones.filter(Ubicacion.cliente_id == cliente.id)
    direcciones = direcciones.order_by(Ubicacion.nombre).all()
    return render_template(
        'ventas/entrega.html', venta=venta, cliente=cliente, direcciones=direcciones, Servicio=Servicio,
        carga=entregas.carga(venta), hoy=date.today(),
        clientes=Cliente.query.filter_by(activo=True).order_by(Cliente.nombre).all() if cliente is None else [],
        municipios=Municipio.query.filter_by(activo=True).order_by(Municipio.departamento_id, Municipio.nombre).all())


@bp.route('/entregas')
@permiso_requerido('ventas.ver')
def lista_entregas():
    consulta = Servicio.query.filter(Servicio.venta_id.isnot(None))
    estado = request.args.get('estado', 'abiertas')
    if estado == 'abiertas':
        consulta = consulta.filter(Servicio.estado.in_(Servicio.ESTADOS_ABIERTOS))
    elif estado in Servicio.ESTADOS:
        consulta = consulta.filter(Servicio.estado == estado)
    consulta = consulta.order_by(Servicio.fecha_programada_inicio.is_(None), Servicio.fecha_programada_inicio,
                                 Servicio.id.desc())
    return render_template('ventas/entregas.html', pag=paginar(consulta), Servicio=Servicio, estado=estado)
