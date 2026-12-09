from datetime import date, datetime, time, timedelta

from flask import Blueprint, current_app, render_template
from flask_login import current_user
from sqlalchemy import func

from app.extensions import db
from app.models import Alerta, Cobro, Conductor, Gasto, Incidencia, Servicio, TurnoCaja, Vehiculo
from app.services import alertas as svc_alertas
from app.services import caja, entregas, existencias, reportes, respaldos
from app.utils.fechas import ahora, hoy

bp = Blueprint('panel', __name__)


@bp.route('/')
def inicio():
    svc_alertas.actualizar_sin_interrumpir()
    try:
        respaldos.respaldo_automatico_si_corresponde()
    except Exception:  # noqa: BLE001
        current_app.logger.exception('Falló el respaldo automático')

    dia = hoy()
    inicio_mes = date(dia.year, dia.month, 1)
    momento = ahora()
    contexto = {'comercial': _comercial(dia, inicio_mes) if current_user.puede('reportes.ver')
                and current_user.puede('ventas.ver') else None,
                'mi_turno': caja.turno_abierto(current_user) if current_user.puede('caja.operar') else None}
    if not current_user.puede('servicios.ver'):
        return render_template('panel/inicio.html', logistica=False, **contexto)
    por_estado = dict(db.session.query(Servicio.estado, func.count(Servicio.id)).group_by(Servicio.estado).all())
    indicadores = {
        'abiertos': sum(por_estado.get(e, 0) for e in Servicio.ESTADOS_ABIERTOS),
        'en_transito': por_estado.get('en_transito', 0) + por_estado.get('con_incidencia', 0),
        'atrasados': Servicio.query.filter(Servicio.estado.in_(Servicio.ESTADOS_ABIERTOS),
                                           Servicio.fecha_programada_fin < momento).count(),
        'entregados_mes': Servicio.query.filter(Servicio.estado == 'entregado',
                                                Servicio.fecha_fin >= datetime.combine(inicio_mes, datetime.min.time())).count(),
        'vehiculos_disponibles': Vehiculo.query.filter_by(activo=True, estado='disponible').count(),
        'vehiculos_total': Vehiculo.query.filter_by(activo=True).count(),
        'conductores_activos': Conductor.query.filter_by(estado='activo').count(),
        'incidencias_abiertas': Incidencia.query.filter(Incidencia.estado.in_(['abierta', 'en_proceso'])).count(),
        'cobrado_mes': db.session.query(func.coalesce(func.sum(Cobro.monto), 0))
        .filter(Cobro.anulado.is_(False), Cobro.fecha >= inicio_mes).scalar(),
        'gastos_mes': db.session.query(func.coalesce(func.sum(Gasto.monto), 0))
        .filter(Gasto.anulado.is_(False), Gasto.fecha >= inicio_mes).scalar(),
    }
    # Las sumas directas de SQL devuelven el entero escalado; se convierten a dinero.
    for clave in ('cobrado_mes', 'gastos_mes'):
        indicadores[clave] = Cobro.monto.type.process_result_value(indicadores[clave], None)

    proximos = (Servicio.query.filter(Servicio.estado.in_(['programado', 'asignado', 'en_transito', 'con_incidencia']))
                .order_by(Servicio.fecha_programada_inicio.asc()).limit(8).all())
    alertas = (Alerta.query.filter_by(estado='activa')
               .order_by(db.case({'critica': 0, 'alta': 1, 'media': 2}, value=Alerta.prioridad, else_=3),
                         Alerta.creada_en.desc()).limit(6).all())
    grafico = {'etiquetas': [Servicio.ESTADOS[e] for e in Servicio.ESTADOS],
               'valores': [por_estado.get(e, 0) for e in Servicio.ESTADOS]}
    return render_template('panel/inicio.html', ind=indicadores, proximos=proximos, alertas=alertas,
                           grafico=grafico, Servicio=Servicio, logistica=True, **contexto)


def _comercial(dia: date, inicio_mes: date) -> dict:
    hoy_inicio = datetime.combine(dia, time.min)
    manana = hoy_inicio + timedelta(days=1)
    return {'hoy': reportes.ventas_resumen(hoy_inicio, manana),
            'mes': reportes.ventas_resumen(datetime.combine(inicio_mes, time.min), manana),
            'top': reportes.ventas_por_producto(hoy_inicio, manana, limite=5),
            'turnos': TurnoCaja.query.filter_by(estado='abierto').order_by(TurnoCaja.abierto_en).all(),
            'bajo_minimo': len(existencias.bajo_minimo()) if current_user.puede('existencias.ver') else None,
            'por_vencer': len(existencias.por_vencer(30)) if current_user.puede('existencias.ver') else None,
            'entregas': entregas.pendientes().count(),
            'ver_ganancia': current_user.puede('compras.ver'), 'mes_desde': inicio_mes.isoformat()}
