# app/nucleo/__init__.py
"""Núcleo transversal de la aplicación.

Contiene piezas que todos los módulos usan y que no pertenecen a ningún
dominio de negocio: jerarquía de errores, manejo centralizado de errores,
contexto de la operación (usuario, origen, y en el futuro empresa y sucursal)
y la unidad de trabajo transaccional.

Regla de dependencias: ``app.nucleo`` solo puede depender de Flask, de
``app.extensions`` y de la biblioteca estándar. Nunca de ``services``,
``models`` de dominio ni ``modulos``.
"""
