# app/services/clientes.py
"""Reglas del dominio Clientes (CRM básico).

Los servicios no confirman la transacción: la ruta (o el comando) que los
invoca la delimita con ``app.nucleo.transaccion.unidad_de_trabajo``.
"""
from app.extensions import db
from app.models import Cliente, Municipio, Venta
from app.nucleo.errores import ReglaNegocioError
from app.services import archivos, auditoria
from app.utils import hoja

CAMPOS = ('tipo', 'nombre', 'documento', 'nrc', 'contacto_nombre', 'telefono', 'correo', 'direccion', 'notas',
          'activo', 'municipio_id')


def _validar_documento(documento, excluir_id=None):
    if not documento:
        return
    consulta = Cliente.query.filter(Cliente.documento == documento)
    if excluir_id:
        consulta = consulta.filter(Cliente.id != excluir_id)
    if db.session.query(consulta.exists()).scalar():
        raise ReglaNegocioError('Ya existe otro cliente con ese documento.' if excluir_id
                                else 'Ya existe un cliente con ese documento.')


def crear(datos: dict) -> Cliente:
    _validar_documento(datos.get('documento'))
    cliente = Cliente(**{c: datos[c] for c in CAMPOS if c in datos})
    db.session.add(cliente)
    db.session.flush()
    auditoria.registrar('crear', 'cliente', cliente.id, f'Cliente {cliente.nombre} creado')
    return cliente


def actualizar(cliente: Cliente, datos: dict) -> dict:
    _validar_documento(datos.get('documento'), cliente.id)
    return auditoria.registrar_cambios(cliente, {c: datos[c] for c in CAMPOS if c in datos}, 'cliente',
                                       f'Cliente {cliente.nombre} editado')


def tiene_historial(cliente: Cliente) -> bool:
    return bool(cliente.servicios.count() or cliente.ubicaciones or archivos.de_entidad('cliente', cliente.id)
                or db.session.query(Venta.query.filter_by(cliente_id=cliente.id).exists()).scalar())


def eliminar(cliente: Cliente) -> bool:
    """Elimina un cliente sin historial. Si tiene historial, lo desactiva. Devuelve True si se eliminó."""
    if tiene_historial(cliente):
        cliente.activo = False
        auditoria.registrar('desactivar', 'cliente', cliente.id, f'Cliente {cliente.nombre} desactivado')
        return False
    auditoria.registrar('eliminar', 'cliente', cliente.id, f'Cliente {cliente.nombre} eliminado',
                        detalle={c: getattr(cliente, c) for c in CAMPOS})
    db.session.delete(cliente)
    return True


# ------------------------------------------------------------------ importación desde CSV (H9)

COLUMNAS_IMPORTACION = ('nombre', 'tipo', 'documento', 'nrc', 'contacto', 'telefono', 'correo', 'direccion',
                        'municipio', 'departamento', 'notas')
_SINONIMOS = {'cliente': 'nombre', 'razon_social': 'nombre', 'dui': 'documento', 'nit': 'documento',
              'dui_nit': 'documento', 'contacto_nombre': 'contacto', 'persona_de_contacto': 'contacto',
              'celular': 'telefono', 'email': 'correo', 'e_mail': 'correo', 'correo_electronico': 'correo'}
PLANTILLA = [COLUMNAS_IMPORTACION,
             ('Cooperativa El Progreso', 'empresa', '0614-010190-101-1', '12345-6', 'Ana Gómez', '2222-3333',
              'compras@elprogreso.sv', 'Carretera a Sonsonate km 40', 'Izalco', 'Sonsonate', ''),
             ('Juan Pérez', 'particular', '', '', '', '7777-0000', '', 'Cantón Las Flores', '', '', 'Paga contado')]


def leer(contenido: bytes) -> list[dict]:
    return hoja.leer_csv(contenido, COLUMNAS_IMPORTACION, ('nombre',), _SINONIMOS)


def _municipio(fila: dict) -> int | None:
    nombre = hoja.clave(fila.get('municipio'))
    if not nombre:
        return None
    candidatos = [m for m in Municipio.query.filter_by(activo=True).all() if hoja.clave(m.nombre) == nombre]
    departamento = hoja.clave(fila.get('departamento'))
    if departamento:
        candidatos = [m for m in candidatos if hoja.clave(m.departamento.nombre) == departamento]
    if len(candidatos) != 1:
        raise ReglaNegocioError(f'municipio {fila["municipio"]!r} ' +
                                ('desconocido' if not candidatos else 'repetido: indica el departamento'))
    return candidatos[0].id


def importar(filas: list[dict]) -> dict:
    """Crea los clientes nuevos; los que ya existen (mismo documento o, sin documento, mismo nombre) se omiten.

    Devuelve contadores y errores ``[(fila, mensaje)]``; no confirma la transacción.
    """
    resultado = {'nuevos': 0, 'existentes': 0, 'errores': []}
    vistos = set()
    for fila in filas:
        try:
            nombre = (fila.get('nombre') or '').strip()
            if not nombre:
                raise ReglaNegocioError('falta el nombre')
            documento = (fila.get('documento') or '').strip() or None
            llave = documento or nombre.lower()
            if llave in vistos:
                raise ReglaNegocioError('cliente repetido en el archivo')
            vistos.add(llave)
            existente = (Cliente.query.filter_by(documento=documento).first() if documento else
                         Cliente.query.filter(Cliente.nombre.ilike(nombre), Cliente.documento.is_(None)).first())
            if existente is not None:
                resultado['existentes'] += 1
                continue
            tipo = hoja.clave(fila.get('tipo')) or 'particular'
            if tipo not in Cliente.TIPOS:
                raise ReglaNegocioError(f'tipo {fila.get("tipo")!r}: usa «particular» o «empresa»')
            correo = (fila.get('correo') or '').strip() or None
            if correo and '@' not in correo:
                raise ReglaNegocioError(f'correo no válido: {correo!r}')
            crear({'nombre': nombre[:150], 'tipo': tipo, 'documento': documento,
                   'nrc': (fila.get('nrc') or '').strip()[:30] or None,
                   'contacto_nombre': (fila.get('contacto') or '').strip()[:120] or None,
                   'telefono': (fila.get('telefono') or '').strip()[:30] or None, 'correo': correo,
                   'direccion': (fila.get('direccion') or '').strip()[:255] or None,
                   'municipio_id': _municipio(fila), 'notas': (fila.get('notas') or '').strip() or None})
            resultado['nuevos'] += 1
        except ReglaNegocioError as exc:
            resultado['errores'].append((fila['_fila'], str(exc)))
    return resultado


def plantilla_csv() -> str:
    return hoja.escribir_csv(PLANTILLA)
