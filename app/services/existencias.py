"""Inventario comercial: existencias por bodega y lote, kardex y costo promedio.

Todas las cantidades están en la **unidad base** del producto. Ninguna función
confirma la transacción: la operación completa (compra, venta, ajuste) es todo o nada.

- Saldo: ``UPDATE existencias SET cantidad = cantidad + Δ WHERE … AND cantidad + Δ >= 0``.
  Si no afecta una fila, no hay existencia suficiente; dos ventas simultáneas no
  pueden dejar el saldo negativo.
- Salidas de productos con lote: primero vence, primero sale (FEFO); los lotes
  vencidos no se venden.
- Costeo: promedio ponderado por producto, recalculado en cada entrada.
"""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import BigInteger, func, literal, update

from app.extensions import db
from app.models import Bodega, Existencia, Lote, MovimientoInventario, Producto
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria
from app.utils.tipos import a_decimal

CERO = Decimal('0')
_ESCALA = Decimal(1000)            # Cantidad() guarda milésimas


# ------------------------------------------------------------------ consultas

def _suma(total) -> Decimal:
    """SUM sobre Cantidad: el tipo ya desescala; un 0 literal de COALESCE llega como entero."""
    return a_decimal(total or 0, 3)


def disponible(producto: Producto, bodega: Bodega | None = None, incluir_vencidos: bool = True) -> Decimal:
    consulta = db.session.query(func.coalesce(func.sum(Existencia.cantidad), 0)).filter(
        Existencia.producto_id == producto.id)
    if bodega is not None:
        consulta = consulta.filter(Existencia.bodega_id == bodega.id)
    if not incluir_vencidos:
        consulta = consulta.outerjoin(Lote, Existencia.lote_id == Lote.id).filter(
            (Lote.vencimiento.is_(None)) | (Lote.vencimiento >= date.today()))
    return _suma(consulta.scalar())


def por_producto(producto_ids=None) -> dict[int, Decimal]:
    """{producto_id: existencia total} (todas las bodegas)."""
    consulta = db.session.query(Existencia.producto_id, func.sum(Existencia.cantidad)).group_by(Existencia.producto_id)
    if producto_ids is not None:
        consulta = consulta.filter(Existencia.producto_id.in_(list(producto_ids)))
    return {pid: _suma(total) for pid, total in consulta}


def vendibles(producto_ids, bodega: Bodega) -> dict[int, Decimal]:
    """{producto_id: existencia vendible} en una bodega: excluye lotes vencidos."""
    ids = list(producto_ids)
    if not ids:
        return {}
    consulta = (db.session.query(Existencia.producto_id, func.sum(Existencia.cantidad))
                .outerjoin(Lote, Existencia.lote_id == Lote.id)
                .filter(Existencia.producto_id.in_(ids), Existencia.bodega_id == bodega.id,
                        (Lote.vencimiento.is_(None)) | (Lote.vencimiento >= date.today()))
                .group_by(Existencia.producto_id))
    return {pid: _suma(total) for pid, total in consulta}


def detalle(producto: Producto) -> list[Existencia]:
    return (Existencia.query.filter(Existencia.producto_id == producto.id, Existencia.cantidad > 0)
            .outerjoin(Lote, Existencia.lote_id == Lote.id)
            .order_by(Existencia.bodega_id, Lote.vencimiento.is_(None), Lote.vencimiento, Existencia.id).all())


def kardex(producto: Producto, limite: int = 200) -> list[MovimientoInventario]:
    return (MovimientoInventario.query.filter_by(producto_id=producto.id)
            .order_by(MovimientoInventario.id.desc()).limit(limite).all())


def tiene_movimientos(producto: Producto) -> bool:
    return db.session.query(MovimientoInventario.query.filter_by(producto_id=producto.id).exists()).scalar()


def bajo_minimo() -> list[tuple[Producto, Decimal]]:
    totales = por_producto()
    return [(p, totales.get(p.id, CERO)) for p in
            Producto.query.filter(Producto.activo.is_(True), Producto.existencia_minima > 0).order_by(Producto.nombre)
            if totales.get(p.id, CERO) <= p.existencia_minima]


