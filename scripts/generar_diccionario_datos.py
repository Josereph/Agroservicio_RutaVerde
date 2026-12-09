"""Genera docs/DATA_DICTIONARY.md a partir de los metadatos reales de SQLAlchemy.

Uso (desde la raíz del proyecto):  python scripts/generar_diccionario_datos.py
"""
import sys
from pathlib import Path

raiz = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(raiz))

from sqlalchemy import CheckConstraint, UniqueConstraint  # noqa: E402

from app.extensions import db  # noqa: E402
import app.models as modelos  # noqa: E402,F401
from app.arquitectura import TABLAS  # noqa: E402
from app.utils.tipos import DecimalEscalado  # noqa: E402
from alembic.config import Config as ConfigAlembic  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402

_alembic = ConfigAlembic()
_alembic.set_main_option('script_location', str(raiz / 'migrations'))
REVISION = ScriptDirectory.from_config(_alembic).get_current_head()

clases = {m.class_.__tablename__: m.class_ for m in db.Model.registry.mappers}


def tipo(col):
    t = col.type
    if isinstance(t, DecimalEscalado):
        return f'Decimal({t.escala}) → BIGINT ×10^{t.escala}'
    nombre = type(t).__name__.upper()
    largo = getattr(t, 'length', None)
    return f'{nombre}({largo})' if largo else nombre


def defecto(col):
    partes = []
    if col.server_default is not None:
        partes.append(f"servidor `{col.server_default.arg}`")
    if col.default is not None:
        arg = col.default.arg
        partes.append(f'`{arg.__name__}()`' if callable(arg) else f'`{arg!r}`')
    return ', '.join(partes)


def resumen(doc):
    if not doc:
        return ''
    return ' '.join(doc.strip().split('\n\n')[0].split())


lineas = [
    '# Diccionario de datos',
    '',
    '> **Generado a partir de los modelos SQLAlchemy** (`app/models/`) y de la declaración `TABLAS` de',
    f'> `app/arquitectura.py`. Refleja exactamente la revisión de esquema `{REVISION}`. Si cambias un modelo,',
    '> regenéralo con `python scripts/generar_diccionario_datos.py`; la prueba `test_documentacion_cubre_todas_las_tablas` falla si falta una tabla.',
    '',
    'Convenciones: **PK** clave primaria · **FK** clave foránea (`ON DELETE` indicado; sin indicación = `NO ACTION`,',
    'es decir, el borrado se impide) · **U** único · **I** indexado · **NN** obligatorio.',
    'Los tipos `Decimal(n)` se guardan como entero escalado (`BIGINT` = valor × 10^n) mediante',
    '`DecimalEscalado`; ver [DATA_INTEGRITY.md](DATA_INTEGRITY.md). Las fechas son hora local de El Salvador',
    '(ADR-0012). `uuid` y `version` se describen en [OFFLINE_DATA_MODEL.md](OFFLINE_DATA_MODEL.md).',
    '',
    '## Índice',
    '',
    '| Tabla | Dominio | Alcance | Sincronizable | Versionada | Columnas |',
    '|---|---|---|---|---|---|',
]
tablas = sorted(db.metadata.tables.values(), key=lambda t: (TABLAS[t.name].dominio, t.name))
for t in tablas:
    d = TABLAS[t.name]
    lineas.append(f'| [`{t.name}`](#{t.name}) | {d.dominio} | {d.alcance} | '
                  f'{"sí" if d.sincronizable else "no"} | {"sí" if d.versionada else "no"} | {len(t.columns)} |')
lineas.append('')

for t in tablas:
    d = TABLAS[t.name]
    cls = clases.get(t.name)
    lineas += ['---', '', f'## {t.name}', '']
    lineas.append(f'**Modelo:** `{cls.__name__}` · **Dominio:** {d.dominio} · **Alcance:** {d.alcance}'
                  + (f' (cabecera `{d.cabecera}`)' if d.cabecera else '') + '  ')
    descripcion = resumen(cls.__doc__)
    if descripcion and not descripcion.startswith('Base class'):
        lineas.append(f'{descripcion}')
    lineas += ['', '| Columna | Tipo | Restricciones | Predeterminado |', '|---|---|---|---|']
    for c in t.columns:
        r = []
        if c.primary_key:
            r.append('PK')
        if not c.nullable and not c.primary_key:
            r.append('NN')
        if c.unique:
            r.append('U')
        if c.index:
            r.append('I')
        for fk in c.foreign_keys:
            od = f' ON DELETE {fk.ondelete}' if fk.ondelete else ''
            r.append(f'FK → `{fk.target_fullname}`{od}')
        lineas.append(f'| `{c.name}` | {tipo(c)} | {" · ".join(r)} | {defecto(c)} |')
    checks = [c for c in t.constraints if isinstance(c, CheckConstraint)]
    uniques = [c for c in t.constraints if isinstance(c, UniqueConstraint) and len(c.columns) > 1]
    indices = [i for i in t.indexes if len(i.columns) > 1]
    if checks:
        lineas += ['', '**Restricciones CHECK**', '']
        for c in sorted(checks, key=lambda c: str(c.name)):
            texto = ' '.join(str(c.sqltext).split())
            lineas.append(f'- `{c.name}`: `{texto}`')
    if uniques:
        lineas += ['', '**Únicos compuestos**', '']
        for u in uniques:
            lineas.append(f'- `{u.name}`: ({", ".join(c.name for c in u.columns)})')
    if indices:
        lineas += ['', '**Índices compuestos**', '']
        for i in sorted(indices, key=lambda i: i.name):
            lineas.append(f'- `{i.name}`: ({", ".join(c.name for c in i.columns)})')
    lineas.append('')

(raiz / 'docs' / 'DATA_DICTIONARY.md').write_text('\n'.join(lineas), encoding='utf-8')
print(len(tablas), 'tablas', len(lineas), 'líneas')
