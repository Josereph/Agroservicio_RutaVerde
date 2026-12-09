"""Entregas a domicilio de ventas: una venta genera un servicio logístico (H6).

La entrega **es** un ``Servicio`` de la logística existente (vehículos, conductores,
estados, seguimiento, evidencias e incidencias), enlazado con ``servicios.venta_id``.

- Origen: el punto de despacho de la sucursal de la caja; se crea la primera vez con el
  municipio y la dirección registrados en *Empresa y cajas*.
- Destino: una ubicación existente o una dirección nueva del cliente.
- Cliente: el de la venta, uno existente o uno nuevo (la logística exige cliente registrado).
- Carga: descripción, unidades y peso calculados con las líneas de la venta.
- Una venta tiene como máximo una entrega vigente (no cancelada).
- Anular la venta cancela la entrega si la mercadería no ha salido; si ya salió, la
  anulación se rechaza.
"""
import math
from datetime import datetime, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import Cliente, Servicio, TipoServicio, Ubicacion, Venta
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria, clientes, servicios, ubicaciones, unidades

SIN_SALIR = {'pendiente', 'programado', 'asignado', 'suspendido'}
CONSUMIDOR_FINAL = 'Consumidor final'


def de_venta(venta: Venta) -> Servicio | None:
    """Entrega vigente (no cancelada) de la venta."""
    return (Servicio.query.filter(Servicio.venta_id == venta.id, Servicio.estado != 'cancelado')
            .order_by(Servicio.id.desc()).first())


def pendientes():
    """Consulta de entregas de ventas que todavía no se completan."""
    return Servicio.query.filter(Servicio.venta_id.isnot(None), Servicio.estado.in_(Servicio.ESTADOS_ABIERTOS))


def punto_despacho(sucursal) -> Ubicacion:
    """Ubicación de salida de la sucursal; sigue a su municipio y dirección si se editan en Empresa y cajas."""
    if not sucursal.municipio_id or not (sucursal.direccion or '').strip():
        raise ReglaNegocioError(f'Registra el municipio y la dirección de «{sucursal.nombre}» en Empresa y cajas: '
                                'son el punto de salida de las entregas.')
    if sucursal.ubicacion_id:
        ubicacion = sucursal.ubicacion
        if (ubicacion.municipio_id, ubicacion.direccion) != (sucursal.municipio_id, sucursal.direccion):
            ubicaciones.actualizar(ubicacion, {'municipio_id': sucursal.municipio_id,
                                               'direccion': sucursal.direccion})
        return ubicacion
    ubicacion = ubicaciones.crear({'nombre': f'{sucursal.empresa.nombre_comercial} · {sucursal.nombre}'[:120],
                                   'municipio_id': sucursal.municipio_id, 'direccion': sucursal.direccion,
                                   'tipo': 'origen', 'frecuente': True})
    sucursal.ubicacion_id = ubicacion.id
    db.session.flush()
    return ubicacion


def _cliente(venta: Venta, datos: dict) -> Cliente:
    if venta.cliente_id:
        return venta.cliente
    if datos.get('cliente_id'):
        cliente = db.session.get(Cliente, int(datos['cliente_id']))
        if cliente is None or not cliente.activo:
            raise ReglaNegocioError('El cliente elegido no existe o está inactivo.')
    else:
        nombre = (datos.get('cliente_nombre') or '').strip()
        if not nombre or nombre.lower() == CONSUMIDOR_FINAL.lower():
            raise ReglaNegocioError('Indica el nombre de quien recibe: la entrega necesita un cliente registrado.')
        cliente = clientes.crear({'nombre': nombre[:150], 'telefono': (datos.get('telefono') or '').strip() or None,
                                  'documento': (datos.get('documento') or '').strip() or None,
                                  'tipo': 'particular'})
    venta.cliente_id = cliente.id                     # enlaza la venta con el cliente para su historial
    return cliente


def _destino(cliente: Cliente, origen: Ubicacion, datos: dict) -> Ubicacion:
    if datos.get('destino_id'):
        destino = db.session.get(Ubicacion, int(datos['destino_id']))
        if destino is None or not destino.activo:
            raise ReglaNegocioError('La dirección elegida no existe o está inactiva.')
    else:
        direccion = (datos.get('direccion') or '').strip()
        if not direccion or not datos.get('municipio_id'):
            raise ReglaNegocioError('Indica la dirección y el municipio de la entrega.')
        destino = ubicaciones.crear({'nombre': f'{cliente.nombre} · {direccion}'[:120], 'direccion': direccion[:255],
                                     'municipio_id': int(datos['municipio_id']),
                                     'referencia': (datos.get('referencia') or '').strip()[:255] or None,
                                     'tipo': 'destino', 'cliente_id': cliente.id})
    if destino.id == origen.id:
        raise ReglaNegocioError('La dirección de entrega no puede ser la del punto de despacho.')
    return destino


