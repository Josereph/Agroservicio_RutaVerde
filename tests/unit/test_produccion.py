"""H9 — Producción comercial: importación de clientes, diagnóstico de la instalación y versión."""
import io
from pathlib import Path

import pytest
from sqlalchemy import text

from app.extensions import db
from app.models import Cliente, Departamento, Municipio, PuntoVenta, UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import caja, clientes, existencias, respaldos, ventas
from app.services import productos as productos_svc
from app.version import VERSION


class _Revertir(Exception):
    pass


def _importar(texto, codificacion='utf-8'):
    filas = clientes.leer(texto.encode(codificacion))
    with unidad_de_trabajo():
        return clientes.importar(filas)


# ------------------------------------------------------------------ importación de clientes

def test_plantilla_de_clientes_se_importa_sin_errores(app):
    resultado = _importar(clientes.plantilla_csv())
    assert resultado == {'nuevos': 2, 'existentes': 0, 'errores': []}
    cooperativa = Cliente.query.filter_by(documento='0614-010190-101-1').one()
    assert cooperativa.tipo == 'empresa' and cooperativa.nrc == '12345-6' and cooperativa.contacto_nombre == 'Ana Gómez'
    assert cooperativa.municipio.nombre == 'Izalco' and cooperativa.municipio.departamento.nombre == 'Sonsonate'
    juan = Cliente.query.filter_by(nombre='Juan Pérez').one()
    assert juan.tipo == 'particular' and juan.documento is None and juan.municipio_id is None
    assert juan.notas == 'Paga contado'


def test_reimportar_omite_los_existentes(app):
    _importar(clientes.plantilla_csv())
    assert _importar(clientes.plantilla_csv()) == {'nuevos': 0, 'existentes': 2, 'errores': []}
    assert Cliente.query.count() == 2


def test_lee_sinonimos_y_windows_1252(app):
    texto = 'Razón social,DUI/NIT,Celular,E-mail,Municipio\nFinca Santa Lucía,01234567-8,7000-1111,f@x.sv,Santa ana\n'
    resultado = _importar(texto, codificacion='cp1252')
    assert resultado['nuevos'] == 1 and not resultado['errores']
    finca = Cliente.query.one()
    assert (finca.nombre, finca.documento, finca.telefono, finca.correo) == ('Finca Santa Lucía', '01234567-8',
                                                                             '7000-1111', 'f@x.sv')
    assert finca.municipio.nombre == 'Santa Ana'


def test_errores_por_fila_y_nada_se_guarda(app):
    texto = ('nombre;tipo;documento;correo;municipio\n'
             'Bueno;particular;1;;\n'
             ';particular;2;;\n'
             'Tipo raro;mayorista;3;;\n'
             'Correo malo;;4;sin-arroba;\n'
             'Lugar raro;;5;;Atlántida\n'
             'Repetido;;1;;\n')
    filas = clientes.leer(texto.encode())
    with pytest.raises(_Revertir):
        with unidad_de_trabajo():
            resultado = clientes.importar(filas)
            if resultado['errores']:
                raise _Revertir
    errores = dict(resultado['errores'])
    assert set(errores) == {3, 4, 5, 6, 7}
    assert 'falta el nombre' in errores[3] and 'mayorista' in errores[4] and 'correo' in errores[5]
    assert 'desconocido' in errores[6] and 'repetido en el archivo' in errores[7]
    assert Cliente.query.count() == 0


def test_municipio_repetido_exige_departamento(app):
    otro = Departamento.query.filter(Departamento.nombre != 'Sonsonate').first()
    db.session.add(Municipio(departamento=otro, nombre='Izalco'))
    db.session.commit()
    resultado = _importar('nombre;municipio\nA;Izalco\n')
    assert resultado['nuevos'] == 0 and 'indica el departamento' in resultado['errores'][0][1]
    resultado = _importar('nombre;municipio;departamento\nA;izalco;SONSONATE\n')
    assert resultado['nuevos'] == 1
    assert Cliente.query.one().municipio.departamento.nombre == 'Sonsonate'


