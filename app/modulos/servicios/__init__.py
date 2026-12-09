import csv
from io import StringIO

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models import (Cliente, Conductor, Incidencia, NivelFragilidad, Servicio, ServicioEvento, TipoServicio,
                        Ubicacion, Vehiculo)
from app.modulos.comun import errores_formulario, obtener_o_404, paginar, rango_fechas
from app.modulos.servicios.forms import AsignacionForm, EstadoForm, ReabrirForm, SeguimientoForm, ServicioForm
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import ReglaNegocioError, auditoria
from app.services import finanzas as svc_finanzas
from app.services import servicios as svc
from app.utils.fechas import ahora

bp = Blueprint('servicios', __name__, url_prefix='/servicios')

CAMPOS = ('cliente_id', 'tipo_servicio_id', 'prioridad', 'origen_id', 'destino_id', 'descripcion_carga', 'peso_kg',
          'volumen_m3', 'unidades', 'precio_acordado', 'observaciones', 'fecha_programada_inicio',
          'fecha_programada_fin')
DETALLE = 'servicios.detalle'


def _opciones(form, servicio=None):
    clientes = Cliente.query.filter((Cliente.activo.is_(True)) | (Cliente.id == getattr(servicio, 'cliente_id', None)))
    form.cliente_id.choices = [(0, '— Selecciona —')] + [(c.id, c.nombre) for c in clientes.order_by(Cliente.nombre)]
    form.tipo_servicio_id.choices = [(0, '— Selecciona —')] + [(t.id, t.nombre) for t in TipoServicio.query.filter_by(activo=True).order_by(TipoServicio.nombre)]
    form.fragilidad_id.choices = [(0, '— Sin especificar —')] + [(f.id, f.nombre) for f in NivelFragilidad.query.order_by(NivelFragilidad.orden)]
    ids_actuales = {getattr(servicio, 'origen_id', None), getattr(servicio, 'destino_id', None)}
    ubicaciones = Ubicacion.query.filter((Ubicacion.activo.is_(True)) | (Ubicacion.id.in_(ids_actuales - {None})))
    lista = [(u.id, u.descripcion_corta) for u in ubicaciones.order_by(Ubicacion.frecuente.desc(), Ubicacion.nombre)]
    form.origen_id.choices = form.destino_id.choices = [(0, '— Selecciona —')] + lista


def _datos(form) -> dict:
    datos = {c: getattr(form, c).data for c in CAMPOS}
    datos['fragilidad_id'] = form.fragilidad_id.id_o_none
    datos['precio_acordado'] = datos['precio_acordado'] or 0
    datos['descripcion_carga'] = datos['descripcion_carga'].strip()
    datos['observaciones'] = (datos['observaciones'] or '').strip() or None
    return datos


@bp.route('/')
@permiso_requerido('servicios.ver')
def listado():
    filtros = request.args.to_dict()
    for campo in ('cliente_id', 'vehiculo_id', 'conductor_id'):
        filtros[campo] = request.args.get(campo, type=int)
    desde, hasta = rango_fechas(_fecha_arg('desde'), _fecha_arg('hasta'))
    filtros['desde'], filtros['hasta'] = desde, hasta
    pag = paginar(svc.buscar(filtros))
    return render_template('servicios/listado.html', pag=pag, Servicio=Servicio,
                           clientes=Cliente.query.order_by(Cliente.nombre).all())


def _fecha_arg(nombre):
    from datetime import date
    valor = request.args.get(nombre)
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


