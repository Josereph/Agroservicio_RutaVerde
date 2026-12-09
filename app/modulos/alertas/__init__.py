from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models import Alerta
from app.modulos.comun import obtener_o_404, paginar
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import alertas as svc

bp = Blueprint('alertas', __name__, url_prefix='/alertas')

DESTINO_ENTIDAD = {'servicio': 'servicios.detalle', 'conductor': 'flota.conductor_detalle',
                   'vehiculo': 'flota.vehiculo_detalle', 'incidencia': 'incidencias.detalle',
                   'inventario_item': 'inventario.detalle'}


@bp.app_template_global()
def url_alerta(alerta):
    endpoint = DESTINO_ENTIDAD.get(alerta.entidad_tipo)
    return url_for(endpoint, id=alerta.entidad_id) if endpoint and alerta.entidad_id else None


@bp.route('/')
@permiso_requerido('alertas.ver')
def listado():
    svc.actualizar()
    consulta = Alerta.query
    estado = request.args.get('estado', 'activa')
    if estado in Alerta.ESTADOS:
        consulta = consulta.filter(Alerta.estado == estado)
    if request.args.get('prioridad') in Alerta.PRIORIDADES:
        consulta = consulta.filter(Alerta.prioridad == request.args['prioridad'])
    orden = db.case({'critica': 0, 'alta': 1, 'media': 2}, value=Alerta.prioridad, else_=3)
    pag = paginar(consulta.order_by(orden, Alerta.creada_en.desc()))
    return render_template('alertas/listado.html', pag=pag, Alerta=Alerta)


@bp.route('/actualizar', methods=['POST'])
@permiso_requerido('alertas.ver')
def actualizar():
    activas = svc.actualizar(forzar=True)
    flash(f'Alertas recalculadas: {activas} activas.', 'info')
    return redirect(url_for('alertas.listado'))


@bp.route('/<int:id>/<accion>', methods=['POST'])
@permiso_requerido('alertas.gestionar')
def gestionar(id, accion):
    alerta = obtener_o_404(Alerta, id)
    try:
        with unidad_de_trabajo():
            svc.gestionar(alerta, accion, request.form.get('nota'), current_user)
    except ReglaNegocioError as exc:
        flash(str(exc), 'warning')
    else:
        flash('Alerta actualizada.', 'success')
    return redirect(url_for('alertas.listado'))
