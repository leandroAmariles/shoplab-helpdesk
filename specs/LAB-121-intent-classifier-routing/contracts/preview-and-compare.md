# Contrato: vista previa de recuperación con enrutado por intención y comando `intent-compare`

La vista previa es un endpoint interno (`shoplab.chat.query-rewrite.preview-enabled=true`), no forma parte de ningún contrato
publicado en `shoplab-contracts`. El cambio es aditivo: una petición sin `classifier` responde exactamente como antes
(LAB-37, LAB-38).

## `POST /api/v1/chat/retrieval-preview` (extensión)

Campo nuevo de la petición:

```json
{ "question": "¿cuál es el plazo para devolver un producto?", "limit": 5, "searchMode": "HYBRID", "classifier": "model" }
```

`classifier`:

| Valor | Qué hace |
|---|---|
| `none` | sin clasificador: búsqueda por conocimiento sin filtro (equivale a `intent-routing.enabled=false`) |
| `rules` | clasificador de LAB-36 |
| `model` | `ml-service` (requiere `model-base-url`; si no hay `ml-service` la variante degrada y se informa) |
| `llm` | clasificación por un modelo de lenguaje (solo vista previa, R10) |

Un valor distinto responde `400` con el error tipado habitual. `model` y `llm` degradan sin error como en un turno (motivo en
`intent.fallback`); es `shoplab-eval` quien decide si una variante inalcanzable invalida la comparativa.

Con `classifier` presente, la búsqueda se hace como en un turno: filtro inicial del plan; si no devuelve nada y el plan tiene
filtro relajado, una única relajación. No se aplica el umbral de similitud (igual que en LAB-37/LAB-38: se mide el orden).

Respuesta: los campos actuales más, solo si se pidió `classifier`:

```json
{
  "intent": {
    "classifier": "ml-service",
    "predictedClass": "politica",
    "intent": "policy",
    "confidence": 0.81,
    "modelVersion": "3",
    "fallback": "none",
    "filtered": true,
    "relaxed": false,
    "classifyMillis": 31,
    "tokensIn": null,
    "tokensOut": null
  }
}
```

- `fallback` ∈ `none`, `low_confidence`, `timeout`, `error`, `unmapped_class`, `disabled`.
- `filtered` es verdadero si la búsqueda usó filtro de intención; `relaxed` si hizo falta la relajación.
- `tokensIn`/`tokensOut` solo los informa `llm`; `modelVersion` solo `model`.
- No contiene el texto de la pregunta ni de los fragmentos (los `hits` actuales ya no lo llevan).

## Comando `intent-compare` (`shoplab-eval`)

```text
python -m shoplab_eval intent-compare --golden eval/golden.jsonl --chat-url http://127.0.0.1:8083 \
    --ks 1 3 5 --limit 5 --search-mode HYBRID --output-dir eval/results \
    [--variants none rules model llm] [--llm-price-in 0] [--llm-price-out 0]
```

- Para cada caso del golden, pide la vista previa una vez por variante, con la misma pregunta, historial, `limit` y modo de búsqueda.
- Calcula, con las funciones de LAB-28, `hit_rate@k`, `recall@k` y `MRR` por variante, global y por categoría, con `delta` frente a `none`.
- Informa la latencia de la clasificación (`classifyMillis`) y de la llamada completa (medida desde el cliente): mediana y p95.
- Informa tokens de la variante `llm` y su coste estimado (`tokens × precio por millón`; precio 0 por defecto).
- Informa por variante cuántos casos se enrutaron con filtro, cuántos sin filtro y por qué motivo, y una matriz de acuerdo de
  intención entre variantes.
- Declara `model_version` (la que devolvió `ml-service`), umbral, golden, `k`, `limit` y fecha. Dos ejecuciones con la misma versión
  deben dar las mismas métricas de calidad (la latencia varía).
- **Falla** con salida distinta de cero y un mensaje que nombra la variante si alguna no puede medirse (p. ej. `ml-service` sin
  `champion`, `llm` sin pasarela), en lugar de escribir un informe parcial (FR-026).
- Salida: CSV por caso y por alcance, y un resumen en Markdown, con el formato de `rerank-compare` (LAB-38).

## Objetivo del Makefile

`make intent-compare` ejecuta el comando contra el compose local con el perfil `mlops` y los parámetros por defecto, tras comprobar
que `ml-service` está listo.
