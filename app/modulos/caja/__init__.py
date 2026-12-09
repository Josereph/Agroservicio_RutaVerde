"""Caja: apertura de turno, movimientos de efectivo, arqueo y cierre; historial de turnos."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models import MovimientoCaja, PuntoVenta, TurnoCaja, Venta, VentaPago
from app.modulos.comun import obtener_o_404, paginar
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import caja as svc

bp = Blueprint('caja', __name__, url_prefix='/caja')

# Billetes y monedas de dólar para contar el efectivo al cerrar.
DENOMINACIONES = ('100', '50', '20', '10', '5', '1', '0.25', '0.10', '0.05', '0.01')


def _turno_visible(id) -> TurnoCaja:
    turno = obtener_o_404(TurnoCaja, id)
    if turno.usuario_id != current_user.id and not current_user.puede('caja.supervisar'):
        abort(403)
    return turno


@bp.route('/')
@permiso_requerido('caja.operar')
def inicio():
    turno = svc.turno_abierto(current_user)
    if turno is None:
        return render_template('caja/abrir.html', cajas=svc.cajas_disponibles(),
                               ocupadas=TurnoCaja.query.filter_by(estado='abierto').all())
    return render_template('caja/turno_abierto.html', turno=turno, resumen=svc.resumen(turno),
                           Movimiento=MovimientoCaja, FORMAS=VentaPago.FORMAS,
                           ultimas=Venta.query.filter_by(turno_id=turno.id).order_by(Venta.id.desc()).limit(10).all())


@bp.route('/abrir', methods=['POST'])
@permiso_requerido('caja.operar')
def abrir():
    try:
        with unidad_de_trabajo():
            punto = db.session.get(PuntoVenta, request.form.get('punto_venta_id', type=int) or 0)
            svc.abrir(punto, request.form.get('fondo_inicial'), current_user)
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
        return redirect(url_for('caja.inicio'))
    flash('Turno abierto. ¡Buenas ventas!', 'success')
    return redirect(url_for('pos.inicio') if current_user.puede('ventas.vender') else url_for('caja.inicio'))


@bp.route('/movimiento', methods=['POST'])
@permiso_requerido('caja.operar')
def movimiento():
    turno = svc.turno_abierto(current_user)
    if turno is None:
        flash('No tienes un turno abierto.', 'warning')
        return redirect(url_for('caja.inicio'))
    try:
        with unidad_de_trabajo():
            mov = svc.registrar_movimiento(turno, request.form.get('tipo'), request.form.get('monto'),
                                           request.form.get('motivo'), current_user)
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    else:
        flash(f'{MovimientoCaja.TIPOS[mov.tipo]} registrado.', 'success')
    return redirect(url_for('caja.inicio'))


@bp.route('/turnos/<int:id>/cerrar', methods=['GET', 'POST'])
@permiso_requerido('caja.operar')
def cerrar(id):
    turno = _turno_visible(id)
    if not turno.abierto:
        return redirect(url_for('caja.turno', id=turno.id))
    if request.method == 'POST':
        try:
            with unidad_de_trabajo():
                svc.cerrar(turno, request.form.get('efectivo_contado'), request.form.get('observaciones'),
                           current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Turno cerrado.', 'success')
            return redirect(url_for('caja.turno', id=turno.id))
    return render_template('caja/cerrar.html', turno=turno, resumen=svc.resumen(turno),
                           denominaciones=DENOMINACIONES, FORMAS=VentaPago.FORMAS)


@bp.route('/turnos')
@permiso_requerido('caja.operar')
def turnos():
    consulta = TurnoCaja.query
    if not current_user.puede('caja.supervisar'):
        consulta = consulta.filter(TurnoCaja.usuario_id == current_user.id)
    if request.args.get('caja', type=int):
        consulta = consulta.filter(TurnoCaja.punto_venta_id == request.args.get('caja', type=int))
    return render_template('caja/turnos.html', pag=paginar(consulta.order_by(TurnoCaja.abierto_en.desc())),
                           cajas=PuntoVenta.query.order_by(PuntoVenta.nombre).all(), Turno=TurnoCaja)


@bp.route('/turnos/<int:id>')
@permiso_requerido('caja.operar')
def turno(id):
    turno = _turno_visible(id)
    ventas = Venta.query.filter_by(turno_id=turno.id).order_by(Venta.id).all()
    plantilla = 'caja/turno_ticket.html' if request.args.get('formato') == 'ticket' else 'caja/turno.html'
    return render_template(plantilla, turno=turno, resumen=svc.resumen(turno), ventas=ventas,
                           FORMAS=VentaPago.FORMAS, Movimiento=MovimientoCaja)
