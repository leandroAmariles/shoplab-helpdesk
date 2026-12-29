# Quickstart: validar LAB-139

Requisitos: Docker en ejecución, JDK 21, `uv` (para `shoplab-eval`), repositorios hermanos (`shoplab-retrieval-service`,
`shoplab-eval`, `shoplab-infra`, `shoplab-helpdesk`) y credenciales de GitHub Packages (`github-shoplab-contracts` en
`~/.m2/settings.xml`).

## 1. Suite completa de `shoplab-retrieval-service` (con Docker)

En `shoplab-retrieval-service`:

```bash
./mvnw -B -ntp verify
```

Verifica en una sola ejecución (`pgvector/pgvector:0.8.7-pg16`):
- Adaptadores R2DBC de búsqueda (`R2dbcKnowledgeVectorSearchAdapter`, `R2dbcProductVectorSearchAdapter`,
  `R2dbcLexicalSearchAdapter`) con `Vector.of(float[])`, filtros de ADR-0017 y LAB-36 (`R2dbcChunkFilterSql`), modo
  `VECTOR` e `HYBRID` (RRF de ADR-0038), degradación `queryVector == null` y spans `r2dbc.query` sin valores de
  parámetros.
- `EXPLAIN` confirmando `chunk_knowledge_embedding_hnsw_idx`, `chunk_product_embedding_hnsw_idx` y
  `chunk_lexical_tsv_gin_idx`.
- `SET LOCAL hnsw.ef_search` (defecto `40`), `SET LOCAL hnsw.iterative_scan = relaxed_order` y `SET LOCAL statement_timeout`
  sin filtrarse a otras conexiones del pool tras éxito, error o cancelación.
- Cancelación determinista verificada en `pg_stat_activity` (bloqueo activo, desaparición `< 2 s`,
  `r2dbc.pool.acquired == 0`, `>= 50` ciclos de cancelar + reutilizar sin afectar sentencias posteriores, y cancelación
  HTTP extremo a extremo en `VECTOR` y `HYBRID`).
- `WebClientEmbeddingAdapter` (contrato OpenAI, cabeceras, errores, 1 024 dimensiones, cancelación HTTP y
  `ServiceHttpBehaviourTests` con `components.r2dbc`).
- Paridad automatizada JDBC vs R2DBC en búsquedas vectoriales, filtradas e híbridas.
- Convivencia `shoplab.persistence.mode=jdbc` (8 beans JDBC) frente a `r2dbc` (8 beans R2DBC y **cero** bean
  `DataSource`), contratos HTTP sin cambios (`git diff origin/main -- src/test/resources/contracts` vacío), BlockHound
  sin permisos JDBC, ArchUnit sin `SpringAiEmbeddingAdapter`, JaCoCo `>= 80 %`, Checkstyle y PMD.

### Verificar retirada de Spring AI y fijación `scram` 3.3

```bash
./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.ai:*,com.openai:*,com.ongres.scram:*,io.r2dbc:r2dbc-proxy,org.springframework.boot:spring-boot-starter-opentelemetry'
```

Confirmar que no aparecen artefactos `org.springframework.ai` ni `com.openai`, y que `scram-client`/`scram-common`
resuelven `3.3`.

## 2. Comparación de métricas de recuperación LAB-28 (`recall@k`, `MRR`) en local

En `shoplab-helpdesk` (con Ollama + `bge-m3` y los 24 documentos de `data/kb` en estado `INDEXED`, **sin reindexar entre
pasadas**):

1. **Pasada baseline previa a LAB-139** (mide también el cambio de cliente de embeddings `SpringAiEmbeddingAdapter` →
   `WebClientEmbeddingAdapter`): levantar con la imagen anterior (`RETRIEVAL_IMAGE=...` previa a LAB-139, modo `jdbc`) y
   correr los cuatro comandos de abajo en `shoplab-eval` con prefijo `results/lab139-baseline-*`.
2. **Pasada JDBC con la release de LAB-139**:

```bash
SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=jdbc make up-all
```

En `shoplab-eval` (`--kb ../shoplab-helpdesk/data/kb` es obligatorio porque `shoplab-eval` está en su propio repo):

```bash
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode vector --golden golden.jsonl --out results/lab139-jdbc-vector --no-save
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode hybrid --golden golden.jsonl --out results/lab139-jdbc-hybrid --no-save
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode vector --golden golden-lexical.jsonl --focused --out results/lab139-jdbc-lex-vector --no-save
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode hybrid --golden golden-lexical.jsonl --focused --out results/lab139-jdbc-lex-hybrid --no-save
```

Comprobar que no hubo búsquedas híbridas degradadas (`retrieval_search_hybrid_degraded_total` ausente o `0`):

```bash
curl -fsS http://localhost:8082/actuator/prometheus | grep retrieval_search_hybrid_degraded_total || true
```

3. **Pasada R2DBC con la release de LAB-139** (misma base, sin reindexar):

```bash
SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=r2dbc make up-all
```

En `shoplab-eval`:

```bash
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode vector --golden golden.jsonl --out results/lab139-r2dbc-vector --no-save
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode hybrid --golden golden.jsonl --out results/lab139-r2dbc-hybrid --no-save
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode vector --golden golden-lexical.jsonl --focused --out results/lab139-r2dbc-lex-vector --no-save
uv run python -m shoplab_eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --search-mode hybrid --golden golden-lexical.jsonl --focused --out results/lab139-r2dbc-lex-hybrid --no-save
curl -fsS http://localhost:8082/actuator/prometheus | grep retrieval_search_hybrid_degraded_total || true
```

Comparar `retrieval-summary.csv` y comprobar el `diff` de `retrieval-detail.csv` entre pasadas (`shoplab-eval compare`
solo admite `quality`). Esperado: `recall@1`, `recall@3`, `recall@5`, `hit@k` y `MRR` en `r2dbc` iguales o superiores a
`jdbc` y al baseline en los cuatro conjuntos (`delta >= 0.0000`) con `0` búsquedas degradadas. Registrar comandos,
fechas, diff y tablas en `specs/LAB-139-retrieval-search-r2dbc/validation.md` en el mismo PR.

## 3. Entornos locales (`make up-all` y `make up`)

- **Compose multi-repo (`r2dbc`)**: `make up-all` levanta sano; `GET http://localhost:8082/actuator/health/readiness`
  responde `UP` con `r2dbc` (sin `db`); `GET http://localhost:8082/api/knowledge/search?query=devoluciones&searchMode=HYBRID`
  responde `200 OK`.
- **Clúster de `dev` (`jdbc`)**: tras bajar compose (`make down`), comprobar que `shoplab-infra` sigue fijando
  `SHOPLAB_PERSISTENCE_MODE=jdbc` (`kubectl kustomize ../shoplab-infra/apps/retrieval-service/overlays/dev | grep SHOPLAB_PERSISTENCE_MODE`)
  y que `make up` levanta sano sin pasadas extra.

## Volver atrás

Fijar `SHOPLAB_PERSISTENCE_MODE=jdbc` y reiniciar `retrieval-service`. No hay migraciones de esquema.
