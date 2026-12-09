# app/services/finanzas.py
"""Importes operativos.

Se distinguen tres conceptos:
- Cotizado: precio acordado de los servicios no cancelados.
- Devengado (ingreso registrado): precio de los servicios entregados.
- Cobrado: pagos efectivamente recibidos (tabla cobros).
Esto no es contabilidad oficial ni facturación electrónica.
"""
from decimal import Decimal

from sqlalchemy import func

from app.extensions import db
from app.models import Cobro, Gasto, Servicio
from app.services import ReglaNegocioError, auditoria
from app.utils.fechas import ahora, hoy

CERO = Decimal('0.00')


def cobrado_servicio(servicio: Servicio) -> Decimal:
    return sum((c.monto for c in servicio.cobros.filter_by(anulado=False)), start=CERO)


def saldo_servicio(servicio: Servicio) -> Decimal:
    if servicio.estado == 'cancelado':
        return CERO
    return servicio.precio_acordado - cobrado_servicio(servicio)


def estado_cobro(servicio: Servicio) -> str:
    cobrado = cobrado_servicio(servicio)
    if servicio.estado == 'cancelado':
        return 'no_aplica'
    if cobrado <= 0:
        return 'pendiente'
    if cobrado < servicio.precio_acordado:
        return 'parcial'
    return 'pagado'


ESTADOS_COBRO = {'pendiente': 'Pendiente', 'parcial': 'Parcial', 'pagado': 'Pagado', 'no_aplica': 'No aplica'}


def registrar_cobro(servicio: Servicio, datos: dict, usuario) -> Cobro:
    if servicio.estado == 'cancelado':
        raise ReglaNegocioError('No se registran cobros en servicios cancelados.')
    if datos['monto'] > saldo_servicio(servicio):
        raise ReglaNegocioError(f'El monto supera el saldo pendiente ({saldo_servicio(servicio)}).')
    cobro = Cobro(servicio=servicio, usuario_id=usuario.id, **datos)
    db.session.add(cobro)
    db.session.flush()
    auditoria.registrar('registrar_cobro', 'servicio', servicio.id,
                        f'Cobro de {cobro.monto} en {servicio.codigo} ({cobro.metodo})')
    return cobro


def anular(registro, motivo: str, usuario):
    if registro.anulado:
        raise ReglaNegocioError('El registro ya está anulado.')
    if not (motivo or '').strip():
        raise ReglaNegocioError('Indica el motivo de la anulación.')
    if isinstance(registro, Gasto) and registro.mantenimiento_id:
        raise ReglaNegocioError('Este gasto se generó desde un mantenimiento y no se anula manualmente.')
    registro.anulado = True
    registro.motivo_anulacion = motivo.strip()[:255]
    entidad = 'cobro' if isinstance(registro, Cobro) else 'gasto'
    auditoria.registrar(f'anular_{entidad}', entidad, registro.id, f'Anulado ({registro.monto}): {motivo}')


def resumen(desde=None, hasta=None) -> dict:
    """Totales del periodo. Fechas: servicios por fecha programada de inicio
    (o creación), cobros y gastos por su propia fecha."""
    fecha_serv = func.coalesce(Servicio.fecha_programada_inicio, Servicio.creado_en)
    serv = Servicio.query
    cobros = Cobro.query.filter(Cobro.anulado.is_(False))
    gastos = Gasto.query.filter(Gasto.anulado.is_(False))
    if desde:
        serv = serv.filter(fecha_serv >= desde)
        cobros = cobros.filter(Cobro.fecha >= desde)
        gastos = gastos.filter(Gasto.fecha >= desde)
    if hasta:
        serv = serv.filter(fecha_serv < hasta)
        cobros = cobros.filter(Cobro.fecha < hasta)
        gastos = gastos.filter(Gasto.fecha < hasta)

    servicios = serv.filter(Servicio.estado != 'cancelado').all()
    cotizado = sum((s.precio_acordado for s in servicios), start=CERO)
    devengado = sum((s.precio_acordado for s in servicios if s.estado == 'entregado'), start=CERO)
    saldo = sum((saldo_servicio(s) for s in servicios), start=CERO)
    cobrado = sum((c.monto for c in cobros.all()), start=CERO)
    por_categoria = {c: CERO for c in Gasto.CATEGORIAS}
    for g in gastos.all():
        por_categoria[g.categoria] += g.monto
    total_gastos = sum(por_categoria.values(), start=CERO)
    return {
        'cotizado': cotizado, 'devengado': devengado, 'cobrado': cobrado, 'saldo_pendiente': saldo,
        'gastos': total_gastos, 'gastos_por_categoria': por_categoria,
        'resultado_caja': cobrado - total_gastos, 'servicios': len(servicios),
        'generado_en': ahora(),
    }


CAMPOS_GASTO = ('fecha', 'categoria', 'descripcion', 'monto', 'servicio_id', 'vehiculo_id', 'conductor_id',
                'comprobante', 'mantenimiento_id')


def registrar_gasto(datos: dict, usuario) -> Gasto:
    """Registra un gasto operativo. Es el único punto de alta de gastos (incluidos los de mantenimiento)."""
    if datos.get('fecha') is None:
        raise ReglaNegocioError('Indica la fecha del gasto.')
    if datos['fecha'] > hoy():
        raise ReglaNegocioError('La fecha del gasto no puede ser futura.')
    if not datos.get('monto') or datos['monto'] <= 0:
        raise ReglaNegocioError('El monto del gasto debe ser mayor que cero.')
    gasto = Gasto(usuario_id=getattr(usuario, 'id', None), **{c: datos[c] for c in CAMPOS_GASTO if c in datos})
    db.session.add(gasto)
    db.session.flush()
    auditoria.registrar('registrar_gasto', 'gasto', gasto.id, f'Gasto {gasto.categoria} de {gasto.monto}')
    return gasto
