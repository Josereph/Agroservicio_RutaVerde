# app/nucleo/transaccion.py
"""Unidad de trabajo: el límite transaccional de cada operación.

Regla: los servicios nunca hacen ``commit``; la capa que inicia la operación
(ruta web, comando de consola, API) la envuelve en ``unidad_de_trabajo`` para
que todo se confirme o se revierta junto.

    with unidad_de_trabajo():
        svc.asignar(servicio, vehiculo, conductor, usuario)
"""
from contextlib import contextmanager

from app.extensions import db


@contextmanager
def unidad_de_trabajo():
    try:
        yield db.session
        db.session.commit()
    except BaseException:
        db.session.rollback()
        raise
