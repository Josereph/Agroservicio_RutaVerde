"""Reglas de negocio del flujo logístico."""
from datetime import timedelta
from decimal import Decimal

import pytest

from app.models import Mantenimiento, Servicio
from app.services import ReglaNegocioError
from app.services import servicios as svc
from tests.conftest import datos_servicio


def test_codigo_correlativo(datos, db):
    a = svc.crear(datos_servicio(datos), datos['admin'])
    b = svc.crear(datos_servicio(datos), datos['admin'])
    db.session.commit()
    assert a.codigo.endswith('00001') and b.codigo.endswith('00002')
    assert a.estado == 'programado'


def test_sin_fechas_queda_pendiente(datos, db):
    s = svc.crear(datos_servicio(datos, fecha_programada_inicio=None, fecha_programada_fin=None), datos['admin'])
    assert s.estado == 'pendiente'


def test_origen_igual_destino(datos):
    with pytest.raises(ReglaNegocioError):
        svc.crear(datos_servicio(datos, destino_id=datos['origen'].id), datos['admin'])


def test_fin_antes_de_inicio(datos):
    d = datos_servicio(datos)
    d['fecha_programada_fin'] = d['fecha_programada_inicio'] - timedelta(hours=1)
    with pytest.raises(ReglaNegocioError):
        svc.crear(d, datos['admin'])


def test_asignacion_valida(servicio, datos, db):
    svc.asignar(servicio, datos['vehiculo'], datos['conductor'], datos['admin'])
    db.session.commit()
    assert servicio.estado == 'asignado'
    assert servicio.vehiculo_id == datos['vehiculo'].id


def test_capacidad_excedida(datos, db):
    s = svc.crear(datos_servicio(datos, peso_kg=Decimal('6000')), datos['admin'])
    with pytest.raises(ReglaNegocioError, match='capacidad'):
        svc.asignar(s, datos['vehiculo'], datos['conductor'], datos['admin'])


def test_licencia_insuficiente(servicio, datos):
    with pytest.raises(ReglaNegocioError, match='licencia'):
        svc.asignar(servicio, datos['vehiculo'], datos['conductor_liviana'], datos['admin'])


def test_licencia_vencida_antes_del_fin(servicio, datos, db):
    datos['conductor'].licencia_vencimiento = servicio.fecha_programada_inicio.date() - timedelta(days=1)
    with pytest.raises(ReglaNegocioError, match='licencia'):
        svc.asignar(servicio, datos['vehiculo'], datos['conductor'], datos['admin'])


def test_choque_de_horario(servicio, datos, db):
    svc.asignar(servicio, datos['vehiculo'], datos['conductor'], datos['admin'])
    db.session.commit()
    inicio = servicio.fecha_programada_inicio + timedelta(hours=1)
    otro = svc.crear(datos_servicio(datos, fecha_programada_inicio=inicio,
                                    fecha_programada_fin=inicio + timedelta(hours=2)), datos['admin'])
    with pytest.raises(ReglaNegocioError, match='ya está asignado'):
        svc.asignar(otro, datos['vehiculo'], datos['conductor'], datos['admin'])


def test_mantenimiento_bloquea_asignacion(servicio, datos, db):
    db.session.add(Mantenimiento(vehiculo=datos['vehiculo'], tipo='preventivo', descripcion='Cambio de aceite',
                                 fecha_programada=servicio.fecha_programada_inicio.date()))
    db.session.commit()
    with pytest.raises(ReglaNegocioError, match='mantenimiento'):
        svc.asignar(servicio, datos['vehiculo'], datos['conductor'], datos['admin'])


def test_flujo_completo_hasta_entrega(servicio, datos, db):
    u = datos['admin']
    svc.asignar(servicio, datos['vehiculo'], datos['conductor'], u)
    svc.registrar_seguimiento(servicio, 'salida', 'Sale de bodega', u)
    db.session.commit()
    assert servicio.estado == 'en_transito'
    assert datos['vehiculo'].estado == 'en_servicio'
    with pytest.raises(ReglaNegocioError, match='recibe'):
        svc.cambiar_estado(servicio, 'entregado', u)
    svc.cambiar_estado(servicio, 'entregado', u, receptor_nombre='Pedro Gómez')
    db.session.commit()
    assert servicio.estado == 'entregado'
    assert servicio.fecha_fin is not None
    assert datos['vehiculo'].estado == 'disponible'
    tipos = [e.tipo for e in servicio.eventos]
    assert {'creacion', 'asignacion', 'salida', 'entrega'} <= set(tipos)


def test_transicion_invalida(servicio, datos):
    with pytest.raises(ReglaNegocioError):
        svc.cambiar_estado(servicio, 'entregado', datos['admin'], receptor_nombre='X')


def test_cancelar_exige_motivo(servicio, datos):
    with pytest.raises(ReglaNegocioError, match='motivo'):
        svc.cambiar_estado(servicio, 'cancelado', datos['admin'])


def test_entregado_no_editable_y_reapertura(servicio, datos, db):
    u = datos['admin']
    svc.asignar(servicio, datos['vehiculo'], datos['conductor'], u)
    svc.cambiar_estado(servicio, 'en_transito', u)
    svc.cambiar_estado(servicio, 'entregado', u, receptor_nombre='Pedro')
    db.session.commit()
    with pytest.raises(ReglaNegocioError):
        svc.actualizar(servicio, datos_servicio(datos), u, True)
    with pytest.raises(ReglaNegocioError, match='motivo'):
        svc.reabrir(servicio, 'corto', u)
    svc.reabrir(servicio, 'Cliente reporta faltante de 2 sacos', u)
    assert servicio.estado == 'en_transito'


def test_buscar_filtra_atrasados(servicio, datos, db):
    servicio.fecha_programada_inicio -= timedelta(days=3)
    servicio.fecha_programada_fin -= timedelta(days=3)
    db.session.commit()
    assert svc.buscar({'estado': 'atrasado'}).count() == 1
    assert servicio.atrasado
    assert svc.buscar({'estado': 'entregado'}).count() == 0
    assert Servicio.query.count() == 1
