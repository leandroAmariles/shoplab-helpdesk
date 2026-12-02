# Contrato: configuración, observabilidad y trazas (LAB-35)

Propiedades externalizadas, métricas Micrometer/Prometheus y atributos de traza Langfuse OTLP de la búsqueda híbrida. Todo
es aditivo y con valores por defecto operativos.

---

## 1. `shoplab-retrieval-service`: `shoplab.retrieval.hybrid.*`

Enlazadas con `@ConfigurationProperties` y `@Validated` (`RetrievalHybridProperties`).

| Propiedad Spring | Variable de entorno | Defecto | Regla |
|---|---|---|---|
| `shoplab.retrieval.hybrid.rrf-k` | `SHOPLAB_RETRIEVAL_HYBRID_RRF_K` | `60` | `1..1000`; constante de suavizado de RRF |
| `shoplab.retrieval.hybrid.candidate-multiplier` | `SHOPLAB_RETRIEVAL_HYBRID_CANDIDATE_MULTIPLIER` | `4` | `1..10`; candidatos por rama = `limit × multiplicador` |
| `shoplab.retrieval.hybrid.min-candidates` | `SHOPLAB_RETRIEVAL_HYBRID_MIN_CANDIDATES` | `20` | `1..200` |
| `shoplab.retrieval.hybrid.max-candidates` | `SHOPLAB_RETRIEVAL_HYBRID_MAX_CANDIDATES` | `200` | `>= 50` (el `limit` máximo); `>= min-candidates` |
| `shoplab.retrieval.hybrid.branch-timeout` | `SHOPLAB_RETRIEVAL_HYBRID_BRANCH_TIMEOUT` | `5s` | `> 0`; tiempo máximo por rama |
| `shoplab.retrieval.hybrid.max-query-chars` | `SHOPLAB_RETRIEVAL_HYBRID_MAX_QUERY_CHARS` | `512` | `16..4000`; recorte de la consulta léxica |
| `shoplab.retrieval.hybrid.catalog-ignored-terms` | `SHOPLAB_RETRIEVAL_HYBRID_CATALOG_IGNORED_TERMS` | `producto,catalogo,categoria,precio,referencia,brl,disponibilidad,stock,unidades,agotado` | términos normalizados que la rama léxica de `PRODUCT` no usa (`research.md` D-5) |

Un valor fuera de rango impide el arranque con un mensaje que nombra la propiedad.

## 2. `shoplab-chat-service`: `shoplab.chat.rag.*`

| Propiedad Spring | Variable de entorno | Defecto | Regla |
|---|---|---|---|
| `shoplab.chat.rag.search-mode` | `SHOPLAB_CHAT_RAG_SEARCH_MODE` | `vector` | `vector` \| `hybrid` (insensible a mayúsculas en la propiedad; se envía en mayúsculas) |

Con `vector` el flujo es exactamente el previo a LAB-35 y no se envía `searchMode`. Los umbrales
`similarity-threshold` y `product-similarity-threshold` no cambian.

La activación por defecto en `dev` (`shoplab-infra/apps/chat-service/base/configmap.yaml`) y en
`infra/docker-compose.yml` queda **condicionada a la evidencia de evaluación** (FR-017); hasta entonces el valor por
defecto es `vector` y la variable se expone para conmutarlo sin recompilar.

## 3. `shoplab-eval`

| Opción | Defecto | Efecto |
|---|---|---|
| `--search-mode {vector,hybrid}` en `retrieval` | `vector` | añade `searchMode` a la búsqueda y guarda `retrieval_config.search_mode` en el historial |

`quality` no tiene la opción: mide el chat real, cuyo modo es `shoplab.chat.rag.search-mode`.

---

## 4. Métricas Micrometer / Prometheus (cardinalidad acotada)

### `shoplab-retrieval-service`

| Métrica | Tipo | Etiquetas | Valores |
|---|---|---|---|
| `retrieval.search.hybrid` | contador | `source_type`, `outcome` | `knowledge`\|`product`; `fused`\|`degraded_lexical_only`\|`degraded_vector_only` |
| `retrieval.search.hybrid.branch.duration` | timer (histograma de percentiles) | `branch`, `source_type` | `vector`\|`lexical`; `knowledge`\|`product` |
| `retrieval.search.hybrid.contribution` | contador (incrementa por hit devuelto) | `source_type`, `contribution` | `vector_only`\|`lexical_only`\|`both` |
| `retrieval.search.hybrid.degraded` | contador | `reason` | los cinco valores de `DegradationReason` |

`retrieval.search` y `retrieval.catalog.search.duration` siguen midiendo la búsqueda vectorial como hoy; el criterio "no
empeora la latencia p95 en modo vectorial" (SC-005) se comprueba sobre ellas.

### `shoplab-chat-service`

| Métrica | Tipo | Etiquetas | Valores |
|---|---|---|---|
| `shoplab.chat.retrieval.search` | contador | `mode`, `degraded` | `vector`\|`hybrid`; `true`\|`false` |

## 5. Trazas Langfuse (OTLP, LAB-64) — atributos aditivos del turno

| Atributo | Valor |
|---|---|
| `retrieval_mode` | `vector` \| `hybrid` |
| `retrieval_degraded` | `true` \| `false` |
| `retrieval_vector_candidates` | entero (solo en `hybrid`) |
| `retrieval_lexical_candidates` | entero (solo en `hybrid`) |

## 6. Logs

Logs estructurados (`logstash`) con `X-Request-Id`, modo, resultado y duración por rama. **Nunca** el texto de la consulta,
ni los lexemas derivados de ella, ni secretos (SC-007). Una degradación registra `reason` y un nivel `WARN` por petición.

## 7. Entorno y despliegue

- `shoplab-gateway` y `shoplab-frontend`: sin cambios.
- `NetworkPolicy` de `shoplab-infra`: sin cambios (`chat-service` ya alcanza `retrieval-service:8080`).
- Base de datos: la migración `V8` se aplica sola en el arranque de `retrieval-service` (`ModuleSchemaMigrator`).
