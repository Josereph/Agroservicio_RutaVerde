"""H5 — Preparación del piloto: panel comercial, reporte de ventas e importación del catálogo."""
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import MovimientoInventario, Producto, PuntoVenta, UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import caja, configuracion, existencias, importacion, reportes, ventas
from app.services import productos as productos_svc
from tests.conftest import crear_usuario, login


def _caja():
    return PuntoVenta.query.order_by(PuntoVenta.id).first()


def _vender_urea(usuario, sacos='2'):
    datos = {'nombre': 'Urea 46%', 'tipo': 'fertilizante', 'impuesto': 'gravado',
             'unidad_base_id': UnidadMedida.query.filter_by(codigo='lb').one().id}
    with unidad_de_trabajo():
        producto = productos_svc.crear(datos, {'nombre': 'Saco 100 lb', 'factor': '100', 'precio': '45.20'})
        existencias.inventario_inicial(producto, _caja().bodega, '1000', '0.30', usuario)
        turno = caja.abrir(_caja(), '0', usuario)
    with unidad_de_trabajo():
        venta = ventas.registrar(turno, {}, [{'presentacion_id': producto.presentacion_principal.id, 'cantidad': sacos}],
                                 [{'forma': 'efectivo', 'monto': '200'}], usuario)
    return producto, venta


def _hoy():
    inicio = datetime.combine(date.today(), time.min)
    return inicio, inicio + timedelta(days=1)


# ------------------------------------------------------------------ reportes y panel

def test_resumen_y_ventas_por_producto(app, admin):
    producto, venta = _vender_urea(admin)
    resumen = reportes.ventas_resumen(*_hoy())
    assert resumen['cantidad'] == 1 and resumen['total'] == Decimal('90.40') and resumen['iva'] == Decimal('10.40')
    assert resumen['costo'] == Decimal('60.00') and resumen['ganancia'] == Decimal('20.00')
    assert resumen['margen'] == Decimal('25.0') and resumen['formas'] == {'efectivo': Decimal('90.40')}
    [fila] = reportes.ventas_por_producto(*_hoy())
    assert fila['producto'] == producto and fila['cantidad_base'] == Decimal('200')
    assert (fila['neto'], fila['costo'], fila['ganancia']) == (Decimal('80.00'), Decimal('60.00'), Decimal('20.00'))
    with unidad_de_trabajo():
        ventas.anular(venta, 'prueba', admin)
    assert reportes.ventas_resumen(*_hoy())['cantidad'] == 0 and reportes.ventas_por_producto(*_hoy()) == []


def test_panel_comercial_y_reporte(cliente_admin, admin):
    _vender_urea(admin)
    html = cliente_admin.get('/').get_data(as_text=True)
    assert 'Vendido hoy' in html and '$90.40' in html and 'Urea 46%' in html and 'Logística' in html
    r = cliente_admin.get('/ventas/reporte')
    assert r.status_code == 200 and 'Urea 46%' in r.get_data(as_text=True)
    csv = cliente_admin.get('/ventas/reporte?formato=csv')
    texto = csv.get_data(as_text=True)
    assert csv.mimetype == 'text/csv' and texto.startswith('\ufeffCódigo;Producto') and ';Urea 46%;lb;200' in texto


def test_cajero_no_ve_totales_ni_logistica(client, app):
    crear_usuario('cajero', rol='Cajero')
    login(client, 'cajero')
    html = client.get('/').get_data(as_text=True)
    assert 'No tienes un turno de caja abierto' in html
    assert 'Vendido hoy' not in html and 'Logística' not in html
    assert client.get('/ventas/reporte').status_code == 403


def test_pie_del_ticket_configurable(cliente_admin, admin):
    _, venta = _vender_urea(admin)
    with unidad_de_trabajo():
        configuracion.guardar({'ticket_pie': 'Gracias, vuelva pronto'})
    assert 'Gracias, vuelva pronto' in cliente_admin.get(f'/ventas/{venta.id}/ticket').get_data(as_text=True)


# ------------------------------------------------------------------ importación

def _importar(texto, usuario, codificacion='utf-8', permitir=True):
    filas = importacion.leer(texto.encode(codificacion))
    with unidad_de_trabajo():
        resultado = importacion.importar(filas, _caja().bodega, usuario, permitir)
        if resultado['errores']:
            raise ReglaNegocioError(str(resultado['errores']))
    return resultado


