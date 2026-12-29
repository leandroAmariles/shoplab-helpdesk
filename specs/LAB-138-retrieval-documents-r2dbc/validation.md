# Validación — LAB-138: `retrieval-service` con R2DBC (documentos, indexado y arriendo)

Evidencia por criterio de aceptación. Lo que **no** está verificado figura en la sección 8; no se da por hecho.

| Repositorio | PR | Estado |
|---|---|---|
| `shoplab-infra` | #74 `chore(retrieval): [LAB-138] pin retrieval-service to jdbc mode in dev before r2dbc release` | abierto |
| `shoplab-retrieval-service` | #33 `feat(persistence): [LAB-138] migrate document, chunk, lock and catalog sync adapters to r2dbc` | borrador (decisión de la sección 3) |
| `shoplab-helpdesk` | este PR | **borrador, no fusionable** hasta que se publique la release de retrieval-service y el compose suba `RETRIEVAL_IMAGE` en el mismo commit (sección 8) |

Orden de fusión: **infra → retrieval-service (y su PR de release de release-please) → helpdesk**.

## 1. Línea base y resultado final (`shoplab-retrieval-service`)

| | Antes (`main`, T002) | Después (rama, T024) |
|---|---|---|
| `./mvnw -B -ntp verify` | BUILD SUCCESS | BUILD SUCCESS (`clean verify`, 2 min 14 s) |
| Pruebas | 508 | **579**, 0 fallos, 0 omitidas (incluye los 16 contratos generados `RetrievalTest`) |
| Cobertura de líneas (JaCoCo) | 94,74 % | **93,64 %** (umbral 80 %) |
| Cobertura de ramas | — | 79,86 % |
| Checkstyle / PMD | sin violaciones | sin violaciones |
| `ArchitectureTests` (ArchUnit) | 4 pruebas | 6 pruebas (nuevas: nada fuera de `..persistence.jdbc..` usa JDBC; nada fuera de él depende de ese paquete) |
| BlockHound | 2 permisos, 4 pruebas | 3 permisos exactos (se añade `NativePRNG$RandomIO#implNextBytes`, SCRAM en Linux), ninguno JDBC ni comodín; 6 pruebas |

Contratos: `DocumentControllerTests` y `RetrievalContractBase` pasan sin cambios; no se tocó `shoplab-contracts`.

Dependencias (`dependency:tree`): `spring-boot-starter-data-r2dbc` 4.1.2, `r2dbc-postgresql` 1.1.3, `r2dbc-pool` 1.0.2,
`r2dbc-proxy` 1.1.7, `spring-boot-starter-opentelemetry` 4.1.2, `scram-client`/`scram-common` **3.3** (CVE-2026-53712),
y en pruebas `spring-boot-testcontainers`, `testcontainers-r2dbc` 2.0.5 y `opentelemetry-sdk-testing` 1.62.0.

Conexiones: la JVM de pruebas crea 16 contextos con `DataSource`; con `pool.max-size` 10 (JDBC) + 3 (R2DBC en pruebas)
el máximo teórico son ~208 conexiones, por debajo de `MAX_CONNECTIONS = 600` de `SharedPostgres`.

## 2. Criterios → prueba

