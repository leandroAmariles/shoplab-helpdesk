# Quickstart y validación: LAB-35 Búsqueda híbrida (vectorial + texto completo)

Guía reproducible para validar las puertas deterministas en CI y el flujo extremo a extremo en local. Los repositorios
hermanos viven en `../` (`shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-chat-service`, `shoplab-eval`).
Las rutas HTTP pasan por el `gateway` (`http://localhost:8080`). Contratos y modelo: [contracts/](./contracts/),
[data-model.md](./data-model.md).

---

## 1. Validación determinista en CI (sin Ollama real)

```bash
# 1. Contrato OpenAPI y compatibilidad hacia atrás
cd ../shoplab-contracts
./mvnw verify
bash scripts/check-openapi-compatibility.sh        # debe terminar sin cambios incompatibles

# 2. retrieval-service: V8, RRF, rama léxica, degradación, filtros, contratos productor, JaCoCo >= 80 %
cd ../shoplab-retrieval-service
./mvnw verify

# 3. chat-service: modo híbrido por configuración, umbral sobre coseno, degradación, consumidor SCC, JaCoCo >= 80 %
cd ../shoplab-chat-service
./mvnw verify

# 4. eval-service: search_mode opcional en retrieval_config del historial (sin migración)
cd ../shoplab-eval-service
./mvnw verify

# 5. eval: opción --search-mode en retrieval, retrieval_config.search_mode, conjunto léxico
cd ../shoplab-eval
uv run pytest
```

Criterio de aceptación:

- `0` violaciones de Checkstyle, PMD, ArchUnit y BlockHound; cobertura de líneas `>= 80 %` en ambos servicios.
- Los contratos Spring Cloud Contract **existentes** (sin `searchMode`) pasan **sin modificarse** (SC-004).
- Pruebas deterministas clave: `ReciprocalRankFusionTests` (solape, una rama, empates, orden estable),
  `RetrievalSchemaV8IntegrationTests` (relleno y coherencia ante cambios de `content`, `EXPLAIN` con GIN),
  `JdbcLexicalSearchAdapterIntegrationTests` (filtros, aislamiento `KNOWLEDGE`/`PRODUCT`, consulta con
  `a & b | !c :*`, tildes, solo stop-words), `HybridSearchExecutorTests` (cada fila de la tabla de degradación),
  `KnowledgeHybridContractTests` y `HttpKnowledgeSearchClientHybridTests` (WireMock).

---

## 2. Levantar el entorno local y comprobar la migración

```bash
cd shoplab-helpdesk
docker compose -f infra/docker-compose.yml up -d --wait
```

Con los datos de LAB-25 (políticas) y LAB-34 (catálogo de 32.951 productos) ya indexados, el arranque de
`retrieval-service` aplica `V8`. Comprobar que **todos** los chunks quedaron buscables y que se usa el GIN:

```bash
docker compose -f infra/docker-compose.yml exec postgres psql -U postgres -d retrieval -c \
  "SELECT (SELECT count(*) FROM retrieval.chunk) AS chunks, (SELECT count(*) FROM retrieval.chunk_lexical) AS lexical;"
```

Esperado: las dos cifras iguales (SC-008) y el arranque sin interrupción de las búsquedas vigentes (`GET /api/knowledge/search`
responde `200` mientras corre la migración).

---

## 3. Búsqueda híbrida directa en `retrieval-service`

### 3.1. Coincidencia literal que la búsqueda vectorial puede ordenar peor (US1, escenario 1)

```bash
curl -s "http://localhost:8080/api/knowledge/search?query=aceptan%20pago%20con%20boleto&limit=5"
curl -s "http://localhost:8080/api/knowledge/search?query=aceptan%20pago%20con%20boleto&limit=5&searchMode=HYBRID"
```

Esperado: el documento de boleto (`payments-03-boleto-and-vouchers`) en posición igual o mejor en la segunda llamada; cada
hit de la segunda lleva `fusedScore` y `branches`; la primera respuesta **no** trae `mode`, `fusedScore` ni `branches`.

### 3.2. Paráfrasis sin términos compartidos (US1, escenario 2) y determinismo (escenario 4)

