from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from app.models import Conductor, Mantenimiento, Servicio, TipoVehiculo, Vehiculo
from app.modulos.comun import errores_formulario, obtener_o_404, paginar
from app.modulos.flota.forms import ConductorForm, VehiculoForm
from app.permisos import permiso_requerido
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import flota as svc_flota
from app.services import mantenimiento as svc_mant
from app.utils.fechas import hoy

bp = Blueprint('flota', __name__, url_prefix='/flota')

CAMPOS_VEHICULO = ('codigo_unidad', 'placa', 'vin', 'tipo_id', 'marca', 'modelo', 'anio', 'capacidad_kg', 'volumen_m3',
                   'km_actual', 'aseguradora', 'poliza_numero', 'fecha_venc_seguro', 'fecha_venc_circulacion',
                   'observaciones', 'activo')
CAMPOS_CONDUCTOR = ('nombre', 'documento', 'telefono', 'correo', 'licencia_numero', 'licencia_categoria',
                    'licencia_vencimiento', 'estado', 'notas')


def _limpiar(datos: dict) -> dict:
    return {k: (v.strip() or None) if isinstance(v, str) else v for k, v in datos.items()}


# ------------------------------------------------------------------ vehículos

def _datos_vehiculo(form):
    datos = _limpiar({c: getattr(form, c).data for c in CAMPOS_VEHICULO})
    datos['placa'] = datos['placa'].upper()
    datos['vin'] = datos['vin'].upper() if datos['vin'] else None
    datos['km_actual'] = datos['km_actual'] or 0
    return datos


@bp.route('/vehiculos')
@permiso_requerido('vehiculos.ver')
def vehiculos():
    consulta = Vehiculo.query
    q = request.args.get('q', '').strip()
    if q:
        p = f'%{q}%'
        consulta = consulta.filter(or_(Vehiculo.placa.ilike(p), Vehiculo.codigo_unidad.ilike(p),
                                       Vehiculo.marca.ilike(p), Vehiculo.modelo.ilike(p)))
    if request.args.get('estado') in Vehiculo.ESTADOS:
        consulta = consulta.filter(Vehiculo.estado == request.args['estado'])
    if request.args.get('tipo', type=int):
        consulta = consulta.filter(Vehiculo.tipo_id == request.args.get('tipo', type=int))
    if request.args.get('baja') != '1':
        consulta = consulta.filter(Vehiculo.activo.is_(True))
    pag = paginar(consulta.order_by(Vehiculo.codigo_unidad))
    return render_template('flota/vehiculos.html', pag=pag, Vehiculo=Vehiculo, tipos=TipoVehiculo.query.order_by(TipoVehiculo.nombre).all(),
                           hoy=hoy())


def _form_vehiculo(vehiculo=None):
    form = VehiculoForm(obj=vehiculo)
    form.tipo_id.choices = [(0, '— Selecciona —')] + [(t.id, t.nombre) for t in TipoVehiculo.query.filter_by(activo=True).order_by(TipoVehiculo.nombre)]
    return form


