"""Punto de venta: pantalla de venta rápida de la caja con turno abierto."""
from decimal import Decimal

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from app.extensions import db
from app.models import Cliente, VentaPago
from app.modulos.productos import presentacion_json
from app.nucleo.errores import OperacionDuplicada, ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import caja, existencias, precios, productos, ventas

bp = Blueprint('pos', __name__, url_prefix='/pos')


def _turno_o_redireccion():
    turno = caja.turno_abierto(current_user)
    if turno is None:
        flash('Abre tu turno de caja para empezar a vender.', 'warning')
    return turno


@bp.route('/')
@permiso_requerido('ventas.vender')
def inicio():
    turno = _turno_o_redireccion()
    if turno is None:
        return redirect(url_for('caja.inicio'))
    return render_template('pos/venta.html', turno=turno, FORMAS=VentaPago.FORMAS,
                           puede_descontar=current_user.puede('ventas.descontar'))


@bp.route('/buscar')
@permiso_requerido('ventas.vender')
def buscar():
    """Presentaciones que coinciden con ``q`` y su existencia vendible en la bodega de la caja."""
    turno = caja.turno_abierto(current_user)
    resultados = productos.buscar(request.args.get('q', ''), limite=15)
    vendible = existencias.vendibles({p.producto_id for p in resultados}, turno.punto_venta.bodega) if turno else {}
    datos = []
    for p in resultados:
        fila = presentacion_json(p)
        fila.pop('costo_presentacion')              # el cajero no necesita ver el costo
        base = vendible.get(p.producto_id)
        fila['existencia'] = str((base / p.factor).quantize(Decimal('0.001'))) if base is not None else '0'
        datos.append(fila)
    return jsonify(datos)


def cliente_json(c: Cliente) -> dict:
    return {'id': c.id, 'nombre': c.nombre, 'documento': c.documento, 'mayorista': c.mayorista,
            'descuento': str(c.descuento.normalize()) if c.descuento else '0'}


@bp.route('/clientes')
@permiso_requerido('ventas.vender')
def clientes():
    """Clientes activos por nombre, documento o teléfono, con sus condiciones comerciales."""
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])
    patron = f'%{q}%'
    encontrados = (Cliente.query.filter(Cliente.activo.is_(True),
                                        or_(Cliente.nombre.ilike(patron), Cliente.documento.ilike(patron),
                                            Cliente.telefono.ilike(patron)))
                   .order_by(Cliente.nombre).limit(10).all())
    return jsonify([cliente_json(c) for c in encontrados])


@bp.route('/cotizar', methods=['POST'])
@permiso_requerido('ventas.vender')
def cotizar():
    """Precio de cada línea del carrito para el cliente elegido (solo consulta: no guarda nada)."""
    datos = request.get_json(silent=True) or {}
    cliente = db.session.get(Cliente, int(datos['cliente_id'])) if datos.get('cliente_id') else None
    filas = precios.cotizar(datos.get('lineas') or [], cliente)
    return jsonify({'lineas': [None if f is None else {
        'precio': str(f['precio']), 'tarifa': f['tarifa'], 'bruto': str(f['bruto']),
        'descuento_cliente': str(f['descuento_cliente'])} for f in filas]})


def _respuesta(venta, repetida=False):
    return jsonify({'ok': True, 'id': venta.id, 'codigo': venta.codigo, 'total': str(venta.total),
                    'cambio': str(venta.cambio), 'repetida': repetida,
                    'ticket': url_for('ventas.ticket', id=venta.id, imprimir=1),
                    'carta': url_for('ventas.comprobante', id=venta.id, imprimir=1),
                    'entrega': url_for('ventas.entrega', id=venta.id)
                    if current_user.puede('entregas.programar') else None})


@bp.route('/venta', methods=['POST'])
@permiso_requerido('ventas.vender')
def vender():
    """Registra la venta enviada por la pantalla (JSON). La clave evita duplicados por doble clic o reintento."""
    datos = request.get_json(silent=True) or {}
    clave = datos.get('clave')
    if clave:
        previa = ventas.por_clave(clave)
        if previa is not None:
            return _respuesta(previa, repetida=True)
    try:
        with unidad_de_trabajo():
            venta = ventas.registrar(caja.turno_abierto(current_user), datos.get('cliente') or {},
                                     datos.get('lineas') or [], datos.get('pagos') or [], current_user, clave)
    except OperacionDuplicada:
        previa = ventas.por_clave(clave)
        if previa is not None:
            return _respuesta(previa, repetida=True)
        raise
    except (ReglaNegocioError, ValueError, TypeError) as exc:
        mensaje = str(exc) if isinstance(exc, ReglaNegocioError) else 'Datos de la venta no válidos.'
        return jsonify({'ok': False, 'error': mensaje}), 422
    return _respuesta(venta)
