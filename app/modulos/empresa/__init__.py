from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.models import Bodega, Municipio, PuntoVenta, Sucursal
from app.modulos.comun import errores_formulario, obtener_o_404
from app.modulos.empresa.forms import BodegaForm, EmpresaForm, PuntoVentaForm, SucursalForm
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import empresa as svc

bp = Blueprint('empresa', __name__, url_prefix='/empresa')


def _municipios(campo):
    campo.choices = [(0, '— Sin especificar —')] + [
        (m.id, m.nombre_completo) for m in Municipio.query.join(Municipio.departamento)
        .order_by(Municipio.departamento_id, Municipio.nombre)]


def _texto(valor):
    return (valor or '').strip() or None


def _guardar(form, plantilla, titulo, volver, accion, mensaje, **contexto):
    """Valida, ejecuta ``accion`` en una unidad de trabajo y redirige; si falla, vuelve a mostrar el formulario."""
    if form.validate_on_submit():
        try:
            with unidad_de_trabajo():
                accion()
        except ReglaNegocioError as exc:
            flash(str(exc), 'danger')
        else:
            flash(mensaje, 'success')
            return redirect(url_for('empresa.inicio'))
    elif request.method == 'POST':
        errores_formulario(form)
    return render_template(plantilla, form=form, titulo=titulo, volver=volver, **contexto)


@bp.route('/')
@permiso_requerido('empresa.admin')
def inicio():
    empresa = svc.empresa_actual()
    return render_template('empresa/inicio.html', empresa=empresa, Sucursal=Sucursal)


@bp.route('/editar', methods=['GET', 'POST'])
@permiso_requerido('empresa.admin')
def editar():
    empresa = svc.empresa_actual()
    form = EmpresaForm(obj=empresa)
    _municipios(form.municipio_id)
    if request.method == 'GET':
        form.municipio_id.data = empresa.municipio_id or 0

    def accion():
        datos = {c: _texto(getattr(form, c).data) for c in svc.CAMPOS_EMPRESA if c != 'municipio_id'}
        datos['municipio_id'] = form.municipio_id.id_o_none
        svc.actualizar_empresa(datos)
    return _guardar(form, 'empresa/form.html', 'Datos de la empresa', url_for('empresa.inicio'), accion,
                    'Datos de la empresa actualizados.')


def _datos_sucursal(form):
    return {'nombre': form.nombre.data, 'tipo': form.tipo.data,
            'codigo_establecimiento': _texto(form.codigo_establecimiento.data),
            'municipio_id': form.municipio_id.id_o_none, 'direccion': _texto(form.direccion.data),
            'telefono': _texto(form.telefono.data), 'activo': form.activo.data}


@bp.route('/sucursales/nueva', methods=['GET', 'POST'])
@permiso_requerido('empresa.admin')
def sucursal_nueva():
    form = SucursalForm()
    _municipios(form.municipio_id)
    return _guardar(form, 'empresa/form.html', 'Nueva sucursal', url_for('empresa.inicio'),
                    lambda: svc.guardar_sucursal(_datos_sucursal(form)), 'Sucursal creada con su bodega principal.')


@bp.route('/sucursales/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('empresa.admin')
def sucursal_editar(id):
    sucursal = obtener_o_404(Sucursal, id)
    form = SucursalForm(obj=sucursal)
    _municipios(form.municipio_id)
    if request.method == 'GET':
        form.municipio_id.data = sucursal.municipio_id or 0
    return _guardar(form, 'empresa/form.html', f'Sucursal {sucursal.nombre}', url_for('empresa.inicio'),
                    lambda: svc.guardar_sucursal(_datos_sucursal(form), sucursal), 'Sucursal actualizada.')


@bp.route('/sucursales/<int:id>/bodegas/nueva', methods=['GET', 'POST'])
@permiso_requerido('empresa.admin')
def bodega_nueva(id):
    sucursal = obtener_o_404(Sucursal, id)
    form = BodegaForm()
    return _guardar(form, 'empresa/form.html', f'Nueva bodega en {sucursal.nombre}', url_for('empresa.inicio'),
                    lambda: svc.guardar_bodega(sucursal, {'nombre': form.nombre.data, 'activo': form.activo.data}),
                    'Bodega creada.')


@bp.route('/bodegas/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('empresa.admin')
def bodega_editar(id):
    bodega = obtener_o_404(Bodega, id)
    form = BodegaForm(obj=bodega)
    return _guardar(form, 'empresa/form.html', f'Bodega {bodega.nombre}', url_for('empresa.inicio'),
                    lambda: svc.guardar_bodega(bodega.sucursal, {'nombre': form.nombre.data,
                                                                 'activo': form.activo.data}, bodega),
                    'Bodega actualizada.')


def _bodegas(form, sucursal):
    form.bodega_id.choices = [(b.id, b.nombre) for b in sucursal.bodegas if b.activo]


def _datos_caja(form):
    return {'nombre': form.nombre.data, 'prefijo': form.prefijo.data, 'bodega_id': form.bodega_id.data,
            'codigo_hacienda': form.codigo_hacienda.data, 'activo': form.activo.data}


@bp.route('/sucursales/<int:id>/cajas/nueva', methods=['GET', 'POST'])
@permiso_requerido('empresa.admin')
def caja_nueva(id):
    sucursal = obtener_o_404(Sucursal, id)
    form = PuntoVentaForm()
    _bodegas(form, sucursal)
    return _guardar(form, 'empresa/form.html', f'Nueva caja en {sucursal.nombre}', url_for('empresa.inicio'),
                    lambda: svc.guardar_punto_venta(sucursal, _datos_caja(form)), 'Caja creada.')


@bp.route('/cajas/<int:id>/editar', methods=['GET', 'POST'])
@permiso_requerido('empresa.admin')
def caja_editar(id):
    punto = obtener_o_404(PuntoVenta, id)
    form = PuntoVentaForm(obj=punto)
    _bodegas(form, punto.sucursal)
    return _guardar(form, 'empresa/form.html', f'Caja {punto.nombre}', url_for('empresa.inicio'),
                    lambda: svc.guardar_punto_venta(punto.sucursal, _datos_caja(form), punto), 'Caja actualizada.')
