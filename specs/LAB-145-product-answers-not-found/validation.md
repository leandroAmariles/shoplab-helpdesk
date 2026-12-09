# Validación: LAB-145

Estado: implementado y verificado sin desplegar; falta repetir la medición en dev con la versión publicada
(T013, T014, T016, T017).

## Antes de desplegar (offline, mismo clasificador que el servicio)

Se clasificaron las 173 preguntas de `measurement/` con el clasificador anterior (v0.4.2) y con el nuevo:

| Medida | Antes | Después |
|---|---|---|
| Preguntas de producto clasificadas como producto | 44 de 66 | 65 de 66 |
| De las 57 con puntuación ≥ 0,45 en la búsqueda directa, clasificadas como producto | 39 de 57 (68 %) | 56 de 57 (98 %) |
| Preguntas golden (96) que cambian de intención | — | 0 (SC-003) |
| Preguntas de lo que la tienda no vende clasificadas como producto | 2 de 11 | 9 de 11 |

La que sigue sin enrutarse es «Necesito comida para mi perro» (sin artículo tras «necesito»); no se amplía la regla
porque «necesito» sin artículo aparece en preguntas que no son de compra.

Las 9 preguntas de lo que no se vende que ahora se clasifican como producto solo reciben productos si la búsqueda
supera 0,45 (en la medición, solo «¿Venden coches?» → `auto`, 0,475); el resto termina sin fuentes y con la respuesta
de que no hay información. Se confirma en dev en T017.

## Pruebas y calidad (`shoplab-chat-service`)

- `mvn verify`: 1137 pruebas, 0 fallos; cobertura, Checkstyle y PMD en verde.
- Pruebas nuevas en `RuleBasedIntentClassifierTests`: preguntas de venta sin vocabulario, singular y plural, categoría
  en singular y plural, política y pedidos que no cambian, la confianza no se infla.
- En Windows, `ChatStreamContractTests` falla si `golden-stream.txt` está en CRLF (`core.autocrlf`); no tiene relación
  con este cambio y pasa con LF, que es lo que hay en el índice y en CI.

## Pendiente tras el despliegue

| Tarea | Qué comprobar |
|---|---|
| T013 | «¿Venden sillas de oficina?» y «Busco una silla de oficina» ×10: fuentes `office_furniture` y respuesta con precio y «agotado» |
| T016 | Repetir `threshold_table.py`: 0,45 sigue siendo el mejor equilibrio |
| T017 | `chat_sources.py` + `chat_report.py` contra dev: ≥ 52 de 57 enrutadas a producto (SC-002), 0 golden de documentos a producto (SC-003), ≤ 1 de 11 de lo que no se vende con productos |

## Fuera de alcance

- La calidad del embedding de productos: solo 40 de 66 preguntas traen la categoría esperada en la búsqueda directa
  (por ejemplo «¿Venden relojes?» → `cool_stuff`). Es una historia de recuperación, no de enrutado.
- Las 9 preguntas que quedan por debajo de 0,45 en la búsqueda directa (televisores, cafetera, cortinas, shampoo,
  maquillaje, guitarras, cremas, chocolates, cámaras de seguridad) no se recuperan con el umbral actual; bajarlo a 0,40
  añade 6 falsos positivos (`research.md`).
