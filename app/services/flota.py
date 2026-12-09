# app/services/flota.py
"""Reglas del dominio Flota: vehículos y conductores.

El estado operativo de un vehículo (en servicio, en mantenimiento) lo cambian
los servicios y el mantenimiento; aquí solo se permite fijar a mano los estados
«disponible» y «fuera de servicio».
"""
from app.extensions import db
from app.models import Conductor, Servicio, Vehiculo
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria

ESTADOS_MANUALES = {'disponible', 'fuera_de_servicio'}


# ------------------------------------------------------------------ vehículos

def _validar_unicidad_vehiculo(datos: dict, excluir_id=None):
    for campo, etiqueta in (('placa', 'placa'), ('codigo_unidad', 'código de unidad'), ('vin', 'VIN')):
        if not datos.get(campo):
            continue
        consulta = Vehiculo.query.filter(getattr(Vehiculo, campo) == datos[campo])
        if excluir_id:
            consulta = consulta.filter(Vehiculo.id != excluir_id)
        if consulta.first():
            raise ReglaNegocioError(f'Ya existe un vehículo con esa {etiqueta}.')


def estado_editable(vehiculo: Vehiculo) -> bool:
    return vehiculo.estado in ESTADOS_MANUALES


def crear_vehiculo(datos: dict, estado: str = 'disponible') -> Vehiculo:
    _validar_unicidad_vehiculo(datos)
    vehiculo = Vehiculo(**datos, estado=estado)
    db.session.add(vehiculo)
    db.session.flush()
    auditoria.registrar('crear', 'vehiculo', vehiculo.id, f'Vehículo {vehiculo.placa} registrado')
    return vehiculo


def actualizar_vehiculo(vehiculo: Vehiculo, datos: dict, estado: str | None = None) -> dict:
    en_curso = vehiculo.servicios.filter(Servicio.estado.in_(Servicio.ESTADOS_OCUPAN_RECURSOS)).count()
    if not datos.get('activo', vehiculo.activo) and vehiculo.activo and en_curso:
        raise ReglaNegocioError('El vehículo tiene servicios programados o en curso; reasígnalos antes de darlo '
                                'de baja.')
    if datos.get('km_actual', vehiculo.km_actual) < vehiculo.km_actual:
        raise ReglaNegocioError(f'El kilometraje no puede disminuir (actual: {vehiculo.km_actual:,} km).')
    _validar_unicidad_vehiculo(datos, vehiculo.id)
    datos = dict(datos)
    if estado and estado_editable(vehiculo):
        if estado not in ESTADOS_MANUALES:
            raise ReglaNegocioError('Ese estado lo asignan los servicios o el mantenimiento.')
        datos['estado'] = estado
    return auditoria.registrar_cambios(vehiculo, datos, 'vehiculo', f'Vehículo {vehiculo.placa} editado')


# ------------------------------------------------------------------ conductores

def crear_conductor(datos: dict) -> Conductor:
    if Conductor.query.filter_by(documento=datos['documento']).first():
        raise ReglaNegocioError('Ya existe un conductor con ese DUI.')
    conductor = Conductor(**datos)
    db.session.add(conductor)
    db.session.flush()
    auditoria.registrar('crear', 'conductor', conductor.id, f'Conductor {conductor.nombre} registrado')
    return conductor


def actualizar_conductor(conductor: Conductor, datos: dict) -> dict:
    if (datos.get('estado', conductor.estado) != 'activo'
            and conductor.servicios.filter(Servicio.estado.in_(Servicio.ESTADOS_OCUPAN_RECURSOS)).count()):
        raise ReglaNegocioError('El conductor tiene servicios programados o en curso; reasígnalos antes de cambiar '
                                'su estado.')
    if Conductor.query.filter(Conductor.documento == datos['documento'], Conductor.id != conductor.id).first():
        raise ReglaNegocioError('Ya existe otro conductor con ese DUI.')
    return auditoria.registrar_cambios(conductor, datos, 'conductor', f'Conductor {conductor.nombre} editado')
