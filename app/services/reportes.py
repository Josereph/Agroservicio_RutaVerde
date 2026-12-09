# app/services/reportes.py
"""Indicadores del periodo calculados con datos reales."""
from collections import Counter

from sqlalchemy import func

from app.models import Incidencia, Servicio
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