```bash
curl -s "http://localhost:8080/api/knowledge/search?query=puedo%20devolver%20lo%20que%20compre&limit=5&searchMode=HYBRID"
```

Repetir dos veces: mismo orden y mismas puntuaciones. El chunk de devoluciones sigue apareciendo (`branches` incluye `VECTOR`).

### 3.3. Filtros y aislamiento (US2)

```bash
# Conocimiento filtrado: cero productos
curl -s "http://localhost:8080/api/knowledge/search?query=plazo%20de%2030%20dias&sourceType=KNOWLEDGE&topics=returns&documentType=policy&searchMode=HYBRID"
# Catálogo filtrado: solo productos que cumplen todas las condiciones, también los que entran solo por la rama léxica
curl -s "http://localhost:8080/api/knowledge/products/search?query=perfumeria&inStock=true&maxPrice=200&limit=5&searchMode=HYBRID"
```

### 3.4. Entradas inválidas, vacío y consulta sin lexemas

```bash
curl -i "http://localhost:8080/api/knowledge/search?query=boleto&searchMode=hybrid"        # 422 SLHD_RETR_00015 (capitalización)
curl -i "http://localhost:8080/api/knowledge/search?query=boleto&searchMode=FUZZY"         # 422 SLHD_RETR_00015
curl -i "http://localhost:8080/api/knowledge/search?query=%20%20&searchMode=HYBRID"        # 422 SLHD_RETR_00009
curl -s "http://localhost:8080/api/knowledge/search?query=de%20la&searchMode=HYBRID"        # 200, igual que solo vectorial (rama léxica sin candidatos)
curl -s "http://localhost:8080/api/knowledge/search?query=a%20%26%20b%20%7C%20!c%20%3A*&searchMode=HYBRID"   # 200: texto libre, sin error
curl -s "http://localhost:8080/api/knowledge/search?query=zzqxv&sourceType=PRODUCT&maxPrice=0.01&searchMode=HYBRID"  # 200 con results: []
```

### 3.5. Degradación sin modelo de embeddings (US3, escenario 5)

```bash
docker compose -f infra/docker-compose.yml stop litellm      # el modelo de embeddings deja de responder
curl -s "http://localhost:8080/api/knowledge/search?query=aceptan%20pago%20con%20boleto&searchMode=HYBRID"
# Esperado: 200, "degraded": true, "degradationReason": "EMBEDDING_FAILURE" (o _TIMEOUT), resultados solo léxicos
curl -i "http://localhost:8080/api/knowledge/search?query=boleto"                            # sin searchMode: error tipado habitual, no 500
docker compose -f infra/docker-compose.yml start litellm
```

---

## 4. Chat con el modo híbrido (US3)

Activar el modo sin recompilar y reiniciar solo `chat-service`:

```bash
SHOPLAB_CHAT_RAG_SEARCH_MODE=hybrid docker compose -f infra/docker-compose.yml up -d chat-service
```

> En Windows usar `curl.exe` con archivos JSON en UTF-8 (`--data-binary @payload.json`).

```bash
curl -N -X POST http://localhost:8080/api/chat -H "Content-Type: application/json" -H "Accept: text/event-stream" \
  -d '{"message":"¿Aceptan pago con boleto?"}'                        # POLICY: sources con payments-*, citas [n], done
curl -N -X POST http://localhost:8080/api/chat -H "Content-Type: application/json" -H "Accept: text/event-stream" \
  -d '{"message":"Busco perfumes en stock por menos de 200"}'         # PRODUCT: sources de catálogo, cero políticas
curl -N -X POST http://localhost:8080/api/chat -H "Content-Type: application/json" -H "Accept: text/event-stream" \
  -d '{"message":"hola"}'                                              # SmallTalk: sin llamada a retrieval-service
```

Esperado: el contrato SSE (`sources`, `token`, `done`, `error`) y las citas `[n]` idénticos a los del modo `vector`.
Con `SHOPLAB_CHAT_RAG_SEARCH_MODE=vector` (o sin la variable) el flujo es exactamente el previo a LAB-35.

---

## 5. Comparación con solo vectorial usando las métricas de F2 (criterio de aceptación de Jira)

