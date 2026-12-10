"""Precio de venta de una línea según el cliente y la cantidad.

Orden de decisión (precios con IVA incluido):
1. **Precio especial** pactado con el cliente para esa presentación: se usa tal cual, sin más descuentos.
2. **Precio mayorista** de la presentación, si es menor que el normal y el cliente es mayorista o la
   cantidad llega al mínimo de mayoreo (``mayoreo_desde``).
3. **Precio normal** de la presentación.

Sobre 2 y 3 se aplica el **descuento general del cliente** (porcentaje), redondeado al centavo por línea.
El punto de venta muestra la misma cotización antes de cobrar (``cotizar``) y ``ventas.registrar`` la
recalcula en el servidor: lo que se cobra nunca depende del navegador.
"""
from decimal import ROUND_HALF_UP, Decimal

from app.extensions import db
from app.models import Cliente, PrecioEspecial, Presentacion
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria
from app.utils.tipos import a_decimal

CERO = Decimal('0.00')
CENTAVO = Decimal('0.01')


def precio_unitario(presentacion: Presentacion, cantidad: Decimal, cliente: Cliente | None) -> tuple[Decimal, str]:
    """(precio por presentación, tarifa) aplicable antes del descuento del cliente."""
    if cliente is not None:
        especial = PrecioEspecial.query.filter_by(cliente_id=cliente.id, presentacion_id=presentacion.id).first()
        if especial is not None:
            return especial.precio, 'especial'
    mayoreo = presentacion.precio_mayoreo
    if mayoreo is not None and mayoreo < presentacion.precio:
        por_cliente = cliente is not None and cliente.mayorista
        por_cantidad = presentacion.mayoreo_desde is not None and cantidad >= presentacion.mayoreo_desde
        if por_cliente or por_cantidad:
            return mayoreo, 'mayoreo'
    return presentacion.precio, 'normal'


def linea(presentacion: Presentacion, cantidad: Decimal, cliente: Cliente | None) -> dict:
    """Importes de una línea: precio, tarifa, bruto y descuento del cliente (sin descuentos manuales)."""
    precio, tarifa = precio_unitario(presentacion, cantidad, cliente)
    bruto = (cantidad * precio).quantize(CENTAVO, ROUND_HALF_UP)
    porcentaje = cliente.descuento if cliente is not None and tarifa != 'especial' else Decimal('0')
    descuento = (bruto * porcentaje / 100).quantize(CENTAVO, ROUND_HALF_UP) if porcentaje else CERO
    return {'precio': precio, 'tarifa': tarifa, 'bruto': bruto, 'descuento_cliente': descuento,
            'porcentaje': porcentaje}


def cotizar(lineas: list[dict], cliente: Cliente | None) -> list[dict]:
    """Cotización del punto de venta. ``lineas``: presentacion_id, cantidad (las inválidas se cotizan en 0)."""
    resultado = []
    for dato in lineas:
        presentacion = db.session.get(Presentacion, int(dato.get('presentacion_id') or 0))
        if presentacion is None:
            resultado.append(None)
            continue
        try:
            cantidad = a_decimal(dato.get('cantidad'), 3) or Decimal('0')
        except ValueError:
            cantidad = Decimal('0')
        resultado.append(linea(presentacion, max(cantidad, Decimal('0')), cliente))
    return resultado


# ------------------------------------------------------------------ condiciones del cliente

def condiciones(cliente: Cliente, mayorista: bool, descuento) -> dict:
    try:
        porcentaje = a_decimal(descuento or 0, 2)
    except ValueError as exc:
        raise ReglaNegocioError('El descuento debe ser un número.') from exc
    if porcentaje < 0 or porcentaje >= 100:
        raise ReglaNegocioError('El descuento del cliente debe estar entre 0 y 99.99 %.')
    return auditoria.registrar_cambios(cliente, {'mayorista': bool(mayorista), 'descuento': porcentaje}, 'cliente',
                                       f'Condiciones comerciales de {cliente.nombre}')


def guardar_especial(cliente: Cliente, presentacion: Presentacion | None, precio) -> PrecioEspecial:
    if presentacion is None:
        raise ReglaNegocioError('Elige el producto y su presentación.')
    try:
        valor = a_decimal(precio, 2)
    except ValueError as exc:
        raise ReglaNegocioError('El precio especial debe ser un número.') from exc
    if valor is None or valor < 0:
        raise ReglaNegocioError('Indica el precio especial (IVA incluido).')
    especial = PrecioEspecial.query.filter_by(cliente_id=cliente.id, presentacion_id=presentacion.id).first()
    if especial is None:
        especial = PrecioEspecial(cliente=cliente, presentacion=presentacion, precio=valor)
        db.session.add(especial)
        db.session.flush()
        auditoria.registrar('crear', 'precio_especial', especial.id,
                            f'Precio especial de {presentacion.descripcion} para {cliente.nombre}: {valor} '
                            f'(normal {presentacion.precio})')
    else:
        auditoria.registrar_cambios(especial, {'precio': valor}, 'precio_especial',
                                    f'Precio especial de {presentacion.descripcion} para {cliente.nombre}')
    return especial


def quitar_especial(especial: PrecioEspecial):
    auditoria.registrar('eliminar', 'precio_especial', especial.id,
                        f'Precio especial de {especial.presentacion.descripcion} para {especial.cliente.nombre} '
                        f'eliminado ({especial.precio})')
    db.session.delete(especial)
    db.session.flush()
