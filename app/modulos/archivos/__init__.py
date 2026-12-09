from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.models import Archivo
from app.modulos.comun import destino_seguro, obtener_o_404, paginar
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import ReglaNegocioError
from app.services import archivos as svc

bp = Blueprint('archivos', __name__, url_prefix='/archivos')

DETALLE_ENTIDAD = {
    'servicio': 'servicios.detalle', 'vehiculo': 'flota.vehiculo_detalle', 'conductor': 'flota.conductor_detalle',
    'incidencia': 'incidencias.detalle', 'mantenimiento': 'mantenimiento.detalle', 'cliente': 'clientes.detalle',
}


def url_entidad(entidad_tipo, entidad_id):
    return url_for(DETALLE_ENTIDAD[entidad_tipo], id=entidad_id)


@bp.app_context_processor
def _contexto():
    return {'url_entidad': url_entidad, 'archivos_de': svc.de_entidad,
            'CATEGORIAS_POR_ENTIDAD': svc.CATEGORIAS_POR_ENTIDAD, 'Archivo': Archivo}


@bp.route('/')
@permiso_requerido('archivos.ver')
def listado():
    consulta = Archivo.query.filter(Archivo.eliminado.is_(False))
    if request.args.get('entidad') in Archivo.ENTIDADES:
        consulta = consulta.filter(Archivo.entidad_tipo == request.args['entidad'])
    if request.args.get('categoria') in Archivo.CATEGORIAS:
        consulta = consulta.filter(Archivo.categoria == request.args['categoria'])
    q = request.args.get('q', '').strip()
    if q:
        consulta = consulta.filter(Archivo.nombre_original.ilike(f'%{q}%') | Archivo.descripcion.ilike(f'%{q}%'))
    pag = paginar(consulta.order_by(Archivo.subido_en.desc()))
    return render_template('archivos/listado.html', pag=pag)


@bp.route('/subir', methods=['POST'])
@permiso_requerido('archivos.subir')
def subir():
    entidad_tipo = request.form.get('entidad_tipo', '')
    entidad_id = request.form.get('entidad_id', type=int)
    if entidad_tipo not in DETALLE_ENTIDAD or not entidad_id:
        abort(400)
    try:
        with unidad_de_trabajo():
            svc.guardar(request.files.get('archivo'), entidad_tipo, entidad_id, request.form.get('categoria', ''),
                        request.form.get('descripcion', ''), current_user,
                        es_legible=request.form.get('es_legible', '1') == '1')
        flash('Archivo adjuntado.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_entidad(entidad_tipo, entidad_id) + '#adjuntos')


@bp.route('/<int:id>')
@permiso_requerido('archivos.ver')
def ver(id):
    archivo = obtener_o_404(Archivo, id)
    if archivo.eliminado:
        abort(404)
    try:
        ruta = svc.ruta_absoluta(archivo)
    except ReglaNegocioError:
        abort(404)
    if not ruta.exists():
        abort(404)
    descargar = request.args.get('descargar') == '1' or not (archivo.es_imagen or archivo.mime == 'application/pdf')
    return send_file(ruta, mimetype=archivo.mime, as_attachment=descargar,
                     download_name=archivo.nombre_original, max_age=0)


@bp.route('/<int:id>/eliminar', methods=['POST'])
@permiso_requerido('archivos.eliminar')
def eliminar(id):
    archivo = obtener_o_404(Archivo, id)
    try:
        with unidad_de_trabajo():
            ruta = svc.eliminar(archivo, request.form.get('motivo', ''), current_user)
        svc.borrar_fisico(ruta)
        flash('Archivo eliminado.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(destino_seguro(request.form.get('volver'),
                                   url_entidad(archivo.entidad_tipo, archivo.entidad_id) + '#adjuntos'))
