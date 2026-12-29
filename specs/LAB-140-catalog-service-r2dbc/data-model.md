# Data Model: `catalog-service` con R2DBC

Sin migraciones ni cambios de tablas o índices (`db/migration/catalog/V1__init_catalog_tables.sql`). La migración solo
cambia cómo se leen.

| *Record* (sin cambios) | Origen | Notas de lectura |
| --- | --- | --- |
| `Product` | `products` `LEFT JOIN product_categories` | `categoryNameEn` nulo si no hay categoría o traducción |
| `ProductDimensions` | `length_cm`, `height_cm`, `width_cm` | siempre presente; cada medida puede ser nula |
| `ProductCategory` | `product_categories` | orden por `name` |
| `Seller` | `sellers` | sin puerto; fuera de alcance |
| `ProductPage` | lista + conteo | `totalPages = ceil(total/size)`, `last = page+1 >= totalPages` |

| Columna | Tipo | Java |
| --- | --- | --- |
| `product_id`, `category_name`, `name`, `name_en` | `text` | `String` |
| `name_length`, `description_length`, `photos_count`, `weight_g`, medidas | `integer` nulo | `Integer` |
| `stock` | `integer NOT NULL` | `int` |
| `reference_price` | `numeric(10,2)` nulo | `BigDecimal` |
| `updated_at` | `timestamptz NOT NULL` | `Instant` |

Reglas de consulta que se conservan: `category` compara con `p.category_name` o `c.name_en`; `query` se parte por espacios,
usa como máximo 8 palabras, escapa `\`, `%` y `_` y exige que cada palabra aparezca (`ILIKE`) en el id, la categoría o su
nombre en inglés; `inStock=true` añade `stock > 0`; orden `product_id ASC`; `LIMIT size OFFSET page*size` (`long`).
