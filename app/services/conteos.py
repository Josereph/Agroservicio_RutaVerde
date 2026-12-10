"""Conteo físico de inventario.

1. **Iniciar**: se elige la bodega (y, si se quiere, una categoría). El sistema guarda lo que tiene registrado de
   cada producto y lote en ese momento (``sistema``) y genera la hoja de conteo.
2. **Capturar**: se escribe lo contado. Se puede guardar a medias y seguir después.
3. **Aplicar**: cada diferencia (contado − sistema al iniciar) se suma a la existencia **actual** con un ajuste
   de entrada o de salida (documento ``conteo``). Así, lo que se vendió o compró mientras se contaba no se pierde.

Las cantidades están en la unidad base del producto. Ninguna función confirma la transacción.
"""
from decimal import Decimal

from sqlalchemy import func

from app.extensions import db
from app.models import Bodega, CategoriaProducto, ConteoFisico, ConteoLinea, Existencia, Producto
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria, existencias
from app.utils.fechas import ahora
from app.utils.tipos import a_decimal

CERO = Decimal('0')


def abierto_en(bodega: Bodega) -> ConteoFisico | None:
    return ConteoFisico.query.filter_by(bodega_id=bodega.id, estado='abierto').first()


def iniciar(bodega: Bodega | None, categoria: CategoriaProducto | None, descripcion: str, usuario) -> ConteoFisico:
    if bodega is None or not bodega.activo:
        raise ReglaNegocioError('Elige una bodega activa.')
    previo = abierto_en(bodega)
    if previo is not None:
        raise ReglaNegocioError(f'La bodega {bodega.nombre} ya tiene el conteo {previo.codigo} en curso: '
                                'aplícalo o cancélalo antes de iniciar otro.')
    descripcion = (descripcion or '').strip() or (f'Conteo de {categoria.nombre}' if categoria
                                                  else f'Conteo general de {bodega.nombre}')
    numero = (db.session.query(func.max(ConteoFisico.numero)).scalar() or 0) + 1
    conteo = ConteoFisico(numero=numero, bodega=bodega, categoria=categoria, descripcion=descripcion[:150],
                          usuario_id=usuario.id)
    productos = Producto.query.filter(Producto.activo.is_(True))
    if categoria is not None:
        productos = productos.filter(Producto.categoria_id == categoria.id)
    saldos = {}
    for fila in Existencia.query.filter_by(bodega_id=bodega.id).all():
        saldos.setdefault(fila.producto_id, []).append(fila)
    for producto in productos.order_by(Producto.nombre).all():
        filas = saldos.get(producto.id, [])
        if producto.controla_lote:
            # Solo los lotes con existencia: un lote nuevo encontrado al contar entra como compra o ajuste.
            for fila in sorted((f for f in filas if f.lote_id and f.cantidad > 0),
                               key=lambda f: (f.lote.vencimiento is None, f.lote.vencimiento, f.lote_id)):
                conteo.lineas.append(ConteoLinea(producto=producto, lote=fila.lote, sistema=fila.cantidad))
        else:
            sin_lote = next((f for f in filas if f.lote_id is None), None)
            conteo.lineas.append(ConteoLinea(producto=producto, sistema=sin_lote.cantidad if sin_lote else CERO))
    if not conteo.lineas:
        raise ReglaNegocioError('No hay productos para contar con esos filtros.')
    db.session.add(conteo)
    db.session.flush()
    auditoria.registrar('crear', 'conteo_fisico', conteo.id,
                        f'Conteo {conteo.codigo} iniciado en {bodega.nombre}: {len(conteo.lineas)} línea(s). '
                        f'{conteo.descripcion}')
    return conteo


def _abierto(conteo: ConteoFisico):
    if not conteo.abierto:
        raise ReglaNegocioError(f'El conteo {conteo.codigo} ya está {conteo.ESTADOS[conteo.estado].lower()}.')


def capturar(conteo: ConteoFisico, valores: dict[int, str | None]) -> int:
    """Guarda lo contado (``{linea_id: texto}``; vacío = sin contar). Devuelve cuántas líneas cambiaron."""
    _abierto(conteo)
    cambios = 0
    for linea in conteo.lineas:
        if linea.id not in valores:
            continue
        texto = (valores[linea.id] or '').strip().replace(',', '')
        try:
            contada = a_decimal(texto, 3) if texto else None
        except ValueError as exc:
            raise ReglaNegocioError(f'{linea.producto.nombre}: «{texto}» no es una cantidad válida.') from exc
        if contada is not None and contada < 0:
            raise ReglaNegocioError(f'{linea.producto.nombre}: la cantidad contada no puede ser negativa.')
        if contada != linea.contada:
            linea.contada = contada
            cambios += 1
    if cambios:
        conteo.actualizado_en = ahora()
    db.session.flush()
    return cambios


def aplicar(conteo: ConteoFisico, usuario, incluir_no_contadas: bool = False) -> list[ConteoLinea]:
    """Ajusta el inventario por las diferencias. Las líneas sin contar exigen confirmación y quedan como están."""
    _abierto(conteo)
    faltan = len(conteo.lineas) - conteo.contadas
    if faltan and not incluir_no_contadas:
        raise ReglaNegocioError(f'Faltan {faltan} línea(s) por contar. Cuéntalas o confirma que se dejan como están.')
    motivo = f'Conteo físico {conteo.codigo}'
    ajustadas = []
    for linea in conteo.lineas:
        diferencia = linea.diferencia
        if not diferencia:
            continue
        try:
            existencias.ajustar_diferencia(linea.producto, conteo.bodega, diferencia, motivo, usuario, linea.lote,
                                           None, ('conteo', conteo.id))
        except ReglaNegocioError as exc:
            raise ReglaNegocioError(f'{linea.producto.nombre}: no se puede restar {abs(diferencia):f} '
                                    f'{linea.producto.unidad_base.codigo} ({exc})') from exc
        linea.ajuste = diferencia
        ajustadas.append(linea)
    conteo.estado = 'aplicado'
    conteo.cerrado_en = ahora()
    conteo.cerrado_por_id = usuario.id
    db.session.flush()
    auditoria.registrar('aplicar', 'conteo_fisico', conteo.id,
                        f'Conteo {conteo.codigo} aplicado en {conteo.bodega.nombre}: {len(ajustadas)} ajuste(s), '
                        f'valor neto {valor_diferencias(conteo):f}' + (f', {faltan} línea(s) sin contar' if faltan
                                                                        else ''))
    return ajustadas


def cancelar(conteo: ConteoFisico, motivo: str, usuario) -> ConteoFisico:
    _abierto(conteo)
    motivo = (motivo or '').strip()
    if not motivo:
        raise ReglaNegocioError('Indica por qué se cancela el conteo.')
    conteo.estado = 'cancelado'
    conteo.cerrado_en = ahora()
    conteo.cerrado_por_id = usuario.id
    conteo.observaciones = ((conteo.observaciones or '') + f'\nCancelado: {motivo}').strip()
    db.session.flush()
    auditoria.registrar('cancelar', 'conteo_fisico', conteo.id, f'Conteo {conteo.codigo} cancelado: {motivo}')
    return conteo


def valor_diferencias(conteo: ConteoFisico) -> Decimal:
    """Valor al costo promedio (sin IVA) de las diferencias: positivo = sobrante, negativo = faltante."""
    total = sum((l.diferencia * l.producto.costo_promedio for l in conteo.lineas if l.diferencia), start=CERO)
    return total.quantize(Decimal('0.01'))
