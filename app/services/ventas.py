"""Ventas de contado en el punto de venta.

Registrar una venta, en una sola transacción:
1. reserva el correlativo de la caja;
2. fija el precio de cada línea según el cliente y la cantidad (``precios``: especial, mayorista o
   normal, con el descuento del cliente) y copia impuesto y costo promedio;
3. descuenta existencias de la bodega de la caja (FEFO, sin lotes vencidos, sin negativos);
4. registra los pagos: la suma cubre el total (no hay ventas al crédito) y el efectivo
   excedente se devuelve como cambio.

Una venta no se edita: se anula con motivo mientras su turno siga abierto, lo que
devuelve la mercadería al mismo lote y con el mismo costo con que salió.
"""
from decimal import ROUND_HALF_UP, Decimal

from app.extensions import db
from app.models import Cliente, MovimientoInventario, Presentacion, TurnoCaja, Venta, VentaLinea, VentaPago
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria, caja, empresa, entregas, existencias, precios, sincronizacion
from app.utils.fechas import ahora
from app.utils.tipos import a_decimal

IVA = Decimal('0.13')
CERO = Decimal('0.00')
CONSUMIDOR_FINAL = 'Consumidor final'


def desglose(gravado: Decimal) -> Decimal:
    """IVA contenido en un importe gravado con IVA incluido (redondeo único por documento)."""
    return gravado - (gravado / (1 + IVA)).quantize(Decimal('0.01'), ROUND_HALF_UP)


def _cantidad(valor, descripcion: str) -> Decimal:
    try:
        cantidad = a_decimal(valor, 3)
    except ValueError as exc:
        raise ReglaNegocioError(f'{descripcion}: cantidad no válida.') from exc
    if cantidad is None or cantidad <= 0:
        raise ReglaNegocioError(f'{descripcion}: la cantidad debe ser mayor que cero.')
    return cantidad


def registrar(turno: TurnoCaja, datos: dict, lineas: list[dict], pagos: list[dict], usuario,
              clave: str | None = None) -> Venta:
    """``lineas``: presentacion_id, cantidad, descuento (monto). ``pagos``: forma, monto, referencia.

    En el pago en efectivo, ``monto`` es lo que entrega el cliente; se aplica solo lo que falta
    para cubrir el total y el resto es cambio.
    """
    if turno is None or not turno.abierto:
        raise ReglaNegocioError('Abre un turno de caja antes de vender.')
    if turno.usuario_id != usuario.id:
        raise ReglaNegocioError('Solo el cajero que abrió el turno puede vender en él.')
    lineas = [l for l in lineas if l.get('presentacion_id')]
    if not lineas:
        raise ReglaNegocioError('Agrega al menos un producto.')
    punto = turno.punto_venta
    bodega = punto.bodega

    venta = Venta(punto_venta=punto, turno=turno, bodega=bodega, usuario_id=usuario.id, numero=0, codigo='',
                  fecha=ahora())
    _cliente(venta, datos)
    gravado = exento = descuento_total = costo_total = CERO
    detalle = []
    for i, datos_linea in enumerate(lineas, start=1):
        presentacion = db.session.get(Presentacion, int(datos_linea['presentacion_id']))
        if presentacion is None or not presentacion.activo or not presentacion.producto.activo:
            raise ReglaNegocioError(f'Línea {i}: el producto no existe o está inactivo.')
        producto = presentacion.producto
        nombre = presentacion.descripcion
        cantidad = _cantidad(datos_linea.get('cantidad'), nombre)
        cotizacion = precios.linea(presentacion, cantidad, venta.cliente)
        if cotizacion['precio'] <= 0 and cotizacion['tarifa'] != 'especial':
            raise ReglaNegocioError(f'{nombre} no tiene precio de venta.')
        bruto = cotizacion['bruto']
        manual = caja.monto(datos_linea.get('descuento'), f'Descuento de {nombre}')
        if manual > 0 and not usuario.puede('ventas.descontar'):
            raise ReglaNegocioError('No tienes permiso para aplicar descuentos.')
        descuento = cotizacion['descuento_cliente'] + manual
        if descuento > bruto:
            raise ReglaNegocioError(f'El descuento de {nombre} supera el importe de la línea.')
        total = bruto - descuento
        if producto.impuesto == 'gravado':
            gravado += total
        else:
            exento += total
        descuento_total += descuento
        detalle.append((presentacion, cantidad, descuento, total, cotizacion))

    venta.gravado, venta.exento, venta.descuento = gravado, exento, descuento_total
    venta.total = gravado + exento
    venta.iva = desglose(gravado)
    _pagos(venta, pagos)

    venta.numero = empresa.siguiente_numero(punto)
    venta.codigo = f'{punto.prefijo}-{venta.numero:06d}'
    db.session.add(venta)
    db.session.flush()
    if clave:
        sincronizacion.registrar_operacion('venta', clave, venta, usuario)

    for presentacion, cantidad, descuento, total, cotizacion in detalle:
        producto = presentacion.producto
        linea = VentaLinea(venta=venta, producto=producto, presentacion=presentacion,
                           descripcion=presentacion.descripcion[:220], cantidad=cantidad, factor=presentacion.factor,
                           precio_unitario=cotizacion['precio'], tarifa=cotizacion['tarifa'], descuento=descuento,
                           total=total,
                           impuesto=producto.impuesto, costo_unitario=producto.costo_promedio)
        db.session.add(linea)
        existencias.salida(producto, bodega, a_decimal(cantidad * presentacion.factor, 3), 'venta', usuario,
                           f'Venta {venta.codigo}', documento=('venta', venta.id))
        costo_total += (linea.cantidad_base * producto.costo_promedio)
    venta.costo_total = costo_total.quantize(Decimal('0.01'), ROUND_HALF_UP)
    db.session.flush()
    return venta


