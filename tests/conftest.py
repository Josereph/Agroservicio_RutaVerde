"""Fixtures comunes. Cada prueba usa una carpeta instance y una base SQLite propias."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db as _db
from app.models import (Cliente, Conductor, Municipio, Rol, Servicio, TipoServicio, TipoVehiculo, Ubicacion,
                        Usuario, Vehiculo)
from app.services.inicializacion import inicializar_datos

PASSWORD = 'Clave-segura-1'


@pytest.fixture
def app(tmp_path):
    class Config(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'prueba.db').as_posix()}"

    aplicacion = create_app(Config, instance_dir=tmp_path / 'instance')
    with aplicacion.app_context():
        _db.create_all()
        inicializar_datos()
        _db.session.commit()
        yield aplicacion
        _db.session.remove()
        _db.engine.dispose()


@pytest.fixture
def db(app):
    return _db


def crear_usuario(username='admin', rol='Administrador', debe_cambiar=False, activo=True) -> Usuario:
    usuario = Usuario(username=username, nombre=username.title(), rol=Rol.query.filter_by(nombre=rol).one(),
                      debe_cambiar_password=debe_cambiar, activo=activo)
    usuario.set_password(PASSWORD)
    _db.session.add(usuario)
    _db.session.commit()
    return usuario


@pytest.fixture
def admin(app):
    return crear_usuario()


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username='admin', password=PASSWORD):
    return client.post('/auth/login', data={'username': username, 'password': password})


@pytest.fixture
def cliente_admin(client, admin):
    respuesta = login(client)
    assert respuesta.status_code == 302
    return client


@pytest.fixture
def datos(app, admin):
    """Datos operativos mínimos y realistas para probar flujos."""
    muni = _db.session.get(Municipio, 101)
    cliente = Cliente(tipo='empresa', nombre='Cooperativa El Progreso', documento='0614-010190-101-1')
    origen = Ubicacion(nombre='Bodega central', municipio=muni, direccion='Km 5 carretera a Santa Ana')
    destino = Ubicacion(nombre='Finca La Esperanza', municipio=_db.session.get(Municipio, 201),
                        direccion='Cantón El Tablón', cliente=cliente)
    tipo_camion = TipoVehiculo.query.filter_by(nombre='Camión').one()
    tipo_camion.licencia_requerida = 'Pesada'
    vehiculo = Vehiculo(codigo_unidad='U-01', placa='C123456', tipo=tipo_camion, capacidad_kg=Decimal('5000'))
    conductor = Conductor(nombre='Juan Pérez', documento='01234567-8', licencia_categoria='Pesada',
                          licencia_vencimiento=date.today() + timedelta(days=365))
    conductor_liviana = Conductor(nombre='Ana López', documento='07654321-0', licencia_categoria='Liviana',
                                  licencia_vencimiento=date.today() + timedelta(days=365))
    _db.session.add_all([cliente, origen, destino, vehiculo, conductor, conductor_liviana])
    _db.session.commit()
    return {'cliente': cliente, 'origen': origen, 'destino': destino, 'vehiculo': vehiculo,
            'conductor': conductor, 'conductor_liviana': conductor_liviana, 'admin': admin,
            'tipo_servicio': TipoServicio.query.first()}


def datos_servicio(d, **extra) -> dict:
    inicio = datetime.now().replace(microsecond=0, second=0) + timedelta(days=1)
    base = {'cliente_id': d['cliente'].id, 'tipo_servicio_id': d['tipo_servicio'].id, 'prioridad': 'normal',
            'origen_id': d['origen'].id, 'destino_id': d['destino'].id, 'descripcion_carga': '40 sacos de fertilizante',
            'peso_kg': Decimal('2000'), 'volumen_m3': None, 'unidades': 40, 'precio_acordado': Decimal('150.00'),
            'observaciones': None, 'fecha_programada_inicio': inicio,
            'fecha_programada_fin': inicio + timedelta(hours=4)}
    base.update(extra)
    return base


@pytest.fixture
def servicio(datos) -> Servicio:
    from app.services import servicios as svc
    s = svc.crear(datos_servicio(datos), datos['admin'])
    _db.session.commit()
    return s
