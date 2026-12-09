"""Autenticación, instalación inicial, permisos en backend y CSRF."""
from app import create_app
from app.config import TestConfig
from app.models import Auditoria, Usuario
from tests.conftest import PASSWORD, crear_usuario, login


def test_sin_usuarios_redirige_a_instalacion(client):
    respuesta = client.get('/')
    assert respuesta.status_code == 302
    assert '/auth/instalacion' in respuesta.headers['Location']


def test_instalacion_crea_admin_y_se_bloquea(client, db):
    respuesta = client.post('/auth/instalacion', data={
        'empresa_nombre': 'Agro Prueba', 'nombre': 'Administrador', 'username': 'jefe',
        'password': PASSWORD, 'confirmar': PASSWORD})
    assert respuesta.status_code == 302
    usuario = Usuario.query.filter_by(username='jefe').one()
    assert usuario.rol.nombre == 'Administrador'
    assert usuario.password_hash != PASSWORD
    # Una vez instalado, la pantalla deja de existir.
    assert client.get('/auth/instalacion').status_code == 404


def test_instalacion_rechaza_password_debil(client):
    client.post('/auth/instalacion', data={'empresa_nombre': 'X', 'nombre': 'Y', 'username': 'jefe',
                                           'password': '12345678', 'confirmar': '12345678'})
    assert Usuario.query.count() == 0


def test_login_correcto_y_auditado(client, admin):
    assert login(client).status_code == 302
    assert client.get('/').status_code == 200
    assert Auditoria.query.filter_by(accion='login', usuario_id=admin.id).count() == 1


def test_bloqueo_tras_intentos_fallidos(client, admin):
    for _ in range(5):
        login(client, password='incorrecta')
    respuesta = login(client)  # contraseña correcta pero la cuenta está bloqueada
    assert respuesta.status_code == 200
    assert 'bloqueada' in respuesta.get_data(as_text=True)


def test_usuario_inactivo_no_entra(client, app):
    crear_usuario('inactivo', activo=False)
    respuesta = login(client, 'inactivo')
    assert respuesta.status_code == 200
    assert client.get('/').status_code == 302


def test_redireccion_externa_bloqueada(client, admin):
    respuesta = client.post('/auth/login?next=https://malicioso.example/', data={'username': 'admin', 'password': PASSWORD})
    assert respuesta.headers['Location'] in ('/', 'http://localhost/')


def test_cambio_de_password_obligatorio(client, app):
    crear_usuario('nuevo', rol='Operador logístico', debe_cambiar=True)
    login(client, 'nuevo')
    respuesta = client.get('/servicios/')
    assert '/auth/cambiar-password' in respuesta.headers['Location']
    client.post('/auth/cambiar-password', data={'actual': PASSWORD, 'nueva': 'Otra-clave-22', 'confirmar': 'Otra-clave-22'})
    assert client.get('/servicios/').status_code == 200


def test_permisos_validados_en_backend(client, app, datos):
    crear_usuario('lector', rol='Consulta')
    login(client, 'lector')
    assert client.get('/clientes/').status_code == 200
    # Sin permiso de edición: el servidor rechaza aunque se construya la petición a mano.
    assert client.get('/clientes/nuevo').status_code == 403
    assert client.post(f"/clientes/{datos['cliente'].id}/eliminar").status_code == 403
    assert client.get('/admin/usuarios').status_code == 403
    assert client.get('/finanzas/').status_code == 403
    assert client.get('/admin/respaldos').status_code == 403


def test_logout_solo_por_post(cliente_admin):
    assert cliente_admin.get('/auth/logout').status_code == 405
    assert cliente_admin.post('/auth/logout').status_code == 302
    assert cliente_admin.get('/').status_code == 302


def test_csrf_activo_fuera_de_pruebas(tmp_path):
    class ConCsrf(TestConfig):
        WTF_CSRF_ENABLED = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'c.db').as_posix()}"

    app = create_app(ConCsrf, instance_dir=tmp_path / 'inst')
    with app.app_context():
        from app.extensions import db
        db.create_all()
        respuesta = app.test_client().post('/auth/login', data={'username': 'x', 'password': 'y'})
        assert respuesta.status_code == 400  # sin token CSRF no se procesan credenciales
        respuesta = app.test_client().post('/auth/instalacion', data={'empresa_nombre': 'X'})
        assert respuesta.status_code == 400
        db.session.remove()
        db.engine.dispose()


def test_cabeceras_de_seguridad(client):
    respuesta = client.get('/auth/login')
    assert respuesta.headers['X-Content-Type-Options'] == 'nosniff'
    assert respuesta.headers['X-Frame-Options'] == 'SAMEORIGIN'
