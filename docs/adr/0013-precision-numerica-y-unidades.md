# ADR-0013 — Precisión numérica, redondeo y unidades de medida

**Estado:** Aceptado (implementado) · **Fecha:** 2026-12-09 · **Fase:** 2

## Contexto
Importes y cantidades ya se guardaban como enteros escalados (`DecimalEscalado`) con escalas 2 y 3. El ERP
necesita precios unitarios con más decimales, áreas, porcentajes, factores de conversión y unidades agrícolas
(quintal, manzana, galón).

## Problema
Fijar escalas por tipo de magnitud, la regla de redondeo y cómo representar y convertir unidades sin error.

## Alternativas consideradas
1. `FLOAT`: inexacto; prohibido.
2. `NUMERIC/DECIMAL` del motor: SQLite lo guarda como real o texto (no exacto en aritmética SQL).
3. **Entero escalado por tipo** (actual), ampliado con nuevas escalas.
4. Unidades como texto libre (actual en `inventario_items.unidad`) vs. **catálogo con factor a unidad base**.

## Decisión
- Tipos: `Dinero` 2, `PrecioUnitario` 4, `Cantidad` 3, `Superficie` 4, `Porcentaje` 4, `Factor` 9.
- Redondeo **ROUND_HALF_UP**, una sola vez al final del cálculo.
- Catálogo global `unidades_medida` con magnitud (masa, volumen, superficie, longitud, conteo) y `factor_base`
  exacto a la unidad base (g, ml, m², m, u); conversión con `Decimal` a 40 dígitos (`app/services/unidades.py`).
  No se convierte entre magnitudes distintas.
- Unidades de definición convencional (manzana, vara cuadrada) se marcan `exacta = False`.

## Justificación
Exacto en ambos motores, comparable y sumable en SQL, y con escalas adecuadas a cada uso. Un catálogo con
factor permite convertir cualquier par de unidades de la misma magnitud con una sola multiplicación.

## Consecuencias y limitaciones
- Los costos unitarios existentes del inventario de flota siguen en escala 2 (sin migración de datos).
- La manzana (6 987.37 m²) requiere confirmación del responsable.
- El redondeo fiscal (por línea o por documento) se fijará con la documentación DTE vigente.
- Pruebas: `test_sin_punto_flotante_y_dinero_exacto`, `test_conversiones_exactas` y relacionadas.