@bp.route('/exportar.csv')
@permiso_requerido('servicios.ver', 'reportes.exportar')
def exportar():
    filtros = request.args.to_dict()
    for campo in ('cliente_id', 'vehiculo_id', 'conductor_id'):
        filtros[campo] = request.args.get(campo, type=int)
    filtros['desde'], filtros['hasta'] = rango_fechas(_fecha_arg('desde'), _fecha_arg('hasta'))
    salida = StringIO()
    salida.write('﻿')  # BOM para que Excel reconozca UTF-8
    w = csv.writer(salida, delimiter=';')
    w.writerow(['Código', 'Cliente', 'Tipo', 'Prioridad', 'Origen', 'Destino', 'Inicio programado', 'Fin programado',
                'Vehículo', 'Conductor', 'Peso kg', 'Precio', 'Estado', 'Estado de cobro'])
    for s in svc.buscar(filtros).limit(10000):
        w.writerow([s.codigo, s.cliente.nombre, s.tipo_servicio.nombre, Servicio.PRIORIDADES[s.prioridad],
                    s.origen.descripcion_corta, s.destino.descripcion_corta,
                    s.fecha_programada_inicio or '', s.fecha_programada_fin or '',
                    s.vehiculo.placa if s.vehiculo else '', s.conductor.nombre if s.conductor else '',
                    s.peso_kg or '', s.precio_acordado, Servicio.ESTADOS[s.estado],
                    svc_finanzas.ESTADOS_COBRO[svc_finanzas.estado_cobro(s)]])
    with unidad_de_trabajo():
        auditoria.registrar('exportar', 'servicio', None, 'Exportación CSV de servicios', detalle=request.args.to_dict())
    return Response(salida.getvalue(), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename=servicios_{ahora():%Y%m%d_%H%M}.csv'})


@bp.route('/nuevo', methods=['GET', 'POST'])
@permiso_requerido('servicios.editar')
def nuevo():
    form = ServicioForm()
    _opciones(form)
    if request.method == 'GET' and request.args.get('cliente_id', type=int):
        form.cliente_id.data = request.args.get('cliente_id', type=int)
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                servicio = svc.crear(_datos(form), current_user)
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash(f'Servicio {servicio.codigo} registrado.', 'success')
            return redirect(url_for(DETALLE, id=servicio.id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('servicios/form.html', form=form, servicio=None)


@bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('servicios.editar')
def editar(id):
    servicio = obtener_o_404(Servicio, id)
    if servicio.estado in Servicio.ESTADOS_FINALES:
        flash('Un servicio entregado o cancelado no puede editarse.', 'warning')
        return redirect(url_for(DETALLE, id=id))
    form = ServicioForm(obj=servicio)
    _opciones(form, servicio)
    if request.method == 'GET':
        form.fragilidad_id.data = servicio.fragilidad_id or 0
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                svc.actualizar(servicio, _datos(form), current_user, current_user.puede('servicios.asignar'))
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash('Servicio actualizado.', 'success')
            return redirect(url_for(DETALLE, id=id))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template('servicios/form.html', form=form, servicio=servicio)


def _form_asignacion(servicio):
    form = AsignacionForm(prefix='asg')
    form.vehiculo_id.choices = [(0, '— Selecciona —')] + [
        (v.id, f'{v.etiqueta} · {v.tipo.nombre} · {v.capacidad_kg:,.0f} kg')
        for v in Vehiculo.query.filter(Vehiculo.activo.is_(True),
                                       Vehiculo.estado.notin_(Vehiculo.ESTADOS_NO_ASIGNABLES)).order_by(Vehiculo.codigo_unidad)]
    form.conductor_id.choices = [(0, '— Selecciona —')] + [
        (c.id, f'{c.nombre} · {c.licencia_categoria}') for c in Conductor.query.filter_by(estado='activo').order_by(Conductor.nombre)]
    if request.method == 'GET':
        form.vehiculo_id.data = servicio.vehiculo_id or 0
        form.conductor_id.data = servicio.conductor_id or 0
    return form


def _form_estado(servicio):
    form = EstadoForm(prefix='est')
    form.nuevo.choices = [(e, Servicio.ESTADOS[e]) for e in svc.transiciones_disponibles(servicio)]
    return form


@bp.route('/<int:id>')
@permiso_requerido('servicios.ver')
def detalle(id):
    servicio = obtener_o_404(Servicio, id)
    eventos = servicio.eventos.order_by(ServicioEvento.fecha.desc(), ServicioEvento.id.desc()).all()
    return render_template(
        'servicios/detalle.html', s=servicio, eventos=eventos, Servicio=Servicio, ServicioEvento=ServicioEvento,
        form_asignacion=_form_asignacion(servicio), form_estado=_form_estado(servicio),
        form_seguimiento=SeguimientoForm(prefix='seg'), form_reabrir=ReabrirForm(prefix='rea'),
        cobrado=svc_finanzas.cobrado_servicio(servicio), saldo=svc_finanzas.saldo_servicio(servicio),
        estado_cobro=svc_finanzas.estado_cobro(servicio), ESTADOS_COBRO=svc_finanzas.ESTADOS_COBRO,
        incidencias=servicio.incidencias.order_by(Incidencia.id.desc()).all(), Incidencia=Incidencia,
        requieren_motivo=', '.join(sorted(Servicio.ESTADOS[e].lower() for e in svc.ESTADOS_REQUIEREN_MOTIVO)))


def _ejecutar(id, accion):
    """Ejecuta una acción de negocio sobre el servicio en una única transacción."""
    servicio = obtener_o_404(Servicio, id)
    try:
        with unidad_de_trabajo():
            mensaje = accion(servicio)
        flash(mensaje, 'success')
    except ReglaNegocioError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for(DETALLE, id=id))


@bp.route('/<int:id>/asignar', methods=['POST'])
@permiso_requerido('servicios.asignar')
def asignar(id):
    def accion(servicio):
        form = _form_asignacion(servicio)
        if not form.validate():
            raise ReglaNegocioError('Selecciona un vehículo y un conductor válidos.')
        svc.asignar(servicio, db.session.get(Vehiculo, form.vehiculo_id.data),
                    db.session.get(Conductor, form.conductor_id.data), current_user)
        return 'Recursos asignados.'
    return _ejecutar(id, accion)


@bp.route('/<int:id>/estado', methods=['POST'])
@permiso_requerido('servicios.estado')
def cambiar_estado(id):
    def accion(servicio):
        form = _form_estado(servicio)
        if not form.validate():
            raise ReglaNegocioError('Selecciona un estado válido.')
        svc.cambiar_estado(servicio, form.nuevo.data, current_user, form.motivo.data,
                           form.receptor_nombre.data, form.receptor_documento.data)
        return f'Estado actualizado a «{Servicio.ESTADOS[form.nuevo.data]}».'
    return _ejecutar(id, accion)


@bp.route('/<int:id>/seguimiento', methods=['POST'])
@permiso_requerido('servicios.estado')
def seguimiento(id):
    def accion(servicio):
        form = SeguimientoForm(prefix='seg')
        if not form.validate():
            raise ReglaNegocioError('Revisa los datos del evento de seguimiento.')
        if form.fecha.data and form.fecha.data > ahora():
            raise ReglaNegocioError('La fecha del evento no puede ser futura.')
        svc.registrar_seguimiento(servicio, form.tipo.data, (form.descripcion.data or '').strip(), current_user,
                                  form.fecha.data)
        return 'Evento registrado.'
    return _ejecutar(id, accion)


@bp.route('/<int:id>/reabrir', methods=['POST'])
@permiso_requerido('servicios.reabrir')
def reabrir(id):
    def accion(servicio):
        form = ReabrirForm(prefix='rea')
        svc.reabrir(servicio, form.motivo.data, current_user)
        return 'Servicio reabierto.'
    return _ejecutar(id, accion)
