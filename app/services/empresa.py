"""Estructura empresarial: la empresa de esta instalación, sucursales, bodegas y puntos de venta.

Una instalación atiende a una empresa (ADR-0016). ``asegurar_estructura`` crea
la estructura mínima (empresa, casa matriz, bodega principal y una caja) para
que el sistema sea utilizable desde la instalación inicial.
"""
from sqlalchemy import update

from app.extensions import db
from app.models import Bodega, Empresa, PuntoVenta, Sucursal
from app.nucleo.errores import RecursoNoEncontrado, ReglaNegocioError
from app.services import auditoria, configuracion

CAMPOS_EMPRESA = ('nombre_comercial', 'razon_social', 'nit', 'nrc', 'actividad_codigo', 'actividad_descripcion',
                  'municipio_id', 'direccion', 'telefono', 'correo')
CAMPOS_SUCURSAL = ('nombre', 'tipo', 'codigo_establecimiento', 'municipio_id', 'direccion', 'telefono', 'activo')
CAMPOS_BODEGA = ('nombre', 'activo')
CAMPOS_PUNTO_VENTA = ('nombre', 'bodega_id', 'codigo_hacienda', 'prefijo', 'activo')

# Parámetros de configuración que reflejan los datos de la empresa (encabezados, reportes, tickets).
_SINCRONIZADOS = {'nombre_comercial': 'empresa_nombre', 'telefono': 'empresa_telefono',
                  'correo': 'empresa_correo', 'direccion': 'empresa_direccion'}


def empresa_actual() -> Empresa:
    empresa = Empresa.query.filter_by(activo=True).order_by(Empresa.id).first()
    if empresa is None:
        raise RecursoNoEncontrado('La empresa no está configurada.')
    return empresa


def asegurar_estructura() -> Empresa:
    """Crea la estructura mínima si no existe (idempotente, sin commit)."""
    empresa = Empresa.query.order_by(Empresa.id).first()
    if empresa is None:
        empresa = Empresa(nombre_comercial=configuracion.obtener('empresa_nombre') or 'Mi agroservicio',
                          telefono=configuracion.obtener('empresa_telefono') or None,
                          correo=configuracion.obtener('empresa_correo') or None,
                          direccion=configuracion.obtener('empresa_direccion') or None)
        db.session.add(empresa)
        db.session.flush()
    sucursal = Sucursal.query.filter_by(empresa_id=empresa.id).order_by(Sucursal.id).first()
    if sucursal is None:
        sucursal = Sucursal(empresa=empresa, nombre='Casa matriz', tipo='casa_matriz', direccion=empresa.direccion)
        db.session.add(sucursal)
        db.session.flush()
    bodega = Bodega.query.filter_by(sucursal_id=sucursal.id).order_by(Bodega.id).first()
    if bodega is None:
        bodega = Bodega(sucursal=sucursal, nombre='Bodega principal')
        db.session.add(bodega)
        db.session.flush()
    if not PuntoVenta.query.filter_by(sucursal_id=sucursal.id).count():
        db.session.add(PuntoVenta(sucursal=sucursal, bodega=bodega, nombre='Caja 1', prefijo='C1'))
        db.session.flush()
    return empresa


# ------------------------------------------------------------------ empresa

def actualizar_empresa(datos: dict) -> dict:
    empresa = empresa_actual()
    if not (datos.get('nombre_comercial') or '').strip():
        raise ReglaNegocioError('Indica el nombre comercial.')
    nit = datos.get('nit')
    if nit and Empresa.query.filter(Empresa.nit == nit, Empresa.id != empresa.id).count():
        raise ReglaNegocioError('Ya existe otra empresa con ese NIT.')
    cambios = auditoria.registrar_cambios(empresa, {c: datos[c] for c in CAMPOS_EMPRESA if c in datos},
                                          'empresa', f'Datos de la empresa {empresa.nombre_comercial} editados')
    configuracion.guardar({clave: getattr(empresa, campo) or '' for campo, clave in _SINCRONIZADOS.items()})
    return cambios


# ------------------------------------------------------------------ sucursales

def guardar_sucursal(datos: dict, sucursal: Sucursal | None = None) -> Sucursal:
    empresa = empresa_actual()
    nombre = (datos.get('nombre') or '').strip()
    if not nombre:
        raise ReglaNegocioError('Indica el nombre de la sucursal.')
    repetida = Sucursal.query.filter(Sucursal.empresa_id == empresa.id, Sucursal.nombre == nombre)
    if sucursal is not None:
        repetida = repetida.filter(Sucursal.id != sucursal.id)
    if repetida.count():
        raise ReglaNegocioError('Ya existe una sucursal con ese nombre.')
    valores = {c: datos[c] for c in CAMPOS_SUCURSAL if c in datos}
    valores['nombre'] = nombre
    if sucursal is None:
        sucursal = Sucursal(empresa=empresa, **valores)
        db.session.add(sucursal)
        db.session.flush()
        db.session.add(Bodega(sucursal=sucursal, nombre='Bodega principal'))
        auditoria.registrar('crear', 'sucursal', sucursal.id, f'Sucursal {sucursal.nombre} creada')
        return sucursal
    if valores.get('activo') is False and _es_ultima_activa(sucursal):
        raise ReglaNegocioError('Debe quedar al menos una sucursal activa.')
    auditoria.registrar_cambios(sucursal, valores, 'sucursal', f'Sucursal {sucursal.nombre} editada')
    return sucursal