def _cliente(venta: Venta, datos: dict):
    cliente = db.session.get(Cliente, int(datos['cliente_id'])) if datos.get('cliente_id') else None
    if cliente is not None:
        venta.cliente = cliente
        venta.cliente_nombre = cliente.nombre[:150]
        venta.cliente_documento = cliente.documento
    else:
        venta.cliente_nombre = (datos.get('cliente_nombre') or '').strip()[:150] or CONSUMIDOR_FINAL
        venta.cliente_documento = (datos.get('cliente_documento') or '').strip()[:30] or None


def _pagos(venta: Venta, pagos: list[dict]):
    efectivo = CERO
    otros = []
    for pago in pagos:
        forma = pago.get('forma')
        if forma not in VentaPago.FORMAS:
            raise ReglaNegocioError('Forma de pago no válida. Solo se acepta efectivo, tarjeta o transferencia.')
        importe = caja.monto(pago.get('monto'), VentaPago.FORMAS[forma])
        if importe == 0:
            continue
        if forma == 'efectivo':
            efectivo += importe
        else:
            otros.append(VentaPago(forma=forma, monto=importe,
                                   referencia=(pago.get('referencia') or '').strip()[:60] or None))
    no_efectivo = sum((p.monto for p in otros), start=CERO)
    if no_efectivo > venta.total:
        raise ReglaNegocioError('Los pagos con tarjeta o transferencia superan el total de la venta.')
    pendiente = venta.total - no_efectivo
    if efectivo < pendiente:
        raise ReglaNegocioError(f'Faltan {pendiente - efectivo:.2f} para cubrir el total: no se vende al crédito.')
    venta.recibido = efectivo
    venta.cambio = efectivo - pendiente
    venta.pagos = otros + ([VentaPago(forma='efectivo', monto=pendiente)] if pendiente > 0 else [])


def por_clave(clave: str) -> Venta | None:
    registro = sincronizacion.operacion_registrada('venta', clave)
    return Venta.query.filter_by(uuid=registro.entidad_uuid).first() if registro else None


def anular(venta: Venta, motivo: str, usuario) -> Venta:
    if venta.estado != 'completada':
        raise ReglaNegocioError('La venta ya está anulada.')
    if not venta.turno.abierto:
        raise ReglaNegocioError('El turno de esta venta ya se cerró: la mercadería se recibe como devolución.')
    if venta.devoluciones:
        raise ReglaNegocioError('La venta tiene devoluciones: ya no se puede anular. Registra otra devolución.')
    motivo = (motivo or '').strip()
    if not motivo:
        raise ReglaNegocioError('Indica el motivo de la anulación.')
    entregas.al_anular_venta(venta, motivo, usuario)
    movimientos = MovimientoInventario.query.filter_by(documento_tipo='venta', documento_id=venta.id,
                                                      tipo='venta').all()
    for mov in movimientos:
        existencias.entrada(mov.producto, mov.bodega, -mov.cantidad, mov.costo_unitario, 'anulacion_venta', usuario,
                            f'Anulación de venta {venta.codigo}: {motivo}', mov.lote, ('venta', venta.id))
    venta.estado = 'anulada'
    venta.anulada_en = ahora()
    venta.anulada_por_id = usuario.id
    venta.motivo_anulacion = motivo[:255]
    db.session.flush()
    auditoria.registrar('anular', 'venta', venta.id, f'Venta {venta.codigo} por {venta.total} anulada: {motivo}')
    return venta
