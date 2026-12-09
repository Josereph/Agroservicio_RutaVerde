# ADR-0002 — Cuatro capas y reglas de dependencia

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
La auditoría de la Fase 1 encontró rutas con lógica de negocio y escritura directa en la base (12 de 14 módulos),
un servicio que escribía tablas de otro dominio y un servicio que leía la petición web.

## Problema
Las reglas críticas deben cumplirse igual desde la web, la consola, la API o la sincronización, y no deben
depender de validaciones visuales.

## Alternativas consideradas
1. **Arquitectura hexagonal completa** (puertos/adaptadores, repositorios, entidades de dominio puras separadas del
   ORM): máxima pureza, pero duplica cada modelo y añade capas sin beneficio práctico hoy.
2. **Sin capas formales**, solo convención: es lo que había y no impidió la deriva.
3. **Cuatro capas pragmáticas** sobre lo existente: núcleo, dominio (modelos SQLAlchemy), aplicación (servicios),
   presentación (rutas, formularios, plantillas, CLI).

## Decisión
Opción 3, con las reglas de `CAPAS_PERMITIDAS` en `app/arquitectura.py`: presentación → aplicación → dominio →
núcleo. Los servicios no importan objetos de presentación (`request`, `flash`, `render_template`, `url_for`,
Flask-Login, WTForms); la presentación no llama a `db.session.add/delete/flush/commit/merge/execute`.
Los modelos SQLAlchemy son las entidades de dominio (no se crean clases paralelas).

## Justificación
Separa lo que importa (reglas en servicios reutilizables) sin reescribir el modelo de datos. Las violaciones se
detectan en las pruebas, no en revisiones manuales.

## Consecuencias y limitaciones
- Se crearon `services/clientes.py`, `ubicaciones.py`, `flota.py` y funciones nuevas en `finanzas`, `inventario`,
  `mantenimiento`, `incidencias`, `alertas`, `configuracion`, `usuarios`, `inicializacion`.
- La presentación puede **leer** con el ORM (listados, filtros); las consultas complejas reutilizables irán a
  servicios de consulta cuando se repitan.
- Los servicios usan `current_app` (configuración) y `g` (caché): dependencia aceptada de Flask, no de la web.
- Excepción declarada: `app.models.usuarios` hereda `UserMixin`.
