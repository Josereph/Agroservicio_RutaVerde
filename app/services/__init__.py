"""Capa de aplicación y dominio: casos de uso y reglas de negocio.

Reglas (verificadas por tests/arquitectura):
- No importan nada de presentación (``app.modulos``, plantillas, ``flash``, ``redirect``...).
- No hacen ``commit``: la operación completa la confirma quien la inicia
  (``app.nucleo.transaccion.unidad_de_trabajo``). Excepciones declaradas en
  ``app.arquitectura.SERVICIOS_CON_COMMIT``.
- Solo escriben modelos de su propio dominio; para afectar otro dominio llaman
  a la API pública del servicio correspondiente.
"""
from app.nucleo.errores import ReglaNegocioError  # noqa: F401  (reexportado por compatibilidad)