def _es_ultima_activa(sucursal: Sucursal) -> bool:
    return not Sucursal.query.filter(Sucursal.empresa_id == sucursal.empresa_id, Sucursal.activo.is_(True),
                                     Sucursal.id != sucursal.id).count()


# ------------------------------------------------------------------ bodegas

def guardar_bodega(sucursal: Sucursal, datos: dict, bodega: Bodega | None = None) -> Bodega:
    nombre = (datos.get('nombre') or '').strip()
    if not nombre:
        raise ReglaNegocioError('Indica el nombre de la bodega.')
    repetida = Bodega.query.filter(Bodega.sucursal_id == sucursal.id, Bodega.nombre == nombre)
    if bodega is not None:
        repetida = repetida.filter(Bodega.id != bodega.id)
    if repetida.count():
        raise ReglaNegocioError('Ya existe una bodega con ese nombre en la sucursal.')
    if bodega is None:
        bodega = Bodega(sucursal=sucursal, nombre=nombre, activo=datos.get('activo', True))
        db.session.add(bodega)
        db.session.flush()
        auditoria.registrar('crear', 'bodega', bodega.id, f'Bodega {nombre} creada en {sucursal.nombre}')
        return bodega
    if datos.get('activo') is False and PuntoVenta.query.filter_by(bodega_id=bodega.id, activo=True).count():
        raise ReglaNegocioError('Una caja activa descuenta de esta bodega: asígnale otra antes de desactivarla.')
    auditoria.registrar_cambios(bodega, {'nombre': nombre, 'activo': datos.get('activo', bodega.activo)},
                                'bodega', f'Bodega {bodega.nombre} editada')
    return bodega


# ------------------------------------------------------------------ puntos de venta

def guardar_punto_venta(sucursal: Sucursal, datos: dict, punto: PuntoVenta | None = None) -> PuntoVenta:
    nombre = (datos.get('nombre') or '').strip()
    prefijo = (datos.get('prefijo') or '').strip().upper()
    if not nombre or not prefijo:
        raise ReglaNegocioError('Indica el nombre y el prefijo de la caja.')
    bodega = db.session.get(Bodega, datos.get('bodega_id') or 0)
    if bodega is None or bodega.sucursal_id != sucursal.id or not bodega.activo:
        raise ReglaNegocioError('Elige una bodega activa de la misma sucursal.')
    repetido = PuntoVenta.query.filter(PuntoVenta.sucursal_id == sucursal.id, PuntoVenta.nombre == nombre)
    mismo_prefijo = PuntoVenta.query.join(Sucursal).filter(Sucursal.empresa_id == sucursal.empresa_id,
                                                           PuntoVenta.prefijo == prefijo)
    if punto is not None:
        repetido = repetido.filter(PuntoVenta.id != punto.id)
        mismo_prefijo = mismo_prefijo.filter(PuntoVenta.id != punto.id)
    if repetido.count():
        raise ReglaNegocioError('Ya existe una caja con ese nombre en la sucursal.')
    if mismo_prefijo.count():
        raise ReglaNegocioError('Otra caja ya usa ese prefijo: los números de venta se repetirían.')
    valores = {'nombre': nombre, 'prefijo': prefijo, 'bodega_id': bodega.id,
               'codigo_hacienda': (datos.get('codigo_hacienda') or '').strip() or None,
               'activo': datos.get('activo', True)}
    if punto is None:
        punto = PuntoVenta(sucursal=sucursal, **valores)
        db.session.add(punto)
        db.session.flush()
        auditoria.registrar('crear', 'punto_venta', punto.id, f'Caja {nombre} creada en {sucursal.nombre}')
        return punto
    auditoria.registrar_cambios(punto, valores, 'punto_venta', f'Caja {punto.nombre} editada')
    return punto


def siguiente_numero(punto: PuntoVenta) -> int:
    """Reserva el siguiente correlativo de la caja dentro de la transacción en curso.

    El incremento se hace en SQL para que dos ventas simultáneas en la misma caja
    nunca obtengan el mismo número; si la transacción se revierte, el número no se consume.
    """
    tabla = PuntoVenta.__table__
    db.session.flush()
    db.session.execute(update(tabla).where(tabla.c.id == punto.id)
                       .values(ultimo_numero=tabla.c.ultimo_numero + 1))
    numero = db.session.execute(db.select(tabla.c.ultimo_numero).where(tabla.c.id == punto.id)).scalar_one()
    db.session.refresh(punto, ['ultimo_numero'])
    return numero