| Criterio | Prueba / evidencia |
|---|---|
| Subida, listado y base de conocimiento sin JDBC (US1) | `R2dbcKnowledgeBaseAdapterIntegrationTests` (7), `R2dbcDocumentCatalogAdapterIntegrationTests` (5), `DocumentUploadIntegrationTests`, contratos |
| Nulos `jsonb` con `bindNull`, lotes ≤ 500 | `R2dbcKnowledgeBaseAdapterIntegrationTests` (documento de 620 chunks) |
| ADR-0017: guardado atómico por documento (`FOR UPDATE` + `updated_at` + rollback) | `R2dbcEmbeddingStoreAdapterIntegrationTests` (18): versión cambiada, fila inexistente → rollback, carrera con `FOR UPDATE`, vectores bit a bit en 620 chunks |
| Vectores nulos o de 1 023 dimensiones | misma clase: `EMBEDDING_DIMENSION_MISMATCH` antes de abrir la transacción |
| No retener conexiones mientras el consumidor espera al modelo | misma clase: con el consumidor en pausa `pool.acquired == 0` (`R2dbcDemand.onDemand`; sin él quedaba 1 conexión ociosa) |
| Flyway termina antes de que exista el pool | `FlywayBeforePoolIntegrationTests`: base vacía sin la extensión `vector`, escritura y lectura de `Vector` |
| Arriendo con reloj de PostgreSQL (ADR-0033) y exclusión mutua real | `R2dbcIndexingLockAdapterIntegrationTests` (9): carrera con barrera en hilos paralelos, `maxConcurrent == 1`; renovación y liberación solo del dueño; expiración por reloj de la base |
| `SmartLifecycle` libera el arriendo al cerrar | misma clase: contexto real cerrado con una fila retenida |
| Catálogo: lotes ≤ 200, `external_id = ANY($1)`, `jsonb` | `R2dbcCatalogChunkStoreAdapterIntegrationTests` (13) |
| Contrapresión del catálogo (US4) | `SyncCatalogUseCaseTests` (11): la página N+1 no se pide hasta guardar la N, comprobado por **invocaciones de `fetchPage`** |
| Renovación del arriendo antes de cada página y de cada lote | `SyncCatalogUseCaseTests`: 4 renovaciones con 1 página, 5 productos y lote de 2; se detiene si se perdió el arriendo |
| Vuelta atrás `shoplab.persistence.mode=jdbc` | `PersistenceModeRollbackIntegrationTests` (4): modo `jdbc` activa los 5 adaptadores JDBC y ningún R2DBC; arranque de producción sin `@ServiceConnection` |
| Sin JDBC fuera de `..persistence.jdbc..` | `ArchitectureTests` (reglas `noJdbcOutsideFlyway` + anti-dependencia); comprobado en negativo que la regla falla si se quita la excepción de `SpringAiEmbeddingAdapter` |
| BlockHound sin permisos JDBC | `BlockHoundDetectionTests` (6): JDBC real en `Schedulers.parallel()` lanza `BlockingOperationError`; `R2dbcNotBlockingTests`: R2DBC en el mismo hilo no |
| Observabilidad | `R2dbcObservabilityAndCorrelationIntegrationTests` (4): span `query` de `r2dbc-proxy` dentro de la traza de la petición, con `SELECT CAST($1 AS text)` y **sin valores de parámetros**; una sola cabecera `traceparent` hacia `catalog-service` más `X-Request-Id`; `requestId` en el MDC tras operadores R2DBC; 40 peticiones concurrentes sin mezclar `requestId` |

## 3. Comparación estricta de 500 chunks — **criterio no cumplido con `Statement.add()`**

Criterio de la spec: `saveEmbeddings` completo de 500 chunks × 1 024 dimensiones, ≥ 7 iteraciones, `mediana R2DBC <= mediana JDBC`.
Medido en local (mismo documento y base, alternando JDBC y R2DBC, 2 calentamientos), medianas en ms:

| Variante | Corrida 1 | Corrida 2 | Corrida 3 | Razón vs JDBC |
|---|---|---|---|---|
| JDBC (`batchUpdate`) | 503 (7 m.) | 418 (9 m.) | 426 (9 m.) | 1,00 |
| R2DBC, `Statement.add()` ×500 — **diseño de la spec** | 792 | 746 | 694 | **≈ 1,6–1,8** |
| R2DBC, `UPDATE … FROM unnest($1::uuid[], $2::vector[])` con `Vector[]` (experimento) | 321 (pool de la app + proxy) | 323 | — | **≈ 0,76** |

Primera medición con 5 muestras: R2DBC 1 195 ms vs JDBC 624 ms (1,92×).

Causas baratas descartadas (todas medidas, ninguna cambia el resultado): proxy de observación (pool sin proxy: 722 / 710 ms),
tamaño de lote (100 vs 500: 694–781 ms), binario vs texto (`CAST($1 AS vector)`: 747–834 ms), `add()` vs una ejecución por
fila (725–807 ms). El coste es de sentencias individuales del driver; solo el envío en bloque con `unnest` lo supera.

