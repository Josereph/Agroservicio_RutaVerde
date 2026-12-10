"""Lectura de hojas CSV guardadas desde Excel (español o inglés, UTF-8 o Windows-1252, «;» o «,»)."""
import csv
import io
import unicodedata

from app.nucleo.errores import ReglaNegocioError


def clave(texto: str, sinonimos: dict | None = None) -> str:
    """Normaliza un encabezado: minúsculas, sin acentos, palabras unidas por «_», sinónimos aplicados."""
    texto = unicodedata.normalize('NFKD', (texto or '').strip().lower())
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    texto = '_'.join(texto.replace('.', ' ').replace('/', ' ').replace('-', ' ').split())
    return (sinonimos or {}).get(texto, texto)


def leer_csv(contenido: bytes, columnas, obligatorias, sinonimos: dict | None = None,
             max_filas: int = 5000) -> list[dict]:
    """Filas como dicts con columnas normalizadas; ``_fila`` es el número de fila en Excel."""
    for codificacion in ('utf-8-sig', 'cp1252'):
        try:
            texto = contenido.decode(codificacion)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ReglaNegocioError('No se pudo leer el archivo: guárdalo como CSV.')
    if not texto.strip():
        raise ReglaNegocioError('El archivo está vacío.')
    delimitador = max(';,\t', key=texto.splitlines()[0].count)
    lector = csv.reader(io.StringIO(texto), delimiter=delimitador)
    encabezados = [clave(c, sinonimos) for c in next(lector)]
    faltan = [c for c in obligatorias if c not in encabezados]
    if faltan:
        raise ReglaNegocioError(f'Faltan columnas obligatorias: {", ".join(faltan)}. Descarga la plantilla.')
    filas = []
    for numero, valores in enumerate(lector, start=2):
        if not any(v.strip() for v in valores):
            continue
        fila = {c: (valores[i].strip() if i < len(valores) else '') for i, c in enumerate(encabezados)
                if c in columnas}
        fila['_fila'] = numero
        filas.append(fila)
        if len(filas) > max_filas:
            raise ReglaNegocioError(f'El archivo tiene más de {max_filas} filas: divídelo en partes.')
    if not filas:
        raise ReglaNegocioError('El archivo no tiene filas de datos.')
    return filas


def escribir_csv(filas) -> str:
    salida = io.StringIO()
    csv.writer(salida, delimiter=';').writerows(filas)
    return salida.getvalue()
