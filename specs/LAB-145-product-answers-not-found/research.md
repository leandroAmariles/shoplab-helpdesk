# Research: LAB-145 — Preguntas de producto sin resultado

Medición hecha el 2026-12-09 en dev (chat-service v0.4.2, que ya incluye LAB-144). Los datos y scripts están en
[`measurement/`](./measurement/): 66 preguntas de producto (es/pt) con las categorías aceptables, 11 preguntas sobre
cosas que la tienda no vende y 96 preguntas del conjunto golden de políticas (returns, payments, privacy, shipping,
warranty, off_topic). Ninguna pregunta de la medición se corrigió a mano para que saliera bien.

## Causa confirmada (FR-006)

| Pregunta | Qué ocurre hoy | Evidencia |
|---|---|---|
| «¿Venden sillas de oficina?» | El clasificador no la reconoce como producto: no conoce `venden` ni `sillas` (solo `silla`). Cae en `fallback_low_confidence`, se busca en documentos con umbral 0,60 y no hay contexto. | La respuesta es «No encontré información…» con 0 fuentes; la búsqueda directa de productos sí devuelve `office_furniture` (0,5999). |
| «Busco una silla de oficina» | Resuelto por el clasificador (`busco`) y por LAB-144: 4 fuentes, 3 de `office_furniture`. | Reproducido en dev. |

El comentario de la historia («0,59993 por 0,60») era la puntuación de la búsqueda directa, no la del chat: el
chat nunca llegó a buscar productos para la primera pregunta.

## Dónde se pierden las preguntas de producto

| Medición base (dev) | Resultado |
|---|---|
| Preguntas de producto con alguna fuente de producto | 39 de 66 |
| Con la categoría esperada | 31 de 66 (47 %) |
| Sin fuentes | 27: **18 por el enrutado** (la mejor puntuación de la búsqueda directa ya supera 0,45 y el clasificador no las manda a productos) y **9 por el umbral** (mejor puntuación < 0,45) |
| Preguntas de lo que la tienda no vende que reciben productos | 0 de 11 |
| Preguntas golden que ya se enrutan a productos | 3 de 96 (G040, G042, G073: son de políticas y ya hoy van mal) |

Las 18 perdidas por el enrutado tienen el mismo patrón: verbo de venta (`venden`, `vendem`, `hay`) o `necesito un…`,
más un sustantivo en plural o fuera del léxico (sofás, bolsos, notebooks, consolas, lámparas, licuadora, vino…).

## Calidad de la recuperación (fuera de alcance)

Sin umbral ni filtros, la búsqueda directa trae la categoría esperada entre los 4 primeros resultados en solo **40 de
66** preguntas. En las otras 26 el embedding confunde categorías (por ejemplo «¿Venden relojes?» → `cool_stuff`,
«Busco una bicicleta» → `auto`). Eso es calidad del índice de productos y no se arregla en el enrutado del chat. Por
eso SC-002 mide el enrutado (de las 57 preguntas con puntuación ≥ 0,45, cuántas reciben productos: 39 hoy) y la
categoría esperada se informa aparte (31 de 66 hoy). Si se quiere mejorarla, es una historia de recuperación.

## Decisión 1 — Umbral de producto: se mantiene en 0,45 (FR-004)

| Umbral | Con producto | Categoría esperada | Falsos positivos (no se vende) |
|---|---|---|---|
| 0,30–0,35 | 66/66 | 40/66 | 11/11 |
| 0,40 | 66/66 | 40/66 | 7/11 |
| **0,45** | 57/66 | 36/66 | **1/11** |
| 0,50 | 38/66 | 32/66 | 0/11 |
| 0,55 | 25/66 | 24/66 | 0/11 |
| 0,60 | 11/66 | 11/66 | 0/11 |

Bajar a 0,40 gana 4 preguntas con la categoría esperada a costa de 6 falsos positivos más (mostrar «autos» a quien
pregunta por coches). Subirlo a 0,50 pierde 4 aciertos para evitar 1 falso positivo. 0,45 es el mejor equilibrio y
no cambia: la corrección va en el enrutado, no en el umbral. El único falso positivo a 0,45 es «¿Venden coches?» →
`auto` (0,475), que es una categoría que sí existe.

**Alternativas descartadas**: subir el umbral de documentos (no es el problema); bajar el de producto (más falsos
positivos); un umbral por categoría (complejidad sin datos que lo respalden, principio VII).

## Decisión 2 — Reconocer el patrón de compra y no solo el sustantivo

El léxico por sustantivo no escala (el catálogo tiene 73 categorías). Se añaden al clasificador:

1. **Verbos de venta y disponibilidad** como señal de producto: `venden`, `vende`, `vendem`, `hay`, `tienen`/`tem`
   cuando acompañan a un sustantivo y no aparece ningún tema de políticas (devolución, envío, pago, garantía…). Un
   tema de políticas sigue ganando (`productScore > policyScore`), igual que hoy.
2. **Singular y plural** como la misma palabra al buscar términos de producto (`silla`/`sillas`, `perfume`/`perfumes`),
   sin duplicar entradas en el léxico.
3. **Sin categoría reconocida**, la búsqueda de producto se hace sin filtro de categoría (ya soportado por
   `IntentFilterMapper`: `hints.category() == null`), de modo que el vocabulario de categorías sigue siendo una
   ayuda y no un requisito.

**Alternativas descartadas**: añadir los 73 nombres de categoría y sus plurales (frágil, siempre incompleto); sustituir
las reglas por el clasificador entrenado de LAB-121 (otro alcance); buscar siempre en productos y en documentos
(mezcla orígenes y rompe FR-005).

## Riesgo principal y cómo se mide

El riesgo es que una pregunta de políticas pase a productos («¿Venden gift cards con devolución?»). Se mide con las
96 preguntas golden: el resultado antes/después debe tener **0 preguntas que pasen de documentos a producto**
(FR-005, SC-003). Las 3 que hoy ya van a productos no cuentan como regresión; si el cambio las corrige, se anota.
