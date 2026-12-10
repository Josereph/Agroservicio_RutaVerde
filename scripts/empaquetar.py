"""Genera el paquete de instalación: dist/AgroservicioRutaVerde-<versión>.zip

Contiene una carpeta «RutaVerde» con el código, las migraciones, el instalador y la
documentación; nunca incluye datos (instance/), secretos (.env), entornos ni pruebas.

    python scripts/empaquetar.py                      # paquete que descarga dependencias al instalar
    python scripts/empaquetar.py --con-paquetes       # incluye las dependencias (instalación sin internet)
    python scripts/empaquetar.py --con-paquetes --python 3.12 3.13 3.14
"""
import argparse
import hashlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from app.version import VERSION  # noqa: E402

CARPETAS = ('app', 'migrations', 'instalador', 'docs')
ARCHIVOS = ('INSTALAR.bat', 'DESINSTALAR.bat', 'run.py', 'requirements.txt', 'README.md', 'CHANGELOG.md')
EXCLUIR_PARTES = {'__pycache__', '.pytest_cache'}
EXCLUIR_SUFIJOS = {'.pyc', '.pyo', '.db', '.db-wal', '.db-shm', '.log'}
PREFIJO = 'RutaVerde'


def _archivos():
    for carpeta in CARPETAS:
        for ruta in sorted((RAIZ / carpeta).rglob('*')):
            if ruta.is_file() and not (EXCLUIR_PARTES & set(ruta.parts)) and ruta.suffix not in EXCLUIR_SUFIJOS:
                yield ruta
    for nombre in ARCHIVOS:
        yield RAIZ / nombre


def _descargar_paquetes(destino: Path, versiones: list[str]):
    for version in versiones:
        print(f'Descargando dependencias para Python {version} (Windows 64 bits)…')
        subprocess.run([sys.executable, '-m', 'pip', 'download', '-r', str(RAIZ / 'requirements.txt'), '-d',
                        str(destino), '--only-binary=:all:', '--platform', 'win_amd64', '--python-version', version,
                        '--disable-pip-version-check', '-q'], check=True)


def empaquetar(con_paquetes: bool, versiones: list[str]) -> Path:
    dist = RAIZ / 'dist'
    dist.mkdir(exist_ok=True)
    destino = dist / f'AgroservicioRutaVerde-{VERSION}{"-sin-internet" if con_paquetes else ""}.zip'
    with tempfile.TemporaryDirectory() as temporal, zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED) as zz:
        for ruta in _archivos():
            zz.write(ruta, f'{PREFIJO}/{ruta.relative_to(RAIZ).as_posix()}')
        if con_paquetes:
            paquetes = Path(temporal)
            _descargar_paquetes(paquetes, versiones)
            for ruta in sorted(paquetes.iterdir()):
                zz.write(ruta, f'{PREFIJO}/paquetes/{ruta.name}')
    huella = hashlib.sha256(destino.read_bytes()).hexdigest()
    (destino.with_suffix('.zip.sha256')).write_text(f'{huella}  {destino.name}\n', encoding='ascii')
    print(f'{destino}  ({destino.stat().st_size / 1024 ** 2:.1f} MB)\nSHA-256 {huella}')
    return destino


if __name__ == '__main__':
    argumentos = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    argumentos.add_argument('--con-paquetes', action='store_true', help='incluir dependencias (sin internet)')
    argumentos.add_argument('--python', nargs='+', default=['3.12', '3.13', '3.14'],
                            help='versiones de Python de destino para --con-paquetes')
    opciones = argumentos.parse_args()
    empaquetar(opciones.con_paquetes, opciones.python)