def test_la_plantilla_se_importa_tal_cual(app, admin):
    resultado = _importar(importacion.plantilla_csv(), admin)
    assert resultado == {'productos_nuevos': 2, 'presentaciones_nuevas': 3, 'precios_actualizados': 0,
                         'existencias': 2, 'errores': []}
    urea = Producto.query.filter_by(nombre='Urea 46%').one()
    assert [p.nombre for p in urea.presentaciones] == ['Libra', 'Saco 100 lb']
    assert urea.presentacion_principal.nombre == 'Saco 100 lb' and urea.presentacion_principal.precio == Decimal('38.50')
    assert existencias.disponible(urea) == Decimal('2000')               # 20 sacos
    assert urea.costo_promedio == Decimal('0.3000') and urea.existencia_minima == Decimal('500')
    assert urea.categoria.nombre == 'Fertilizantes' and urea.marca.nombre == 'Yara'
    insecticida = Producto.query.filter_by(nombre='Cipermetrina 25 EC').one()
    assert insecticida.controla_lote and insecticida.controla_vencimiento
    [fila] = existencias.detalle(insecticida)
    assert fila.lote.numero == 'L2026-01' and fila.lote.vencimiento == date(2027, 12, 31)


def test_excel_en_espanol_y_actualizacion_de_precios(app, admin):
    texto = ('Código;Nombre;Unidad base;Presentación;Contenido;Precio venta;Existencia inicial;Costo unitario\n'
             'F-001;Fórmula 15-15-15;lb;Saco 100 lb;100;$42,50;3;35,00\n')
    _importar(texto, admin, codificacion='cp1252')
    producto = Producto.query.filter_by(sku='F-001').one()
    assert producto.nombre == 'Fórmula 15-15-15' and existencias.disponible(producto) == Decimal('300')
    assert producto.presentacion_principal.precio == Decimal('42.50')
    resultado = _importar('codigo,nombre,unidad,presentacion,factor,precio\n'
                          'f-001,Fórmula 15-15-15,lb,saco 100 LB,100,44.00\n'
                          'F-001,Fórmula 15-15-15,lb,Libra,1,0.50\n', admin)
    assert resultado['precios_actualizados'] == 1 and resultado['presentaciones_nuevas'] == 1
    assert producto.presentacion_principal.precio == Decimal('44.00')


def test_errores_con_numero_de_fila_y_nada_se_guarda(app, admin):
    texto = ('nombre;unidad;presentacion;factor;precio;existencia;costo;tipo\n'
             'Bueno;lb;Saco;100;10;;;\n'
             'Sin unidad;kgx;Saco;1;1;;;\n'
             'Sin costo;lb;Saco;1;1;5;;\n'
             'Tipo raro;lb;Saco;1;1;;;cohete\n'
             'Precio malo;lb;Saco;1;abc;;;\n')
    with pytest.raises(ReglaNegocioError):
        _importar(texto, admin)                                          # hay errores: se revierte todo
    assert Producto.query.count() == 0
    errores = dict(importacion.importar(importacion.leer(texto.encode()), _caja().bodega, admin)['errores'])
    db.session.rollback()
    assert set(errores) == {3, 4, 5, 6}
    assert 'unidad' in errores[3] and 'costo' in errores[4] and 'tipo' in errores[5] and 'número' in errores[6]


def test_existencia_solo_sin_movimientos_y_con_permiso(app, admin):
    _importar('nombre;unidad;presentacion;factor;precio;existencia;costo\nSal mineral;lb;Bolsa 25 lb;25;12;4;8\n', admin)
    with pytest.raises(ReglaNegocioError, match='movimientos'):
        _importar('nombre;unidad;presentacion;factor;precio;existencia;costo\nSal mineral;lb;Bolsa 25 lb;25;12;1;8\n', admin)
    db.session.rollback()
    with pytest.raises(ReglaNegocioError, match='permiso'):
        _importar('nombre;unidad;presentacion;factor;precio;existencia;costo\nOtro;lb;Bolsa;1;1;1;1\n', admin,
                  permitir=False)


def test_archivo_sin_columnas_obligatorias():
    with pytest.raises(ReglaNegocioError, match='Faltan columnas'):
        importacion.leer('nombre;precio\nx;1\n'.encode())


def test_pantalla_importar_revisa_y_luego_guarda(cliente_admin, admin):
    assert cliente_admin.get('/productos/importar').status_code == 200
    plantilla = cliente_admin.get('/productos/importar/plantilla.csv').data
    r = cliente_admin.post('/productos/importar', data={'accion': 'revisar', 'bodega_id': _caja().bodega_id,
                                                        'archivo': (io.BytesIO(plantilla), 'p.csv')},
                           content_type='multipart/form-data')
    assert 'Revisión correcta' in r.get_data(as_text=True) and Producto.query.count() == 0
    r = cliente_admin.post('/productos/importar', data={'accion': 'importar', 'bodega_id': _caja().bodega_id,
                                                        'archivo': (io.BytesIO(plantilla), 'p.csv')},
                           content_type='multipart/form-data')
    assert 'Importado' in r.get_data(as_text=True) and Producto.query.count() == 2
    assert MovimientoInventario.query.filter_by(tipo='inventario_inicial').count() == 2
