# Data Model: LAB-38 Reranking con cross-encoder

No hay persistencia nueva: ni tablas, ni migraciones, ni colas. Todo es en memoria y por petición.

## `shoplab-rerank-service` (Python)

| Entidad | Campos | Reglas |
|---|---|---|
| `Candidate` | `id: str`, `text: str` | `id` único dentro de la solicitud, 1–64 caracteres; `text` no vacío, hasta `RERANK_MAX_TEXT_LENGTH` (8000) caracteres |
| `RerankRequest` | `query: str`, `candidates: list[Candidate]`, `top_n: int \| None` | `query` no vacía (hasta `RERANK_MAX_QUERY_LENGTH`, 2000); 1 a `RERANK_MAX_CANDIDATES` (50) candidatos; `top_n` ≥ 1; sin campos desconocidos |
| `ScoredCandidate` | `id: str`, `score: float`, `rank: int` | `rank` desde 1; puntuación finita |
| `RerankResult` | `model: str`, `results: list[ScoredCandidate]` | ordenado por `score` descendente, desempate por posición de llegada; `len = min(top_n, len(candidates))` |
| `ModelState` | `READY` \| `LOADING` \| `FAILED(reason)` | el servicio solo puntúa en `READY`; si no, error 503 |

Puertos (`application/ports.py`): `CrossEncoder` — `score(query: str, texts: Sequence[str]) -> list[float]`. El adaptador
`TransformersCrossEncoder` lo implementa; las pruebas usan un doble determinista.

Transiciones de `ModelState`: `LOADING → READY` (carga correcta) y `LOADING → FAILED` (carga fallida; terminal).

## `shoplab-chat-service` (Java)

| Entidad | Capa | Campos | Reglas |
|---|---|---|---|
| `RerankProperties` | `config` | `enabled=false`, `candidatePoolSize=20`, `finalTopK=5`, `timeout=2s`, `baseUrl=http://localhost:8087` | `1 ≤ finalTopK ≤ candidatePoolSize ≤ 20` (`RagProperties.MAX_TOP_K`); `timeout > 0`; si no, el arranque falla |
| `RerankedCandidate` | `domain/model` | `index: int`, `score: double` | `index` apunta a la lista enviada; puntuación finita |
| `RerankOutcome` | `domain/model` | `fragments`, `reranked: boolean`, `fallbackReason`, `sent: int`, `elapsed: Duration` | `fragments.size() ≤ finalTopK`; `fallbackReason` solo si `reranked=false` |
| `RerankFallbackReason` | `domain/model/enums` | `TIMEOUT`, `UNAVAILABLE`, `INVALID_RESPONSE` | |
| `RerankerPort` | `application/port/out` | `Mono<List<RerankedCandidate>> rerank(String question, List<ContextFragment> candidates)` | el adaptador numera los candidatos (`"0"`, `"1"`…) y traduce de vuelta |

`ContextFragment` no cambia: su `score` sigue siendo la similitud del retrieval (la puntuación del cross-encoder no se mezcla
con ella). El orden de la lista es el que cambia.

`CandidateReranker` (`application/usecase`) es el único que conoce la política: toma `candidates` ya filtrados por umbral,
llama al puerto con `timeout`, valida la respuesta (cada índice existe una vez, puntuaciones finitas, al menos un resultado) y
devuelve un `RerankOutcome`. Si algo falla, devuelve los primeros `finalTopK` en el orden de entrada con el motivo.

## `shoplab-eval` (Python)

| Entidad | Campos |
|---|---|
| `RetrievalPreviewResult` (ampliada) | + `reranked: bool`, `rerank_millis: float \| None`, `rerank_fallback_reason: str \| None` (por defecto vacíos: el comando de LAB-37 no cambia) |
| `RerankCaseRow` | `case_id`, `category`, `expected_documents`, `before_docs`, `after_docs`, `recall_before`, `recall_after`, `recall_delta`, `rr_before`, `rr_after`, `outcome` (`gained` \| `lost` \| `same`), `latency_before_ms`, `latency_after_ms`, `rerank_ms`, `fallback_reason` |
| `RerankScopeRow` | igual que `ComparisonScopeRow` de LAB-37 (`scope`, `k`, recall/hit rate/MRR antes, después y delta, `cases`) |
| `LatencyRow` | `stage` (`retrieval_before`, `retrieval_after`, `rerank_step`), `p50_ms`, `p95_ms`, `max_ms`, `samples` |
| `RerankComparisonReport` | `ks`, `scopes`, `cases`, `latencies`, `excluded`, `fallbacks` (casos en los que el reranker cayó al orden base) |

Un caso en el que el servidor informa `reranked=false` cuenta como `fallbacks`; si hay alguno, el comando termina con error
(FR-019): un "después" que usó el orden base no mide reranking.

## Configuración nueva (resumen)

| Servicio | Variable | Defecto |
|---|---|---|
| chat | `SHOPLAB_CHAT_RERANK_ENABLED` | `false` |
| chat | `SHOPLAB_CHAT_RERANK_CANDIDATE_POOL_SIZE` | `20` |
| chat | `SHOPLAB_CHAT_RERANK_FINAL_TOP_K` | `5` |
| chat | `SHOPLAB_CHAT_RERANK_TIMEOUT` | `2s` |
| chat | `SHOPLAB_CHAT_RERANK_BASE_URL` | `http://localhost:8087` |
| rerank | `RERANK_MODEL_NAME` / `RERANK_MODEL_REVISION` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` / hash fijo |
| rerank | `RERANK_MAX_CANDIDATES` / `RERANK_MAX_TEXT_LENGTH` / `RERANK_MAX_QUERY_LENGTH` | `50` / `8000` / `2000` |
| rerank | `RERANK_BATCH_SIZE` / `RERANK_MAX_TOKENS` / `RERANK_TORCH_THREADS` | `16` / `512` / `0` (los de `torch`) |
