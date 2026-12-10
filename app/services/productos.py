"""Catálogo comercial: productos, presentaciones, categorías y marcas.

Reglas:
- Todo producto tiene al menos una presentación activa y exactamente una principal.
- SKU y código de barras son únicos.
- Los precios son de venta final (IVA incluido si el producto está gravado).
- Los cambios de precio quedan en la auditoría con el valor anterior y el nuevo.
"""
from decimal import Decimal

from sqlalchemy import func, or_

from app.extensions import db
from app.models import CategoriaProducto, Marca, MovimientoInventario, Presentacion, Producto, UnidadMedida
from app.nucleo.errores import ReglaNegocioError
from app.services import auditoria
from app.utils.tipos import a_decimal

CAMPOS_PRODUCTO = ('sku', 'nombre', 'descripcion', 'tipo', 'categoria_id', 'marca_id', 'unidad_base_id',
                   'ingrediente_activo', 'registro_sanitario', 'impuesto', 'controla_lote', 'controla_vencimiento',
                   'existencia_minima', 'activo')
CAMPOS_PRESENTACION = ('nombre', 'factor', 'codigo_barras', 'precio', 'precio_mayoreo', 'mayoreo_desde', 'activo')
IVA = Decimal('0.13')


# ------------------------------------------------------------------ consultas

def buscar(texto: str, limite: int = 20, solo_activos: bool = True) -> list[Presentacion]:
    """Presentaciones que coinciden con el código de barras, el SKU o el nombre (para el punto de venta)."""
    texto = (texto or '').strip()
    if not texto:
        return []
    consulta = Presentacion.query.join(Producto)
    if solo_activos:
        consulta = consulta.filter(Presentacion.activo.is_(True), Producto.activo.is_(True))
    exacta = consulta.filter(or_(Presentacion.codigo_barras == texto, func.lower(Producto.sku) == texto.lower()))
    resultados = exacta.order_by(Presentacion.factor).limit(limite).all()
    if resultados:
        return resultados
    patron = f'%{texto}%'
    return (consulta.filter(or_(Producto.nombre.ilike(patron), Producto.ingrediente_activo.ilike(patron),
                                Presentacion.nombre.ilike(patron)))
            .order_by(Producto.nombre, Presentacion.factor).limit(limite).all())


def siguiente_sku() -> str:
    ultimo = db.session.query(func.max(Producto.id)).scalar() or 0
    while True:
        ultimo += 1
        sku = f'P{ultimo:05d}'
        if not Producto.query.filter_by(sku=sku).count():
            return sku


def desglose_iva(precio_final, impuesto: str) -> tuple[Decimal, Decimal]:
    """(valor sin IVA, IVA) de un importe con IVA incluido. Redondeo único a centavos."""
    precio_final = a_decimal(precio_final, 2) or Decimal('0')
    if impuesto != 'gravado':
        return precio_final, Decimal('0.00')
    base = a_decimal(precio_final / (1 + IVA), 2)
    return base, precio_final - base


# ------------------------------------------------------------------ validaciones

def _texto(valor):
    return (valor or '').strip() or None


def _validar_producto(datos: dict, producto: Producto | None):
    if not _texto(datos.get('nombre')):
        raise ReglaNegocioError('Indica el nombre del producto.')
    sku = _texto(datos.get('sku'))
    if sku:
        repetido = Producto.query.filter(func.lower(Producto.sku) == sku.lower())
        if producto is not None:
            repetido = repetido.filter(Producto.id != producto.id)
        if repetido.count():
            raise ReglaNegocioError(f'El código {sku} ya pertenece a otro producto.')
    unidad = db.session.get(UnidadMedida, datos.get('unidad_base_id') or 0)
    if unidad is None or not unidad.activo:
        raise ReglaNegocioError('Elige la unidad en que se controla la existencia.')
    if producto is not None and producto.unidad_base_id != unidad.id and _tiene_movimientos(producto):
        raise ReglaNegocioError('No se puede cambiar la unidad base de un producto con movimientos de inventario.')
    if datos.get('controla_vencimiento') and not datos.get('controla_lote'):
        raise ReglaNegocioError('Para controlar vencimientos hay que controlar lotes.')
    minimo = a_decimal(datos.get('existencia_minima') or 0, 3)
    if minimo < 0:
        raise ReglaNegocioError('La existencia mínima no puede ser negativa.')
    if producto is not None and not datos.get('controla_lote', True) and producto.controla_lote \
            and _tiene_movimientos(producto):
        raise ReglaNegocioError('El producto ya tiene movimientos por lote: no se puede dejar de controlar lotes.')


def _tiene_movimientos(producto: Producto) -> bool:
    """Indica si el producto ya tiene movimientos de inventario comercial.

    Lectura directa del kardex (sin pasar por el servicio de inventario, que depende de este dominio).
    """
    if producto.id is None:
        return False
    return db.session.query(MovimientoInventario.query.filter_by(producto_id=producto.id).exists()).scalar()


