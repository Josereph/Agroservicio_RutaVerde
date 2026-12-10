"""Importación del catálogo y del inventario inicial desde un CSV (Excel → «Guardar como CSV»).

Cada fila es una **presentación**; las filas con el mismo código (o, sin código, el mismo
nombre) forman un producto. La primera fila de cada producto define sus datos generales.

- Producto nuevo: se crea con todas sus presentaciones (la primera es la principal).
- Producto existente: se agregan las presentaciones que falten y se actualiza el precio de
  las que ya existen (la importación sirve también para cambiar precios).
- ``existencia`` y ``costo`` (sin IVA) están en la presentación de esa fila y cargan el
  **inventario inicial**; solo para productos sin movimientos.

Todo o nada: quien llama confirma la transacción solo si no hubo errores.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError

from app.models import Bodega, CategoriaProducto, Marca, Presentacion, Producto, UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.services import existencias, productos
from app.utils import hoja
from app.utils.tipos import a_decimal

MAX_FILAS = 5000

COLUMNAS = ('codigo', 'nombre', 'tipo', 'categoria', 'marca', 'unidad', 'impuesto', 'ingrediente_activo',
            'presentacion', 'factor', 'precio', 'codigo_barras', 'existencia', 'costo', 'lote', 'vencimiento',
            'minimo', 'precio_mayoreo', 'mayoreo_desde')
OBLIGATORIAS = ('nombre', 'unidad', 'presentacion', 'factor', 'precio')

_SINONIMOS = {
    'sku': 'codigo', 'codigo_interno': 'codigo', 'producto': 'nombre', 'descripcion': 'nombre',
    'unidad_base': 'unidad', 'unidad_de_medida': 'unidad', 'iva': 'impuesto', 'ingrediente': 'ingrediente_activo',
    'presentacion_nombre': 'presentacion', 'contenido': 'factor', 'precio_venta': 'precio',
    'precio_con_iva': 'precio', 'codigo_de_barras': 'codigo_barras', 'barras': 'codigo_barras',
    'existencia_inicial': 'existencia', 'cantidad': 'existencia', 'costo_unitario': 'costo',
    'costo_sin_iva': 'costo', 'fecha_vencimiento': 'vencimiento', 'vence': 'vencimiento',
    'existencia_minima': 'minimo', 'minima': 'minimo',
    'precio_mayorista': 'precio_mayoreo', 'mayoreo': 'precio_mayoreo', 'mayorista': 'precio_mayoreo',
    'mayoreo_desde_cantidad': 'mayoreo_desde', 'minimo_mayoreo': 'mayoreo_desde',
}

PLANTILLA = [
    COLUMNAS,
    ('', 'Urea 46%', 'fertilizante', 'Fertilizantes', 'Yara', 'lb', 'gravado', '', 'Saco 100 lb', '100', '38.50',
     '7401234500011', '20', '30.00', '', '', '5', '36.00', '10'),
    ('', 'Urea 46%', '', '', '', '', '', '', 'Libra', '1', '0.45', '', '', '', '', '', '', '', ''),
    ('', 'Cipermetrina 25 EC', 'insecticida', 'Insecticidas', '', 'l', 'gravado', 'Cipermetrina', 'Litro', '1',
     '9.75', '', '12', '6.10', 'L2026-01', '31/12/2027', '3', '', ''),
]


class ErrorFila(ReglaNegocioError):
    """Error de una fila concreta del archivo (``fila`` = número de fila en Excel)."""
    fila: int = 0


# ------------------------------------------------------------------ lectura

def _clave(texto: str) -> str:
    return hoja.clave(texto, _SINONIMOS)


def leer(contenido: bytes) -> list[dict]:
    """Filas del CSV como dicts con las columnas normalizadas (``_fila`` = número de fila en Excel)."""
    return hoja.leer_csv(contenido, COLUMNAS, OBLIGATORIAS, _SINONIMOS, MAX_FILAS)


# ------------------------------------------------------------------ conversión de valores

def _numero(fila: dict, columna: str, escala: int, obligatorio: bool = False) -> Decimal | None:
    texto = fila.get(columna, '').replace('$', '').replace(' ', '')
    if ',' in texto and '.' not in texto:
        texto = texto.replace(',', '.')                 # coma decimal
    else:
        texto = texto.replace(',', '')                  # separador de miles
    if not texto:
        if obligatorio:
            raise ErrorFila(f'falta «{columna}»')
        return None
    try:
        valor = a_decimal(texto, escala)
    except ValueError:
        raise ErrorFila(f'«{columna}» no es un número: {fila.get(columna)!r}') from None
    if valor < 0:
        raise ErrorFila(f'«{columna}» no puede ser negativo')
    return valor


def _fecha(texto: str) -> date | None:
    if not texto:
        return None
    for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%y'):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ErrorFila(f'fecha de vencimiento no válida: {texto!r} (usa dd/mm/aaaa)')


def _tipo(texto: str) -> str:
    if not texto:
        return 'otro'
    clave = _clave(texto)
    for codigo, nombre in Producto.TIPOS.items():
        if clave in (codigo, _clave(nombre)):
            return codigo
    raise ErrorFila(f'tipo desconocido {texto!r}; usa: {", ".join(Producto.TIPOS)}')


def _impuesto(texto: str) -> str:
    clave = _clave(texto)
    if clave in ('', 'gravado', 'g', 'si', 'con_iva'):
        return 'gravado'
    if clave in ('exento', 'e', 'no', 'sin_iva'):
        return 'exento'
    raise ErrorFila(f'impuesto {texto!r}: usa «gravado» o «exento»')


def _unidad(texto: str) -> UnidadMedida:
    unidad = UnidadMedida.query.filter(UnidadMedida.codigo.ilike(texto or '')).first()
    if unidad is None:
        codigos = ', '.join(u.codigo for u in UnidadMedida.query.order_by(UnidadMedida.codigo))
        raise ErrorFila(f'unidad {texto!r} desconocida; usa una de: {codigos}')
    return unidad


def _catalogo(modelo, nombre: str, guardar):
    if not nombre:
        return None
    existente = modelo.query.filter(modelo.nombre.ilike(nombre)).first()
    return existente or guardar(nombre)


# ------------------------------------------------------------------ importación

def _producto_existente(fila: dict) -> Producto | None:
    if fila.get('codigo'):
        return Producto.query.filter(Producto.sku.ilike(fila['codigo'])).first()
    return Producto.query.filter(Producto.nombre.ilike(fila['nombre'])).first()


def importar(filas: list[dict], bodega: Bodega, usuario, permitir_existencias: bool = True) -> dict:
    """Aplica las filas y devuelve contadores y errores ``[(fila, mensaje)]``. No confirma la transacción."""
    resultado = {'productos_nuevos': 0, 'presentaciones_nuevas': 0, 'precios_actualizados': 0,
                 'existencias': 0, 'errores': []}
    grupos: dict[str, list[dict]] = {}
    for fila in filas:
        clave = (fila.get('codigo') or fila.get('nombre') or '').strip().lower()
        if not clave:
            resultado['errores'].append((fila['_fila'], 'falta el nombre del producto'))
            continue
        grupos.setdefault(clave, []).append(fila)

    for grupo in grupos.values():
        try:
            _importar_producto(grupo, bodega, usuario, permitir_existencias, resultado)
        except ErrorFila as exc:
            resultado['errores'].append((exc.fila, str(exc)))
        except SQLAlchemyError:
            # La transacción quedó inutilizable: se detiene aquí (quien llama la revierte).
            resultado['errores'].append((grupo[0]['_fila'], 'error de base de datos; se detuvo la importación'))
            break
    return resultado


def _importar_producto(grupo: list[dict], bodega, usuario, permitir_existencias: bool, resultado: dict):
    primera = grupo[0]
    actual = None
    try:
        producto = _producto_existente(primera)
        con_lote = any(f.get('lote') for f in grupo)
        con_vencimiento = any(f.get('vencimiento') for f in grupo)
        nuevo = producto is None
        con_movimientos = not nuevo and existencias.tiene_movimientos(producto)
        for fila in grupo:
            actual = fila
            if not fila.get('presentacion'):
                raise ErrorFila('falta «presentacion»')
            datos_presentacion = {'nombre': fila['presentacion'], 'factor': _numero(fila, 'factor', 9, True),
                                  'precio': _numero(fila, 'precio', 2, True),
                                  'codigo_barras': fila.get('codigo_barras') or None,
                                  'precio_mayoreo': _numero(fila, 'precio_mayoreo', 2),
                                  'mayoreo_desde': _numero(fila, 'mayoreo_desde', 3)}
            if producto is None:
                actual = primera
                unidad = _unidad(primera.get('unidad'))
                minimo = _numero(primera, 'minimo', 3)
                datos = {'sku': primera.get('codigo') or None, 'nombre': primera['nombre'],
                         'tipo': _tipo(primera.get('tipo')), 'impuesto': _impuesto(primera.get('impuesto')),
                         'unidad_base_id': unidad.id,
                         'ingrediente_activo': primera.get('ingrediente_activo') or None,
                         'categoria_id': getattr(_catalogo(CategoriaProducto, primera.get('categoria'),
                                                           productos.guardar_categoria), 'id', None),
                         'marca_id': getattr(_catalogo(Marca, primera.get('marca'), productos.guardar_marca),
                                             'id', None),
                         'controla_lote': con_lote, 'controla_vencimiento': con_vencimiento,
                         'existencia_minima': (minimo or Decimal('0')) * datos_presentacion['factor']}
                producto = productos.crear(datos, datos_presentacion)
                resultado['productos_nuevos'] += 1
                resultado['presentaciones_nuevas'] += 1
                presentacion = producto.presentacion_principal
            else:
                actual = fila
                presentacion = Presentacion.query.filter(Presentacion.producto_id == producto.id,
                                                         Presentacion.nombre.ilike(fila['presentacion'])).first()
                if presentacion is None:
                    presentacion = productos.guardar_presentacion(producto, datos_presentacion)
                    resultado['presentaciones_nuevas'] += 1
                else:
                    if presentacion.factor != datos_presentacion['factor']:
                        raise ErrorFila(f'«{presentacion.nombre}» ya existe con contenido {presentacion.factor.normalize()}; '
                                        'el contenido no se cambia por importación')
                    # Columnas de mayoreo vacías: se conserva lo que ya tenía la presentación.
                    mayoreo = datos_presentacion['precio_mayoreo']
                    mayoreo = presentacion.precio_mayoreo if mayoreo is None else mayoreo
                    desde = datos_presentacion['mayoreo_desde']
                    desde = presentacion.mayoreo_desde if desde is None else desde
                    if (presentacion.precio, presentacion.precio_mayoreo, presentacion.mayoreo_desde) != \
                            (datos_presentacion['precio'], mayoreo, desde):
                        productos.guardar_presentacion(producto, {
                            'nombre': presentacion.nombre, 'factor': presentacion.factor,
                            'precio': datos_presentacion['precio'], 'activo': presentacion.activo,
                            'codigo_barras': datos_presentacion['codigo_barras'] or presentacion.codigo_barras,
                            'precio_mayoreo': mayoreo, 'mayoreo_desde': desde},
                            presentacion)
                        resultado['precios_actualizados'] += 1
            _existencia_inicial(fila, producto, presentacion, con_movimientos, bodega, usuario, permitir_existencias,
                                resultado)
    except ErrorFila as exc:
        exc.fila = (actual or primera)['_fila']
        raise
    except ReglaNegocioError as exc:
        error = ErrorFila(str(exc))
        error.fila = (actual or primera)['_fila']
        raise error from exc


def _existencia_inicial(fila, producto, presentacion, con_movimientos, bodega, usuario, permitir, resultado):
    cantidad = _numero(fila, 'existencia', 3)
    if not cantidad:
        return
    if not permitir:
        raise ErrorFila('no tienes permiso para cargar existencias (quita la columna «existencia»)')
    if con_movimientos:
        raise ErrorFila('el producto ya tiene movimientos de inventario: usa un ajuste por conteo')
    costo = _numero(fila, 'costo', 4)
    if costo is None:
        raise ErrorFila('indica el «costo» (sin IVA) de la existencia inicial')
    lote = None
    if producto.controla_lote:
        if not fila.get('lote'):
            raise ErrorFila('el producto controla lotes: indica el «lote» de esta existencia')
        lote = existencias.obtener_lote(producto, fila['lote'], _fecha(fila.get('vencimiento')))
    existencias.inventario_inicial(producto, bodega, cantidad * presentacion.factor,
                                   (costo / presentacion.factor).quantize(Decimal('0.0001')), usuario, lote)
    resultado['existencias'] += 1


def plantilla_csv() -> str:
    return hoja.escribir_csv(PLANTILLA)
