# Validación de LAB-139

Fecha: 2026-12-29. Código: `shoplab-retrieval-service` PR
[#35](https://github.com/leandroAmariles/shoplab-retrieval-service/pull/35), commit `e65a343` (sin fusionar).

## Puerta de calidad

| Comprobación | Resultado |
|---|---|
| Línea base (`origin/main` `767a79c`, `./mvnw -o verify`) | 587 pruebas, 0 fallos, cobertura de líneas 93,71 % |
| Rama, `./mvnw -o verify` en local | 641 pruebas, 0 fallos, cobertura 93,96 %, Checkstyle 0, PMD y ArchUnit en verde |
| CI del PR #35 (`pipeline / verify`, `pr-title`) | En verde. El primer intento falló por un hallazgo de Qodana (variable redundante), corregido en `e65a343` |
| Contratos | `src/test/resources/contracts` y `RetrievalContractBase` sin cambios. Las 16 pruebas generadas de contrato corren en CI, no en la ejecución local |
| `dependency:tree` | Sin `org.springframework.ai` ni `com.openai`; `scram` 3.3; `r2dbc-proxy` presente |

## Criterios de aceptación

| Criterio | Evidencia (clases de `shoplab-retrieval-service`) |
|---|---|
| FR-001 a FR-003, FR-006, FR-007, SC-001: búsquedas R2DBC, filtros, errores | `R2dbc{Knowledge,Product}VectorSearchAdapterIntegrationTests`, `R2dbcLexicalSearchAdapterIntegrationTests`, `R2dbcChunkFilterSqlTests` |
| FR-004, SC-002: `EXPLAIN` | `R2dbcVectorSearchPlanIntegrationTests` |
| FR-005: `SET LOCAL` sin fuga | `theSettingsNeverLeakToTheNextUseOfTheConnection` (pool de 1: éxito, error y cancelación) |
| SC-003: cancelación | `R2dbcSearchCancellationIntegrationTests` |
| FR-008, FR-009: embeddings con `WebClient`, sin Spring AI | `WebClientEmbeddingAdapterTests` (incluye lote 64 × 1 024), `ServiceHttpBehaviourTests`, BlockHound |
| FR-010, FR-011: modos y cero `DataSource` en `r2dbc` | `PersistenceModeRollbackIntegrationTests`, `PersistencePropertiesTests` |
| FR-012: ArchUnit sin `SpringAiEmbeddingAdapter` | `ArchitectureTests` |
| FR-013: herramienta MCP | N/A: no hay servidor MCP en este servicio |
| FR-016: sin migraciones, contratos ni cambios en infra | Sin cambios; `shoplab-infra` `65b52ed` ya fija `jdbc` y `R2DBC_URL` |
| SC-004: recall y MRR | Sección «LAB-28» |
| SC-005: vuelta atrás | `shoplab.persistence.mode=jdbc`; `SearchParityJdbcVsR2dbcIntegrationTests` |
| SC-006: `make up-all` y `make up` | **No comprobado** (ver «Pendiente») |

### `EXPLAIN`

Con `enable_seqscan`, `enable_bitmapscan` y `enable_sort` apagados, las búsquedas de conocimiento usan
`Index Scan using chunk_knowledge_embedding_hnsw_idx` y las de catálogo `chunk_product_embedding_hnsw_idx`. Con solo
`enable_seqscan` apagado, la léxica usa `Bitmap Index Scan on chunk_lexical_tsv_gin_idx`. El índice completo
`chunk_embedding_hnsw_idx` (`V2`) sigue existiendo y el planificador lo prefiere cuando los parciales no son claramente
más baratos; las pruebas cargan datos de relleno y reindexan para reproducir proporciones realistas.

### Puntos «A comprobar» de `research.md`

- `Wrapped.unwrap()` llega a `PostgresqlConnection` con `r2dbc-pool` y `r2dbc-proxy` activos, y el span de la consulta se
  sigue emitiendo sin los valores de los parámetros.
- Con la tabla bloqueada, la sentencia cancelada desaparece de `pg_stat_activity` en menos de 2 s y el pool queda con 0
  conexiones adquiridas. 50 ciclos de cancelar y reutilizar un pool de 1, más 200 cancelaciones en instantes aleatorios,
  sin ninguna sentencia posterior cancelada. Cortar `GET /api/knowledge/search` (`VECTOR` e `HYBRID`) cancela en
  PostgreSQL.
- El permiso `JvmBuiltInsPackageFragmentProvider#findPackage` de BlockHound se pudo retirar.

## LAB-28

Los cuatro conjuntos dan el mismo resultado en las tres pasadas: `diff` de `retrieval-detail.csv` contra la línea base de
0 líneas en `jdbc` y en `r2dbc`, y `retrieval-summary.csv` idéntico (también por tema).

| Conjunto (`all`) | Casos | recall@1 | recall@3 | recall@5 | hit@5 | MRR |
|---|---|---|---|---|---|---|
| `golden`, vector | 76 | 0,3355 | 0,8421 | 0,9276 | 0,9342 | 0,6556 |
| `golden`, hybrid | 76 | 0,4145 | 0,7961 | 0,9342 | 0,9605 | 0,6672 |
| `golden-lexical --focused`, vector | 34 | 0,4706 | 0,9118 | 0,9853 | 1,0000 | 0,8750 |
| `golden-lexical --focused`, hybrid | 34 | 0,4706 | 0,8824 | 0,9412 | 0,9412 | 0,8284 |

Los tres valores de cada celda (línea base, `jdbc`, `r2dbc`) coinciden. En las tres pasadas
`retrieval_search_hybrid_degraded_total` no existe y hubo 110 búsquedas híbridas `outcome="fused"`.

### Cómo se midió (difiere de `quickstart.md`)

Autorizado por el coordinador: sin `make up-all`, sin el clúster de `dev` y sin las bases del usuario.

- Línea base: jar del tag `v0.6.0` en `jdbc` (con `SpringAiEmbeddingAdapter`). `jdbc` y `r2dbc`: jar de la rama. Las tres
  pasadas sobre la misma base, indexada una sola vez por la línea base (24 documentos de `data/kb`).
- Postgres propio (`pgvector/pgvector:0.8.7-pg16`) e ingest propio (`shoplab-ingest:local`, no la imagen fijada en
  compose), en puertos aleatorios; ambos eliminados al terminar.
- Embeddings: `bge-m3` del Ollama local directamente por `/v1/embeddings`, sin LiteLLM
  (`SPRING_AI_OPENAI_BASE_URL=http://127.0.0.1:11434/v1`, `SPRING_AI_OPENAI_EMBEDDING_MODEL=bge-m3`).
- `shoplab-eval` `457ab80`, por cada pasada:

```bash
uv run python -m shoplab_eval retrieval --base-url http://127.0.0.1:18239 --kb <helpdesk>/data/kb \
  --k 1,3,5 --depth 50 --search-mode <vector|hybrid> --golden <golden.jsonl|golden-lexical.jsonl> [--focused] \
  --out results/<pasada>-<conjunto> --no-save
```

## Desviaciones

- T016: las pruebas no-JDBC usan un `JdbcTemplate` local que no es bean (`SharedPostgres.jdbcTemplate()`) en lugar de
  una sobrecarga con `DatabaseClient`; `HybridCorpusFixtures` no cambió.

## Pendiente

- Fusionar el PR #35 y el PR de release; la imagen `v0.7.0` que fija `infra/docker-compose.yml` todavía no existe.
- `make up-all` y `make up` (SC-006), después de publicar la imagen.
- La búsqueda de catálogo no entra en LAB-28; su paridad la cubren las pruebas automatizadas.