def _validar_presentacion(datos: dict, producto: Producto, presentacion: Presentacion | None):
    nombre = _texto(datos.get('nombre'))
    if not nombre:
        raise ReglaNegocioError('Indica el nombre de la presentación (p. ej. «Saco 100 lb»).')
    factor = a_decimal(datos.get('factor'), 9)
    if factor is None or factor <= 0:
        raise ReglaNegocioError('El contenido de la presentación debe ser mayor que cero.')
    precio = a_decimal(datos.get('precio'), 2)
    if precio is None or precio < 0:
        raise ReglaNegocioError('El precio no puede ser negativo.')
    repetida = [p for p in producto.presentaciones if p.nombre.lower() == nombre.lower() and p is not presentacion]
    if repetida:
        raise ReglaNegocioError(f'El producto ya tiene una presentación «{nombre}».')
    codigo = _texto(datos.get('codigo_barras'))
    if codigo:
        otra = Presentacion.query.filter(Presentacion.codigo_barras == codigo)
        if presentacion is not None and presentacion.id:
            otra = otra.filter(Presentacion.id != presentacion.id)
        encontrada = otra.first()
        if encontrada:
            raise ReglaNegocioError(f'El código de barras {codigo} ya está asignado a {encontrada.descripcion}.')
        if Producto.query.filter(func.lower(Producto.sku) == codigo.lower()).count():
            raise ReglaNegocioError(f'El código de barras {codigo} coincide con el código de un producto.')
    if presentacion is not None and presentacion.id and factor != presentacion.factor \
            and _tiene_movimientos(producto):
        raise ReglaNegocioError('No se puede cambiar el contenido de una presentación de un producto con '
                                'movimientos: crea una presentación nueva y desactiva esta.')
    mayoreo = a_decimal(datos.get('precio_mayoreo'), 2) if datos.get('precio_mayoreo') not in (None, '') else None
    desde = a_decimal(datos.get('mayoreo_desde'), 3) if datos.get('mayoreo_desde') not in (None, '') else None
    if mayoreo is not None and not (0 <= mayoreo < precio):
        raise ReglaNegocioError('El precio mayorista debe ser menor que el precio normal.')
    if desde is not None and (mayoreo is None or desde <= 0):
        raise ReglaNegocioError('Para vender al mayoreo desde una cantidad, indica también el precio mayorista.')
    return {'nombre': nombre, 'factor': factor, 'precio': precio, 'codigo_barras': codigo,
            'precio_mayoreo': mayoreo, 'mayoreo_desde': desde, 'activo': datos.get('activo', True)}


# ------------------------------------------------------------------ productos

def crear(datos: dict, principal: dict) -> Producto:
    """Crea el producto con su presentación principal."""
    _validar_producto(datos, None)
    valores = {c: datos.get(c) for c in CAMPOS_PRODUCTO if c in datos}
    valores['sku'] = _texto(valores.get('sku')) or siguiente_sku()
    valores['nombre'] = _texto(valores['nombre'])
    valores['existencia_minima'] = a_decimal(valores.get('existencia_minima') or 0, 3)
    producto = Producto(**valores)
    db.session.add(producto)
    db.session.flush()
    presentacion = Presentacion(producto=producto, es_principal=True,
                                **_validar_presentacion(principal, producto, None))
    db.session.add(presentacion)
    db.session.flush()
    auditoria.registrar('crear', 'producto', producto.id, f'Producto {producto.sku} {producto.nombre} creado',
                        detalle={'presentacion': presentacion.nombre, 'precio': str(presentacion.precio)})
    return producto


def actualizar(producto: Producto, datos: dict) -> dict:
    _validar_producto(datos, producto)
    valores = {c: datos[c] for c in CAMPOS_PRODUCTO if c in datos}
    valores['sku'] = _texto(valores.get('sku')) or producto.sku
    valores['nombre'] = _texto(valores['nombre'])
    if 'existencia_minima' in valores:
        valores['existencia_minima'] = a_decimal(valores['existencia_minima'] or 0, 3)
    return auditoria.registrar_cambios(producto, valores, 'producto', f'Producto {producto.sku} editado')


def guardar_presentacion(producto: Producto, datos: dict, presentacion: Presentacion | None = None) -> Presentacion:
    valores = _validar_presentacion(datos, producto, presentacion)
    if presentacion is None:
        presentacion = Presentacion(producto=producto, es_principal=False, **valores)
        db.session.add(presentacion)
        db.session.flush()
        auditoria.registrar('crear', 'presentacion', presentacion.id,
                            f'Presentación {presentacion.descripcion} creada', detalle={'precio': str(valores['precio'])})
        return presentacion
    if not valores['activo'] and presentacion.es_principal:
        raise ReglaNegocioError('No se puede desactivar la presentación principal: marca otra como principal primero.')
    auditoria.registrar_cambios(presentacion, valores, 'presentacion', f'Presentación {presentacion.descripcion} editada')
    return presentacion


def marcar_principal(presentacion: Presentacion):
    if not presentacion.activo:
        raise ReglaNegocioError('La presentación principal debe estar activa.')
    for p in presentacion.producto.presentaciones:
        p.es_principal = p is presentacion
    auditoria.registrar('editar', 'producto', presentacion.producto_id,
                        f'Presentación principal: {presentacion.nombre}')


# ------------------------------------------------------------------ categorías y marcas

def _guardar_nombre(modelo, entidad: str, nombre: str, registro=None, activo: bool = True):
    nombre = _texto(nombre)
    if not nombre:
        raise ReglaNegocioError('Indica el nombre.')
    repetido = modelo.query.filter(func.lower(modelo.nombre) == nombre.lower())
    if registro is not None:
        repetido = repetido.filter(modelo.id != registro.id)
    if repetido.count():
        raise ReglaNegocioError(f'Ya existe «{nombre}».')
    if registro is None:
        registro = modelo(nombre=nombre, activo=activo)
        db.session.add(registro)
        db.session.flush()
        auditoria.registrar('crear', entidad, registro.id, f'{nombre} creada')
        return registro
    auditoria.registrar_cambios(registro, {'nombre': nombre, 'activo': activo}, entidad, f'{registro.nombre} editada')
    return registro


def guardar_categoria(nombre: str, categoria: CategoriaProducto | None = None, activo: bool = True):
    return _guardar_nombre(CategoriaProducto, 'categoria_producto', nombre, categoria, activo)


def guardar_marca(nombre: str, marca: Marca | None = None, activo: bool = True):
    return _guardar_nombre(Marca, 'marca', nombre, marca, activo)
