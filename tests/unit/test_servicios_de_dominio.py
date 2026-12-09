"""Reglas movidas de las rutas a los servicios en la Fase 1 (se prueban sin pasar por la web)."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Alerta, Auditoria, Gasto, Municipio
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import alertas, clientes, configuracion, finanzas, flota, incidencias, inventario, mantenimiento
from app.services import servicios as svc_servicios
from app.services import ubicaciones


def _ultima_auditoria(accion, entidad):
    return Auditoria.query.filter_by(accion=accion, entidad_tipo=entidad).order_by(Auditoria.id.desc()).first()


def test_cliente_documento_unico_y_cambios_auditados(app, admin):
    with unidad_de_trabajo():
        c = clientes.crear({'tipo': 'empresa', 'nombre': 'Agro Uno', 'documento': '0614-111111-111-1'})
    with pytest.raises(ReglaNegocioError, match='Ya existe un cliente'):
        clientes.crear({'tipo': 'empresa', 'nombre': 'Otro', 'documento': '0614-111111-111-1'})
    with unidad_de_trabajo():
        diferencias = clientes.actualizar(c, {'nombre': 'Agro Uno S.A.', 'documento': '0614-111111-111-1'})
    assert diferencias == {'nombre': ['Agro Uno', 'Agro Uno S.A.']}
    assert _ultima_auditoria('editar', 'cliente').entidad_id == c.id


def test_cliente_sin_historial_se_elimina(app, admin):
    with unidad_de_trabajo():
        c = clientes.crear({'tipo': 'particular', 'nombre': 'Temporal'})
    with unidad_de_trabajo():
        assert clientes.eliminar(c) is True
    assert _ultima_auditoria('eliminar', 'cliente') is not None


def test_municipio_duplicado_rechazado(app):
    existente = Municipio.query.first()
    with pytest.raises(ReglaNegocioError, match='ya existe'):
        ubicaciones.agregar_municipio(existente.departamento_id, existente.nombre)
    with pytest.raises(ReglaNegocioError):
        ubicaciones.agregar_municipio(existente.departamento_id, '   ')


def test_vehiculo_reglas_de_edicion(app, datos, servicio):
    vehiculo = datos['vehiculo']
    with pytest.raises(ReglaNegocioError, match='kilometraje'):
        flota.actualizar_vehiculo(vehiculo, {'km_actual': -1})
    with pytest.raises(ReglaNegocioError, match='placa'):
        flota.crear_vehiculo({'codigo_unidad': 'U-99', 'placa': vehiculo.placa, 'tipo_id': vehiculo.tipo_id})
    # Un vehículo asignado a un servicio programado no puede darse de baja.
    svc_servicios.asignar(servicio, vehiculo, datos['conductor'], datos['admin'])
    with pytest.raises(ReglaNegocioError, match='servicios programados'):
        flota.actualizar_vehiculo(vehiculo, {'activo': False})


def test_vehiculo_estado_manual_solo_entre_estados_permitidos(app, datos):
    vehiculo = datos['vehiculo']
    with unidad_de_trabajo():
        flota.actualizar_vehiculo(vehiculo, {}, 'fuera_de_servicio')
    assert vehiculo.estado == 'fuera_de_servicio'
    with pytest.raises(ReglaNegocioError):
        flota.actualizar_vehiculo(vehiculo, {}, 'en_servicio')


def test_conductor_dui_unico(app, datos):
    with pytest.raises(ReglaNegocioError, match='DUI'):
        flota.crear_conductor({'nombre': 'Copia', 'documento': datos['conductor'].documento,
                               'licencia_categoria': 'Liviana'})


def test_gasto_validado_en_servicio(app, admin):
    with pytest.raises(ReglaNegocioError, match='futura'):
        finanzas.registrar_gasto({'fecha': date.today() + timedelta(days=1), 'categoria': 'combustible',
                                  'descripcion': 'x', 'monto': Decimal('1')}, admin)
    with pytest.raises(ReglaNegocioError, match='mayor que cero'):
        finanzas.registrar_gasto({'fecha': date.today(), 'categoria': 'combustible', 'descripcion': 'x',
                                  'monto': Decimal('0')}, admin)
    with unidad_de_trabajo():
        gasto = finanzas.registrar_gasto({'fecha': date.today(), 'categoria': 'combustible',
                                          'descripcion': 'Diésel', 'monto': Decimal('30.50')}, admin)
    assert gasto.usuario_id == admin.id and _ultima_auditoria('registrar_gasto', 'gasto').entidad_id == gasto.id


def test_mantenimiento_programado_y_gasto_a_traves_de_finanzas(app, datos):
    admin = datos['admin']
    with unidad_de_trabajo():
        mant = mantenimiento.programar({'vehiculo_id': datos['vehiculo'].id, 'tipo': 'correctivo',
                                        'fecha_programada': date.today(), 'descripcion': 'Frenos',
                                        'costo_mano_obra': Decimal('40'), 'bloquea_vehiculo': True}, admin)
    with unidad_de_trabajo():
        mantenimiento.completar(mant, None, None, None, None, admin)
    gasto = Gasto.query.filter_by(mantenimiento_id=mant.id).one()
    assert gasto.monto == Decimal('40.00') and gasto.categoria == 'mantenimiento'
    assert _ultima_auditoria('registrar_gasto', 'gasto').entidad_id == gasto.id


def test_articulo_de_inventario_codigo_unico(app):
    datos = {'codigo': 'FIL-1', 'descripcion': 'Filtro', 'categoria': 'repuesto', 'unidad': 'u',
             'stock_minimo': 0, 'costo_unitario': Decimal('5'), 'activo': True}
    with unidad_de_trabajo():
        item = inventario.guardar_item(None, datos)
    with pytest.raises(ReglaNegocioError, match='código'):
        inventario.guardar_item(None, datos)
    with unidad_de_trabajo():
        inventario.guardar_item(item, {**datos, 'descripcion': 'Filtro de aceite'})
    assert item.descripcion == 'Filtro de aceite' and item.stock_actual == 0


def test_seguimiento_de_incidencia_cerrada_rechazado(app, servicio, datos):
    with unidad_de_trabajo():
        inc = incidencias.crear({'servicio_id': servicio.id, 'tipo': 'retraso', 'prioridad': 'media', 'titulo': 'Retraso en ruta',
                                 'descripcion': 'Tráfico'}, datos['admin'])
    with unidad_de_trabajo():
        incidencias.actualizar_seguimiento(inc, {'solucion': 'Se reprogramó'})
    assert inc.solucion == 'Se reprogramó'
    inc.estado = 'cerrada'
    with pytest.raises(ReglaNegocioError, match='cerrada'):
        incidencias.actualizar_seguimiento(inc, {'solucion': 'otra'})


def test_gestion_de_alertas(app, admin, db):
    alerta = Alerta(clave='prueba:1', tipo='prueba', prioridad='baja', titulo='Prueba')
    db.session.add(alerta)
    db.session.commit()
    with pytest.raises(ReglaNegocioError):
        alertas.gestionar(alerta, 'borrar', None, admin)
    with unidad_de_trabajo():
        alertas.gestionar(alerta, 'resolver', '  Revisado  ', admin)
    assert (alerta.estado, alerta.nota_resolucion, alerta.resuelta_por_id) == ('resuelta', 'Revisado', admin.id)
    with pytest.raises(ReglaNegocioError, match='ya no está activa'):
        alertas.gestionar(alerta, 'descartar', None, admin)


def test_configuracion_valida_todos_los_campos(app, admin):
    entrada = {clave: valor for clave, (valor, _, tipo) in configuracion.PARAMETROS.items() if tipo != 'oculto'}
    entrada.update({'registros_por_pagina': 'veinte', 'formato_fecha': '%Y', 'empresa_nombre': ''})
    with pytest.raises(ReglaNegocioError) as info:
        configuracion.actualizar(entrada)
    assert len(info.value.detalle['errores']) == 3
    entrada.update({'registros_por_pagina': '50', 'formato_fecha': '%Y-%m-%d', 'empresa_nombre': 'Ruta Verde'})
    with unidad_de_trabajo():
        cambios = configuracion.actualizar(entrada)
    assert cambios['registros_por_pagina'] == ['20', '50'] and configuracion.obtener_int('registros_por_pagina') == 50