def por_vencer(dias: int = 30) -> list[Existencia]:
    limite = date.today() + timedelta(days=dias)
    return (Existencia.query.join(Lote, Existencia.lote_id == Lote.id)
            .filter(Existencia.cantidad > 0, Lote.vencimiento.isnot(None), Lote.vencimiento <= limite)
            .order_by(Lote.vencimiento).all())


def valor_inventario() -> Decimal:
    totales = por_producto()
    productos = Producto.query.filter(Producto.id.in_(list(totales))).all() if totales else []
    return sum((totales[p.id] * p.costo_promedio for p in productos), start=CERO).quantize(Decimal('0.01'),
                                                                                         ROUND_HALF_UP)


# ------------------------------------------------------------------ lotes

def obtener_lote(producto: Producto, numero: str | None, vencimiento: date | None) -> Lote | None:
    """Lote existente o nuevo. Productos sin control de lote no usan lotes."""
    if not producto.controla_lote:
        return None
    numero = (numero or '').strip().upper()
    if not numero:
        raise ReglaNegocioError(f'{producto.nombre}: indica el número de lote.')
    if producto.controla_vencimiento and vencimiento is None:
        raise ReglaNegocioError(f'{producto.nombre}: indica la fecha de vencimiento del lote {numero}.')
    lote = Lote.query.filter_by(producto_id=producto.id, numero=numero).first()
    if lote is None:
        lote = Lote(producto_id=producto.id, numero=numero, vencimiento=vencimiento)
        db.session.add(lote)
        db.session.flush()
    elif vencimiento is not None and lote.vencimiento != vencimiento:
        raise ReglaNegocioError(f'El lote {numero} de {producto.nombre} ya existe con vencimiento '
                                f'{lote.vencimiento:%d/%m/%Y}.' if lote.vencimiento else
                                f'El lote {numero} de {producto.nombre} ya existe sin vencimiento.')
    return lote


# ------------------------------------------------------------------ núcleo del kardex

def _fila(producto_id: int, bodega_id: int, lote_id: int | None) -> Existencia:
    fila = Existencia.query.filter_by(producto_id=producto_id, bodega_id=bodega_id, lote_id=lote_id).first()
    if fila is None:
        fila = Existencia(producto_id=producto_id, bodega_id=bodega_id, lote_id=lote_id, cantidad=CERO)
        db.session.add(fila)
        db.session.flush()
    return fila


def _aplicar(producto: Producto, bodega: Bodega, lote: Lote | None, delta: Decimal, tipo: str, costo: Decimal,
             motivo: str, usuario, documento: tuple[str, int] | None) -> MovimientoInventario:
    if tipo not in MovimientoInventario.TIPOS:
        raise ReglaNegocioError('Tipo de movimiento no válido.')
    fila = _fila(producto.id, bodega.id, lote.id if lote else None)
    tabla = Existencia.__table__
    db.session.flush()
    resultado = db.session.execute(
        update(tabla).where(tabla.c.id == fila.id,
                            tabla.c.cantidad + literal(int(delta * _ESCALA), BigInteger) >= literal(0, BigInteger))
        .values(cantidad=tabla.c.cantidad + literal(int(delta * _ESCALA), BigInteger)))
    db.session.refresh(fila)
    if resultado.rowcount != 1:
        lote_texto = f' (lote {lote.numero})' if lote else ''
        raise ReglaNegocioError(f'Existencia insuficiente de {producto.nombre}{lote_texto} en {bodega.nombre}: '
                                f'hay {fila.cantidad:f} {producto.unidad_base.codigo}, se necesitan '
                                f'{abs(delta):f}.')
    movimiento = MovimientoInventario(
        tipo=tipo, producto_id=producto.id, bodega_id=bodega.id, lote_id=lote.id if lote else None,
        cantidad=delta, existencia_resultante=fila.cantidad, costo_unitario=a_decimal(costo, 4),
        documento_tipo=documento[0] if documento else None, documento_id=documento[1] if documento else None,
        motivo=(motivo or '').strip()[:255] or MovimientoInventario.TIPOS[tipo], usuario_id=getattr(usuario, 'id', None))
    db.session.add(movimiento)
    db.session.flush()
    return movimiento