def test_archivo_sin_columna_nombre(app):
    with pytest.raises(ReglaNegocioError, match='Faltan columnas'):
        clientes.leer('telefono;correo\n1;a@b.sv\n'.encode())


def test_pantalla_importar_clientes(cliente_admin):
    assert 'Importar desde Excel' in cliente_admin.get('/clientes/').get_data(as_text=True)
    assert cliente_admin.get('/clientes/importar').status_code == 200
    plantilla = cliente_admin.get('/clientes/importar/plantilla.csv')
    assert plantilla.data.startswith('﻿'.encode()) and 'attachment' in plantilla.headers['Content-Disposition']
    r = cliente_admin.post('/clientes/importar', data={'accion': 'revisar',
                                                       'archivo': (io.BytesIO(plantilla.data), 'c.csv')},
                           content_type='multipart/form-data')
    assert 'Revisión correcta' in r.get_data(as_text=True) and Cliente.query.count() == 0
    r = cliente_admin.post('/clientes/importar', data={'accion': 'importar',
                                                       'archivo': (io.BytesIO(plantilla.data), 'c.csv')},
                           content_type='multipart/form-data')
    assert 'Importado' in r.get_data(as_text=True) and Cliente.query.count() == 2


def test_pantalla_importar_con_errores_no_guarda(cliente_admin):
    r = cliente_admin.post('/clientes/importar', data={'accion': 'importar',
                                                       'archivo': (io.BytesIO(b'nombre;tipo\nA;\nB;raro\n'), 'c.csv')},
                           content_type='multipart/form-data')
    html = r.get_data(as_text=True)
    assert 'No se guardó nada' in html and 'raro' in html and Cliente.query.count() == 0


def test_cliente_con_ventas_no_se_elimina(app, admin):
    with unidad_de_trabajo():
        cliente = clientes.crear({'nombre': 'Comprador', 'tipo': 'particular'})
    assert not clientes.tiene_historial(cliente)
    punto = PuntoVenta.query.order_by(PuntoVenta.id).first()
    with unidad_de_trabajo():
        producto = productos_svc.crear({'nombre': 'Cal', 'tipo': 'otro', 'impuesto': 'gravado',
                                        'unidad_base_id': UnidadMedida.query.filter_by(codigo='lb').one().id},
                                       {'nombre': 'Bolsa', 'factor': '1', 'precio': '1.00'})
        existencias.inventario_inicial(producto, punto.bodega, '10', '0.50', admin)
        turno = caja.abrir(punto, '0', admin)
    with unidad_de_trabajo():
        ventas.registrar(turno, {'cliente_id': cliente.id},
                         [{'presentacion_id': producto.presentacion_principal.id, 'cantidad': '1'}],
                         [{'forma': 'efectivo', 'monto': '1'}], admin)
    assert clientes.tiene_historial(cliente)
    with unidad_de_trabajo():
        assert clientes.eliminar(cliente) is False
    assert db.session.get(Cliente, cliente.id).activo is False


# ------------------------------------------------------------------ diagnóstico y versión

def _marcar_esquema(revision):
    db.session.execute(text('CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)'))
    db.session.execute(text('DELETE FROM alembic_version'))
    db.session.execute(text('INSERT INTO alembic_version VALUES (:r)'), {'r': revision})
    db.session.commit()


def test_diagnostico_con_esquema_al_dia(app):
    cabeza, _ = respaldos._historial_migraciones()
    _marcar_esquema(cabeza)
    resultado = app.test_cli_runner().invoke(args=['rv', 'diagnostico'])
    assert resultado.exit_code == 0, resultado.output
    for texto in (VERSION, '(al día)', 'Integridad', 'ok', 'Último respaldo', 'NINGUNO', 'Espacio libre',
                  'Escucha en'):
        assert texto in resultado.output


