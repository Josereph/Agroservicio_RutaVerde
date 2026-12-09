# ADR-0010 — Reglas de arquitectura verificadas por pruebas

**Estado:** Aceptado · **Fecha:** 2026-12-09 · **Fase:** 1

## Contexto
Una arquitectura solo documentada se degrada: la deriva encontrada en la Fase 1 ocurrió aunque la intención de
capas ya existía.

## Problema
Detectar automáticamente violaciones de capas, dependencias entre dominios, ciclos y registro de módulos.

## Alternativas consideradas
1. Herramientas externas (import-linter, pydeps): nueva dependencia y configuración paralela a la declaración.
2. Revisión manual en PR: no escala ni es repetible.
3. **Declaración en Python (`app/arquitectura.py`) + pruebas con `ast` de la biblioteca estándar.**

## Decisión
Opción 3. `tests/architecture/test_arquitectura.py` comprueba: importación de todos los módulos; ausencia de
ciclos (grafo estático y arranque en intérprete limpio); reglas de capa; servicios sin objetos de presentación;
núcleo aislado; presentación sin escrituras directas; solo servicios declarados confirman; 28 dominios válidos y
grafo acíclico; cada servicio con dominio; dependencias entre dominios respetadas; registro de módulos, menú,
permisos y protección de rutas coherentes.

## Justificación
Sin dependencias nuevas, la declaración es a la vez documentación y prueba, y corre con el resto de la suite.

## Consecuencias y limitaciones
- Análisis estático: no detecta accesos dinámicos (`getattr`, importaciones por cadena).
- Modificar una regla exige cambiar `app/arquitectura.py` y escribir un ADR.
- Se verificó que una escritura inyectada en una ruta hace fallar la prueba correspondiente.
