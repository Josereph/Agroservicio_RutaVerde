# app/services/configuracion.py
"""Parámetros generales del sistema (tabla clave/valor) con caché por petición."""
from flask import g, has_app_context

from app.extensions import db
from app.models import Configuracion
from app.nucleo.errores import ReglaNegocioError

# clave: (valor predeterminado, etiqueta, tipo)
PARAMETROS = {
    'empresa_nombre': ('Agroservicio Ruta Verde', 'Nombre de la empresa', 'texto'),
    'empresa_telefono': ('', 'Teléfono de contacto', 'texto'),
    'empresa_correo': ('', 'Correo de contacto', 'texto'),
    'empresa_direccion': ('', 'Dirección', 'texto'),
    'empresa_logo': ('', 'Logotipo (archivo)', 'oculto'),
    'moneda': ('USD', 'Moneda de operación (código ISO)', 'texto'),
    'simbolo_moneda': ('$', 'Símbolo de moneda', 'texto'),
    'formato_fecha': ('%d/%m/%Y', 'Formato de fecha', 'formato_fecha'),
    'registros_por_pagina': ('20', 'Registros por página en listados', 'entero'),
    'prefijo_servicio': ('RV', 'Prefijo del código de servicio', 'texto'),
    'alerta_dias_licencia': ('30', 'Días de anticipación: vencimiento de licencias', 'entero'),
    'alerta_dias_documentos': ('30', 'Días de anticipación: seguro y circulación de vehículos', 'entero'),
    'alerta_dias_mantenimiento': ('7', 'Días de anticipación: mantenimiento por fecha', 'entero'),
    'alerta_km_mantenimiento': ('500', 'Kilómetros de anticipación: mantenimiento por kilometraje', 'entero'),
    'alerta_horas_entrega': ('24', 'Horas de anticipación: entregas próximas', 'entero'),
    'alerta_horas_sin_asignar': ('48', 'Horas de anticipación: servicios sin asignar', 'entero'),
    'alerta_dias_incidencia': ('3', 'Días para alertar una incidencia sin resolver', 'entero'),
    'ticket_pie': ('¡Gracias por su compra!', 'Mensaje al pie del ticket y del comprobante de venta', 'texto'),
    'respaldo_automatico': ('1', 'Copia de seguridad automática diaria', 'booleano'),
    'respaldos_automaticos_conservar': ('30', 'Copias automáticas a conservar (0 = todas)', 'entero'),
}

FORMATOS_FECHA = {'%d/%m/%Y': 'dd/mm/aaaa', '%Y-%m-%d': 'aaaa-mm-dd', '%m/%d/%Y': 'mm/dd/aaaa'}


def _cache():
    if not has_app_context():
        return None
    if '_config_cache' not in g:
        g._config_cache = {c.clave: c.valor for c in Configuracion.query.all()}
    return g._config_cache


def obtener(clave: str) -> str:
    cache = _cache()
    if cache is not None and clave in cache and cache[clave] is not None:
        return cache[clave]
    return PARAMETROS[clave][0]


def obtener_int(clave: str) -> int:
    try:
        return int(obtener(clave))
    except (TypeError, ValueError):
        return int(PARAMETROS[clave][0])


def obtener_bool(clave: str) -> bool:
    return str(obtener(clave)) in {'1', 'true', 'True', 'si'}


def guardar(valores: dict):
    """Guarda los valores indicados (sin commit) e invalida la caché."""
    for clave, valor in valores.items():
        if clave not in PARAMETROS:
            raise KeyError(clave)
        registro = db.session.get(Configuracion, clave)
        if registro is None:
            registro = Configuracion(clave=clave)
            db.session.add(registro)
        registro.valor = '' if valor is None else str(valor)
    g.pop('_config_cache', None)


OBLIGATORIOS = {'empresa_nombre', 'moneda', 'simbolo_moneda', 'prefijo_servicio'}


def validar(entrada: dict) -> dict:
    """Valida los parámetros editables recibidos (``entrada.get(clave)``) y devuelve los valores normalizados.

    Los booleanos ausentes se interpretan como «no». Si hay errores se lanza
    ``ReglaNegocioError`` con la lista completa en ``detalle['errores']``.
    """
    valores, errores = {}, []
    for clave, (_, etiqueta, tipo) in PARAMETROS.items():
        if tipo == 'oculto':
            continue
        valor = (entrada.get(clave) or '').strip()
        if tipo == 'entero' and not valor.isdigit():
            errores.append(f'{etiqueta}: debe ser un número entero no negativo.')
            continue
        if tipo == 'booleano':
            valor = '1' if entrada.get(clave) else '0'
        elif tipo == 'formato_fecha' and valor not in FORMATOS_FECHA:
            errores.append(f'{etiqueta}: formato no válido.')
            continue
        elif clave in OBLIGATORIOS and not valor:
            errores.append(f'{etiqueta}: es obligatorio.')
            continue
        valores[clave] = valor[:200]
    if errores:
        raise ReglaNegocioError('La configuración tiene errores.', errores=errores)
    return valores


def actualizar(entrada: dict) -> dict:
    """Valida, guarda y audita los parámetros editables. Devuelve {clave: [antes, después]}."""
    from app.services import auditoria
    valores = validar(entrada)
    antes = {k: obtener(k) for k in valores}
    guardar(valores)
    cambios = {k: [antes[k], v] for k, v in valores.items() if antes[k] != v}
    if cambios:
        auditoria.registrar('editar', 'configuracion', None, 'Configuración general modificada', detalle=cambios)
    return cambios


def asegurar_predeterminados():
    existentes = {c.clave for c in Configuracion.query.all()}
    for clave, (valor, _, _) in PARAMETROS.items():
        if clave not in existentes:
            db.session.add(Configuracion(clave=clave, valor=valor))