@bp.route('/vehiculos/nuevo', methods=['GET', 'POST'])
@permiso_requerido('vehiculos.editar')
def vehiculo_nuevo():
    form = _form_vehiculo()
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                vehiculo = svc_flota.crear_vehiculo(_datos_vehiculo(form), form.estado.data)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Vehículo registrado.', 'success')
            return redirect(url_for('flota.vehiculo_detalle', id=vehiculo.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('flota/vehiculo_form.html', form=form, vehiculo=None)


@bp.route('/vehiculos/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('vehiculos.editar')
def vehiculo_editar(id):
    vehiculo = obtener_o_404(Vehiculo, id)
    form = _form_vehiculo(vehiculo)
    estado_manual = svc_flota.estado_editable(vehiculo)
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                svc_flota.actualizar_vehiculo(vehiculo, _datos_vehiculo(form), form.estado.data)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Vehículo actualizado.', 'success')
            return redirect(url_for('flota.vehiculo_detalle', id=vehiculo.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('flota/vehiculo_form.html', form=form, vehiculo=vehiculo, estado_manual=estado_manual)


@bp.route('/vehiculos/<int:id>')
@permiso_requerido('vehiculos.ver')
def vehiculo_detalle(id):
    vehiculo = obtener_o_404(Vehiculo, id)
    servicios = vehiculo.servicios.order_by(Servicio.fecha_programada_inicio.desc()).limit(20).all()
    mantenimientos = vehiculo.mantenimientos.order_by(Mantenimiento.fecha_programada.desc()).limit(20).all()
    return render_template('flota/vehiculo_detalle.html', vehiculo=vehiculo, servicios=servicios,
                           mantenimientos=mantenimientos, proximo=svc_mant.proximos(vehiculo), Servicio=Servicio,
                           Mantenimiento=Mantenimiento, hoy=hoy())


@bp.route('/vehiculos/<int:id>/liberar', methods=['POST'])
@permiso_requerido('mantenimiento.liberar')
def vehiculo_liberar(id):
    vehiculo = obtener_o_404(Vehiculo, id)
    try:
        with unidad_de_trabajo():
            svc_mant.liberar_vehiculo(vehiculo, request.form.get('nota', ''), current_user)
        flash('Vehículo liberado y disponible.', 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('flota.vehiculo_detalle', id=id))


# ------------------------------------------------------------------ conductores

def _datos_conductor(form):
    datos = _limpiar({c: getattr(form, c).data for c in CAMPOS_CONDUCTOR})
    doc = datos['documento'].replace('-', '')
    datos['documento'] = f'{doc[:8]}-{doc[8:]}'
    return datos


@bp.route('/conductores')
@permiso_requerido('conductores.ver')
def conductores():
    consulta = Conductor.query
    q = request.args.get('q', '').strip()
    if q:
        p = f'%{q}%'
        filtros = [Conductor.nombre.ilike(p), Conductor.licencia_numero.ilike(p)]
        if current_user.puede('conductores.datos_personales'):
            filtros.append(Conductor.documento.ilike(p))
        consulta = consulta.filter(or_(*filtros))
    estado = request.args.get('estado', 'vigentes')
    if estado == 'vigentes':
        consulta = consulta.filter(Conductor.estado != 'inactivo')
    elif estado in Conductor.ESTADOS:
        consulta = consulta.filter(Conductor.estado == estado)
    pag = paginar(consulta.order_by(Conductor.nombre))
    return render_template('flota/conductores.html', pag=pag, Conductor=Conductor, hoy=hoy())


@bp.route('/conductores/nuevo', methods=['GET', 'POST'])
@permiso_requerido('conductores.editar')
def conductor_nuevo():
    form = ConductorForm()
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                conductor = svc_flota.crear_conductor(_datos_conductor(form))
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Conductor registrado.', 'success')
            return redirect(url_for('flota.conductor_detalle', id=conductor.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('flota/conductor_form.html', form=form, conductor=None)


@bp.route('/conductores/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('conductores.editar', 'conductores.datos_personales')
def conductor_editar(id):
    conductor = obtener_o_404(Conductor, id)
    form = ConductorForm(obj=conductor)
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                svc_flota.actualizar_conductor(conductor, _datos_conductor(form))
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Conductor actualizado.', 'success')
            return redirect(url_for('flota.conductor_detalle', id=conductor.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('flota/conductor_form.html', form=form, conductor=conductor)


@bp.route('/conductores/<int:id>')
@permiso_requerido('conductores.ver')
def conductor_detalle(id):
    conductor = obtener_o_404(Conductor, id)
    servicios = conductor.servicios.order_by(Servicio.fecha_programada_inicio.desc()).limit(20).all()
    return render_template('flota/conductor_detalle.html', conductor=conductor, servicios=servicios,
                           Servicio=Servicio, hoy=hoy())
