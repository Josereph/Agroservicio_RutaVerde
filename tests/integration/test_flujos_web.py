"""Flujos completos a través de la interfaz web y verificación de todas las pantallas."""
import io
from datetime import date, datetime, timedelta

from app.models import Archivo, Cliente, Cobro, Incidencia, InventarioItem, Servicio, Ubicacion, Vehiculo

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64


def _dt(delta_horas):
    return (datetime.now() + timedelta(hours=delta_horas)).strftime('%Y-%m-%dT%H:%M')


def test_flujo_logistico_completo(cliente_admin, datos):
    c = cliente_admin
    # 1. Registrar cliente
    r = c.post('/clientes/nuevo', data={'tipo': 'particular', 'nombre': 'María Hernández', 'documento': '012345678',
                                        'municipio_id': 0, 'activo': 'y'})
    assert r.status_code == 302
    nuevo = Cliente.query.filter_by(nombre='María Hernández').one()
    assert nuevo.documento == '01234567-8'
    # Documento duplicado rechazado
    c.post('/clientes/nuevo', data={'tipo': 'particular', 'nombre': 'Otra', 'documento': '01234567-8', 'municipio_id': 0})
    assert Cliente.query.filter_by(nombre='Otra').count() == 0

    # 2. Ubicación propia del cliente
    c.post('/ubicaciones/nueva', data={'nombre': 'Parcela norte', 'municipio_id': 301, 'direccion': 'Caserío Los Pinos',
                                       'tipo': 'destino', 'cliente_id': nuevo.id, 'activo': 'y'})
    destino = Ubicacion.query.filter_by(nombre='Parcela norte').one()

    # 3. Crear servicio
    r = c.post('/servicios/nuevo', data={
        'cliente_id': nuevo.id, 'tipo_servicio_id': datos['tipo_servicio'].id, 'fragilidad_id': 0, 'prioridad': 'alta',
        'origen_id': datos['origen'].id, 'destino_id': destino.id, 'descripcion_carga': '10 bidones de herbicida',
        'peso_kg': '250', 'precio_acordado': '80.00', 'fecha_programada_inicio': _dt(2), 'fecha_programada_fin': _dt(6)})
    assert r.status_code == 302
    s = Servicio.query.filter_by(cliente_id=nuevo.id).one()
    assert s.estado == 'programado'

    # 4. Asignar, salir y entregar
    c.post(f'/servicios/{s.id}/asignar', data={'asg-vehiculo_id': datos['vehiculo'].id, 'asg-conductor_id': datos['conductor'].id})
    assert s.estado == 'asignado'
    c.post(f'/servicios/{s.id}/seguimiento', data={'seg-tipo': 'salida', 'seg-descripcion': 'Sale de bodega'})
    assert s.estado == 'en_transito'
    c.post(f'/servicios/{s.id}/estado', data={'est-nuevo': 'entregado', 'est-receptor_nombre': 'María Hernández'})
    assert s.estado == 'entregado'

    # 5. Evidencia: rechaza contenido falso y acepta PNG real
    c.post('/archivos/subir', data={'entidad_tipo': 'servicio', 'entidad_id': s.id, 'categoria': 'foto_entrega',
                                    'archivo': (io.BytesIO(b'no soy una imagen'), 'foto.png')},
           content_type='multipart/form-data')
    assert Archivo.query.count() == 0
    c.post('/archivos/subir', data={'entidad_tipo': 'servicio', 'entidad_id': s.id, 'categoria': 'foto_entrega',
                                    'archivo': (io.BytesIO(PNG), 'entrega.png')}, content_type='multipart/form-data')
    archivo = Archivo.query.one()
    assert c.get(f'/archivos/{archivo.id}').status_code == 200

    # 6. Cobro total y verificación en reportes
    c.post(f'/finanzas/cobros/nuevo?servicio_id={s.id}', data={'fecha': date.today().isoformat(), 'monto': '80.00',
                                                               'metodo': 'efectivo'})
    assert Cobro.query.filter_by(servicio_id=s.id).count() == 1
    reporte = c.get('/reportes/').get_data(as_text=True)
    assert 'María Hernández' in reporte
    assert c.get('/reportes/exportar.pdf').data.startswith(b'%PDF')
    assert s.codigo in c.get('/servicios/exportar.csv').get_data(as_text=True)


def test_cliente_con_historial_se_desactiva(cliente_admin, servicio, datos):
    cliente = datos['cliente']
    cliente_admin.post(f'/clientes/{cliente.id}/eliminar')
    from app.extensions import db
    assert db.session.get(Cliente, cliente.id).activo is False


