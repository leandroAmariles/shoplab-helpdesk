# Contract: `shoplab-rerank-service` HTTP API

Fuente de verdad: `shoplab-contracts/openapi/rerank/v1/rerank-api.yaml`. Este documento describe las reglas; el YAML es lo
que verifican las pruebas.

## `POST /rerank`

Puntúa cada candidato frente a la consulta con el cross-encoder y los devuelve de mayor a menor.

Solicitud (`application/json`, sin campos desconocidos):

```json
{
  "query": "¿Cuánto tarda el reembolso a mi tarjeta?",
  "candidates": [
    {"id": "0", "text": "El reembolso a tarjeta se acredita entre 5 y 10 días hábiles..."},
    {"id": "1", "text": "Los envíos a zonas remotas pueden tardar hasta 12 días..."}
  ],
  "topN": 5
}
```

| Campo | Regla |
|---|---|
| `query` | obligatorio, no vacío (ni solo espacios o control), hasta 2000 caracteres |
| `candidates` | 1 a 50 elementos; `id` único, 1–64 caracteres; `text` no vacío, hasta 8000 caracteres |
| `topN` | opcional, entero ≥ 1; si es mayor que el número de candidatos se devuelven todos |

Respuesta `200`:

```json
{
  "model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@<revision>",
  "results": [
    {"id": "0", "score": 7.42, "rank": 1},
    {"id": "1", "score": -3.1, "rank": 2}
  ]
}
```

- `results` está ordenado por `score` descendente; con puntuaciones iguales conserva el orden de llegada; `rank` empieza en 1.
- La puntuación es el logit del modelo: solo sirve para ordenar dentro de una solicitud, no para compararse entre solicitudes
  ni con el umbral de similitud.
- Los textos no se devuelven (el cliente ya los tiene).

### Errores (`{code, message, detail?}`)

| HTTP | `code` | Cuándo |
|---|---|---|
| 413 | `SLHD_RERANK_00001` | cuerpo mayor que el límite (1 MiB) |
| 422 | `SLHD_RERANK_00002` | solicitud inválida; `detail` nombra campo y motivo, nunca el valor |
| 503 | `SLHD_RERANK_00003` | modelo no cargado (con `Retry-After: 5`) |
| 500 | `SLHD_RERANK_00004` | error inesperado (sin texto del cliente) |

## `GET /health/live` → `200 {"status":"UP"}`

## `GET /health/ready` → `200 {"status":"UP","model":"<name>@<revision>"}` o `503 {"status":"DOWN","reason":"LOADING|LOAD_FAILED"}`

## `GET /metrics` (fuera del contrato) — Prometheus.

## Cabeceras

`X-Request-Id` se acepta y se devuelve (o se genera); `traceparent` se acepta para correlacionar logs. Ningún dato del cliente va
en cabeceras ni en logs.

## Uso desde `chat-service`

El adaptador envía los candidatos numerados (`"0"`, `"1"`…) para no depender de que `source`/`position` sean únicos, pide
`topN = finalTopK` y rechaza como `INVALID_RESPONSE` una respuesta con ids desconocidos o repetidos, vacía o con puntuaciones
no finitas.

---

# Contract: preview de recuperación (ampliación de LAB-37)

`POST /api/v1/chat/retrieval-preview` (solo con `shoplab.chat.query-rewrite.preview-enabled=true`; interno, no pasa por el gateway).

Solicitud: se añade `rerank` (boolean, opcional; ausente = `false`). Con `true`:
la recuperación pide `shoplab.chat.rerank.candidate-pool-size` candidatos, y devuelve los `limit` mejores reordenados
(`limit` por defecto = `final-top-k`).

Respuesta: se añaden `reranked` (boolean), `rerankMillis` (número o `null`), `rerankFallbackReason` (`TIMEOUT` |
`UNAVAILABLE` | `INVALID_RESPONSE` | `null`) y `candidates` (cuántos candidatos se enviaron al reranker). Con `rerank` ausente la
respuesta es la de LAB-37 más `reranked=false`.

---

# Comando de evaluación

```text
uv run python -m shoplab_eval rerank-compare --chat-url http://localhost:8080 [--ks 1,3,5] [--limit 5]
    [--search-mode VECTOR|HYBRID] [--out results/] [--golden golden.jsonl]
```

Salida: `rerank-comparison-<UTC>.csv` (alcance × k: antes/después/delta de recall, hit rate y MRR), 
`rerank-comparison-cases-<UTC>.csv` (por caso, con `outcome` ganado/perdido/igual y latencias),
`rerank-latency-<UTC>.csv` (etapa: p50/p95/máx) y un resumen en consola. Código de salida ≠ 0 si el reranker no respondió en algún
caso (FR-019) o si el chat no tiene el preview activo.
