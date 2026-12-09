# app/services/reportes.py
"""Indicadores del periodo calculados con datos reales."""
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func

from app.extensions import db
from app.models import Incidencia, Producto, Servicio, Venta, VentaLinea, VentaPago
from app.utils.tipos import a_decimal
from app.services import finanzas


def operativo(desde, hasta) -> dict:
    """``desde``/``hasta`` son datetimes; el rango es [desde, hasta)."""
    fecha_ref = func.coalesce(Servicio.fecha_programada_inicio, Servicio.creado_en)
    servicios = Servicio.query.filter(fecha_ref >= desde, fecha_ref < hasta).all()
    por_estado = Counter(s.estado for s in servicios)
    entregados = [s for s in servicios if s.estado == 'entregado']
    a_tiempo = [s for s in entregados if s.fecha_programada_fin is None or (s.fecha_fin and s.fecha_fin <= s.fecha_programada_fin)]

    def ranking(clave, etiqueta):
        datos = {}
        for s in servicios:
            obj = getattr(s, clave)
            if obj is None or s.estado == 'cancelado':
                continue
            fila = datos.setdefault(obj.id, {'nombre': getattr(obj, etiqueta), 'servicios': 0, 'entregados': 0,
                                             'importe': finanzas.CERO, 'peso': 0})
            fila['servicios'] += 1
            fila['entregados'] += s.estado == 'entregado'
            fila['importe'] += s.precio_acordado
            fila['peso'] += s.peso_kg or 0
        return sorted(datos.values(), key=lambda f: (-f['servicios'], f['nombre']))

    incidencias = Incidencia.query.filter(Incidencia.fecha_ocurrencia >= desde, Incidencia.fecha_ocurrencia < hasta).all()
    return {
        'total': len(servicios),
        'por_estado': {e: por_estado.get(e, 0) for e in Servicio.ESTADOS},
        'entregados': len(entregados),
        'a_tiempo': len(a_tiempo),
        'cumplimiento': round(100 * len(a_tiempo) / len(entregados), 1) if entregados else None,
        'por_cliente': ranking('cliente', 'nombre'),
        'por_vehiculo': ranking('vehiculo', 'etiqueta'),
        'por_conductor': ranking('conductor', 'nombre'),
        'incidencias_total': len(incidencias),
        'incidencias_por_tipo': {Incidencia.TIPOS[t]: n for t, n in Counter(i.tipo for i in incidencias).most_common()},
        'finanzas': finanzas.resumen(desde.date(), hasta.date()),
    }


# ------------------------------------------------------------------ comercial (H5)

def _rango_ventas(desde, hasta):
    """Filtro de ventas completadas en [desde, hasta) (datetimes)."""
    return [Venta.estado == 'completada', Venta.fecha >= desde, Venta.fecha < hasta]


def ventas_resumen(desde, hasta) -> dict:
    """Totales de ventas completadas del rango: cantidad, total, IVA, costo, ganancia y formas de pago."""
    filtro = _rango_ventas(desde, hasta)
    cantidad, total, iva, costo = db.session.query(
        func.count(Venta.id), func.coalesce(func.sum(Venta.total), 0), func.coalesce(func.sum(Venta.iva), 0),
        func.coalesce(func.sum(Venta.costo_total), 0)).filter(*filtro).one()
    total, iva, costo = (a_decimal(v, 2) for v in (total, iva, costo))
    formas = {forma: a_decimal(monto, 2) for forma, monto in
              db.session.query(VentaPago.forma, func.sum(VentaPago.monto)).join(Venta)
              .filter(*filtro).group_by(VentaPago.forma)}
    ganancia = total - iva - costo
    neto = total - iva
    return {'cantidad': cantidad, 'total': total, 'iva': iva, 'costo': costo, 'ganancia': ganancia,
            'margen': (ganancia / neto * 100).quantize(Decimal('0.1')) if neto else Decimal('0'),
            'promedio': (total / cantidad).quantize(Decimal('0.01')) if cantidad else Decimal('0.00'),
            'formas': formas}


def ventas_por_producto(desde, hasta, limite: int | None = None) -> list[dict]:
    """Por producto: cantidad vendida en unidad base, importe (IVA incl.), costo y ganancia sin IVA.

    El importe sin IVA de cada línea gravada se obtiene dividiendo entre 1.13; la suma puede
    diferir en centavos del IVA por documento (que se redondea una sola vez por venta).
    """
    filas = (db.session.query(VentaLinea, Producto).join(Venta, VentaLinea.venta_id == Venta.id)
             .join(Producto, VentaLinea.producto_id == Producto.id).filter(*_rango_ventas(desde, hasta)).all())
    acumulado: dict[int, dict] = {}
    for linea, producto in filas:
        fila = acumulado.setdefault(producto.id, {
            'producto': producto, 'cantidad_base': Decimal('0'), 'total': Decimal('0'), 'neto': Decimal('0'),
            'costo': Decimal('0'), 'ventas': set()})
        fila['cantidad_base'] += linea.cantidad_base
        fila['total'] += linea.total
        fila['neto'] += linea.total / Decimal('1.13') if linea.impuesto == 'gravado' else linea.total
        fila['costo'] += linea.cantidad_base * linea.costo_unitario
        fila['ventas'].add(linea.venta_id)
    resultado = []
    for fila in acumulado.values():
        neto = fila['neto'].quantize(Decimal('0.01'), ROUND_HALF_UP)
        costo = fila['costo'].quantize(Decimal('0.01'), ROUND_HALF_UP)
        resultado.append({**fila, 'neto': neto, 'costo': costo, 'ganancia': neto - costo, 'ventas': len(fila['ventas']),
                          'margen': ((neto - costo) / neto * 100).quantize(Decimal('0.1')) if neto else Decimal('0')})
    resultado.sort(key=lambda f: f['total'], reverse=True)
    return resultado[:limite] if limite else resultado
