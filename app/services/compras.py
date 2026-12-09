"""Compras: recepción de mercadería con su documento del proveedor.

Registrar una compra genera, en la misma transacción, una entrada de inventario
por línea (en unidad base, con lote y vencimiento si el producto los controla)
y recalcula el costo promedio. Una compra no se edita: se **anula** con motivo,
lo que retira del inventario lo que entró (si todavía existe).
"""
from decimal import ROUND_HALF_UP, Decimal

from app.extensions import db
from app.models import Bodega, Compra, CompraLinea, MovimientoInventario, Presentacion, Producto, Proveedor
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria, existencias
from app.utils.fechas import ahora, hoy
from app.utils.tipos import a_decimal

IVA = Decimal('0.13')
CENTAVO = Decimal('0.01')


def registrar(datos: dict, lineas: list[dict], usuario) -> Compra:
    """``lineas``: dicts con presentacion_id, cantidad, costo_unitario (sin IVA, por presentación), lote, vencimiento."""
    proveedor = db.session.get(Proveedor, datos.get('proveedor_id') or 0)
    if proveedor is None or not proveedor.activo:
        raise ReglaNegocioError('Elige un proveedor activo.')
    bodega = db.session.get(Bodega, datos.get('bodega_id') or 0)
    if bodega is None or not bodega.activo:
        raise ReglaNegocioError('Elige la bodega que recibe la mercadería.')
    tipo = datos.get('tipo_documento') or 'ccf'
    if tipo not in Compra.TIPOS_DOCUMENTO:
        raise ReglaNegocioError('Tipo de documento no válido.')
    numero = (datos.get('numero_documento') or '').strip() or None
    if tipo != 'sin_documento' and not numero:
        raise ReglaNegocioError('Indica el número del documento del proveedor.')
    if numero and Compra.query.filter_by(proveedor_id=proveedor.id, tipo_documento=tipo, numero_documento=numero,
                                         estado='registrada').count():
        raise ReglaNegocioError(f'Ya se registró el documento {numero} de {proveedor.nombre}.')
    fecha = datos.get('fecha') or hoy()
    if fecha > hoy():
        raise ReglaNegocioError('La fecha de la compra no puede ser futura.')
    lineas = [l for l in lineas if l.get('presentacion_id')]
    if not lineas:
        raise ReglaNegocioError('Agrega al menos un producto a la compra.')

    compra = Compra(proveedor=proveedor, bodega=bodega, tipo_documento=tipo, numero_documento=numero, fecha=fecha,
                    observaciones=(datos.get('observaciones') or '').strip() or None, usuario_id=usuario.id)
    db.session.add(compra)
    db.session.flush()
    subtotal = iva = Decimal('0')
    for i, datos_linea in enumerate(lineas, start=1):
        presentacion = db.session.get(Presentacion, datos_linea['presentacion_id'])
        if presentacion is None:
            raise ReglaNegocioError(f'Línea {i}: producto no encontrado.')
        producto: Producto = presentacion.producto
        cantidad = a_decimal(datos_linea.get('cantidad'), 3)
        costo = a_decimal(datos_linea.get('costo_unitario'), 4)
        if cantidad is None or cantidad <= 0:
            raise ReglaNegocioError(f'Línea {i} ({producto.nombre}): la cantidad debe ser mayor que cero.')
        if costo is None or costo < 0:
            raise ReglaNegocioError(f'Línea {i} ({producto.nombre}): indica el costo unitario.')
        lote = existencias.obtener_lote(producto, datos_linea.get('lote'), datos_linea.get('vencimiento'))
        total = (cantidad * costo).quantize(CENTAVO, ROUND_HALF_UP)
        linea = CompraLinea(compra=compra, producto=producto, presentacion=presentacion,
                            descripcion=presentacion.descripcion[:220], cantidad=cantidad, factor=presentacion.factor,
                            costo_unitario=costo, total=total, lote=lote)
        db.session.add(linea)
        cantidad_base = a_decimal(cantidad * presentacion.factor, 3)
        costo_base = (costo / presentacion.factor).quantize(Decimal('0.0001'), ROUND_HALF_UP)
        existencias.entrada(producto, bodega, cantidad_base, costo_base, 'compra', usuario,
                            f'Compra {compra.tipo_documento.upper()} {numero or compra.id} - {proveedor.nombre}',
                            lote, ('compra', compra.id))
        subtotal += total
        if producto.impuesto == 'gravado' and tipo == 'ccf':
            iva += (total * IVA).quantize(CENTAVO, ROUND_HALF_UP)
    compra.subtotal, compra.iva, compra.total = subtotal, iva, subtotal + iva
    db.session.flush()
    auditoria.registrar('crear', 'compra', compra.id,
                        f'Compra a {proveedor.nombre} {numero or ""} por {compra.total} registrada')
    return compra


def del_proveedor(proveedor: Proveedor, limite: int = 50) -> list[Compra]:
    return (Compra.query.filter_by(proveedor_id=proveedor.id).order_by(Compra.fecha.desc(), Compra.id.desc())
            .limit(limite).all())


def anular(compra: Compra, motivo: str, usuario):
    if compra.estado == 'anulada':
        raise ReglaNegocioError('La compra ya está anulada.')
    if not (motivo or '').strip():
        raise ReglaNegocioError('Indica el motivo de la anulación.')
    entradas = MovimientoInventario.query.filter_by(documento_tipo='compra', documento_id=compra.id,
                                                    tipo='compra').all()
    for movimiento in entradas:
        existencias.revertir_entrada(movimiento, 'anulacion_compra', usuario, f'Anulación de compra: {motivo}',
                                     ('compra', compra.id))
    compra.estado = 'anulada'
    compra.anulada_en = ahora()
    compra.anulada_por_id = usuario.id
    compra.motivo_anulacion = motivo.strip()[:255]
    auditoria.registrar('anular', 'compra', compra.id, f'Compra {compra.numero_documento or compra.id} anulada: '
                                                       f'{motivo}')
