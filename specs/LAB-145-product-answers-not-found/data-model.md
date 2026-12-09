# Modelo de datos: LAB-145

No hay entidades, tablas ni DTO nuevos. El cambio afecta a la puntuación que el clasificador de reglas asigna a una
pregunta (`IntentClassification` con `QueryIntent.PRODUCT`).

## Señales de la puntuación de producto

| Señal | Efecto | Estado |
|---|---|---|
| Término de producto del léxico (`PRODUCT_STRONG_PHRASES`) | 0,65 + 0,15 por cada coincidencia adicional | Existente; ahora coincide en singular y plural |
| Categoría reconocida (`PRODUCT_CATEGORY_MAP`) | puntuación ≥ 0,70 y filtro de categoría | Existente |
| Verbo de venta o disponibilidad (`venden`, `vendem`, `hay`…) con sustantivo | 0,65 | **Nueva** |
| Rango de precio o «en stock» | +0,20 | Existente |

## Reglas que no cambian

- Producto gana solo si `productScore > policyScore`; un tema de políticas sigue prevaleciendo (FR-005).
- Por debajo de 0,60 la pregunta hereda la intención anterior o cae en `LOW_CONFIDENCE` (documentos).
- Umbral de similitud de producto: 0,45; de documentos: 0,60.
- Sin categoría reconocida, `hints.category()` es `null` y la búsqueda de producto no filtra por categoría.
