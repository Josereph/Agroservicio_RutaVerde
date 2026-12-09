"""Núcleo de la aplicación: configuración por entorno, errores, contexto y unidad de trabajo."""
import pytest
from flask import Blueprint

from app import create_app
from app.config import (DevConfig, ProdConfig, TestConfig, configuracion_por_entorno, validar_configuracion)
from app.extensions import db
from app.models import Auditoria, Cliente
from app.nucleo.contexto import CONTEXTO_SISTEMA, ContextoOperacion, contexto_actual, establecer_contexto
from app.nucleo.errores import (ConflictoDatos, ErrorAplicacion, PermisoDenegado, RecursoNoEncontrado,
                                ReglaNegocioError, ServicioNoDisponible)
from app.nucleo.transaccion import unidad_de_trabajo
from app.services import ReglaNegocioError as ReglaDesdeServicios
from app.services import auditoria
from tests.conftest import login

CLAVE_VALIDA = 'x' * 32


# ------------------------------------------------------------------ configuración por entorno

def test_entorno_por_defecto_es_produccion(monkeypatch):
    monkeypatch.delenv('RUTAVERDE_ENV', raising=False)
    assert configuracion_por_entorno() is ProdConfig
    assert ProdConfig.DEBUG is False


@pytest.mark.parametrize('nombre, clase', [('desarrollo', DevConfig), ('pruebas', TestConfig),
                                           (' PRODUCCION ', ProdConfig)])
def test_entorno_desde_variable(monkeypatch, nombre, clase):
    monkeypatch.setenv('RUTAVERDE_ENV', nombre)
    assert configuracion_por_entorno() is clase


def test_entorno_invalido_se_rechaza(monkeypatch):
    monkeypatch.setenv('RUTAVERDE_ENV', 'staging')
    with pytest.raises(RuntimeError, match='RUTAVERDE_ENV'):
        configuracion_por_entorno()


def test_validacion_rechaza_clave_corta_y_debug_en_produccion():
    with pytest.raises(RuntimeError, match='SECRET_KEY'):
        validar_configuracion({'SECRET_KEY': 'corta', 'ENTORNO': 'produccion', 'HOST': '127.0.0.1'})
    with pytest.raises(RuntimeError, match='depuración'):
        validar_configuracion({'SECRET_KEY': CLAVE_VALIDA, 'ENTORNO': 'produccion', 'DEBUG': True,
                               'HOST': '127.0.0.1'})
    assert validar_configuracion({'TESTING': True, 'SECRET_KEY': ''}) == []


def test_validacion_advierte_red_sin_https():
    base = {'SECRET_KEY': CLAVE_VALIDA, 'ENTORNO': 'produccion'}
    assert validar_configuracion({**base, 'HOST': '127.0.0.1'}) == []
    assert validar_configuracion({**base, 'HOST': '0.0.0.0', 'SESSION_COOKIE_SECURE': True}) == []
    advertencias = validar_configuracion({**base, 'HOST': '0.0.0.0', 'SESSION_COOKIE_SECURE': False})
    assert len(advertencias) == 1 and 'HTTPS' in advertencias[0]


def test_create_app_usa_entorno_y_genera_clave_en_instance(tmp_path, monkeypatch):
    monkeypatch.setenv('RUTAVERDE_ENV', 'desarrollo')
    monkeypatch.delenv('SECRET_KEY', raising=False)
    monkeypatch.delenv('DATABASE_URL', raising=False)
    app = create_app(instance_dir=tmp_path / 'inst')
    assert app.config['ENTORNO'] == 'desarrollo' and app.debug
    assert len(app.config['SECRET_KEY']) >= 32
    assert (tmp_path / 'inst' / 'secret_key').exists()
    assert app.config['SQLALCHEMY_DATABASE_URI'].endswith('inst/ruta_verde.db')


def test_create_app_en_produccion_rechaza_clave_debil(tmp_path, monkeypatch):
    monkeypatch.setenv('RUTAVERDE_ENV', 'produccion')
    monkeypatch.setenv('SECRET_KEY', 'debil')
    with pytest.raises(RuntimeError, match='SECRET_KEY'):
        create_app(instance_dir=tmp_path / 'inst')


def test_una_sola_instancia_de_extensiones(app):
    """No se duplican conexiones: la app usa la única instancia de SQLAlchemy de app.extensions."""
    assert app.extensions['sqlalchemy'] is db
    assert set(app.extensions) >= {'sqlalchemy', 'migrate', 'csrf'}


# ------------------------------------------------------------------ errores

def test_jerarquia_de_errores():
    assert ReglaDesdeServicios is ReglaNegocioError  # compatibilidad con el código de la Fase 0
    for clase, codigo in ((ReglaNegocioError, 422), (RecursoNoEncontrado, 404), (PermisoDenegado, 403),
                          (ConflictoDatos, 409), (ServicioNoDisponible, 503)):
        error = clase()
        assert isinstance(error, ErrorAplicacion) and error.codigo_http == codigo
        assert str(error) == error.mensaje and error.mensaje  # mensaje por defecto legible
    error = ReglaNegocioError('Saldo insuficiente', saldo=5)
    assert str(error) == 'Saldo insuficiente' and error.detalle == {'saldo': 5}