Consecuencias de cada salida (decisión del equipo, no tomada aquí):

- **Aceptar la diferencia**: sin cambios de código; hay que relajar el criterio de la spec/Jira (hoy pide `Statement.bind`/`add()` por fila y mediana ≤ JDBC).
- **Plan B (`unnest`)**: `R2dbcEmbeddingStoreAdapter.saveEmbeddings` pasa de `Statement.add()` ×500 a una sola sentencia por lote con
  `Vector[]`; debe comprobar que `rowsUpdated == tamaño del lote` para conservar la atomicidad de ADR-0017; el criterio literal de la spec cambia.

`BatchVectorWriteComparisonIntegrationTests` está en el PR pero **solo corre a demanda**
(`./mvnw test -Dtest=BatchVectorWriteComparisonIntegrationTests -Dretrieval.benchmark=true -Dretrieval.benchmark.samples=7`);
su tolerancia en CI sería 1,25× y **no se ha relajado**.

## 4. Frontera con LAB-139

Siguen en JDBC, siempre activos, hasta LAB-139: `KnowledgeVectorSearchPort` / `ProductVectorSearchPort`
(`JdbcKnowledgeVectorSearchAdapter`, `JdbcProductVectorSearchAdapter`), `JdbcLexicalSearchAdapter`, `ChunkFilterSql`, `VectorLiteral`
y `SpringAiEmbeddingAdapter`. Las dos excepciones de ArchUnit (`DatabaseConfig`, `SpringAiEmbeddingAdapter`) las retira LAB-139.

## 5. `readiness` en `dev`

`management.endpoint.health.group.readiness.include` incluye `r2dbc` y `db`. En `dev`, con `SHOPLAB_PERSISTENCE_MODE=jdbc`
fijado por `shoplab-infra#74`, el servicio sigue usando JDBC para escribir, pero la sonda de `r2dbc` también debe conectar:
`R2DBC_URL` y `POSTGRES_PASSWORD` ya están en el `kustomization`. **No verificado en el clúster** (sección 8).

## 6. Entorno local (`make up` vs `make up-all`)

- `make up` (clúster) permanece en modo `jdbc` hasta LAB-142.
- `make up-all` (`docker compose`): `R2DBC_URL`, `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_RETRIEVAL_PERSISTENCE_MODE:-r2dbc}` y el bump de
  `RETRIEVAL_IMAGE` van **en el mismo commit** (la imagen `v0.5.1` ignora `R2DBC_URL`). Para volver a JDBC en local:
  `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=jdbc make up-all`.

## 7. Alcance

No se tocaron `shoplab-contracts`, `frontend/` ni migraciones Flyway. No hay endpoints HTTP nuevos ni cambiados, por lo que no se genera `requests.http`.

## 8. No verificado / pendiente

- [ ] **T025/SC-006**: `make up-all` con Ollama y `bge-m3` en modo `r2dbc` (subir, indexar y listar documentos en la pantalla LAB-25). **No comprobado**: se hará con la imagen real tras la release; hoy el compose conserva `RETRIEVAL_IMAGE` en `v0.5.1`, que ignora `R2DBC_URL`.
- [ ] Imagen publicada: el `RETRIEVAL_IMAGE` del compose solo puede apuntar a un tag existente, que aparece al fusionar #33 y su PR de release.
- [ ] CI de GitHub Actions sobre los tres PR.
- [ ] `readiness` de `dev` y fijación de `jdbc` aplicada en el clúster (`shoplab-infra#74`).
- [ ] Decisión sobre la comparación de 500 chunks (sección 3).
- [ ] Incidente de pruebas: una prueba de contexto real del arriendo se conectó por error a `localhost:5432/retrieval` del PostgreSQL local del usuario
  (3 ejecuciones; Flyway sin migraciones nuevas, posible indexado de arranque y una fila temporal `r2lock-closing-test` liberada al cerrar). Corregido: la prueba
  pasa ahora la URL del contenedor por argumentos de línea de comandos y comprueba `current_database()`. No se inspeccionó esa base después.
