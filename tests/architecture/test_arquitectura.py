"""Pruebas de arquitectura: el código real debe respetar lo declarado en app/arquitectura.py."""
import ast
import importlib
import pkgutil
import subprocess
import sys
from pathlib import Path

import pytest

import app as paquete_app
from app import arquitectura as arq
from app.modulos import registro
from app.permisos import PERMISOS

RAIZ = Path(paquete_app.__file__).resolve().parent
COMUNES = ('app.extensions', 'app.config', 'app.permisos', 'app.arquitectura')


def _modulos_python():
    for ruta in sorted(RAIZ.rglob('*.py')):
        partes = ruta.relative_to(RAIZ.parent).with_suffix('').parts
        if partes[-1] == '__init__':
            partes = partes[:-1]
        yield '.'.join(partes), ruta


MODULOS = dict(_modulos_python())


def _importaciones(ruta: Path, solo_nivel_superior=False):
    """[(módulo importado, nombres, línea)] de un archivo (incluye importaciones diferidas salvo que se pida)."""
    arbol = ast.parse(ruta.read_text(encoding='utf-8'))
    nodos = arbol.body if solo_nivel_superior else ast.walk(arbol)
    resultado = []
    for n in nodos:
        if isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            resultado.append((n.module, [a.name for a in n.names], n.lineno))
        elif isinstance(n, ast.Import):
            resultado.extend((a.name, [], n.lineno) for a in n.names)
    return resultado


def _destinos_internos(modulo, nombres):
    """Módulos internos referidos por una importación (``from app.services import x`` → app.services.x)."""
    if not modulo.startswith('app'):
        return []
    destinos = [modulo]
    destinos += [f'{modulo}.{n}' for n in nombres if f'{modulo}.{n}' in MODULOS]
    return destinos


def _capa(modulo: str):
    for capa, prefijos in arq.CAPAS.items():
        if any(modulo == p or modulo.startswith(p + '.') for p in prefijos):
            return capa
    return None


# ------------------------------------------------------------------ importación e inicialización

@pytest.mark.parametrize('nombre', sorted(MODULOS))
def test_todos_los_modulos_se_importan(nombre):
    importlib.import_module(nombre)


def test_sin_importaciones_circulares_en_nivel_superior():
    """Cada módulo se importa solo en un intérprete limpio (detecta ciclos ocultos por el orden de carga)."""
    codigo = ('import importlib, sys\n'
              'fallos = []\n'
              f'for m in {sorted(MODULOS)!r}:\n'
              '    for k in [k for k in sys.modules if k == "app" or k.startswith("app.")]:\n'
              '        del sys.modules[k]\n'
              '    try:\n'
              '        importlib.import_module(m)\n'
              '    except Exception as e:\n'
              '        fallos.append(f"{m}: {type(e).__name__}: {e}")\n'
              'print("\\n".join(fallos)); sys.exit(1 if fallos else 0)\n')
    salida = subprocess.run([sys.executable, '-c', codigo], cwd=RAIZ.parent, capture_output=True, text=True,
                            timeout=120)
    assert salida.returncode == 0, salida.stdout + salida.stderr


def test_grafo_de_importaciones_internas_sin_ciclos():
    grafo = {m: set() for m in MODULOS}
    for modulo, ruta in MODULOS.items():
        for destino, nombres, _ in _importaciones(ruta, solo_nivel_superior=True):
            for d in _destinos_internos(destino, nombres):
                if d in grafo and d != modulo and not modulo.startswith(d + '.') and not d.startswith(modulo + '.'):
                    grafo[modulo].add(d)
    visitando, hechos = set(), set()

    def visitar(nodo, camino):
        if nodo in visitando:
            pytest.fail('Ciclo de importación: ' + ' -> '.join(camino[camino.index(nodo):] + [nodo]))
        if nodo in hechos:
            return
        visitando.add(nodo)
        for siguiente in sorted(grafo[nodo]):
            visitar(siguiente, camino + [nodo])
        visitando.discard(nodo)
        hechos.add(nodo)

    for modulo in sorted(grafo):
        visitar(modulo, [])


# ------------------------------------------------------------------ capas

def test_capas_respetan_dependencias_permitidas():
    violaciones = []
    for modulo, ruta in MODULOS.items():
        capa = _capa(modulo)
        if capa is None:
            continue
        permitidas = arq.CAPAS_PERMITIDAS[capa] | {capa}
        for destino, nombres, linea in _importaciones(ruta):
            for d in _destinos_internos(destino, nombres):
                if d == 'app' or d.startswith(COMUNES):
                    continue
                capa_destino = _capa(d)
                if capa_destino and capa_destino not in permitidas:
                    violaciones.append(f'{modulo}:{linea} ({capa}) importa {d} ({capa_destino})')
    assert not violaciones, '\n'.join(sorted(set(violaciones)))


def test_servicios_no_usan_objetos_de_presentacion():
    violaciones = []
    for modulo, ruta in MODULOS.items():
        if _capa(modulo) not in ('aplicacion', 'dominio'):
            continue
        for destino, nombres, linea in _importaciones(ruta):
            if destino == 'flask' and set(nombres) & arq.FLASK_SOLO_PRESENTACION:
                violaciones.append(f'{modulo}:{linea} usa {sorted(set(nombres) & arq.FLASK_SOLO_PRESENTACION)}')
            raiz = destino.split('.')[0]
            if raiz in arq.MODULOS_SOLO_PRESENTACION and (modulo, raiz) not in arq.EXCEPCIONES_PRESENTACION:
                violaciones.append(f'{modulo}:{linea} importa {destino}')
    assert not violaciones, '\n'.join(violaciones)


