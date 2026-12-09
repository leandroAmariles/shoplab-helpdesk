# Quickstart: validar LAB-38 de punta a punta

Requisitos: Docker, Java 21, `uv`, el stack local de `make up` (retrieval + chat + Postgres + gateway de modelos) con la base de
conocimiento indexada. Repositorios hermanos en la misma carpeta que `shoplab-helpdesk`.

## 1. Levantar el reranker

```bash
make rerank-service        # construye ../shoplab-rerank-service y lo levanta en http://localhost:8087
curl -s localhost:8087/health/ready      # {"status":"UP","model":"cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@..."}
```

## 2. Probar `POST /rerank`

Los casos con sus resultados esperados están en [`requests.http`](./requests.http) (FR-001..FR-007: orden, `topN`, validación,
estabilidad, sin modelo). Ejemplo:

```bash
curl -s localhost:8087/rerank -H 'content-type: application/json' -d '{
  "query": "¿Cuánto tarda el reembolso a mi tarjeta?",
  "candidates": [
    {"id": "0", "text": "Los envíos a zonas remotas pueden tardar hasta 12 días."},
    {"id": "1", "text": "El reembolso a tarjeta se acredita entre 5 y 10 días hábiles."}
  ]
}'   # el candidato "1" queda con rank 1
```

## 3. Chat con reranking

Variables del chat (valores de ejemplo en `infra/.env.example`):

```bash
SHOPLAB_CHAT_RERANK_ENABLED=true
SHOPLAB_CHAT_RERANK_BASE_URL=http://rerank-service:8000   # o http://localhost:8087 fuera de Docker
SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED=true           # solo para medir
```

Pregunta que requiera la base de conocimiento: el evento `sources` trae como máximo 5 fuentes, numeradas `[1]..[5]`. Con
`rerank-service` apagado el turno sigue respondiendo con las 5 primeras del retrieval (FR-013) y el contador
`shoplab_chat_rerank_duration_seconds_count{outcome="unavailable"}` sube.

## 4. Medir (US3)

```bash
cd ../shoplab-eval
uv run shoplab-eval rerank-compare --chat-url http://127.0.0.1:8080 --output-dir results/
```

Compara cada caso del golden con `rerank=false` y `rerank=true`; informa `recall@k`, `hit_rate@k`, `MRR`, deltas, casos
ganados y perdidos y la latencia (p50/p95) del retrieval y del paso de reranking. La evidencia se guarda en
`specs/LAB-38-cross-encoder-reranking/validation.md` y decide si el reranking se activa por defecto (SC-001, SC-002).

## 5. Compuertas

```bash
# rerank-service
uv run ruff check . && uv run pytest              # cobertura >= 80
# chat-service
./mvnw verify                                     # Checkstyle, PMD, JaCoCo >= 80
# eval
uv run ruff check . && uv run pytest
# contratos
scripts/check-openapi-compatibility.sh
```