def carga(venta: Venta) -> dict:
    """Descripción, unidades y peso (kg, solo productos medidos en masa) de lo vendido."""
    partes, unidades_total, peso = [], Decimal('0'), Decimal('0')
    hay_peso = False
    for linea in venta.lineas:
        partes.append(f'{linea.cantidad.normalize():f} × {linea.descripcion}')
        unidades_total += linea.cantidad
        unidad = linea.producto.unidad_base
        if unidad.magnitud == 'masa':
            peso += unidades.convertir(linea.cantidad_base, unidad.codigo, 'kg')
            hay_peso = True
    return {'descripcion_carga': f'Venta {venta.codigo}: ' + '; '.join(partes),
            'unidades': max(math.ceil(unidades_total), 1),
            'peso_kg': peso if hay_peso and peso > 0 else None}


def _fecha(datos: dict, clave: str) -> datetime | None:
    valor = datos.get(clave)
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError as exc:
        raise ReglaNegocioError('Fecha u hora de entrega no válida.') from exc


def programar(venta: Venta, datos: dict, usuario) -> Servicio:
    """``datos``: cliente_id | cliente_nombre/telefono/documento; destino_id | direccion/municipio_id/referencia;
    inicio (datetime o ISO, opcional), duracion_horas, cargo, prioridad, observaciones."""
    if venta.estado != 'completada':
        raise ReglaNegocioError('Solo se programan entregas de ventas completadas.')
    vigente = de_venta(venta)
    if vigente is not None:
        raise ReglaNegocioError(f'La venta ya tiene la entrega {vigente.codigo}.')
    tipo = TipoServicio.query.filter(TipoServicio.nombre.ilike('entrega'), TipoServicio.activo.is_(True)).first()
    if tipo is None:
        raise ReglaNegocioError('Falta el tipo de servicio «Entrega» (Logística → catálogos).')
    origen = punto_despacho(venta.punto_venta.sucursal)
    cliente = _cliente(venta, datos)
    destino = _destino(cliente, origen, datos)

    inicio = _fecha(datos, 'inicio')
    fin = None
    if inicio:
        try:
            horas = Decimal(str(datos.get('duracion_horas') or '2'))
        except ArithmeticError as exc:
            raise ReglaNegocioError('Duración de la entrega no válida.') from exc
        if horas <= 0:
            raise ReglaNegocioError('La duración de la entrega debe ser mayor que cero.')
        fin = inicio + timedelta(minutes=int(horas * 60))
    try:
        cargo = Decimal(str(datos.get('cargo') or '0')).quantize(Decimal('0.01'))
    except ArithmeticError as exc:
        raise ReglaNegocioError('Cargo de entrega no válido.') from exc
    if cargo < 0:
        raise ReglaNegocioError('El cargo de entrega no puede ser negativo.')
    prioridad = datos.get('prioridad') or 'normal'
    if prioridad not in Servicio.PRIORIDADES:
        raise ReglaNegocioError('Prioridad no válida.')

    observaciones = (datos.get('observaciones') or '').strip()
    servicio = servicios.crear({
        'cliente_id': cliente.id, 'tipo_servicio_id': tipo.id, 'origen_id': origen.id, 'destino_id': destino.id,
        'precio_acordado': cargo, 'prioridad': prioridad, 'venta_id': venta.id,
        'fecha_programada_inicio': inicio, 'fecha_programada_fin': fin,
        'observaciones': observaciones or None, **carga(venta)}, usuario)
    auditoria.registrar('programar_entrega', 'venta', venta.id, f'Entrega {servicio.codigo} de la venta {venta.codigo}')
    return servicio


def al_anular_venta(venta: Venta, motivo: str, usuario):
    """Cancela la entrega que no ha salido; rechaza la anulación si la mercadería ya salió o se entregó."""
    entrega = de_venta(venta)
    if entrega is None:
        return
    if entrega.estado not in SIN_SALIR:
        raise ReglaNegocioError(f'La entrega {entrega.codigo} está «{Servicio.ESTADOS[entrega.estado]}»: '
                                'la mercadería ya salió, no se puede anular la venta.')
    servicios.cambiar_estado(entrega, 'cancelado', usuario, f'Venta {venta.codigo} anulada: {motivo}')