def _cantidad(valor, nombre: str) -> Decimal:
    cantidad = a_decimal(valor, 3)
    if cantidad is None or cantidad <= 0:
        raise ReglaNegocioError(f'{nombre}: la cantidad debe ser mayor que cero.')
    return cantidad


# ------------------------------------------------------------------ entradas

def entrada(producto: Producto, bodega: Bodega, cantidad, costo_unitario, tipo: str, usuario, motivo: str,
            lote: Lote | None = None, documento: tuple[str, int] | None = None) -> MovimientoInventario:
    """Entrada en unidad base con costo por unidad base (sin IVA); recalcula el costo promedio."""
    if tipo not in MovimientoInventario.ENTRADAS:
        raise ReglaNegocioError('Tipo de entrada no válido.')
    if producto.controla_lote and lote is None:
        raise ReglaNegocioError(f'{producto.nombre} controla lotes: indica el lote.')
    cantidad = _cantidad(cantidad, producto.nombre)
    costo = a_decimal(costo_unitario if costo_unitario is not None else producto.costo_promedio, 4)
    if costo < 0:
        raise ReglaNegocioError('El costo no puede ser negativo.')
    existente = disponible(producto)
    if existente > 0:
        producto.costo_promedio = ((existente * producto.costo_promedio + cantidad * costo) /
                                   (existente + cantidad)).quantize(Decimal('0.0001'), ROUND_HALF_UP)
    else:
        producto.costo_promedio = costo
    return _aplicar(producto, bodega, lote, cantidad, tipo, costo, motivo, usuario, documento)


# ------------------------------------------------------------------ salidas

def salida(producto: Producto, bodega: Bodega, cantidad, tipo: str, usuario, motivo: str,
           lote: Lote | None = None, documento: tuple[str, int] | None = None) -> list[MovimientoInventario]:
    """Salida en unidad base al costo promedio vigente. Con lote: el indicado o FEFO entre los no vencidos."""
    if tipo not in MovimientoInventario.SALIDAS:
        raise ReglaNegocioError('Tipo de salida no válido.')
    cantidad = _cantidad(cantidad, producto.nombre)
    costo = producto.costo_promedio
    if not producto.controla_lote or lote is not None:
        if lote is not None and lote.vencido and tipo == 'venta':
            raise ReglaNegocioError(f'El lote {lote.numero} de {producto.nombre} está vencido: no se puede vender.')
        return [_aplicar(producto, bodega, lote, -cantidad, tipo, costo, motivo, usuario, documento)]

    filas = (Existencia.query.join(Lote, Existencia.lote_id == Lote.id)
             .filter(Existencia.producto_id == producto.id, Existencia.bodega_id == bodega.id, Existencia.cantidad > 0)
             .order_by(Lote.vencimiento.is_(None), Lote.vencimiento, Lote.id).all())
    vigentes = [f for f in filas if not (f.lote.vencido and tipo == 'venta')]
    if sum((f.cantidad for f in vigentes), start=CERO) < cantidad:
        vencido = sum((f.cantidad for f in filas if f not in vigentes), start=CERO)
        extra = f' ({vencido:f} {producto.unidad_base.codigo} están en lotes vencidos)' if vencido else ''
        raise ReglaNegocioError(f'Existencia insuficiente de {producto.nombre} en {bodega.nombre}: hay '
                                f'{sum((f.cantidad for f in vigentes), start=CERO):f} '
                                f'{producto.unidad_base.codigo} disponibles{extra}, se necesitan {cantidad:f}.')
    movimientos, pendiente = [], cantidad
    for fila in vigentes:
        tomar = min(fila.cantidad, pendiente)
        movimientos.append(_aplicar(producto, bodega, fila.lote, -tomar, tipo, costo, motivo, usuario, documento))
        pendiente -= tomar
        if pendiente == 0:
            break
    return movimientos


