"""Punto de entrada.

- Desarrollo:  ``python run.py --dev``  (servidor de Flask con recarga y depuración)
- Uso real:    ``python run.py``        (servidor waitress, apto para la red local)

Variables de entorno opcionales: RUTAVERDE_ENV (produccion|desarrollo), RUTAVERDE_HOST,
RUTAVERDE_PORT, RUTAVERDE_HTTPS, DATABASE_URL, SECRET_KEY. Ver docs/DEPLOYMENT.md.
"""
import logging
import sys
from pathlib import Path

from app import create_app
from app.config import DevConfig, configuracion_por_entorno

MODO_DESARROLLO = '--dev' in sys.argv
app = create_app(DevConfig if MODO_DESARROLLO else configuracion_por_entorno())


def main():
    host, port = app.config['HOST'], app.config['PORT']
    if MODO_DESARROLLO or app.config['DEBUG']:
        app.run(host=host, port=port, debug=True)
        return
    from waitress import serve
    if sys.stdout is None:
        # Sin consola (pythonw, inicio automático): los mensajes del servidor van al registro.
        ruta = Path(app.config['LOG_DIR']) / 'servidor.log'
        ruta.parent.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=ruta, level=logging.INFO,
                            format='%(asctime)s %(levelname)s [%(name)s] %(message)s')
    else:
        print(f'Agroservicio Ruta Verde disponible en http://{host}:{port}  (Ctrl+C para detener)')
    serve(app, host=host, port=port, threads=8)


if __name__ == '__main__':
    main()