def test_diagnostico_avisa_esquema_pendiente(app):
    _marcar_esquema('revision_vieja')
    resultado = app.test_cli_runner().invoke(args=['rv', 'diagnostico'])
    assert resultado.exit_code == 1 and 'PENDIENTE' in resultado.output


def test_version_visible_en_la_aplicacion(cliente_admin):
    assert f'Versión {VERSION}' in cliente_admin.get('/').get_data(as_text=True)


def test_empaquetador_incluye_lo_necesario_y_excluye_datos():
    import importlib.util
    ruta = Path(__file__).resolve().parents[2] / 'scripts' / 'empaquetar.py'
    especificacion = importlib.util.spec_from_file_location('empaquetar', ruta)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    archivos = {p.relative_to(modulo.RAIZ).as_posix() for p in modulo._archivos()}
    for necesario in ('INSTALAR.bat', 'DESINSTALAR.bat', 'run.py', 'requirements.txt', 'instalador/instalar.ps1', 'app/__init__.py',
                      'docs/MANUAL.md', 'docs/INSTALACION.md'):
        assert necesario in archivos
    assert any(a.startswith('migrations/versions/') for a in archivos)
    assert not any(a.startswith(('instance/', '.venv/', '.git/', 'tests/')) or a.endswith(('.pyc', '.db', '.env'))
                   or '__pycache__' in a for a in archivos)


def test_desinstalar_nunca_borra_la_carpeta_del_codigo_fuente():
    """DESINSTALAR.bat borró una vez la carpeta del proyecto: debe negarse ante .git y exigir la marca."""
    raiz = Path(__file__).resolve().parents[2]
    bat = (raiz / 'DESINSTALAR.bat').read_text(encoding='ascii')
    previo, borrado = bat.split(':borrar_carpeta')
    assert r'if exist "%RAIZ%\.git"' in previo.split('desinstalar.ps1" -Preguntar')[0]
    lineas = borrado.splitlines()
    rmdir = next(i for i, l in enumerate(lineas) if 'rmdir' in l)
    guardas = '\n'.join(lineas[:rmdir])
    assert r'if exist "%RAIZ%\.git" exit /b 1' in guardas
    assert r'if not exist "%RAIZ%\.instalacion" exit /b 1' in guardas
    ps = (raiz / 'instalador' / 'desinstalar.ps1').read_text(encoding='utf-8-sig')
    assert ps.index("Join-Path $Raiz '.git'") < ps.index('Detener-Servidor')
    assert 'Test-Path $Marca' in ps
    assert "'.instalacion'" in (raiz / 'instalador' / 'instalar.ps1').read_text(encoding='utf-8-sig')


def test_sidebar_conserva_su_fondo_en_pantallas_grandes():
    """Bootstrap 5.3 vuelve transparente .offcanvas-lg en escritorio: el menú quedaba ilegible."""
    css = (Path(__file__).resolve().parents[2] / 'app' / 'static' / 'css' / 'app.css').read_text(encoding='utf-8')
    escritorio = css.split('@media (min-width: 992px)')[1].split('@media')[0]
    assert '.rv-sidebar.offcanvas-lg { background-color: var(--rv-verde-oscuro) !important; }' in escritorio


def test_menu_lateral_conserva_su_desplazamiento_entre_paginas(cliente_admin):
    """Al elegir una de las últimas opciones, el menú volvía al inicio (probado en Chrome sin interfaz)."""
    js = (Path(__file__).resolve().parents[2] / 'app' / 'static' / 'js' / 'app.js').read_text(encoding='utf-8')
    assert "getElementById('rvSidebar')" in js and 'sessionStorage' in js and "'pagehide'" in js
    pagina = cliente_admin.get('/admin/respaldos').get_data(as_text=True)
    assert 'id="rvSidebar"' in pagina and 'js/app.js' in pagina