@pytest.fixture
def app_con_rutas_de_error(app):
    bp = Blueprint('prueba_errores', __name__)

    @bp.route('/prueba/regla', methods=['GET', 'POST'])
    def regla():
        db.session.add(Cliente(tipo='particular', nombre='No debe guardarse'))
        raise ReglaNegocioError('Regla incumplida de prueba.')

    @bp.route('/prueba/no-encontrado')
    def no_encontrado():
        raise RecursoNoEncontrado('Ese registro no existe.')

    @bp.route('/prueba/integridad', methods=['POST'])
    def integridad():
        db.session.add_all([Cliente(tipo='particular', nombre='A', documento='DUP'),
                            Cliente(tipo='particular', nombre='B', documento='DUP')])
        db.session.flush()

    app.register_blueprint(bp)
    return app


def test_error_de_negocio_no_capturado_revierte_y_responde(app_con_rutas_de_error, admin):
    cliente = app_con_rutas_de_error.test_client()
    login(cliente)
    r = cliente.get('/prueba/regla')
    assert r.status_code == 422 and 'Regla incumplida de prueba.' in r.get_data(as_text=True)
    r = cliente.post('/prueba/regla', headers={'Referer': 'http://localhost/clientes/'})
    assert r.status_code == 302 and r.headers['Location'].endswith('/clientes/')
    assert Cliente.query.filter_by(nombre='No debe guardarse').count() == 0
    r = cliente.get('/prueba/no-encontrado')
    assert r.status_code == 404 and 'Ese registro no existe.' in r.get_data(as_text=True)


def test_conflicto_de_integridad_se_informa_sin_detalles_internos(app_con_rutas_de_error, admin):
    cliente = app_con_rutas_de_error.test_client()
    login(cliente)
    r = cliente.post('/prueba/integridad', follow_redirects=True)
    texto = r.get_data(as_text=True)
    assert 'UNIQUE' not in texto and 'IntegrityError' not in texto
    assert Cliente.query.filter_by(documento='DUP').count() == 0


def test_redireccion_tras_error_no_sale_del_sitio(app_con_rutas_de_error, admin):
    cliente = app_con_rutas_de_error.test_client()
    login(cliente)
    r = cliente.post('/prueba/regla', headers={'Referer': 'https://sitio-externo.example/robo'})
    assert r.status_code == 302 and 'sitio-externo' not in r.headers['Location']


# ------------------------------------------------------------------ contexto de operación

def test_contexto_sin_peticion_es_sistema(app):
    assert contexto_actual() is CONTEXTO_SISTEMA


def test_contexto_explicito_se_usa_en_la_auditoria(app):
    establecer_contexto(ContextoOperacion(origen='consola', usuario_nombre='consola'))
    with unidad_de_trabajo():
        registro = auditoria.registrar('prueba', 'sistema', None, 'Operación desde consola')
    assert registro.usuario_nombre == 'consola' and registro.usuario_id is None


def test_contexto_web_toma_usuario_e_ip(app, admin):
    with app.test_request_context('/', environ_base={'REMOTE_ADDR': '10.0.0.7'}):
        from flask_login import login_user
        login_user(admin)
        ctx = contexto_actual()
        assert (ctx.origen, ctx.usuario_id, ctx.usuario_nombre, ctx.ip) == ('web', admin.id, 'admin', '10.0.0.7')
        assert ctx.empresa_id is None and ctx.sucursal_id is None  # reservados para multiempresa


def test_comandos_de_consola_se_auditan_con_origen_consola(app):
    resultado = app.test_cli_runner().invoke(args=['rv', 'crear-admin', '--usuario', 'operador',
                                                   '--nombre', 'Operador Consola', '--password', 'Clave-segura-9'])
    assert resultado.exit_code == 0, resultado.output
    registro = Auditoria.query.filter_by(accion='crear', entidad_tipo='usuario').order_by(Auditoria.id.desc()).first()
    assert registro.usuario_nombre == 'consola'


def test_consola_rechaza_password_debil_sin_guardar(app):
    resultado = app.test_cli_runner().invoke(args=['rv', 'crear-admin', '--usuario', 'debil', '--nombre', 'X',
                                                   '--password', '123'])
    assert resultado.exit_code != 0 and 'contraseña' in resultado.output.lower()


# ------------------------------------------------------------------ unidad de trabajo

def test_unidad_de_trabajo_confirma(app):
    with unidad_de_trabajo():
        db.session.add(Cliente(tipo='particular', nombre='Confirmado'))
    db.session.remove()
    assert Cliente.query.filter_by(nombre='Confirmado').count() == 1


def test_unidad_de_trabajo_revierte_ante_error(app):
    with pytest.raises(ReglaNegocioError):
        with unidad_de_trabajo():
            db.session.add(Cliente(tipo='particular', nombre='Revertido'))
            db.session.flush()
            raise ReglaNegocioError('falla a mitad de la operación')
    assert Cliente.query.filter_by(nombre='Revertido').count() == 0