Mismo índice, mismo dataset, dos ejecuciones (con `--save` queda en el historial de LAB-31 con `retrieval_config.search_mode`):

```bash
cd ../shoplab-eval
uv run python -m shoplab_eval retrieval --search-mode vector --run-id lab35-vector --out results/lab35-vector --save
uv run python -m shoplab_eval retrieval --search-mode hybrid --run-id lab35-hybrid --out results/lab35-hybrid --save

# Conjunto léxico curado (SC-002)
uv run python -m shoplab_eval retrieval --golden golden-lexical.jsonl --search-mode vector --run-id lab35-lex-vector --out results/lab35-lex-vector
uv run python -m shoplab_eval retrieval --golden golden-lexical.jsonl --search-mode hybrid --run-id lab35-lex-hybrid --out results/lab35-lex-hybrid

# Calidad de extremo a extremo (puerta de la Constitución V). El modo es el de chat-service: se cambia con
# SHOPLAB_CHAT_RAG_SEARCH_MODE (sección 4) y se distingue por --run-id; el resto de opciones, como en LAB-28/LAB-31.
SHOPLAB_CHAT_RAG_SEARCH_MODE=vector docker compose -f ../shoplab-helpdesk/infra/docker-compose.yml up -d chat-service
uv run python -m shoplab_eval quality --run-id lab35-quality-vector --out results/lab35-quality-vector --save
SHOPLAB_CHAT_RAG_SEARCH_MODE=hybrid docker compose -f ../shoplab-helpdesk/infra/docker-compose.yml up -d chat-service
uv run python -m shoplab_eval quality --run-id lab35-quality-hybrid --out results/lab35-quality-hybrid --save
uv run python -m shoplab_eval compare results/lab35-quality-vector/quality-summary.csv results/lab35-quality-hybrid/quality-summary.csv
```

Criterios (resumen en `specs/LAB-35-hybrid-search/validation.md`, a crear al cerrar):

| Criterio | Cómo se lee |
|---|---|
| **SC-001** | `golden.jsonl`: hit rate@k, recall@k y MRR (k = 1, 3, 5) del modo híbrido **>=** los del vectorial en el resumen global |
| **SC-002** | `golden-lexical.jsonl`: el esperado queda en mejor posición en >= 30 % de las consultas léxicas y nunca peor en las parafraseadas |
| **Calidad** | faithfulness, relevancia de respuesta y precisión/recall de contexto sin degradación frente a `vector` |

`SELECT` útiles sobre el historial: `queries/06-compare-parameters.sql` (en `retrieval_config` aparece `search_mode` de
cada ejecución de recuperación) y `queries/05-compare-runs.sql`.

---

## 6. Latencia y observabilidad

```bash
# p95 de la búsqueda híbrida (excluyendo el arranque en frío del modelo de embeddings) y de la vectorial
# En Prometheus:
histogram_quantile(0.95, sum by (le, branch) (rate(retrieval_search_hybrid_branch_duration_seconds_bucket[5m])))
histogram_quantile(0.95, sum by (le) (rate(retrieval_search_seconds_bucket[5m])))
sum by (contribution) (rate(retrieval_search_hybrid_contribution_total[5m]))
sum by (reason) (rate(retrieval_search_hybrid_degraded_total[5m]))
```

Esperado: p95 de la búsqueda híbrida `< 2 s` con los 32.951 productos indexados (SC-005) y sin empeoramiento de
`retrieval_search_seconds` en modo vectorial. Comprobar que ningún log ni etiqueta contiene el texto de las consultas
(`docker compose logs retrieval-service chat-service | grep -i "aceptan pago"` no debe encontrar nada).

---

## 7. Cierre de la implementación

- Generar `specs/LAB-35-hybrid-search/requests.http` con los casos de las secciones 3 y 4 (regla `http test requests`).
- Actualizar `docs/mapa-servicios.md` (la búsqueda híbrida deja de estar "prevista" y se corrige la mención a BM25),
  `docs/base-conocimiento.md`, el README de `shoplab-retrieval-service` y añadir el ADR de la decisión.
- Resultado de evaluación registrado en `validation.md` antes de activar `hybrid` por defecto en `dev`.