def revertir_entrada(movimiento: MovimientoInventario, tipo: str, usuario, motivo: str,
                     documento: tuple[str, int] | None = None) -> MovimientoInventario:
    """Salida que anula una entrada concreta (mismo lote y costo) y corrige el costo promedio."""
    producto = movimiento.producto
    cantidad = movimiento.cantidad
    existente = disponible(producto)
    resultado = _aplicar(producto, movimiento.bodega, movimiento.lote, -cantidad, tipo, movimiento.costo_unitario,
                         motivo, usuario, documento)
    restante = existente - cantidad
    if restante > 0:
        valor = existente * producto.costo_promedio - cantidad * movimiento.costo_unitario
        producto.costo_promedio = max(valor / restante, CERO).quantize(Decimal('0.0001'), ROUND_HALF_UP)
    return resultado


# ------------------------------------------------------------------ ajustes

def ajustar(producto: Producto, bodega: Bodega, cantidad_contada, motivo: str, usuario,
            lote: Lote | None = None, costo_unitario=None,
            documento: tuple[str, int | None] = ('ajuste', None)) -> MovimientoInventario | None:
    """Lleva la existencia de (producto, bodega, lote) a la cantidad contada físicamente."""
    if not (motivo or '').strip():
        raise ReglaNegocioError('Indica el motivo del ajuste.')
    contada = a_decimal(cantidad_contada, 3)
    if contada is None or contada < 0:
        raise ReglaNegocioError('La cantidad contada no puede ser negativa.')
    if producto.controla_lote and lote is None:
        raise ReglaNegocioError(f'{producto.nombre} controla lotes: indica el lote que contaste.')
    fila = Existencia.query.filter_by(producto_id=producto.id, bodega_id=bodega.id,
                                      lote_id=lote.id if lote else None).first()
    actual = fila.cantidad if fila else CERO
    diferencia = contada - actual
    if diferencia == 0:
        return None
    movimiento = ajustar_diferencia(producto, bodega, diferencia, motivo, usuario, lote, costo_unitario, documento)
    auditoria.registrar('ajustar', 'producto', producto.id,
                        f'Ajuste de {producto.nombre} en {bodega.nombre}: {actual:f} → {contada:f} '
                        f'{producto.unidad_base.codigo}. {motivo}')
    return movimiento


def ajustar_diferencia(producto: Producto, bodega: Bodega, diferencia: Decimal, motivo: str, usuario,
                       lote: Lote | None = None, costo_unitario=None,
                       documento: tuple[str, int | None] = ('ajuste', None)) -> MovimientoInventario:
    """Suma (o resta) ``diferencia`` a la existencia: entrada al costo indicado o salida al costo promedio."""
    if diferencia > 0:
        return entrada(producto, bodega, diferencia, costo_unitario, 'ajuste_entrada', usuario, motivo, lote, documento)
    return _aplicar(producto, bodega, lote, diferencia, 'ajuste_salida', producto.costo_promedio, motivo, usuario,
                    documento)


def inventario_inicial(producto: Producto, bodega: Bodega, cantidad, costo_unitario, usuario,
                       lote: Lote | None = None) -> MovimientoInventario:
    """Carga de la existencia con la que se empieza a usar el sistema (sin documento de compra)."""
    movimiento = entrada(producto, bodega, cantidad, costo_unitario, 'inventario_inicial', usuario,
                         'Inventario inicial', lote, ('inicial', None))
    auditoria.registrar('inventario_inicial', 'producto', producto.id,
                        f'Inventario inicial de {producto.nombre}: {movimiento.cantidad:f} '
                        f'{producto.unidad_base.codigo} a {movimiento.costo_unitario:f}')
    return movimiento