def test_nucleo_solo_depende_de_flask_sqlalchemy_y_extensiones():
    permitidos = {'flask', 'flask_login', 'sqlalchemy', 'app'}
    for modulo, ruta in MODULOS.items():
        if _capa(modulo) != 'nucleo':
            continue
        for destino, _, linea in _importaciones(ruta):
            raiz = destino.split('.')[0]
            if raiz in sys.stdlib_module_names:
                continue
            assert raiz in permitidos, f'{modulo}:{linea} importa {destino}'
            if raiz == 'app':
                assert destino.startswith(('app.nucleo', 'app.extensions')), f'{modulo}:{linea} importa {destino}'


def _llamadas_sesion(ruta: Path):
    """[(método, línea)] de llamadas ``db.session.<método>(...)`` en un archivo."""
    arbol = ast.parse(ruta.read_text(encoding='utf-8'))
    for n in ast.walk(arbol):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == 'session'):
            yield n.func.attr, n.lineno


def test_presentacion_no_escribe_en_la_base_de_datos():
    violaciones = [f'{m}:{linea} db.session.{metodo}()' for m, ruta in MODULOS.items() if _capa(m) == 'presentacion'
                   for metodo, linea in _llamadas_sesion(ruta) if metodo in arq.ESCRITURAS_PROHIBIDAS_EN_PRESENTACION]
    assert not violaciones, 'Usa un servicio y unidad_de_trabajo():\n' + '\n'.join(violaciones)


def test_solo_los_servicios_declarados_confirman_transacciones():
    violaciones = []
    for modulo, ruta in MODULOS.items():
        if _capa(modulo) not in ('aplicacion', 'dominio'):
            continue
        nombre = modulo.rsplit('.', 1)[-1]
        for metodo, linea in _llamadas_sesion(ruta):
            if metodo == 'commit' and nombre not in arq.SERVICIOS_CON_COMMIT:
                violaciones.append(f'{modulo}:{linea}')
    assert not violaciones, 'Commit fuera de app.arquitectura.SERVICIOS_CON_COMMIT:\n' + '\n'.join(violaciones)


# ------------------------------------------------------------------ dominios

def test_veintiocho_dominios_declarados_con_dependencias_validas():
    assert len(arq.DOMINIOS) == 28
    for dominio in arq.DOMINIOS.values():
        assert dominio.responsabilidad and dominio.nombre and dominio.fase
        desconocidos = dominio.depende_de - arq.DOMINIOS.keys()
        assert not desconocidos, f'{dominio.codigo} depende de dominios inexistentes: {desconocidos}'
    assert arq.TRANSVERSALES <= arq.DOMINIOS.keys()


def test_grafo_de_dominios_sin_ciclos():
    pendientes = {c: set(d.depende_de) - {c} for c, d in arq.DOMINIOS.items()}
    while pendientes:
        libres = [c for c, deps in pendientes.items() if not deps & pendientes.keys()]
        assert libres, f'Ciclo entre dominios: {sorted(pendientes)}'
        for c in libres:
            del pendientes[c]


def test_cada_servicio_pertenece_a_un_dominio_existente():
    archivos = {m.rsplit('.', 1)[-1] for m in MODULOS if m.startswith('app.services.')}
    assert archivos == set(arq.SERVICIOS), 'Declara el dominio del servicio en app/arquitectura.py'
    for servicio, dominio in arq.SERVICIOS.items():
        assert dominio in arq.DOMINIOS and arq.DOMINIOS[dominio].existente, servicio
    assert set(arq.SERVICIOS_CON_COMMIT) <= set(arq.SERVICIOS)


def test_servicios_respetan_dependencias_entre_dominios():
    violaciones = []
    for servicio, dominio in arq.SERVICIOS.items():
        permitidas = arq.dependencias_permitidas(dominio)
        for destino, nombres, linea in _importaciones(MODULOS[f'app.services.{servicio}']):
            for d in _destinos_internos(destino, nombres):
                if d.startswith('app.services.'):
                    otro = arq.SERVICIOS.get(d.rsplit('.', 1)[-1])
                    if otro and otro not in permitidas:
                        violaciones.append(f'{servicio} ({dominio}):{linea} usa {d} ({otro})')
    assert not violaciones, '\n'.join(violaciones)


# ------------------------------------------------------------------ registro de módulos web

def test_registro_coincide_con_paquetes_y_dominios():
    paquetes = {m.name for m in pkgutil.iter_modules([str(RAIZ / 'modulos')]) if m.ispkg}
    assert {m.nombre for m in registro.MODULOS} == paquetes
    for modulo in registro.MODULOS:
        assert modulo.dominio in arq.DOMINIOS, modulo.nombre
        assert modulo.blueprint().name == modulo.nombre


def test_menu_apunta_a_rutas_y_permisos_existentes(app):
    endpoints = {r.endpoint for r in app.url_map.iter_rules()}
    for entrada in registro.entradas_menu():
        assert entrada.endpoint in endpoints, entrada.endpoint
        assert entrada.permiso is None or entrada.permiso in PERMISOS, entrada.permiso
    assert set(app.blueprints) == {m.nombre for m in registro.MODULOS}


def test_rutas_protegidas_por_sesion_o_publicas_declaradas(app):
    """Toda ruta exige sesión salvo las públicas declaradas (verificación del guardia global)."""
    from app.modulos import PUBLICOS
    cliente = app.test_client()
    for regla in app.url_map.iter_rules():
        if regla.endpoint in PUBLICOS or 'GET' not in regla.methods or regla.arguments:
            continue
        respuesta = cliente.get(regla.rule)
        assert respuesta.status_code in (302, 404), f'{regla.rule} respondió {respuesta.status_code} sin sesión'
