# app/services/inicializacion.py
"""Datos iniciales idempotentes: roles, parámetros y catálogos.

Los catálogos provienen del script MySQL original del proyecto
("Base de datos.txt"). Se insertan solo si no existen; nunca se modifican ni
se borran registros que el usuario haya cambiado. No se crean datos de
demostración (clientes, vehículos, servicios) ni usuarios: el administrador
inicial se crea desde la pantalla de instalación.
"""
from app.extensions import db
from app.models import Departamento, Municipio, NivelFragilidad, Rol, TipoServicio, TipoVehiculo
from app.nucleo.errores import ReglaNegocioError
from app.permisos import PERMISOS, ROLES_PREDETERMINADOS
from app.services import configuracion, empresa, sincronizacion, unidades

DEPARTAMENTOS = {
    1: 'Ahuachapán', 2: 'Santa Ana', 3: 'Sonsonate', 4: 'Chalatenango', 5: 'Cuscatlán',
    6: 'La Libertad', 7: 'San Salvador', 8: 'La Paz', 9: 'Cabañas', 10: 'San Vicente',
    11: 'Usulután', 12: 'San Miguel', 13: 'Morazán', 14: 'La Unión',
}

MUNICIPIOS = {
    1: ['Ahuachapán', 'Jujutla', 'Atiquizaya', 'Concepción de Ataco', 'Tacuba'],
    2: ['Santa Ana', 'Chalchuapa', 'Metapán', 'Coatepeque', 'El Congo'],
    3: ['Sonsonate', 'Acajutla', 'Izalco', 'Nahuizalco', 'Sonzacate'],
    4: ['Chalatenango', 'Nueva Concepción', 'La Palma', 'Tejutla', 'El Paraíso'],
    5: ['Cojutepeque', 'Suchitoto', 'San Pedro Perulapán'],
    6: ['Santa Tecla', 'Antiguo Cuscatlán', 'Colón', 'Quezaltepeque', 'La Libertad', 'Zaragoza'],
    7: ['San Salvador', 'Soyapango', 'Mejicanos', 'Apopa', 'Ilopango', 'Delgado'],
    8: ['Zacatecoluca', 'Olocuilta', 'San Luis Talpa', 'Santiago Nonualco'],
    9: ['Sensuntepeque', 'Ilobasco', 'Victoria'],
    10: ['San Vicente', 'Apastepeque', 'Tecoluca'],
    11: ['Usulután', 'Jiquilisco', 'Santiago de María', 'Jucuapa'],
    12: ['San Miguel', 'Chinameca', 'Ciudad Barrios', 'El Tránsito'],
    13: ['San Francisco Gotera', 'Corinto', 'Jocoro', 'Perquín'],
    14: ['La Unión', 'Santa Rosa de Lima', 'Conchagua', 'Pasaquina'],
}

TIPOS_VEHICULO = [
    ('Camión', 'Camión rígido de carga'),
    ('Rastra', 'Tráiler o rastra para carga pesada'),
    ('Pick-up', 'Vehículo liviano de carga'),
    ('Tractomula', 'Cabezal + remolque articulado'),
]

TIPOS_SERVICIO = ['Entrega', 'Retiro']

FRAGILIDADES = [
    ('Muy alta', 'Productos químicos líquidos sensibles (ciertos herbicidas, concentrados biológicos). '
                 'Requiere manipulación vertical, embalaje antichoque y aislamiento de temperatura.'),
    ('Alta', 'Equipos de precisión y electrónicos (sensores, GPS agrícola). Requiere embalaje original, '
             'protección contra humedad y vibración mínima.'),
    ('Media', 'Semillas especializadas en sacos, sacos de sustrato o pequeños bidones de agroquímicos '
              'líquidos. Manipulación cuidadosa, apilamiento limitado y protección contra perforación.'),
    ('Baja', 'Fertilizantes granulados en sacos grandes, rollos de malla, herramientas manuales. Toleran '
             'mayor vibración, apilamiento moderado y manipulación estándar.'),
    ('Nula', 'Insumos pesados y sólidos (postes de cercado, bloques de sales minerales, maquinaria robusta). '
             'Toleran condiciones severas y apilamiento intenso.'),
]


def inicializar_datos():
    """Crea lo que falte (sin commit). Idempotente: seguro de ejecutar en cada arranque."""
    for nombre, (descripcion, permisos) in ROLES_PREDETERMINADOS.items():
        rol = Rol.query.filter_by(nombre=nombre).first()
        if rol is None:
            rol = Rol(nombre=nombre, descripcion=descripcion, es_sistema=True)
            rol.permisos = permisos
            db.session.add(rol)
        elif nombre == 'Administrador':
            # El administrador conserva siempre todos los permisos, incluidos los nuevos.
            rol.permisos = set(PERMISOS)

    configuracion.asegurar_predeterminados()
    unidades.asegurar_catalogo()
    sincronizacion.instalacion_actual()

    if Departamento.query.count() == 0:
        for id_dep, nombre in DEPARTAMENTOS.items():
            db.session.add(Departamento(id=id_dep, nombre=nombre))
            for i, muni in enumerate(MUNICIPIOS[id_dep], start=1):
                db.session.add(Municipio(id=id_dep * 100 + i, departamento_id=id_dep, nombre=muni))

    if TipoVehiculo.query.count() == 0:
        db.session.add_all(TipoVehiculo(nombre=n, descripcion=d) for n, d in TIPOS_VEHICULO)
    if TipoServicio.query.count() == 0:
        db.session.add_all(TipoServicio(nombre=n) for n in TIPOS_SERVICIO)
    if NivelFragilidad.query.count() == 0:
        db.session.add_all(NivelFragilidad(nombre=n, descripcion=d, orden=i)
                           for i, (n, d) in enumerate(FRAGILIDADES))
    db.session.flush()
    empresa.asegurar_estructura()


def instalar(empresa_nombre: str, username: str, nombre: str, password: str):
    """Instalación inicial: catálogos, primer administrador y nombre de la empresa (sin commit)."""
    from app.services import auditoria, usuarios
    if usuarios.hay_usuarios():
        raise ReglaNegocioError('El sistema ya está instalado.')
    inicializar_datos()
    rol = Rol.query.filter_by(nombre='Administrador').one()
    admin = usuarios.crear({'username': username, 'nombre': nombre, 'rol_id': rol.id,
                            'debe_cambiar_password': False}, password, actor=None)
    nombre_empresa = (empresa_nombre or '').strip()
    configuracion.guardar({'empresa_nombre': nombre_empresa})
    if nombre_empresa:
        empresa.empresa_actual().nombre_comercial = nombre_empresa
    auditoria.registrar('instalacion', 'sistema', None, 'Instalación inicial completada', usuario=admin)
    return admin