def test_incidencia_requiere_evidencia_para_cerrar(cliente_admin, servicio, datos):
    c = cliente_admin
    c.post('/incidencias/nueva', data={'servicio_id': servicio.id, 'vehiculo_id': 0, 'conductor_id': 0,
                                       'tipo': 'danio_carga', 'prioridad': 'alta', 'titulo': 'Sacos rotos',
                                       'descripcion': 'Tres sacos llegaron rotos', 'fecha_ocurrencia': _dt(-1)})
    inc = Incidencia.query.one()
    c.post(f'/incidencias/{inc.id}/seguimiento', data={'seg-responsable_id': datos['admin'].id, 'seg-prioridad': 'alta',
                                                       'seg-acciones_correctivas': 'Reponer sacos',
                                                       'seg-solucion': 'Se repusieron'})
    c.post(f'/incidencias/{inc.id}/estado', data={'est-nuevo': 'resuelta'})
    assert inc.estado == 'abierta'  # falta evidencia
    c.post('/archivos/subir', data={'entidad_tipo': 'incidencia', 'entidad_id': inc.id, 'categoria': 'informe_incidencia',
                                    'archivo': (io.BytesIO(PNG), 'danio.png')}, content_type='multipart/form-data')
    c.post(f'/incidencias/{inc.id}/estado', data={'est-nuevo': 'resuelta'})
    assert inc.estado == 'resuelta'


def test_inventario_web_y_ajuste_restringido(client, datos):
    from tests.conftest import crear_usuario, login
    item = InventarioItem(codigo='ACE-15W40', descripcion='Aceite 15W40', unidad='galón')
    from app.extensions import db
    db.session.add(item)
    db.session.commit()
    crear_usuario('operador', rol='Operador logístico')
    login(client, 'operador')
    client.post(f'/inventario/{item.id}/movimiento', data={'tipo': 'entrada', 'cantidad': '4', 'motivo': 'Compra'})
    assert item.stock_actual == 4
    assert client.post(f'/inventario/{item.id}/movimiento',
                       data={'tipo': 'ajuste', 'cantidad': '-1', 'motivo': 'Conteo'}).status_code == 403


def test_todas_las_pantallas_responden(cliente_admin, servicio, datos):
    """Recorre las pantallas principales y de detalle para detectar errores de plantilla."""
    from app.extensions import db
    item = InventarioItem(codigo='LL-01', descripcion='Llanta', unidad='unidad')
    db.session.add(item)
    db.session.commit()
    urls = ['/', '/clientes/', '/clientes/nuevo', f"/clientes/{datos['cliente'].id}", f"/clientes/{datos['cliente'].id}/editar",
            '/ubicaciones/', '/ubicaciones/nueva', f"/ubicaciones/{datos['origen'].id}", f"/ubicaciones/{datos['origen'].id}/editar",
            '/ubicaciones/municipios', '/flota/vehiculos', '/flota/vehiculos/nuevo', f"/flota/vehiculos/{datos['vehiculo'].id}",
            f"/flota/vehiculos/{datos['vehiculo'].id}/editar", '/flota/conductores', '/flota/conductores/nuevo',
            f"/flota/conductores/{datos['conductor'].id}", f"/flota/conductores/{datos['conductor'].id}/editar",
            '/servicios/', '/servicios/nuevo', f'/servicios/{servicio.id}', f'/servicios/{servicio.id}/editar',
            '/servicios/?estado=atrasado&orden=programacion', '/incidencias/', '/incidencias/nueva', '/archivos/',
            '/mantenimiento/', '/mantenimiento/nuevo', '/inventario/', '/inventario/nuevo', f'/inventario/{item.id}',
            f'/inventario/{item.id}/editar', '/finanzas/', f'/finanzas/cobros/nuevo?servicio_id={servicio.id}',
            '/finanzas/gastos/nuevo', '/alertas/', '/reportes/', '/reportes/exportar.csv', '/admin/usuarios',
            '/admin/usuarios/nuevo', f"/admin/usuarios/{datos['admin'].id}", '/admin/roles/nuevo', '/admin/roles/1',
            '/admin/configuracion', '/admin/auditoria', '/admin/respaldos', '/auth/cambiar-password']
    fallos = {u: r.status_code for u in urls if (r := cliente_admin.get(u)).status_code != 200}
    assert fallos == {}
    assert cliente_admin.get('/no-existe').status_code == 404
    assert cliente_admin.get('/servicios/999999').status_code == 404


def test_alertas_licencia_y_vehiculo(cliente_admin, datos):
    from app.extensions import db
    datos['conductor'].licencia_vencimiento = date.today() - timedelta(days=1)
    datos['vehiculo'].fecha_venc_seguro = date.today() + timedelta(days=5)
    db.session.commit()
    cliente_admin.post('/alertas/actualizar')
    html = cliente_admin.get('/alertas/').get_data(as_text=True)
    assert 'Licencia vencida' in html
    assert 'Seguro por vencer' in html
    assert Vehiculo.query.count() == 1
