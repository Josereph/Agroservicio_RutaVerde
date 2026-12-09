"""El modelo de datos real coincide con lo declarado en app/arquitectura.py (TABLAS)."""
import re
from pathlib import Path

import sqlalchemy as sa

from app import arquitectura as arq
from app.extensions import db
from app.utils.tipos import DecimalEscalado

PALABRAS_DINERO = ('monto', 'precio', 'costo', 'saldo', 'total', 'importe')


def _tablas():
    import app.models  # noqa: F401
    return db.metadata.tables


def test_cada_tabla_esta_declarada_con_dominio_y_alcance():
    tablas = _tablas()
    assert set(tablas) == set(arq.TABLAS), 'Declara cada tabla en app.arquitectura.TABLAS'
    for nombre, declaracion in arq.TABLAS.items():
        assert declaracion.dominio in arq.DOMINIOS, nombre
        assert declaracion.alcance in arq.ALCANCES, nombre
        if declaracion.alcance == 'heredada':
            cabecera = declaracion.cabecera
            assert cabecera in tablas, nombre
            assert any(fk.column.table.name == cabecera for fk in tablas[nombre].foreign_keys), \
                f'{nombre} debe referenciar a su cabecera {cabecera}'


def test_tablas_sincronizables_tienen_uuid_unico_obligatorio():
    for nombre, declaracion in arq.TABLAS.items():
        tabla = _tablas()[nombre]
        if not declaracion.sincronizable:
            continue
        columna = tabla.c.get('uuid')
        assert columna is not None and not columna.nullable, nombre
        assert any(isinstance(c, sa.UniqueConstraint) and list(c.columns.keys()) == ['uuid']
                   for c in tabla.constraints), f'{nombre}.uuid debe ser único'


def test_tablas_versionadas_usan_control_optimista():
    mapeos = {m.local_table.name: m for m in db.Model.registry.mappers}
    for nombre, declaracion in arq.TABLAS.items():
        mapeo = mapeos[nombre]
        if declaracion.versionada:
            assert mapeo.version_id_col is not None and mapeo.version_id_col.name == 'version', nombre
        else:
            assert mapeo.version_id_col is None, f'{nombre} no está declarada como versionada'


def test_sin_eliminaciones_en_cascada_sobre_historial():
    """Ninguna clave foránea borra en cascada: el historial nunca desaparece por borrar un padre."""
    for tabla in _tablas().values():
        for fk in tabla.foreign_keys:
            assert (fk.ondelete or '').upper() != 'CASCADE', f'{tabla.name}.{fk.parent.name}'
    for mapeo in db.Model.registry.mappers:
        for relacion in mapeo.relationships:
            assert 'delete' not in relacion.cascade, f'{mapeo.class_.__name__}.{relacion.key}'


def test_sin_punto_flotante_y_dinero_exacto():
    for tabla in _tablas().values():
        for columna in tabla.columns:
            assert not isinstance(columna.type, sa.Float), f'{tabla.name}.{columna.name} usa punto flotante'
            if any(p in columna.name for p in PALABRAS_DINERO):
                assert isinstance(columna.type, DecimalEscalado), f'{tabla.name}.{columna.name}'


def test_claves_foraneas_indexadas_en_tablas_transaccionales():
    """Las referencias por las que se consulta el historial tienen índice."""
    requeridas = {('servicios', 'cliente_id'), ('servicio_eventos', 'servicio_id'), ('cobros', 'servicio_id'),
                  ('gastos', 'servicio_id'), ('inventario_movimientos', 'item_id'),
                  ('mantenimientos', 'vehiculo_id'), ('incidencias', 'servicio_id')}
    for tabla, columna in requeridas:
        indices = _tablas()[tabla].indexes
        assert any(list(i.columns.keys())[0] == columna for i in indices), f'{tabla}.{columna} sin índice'


DOCS = Path(__file__).resolve().parents[2] / 'docs'


def test_diagrama_er_coincide_con_las_claves_foraneas():
    """La sección «implementado» de ENTITY_RELATIONSHIP_MODEL.md contiene exactamente las FK reales."""
    texto = (DOCS / 'ENTITY_RELATIONSHIP_MODEL.md').read_text(encoding='utf-8')
    seccion = texto.split('<!-- implementado:inicio -->')[1].split('<!-- implementado:fin -->')[0]
    documentadas = set(re.findall(r'^\s+(\w+) [|o]{2}--[o|][|{] (\w+) : "(\w+)"', seccion, re.MULTILINE))
    reales = {(fk.column.table.name, tabla.name, fk.parent.name)
              for tabla in _tablas().values() for fk in tabla.foreign_keys}
    assert documentadas == reales, (f'faltan en el diagrama: {sorted(reales - documentadas)}; '
                                    f'sobran: {sorted(documentadas - reales)}')


def test_documentacion_cubre_todas_las_tablas():
    """El diccionario de datos documenta cada tabla y cada columna del modelo."""
    texto = (DOCS / 'DATA_DICTIONARY.md').read_text(encoding='utf-8')
    for tabla in _tablas().values():
        assert f'\n## {tabla.name}\n' in texto, f'{tabla.name} no está en DATA_DICTIONARY.md'
        seccion = texto.split(f'\n## {tabla.name}\n')[1].split('\n## ')[0]
        for columna in tabla.columns:
            assert f'| `{columna.name}` |' in seccion, f'{tabla.name}.{columna.name} no documentada'
